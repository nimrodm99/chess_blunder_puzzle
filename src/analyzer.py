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

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}


def _material_score(board: chess.Board, color: chess.Color) -> int:
    total = 0
    for pt, val in PIECE_VALUES.items():
        if val:
            total += len(board.pieces(pt, color)) * val
    return total


def _find_hanging_pieces(board: chess.Board, color: chess.Color) -> list[tuple[chess.PieceType, str]]:
    """Return non-pawn pieces of `color` that are attacked by opponent and undefended."""
    opp = not color
    hanging: list[tuple[chess.PieceType, str]] = []
    for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
        for sq in board.pieces(pt, color):
            if board.is_attacked_by(opp, sq) and not board.is_attacked_by(color, sq):
                hanging.append((pt, chess.square_name(sq)))
    return hanging


def _count_attacked_valuable_targets(
    board: chess.Board, attacker_color: chess.Color, from_sq: chess.Square
) -> list[chess.PieceType]:
    """Return valuable opponent piece types attacked from `from_sq`."""
    opp = not attacker_color
    targets: list[chess.PieceType] = []
    for sq in board.attacks(from_sq):
        piece = board.piece_at(sq)
        if piece and piece.color == opp and piece.piece_type in (
            chess.KING, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT
        ):
            targets.append(piece.piece_type)
    return targets


def _explain_mistake_he(
    board_before: chess.Board,
    after_mistake: chess.Board,
    played_move: chess.Move,
    best_move: chess.Move,
    best_is_mate: bool,
    best_cp: int,
    played_is_mate: bool,
    played_cp: int,
    best_eval_str: str,
    played_eval_str: str,
    mistake_pv: list[chess.Move],
    mistake_pv_san: str,
) -> str:
    player_color = board_before.turn
    opp_color = not player_color
    reasons: list[str] = []

    if best_is_mate and best_cp > 0 and not (played_is_mate and played_cp > 0):
        reasons.append("החמצת מט כפוי שהיה זמין לך כבר עכשיו")

    if played_is_mate and played_cp < 0:
        reasons.append("המהלך פותח ליריב איום מט כפוי שאי אפשר לעצור")
    else:
        # Check if the move left a piece hanging that wasn't hanging before
        before_hanging = {sq for _, sq in _find_hanging_pieces(board_before, player_color)}
        after_hanging = _find_hanging_pieces(after_mistake, player_color)
        new_hanging = [(pt, sq) for pt, sq in after_hanging if sq not in before_hanging]
        if new_hanging:
            pt, sq = new_hanging[0]
            piece_he = PIECE_NAMES_HE.get(pt, "כלי")
            if chess.square_name(played_move.to_square) == sq:
                reasons.append(f"הזזת את ה{piece_he} למשבצת {sq} שבה הוא אינו מוגן ועלול להיטרף")
            else:
                reasons.append(f"המהלך משאיר את ה{piece_he} שלך במשבצת {sq} ללא הגנה")

        # Inspect opponent's immediate reply and PV outcome
        if mistake_pv:
            opp_first = mistake_pv[0]
            if opp_first in after_mistake.legal_moves:
                opp_san = after_mistake.san(opp_first)
                if after_mistake.is_capture(opp_first):
                    captured = after_mistake.piece_at(opp_first.to_square)
                    if captured:
                        cap_he = PIECE_NAMES_HE.get(captured.piece_type, "כלי")
                        reasons.append(f"היריב יכול להכות מיד את ה{cap_he} שלך ({opp_san})")
                temp = after_mistake.copy()
                temp.push(opp_first)
                if temp.is_check():
                    reasons.append(f"היריב נותן לך שח ({opp_san}) ותופס את היוזמה")
                fork_targets = _count_attacked_valuable_targets(temp, opp_color, opp_first.to_square)
                if len(fork_targets) >= 2:
                    reasons.append("המהלך מאפשר ליריב ליצור מזלג ולתקוף שני כלים במקביל")

            # Check net material lost along opponent's punishment PV (up to 4 plies)
            sim = after_mistake.copy()
            start_diff = _material_score(sim, player_color) - _material_score(sim, opp_color)
            for mv in mistake_pv[:4]:
                if mv not in sim.legal_moves:
                    break
                sim.push(mv)
            end_diff = _material_score(sim, player_color) - _material_score(sim, opp_color)
            if start_diff - end_diff >= 2:
                reasons.append("בהמשך היריב מרוויח יתרון חומרי משמעותי")

    if not reasons:
        best_san = board_before.san(best_move)
        reasons.append(
            f"זהו מהלך פסיבי שמחמיץ את ההזדמנות החזקה שהייתה לך ({best_san}) ומאפשר ליריב להתארגן בהגנה"
        )

    return ". ".join(reasons) + "."


