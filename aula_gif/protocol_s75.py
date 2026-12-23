"""Giao thức upload ảnh/GIF lên màn hình AULA S75 Pro qua USB.

Nguồn (cộng đồng đã dò từ driver chính hãng, chưa được AULA công bố):
  - paulcoding810/open-aula  (web/PROTOCOL.md)
  - tahmidxp96/aula-s75-pro-web-driver  (src/protocol/s75pro/screen.ts)
  - WalissonCF/aula-s75pro-gif, dựa trên pedrovrima/aula-ea75max (MIT)

Tóm tắt:
  - Chỉ hoạt động khi cắm dây USB-C: thiết bị 0C45:800A (chip SONiX).
    Qua dongle 2.4G (05AC:024F) hay Bluetooth thì không đổi được màn hình.
  - Interface usage page 0xFF13: lệnh điều khiển, feature report 64 byte, report id 0.
    Lệnh dạng: 04 op b2 00 00 00 00 00 countLo countHi 00...; phản hồi byte[3]: 01 = OK, FF = từ chối.
  - Interface usage page 0xFF68: dữ liệu ảnh, output report 4096 byte, report id 0.
  - Dữ liệu ảnh: header 256 byte [số khung, thời gian khung/2ms..., FF...] + các khung
    RGB565 little-endian 135x240 (dọc, hàng từ trên xuống), đệm FF cho đủ bội số 4096.
  - Trình tự: 04 18 (bắt đầu) -> 04 72 slot=1 count=số khối -> các khối 4096 byte -> 04 02 (lưu).
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Callable

from PIL import Image, ImageOps, ImageSequence

PROTOCOL_READY = True

VID, PID = 0x0C45, 0x800A          # S75 Pro cắm dây
DONGLE_VID, DONGLE_PID = 0x05AC, 0x024F
CTRL_PAGE = 0xFF13
DATA_PAGE = 0xFF68

SCREEN_W, SCREEN_H = 135, 240      # màn hình vật lý đặt dọc
HEAD = 256
CHUNK = 4096
FRAME_BYTES = SCREEN_W * SCREEN_H * 2
MAX_FRAMES = 141                   # giới hạn bộ nhớ màn hình (theo driver chính hãng)
MAX_DELAY_MS = 510                 # header lưu delay/2 trong 1 byte
SECONDS_PER_CHUNK = 0.11           # đo thực tế của cộng đồng, để ước lượng thời gian


class NotConnected(RuntimeError):
    """Bàn phím không cắm dây (có thể đang dùng 2.4G/Bluetooth)."""


class Rejected(RuntimeError):
    pass


# ----------------------------------------------------------------- dò thiết bị
def connection_status() -> tuple[str, str]:
    """Trả về (trạng thái, mô tả): 'usb' | 'dongle' | 'none'."""
    import hid

    pages = {d.get("usage_page") for d in hid.enumerate(VID, PID)}
    if CTRL_PAGE in pages and DATA_PAGE in pages:
        return "usb", "Đã cắm dây USB, sẵn sàng gửi GIF."
    if pages:
        return "none", "Thấy bàn phím nhưng thiếu interface màn hình. Rút dây ra cắm lại."
    if hid.enumerate(DONGLE_VID, DONGLE_PID):
        return "dongle", ("Bàn phím đang kết nối qua dongle 2.4G. Màn hình chỉ đổi được khi "
                          "cắm dây USB-C và gạt công tắc sang chế độ có dây.")
    return "none", "Không thấy bàn phím AULA S75 Pro. Hãy cắm dây USB-C."


def _paths() -> dict[int, bytes]:
    import hid

    return {d["usage_page"]: d["path"] for d in hid.enumerate(VID, PID)
            if d.get("usage_page") in (CTRL_PAGE, DATA_PAGE)}


# ----------------------------------------------------------------- dựng dữ liệu
def _decimate(frames: list[Image.Image], delays: list[int], limit: int):
    """Bỏ bớt khung đều nhau (cộng dồn thời gian) để giữ đúng tốc độ animation."""
    if len(frames) <= limit:
        return frames, delays
    step = -(-len(frames) // limit)
    out_f, out_d = [], []
    for i, (f, d) in enumerate(zip(frames, delays)):
        if i % step == 0:
            out_f.append(f)
            out_d.append(d)
        else:
            out_d[-1] += d
    return out_f[:limit], out_d[:limit]


def load_frames(gif: Path, rotate_landscape: int = 90) -> tuple[list[Image.Image], list[int]]:
    """Đọc GIF -> các khung RGB 135x240. GIF ngang được xoay cho vừa màn dọc."""
    frames, delays = [], []
    with Image.open(gif) as im:
        for fr in ImageSequence.Iterator(im):
            rgb = fr.convert("RGB")
            if rgb.width > rgb.height and rotate_landscape:
                rgb = rgb.rotate(-rotate_landscape, expand=True)  # xoay theo chiều kim đồng hồ
            if rgb.size != (SCREEN_W, SCREEN_H):
                rgb = ImageOps.fit(rgb, (SCREEN_W, SCREEN_H), Image.LANCZOS)
            frames.append(rgb)
            delays.append(fr.info.get("duration", 100) or 100)
    return _decimate(frames, delays, MAX_FRAMES)


def rgb565(img: Image.Image) -> bytes:
    px = img.tobytes()
    out = bytearray(FRAME_BYTES)
    j = 0
    for i in range(0, len(px), 3):
        v = ((px[i] & 0xF8) << 8) | ((px[i + 1] & 0xFC) << 3) | (px[i + 2] >> 3)
        out[j] = v & 0xFF
        out[j + 1] = v >> 8
        j += 2
    return bytes(out)


def build_stream(frames: list[Image.Image], delays: list[int]) -> bytes:
    if not frames:
        raise ValueError("GIF không có khung hình nào")
    if len(frames) > MAX_FRAMES:
        raise ValueError(f"Tối đa {MAX_FRAMES} khung")
    total = HEAD + FRAME_BYTES * len(frames)
    buf = bytearray(b"\xff" * (-(-total // CHUNK) * CHUNK))
    buf[0] = len(frames)
    for i, (f, ms) in enumerate(zip(frames, delays)):
        buf[1 + i] = max(1, min(255, round(ms / 2)))
        off = HEAD + FRAME_BYTES * i
        buf[off:off + FRAME_BYTES] = rgb565(f)
    return bytes(buf)


def estimate_seconds(n_frames: int) -> float:
    return -(-(HEAD + FRAME_BYTES * n_frames) // CHUNK) * SECONDS_PER_CHUNK


# ----------------------------------------------------------------- gửi
class S75Screen:
    def __enter__(self) -> "S75Screen":
        import hid

        paths = _paths()
        if CTRL_PAGE not in paths or DATA_PAGE not in paths:
            raise NotConnected(connection_status()[1])
        self.ctl = hid.device()
        self.ctl.open_path(paths[CTRL_PAGE])
        self.data = hid.device()
        self.data.open_path(paths[DATA_PAGE])
        self._flush()
        return self

    def __exit__(self, *exc) -> None:
        for d in (getattr(self, "ctl", None), getattr(self, "data", None)):
            if d:
                try:
                    d.close()
                except Exception:  # noqa: BLE001
                    pass

    def _get(self) -> bytes:
        r = self.ctl.get_feature_report(0, 65)
        r = bytes(r)
        return r[1:] if len(r) == 65 else r  # bỏ report id 0 ở đầu

    def _flush(self) -> None:
        # firmware giữ phản hồi cũ trong hàng đợi; đọc bỏ để không lẫn với lệnh mới
        for _ in range(6):
            try:
                self._get()
            except OSError:
                break
            time.sleep(0.005)
        self.data.set_nonblocking(1)
        while self.data.read(64):
            pass
        self.data.set_nonblocking(0)

    def cmd(self, op: int, count: int = 0, b2: int = 0, wait: float = 0.05, tries: int = 1) -> bytes:
        pkt = bytearray(64)
        pkt[0], pkt[1], pkt[2] = 0x04, op, b2
        pkt[8], pkt[9] = count & 0xFF, (count >> 8) & 0xFF
        resp = b""
        for _ in range(tries):
            for _ in range(3):
                self._get()
                time.sleep(0.005)
            if self.ctl.send_feature_report(b"\x00" + bytes(pkt)) < 0:
                raise OSError("Gửi lệnh thất bại")
            time.sleep(wait)
            resp = self._get()
            if len(resp) > 3 and resp[3] != 0xFF:
                return resp
            time.sleep(0.1)
        raise Rejected(f"Bàn phím từ chối lệnh 04 {op:02x} (phản hồi {resp[:8].hex(' ')})")

    def upload(self, stream: bytes, progress: Callable[[int, int], None] | None = None) -> None:
        assert len(stream) % CHUNK == 0
        n = len(stream) // CHUNK
        # lệnh đầu tiên sau khi mở thường bị từ chối vô cớ -> thử lại vài lần
        self.cmd(0x18, wait=0.2, tries=4)
        self.cmd(0x72, count=n, b2=1)
        for i in range(n):
            if self.data.write(b"\x00" + stream[i * CHUNK:(i + 1) * CHUNK]) < 0:
                raise OSError(f"Gửi khối {i + 1}/{n} thất bại (rút dây giữa chừng?)")
            self.data.read(64, 300)  # xác nhận của khối (có thể không có), chỉ để giữ nhịp
            if progress:
                progress(i + 1, n)
        self.cmd(0x02, wait=0.1)   # lưu: chỉ áp dụng sau khi đã gửi đủ mọi khối


def upload_gif(gif: Path, rotate_landscape: int = 90,
               progress: Callable[[int, int], None] | None = None) -> int:
    """Gửi GIF xuống màn hình. Trả về số khung đã gửi."""
    frames, delays = load_frames(gif, rotate_landscape)
    stream = build_stream(frames, delays)
    with S75Screen() as kb:
        kb.upload(stream, progress)
    return len(frames)
