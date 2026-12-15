from __future__ import annotations

from contextlib import contextmanager
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator

from .analyzer import PuzzleCandidate


@dataclass
class StoredPuzzle:
    id: int
    puzzle_date: str
    game_url: str
    white: str
    black: str
    player_color: str
    time_control: str
    played_at: str
    move_number: int
    fen: str
    played_move_uci: str
    played_move_san: str
    best_move_uci: str
    best_move_san: str
    pv_san: str
    category: str
    cp_loss: int
    best_eval: str
    played_eval: str
    mistake_pv_san: str
    mistake_reason_he: str
    best_reason_he: str
    solved: bool
    attempts: int
    solved_at: str | None


class PuzzleStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS puzzles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    puzzle_date TEXT NOT NULL,
                    game_url TEXT NOT NULL,
                    white TEXT NOT NULL,
                    black TEXT NOT NULL,
                    player_color TEXT NOT NULL,
                    time_control TEXT NOT NULL,
                    played_at TEXT NOT NULL,
                    move_number INTEGER NOT NULL,
                    fen TEXT NOT NULL,
                    played_move_uci TEXT NOT NULL,
                    played_move_san TEXT NOT NULL,
                    best_move_uci TEXT NOT NULL,
                    best_move_san TEXT NOT NULL,
                    pv_san TEXT NOT NULL,
                    category TEXT NOT NULL,
                    cp_loss INTEGER NOT NULL,
                    best_eval TEXT NOT NULL,
                    played_eval TEXT NOT NULL,
                    mistake_pv_san TEXT NOT NULL DEFAULT '',
                    mistake_reason_he TEXT NOT NULL DEFAULT '',
                    best_reason_he TEXT NOT NULL DEFAULT '',
                    solved INTEGER NOT NULL DEFAULT 0,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    solved_at TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(game_url, move_number, player_color)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_puzzles_date ON puzzles(puzzle_date)"
            )
            existing_cols = {
                r["name"]
                for r in conn.execute("PRAGMA table_info(puzzles)").fetchall()
            }
            for col in ("mistake_pv_san", "mistake_reason_he", "best_reason_he"):
                if col not in existing_cols:
                    conn.execute(
                        f"ALTER TABLE puzzles ADD COLUMN {col} TEXT NOT NULL DEFAULT ''"
                    )

    def save_puzzles(self, candidates: Iterable[PuzzleCandidate]) -> int:
        """Insert new puzzles, ignoring duplicates. Returns count of newly inserted rows."""
        now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        inserted = 0
        with self._connect() as conn:
            for p in candidates:
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO puzzles (
                        puzzle_date, game_url, white, black, player_color,
                        time_control, played_at, move_number, fen,
                        played_move_uci, played_move_san,
                        best_move_uci, best_move_san, pv_san,
                        category, cp_loss, best_eval, played_eval,
                        mistake_pv_san, mistake_reason_he, best_reason_he,
                        created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        p.puzzle_date,
                        p.game_url,
                        p.white,
                        p.black,
                        p.player_color,
                        p.time_control,
                        p.played_at,
                        p.move_number,
                        p.fen,
                        p.played_move_uci,
                        p.played_move_san,
                        p.best_move_uci,
                        p.best_move_san,
                        p.pv_san,
                        p.category,
                        p.cp_loss,
                        p.best_eval,
                        p.played_eval,
                        p.mistake_pv_san,
                        p.mistake_reason_he,
                        p.best_reason_he,
                        now_iso,
                    ),
                )
                if cur.rowcount > 0:
                    inserted += 1
        return inserted

    @staticmethod
    def _row_to_puzzle(row: sqlite3.Row) -> StoredPuzzle:
        best_eval = row["best_eval"]
        played_eval = row["played_eval"]
        cp_loss = row["cp_loss"]
        pv_san = row["pv_san"]
        mistake_reason_he = row["mistake_reason_he"] or (
            "המהלך מחליש את העמדה ומאפשר ליריב לקחת יוזמה או להרוויח יתרון."
        )
        best_reason_he = row["best_reason_he"] or (
            "זהו המהלך החזק ביותר בעמדה ששומר על ההגנה ומייצר איומים על היריב."
        )
        return StoredPuzzle(
            id=row["id"],
            puzzle_date=row["puzzle_date"],
            game_url=row["game_url"],
            white=row["white"],
            black=row["black"],
            player_color=row["player_color"],
            time_control=row["time_control"],
            played_at=row["played_at"],
            move_number=row["move_number"],
            fen=row["fen"],
            played_move_uci=row["played_move_uci"],
            played_move_san=row["played_move_san"],
            best_move_uci=row["best_move_uci"],
            best_move_san=row["best_move_san"],
            pv_san=pv_san,
            category=row["category"],
            cp_loss=cp_loss,
            best_eval=best_eval,
            played_eval=played_eval,
            mistake_pv_san=row["mistake_pv_san"],
            mistake_reason_he=mistake_reason_he,
            best_reason_he=best_reason_he,
            solved=bool(row["solved"]),
            attempts=row["attempts"],
            solved_at=row["solved_at"],
        )

    def get_puzzles_by_date(self, puzzle_date: str) -> list[StoredPuzzle]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM puzzles
                WHERE puzzle_date = ?
                ORDER BY played_at ASC, move_number ASC
                """,
                (puzzle_date,),
            ).fetchall()
        seen: set[tuple[str, str]] = set()
        result: list[StoredPuzzle] = []
        for r in rows:
            p = self._row_to_puzzle(r)
            key = (p.game_url, p.best_move_uci)
            if key in seen:
                continue
            seen.add(key)
            result.append(p)
        return result

    def get_puzzle(self, puzzle_id: int) -> StoredPuzzle | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM puzzles WHERE id = ?", (puzzle_id,)
            ).fetchone()
        return self._row_to_puzzle(row) if row else None

    def get_available_dates(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    puzzle_date,
                    COUNT(*) AS total,
                    SUM(solved) AS solved_count
                FROM puzzles
                GROUP BY puzzle_date
                ORDER BY puzzle_date DESC
                """
            ).fetchall()
        return [
            {
                "puzzle_date": r["puzzle_date"],
                "total": r["total"],
                "solved_count": r["solved_count"] or 0,
            }
            for r in rows
        ]

    def record_attempt(self, puzzle_id: int, is_correct: bool) -> StoredPuzzle | None:
        now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as conn:
            if is_correct:
                conn.execute(
                    """
                    UPDATE puzzles
                    SET attempts = attempts + 1,
                        solved = 1,
                        solved_at = COALESCE(solved_at, ?)
                    WHERE id = ?
                    """,
                    (now_iso, puzzle_id),
                )
            else:
                conn.execute(
                    "UPDATE puzzles SET attempts = attempts + 1 WHERE id = ?",
                    (puzzle_id,),
                )
        return self.get_puzzle(puzzle_id)
