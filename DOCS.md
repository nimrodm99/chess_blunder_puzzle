# תיעוד מפורט — מאמן חידות שחמט יומי (Chess Puzzle Trainer)

מערכת אוטומטית שמתחברת מדי יום לחשבון ה-Chess.com שלך, מושכת את המשחקים ששיחקת אתמול, מנתחת אותם בעזרת מנוע **Stockfish**, מאתרת **טעויות גסות (Blunders)**, **החמצות (Misses)** ו**טעויות (Mistakes)**, שולחת אליך מייל יומי בעברית עם קובץ HTML אינטראקטיבי המותאם למחשב ולסמארטפון, ומספקת גם מאמן אינטראקטיבי מקומי.

---

## 1. מבנה הפרויקט

תיקיית הפרויקט: `C:\Users\dorde\.gemini\antigravity\scratch\chess-puzzle-trainer`

| קובץ / תיקייה | תפקיד |
|---|---|
| `main.py` | נקודת הכניסה הראשית (CLI): הרצה יומית, שרת מקומי, הורדת Stockfish ובדיקת מייל |
| `src/config.py` | טעינת הגדרות הסביבה מקובץ `.env` |
| `src/chesscom.py` | משיכת משחקים ציבוריים מה-API של Chess.com לפי תאריך ואזור זמן |
| `src/stockfish_setup.py` | איתור או הורדה אוטומטית של Stockfish ל-Windows לתיקייה `bin/` |
| `src/analyzer.py` | ניתוח מהלכים עם Stockfish, סיווג טעויות והפקת הסברים בעברית |
| `src/storage.py` | מסד נתונים SQLite (`data/puzzles.db`) לשמירת חידות, ניסיונות ופתרונות |
| `src/mailer.py` | בניית המייל בעברית (כולל לוחות HTML משובצים) ושליחה ב-SMTP |
| `src/standalone_html.py` | יצירת קובץ HTML עצמאי (`puzzles_YYYY-MM-DD.html`) לפתיחה מכל מכשיר |
| `src/web.py` | שרת Flask וה-API של מאמן החידות המקומי |
| `templates/index.html` | ממשק לוח השחמט האינטראקטיבי בעברית (מחשב + סמארטפון) |
| `setup_scheduler.ps1` | סקריפט PowerShell לרישום משימות אוטומטיות ב-Windows Task Scheduler |
| `.env` / `.env.example` | קובץ ההגדרות האישי (שם משתמש, SMTP, ספי ניתוח) |
| `bin/stockfish.exe` | קובץ ההרצה של מנוע Stockfish |
| `data/puzzles.db` | מסד הנתונים המקומי של החידות |
| `data/exports/` | עותקים שמורים של קובצי ה-HTML העצמאיים (`puzzles_YYYY-MM-DD.html`) |

---

## 2. הגדרות (`.env`)

כל ההגדרות נקראות מקובץ `.env` (מבוסס על `.env.example`):

### Chess.com
- `CHESSCOM_USERNAME` — שם המשתמש שלך ב-Chess.com.
- `CHESSCOM_USER_AGENT` — מזהה בקשה עבור ה-API הציבורי של Chess.com.

> **הערה:** החיבור ל-Chess.com מתבצע דרך ה-API הציבורי לקריאה בלבד (`https://api.chess.com/pub/player/<username>/games/<YYYY>/<MM>`), ולכן **אין צורך בסיסמה של Chess.com**.

