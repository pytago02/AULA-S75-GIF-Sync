"""Bật/tắt chạy ngầm cùng Windows bằng một file .vbs trong thư mục Startup."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

STARTUP = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup"
VBS = STARTUP / "AulaGifSync.vbs"
MAIN = Path(__file__).resolve().parent.parent / "main.py"
FROZEN = getattr(sys, "frozen", False)  # đang chạy từ bản exe (PyInstaller)


def _command() -> list[str]:
    """Lệnh chạy tiến trình nền, dùng cho cả bản exe lẫn bản chạy bằng Python."""
    if FROZEN:
        return [sys.executable, "--background"]
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return [str(w if w.exists() else exe), str(MAIN), "--background"]


def is_enabled() -> bool:
    return VBS.exists()


def enable() -> None:
    STARTUP.mkdir(parents=True, exist_ok=True)
    cmd = " ".join(f'"{c}"' if not c.startswith("--") else c for c in _command())
    VBS.write_text(
        'Set sh = CreateObject("WScript.Shell")\r\n'
        f'sh.Run "{cmd.replace(chr(34), chr(34) * 2)}", 0, False\r\n',
        encoding="utf-8",
    )
    subprocess.Popen(_command(), creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


def disable() -> None:
    if VBS.exists():
        VBS.unlink()
