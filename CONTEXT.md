# CONTEXT.md — Daily Chess.com Puzzle Trainer

This document is a complete technical handoff for AI coding agents and developers continuing work on this project.

---

## 1. Project Overview & Purpose
**Daily Chess.com Puzzle Trainer** is a Windows-first automated chess training pipeline built for a single player (`CHESSCOM_USERNAME` in `.env`). Every day at 08:00 AM (via Windows Task Scheduler), it:
1. Connects to the public Chess.com API (read-only, no Chess.com password required) and fetches all standard chess games played **yesterday** in the configured/local timezone.
2. Analyzes the player's moves using a locally installed **Stockfish** engine (`python-chess`).
3. Detects **blunders**, **misses**, and **mistakes**, and generates **plain-Hebrew tactical/positional explanations** (no numeric centipawn scores shown to the user).
4. Saves puzzles in a local SQLite database (`data/puzzles.db`) with deduplication.
5. Sends a **Hebrew (RTL) HTML email digest** via SMTP containing board diagrams, Lichess analysis links, local trainer links, and a **self-contained, mobile-friendly standalone HTML attachment** (`puzzles_YYYY-MM-DD.html`) that works on any computer or smartphone without running a server.
6. Also provides a local **Flask web app** (`http://127.0.0.1:8765`) for solving puzzles interactively on the host PC.

---

## 2. Tech Stack & Dependencies
- **Language & Runtime:** Python 3.14.7 (Windows, `.venv` in project root)
- **Key Libraries (`requirements.txt`):**
  - `chess>=1.10.0` (installed: `chess-2.0.0`) — PGN parsing, board state, legal moves, UCI/SAN conversion, Stockfish UCI communication.
  - `requests>=2.31.0` — Chess.com Published Data API & GitHub Stockfish release downloads.
  - `python-dotenv>=1.0.0` — `.env` configuration loading.
  - `flask>=3.0.0` (installed: `flask-3.1.3`) — Local interactive puzzle trainer server.
- **External Tools & APIs:**
  - **Stockfish** (`bin/stockfish.exe`) — Auto-downloaded from `official-stockfish/Stockfish` GitHub releases.
  - **Chess.com Published Data API** — `https://api.chess.com/pub/player/{username}/games/{YYYY}/{MM}` (requires `User-Agent` header; public/no auth).
  - **SMTP** — Gmail SMTP (`smtp.gmail.com:587` STARTTLS with App Password, or port `465` SSL).
- **Database:** SQLite (`data/puzzles.db`).
- **Repository:** `https://github.com/nimrodm99/chess_blunder_puzzle` (`main` branch).

---

## 3. Architecture & Directory Structure

### Data Flow
```text
Chess.com API (yesterday's games)
  -> src/chesscom.py (timezone & month-boundary filtering, rules == "chess")
  -> src/analyzer.py (Stockfish pre/post move eval -> blunder/miss/mistake + Hebrew tactical reasons)
  -> src/storage.py (SQLite data/puzzles.db, deduplicated by game_url + move_number + player_color)
  -> src/standalone_html.py (embeds puzzle JSON into templates/index.html -> puzzles_YYYY-MM-DD.html)
  -> src/mailer.py (Hebrew RTL email + MIMEApplication attachment)
  -> data/exports/puzzles_YYYY-MM-DD.html (local backup copy)
```

