"""Fetch a local ffmpeg/ffprobe into tools/bin so real analysis works offline.

Why this exists: the builtin analyzer shells out to ffprobe/ffmpeg, but many
Windows machines have neither on PATH (and installing a system package needs
admin). We vendor the two binaries into the repo instead.

Usage:
    python scripts/setup_tools.py            # download if missing
    python scripts/setup_tools.py --force    # re-download

Downloads from the BtbN release through gh-proxy (direct GitHub is unreliable
here). Verified with zipfile.testzip before extracting, so a truncated download
fails loudly instead of leaving a broken binary.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN_DIR = ROOT / "tools" / "bin"
ASSET = "ffmpeg-master-latest-win64-gpl.zip"
SOURCES = [
    f"https://gh-proxy.com/https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/{ASSET}",
    f"https://github.moeyy.xyz/https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/{ASSET}",
]
MEMBERS = ("ffmpeg.exe", "ffprobe.exe")


def already_installed() -> bool:
    return all((BIN_DIR / m).exists() and (BIN_DIR / m).stat().st_size > 1_000_000 for m in MEMBERS)


def fetch(url: str, dest: Path) -> bool:
    print(f"[1/3] 下载 {url}")
    # -C - resumes: these proxies routinely drop the connection near the end.
    for attempt in range(1, 4):
        cmd = ["curl", "-L", "-C", "-", "--retry", "2", "--max-time", "1800", "-o", str(dest), url]
        subprocess.run(cmd)
        try:
            with zipfile.ZipFile(dest) as z:
                if z.testzip() is None:
                    return True
        except zipfile.BadZipFile:
            print(f"      第 {attempt} 次下载不完整，重试…")
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-download even if present")
    args = ap.parse_args()

    if already_installed() and not args.force:
        print(f"已存在：{BIN_DIR}/ffmpeg.exe, ffprobe.exe")
        return 0

    BIN_DIR.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="ffmpeg-dl-"))
    zip_path = tmp / "ffmpeg.zip"
    try:
        ok = any(fetch(u, zip_path) for u in SOURCES)
        if not ok:
            print("下载失败：请手动下载 ffmpeg 并放到 tools/bin/（需要 ffmpeg.exe 与 ffprobe.exe）")
            return 1

        print("[2/3] 解压二进制")
        with zipfile.ZipFile(zip_path) as z:
            for name in z.namelist():
                base = Path(name).name
                if base in MEMBERS:
                    with z.open(name) as src, open(BIN_DIR / base, "wb") as out:
                        shutil.copyfileobj(src, out)
                    print(f"      -> {BIN_DIR / base}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("[3/3] 自检")
    for m in MEMBERS:
        p = BIN_DIR / m
        if not p.exists():
            print(f"      缺少 {m}")
            return 1
        out = subprocess.run([str(p), "-version"], capture_output=True, text=True).stdout.splitlines()
        print(f"      {m}: {out[0] if out else '无法执行'}")
    print("完成。分析器会自动优先使用 tools/bin 下的二进制。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
