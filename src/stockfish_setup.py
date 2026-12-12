from __future__ import annotations

import shutil
import zipfile
from pathlib import Path
import requests

GITHUB_RELEASE_API = (
    "https://api.github.com/repos/official-stockfish/Stockfish/releases/latest"
)


def find_stockfish(configured_path: str, bin_dir: Path) -> Path | None:
    """Return an existing Stockfish executable path if available."""
    if configured_path:
        p = Path(configured_path)
        if p.is_file():
            return p

    local_exe = bin_dir / "stockfish.exe"
    if local_exe.is_file():
        return local_exe

    # Check nested extracted folders just in case
    if bin_dir.exists():
        for exe in bin_dir.rglob("stockfish*.exe"):
            if exe.is_file():
                return exe

    which_path = shutil.which("stockfish")
    if which_path:
        return Path(which_path)

    return None


def _pick_windows_asset(assets: list[dict]) -> dict | None:
    """Pick the best Windows x86_64 Stockfish zip asset (preferring avx2, then popcnt/sse41)."""
    win_zips = [
        a
        for a in assets
        if a.get("name", "").lower().endswith(".zip")
        and "windows" in a.get("name", "").lower()
    ]
    for keyword in ("x86-64-avx2", "x86_64-avx2", "x86-64-sse41-popcnt", "x86-64"):
        for asset in win_zips:
            if keyword in asset.get("name", "").lower():
                return asset
    return win_zips[0] if win_zips else None


def download_stockfish(bin_dir: Path) -> Path:
    """Download the latest official Stockfish Windows binary into bin_dir."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    print("Fetching latest Stockfish release metadata from GitHub...")
    resp = requests.get(
        GITHUB_RELEASE_API,
        headers={"Accept": "application/vnd.github+json"},
        timeout=30,
    )
    resp.raise_for_status()
    release = resp.json()
    asset = _pick_windows_asset(release.get("assets", []))
    if not asset:
        raise RuntimeError(
            "Could not find a Windows Stockfish release asset on GitHub."
        )

    download_url = asset["browser_download_url"]
    zip_path = bin_dir / asset["name"]
    print(f"Downloading {asset['name']}...")

    with requests.get(download_url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(zip_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 64):
                if chunk:
                    f.write(chunk)

    print("Extracting Stockfish...")
    extract_dir = bin_dir / "extracted"
    if extract_dir.exists():
        shutil.rmtree(extract_dir)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(extract_dir)

    exe_candidates = list(extract_dir.rglob("stockfish*.exe"))
    if not exe_candidates:
        raise RuntimeError("No stockfish .exe found inside downloaded archive.")

    target_exe = bin_dir / "stockfish.exe"
    shutil.copy2(exe_candidates[0], target_exe)

    # Clean up zip and extracted temp folder
    zip_path.unlink(missing_ok=True)
    shutil.rmtree(extract_dir, ignore_errors=True)

    print(f"Stockfish installed to {target_exe}")
    return target_exe


def ensure_stockfish(configured_path: str, bin_dir: Path) -> Path:
    """Find Stockfish or download it automatically if missing."""
    existing = find_stockfish(configured_path, bin_dir)
    if existing:
        return existing
    return download_stockfish(bin_dir)
