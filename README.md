# Daily Chess.com Puzzle Trainer

Automatically fetches your Chess.com games from yesterday, analyzes them with Stockfish to find your **blunders**, **misses**, and **mistakes**, emails you a daily puzzle digest, and lets you solve them on an interactive local chessboard.

## Setup

1. **Configure `.env`**:
   Copy `.env.example` to `.env` and fill in your details:
   - `CHESSCOM_USERNAME`: Your Chess.com username
   - `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_TO`: Your email credentials (for Gmail, create an [App Password](https://myaccount.google.com/apppasswords))

2. **Download Stockfish**:
   ```powershell
   .\.venv\Scripts\python.exe main.py setup-stockfish
   ```
   *(Also runs automatically on the first `run` if Stockfish is not yet installed.)*

3. **Test your configuration**:
   ```powershell
   # Test email delivery
   .\.venv\Scripts\python.exe main.py test-email

   # Run analysis for yesterday (or a specific date) without emailing
   .\.venv\Scripts\python.exe main.py run --no-email
   .\.venv\Scripts\python.exe main.py run --date 2026-12-10 --no-email
   ```

4. **Start the interactive puzzle trainer**:
   ```powershell
   .\.venv\Scripts\python.exe main.py serve
   ```
   Then open `http://127.0.0.1:8765` in your browser.

5. **Enable Daily Windows Task Scheduler**:
   Run PowerShell in the project folder:
   ```powershell
   .\setup_scheduler.ps1 -DailyTime "08:00"
   ```
   This registers:
   - `ChessPuzzleTrainer-DailyFetch`: Runs `main.py run` every day at 08:00 AM.
   - `ChessPuzzleTrainer-WebServer`: Starts the local puzzle trainer silently at Windows logon so links in your email work immediately.
