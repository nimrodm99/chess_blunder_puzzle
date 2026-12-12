from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
import chess
import chess.engine
import chess.pgn

from .chesscom import ChessComGame
from .config import Config


@dataclass
class PuzzleCandidate:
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
    category: str  # "blunder" | "miss" | "mistake"
    cp_loss: int
    best_eval: str
    played_eval: str
    mistake_pv_san: str
    mistake_reason_he: str
    best_reason_he: str


PIECE_NAMES_HE = {
    chess.PAWN: "רגלי",
    chess.KNIGHT: "פרש",
    chess.BISHOP: "רץ",
    chess.ROOK: "צריח",
    chess.QUEEN: "מלכה",
    chess.KING: "מלך",
}


def _explain_mistake_he(
    board_before: chess.Board,
    after_mistake: chess.Board,
    played_move: chess.Move,
    best_is_mate: bool,
    best_cp: int,
    played_is_mate: bool,
    played_cp: int,
    best_eval_str: str,
    played_eval_str: str,
    mistake_pv: list[chess.Move],
    mistake_pv_san: str,
) -> str:
    reasons: list[str] = []
    cp_loss = max(0, best_cp - played_cp)
    pawn_loss = cp_loss / 100.0

    if best_is_mate and best_cp > 0 and not (played_is_mate and played_cp > 0):
        reasons.append("החמצת מט כפוי שהיה זמין בעמדה")

    if played_is_mate and played_cp < 0:
        reasons.append("המהלך מאפשר ליריב לבצע מט כפוי")
    elif mistake_pv:
        opp_first = mistake_pv[0]
        if opp_first in after_mistake.legal_moves:
            opp_san = after_mistake.san(opp_first)
            if after_mistake.is_capture(opp_first):
                captured = after_mistake.piece_at(opp_first.to_square)
                if captured:
                    piece_he = PIECE_NAMES_HE.get(captured.piece_type, "כלי")
                    reasons.append(f"המהלך מאפשר ליריב להכות את ה{piece_he} עם {opp_san}")
                else:
                    reasons.append(f"המהלך מאפשר ליריב הכאה חזקה עם {opp_san}")
            temp = after_mistake.copy()
            temp.push(opp_first)
            if temp.is_check():
                reasons.append(f"היריב מגיב בשח ({opp_san}) ותופס יוזמה")

    reasons.append(
        f"הערכת העמדה ירדה מ-{best_eval_str} ל-{played_eval_str} (אובדן של כ-{pawn_loss:.1f} רגלים)"
    )
    if mistake_pv_san:
        reasons.append(f"המשך הענישה של היריב: {mistake_pv_san}")

    return ". ".join(reasons) + "."


def _explain_best_he(
    board_before: chess.Board,
    best_move: chess.Move,
    best_is_mate: bool,
    best_cp: int,
    best_eval_str: str,
    pv_san: str,
) -> str:
    reasons: list[str] = []
    after_best = board_before.copy()
    after_best.push(best_move)

    if after_best.is_checkmate():
        reasons.append("המהלך מנחית מט מיידי!")
    elif best_is_mate and best_cp > 0:
        reasons.append(f"המהלך כופה מט ({best_eval_str})")
    else:
        if board_before.is_capture(best_move):
            captured = board_before.piece_at(best_move.to_square)
            if captured:
                piece_he = PIECE_NAMES_HE.get(captured.piece_type, "כלי")
                reasons.append(f"מכה את ה{piece_he} של היריב")
            else:
                reasons.append("מבצע הכאה משתלמת")
        if best_move.promotion:
            promo_he = PIECE_NAMES_HE.get(best_move.promotion, "כלי")
            reasons.append(f"מכתיר רגלי ל{promo_he}")
        if after_best.is_check():
            reasons.append("נותן שח ליריב ומגביל את אפשרויות ההגנה שלו")

    reasons.append(f"שומר על ההערכה הטובה ביותר בעמדה ({best_eval_str})")
    if pv_san:
        reasons.append(f"המשך מומלץ: {pv_san}")

    return ". ".join(reasons) + "."


def _score_to_cp(score: chess.engine.PovScore, color: chess.Color) -> tuple[int, bool, str]:
    """Return (centipawns_from_color_perspective, is_mate, human_readable_eval)."""
    pov = score.pov(color)
    if pov.is_mate():
        mate_in = pov.mate()
        assert mate_in is not None
        if mate_in > 0:
            cp = 10000 - min(mate_in, 50) * 100
            return cp, True, f"M{mate_in}"
        cp = -10000 + min(abs(mate_in), 50) * 100
        return cp, True, f"-M{abs(mate_in)}"

    cp = pov.score(mate_score=10000)
    assert cp is not None
    return cp, False, f"{cp / 100:+.2f}"


def _format_pv_san(board: chess.Board, pv: list[chess.Move], max_moves: int = 5) -> str:
    temp = board.copy()
    sans: list[str] = []
    for move in pv[:max_moves]:
        if move not in temp.legal_moves:
            break
        sans.append(temp.san(move))
        temp.push(move)
    return " ".join(sans)


