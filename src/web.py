from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import chess
from flask import Flask, jsonify, render_template, request

from .config import Config
from .storage import PuzzleStore

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


def create_app(config: Config) -> Flask:
    app = Flask(__name__, template_folder=str(TEMPLATES_DIR))
    store = PuzzleStore(config.db_path)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/dates")
    def api_dates():
        return jsonify({"dates": store.get_available_dates()})

    @app.get("/api/puzzles")
    def api_puzzles():
        dates = store.get_available_dates()
        target_date = request.args.get("date")
        if not target_date and dates:
            target_date = dates[0]["puzzle_date"]

        if not target_date:
            return jsonify({"date": None, "puzzles": []})

        puzzles = store.get_puzzles_by_date(target_date)
        payload = []
        for p in puzzles:
            board = chess.Board(p.fen)
            legal_moves = [m.uci() for m in board.legal_moves]
            item = {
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
                "category": p.category,
                "cp_loss": p.cp_loss,
                "solved": p.solved,
                "attempts": p.attempts,
                "legal_moves": legal_moves,
            }
            if p.solved:
                after = board.copy()
                after.push_uci(p.best_move_uci)
                item.update(
                    {
                        "best_move_uci": p.best_move_uci,
                        "best_move_san": p.best_move_san,
                        "pv_san": p.pv_san,
                        "best_eval": p.best_eval,
                        "played_eval": p.played_eval,
                        "best_reason_he": p.best_reason_he,
                        "mistake_reason_he": p.mistake_reason_he,
                        "solution_fen": after.fen(),
                    }
                )
            payload.append(item)

        return jsonify({"date": target_date, "puzzles": payload})

    @app.post("/api/puzzles/<int:puzzle_id>/attempt")
    def api_attempt(puzzle_id: int):
        puzzle = store.get_puzzle(puzzle_id)
        if not puzzle:
            return jsonify({"error": "Puzzle not found"}), 404

        data = request.get_json(silent=True) or {}
        move_uci = str(data.get("move_uci", "")).strip().lower()

        board = chess.Board(puzzle.fen)
        try:
            move = chess.Move.from_uci(move_uci)
        except ValueError:
            return jsonify({"error": "Invalid UCI move"}), 400

        if move not in board.legal_moves:
            return jsonify({"error": "Illegal move"}), 400

        is_correct = move_uci == puzzle.best_move_uci.lower()
        updated = store.record_attempt(puzzle_id, is_correct)

        if is_correct:
            board.push(move)
            return jsonify(
                {
                    "correct": True,
                    "attempts": updated.attempts if updated else puzzle.attempts + 1,
                    "best_move_uci": puzzle.best_move_uci,
                    "best_move_san": puzzle.best_move_san,
                    "pv_san": puzzle.pv_san,
                    "best_eval": puzzle.best_eval,
                    "played_eval": puzzle.played_eval,
                    "best_reason_he": puzzle.best_reason_he,
                    "mistake_reason_he": puzzle.mistake_reason_he,
                    "solution_fen": board.fen(),
                }
            )

        played_san = board.san(move)
        return jsonify(
            {
                "correct": False,
                "attempts": updated.attempts if updated else puzzle.attempts + 1,
                "message": f"{played_san} is not the best move. Try again!",
            }
        )

    @app.get("/api/puzzles/<int:puzzle_id>/hint")
    def api_hint(puzzle_id: int):
        puzzle = store.get_puzzle(puzzle_id)
        if not puzzle:
            return jsonify({"error": "Puzzle not found"}), 404
        return jsonify({"from_square": puzzle.best_move_uci[:2]})

    @app.post("/api/puzzles/<int:puzzle_id>/reveal")
    def api_reveal(puzzle_id: int):
        puzzle = store.get_puzzle(puzzle_id)
        if not puzzle:
            return jsonify({"error": "Puzzle not found"}), 404
        board = chess.Board(puzzle.fen)
        board.push_uci(puzzle.best_move_uci)
        return jsonify(
            {
                "best_move_uci": puzzle.best_move_uci,
                "best_move_san": puzzle.best_move_san,
                "pv_san": puzzle.pv_san,
                "best_eval": puzzle.best_eval,
                "played_eval": puzzle.played_eval,
                "best_reason_he": puzzle.best_reason_he,
                "mistake_reason_he": puzzle.mistake_reason_he,
                "solution_fen": board.fen(),
            }
        )

    @app.post("/api/puzzles/<int:puzzle_id>/mistake")
    def api_mistake(puzzle_id: int):
        puzzle = store.get_puzzle(puzzle_id)
        if not puzzle:
            return jsonify({"error": "Puzzle not found"}), 404
        board = chess.Board(puzzle.fen)
        board.push_uci(puzzle.played_move_uci)
        return jsonify(
            {
                "played_move_uci": puzzle.played_move_uci,
                "played_move_san": puzzle.played_move_san,
                "played_eval": puzzle.played_eval,
                "best_eval": puzzle.best_eval,
                "category": puzzle.category,
                "mistake_reason_he": puzzle.mistake_reason_he,
                "mistake_fen": board.fen(),
            }
        )

    return app
