"""Chuyển video -> GIF đúng kích thước màn phím, bằng ffmpeg (đi kèm imageio-ffmpeg)."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from PIL import Image

from .config import GifSettings

log = logging.getLogger(__name__)


class ConvertError(RuntimeError):
    pass


def _ffmpeg() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _run_ffmpeg(src: Path, dst: Path, s: GifSettings, fps: int, colors: int, skip: float) -> None:
    vf = (
        f"fps={fps},"
        f"scale={s.width}:{s.height}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={s.width}:{s.height},"
        f"split[a][b];[a]palettegen=max_colors={colors}:stats_mode=diff[p];"
        f"[b][p]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle"
    )
    cmd = [_ffmpeg(), "-y", "-loglevel", "error"]
    if skip > 0:
        cmd += ["-ss", f"{skip:.2f}"]
    cmd += ["-t", f"{s.max_seconds:.2f}", "-i", str(src), "-vf", vf,
            "-frames:v", str(s.max_frames),  # driver AULA nhận tối đa 255 khung
            "-loop", "0", str(dst)]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags)
    if res.returncode != 0 or not dst.exists() or dst.stat().st_size == 0:
        raise ConvertError(f"ffmpeg lỗi: {res.stderr.strip()[-500:]}")


def _video_duration(src: Path) -> float | None:
    try:
        with Image.open(src) as im:  # GIF
            total = 0
            for i in range(getattr(im, "n_frames", 1)):
                im.seek(i)
                total += im.info.get("duration", 100)
            return total / 1000
    except Exception:  # noqa: BLE001 - không phải GIF, dùng ffmpeg
        pass
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    res = subprocess.run([_ffmpeg(), "-i", str(src)], capture_output=True, text=True, creationflags=flags)
    for line in res.stderr.splitlines():
        line = line.strip()
        if line.startswith("Duration:"):
            hms = line.split(",")[0].split()[1]
            try:
                h, m, sec = hms.split(":")
                return int(h) * 3600 + int(m) * 60 + float(sec)
            except ValueError:
                return None
    return None


def to_keyboard_gif(src: Path, dst: Path, s: GifSettings) -> Path:
    """Tạo GIF; nếu vượt max_kb thì giảm fps/màu/thời lượng dần cho tới khi vừa."""
    duration = _video_duration(src)
    skip = s.skip_seconds
    if duration is not None and duration < s.max_seconds + skip:
        skip = max(0.0, duration - s.max_seconds)

    fps, colors = s.fps, s.max_colors
    secs = min(s.max_seconds, s.max_frames / fps)
    for attempt in range(8):
        trial = GifSettings(**{**s.__dict__, "max_seconds": secs})
        _run_ffmpeg(src, dst, trial, fps, colors, skip)
        kb = dst.stat().st_size / 1024
        with Image.open(dst) as im:
            n_frames = getattr(im, "n_frames", 1)
        log.info("GIF thử %d: %dx%d, %d fps, %d màu, %.1fs, %d khung -> %.0f KB",
                 attempt + 1, s.width, s.height, fps, colors, secs, n_frames, kb)
        if kb <= s.max_kb and n_frames <= s.max_frames:
            return dst
        # giảm dần chất lượng
        if fps > 8:
            fps = max(8, int(fps * 0.75))
        elif colors > 32:
            colors = max(32, colors // 2)
        elif secs > 1.5:
            secs = max(1.5, secs * 0.7)
        else:
            break
    raise ConvertError(f"Không nén được GIF xuống dưới {s.max_kb} KB, hãy tăng giới hạn hoặc giảm kích thước.")