### Stockfish וסף סיווג טעויות
- `STOCKFISH_PATH` — נתיב מותאם ל-Stockfish (אם ריק, משתמש ב-`bin/stockfish.exe`).
- `STOCKFISH_DEPTH` — עומק הניתוח (ברירת מחדל: `15`).
- `STOCKFISH_THREADS` — מספר תהליכונים (ברירת מחדל: `2`).
- `STOCKFISH_HASH_MB` — זיכרון Hash במגה-בייט (ברירת מחדל: `128`).
- `MISTAKE_CP_LOSS` — אובדן סנטי-פיונים (centipawns) לסיווג **טעות** (ברירת מחדל: `100`, כלומר רגלי אחד).
- `BLUNDER_CP_LOSS` — אובדן לסיווג **טעות גסה** (ברירת מחדל: `200`, כלומר 2 רגלים).
- `MISS_BEST_EVAL_CP` / `MISS_CP_LOSS` — ספים לסיווג **החמצה** כאשר היה יתרון ברור או מט כפוי שהוחמץ.

### דואר אלקטרוני (SMTP)
- `SMTP_HOST` (לדוגמה `smtp.gmail.com`), `SMTP_PORT` (`587` ל-STARTTLS או `465` ל-SSL).
- `SMTP_USER`, `SMTP_PASSWORD` (בג'ימייל יש להשתמש ב-App Password), `EMAIL_FROM`, `EMAIL_TO`.

### שרת מקומי ואזור זמן
- `TRAINER_HOST` (ברירת מחדל: `127.0.0.1`), `TRAINER_PORT` (ברירת מחדל: `8765`).
- `TIMEZONE` — אופציונלי (לדוגמה `Asia/Jerusalem`). אם ריק, משתמש באזור הזמן של Windows.

---

## 3. איך עובד ניתוח המשחקים ויצירת ההסברים?

1. **משיכת משחקים:** `fetch_games_for_date` מושך את כל משחקי השחמט הסטנדרטיים (`rules == "chess"`) שהסתיימו בתאריך היעד (אתמול לפי שעון מקומי), כולל טיפול במעבר חודשים (למשל ב-1 לחודש).
2. **ניתוח מנוע (`analyze_games`):**
   - עבור כל מהלך של השחקן (למעט מצב של מהלך חוקי יחיד, או עמדות שכבר הוכרעו לחלוטין לפני ואחרי), Stockfish מנתח את העמדה לפני המהלך ואחרי המהלך ששוחק בפועל.
   - אם נגרם אובדן משמעותי או החמצת מט, נוצרת חידה המסווגת כ-`blunder` (**טעות גסה**), `miss` (**החמצה**) או `mistake` (**טעות**).
3. **הפקת הסברים בעברית:**
   - **למה זו טעות (`mistake_reason_he`):** בודק אם המהלך איפשר מט כפוי, החמיץ מט, איפשר ליריב להכות כלי או לתת שח, מחשב את ירידת ההערכה ברגלים ומציג את המשך הענישה של היריב (`mistake_pv_san`).
   - **למה זה הפתרון הנכון (`best_reason_he`):** בודק אם המהלך הטוב ביותר נותן מט, שח, הכאה או הכתרה, מציג את ההערכה ואת המשך הווריאנט המומלץ (`pv_san`).
4. **שמירה (`PuzzleStore`):** החידות נשמרות ב-`data/puzzles.db` עם מפתח ייחודי `(game_url, move_number, player_color)` כך שהרצה חוזרת על אותו יום לא תיצור כפילויות.

---

## 4. המייל היומי וקובץ ה-HTML העצמאי

- בעת הרצת `main.py run`:
  - נבנה מייל HTML בעברית (`dir="rtl"`) הכולל סיכום כמות המשחקים והטעויות, תרשימי לוח של כל חידה, כפתור **פתח ב-Lichess** וכפתור **פתח במאמן המקומי**.
  - מצורף קובץ עצמאי בשם `puzzles_YYYY-MM-DD.html` (כצירוף `application/octet-stream` כדי שג'ימייל יוריד אותו ישירות בלי שגיאת תצוגה מקדימה), ונשמר עותק גם ב-`data/exports/puzzles_YYYY-MM-DD.html`.
- קובץ ה-HTML העצמאי:
  - פועל **בכל מחשב או סמארטפון** ישירות בדפדפן, גם בלי שרת רץ.
  - שומר התקדמות פתרון מקומית בדפדפן (`localStorage`).
  - כולל לוח מוגדל (`min(94vw, 660px)`), כפתור **`❌ הצג את הטעות שלי`** (הדגשה באדום + הסבר), כפתור **`✅ הפתרון הכי נכון`** (הדגשה בירוק + הסבר), **`💡 רמז`** ו-**`🔄 איפוס`**.

---

## 5. פקודות CLI (מתוך תיקיית הפרויקט)

```powershell
# התקנת/עדכון Stockfish ידנית
.\.venv\Scripts\python.exe main.py setup-stockfish

# שליחת מייל בדיקה
.\.venv\Scripts\python.exe main.py test-email

# ניתוח המשחקים מאתמול ושליחת המייל + קובץ HTML מצורף
.\.venv\Scripts\python.exe main.py run

# ניתוח של תאריך ספציפי ללא שליחת מייל
.\.venv\Scripts\python.exe main.py run --date 2026-12-10 --no-email

# הפעלת שרת האימון המקומי (http://127.0.0.1:8765)
.\.venv\Scripts\python.exe main.py serve
```

### נתיבי ה-API של השרת המקומי (`src/web.py`)
- `GET /` — דף האימון הראשי (`templates/index.html`)
- `GET /api/dates` — רשימת תאריכים שמורים וכמות חידות שנפתרו
- `GET /api/puzzles?date=YYYY-MM-DD` — החידות לתאריך (ללא חשיפת הפתרון לפני פתירה)
- `POST /api/puzzles/<id>/attempt` — בדיקת מהלך (`{"move_uci": "..."}`) ועדכון ניסיונות/פתרון
- `GET /api/puzzles/<id>/hint` — החזרת משבצת המוצא של הכלי הנכון
- `POST /api/puzzles/<id>/mistake` — החזרת העמדה אחרי הטעות וההסבר
- `POST /api/puzzles/<id>/reveal` — חשיפת המהלך הטוב ביותר וההסבר

---

## 6. תזמון יומי ב-Windows (PowerShell)

### עם הרשאות מנהל (Run as Administrator)
```powershell
cd C:\Users\dorde\.gemini\antigravity\scratch\chess-puzzle-trainer
powershell -ExecutionPolicy Bypass -File .\setup_scheduler.ps1 -DailyTime "08:00"
```

### ללא הרשאות מנהל (עבור המשתמש הנוכחי בלבד)
```powershell
schtasks /Create /SC DAILY /TN "ChessPuzzleTrainer-DailyFetch" /TR "`"C:\Users\dorde\.gemini\antigravity\scratch\chess-puzzle-trainer\.venv\Scripts\python.exe`" `"C:\Users\dorde\.gemini\antigravity\scratch\chess-puzzle-trainer\main.py`" run" /ST 08:00 /F
```

### בדיקה והרצה ידנית של המשימה
```powershell
Get-ScheduledTask -TaskName "ChessPuzzleTrainer*"
Get-ScheduledTaskInfo -TaskName "ChessPuzzleTrainer-DailyFetch"
Start-ScheduledTask -TaskName "ChessPuzzleTrainer-DailyFetch"
```

---

## 7. פתרון תקלות נפוצות

- **`127.0.0.1 refused to connect` בלחיצה על המאמן המקומי:** השרת המקומי אינו רץ. הפעל `.\.venv\Scripts\python.exe main.py serve` (או פתח את קובץ ה-`puzzles_YYYY-MM-DD.html` המצורף למייל).
- **`Gmail Temporary error ()` בפתיחת הקובץ המצורף:** לחץ על אייקון **ההורדה (↓)** על הקובץ המצורף ופתח את הקובץ שירד בדפדפן.
- **`Access is denied` בעת רישום משימה מתוזמנת:** פתח PowerShell כ-**Run as administrator** או השתמש בפקודת `schtasks` המופיעה בסעיף 6.
