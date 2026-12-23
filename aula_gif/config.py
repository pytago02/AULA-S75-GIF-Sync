"""Cấu hình và trạng thái, lưu ở %APPDATA%/AulaGifSync."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "AulaGifSync"
CONFIG_FILE = APP_DIR / "config.json"
STATE_FILE = APP_DIR / "state.json"
CACHE_DIR = APP_DIR / "cache"
OUTPUT_DIR = APP_DIR / "output"
LOG_FILE = APP_DIR / "app.log"

MIN_INTERVAL_DAYS = 1

# Chủ đề có sẵn -> danh sách hashtag TikTok (không có dấu #)
TOPICS: dict[str, list[str]] = {
    # --- hot trên TikTok ---
    "Xu hướng": ["xuhuong", "trending", "viral"],
    "Dance": ["dance", "dancechallenge", "nhay"],
    "Gái xinh": ["gaixinh", "beautifulgirl", "girlxinh"],
    "Trai đẹp": ["traidep", "handsomeboy", "boyxinh"],
    "K-pop dance": ["kpopdance", "kpopdancecover", "dancecover"],
    "Cosplay": ["cosplay", "cosplayer", "anime cosplay"],
    "Outfit / thời trang": ["outfit", "ootd", "fashion"],
    "Bóng đá": ["football", "bongda", "skills"],
    "Thể thao / gym": ["gym", "workout", "calisthenics"],
    "Du lịch": ["dulich", "travel", "vietnam"],
    "Satisfying": ["satisfying", "oddlysatisfying", "satisfyingvideo"],
    "Edit / phim": ["edit", "movieedit", "aftereffects"],
    # --- khác ---
    "Mèo": ["cat", "catsoftiktok", "meo"],
    "Chó": ["dog", "dogsoftiktok", "puppy"],
    "Anime": ["anime", "animeedit", "amv"],
    "Phong cảnh": ["nature", "landscape", "scenery"],
    "Xe / JDM": ["jdm", "carsoftiktok", "drift"],
    "Gaming": ["gaming", "valorant", "minecraft"],
    "Pixel art": ["pixelart", "pixelanimation"],
    "Aesthetic": ["aesthetic", "aestheticvideo", "cinematic"],
    "Vũ trụ": ["space", "galaxy", "nasa"],
    "Đồ ăn": ["food", "foodtiktok", "cooking"],
}

SOURCES = {
    "tiktok": "TikTok (chủ đề, #hashtag, @tài khoản)",
    "url_list": "Danh sách link video (TikTok/YouTube/...)",
    "giphy": "Giphy - theo từ khoá (cần API key)",
}


# Yêu cầu của driver AULA S75 Pro
SCREEN_SIZES = {"landscape": (240, 135), "portrait": (135, 240)}
# Driver ghi "tối đa 255 khung" cho file GIF, nhưng bộ nhớ màn hình chỉ chứa 141 khung
# 135x240 RGB565 (giới hạn lấy từ mã driver chính hãng, xem protocol_s75.py).
MAX_FRAMES_LIMIT = 141
MAX_KB_LIMIT = 15 * 1024 - 1   # dưới 15 MB


@dataclass
class GifSettings:
    orientation: str = "portrait"  # "landscape" 240x135 | "portrait" 135x240 (hợp video TikTok)
    width: int = 135
    height: int = 240
    rotate_landscape: int = 90     # màn vật lý đặt dọc: GIF ngang được xoay 90 hoặc 270 độ khi gửi
    fps: int = 12
    max_seconds: float = 10.0      # 12 fps x 10 s = 120 khung (tối đa 141), gửi mất khoảng 3,5 phút
    skip_seconds: float = 1.0  # bỏ qua đoạn đầu video
    max_colors: int = 128
    max_frames: int = MAX_FRAMES_LIMIT
    max_kb: int = 4096         # driver cho tối đa ~15 MB; nhỏ hơn thì upload nhanh hơn

    def normalized(self) -> "GifSettings":
        if self.orientation not in SCREEN_SIZES:
            self.orientation = "portrait"
        self.width, self.height = SCREEN_SIZES[self.orientation]
        self.rotate_landscape = 270 if int(self.rotate_landscape) == 270 else 90
        self.fps = min(30, max(1, int(self.fps)))
        self.max_frames = min(MAX_FRAMES_LIMIT, max(1, int(self.max_frames)))
        self.max_kb = min(MAX_KB_LIMIT, max(64, int(self.max_kb)))
        self.max_colors = min(256, max(2, int(self.max_colors)))
        self.max_seconds = max(0.5, float(self.max_seconds))
        self.skip_seconds = max(0.0, float(self.skip_seconds))
        return self


@dataclass
class DeviceSettings:
    mode: str = "usb"         # "usb" (gửi lên phím) | "dryrun" (chỉ lưu file)
    vid: int = 0
    pid: int = 0
    usage_page: int = 0       # 0 = không lọc
    interface: int = -1       # -1 = không lọc


@dataclass
class Config:
    source: str = "tiktok"
    topics: list[str] = field(default_factory=lambda: ["Mèo"])
    keywords: list[str] = field(default_factory=list)   # "#hashtag" hoặc "@tàikhoản" (không ký tự đầu = hashtag)
    urls: list[str] = field(default_factory=list)
    giphy_api_key: str = ""
    cookies_browser: str = ""   # "", "chrome", "edge", "firefox" - giúp TikTok bớt chặn
    interval_days: int = 1
    change_hour: int = 8        # giờ trong ngày sẽ đổi GIF (0-23)
    theme: str = "system"       # "system" | "light" | "dark"
    autostart_init: bool = False  # đã tự bật "khởi động cùng Windows" lần đầu chưa
    gif: GifSettings = field(default_factory=GifSettings)
    device: DeviceSettings = field(default_factory=DeviceSettings)

    def search_terms(self) -> list[str]:
        """Danh sách mục tìm, mỗi mục bắt đầu bằng '#' (hashtag) hoặc '@' (tài khoản)."""
        terms = [f"#{tag}" for t in self.topics for tag in TOPICS.get(t, [])]
        for k in self.keywords:
            k = k.strip()
            if not k:
                continue
            if k.startswith("@"):
                if len(k) > 1:
                    terms.append("@" + k[1:].strip().replace(" ", ""))
            else:
                tag = k.lstrip("#").strip()
                if tag:
                    terms.append("#" + tag)
        return list(dict.fromkeys(terms))  # bỏ trùng, giữ thứ tự

    def plain_terms(self) -> list[str]:
        """Từ khoá không kèm # / @ (cho Giphy)."""
        return [t[1:] for t in self.search_terms()]

    def normalized(self) -> "Config":
        # cấu hình cũ: hai nguồn TikTok riêng -> gộp làm một
        if self.source == "tiktok_user":
            self.keywords = [k if k.strip().startswith(("@", "#")) else "@" + k.strip()
                             for k in self.keywords if k.strip()]
        if self.source in ("tiktok_tag", "tiktok_user") or self.source not in SOURCES:
            self.source = "tiktok"
        self.interval_days = max(MIN_INTERVAL_DAYS, int(self.interval_days))
        self.change_hour = min(23, max(0, int(self.change_hour)))
        self.gif.normalized()
        return self


