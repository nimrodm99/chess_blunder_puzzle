from __future__ import annotations

from email import encoders
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import html
import smtplib
from urllib.parse import quote
import chess

from .config import Config
from .storage import StoredPuzzle

PIECE_UNICODE = {
    "P": "♙",
    "N": "♘",
    "B": "♗",
    "R": "♖",
    "Q": "♕",
    "K": "♔",
    "p": "♟",
    "n": "♞",
    "b": "♝",
    "r": "♜",
    "q": "♛",
    "k": "♚",
}

CATEGORY_STYLES = {
    "blunder": ("#dc2626", "#fef2f2", "טעות גסה"),
    "miss": ("#d97706", "#fffbeb", "החמצה"),
    "mistake": ("#2563eb", "#eff6ff", "טעות"),
}


def _render_board_html(fen: str, orientation: str) -> str:
    """Render an email-safe HTML table chessboard oriented for white or black."""
    board = chess.Board(fen)
    ranks = range(7, -1, -1) if orientation == "white" else range(0, 8)
    files = range(0, 8) if orientation == "white" else range(7, -1, -1)

    rows_html = []
    for rank in ranks:
        cells = []
        for file in files:
            sq = chess.square(file, rank)
            is_light = (rank + file) % 2 == 1
            bg = "#f0d9b5" if is_light else "#b58863"
            piece = board.piece_at(sq)
            symbol = PIECE_UNICODE.get(piece.symbol(), "") if piece else ""
            color = "#111827" if (piece and piece.color == chess.BLACK) else "#ffffff"
            text_shadow = (
                "0 0 2px #000000, 0 1px 1px #000000"
                if (piece and piece.color == chess.WHITE)
                else "none"
            )
            cells.append(
                f'<td style="width:36px;height:36px;background:{bg};text-align:center;'
                f'vertical-align:middle;font-size:24px;line-height:36px;'
                f'color:{color};text-shadow:{text_shadow};padding:0;">{symbol}</td>'
            )
        rows_html.append("<tr>" + "".join(cells) + "</tr>")

    return (
        '<table role="presentation" dir="ltr" cellspacing="0" cellpadding="0" '
        'style="border-collapse:collapse;border:2px solid #4b5563;margin:12px 0;">'
        + "".join(rows_html)
        + "</table>"
    )