def _explain_best_he(
    board_before: chess.Board,
    best_move: chess.Move,
    best_is_mate: bool,
    best_cp: int,
    best_eval_str: str,
    pv: list[chess.Move],
    pv_san: str,
) -> str:
    player_color = board_before.turn
    opp_color = not player_color
    reasons: list[str] = []

    after_best = board_before.copy()
    after_best.push(best_move)

    if after_best.is_checkmate():
        reasons.append("המהלך מנחית מט מיידי ומסיים את המשחק")
    elif best_is_mate and best_cp > 0:
        reasons.append("המהלך כופה מט תוך מספר מהלכים — ליריב אין הגנה")
    else:
        # Check if it saves a hanging piece
        before_hanging = _find_hanging_pieces(board_before, player_color)
        after_hanging_sqs = {sq for _, sq in _find_hanging_pieces(after_best, player_color)}
        saved = [(pt, sq) for pt, sq in before_hanging if sq not in after_hanging_sqs]
        if saved and not board_before.is_capture(best_move):
            pt, _ = saved[0]
            reasons.append(f"המהלך מציל ומגן על ה{PIECE_NAMES_HE.get(pt, 'כלי')} שלך שהיה מאוים")

        if board_before.is_capture(best_move):
            captured = board_before.piece_at(best_move.to_square)
            if captured:
                cap_he = PIECE_NAMES_HE.get(captured.piece_type, "כלי")
                if captured.piece_type == chess.PAWN and after_best.is_check():
                    reasons.append("המהלך מפרק את ההגנה סביב מלך היריב ופותח התקפה ישירה")
                else:
                    reasons.append(f"אתה מכה את ה{cap_he} של היריב")
        if best_move.promotion:
            promo_he = PIECE_NAMES_HE.get(best_move.promotion, "כלי")
            reasons.append(f"אתה מכתיר רגלי ל{promo_he}")
        if after_best.is_check():
            reasons.append("אתה נותן שח ליריב ומאלץ אותו להגיב")

        fork_targets = _count_attacked_valuable_targets(after_best, player_color, best_move.to_square)
        if len(fork_targets) >= 2:
            reasons.append("המהלך יוצר איום כפול ותוקף כמה כלים חשובים במקביל")

        # Check net material gained along PV
        sim = board_before.copy()
        start_diff = _material_score(sim, player_color) - _material_score(sim, opp_color)
        for mv in pv[:5]:
            if mv not in sim.legal_moves:
                break
            sim.push(mv)
        end_diff = _material_score(sim, player_color) - _material_score(sim, opp_color)
        if end_diff - start_diff >= 2 and not reasons:
            reasons.append("המהלך מתחיל מהלך טקטי שמזכה אותך ביתרון חומרי")
        elif end_diff - start_diff >= 2:
            reasons.append("בהמשך אתה זוכה ביתרון חומרי ברור")

    if not reasons:
        reasons.append("המהלך משפר את מיקום הכלים שלך, שולט בעמדה ומקשה על היריב להתארגן")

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
            seen_best_uci: set[str] = set()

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
                    best_uci = best_move.uci()
                    if best_uci in seen_best_uci:
                        board.push(move)
                        continue
                    seen_best_uci.add(best_uci)

                    mistake_pv = post_info.get("pv", [])
                    mistake_pv_san = _format_pv_san(after_board, mistake_pv)
                    pv_san = _format_pv_san(board, pv)
                    mistake_reason_he = _explain_mistake_he(
                        board_before=board,
                        after_mistake=after_board,
                        played_move=move,
                        best_move=best_move,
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
                        pv=pv,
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