def _ensure_dirs() -> None:
    for d in (APP_DIR, CACHE_DIR, OUTPUT_DIR):
        d.mkdir(parents=True, exist_ok=True)


def load_config() -> Config:
    _ensure_dirs()
    if not CONFIG_FILE.exists():
        return Config()
    raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig"))  # -sig: chịu được BOM (sửa bằng Notepad)
    gif_raw = raw.pop("gif", {})
    gif = GifSettings(**{k: v for k, v in gif_raw.items() if k in GifSettings.__dataclass_fields__})
    dev_raw = raw.pop("device", {})
    dev = DeviceSettings(**{k: v for k, v in dev_raw.items() if k in DeviceSettings.__dataclass_fields__})
    known = {k: v for k, v in raw.items() if k in Config.__dataclass_fields__}
    return Config(**known, gif=gif, device=dev).normalized()


def save_config(cfg: Config) -> None:
    _ensure_dirs()
    cfg.normalized()
    CONFIG_FILE.write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2), encoding="utf-8")


def load_state() -> dict:
    _ensure_dirs()
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8-sig"))
    return {"last_change": None, "history": [], "last_gif": None, "last_error": None}


def save_state(state: dict) -> None:
    _ensure_dirs()
    state["history"] = state.get("history", [])[-500:]
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
