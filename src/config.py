from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Config:
    chesscom_username: str
    chesscom_user_agent: str

    stockfish_path: str
    stockfish_depth: int
    stockfish_threads: int
    stockfish_hash_mb: int

    mistake_cp_loss: int
    blunder_cp_loss: int
    miss_best_eval_cp: int
    miss_cp_loss: int

    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    email_from: str
    email_to: str

    trainer_host: str
    trainer_port: int
    timezone: str

    db_path: Path
    bin_dir: Path


def load_config() -> Config:
    return Config(
        chesscom_username=os.getenv("CHESSCOM_USERNAME", "").strip(),
        chesscom_user_agent=os.getenv(
            "CHESSCOM_USER_AGENT", "ChessPuzzleTrainer/1.0"
        ).strip(),
        stockfish_path=os.getenv("STOCKFISH_PATH", "").strip(),
        stockfish_depth=int(os.getenv("STOCKFISH_DEPTH", "15")),
        stockfish_threads=int(os.getenv("STOCKFISH_THREADS", "2")),
        stockfish_hash_mb=int(os.getenv("STOCKFISH_HASH_MB", "128")),
        mistake_cp_loss=int(os.getenv("MISTAKE_CP_LOSS", "100")),
        blunder_cp_loss=int(os.getenv("BLUNDER_CP_LOSS", "200")),
        miss_best_eval_cp=int(os.getenv("MISS_BEST_EVAL_CP", "200")),
        miss_cp_loss=int(os.getenv("MISS_CP_LOSS", "120")),
        smtp_host=os.getenv("SMTP_HOST", "smtp.gmail.com").strip(),
        smtp_port=int(os.getenv("SMTP_PORT", "587")),
        smtp_user=os.getenv("SMTP_USER", "").strip(),
        smtp_password=os.getenv("SMTP_PASSWORD", "").strip(),
        email_from=os.getenv("EMAIL_FROM", "").strip(),
        email_to=os.getenv("EMAIL_TO", "").strip(),
        trainer_host=os.getenv("TRAINER_HOST", "127.0.0.1").strip(),
        trainer_port=int(os.getenv("TRAINER_PORT", "8765")),
        timezone=os.getenv("TIMEZONE", "").strip(),
        db_path=BASE_DIR / "data" / "puzzles.db",
        bin_dir=BASE_DIR / "bin",
    )
