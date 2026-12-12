from __future__ import annotations

import argparse
import sys

from src.analyzer import analyze_games
from src.chesscom import fetch_games_for_date, get_target_date
from src.config import load_config
from src.mailer import build_digest_html, send_email
from src.standalone_html import build_standalone_html
from src.stockfish_setup import ensure_stockfish
from src.storage import PuzzleStore
from src.web import create_app


def cmd_setup_stockfish() -> int:
    config = load_config()
    path = ensure_stockfish(config.stockfish_path, config.bin_dir)
    print(f"Stockfish ready at: {path}")
    return 0


def cmd_run(explicit_date: str | None, no_email: bool) -> int:
    config = load_config()
    if not config.chesscom_username:
        print(
            "Error: CHESSCOM_USERNAME is not set. Copy .env.example to .env and configure it.",
            file=sys.stderr,
        )
        return 1

    target_date, tz = get_target_date(config.timezone, explicit_date)
    date_str = target_date.isoformat()
    print(f"Fetching Chess.com games for {config.chesscom_username} on {date_str}...")

    games = fetch_games_for_date(
        username=config.chesscom_username,
        user_agent=config.chesscom_user_agent,
        target_date=target_date,
        tz=tz,
    )
    print(f"Found {len(games)} standard chess game(s) on {date_str}.")

    store = PuzzleStore(config.db_path)
    if games:
        stockfish_path = ensure_stockfish(config.stockfish_path, config.bin_dir)
        candidates = analyze_games(
            games=games,
            stockfish_path=stockfish_path,
            puzzle_date=date_str,
            config=config,
        )
        inserted = store.save_puzzles(candidates)
        print(
            f"Analysis complete: {len(candidates)} puzzle(s) detected, {inserted} new puzzle(s) saved."
        )
    else:
        print("No games to analyze.")

    puzzles = store.get_puzzles_by_date(date_str)

    if not no_email:
        if not games and not puzzles:
            print("Skipping email because no games were played on this date.")
            return 0
        html_body = build_digest_html(
            puzzle_date=date_str,
            games_count=len(games),
            puzzles=puzzles,
            config=config,
        )
        subject = (
            f"חידות שחמט יומיות ({date_str}): {len(puzzles)} חידות מתוך {len(games)} משחקים"
        )
        attachment_name = f"puzzles_{date_str}.html" if puzzles else None
        attachment_body = (
            build_standalone_html(date_str, puzzles) if puzzles else None
        )
        if attachment_name and attachment_body is not None:
            export_dir = config.db_path.parent / "exports"
            export_dir.mkdir(parents=True, exist_ok=True)
            (export_dir / attachment_name).write_text(
                attachment_body, encoding="utf-8"
            )
        send_email(
            subject,
            html_body,
            config,
            attachment_filename=attachment_name,
            attachment_content=attachment_body,
        )
        print(f"Email digest sent to {config.email_to}.")

    return 0


def cmd_test_email() -> int:
    config = load_config()
    html_body = build_digest_html(
        puzzle_date="test",
        games_count=0,
        puzzles=[],
        config=config,
    )
    send_email("Chess Puzzle Trainer - Test Email", html_body, config)
    print(f"Test email sent to {config.email_to}.")
    return 0


def cmd_serve() -> int:
    config = load_config()
    app = create_app(config)
    print(f"Starting Puzzle Trainer at http://{config.trainer_host}:{config.trainer_port}")
    app.run(host=config.trainer_host, port=config.trainer_port, debug=False)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Daily Chess.com Blunder/Mistake/Miss Puzzle Trainer"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_p = subparsers.add_parser("run", help="Fetch yesterday's games, analyze, and email puzzles")
    run_p.add_argument("--date", help="Analyze a specific date (YYYY-MM-DD) instead of yesterday")
    run_p.add_argument("--no-email", action="store_true", help="Skip sending the email digest")

    subparsers.add_parser("setup-stockfish", help="Download and configure Stockfish")
    subparsers.add_parser("serve", help="Start the local interactive puzzle trainer web app")
    subparsers.add_parser("test-email", help="Send a test email to verify SMTP settings")

    args = parser.parse_args()
    if args.command == "setup-stockfish":
        return cmd_setup_stockfish()
    if args.command == "run":
        return cmd_run(args.date, args.no_email)
    if args.command == "serve":
        return cmd_serve()
    if args.command == "test-email":
        return cmd_test_email()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
