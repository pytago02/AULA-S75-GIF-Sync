"""AULA S75 GIF Sync.

  python main.py               mở giao diện cài đặt
  python main.py --background  chạy ngầm, tự đổi GIF theo lịch
  python main.py --once        đổi GIF một lần rồi thoát
"""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import msvcrt
import sys

from aula_gif.config import APP_DIR, LOG_FILE


class _SharedRotatingHandler(logging.handlers.RotatingFileHandler):
    """Cửa sổ app và tiến trình chạy ngầm cùng ghi app.log. Trên Windows không đổi tên được file
    đang bị tiến trình kia mở, nên nếu xoay vòng lỗi thì cứ ghi tiếp và thử lại ở lần ghi sau."""

    def doRollover(self) -> None:
        try:
            super().doRollover()
        except OSError:
            if self.stream is None:
                self.stream = self._open()


def setup_logging() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    # tối đa 1 MB, giữ thêm 1 bản cũ (app.log.1) -> log không phình to khi chạy ngầm lâu dài
    handlers: list[logging.Handler] = [_SharedRotatingHandler(
        LOG_FILE, maxBytes=1_000_000, backupCount=1, encoding="utf-8", delay=True)]
    if sys.stdout:  # pythonw không có console
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def single_instance_lock():
    """Chỉ cho một tiến trình nền chạy. Trả về file handle (giữ mở) hoặc None."""
    f = open(APP_DIR / "background.lock", "w")
    try:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        return f
    except OSError:
        f.close()
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--background", action="store_true")
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()
    setup_logging()

    if not getattr(sys, "frozen", False):  # bản exe đã đóng gói sẵn mọi thư viện
        from aula_gif import bootstrap
        bootstrap.ensure()  # tự cài thư viện còn thiếu (lần đầu hoặc khi requirements đổi)
    log = logging.getLogger("main")

    if args.once:
        from aula_gif.job import run_once
        msg = run_once()
        log.info("--once: %s", msg)
        if sys.stdout:
            print(msg)
        return 0

    if args.background:
        lock = single_instance_lock()
        if lock is None:
            log.info("Tiến trình nền đã chạy rồi, thoát.")
            return 0
        from aula_gif.job import Scheduler
        log.info("Bắt đầu chạy ngầm")
        s = Scheduler(on_event=log.info)
        s.start()
        s.join()
        return 0

    from aula_gif.gui import main as gui_main
    gui_main()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:  # bản exe không có console: ghi lỗi vào log thay vì thoát im lặng
        logging.getLogger("main").exception("Lỗi không mong muốn")
        sys.exit(1)