### Directory & File Breakdown
- `main.py` — CLI entry point (`run`, `serve`, `setup-stockfish`, `test-email`).
- `src/config.py` — `Config` dataclass & `load_config()` reading `.env`.
- `src/chesscom.py` — `get_target_date()`, `fetch_games_for_date()`. Handles UTC month-boundary spans (e.g., 1st of the month) and local timezone conversion.
- `src/stockfish_setup.py` — `find_stockfish()`, `download_stockfish()`, `ensure_stockfish()`. Automatically fetches the latest Windows x86_64 Stockfish release into `bin/stockfish.exe`.
- `src/analyzer.py` — `analyze_games()`, `_classify_error()`, `_explain_mistake_he()`, `_explain_best_he()`. Generates plain-Hebrew explanations based on hanging pieces, captures, checks, forks, forced mates, and material loss/gain along Stockfish PVs.
- `src/storage.py` — `PuzzleStore` managing `data/puzzles.db` (`puzzles` table with `ALTER TABLE` auto-migration for `mistake_pv_san`, `mistake_reason_he`, `best_reason_he`). Uses `@contextmanager` `_connect()` to ensure SQLite connections are closed on Windows.
- `src/standalone_html.py` — `build_standalone_html()` injects `EMBEDDED_DATA` JSON into `templates/index.html` so the exact same UI runs serverless in any browser/smartphone using `localStorage` for solved state.
- `src/mailer.py` — `build_digest_html()` (Hebrew RTL email with inline Unicode HTML chessboards) and `send_email()` (attaches `puzzles_YYYY-MM-DD.html` via `MIMEApplication` to prevent Gmail's broken HTML previewer `Temporary error ()`).
- `src/web.py` — Flask app (`create_app()`) serving `/` and JSON endpoints:
  - `GET /api/dates`
  - `GET /api/puzzles?date=YYYY-MM-DD` (withholds `best_move_uci` until solved)
  - `POST /api/puzzles/<id>/attempt`
  - `GET /api/puzzles/<id>/hint`
  - `POST /api/puzzles/<id>/mistake`
  - `POST /api/puzzles/<id>/reveal`
- `templates/index.html` — Shared frontend (Hebrew RTL, `min(94vw, 660px)` responsive board, mobile-friendly buttons, `הצג את הטעות שלי` [red], `הפתרון הכי נכון` [green], `רמז`, `איפוס`, promotion modal). Supports both live Flask mode (`EMBEDDED_DATA = null`) and standalone mode (`EMBEDDED_DATA = {...}`).
- `setup_scheduler.ps1` — Registers Windows Task Scheduler tasks `ChessPuzzleTrainer-DailyFetch` (daily at `08:00`) and `ChessPuzzleTrainer-WebServer` (at logon).
- `DOCS.md` / `README.md` — Hebrew detailed docs (`DOCS.md`) and English quickstart (`README.md`).

---

## 4. Setup, Environment & Run Commands

### Required `.env` Variables (see `.env.example`)
- `CHESSCOM_USERNAME`, `CHESSCOM_USER_AGENT`
- `STOCKFISH_PATH` (optional; blank uses `bin/stockfish.exe`), `STOCKFISH_DEPTH`, `STOCKFISH_THREADS`, `STOCKFISH_HASH_MB`
- `MISTAKE_CP_LOSS`, `BLUNDER_CP_LOSS`, `MISS_BEST_EVAL_CP`, `MISS_CP_LOSS`
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`, `EMAIL_TO`
- `TRAINER_HOST`, `TRAINER_PORT`
- `TIMEZONE` (optional IANA timezone; blank uses Windows local timezone)

### Installation & CLI Commands (PowerShell)
```powershell
cd C:\Users\dorde\.gemini\antigravity\scratch\chess-puzzle-trainer

# Install dependencies (already installed in .venv)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Download Stockfish (already in bin\stockfish.exe)
.\.venv\Scripts\python.exe main.py setup-stockfish

# Run daily fetch + Stockfish analysis + send Hebrew email & HTML attachment
.\.venv\Scripts\python.exe main.py run

# Analyze a specific date without sending email
.\.venv\Scripts\python.exe main.py run --date 2026-12-10 --no-email

# Send test email
.\.venv\Scripts\python.exe main.py test-email

# Start local interactive trainer (http://127.0.0.1:8765)
.\.venv\Scripts\python.exe main.py serve
```

### Windows Task Scheduler
- **With Admin:** `powershell -ExecutionPolicy Bypass -File .\setup_scheduler.ps1 -DailyTime "08:00"`
- **Without Admin (daily fetch only):** `schtasks /Create /SC DAILY /TN "ChessPuzzleTrainer-DailyFetch" /TR '"C:\Users\dorde\.gemini\antigravity\scratch\chess-puzzle-trainer\.venv\Scripts\python.exe" "C:\Users\dorde\.gemini\antigravity\scratch\chess-puzzle-trainer\main.py" run' /ST 08:00 /F`

---

## 5. Coding Rules & Conventions
- **UI & User-Facing Text Language:** All user-facing text in emails, the web UI (`templates/index.html`), and explanations (`src/analyzer.py`, `src/storage.py`) must be in **Hebrew (`lang="he" dir="rtl"`)**. Keep chess board grid `dir="ltr"` and algebraic move notation `dir="ltr"`.
- **No Numeric Engine Scores in UI:** The user explicitly requested **no numeric centipawn evaluations** (e.g., `+4.11`, `-1.84`, `אובדן של X רגלים`) in status messages or explanations. Explanations must be plain-Hebrew tactical/positional reasoning only.
- **Single Shared Frontend Template:** `templates/index.html` must remain compatible with both Flask API mode (`EMBEDDED_DATA = null`) and standalone HTML export mode (`src/standalone_html.py`). Avoid external CDN JS dependencies so the standalone file works offline and inside mobile `content://` viewers.
- **Mobile-First Sizing:** Board uses `min(94vw, 660px)`, buttons have `min-height: 44px`, and `touch-action: manipulation` is set.
- **Gmail Attachment Compatibility:** Attach standalone HTML using `MIMEApplication` (`application/octet-stream`), not `text/html`, to avoid Gmail's `Temporary error ()` previewer failure.
- **Security:** `.env`, `.venv/`, `bin/`, and `data/` are gitignored in `.gitignore` and must never be committed.
- **Windows SQLite Handling:** Always close SQLite connections explicitly (`@contextmanager` in `PuzzleStore._connect()`).

---

## 6. Current Status & Recent Changes
- **Working & Verified:**
  - Full pipeline tested against live Chess.com games (`chessrelax42`, 5 games on `2026-12-10` -> 27 puzzles saved) and synthetic PGNs.
  - Plain-Hebrew tactical explanations (`31c3b53`) verified with Stockfish and pushed to `https://github.com/nimrodm99/chess_blunder_puzzle`.
  - Mobile standalone HTML confirmed working on Android (`content://` viewer).
- **Known Edge Cases / Notes:**
  - **Existing DB rows:** Puzzles saved in `data/puzzles.db` prior to commit `31c3b53` have empty `mistake_reason_he` / `best_reason_he` columns and fall back to generic Hebrew explanations in `PuzzleStore._row_to_puzzle()`. Newly analyzed games receive full tactical explanations.
  - **Local Server Process:** `main.py serve` is not currently running as a background daemon; start it manually or register `ChessPuzzleTrainer-WebServer` via `setup_scheduler.ps1` (as Administrator).
  - **Task Scheduler Permissions:** Running `setup_scheduler.ps1` without Administrator privileges fails with `Access is denied` on `AtLogOn`; use Admin PowerShell or `schtasks /Create` for the current user.

---

## 7. Next Steps / Roadmap
1. **Multi-Move Puzzle Sequences:** Currently puzzles validate only the first best move (`best_move_uci`). Extending `templates/index.html` and `src/analyzer.py` to play out opponent responses along `pv` for 2–3 move tactical combinations would deepen training.
2. **Richer Hebrew Tactical Motif Detection:** Add explicit detection in `src/analyzer.py` for pins, skewers, discovered attacks, and back-rank weaknesses to make Hebrew explanations even more specific.
3. **Optional DB Backfill Command:** Add a CLI subcommand (e.g. `main.py backfill-reasons`) to re-evaluate existing `data/puzzles.db` rows that lack detailed `mistake_reason_he` / `best_reason_he`.
4. **Update `README.md`:** Sync the English `README.md` with the newer standalone HTML export, Hebrew UI, and `DOCS.md` reference.
