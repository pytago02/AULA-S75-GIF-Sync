"""Một lần đổi GIF + lịch đổi định kỳ (tối thiểu 1 ngày)."""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta
from typing import Callable

from .config import CACHE_DIR, OUTPUT_DIR, Config, load_config, load_state, save_state
from .converter import to_keyboard_gif
from .device import DeviceError, NotConnected, connection_status, make_device
from .sources import Media, clean_cache, drop_media, fetch_media, fetch_url

log = logging.getLogger(__name__)
_lock = threading.Lock()

Progress = Callable[[int, int], None]


def _upload(cfg: Config, state: dict, progress: Progress | None) -> str:
    """Gửi output/current.gif xuống phím; nếu phím chưa cắm dây thì đánh dấu chờ gửi."""
    gif = OUTPUT_DIR / "current.gif"
    try:
        msg = make_device(cfg).upload_gif(gif, progress)
        state["pending_upload"] = False
        return msg
    except NotConnected as e:
        state["pending_upload"] = True
        return f"Chưa gửi được GIF xuống phím: {e}\nGIF sẽ tự gửi khi bạn cắm dây USB."
    except DeviceError:
        state["pending_upload"] = True
        raise


def run_once(cfg: Config | None = None, progress: Progress | None = None,
             on_stage: Callable[[str], None] | None = None) -> str:
    """Lấy media mới -> chuyển GIF -> gửi xuống phím. Trả về thông báo."""
    stage = on_stage or (lambda s: None)
    with _lock:
        cfg = cfg or load_config()
        state = load_state()
        media = None
        try:
            stage("Đang tìm và tải video...")
            media = fetch_media(cfg, state.get("history", []))
            stage("Đang chuyển video sang GIF...")
            gif = CACHE_DIR / "keyboard.gif"
            to_keyboard_gif(media.path, gif, cfg.gif)
            drop_media(media)
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            (OUTPUT_DIR / "current.gif").write_bytes(gif.read_bytes())
            state["last_change"] = datetime.now().isoformat(timespec="seconds")
            state["last_gif"] = media.origin
            state["last_error"] = None
            state.setdefault("history", []).append(media.origin)
            stage("Đang gửi GIF xuống bàn phím...")
            msg = _upload(cfg, state, progress)
            log.info("%s | nguồn: %s", msg, media.origin)
            return f"{msg}\nNguồn: {media.origin}"
        except Exception as e:
            state["last_error"] = f"{datetime.now():%Y-%m-%d %H:%M} {e}"
            log.exception("Đổi GIF thất bại")
            raise
        finally:
            drop_media(media)
            save_state(state)
            clean_cache()


PREVIEW = CACHE_DIR / "preview.gif"


def prepare_preview(cfg: Config | None = None, url: str | None = None,
                    on_stage: Callable[[str], None] | None = None) -> Media:
    """Tải 1 video (ngẫu nhiên theo nguồn, hoặc đúng link url) và chuyển thành
    cache/preview.gif để xem trước. Chưa đổi trạng thái, chưa gửi xuống phím."""
    stage = on_stage or (lambda s: None)
    cfg = cfg or load_config()
    stage("Đang tải video...")
    if url:
        media = fetch_url(cfg, url)
    else:
        media = fetch_media(cfg, load_state().get("history", []))
    stage("Đang chuyển video sang GIF...")
    try:
        to_keyboard_gif(media.path, PREVIEW, cfg.gif)
    finally:
        drop_media(media)
        clean_cache()
    return media


def commit_preview(cfg: Config | None = None, origin: str = "",
                   progress: Progress | None = None,
                   on_stage: Callable[[str], None] | None = None) -> str:
    """Dùng GIF đang xem trước làm GIF hiện tại và gửi xuống phím."""
    stage = on_stage or (lambda s: None)
    with _lock:
        cfg = cfg or load_config()
        if not PREVIEW.exists():
            raise RuntimeError("Không có GIF xem trước.")
        state = load_state()
        try:
            data = PREVIEW.read_bytes()
            (CACHE_DIR / "keyboard.gif").write_bytes(data)
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            (OUTPUT_DIR / "current.gif").write_bytes(data)
            state["last_change"] = datetime.now().isoformat(timespec="seconds")
            state["last_gif"] = origin
            state["last_error"] = None
            if origin:
                state.setdefault("history", []).append(origin)
            stage("Đang gửi GIF xuống bàn phím...")
            msg = _upload(cfg, state, progress)
            log.info("%s | nguồn: %s", msg, origin)
            return msg
        except Exception as e:
            state["last_error"] = f"{datetime.now():%Y-%m-%d %H:%M} {e}"
            log.exception("Gửi GIF xem trước thất bại")
            raise
        finally:
            save_state(state)
            try:
                PREVIEW.unlink()
            except OSError:
                pass


def upload_current(cfg: Config | None = None, progress: Progress | None = None) -> str:
    """Gửi lại GIF hiện tại (không tải video mới)."""
    with _lock:
        cfg = cfg or load_config()
        state = load_state()
        if not (OUTPUT_DIR / "current.gif").exists():
            raise RuntimeError("Chưa có GIF nào. Bấm “Tìm GIF mới” trước.")
        try:
            msg = _upload(cfg, state, progress)
            state["last_error"] = None
            return msg
        except Exception as e:
            state["last_error"] = f"{datetime.now():%Y-%m-%d %H:%M} {e}"
            raise
        finally:
            save_state(state)


def next_change_time(cfg: Config, state: dict) -> datetime:
    last = state.get("last_change")
    if not last:
        return datetime.now()
    # tính theo ngày lịch: đổi hôm nay -> lần sau là change_hour của ngày (hôm nay + interval)
    day = datetime.fromisoformat(last).date() + timedelta(days=cfg.interval_days)
    return datetime(day.year, day.month, day.day, cfg.change_hour)


def is_due(cfg: Config, state: dict) -> bool:
    return datetime.now() >= next_change_time(cfg, state)


class Scheduler(threading.Thread):
    """Kiểm tra định kỳ: tới hạn thì đổi GIF; có GIF chờ gửi và phím đã cắm dây thì gửi."""

    CHECK_EVERY = 5 * 60
    RETRY_AFTER = 60 * 60

    def __init__(self, on_event: Callable[[str], None] | None = None):
        super().__init__(daemon=True)
        self.on_event = on_event or (lambda m: None)
        self._stop_event = threading.Event()
        self._last_fail: datetime | None = None

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                cfg, state = load_config(), load_state()
                retry_ok = not self._last_fail or (
                    datetime.now() - self._last_fail).total_seconds() >= self.RETRY_AFTER
                if is_due(cfg, state) and retry_ok:
                    self.on_event("Đang đổi GIF theo lịch...")
                    self.on_event(run_once(cfg))
                    self._last_fail = None
                elif (retry_ok and state.get("pending_upload") and cfg.device.mode == "usb"
                      and connection_status()[0] == "usb"):
                    self.on_event("Phím đã cắm dây, đang gửi GIF đang chờ...")
                    self.on_event(upload_current(cfg))
            except Exception as e:  # noqa: BLE001
                self._last_fail = datetime.now()
                self.on_event(f"Lỗi: {e}")
            self._stop_event.wait(self.CHECK_EVERY)
