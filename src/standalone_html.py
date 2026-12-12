from __future__ import annotations

import json
from pathlib import Path
import chess

from .storage import StoredPuzzle

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "templates" / "index.html"


def build_standalone_html(puzzle_date: str, puzzles: list[StoredPuzzle]) -> str:
    """Build a self-contained mobile-friendly Hebrew HTML puzzle trainer file."""
    template = TEMPLATE_PATH.read_text(encoding="utf-8")

    items = []
    for p in puzzles:
        board = chess.Board(p.fen)
        legal_moves = [m.uci() for m in board.legal_moves]

        best_board = board.copy()
        best_board.push_uci(p.best_move_uci)

        mistake_board = board.copy()
        mistake_board.push_uci(p.played_move_uci)

        items.append(
            {
                "id": p.id,
                "puzzle_date": p.puzzle_date,
                "game_url": p.game_url,
                "white": p.white,
                "black": p.black,
                "player_color": p.player_color,
                "time_control": p.time_control,
                "played_at": p.played_at,
                "move_number": p.move_number,
                "fen": p.fen,
                "played_move_uci": p.played_move_uci,
                "played_move_san": p.played_move_san,
                "best_move_uci": p.best_move_uci,
                "best_move_san": p.best_move_san,
                "pv_san": p.pv_san,
                "category": p.category,
                "cp_loss": p.cp_loss,
                "best_eval": p.best_eval,
                "played_eval": p.played_eval,
                "mistake_reason_he": p.mistake_reason_he,
                "best_reason_he": p.best_reason_he,
                "legal_moves": legal_moves,
                "solution_fen": best_board.fen(),
                "mistake_fen": mistake_board.fen(),
                "solved": False,
            }
        )

    embedded_json = json.dumps(
        {"date": puzzle_date, "puzzles": items},
        ensure_ascii=False,
    )
    # Prevent closing script tag injection just in case
    embedded_json = embedded_json.replace("</", "<\\/")

    return template.replace(
        "const EMBEDDED_DATA = null;",
        f"const EMBEDDED_DATA = {embedded_json};",
        1,
    )
