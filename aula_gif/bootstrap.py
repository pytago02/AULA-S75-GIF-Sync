"""Tự cài thư viện cần thiết khi mở app. Chỉ dùng thư viện chuẩn của Python."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = ROOT / "requirements.txt"
MARKER = Path(sys.prefix) / ".aula_gif_deps"

# tên module cần import được -> cho biết đã cài đủ
MODULES = ["yt_dlp", "imageio_ffmpeg", "PIL", "hid", "requests", "playwright", "sv_ttk", "darkdetect", "pywinstyles"]

BROWSER_PATHS = [
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
    r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
]
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _req_hash() -> str:
    return hashlib.sha1(REQUIREMENTS.read_bytes()).hexdigest()


def _has_browser() -> bool:
    return any(Path(os.path.expandvars(p)).exists() for p in BROWSER_PATHS)


def _playwright_chromium_installed() -> bool:
    base = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
    return base.exists() and any(base.glob("chromium-*"))


def needs_setup() -> bool:
    if not MARKER.exists() or MARKER.read_text().strip() != _req_hash():
        return True
    if any(importlib.util.find_spec(m) is None for m in MODULES):
        return True
    return not _has_browser() and not _playwright_chromium_installed()


def _python_console() -> str:
    """pip chạy ổn hơn với python.exe thay vì pythonw.exe."""
    exe = Path(sys.executable)
    p = exe.with_name("python.exe")
    return str(p if p.exists() else exe)


def _steps() -> list[tuple[str, list[str]]]:
    py = _python_console()
    steps = [
        ("Cập nhật pip", [py, "-m", "pip", "install", "--upgrade", "pip", "--disable-pip-version-check"]),
        ("Cài thư viện (yt-dlp, ffmpeg, Pillow, Playwright, giao diện...)",
         [py, "-m", "pip", "install", "-r", str(REQUIREMENTS), "--disable-pip-version-check"]),
    ]
    if not _has_browser():
        steps.append(("Tải trình duyệt Chromium (máy không có Edge/Chrome)",
                      [py, "-m", "playwright", "install", "chromium"]))
    return steps


def ensure() -> None:
    """Gọi trước khi import thư viện ngoài. Có cửa sổ tiến trình nếu cần cài."""
    if not needs_setup():
        return
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("AULA S75 GIF Sync - Cài đặt lần đầu")
    root.geometry("560x340")
    root.resizable(False, False)
    try:
        root.tk.call("tk", "scaling", root.winfo_fpixels("1i") / 72)
    except tk.TclError:
        pass
    font = ("Segoe UI Variable Display", 16, "bold")
    tk.Label(root, text="Đang chuẩn bị ứng dụng", font=font, anchor="w").pack(fill="x", padx=20, pady=(18, 2))
    step_var = tk.StringVar(value="Bắt đầu...")
    tk.Label(root, textvariable=step_var, font=("Segoe UI", 10), anchor="w", fg="#555").pack(fill="x", padx=20)
    bar = ttk.Progressbar(root, mode="indeterminate")
    bar.pack(fill="x", padx=20, pady=10)
    bar.start(12)
    log = tk.Text(root, height=10, font=("Cascadia Mono", 8), bg="#f3f3f3", relief="flat")
    log.pack(fill="both", expand=True, padx=20, pady=(0, 16))
    result: dict = {"ok": False, "err": ""}

    def add(line: str) -> None:
        log.insert("end", line)
        log.see("end")

    def work() -> None:
        try:
            for title, cmd in _steps():
                root.after(0, step_var.set, title)
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, encoding="utf-8", errors="replace",
                                        creationflags=NO_WINDOW)
                assert proc.stdout
                for line in proc.stdout:
                    root.after(0, add, line)
                if proc.wait() != 0:
                    raise RuntimeError(f"Bước '{title}' thất bại (mã {proc.returncode}).")
            MARKER.write_text(_req_hash())
            result["ok"] = True
        except Exception as e:  # noqa: BLE001
            result["err"] = str(e)
        root.after(0, root.destroy)

    threading.Thread(target=work, daemon=True).start()
    root.mainloop()

    if not result["ok"]:
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror(
            "Cài đặt thất bại",
            (result["err"] or "Đã đóng cửa sổ cài đặt.")
            + "\n\nKiểm tra kết nối mạng rồi mở lại app.",
        )
        r.destroy()
        sys.exit(1)
    importlib.invalidate_caches()
