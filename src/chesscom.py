from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
import requests


@dataclass
class ChessComGame:
    url: str
    pgn: str
    white: str
    black: str
    player_color: str  # "white" or "black"
    time_control: str
    time_class: str
    end_time: int
    played_at_iso: str


def get_target_date(tz_name: str, explicit_date: str | None = None) -> tuple[date, ZoneInfo | None]:
    """Return (target_date, tz_info). Defaults to yesterday in local or configured timezone."""
    tz = ZoneInfo(tz_name) if tz_name else None
    if explicit_date:
        return date.fromisoformat(explicit_date), tz

    now = datetime.now(tz) if tz else datetime.now().astimezone()
    return (now - timedelta(days=1)).date(), tz


def fetch_games_for_date(
    username: str,
    user_agent: str,
    target_date: date,
    tz: ZoneInfo | None = None,
) -> list[ChessComGame]:
    """Fetch standard chess games played by `username` on `target_date`."""
    if not username:
        raise ValueError("CHESSCOM_USERNAME is not configured.")

    local_tz = tz or datetime.now().astimezone().tzinfo
    start_dt = datetime.combine(target_date, time.min, tzinfo=local_tz)
    end_dt = datetime.combine(target_date, time.max, tzinfo=local_tz)

    start_ts = int(start_dt.timestamp())
    end_ts = int(end_dt.timestamp())

    # Collect unique (year, month) in UTC covered by [start_dt, end_dt]
    start_utc = start_dt.astimezone(timezone.utc)
    end_utc = end_dt.astimezone(timezone.utc)
    archives = {
        (start_utc.year, start_utc.month),
        (end_utc.year, end_utc.month),
    }

    headers = {"User-Agent": user_agent or "ChessPuzzleTrainer/1.0"}
    raw_games: list[dict] = []

    for year, month in sorted(archives):
        url = (
            f"https://api.chess.com/pub/player/{username.lower()}"
            f"/games/{year}/{month:02d}"
        )
        resp = requests.get(url, headers=headers, timeout=30)
        if resp.status_code == 404:
            continue
        resp.raise_for_status()
        raw_games.extend(resp.json().get("games", []))

    username_lower = username.lower()
    results: list[ChessComGame] = []
    seen_urls: set[str] = set()

    for g in raw_games:
        if g.get("rules") != "chess":
            continue
        end_time = g.get("end_time", 0)
        if not (start_ts <= end_time <= end_ts):
            continue
        pgn = g.get("pgn")
        game_url = g.get("url", "")
        if not pgn or not game_url or game_url in seen_urls:
            continue

        white_user = g.get("white", {}).get("username", "")
        black_user = g.get("black", {}).get("username", "")
        if white_user.lower() == username_lower:
            player_color = "white"
        elif black_user.lower() == username_lower:
            player_color = "black"
        else:
            continue

        seen_urls.add(game_url)
        played_dt = datetime.fromtimestamp(end_time, tz=local_tz)
        results.append(
            ChessComGame(
                url=game_url,
                pgn=pgn,
                white=white_user,
                black=black_user,
                player_color=player_color,
                time_control=str(g.get("time_control", "")),
                time_class=str(g.get("time_class", "")),
                end_time=end_time,
                played_at_iso=played_dt.isoformat(timespec="seconds"),
            )
        )

    results.sort(key=lambda x: x.end_time)
    return results