def build_digest_html(
    puzzle_date: str,
    games_count: int,
    puzzles: list[StoredPuzzle],
    config: Config,
) -> str:
    trainer_base = f"http://{config.trainer_host}:{config.trainer_port}"
    all_url = f"{trainer_base}/?date={quote(puzzle_date)}"

    blunders = sum(1 for p in puzzles if p.category == "blunder")
    misses = sum(1 for p in puzzles if p.category == "miss")
    mistakes = sum(1 for p in puzzles if p.category == "mistake")

    cards_html = []
    for idx, p in enumerate(puzzles, start=1):
        fg, bg, label = CATEGORY_STYLES.get(
            p.category, ("#374151", "#f3f4f6", p.category)
        )
        color_he = "לבן" if p.player_color == "white" else "שחור"
        board_html = _render_board_html(p.fen, p.player_color)
        solve_url = f"{trainer_base}/?date={quote(puzzle_date)}&puzzle={p.id}"
        lichess_fen = quote(p.fen.replace(" ", "_"), safe="_/")
        lichess_url = f"https://lichess.org/analysis/{lichess_fen}?color={p.player_color}"

        cards_html.append(
            f"""
            <div style="border:1px solid #e5e7eb;border-radius:10px;padding:16px;margin-bottom:18px;background:#ffffff;">
              <div style="margin-bottom:8px;">
                <span style="background:{bg};color:{fg};border:1px solid {fg};border-radius:999px;padding:2px 10px;font-size:11px;font-weight:700;margin-left:8px;">
                  {label}
                </span>
                <span style="font-weight:700;font-size:15px;color:#111827;" dir="ltr">
                  #{idx} &middot; {html.escape(p.white)} vs {html.escape(p.black)}
                </span>
              </div>
              <div style="font-size:13px;color:#4b5563;margin-bottom:6px;">
                שיחקת ב<strong>{color_he}</strong> &middot;
                מסע {p.move_number} &middot;
                המהלך ששיחקת: <code dir="ltr">{html.escape(p.played_move_san)}</code>
              </div>
              {board_html}
              <div style="margin-top:10px;">
                <a href="{lichess_url}" style="display:inline-block;background:#16a34a;color:#ffffff;text-decoration:none;font-weight:600;font-size:13px;padding:9px 16px;border-radius:6px;margin-left:8px;">
                  פתח ב-Lichess (מכל מכשיר)
                </a>
                <a href="{solve_url}" style="display:inline-block;background:#f3f4f6;color:#1f2937;text-decoration:none;font-weight:600;font-size:13px;padding:9px 14px;border-radius:6px;border:1px solid #d1d5db;">
                  פתח במאמן המקומי (במחשב זה)
                </a>
              </div>
            </div>
            """
        )

    if not puzzles:
        body_content = """
        <div style="background:#ecfdf5;border:1px solid #a7f3d0;border-radius:10px;padding:18px;color:#065f46;">
          <strong>משחק נקי!</strong> לא זוהו טעויות גסות, החמצות או טעויות במשחקים שלך מאתמול.
        </div>
        """
    else:
        body_content = f"""
        <div style="background:#eff6ff;border:1px solid #bfdbfe;border-radius:10px;padding:14px 16px;margin-bottom:18px;color:#1e3a8a;font-size:14px;line-height:1.5;">
          <strong>📱 לפתרון מכל מחשב או סמארטפון:</strong> פתח את הקובץ המצורף למייל
          (<code dir="ltr">puzzles_{html.escape(puzzle_date)}.html</code>) ישירות בדפדפן —
          כולל לוח גדול, כפתור <strong>הצג את הטעות שלי</strong>, כפתור <strong>הפתרון הכי נכון</strong> והסברים בעברית!
        </div>
        <div style="margin-bottom:20px;">
          <a href="{all_url}" style="display:inline-block;background:#111827;color:#ffffff;text-decoration:none;font-weight:700;font-size:14px;padding:12px 20px;border-radius:8px;">
            פתח במאמן המקומי ({len(puzzles)} חידות)
          </a>
        </div>
        {"".join(cards_html)}
        """

    return f"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<body style="margin:0;padding:0;background:#f9fafb;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;color:#111827;">
  <div style="max-width:640px;margin:24px auto;padding:0 16px;">
    <div style="background:#111827;color:#ffffff;padding:20px 24px;border-radius:12px 12px 0 0;">
      <h1 style="margin:0;font-size:20px;">♟️ חידות שחמט יומיות &middot; {html.escape(puzzle_date)}</h1>
      <p style="margin:6px 0 0;font-size:13px;color:#d1d5db;">
        נותחו {games_count} משחקים של <strong>{html.escape(config.chesscom_username)}</strong> &middot;
        {blunders} טעויות גסות &middot; {misses} החמצות &middot; {mistakes} טעויות
      </p>
    </div>
    <div style="background:#f3f4f6;padding:20px 24px;border-radius:0 0 12px 12px;">
      {body_content}
    </div>
  </div>
</body>
</html>"""


def send_email(
    subject: str,
    html_body: str,
    config: Config,
    attachment_filename: str | None = None,
    attachment_content: str | None = None,
) -> None:
    """Send an HTML email (with optional standalone HTML attachment) using SMTP."""
    if not all([config.smtp_host, config.smtp_user, config.smtp_password, config.email_to]):
        raise ValueError(
            "SMTP settings are incomplete. Please configure SMTP_HOST, SMTP_USER, SMTP_PASSWORD, and EMAIL_TO in .env."
        )

    sender = config.email_from or config.smtp_user
    msg = MIMEMultipart("mixed")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = config.email_to

    alt = MIMEMultipart("alternative")
    alt.attach(
        MIMEText(
            "פתח את המייל בתצוגת HTML או פתח את קובץ החידות המצורף בדפדפן.",
            "plain",
            "utf-8",
        )
    )
    alt.attach(MIMEText(html_body, "html", "utf-8"))
    msg.attach(alt)

    if attachment_filename and attachment_content is not None:
        part = MIMEApplication(
            attachment_content.encode("utf-8"),
            Name=attachment_filename,
        )
        part["Content-Disposition"] = f'attachment; filename="{attachment_filename}"'
        msg.attach(part)

    if config.smtp_port == 465:
        with smtplib.SMTP_SSL(config.smtp_host, config.smtp_port, timeout=30) as server:
            server.login(config.smtp_user, config.smtp_password)
            server.sendmail(sender, [config.email_to], msg.as_string())
    else:
        with smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=30) as server:
            server.starttls()
            server.login(config.smtp_user, config.smtp_password)
            server.sendmail(sender, [config.email_to], msg.as_string())
