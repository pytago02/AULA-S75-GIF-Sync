"""Gửi GIF xuống bàn phím.

- DryRunDevice: chỉ lưu GIF vào thư mục output.
- UsbDevice: gửi thẳng lên màn hình AULA S75 Pro qua dây USB (protocol_s75.py).
"""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Callable

from . import protocol_s75
from .config import OUTPUT_DIR, Config

log = logging.getLogger(__name__)

Progress = Callable[[int, int], None]


class DeviceError(RuntimeError):
    pass


class NotConnected(DeviceError):
    """Phím chưa cắm dây; GIF sẽ được gửi khi cắm."""


def _save_copy(gif: Path) -> Path:
    dst = OUTPUT_DIR / "current.gif"
    if gif.resolve() != dst.resolve():
        shutil.copyfile(gif, dst)
    return dst


class DryRunDevice:
    def upload_gif(self, gif: Path, progress: Progress | None = None) -> str:
        dst = _save_copy(gif)
        return f"Đã lưu GIF tại {dst} (chế độ chạy thử, chưa gửi xuống phím)"


class UsbDevice:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def upload_gif(self, gif: Path, progress: Progress | None = None) -> str:
        _save_copy(gif)
        try:
            n = protocol_s75.upload_gif(gif, self.cfg.gif.rotate_landscape, progress)
        except protocol_s75.NotConnected as e:
            raise NotConnected(str(e)) from e
        except ImportError as e:
            raise DeviceError("Thiếu thư viện hidapi.") from e
        except (OSError, protocol_s75.Rejected) as e:
            raise DeviceError(f"{e}. Hãy rút dây USB ra cắm lại rồi thử lại.") from e
        return f"Đã gửi GIF ({n} khung) lên màn hình bàn phím"


def make_device(cfg: Config):
    return UsbDevice(cfg) if cfg.device.mode == "usb" else DryRunDevice()


def connection_status() -> tuple[str, str]:
    try:
        return protocol_s75.connection_status()
    except Exception as e:  # noqa: BLE001
        return "none", f"Không kiểm tra được kết nối: {e}"


def open_output_folder() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    os.startfile(OUTPUT_DIR)  # type: ignore[attr-defined]  # Windows