def _classify_error(
    best_cp: int,
    best_is_mate: bool,
    played_cp: int,
    played_is_mate: bool,
    config: Config,
) -> str | None:
    """Classify a suboptimal move as blunder, miss, mistake, or None."""
    cp_loss = max(0, best_cp - played_cp)

    # Skip positions that were already completely won or completely lost before and after
    if best_cp >= 700 and played_cp >= 500 and not (best_is_mate and not played_is_mate):
        return None
    if best_cp <= -700 and played_cp <= -500:
        return None

    # Missed a forced mate
    if best_is_mate and best_cp > 0 and not (played_is_mate and played_cp > 0):
        if played_cp < 300:
            return "blunder"
        return "miss"

    if cp_loss >= config.blunder_cp_loss:
        return "blunder"

    # Missed a clear winning advantage / tactic without necessarily blundering into a loss
    if (
        best_cp >= config.miss_best_eval_cp
        and cp_loss >= config.miss_cp_loss
    ):
        return "miss"

    if cp_loss >= config.mistake_cp_loss:
        return "mistake"

    return None


def analyze_games(
    games: list[ChessComGame],
    stockfish_path: Path,
    puzzle_date: str,
    config: Config,
) -> list[PuzzleCandidate]:
    """Analyze games with Stockfish and extract puzzles from player's blunders, misses, and mistakes."""
    if not games:
        return []

    puzzles: list[PuzzleCandidate] = []
    limit = chess.engine.Limit(depth=config.stockfish_depth)

    engine = chess.engine.SimpleEngine.popen_uci(str(stockfish_path))
    try:
        engine.configure(
            {
                "Threads": config.stockfish_threads,
                "Hash": config.stockfish_hash_mb,
            }
        )

        for game_idx, g in enumerate(games, start=1):
            print(
                f"Analyzing game {game_idx}/{len(games)}: "
                f"{g.white} vs {g.black} ({g.player_color})..."
            )
            parsed = chess.pgn.read_game(io.StringIO(g.pgn))
            if parsed is None:
                continue

            player_chess_color = (
                chess.WHITE if g.player_color == "white" else chess.BLACK
            )
            board = parsed.board()

            for move in parsed.mainline_moves():
                if board.turn != player_chess_color:
                    board.push(move)
                    continue

                # Skip forced single legal moves
                if board.legal_moves.count() <= 1:
                    board.push(move)
                    continue

                pre_info = engine.analyse(board, limit)
                pv = pre_info.get("pv", [])
                if not pv or "score" not in pre_info:
                    board.push(move)
                    continue

                best_move = pv[0]
                if move == best_move:
                    board.push(move)
                    continue

                best_cp, best_is_mate, best_eval_str = _score_to_cp(
                    pre_info["score"], player_chess_color
                )

                # Evaluate position after the player's actual move
                after_board = board.copy()
                after_board.push(move)
                if after_board.is_checkmate():
                    board.push(move)
                    continue

                post_info = engine.analyse(after_board, limit)
                if "score" not in post_info:
                    board.push(move)
                    continue

                played_cp, played_is_mate, played_eval_str = _score_to_cp(
                    post_info["score"], player_chess_color
                )

                category = _classify_error(
                    best_cp=best_cp,
                    best_is_mate=best_is_mate,
                    played_cp=played_cp,
                    played_is_mate=played_is_mate,
                    config=config,
                )

                if category is not None:
                    mistake_pv = post_info.get("pv", [])
                    mistake_pv_san = _format_pv_san(after_board, mistake_pv)
                    pv_san = _format_pv_san(board, pv)
                    mistake_reason_he = _explain_mistake_he(
                        board_before=board,
                        after_mistake=after_board,
                        played_move=move,
                        best_is_mate=best_is_mate,
                        best_cp=best_cp,
                        played_is_mate=played_is_mate,
                        played_cp=played_cp,
                        best_eval_str=best_eval_str,
                        played_eval_str=played_eval_str,
                        mistake_pv=mistake_pv,
                        mistake_pv_san=mistake_pv_san,
                    )
                    best_reason_he = _explain_best_he(
                        board_before=board,
                        best_move=best_move,
                        best_is_mate=best_is_mate,
                        best_cp=best_cp,
                        best_eval_str=best_eval_str,
                        pv_san=pv_san,
                    )
                    puzzles.append(
                        PuzzleCandidate(
                            puzzle_date=puzzle_date,
                            game_url=g.url,
                            white=g.white,
                            black=g.black,
                            player_color=g.player_color,
                            time_control=g.time_control,
                            played_at=g.played_at_iso,
                            move_number=board.fullmove_number,
                            fen=board.fen(),
                            played_move_uci=move.uci(),
                            played_move_san=board.san(move),
                            best_move_uci=best_move.uci(),
                            best_move_san=board.san(best_move),
                            pv_san=pv_san,
                            category=category,
                            cp_loss=max(0, best_cp - played_cp),
                            best_eval=best_eval_str,
                            played_eval=played_eval_str,
                            mistake_pv_san=mistake_pv_san,
                            mistake_reason_he=mistake_reason_he,
                            best_reason_he=best_reason_he,
                        )
                    )

                board.push(move)
    finally:
        engine.quit()

    return puzzles
