"""Lấy video / GIF từ internet theo cấu hình."""

from __future__ import annotations

import logging
import random
import re
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import requests

from .config import CACHE_DIR, Config

log = logging.getLogger(__name__)


class SourceError(RuntimeError):
    pass


@dataclass
class Media:
    path: Path        # file video/gif đã tải về
    origin: str       # link gốc, để lưu lịch sử và tránh lặp
    is_gif: bool = False


_cookies_broken = False  # đọc cookie trình duyệt lỗi -> bỏ cookie cho tới khi tắt app


def _ydl_opts(cfg: Config, extra: dict | None = None) -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": False,
        "socket_timeout": 30,
        "retries": 3,
    }
    if cfg.cookies_browser and not _cookies_broken:
        opts["cookiesfrombrowser"] = (cfg.cookies_browser,)
    if extra:
        opts.update(extra)
    return opts


def _with_cookie_fallback(cfg: Config, fn):
    """Chạy fn(); nếu lỗi do không đọc được cookie trình duyệt thì chạy lại không dùng cookie.

    Chrome/Edge khoá file cookie khi đang mở và mã hoá cookie (app-bound encryption),
    nên yt-dlp thường không đọc được trên Windows.
    """
    global _cookies_broken
    try:
        return fn()
    except Exception as e:
        if not cfg.cookies_browser or _cookies_broken or "cookie" not in str(e).lower():
            raise
        _cookies_broken = True
        log.warning("Không đọc được cookie của %s (%s). Tiếp tục không dùng cookie.",
                    cfg.cookies_browser, str(e).splitlines()[0][:120])
        return fn()


def tag_variants(term: str) -> list[str]:
    """'Gái xinh lắc hông' -> ['gaixinhlachong', 'gáixinhlắchông'].

    Hashtag TikTok không có dấu cách; bản không dấu thường là bản phổ biến.
    """
    raw = re.sub(r"[\s#]+", "", term.strip().lower())
    nfd = unicodedata.normalize("NFD", raw.replace("đ", "d"))
    ascii_ = re.sub(r"[^a-z0-9_]", "", "".join(c for c in nfd if unicodedata.category(c) != "Mn"))
    return [t for t in dict.fromkeys([ascii_, raw]) if t]


@dataclass
class VideoItem:
    """Một video trong danh sách để người dùng chọn."""
    url: str
    thumb: str = ""        # link ảnh bìa
    title: str = ""
    duration: float = 0    # giây (0 = không rõ)
    views: int = 0


def _user_items(cfg: Config, url: str, limit: int = 30) -> list[VideoItem]:
    """Video của một tài khoản (@user) qua yt-dlp, không tải video."""
    import yt_dlp

    def run():
        opts = _ydl_opts(cfg, {"extract_flat": "in_playlist", "playlistend": limit})
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=False)

    info = _with_cookie_fallback(cfg, run)
    items = []
    for e in info.get("entries") or [info]:
        if not e:
            continue
        link = e.get("url") or e.get("webpage_url")
        if link and e.get("id") and not link.startswith("http"):
            link = f"https://www.tiktok.com/@_/video/{e['id']}"
        if not link:
            continue
        fmts = e.get("formats")
        if fmts and not any((f.get("vcodec") or "none") != "none" for f in fmts):
            continue  # bài đăng dạng ảnh: chỉ có âm thanh
        thumbs = e.get("thumbnails") or []
        items.append(VideoItem(link, thumbs[0].get("url", "") if thumbs else "",
                               (e.get("title") or e.get("description") or "").strip(),
                               float(e.get("duration") or 0), int(e.get("view_count") or 0)))
    return items


def _tag_items(tag: str, limit: int = 40) -> list[VideoItem]:
    """Trang hashtag TikTok cần JavaScript, nên mở ẩn bằng Edge/Chrome có sẵn trên máy.

    Trả về [] nếu hashtag không có video (trang trống).
    """
    from playwright.sync_api import TimeoutError as PwTimeout
    from playwright.sync_api import sync_playwright

    url = f"https://www.tiktok.com/tag/{tag}"
    last_err: Exception | None = None
    with sync_playwright() as p:
        for channel in ("msedge", "chrome", None):
            try:
                b = p.chromium.launch(channel=channel, headless=True,
                                      args=["--disable-blink-features=AutomationControlled"])
            except Exception as e:  # noqa: BLE001 - thử trình duyệt khác
                last_err = e
                continue
            try:
                pg = b.new_page()
                pg.goto(url, wait_until="domcontentloaded", timeout=60000)
                try:
                    pg.wait_for_selector('a[href*="/video/"]', timeout=15000)
                except PwTimeout:
                    return []
                pg.mouse.wheel(0, 4000)  # cuộn để tải thêm video
                pg.wait_for_timeout(2500)
                raw = pg.eval_on_selector_all('a[href*="/video/"]', """els => els.map(a => {
                    const img = a.querySelector('img');
                    return {href: a.href, img: img ? (img.currentSrc || img.src) : '', alt: img ? img.alt : ''};
                })""")
            finally:
                b.close()
            items: dict[str, VideoItem] = {}
            for r in raw:
                link = r["href"].split("?")[0]
                # bài đăng dạng ảnh có link /photo/ nên đã bị loại bởi bộ chọn a[href*="/video/"]
                it = items.setdefault(link, VideoItem(link))
                if r["img"] and not it.thumb:
                    it.thumb, it.title = r["img"], _clean_alt(r["alt"] or "")
            return list(items.values())[:limit]
    raise SourceError(f"Không mở được trình duyệt Edge/Chrome để đọc {url}: {last_err}")


def _clean_alt(alt: str) -> str:
    # alt kiểu "Mô tả created by Tên with nhạc nền" -> chỉ giữ phần mô tả
    return re.split(r"\s+created by\s+", alt, maxsplit=1)[0].strip()


def list_videos(cfg: Config, term: str) -> tuple[str, list[VideoItem]]:
    """term là '#hashtag' hoặc '@tàikhoản'. Trả về (trang đã đọc, danh sách video)."""
    term = term.strip()
    if term.startswith("@"):
        page = f"https://www.tiktok.com/@{term[1:].strip().replace(' ', '')}"
        return page, _user_items(cfg, page)
    page = ""
    for tag in tag_variants(term.lstrip("#")):
        page = f"https://www.tiktok.com/tag/{tag}"
        items = _tag_items(tag)
        if items:
            return page, items
        log.info("Hashtag #%s không có video", tag)
    return page, []


def _download_video(cfg: Config, url: str) -> Path:
    import yt_dlp

    def run() -> Path:
        opts = _ydl_opts(cfg, {
            "outtmpl": str(CACHE_DIR / "%(id)s.%(ext)s"),
            "noplaylist": True,
            # bản nhỏ là đủ, màn phím chỉ vài trăm pixel. Bắt buộc có hình: bài đăng dạng ảnh
            # của TikTok chỉ có bản âm thanh -> yt-dlp báo lỗi -> chuyển sang video khác.
            "format": ("best[height<=720][vcodec!=none][ext=mp4]/best[height<=720][vcodec!=none]"
                       "/bestvideo[height<=720]/best[vcodec!=none]"),
        })
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            return Path(ydl.prepare_filename(info))

    path = _with_cookie_fallback(cfg, run)
    if not path.exists():
        raise SourceError(f"Tải video thất bại: {url}")
    if path.suffix.lower() in (".m4a", ".mp3", ".aac", ".opus", ".wav"):
        path.unlink(missing_ok=True)
        raise SourceError(f"Bài đăng không có video (chỉ có âm thanh): {url}")
    return path


def _candidates(links: list[str], history: list[str], n: int = 8) -> list[str]:
    seen = set(history)
    fresh = [l for l in links if l not in seen]
    random.shuffle(fresh)
    return fresh[:n]


def _pick_new(links: list[str], history: list[str]) -> str | None:
    seen = set(history)
    fresh = [l for l in links if l not in seen]
    pool = fresh or links
    return random.choice(pool) if pool else None


def _list_links(cfg: Config, term: str) -> tuple[str, list[str]]:
    page, items = list_videos(cfg, term)
    return page, [it.url for it in items]


def fetch_url(cfg: Config, url: str) -> Media:
    """Tải đúng một video người dùng đã chọn."""
    if url.lower().split("?")[0].endswith(".gif"):
        return Media(_download_file(url, ".gif"), url, is_gif=True)
    return Media(_download_video(cfg, url), url)


def _from_tiktok(cfg: Config, history: list[str]) -> Media:
    terms = cfg.search_terms()
    if not terms:
        raise SourceError("Chưa chọn chủ đề, cũng chưa nhập #hashtag hay @tài khoản nào.")
    random.shuffle(terms)
    errors = []
    for term in terms[:5]:
        page = term
        try:
            page, links = _list_links(cfg, term)
            if not links:
                why = "tài khoản không tồn tại hoặc riêng tư?" if term.startswith("@") else "hashtag ít người dùng?"
                errors.append(f"{term}: không có video ({why})")
                continue
            cands = _candidates(links, history)
            if not cands:
                errors.append(f"{page}: đã dùng hết video")
                continue
            last_fail = ""
            for link in cands:
                try:
                    path = _download_video(cfg, link)
                except Exception as e:  # noqa: BLE001 - video riêng tư/bị xoá: thử video khác
                    last_fail = str(e).splitlines()[0][:150]
                    log.warning("Không tải được %s: %s", link, last_fail)
                    continue
                log.info("Chọn video %s từ %s", link, page)
                return Media(path, link)
            errors.append(f"{page}: {len(cands)} video tải lỗi ({last_fail})")
        except Exception as e:  # noqa: BLE001 - thử term khác
            log.warning("Lỗi lấy %s: %s", page, e)
            errors.append(f"{page}: {str(e).splitlines()[0][:150]}")
            time.sleep(2)
    raise SourceError("Không lấy được video TikTok:\n" + "\n".join(errors))


def _from_url_list(cfg: Config, history: list[str]) -> Media:
    urls = [u.strip() for u in cfg.urls if u.strip()]
    link = _pick_new(urls, history)
    if not link:
        raise SourceError("Danh sách link đang trống.")
    if link.lower().split("?")[0].endswith(".gif"):
        return Media(_download_file(link, ".gif"), link, is_gif=True)
    return Media(_download_video(cfg, link), link)


def _download_file(url: str, suffix: str) -> Path:
    path = CACHE_DIR / f"dl_{abs(hash(url))}{suffix}"
    with requests.get(url, timeout=60, stream=True) as r:
        r.raise_for_status()
        with open(path, "wb") as f:
            for chunk in r.iter_content(65536):
                f.write(chunk)
    return path


def _from_giphy(cfg: Config, history: list[str]) -> Media:
    if not cfg.giphy_api_key:
        raise SourceError("Nguồn Giphy cần API key (tạo miễn phí ở developers.giphy.com).")
    terms = cfg.plain_terms() or ["funny"]
    term = random.choice(terms)
    r = requests.get(
        "https://api.giphy.com/v1/gifs/search",
        params={"api_key": cfg.giphy_api_key, "q": term, "limit": 50, "rating": "pg-13"},
        timeout=30,
    )
    r.raise_for_status()
    items = r.json().get("data", [])
    by_link = {}
    for it in items:
        imgs = it.get("images", {})
        best = imgs.get("downsized_medium") or imgs.get("original") or {}
        mp4 = (imgs.get("original_mp4") or {}).get("mp4")
        if mp4 or best.get("url"):
            by_link[it.get("url") or best.get("url")] = (mp4, best.get("url"))
    link = _pick_new(list(by_link), history)
    if not link:
        raise SourceError(f"Giphy không có kết quả cho '{term}'.")
    mp4, gif = by_link[link]
    if mp4:
        return Media(_download_file(mp4, ".mp4"), link)
    return Media(_download_file(gif, ".gif"), link, is_gif=True)


def fetch_media(cfg: Config, history: list[str]) -> Media:
    if cfg.source in ("tiktok", "tiktok_tag", "tiktok_user"):
        return _from_tiktok(cfg, history)
    if cfg.source == "url_list":
        return _from_url_list(cfg, history)
    if cfg.source == "giphy":
        return _from_giphy(cfg, history)
    raise SourceError(f"Nguồn không hợp lệ: {cfg.source}")


KEEP_FILES = {"keyboard.gif", "preview.gif"}


def drop_media(media: "Media | None") -> None:
    """Xoá video đã tải sau khi chuyển xong GIF (gửi lại thì dùng GIF, không cần video)."""
    if media is None:
        return
    try:
        media.path.unlink(missing_ok=True)
    except OSError:
        pass


def clean_cache(max_age_hours: float = 1) -> None:
    """Dọn file sót lại (tải lỗi giữa chừng, .part, ...) cũ hơn max_age_hours.

    Không xoá file mới, vì cửa sổ app và tiến trình chạy ngầm có thể đang cùng dùng thư mục cache.
    """
    cutoff = time.time() - max_age_hours * 3600
    for p in CACHE_DIR.glob("*"):
        if p.name in KEEP_FILES:
            continue
        try:
            if p.is_file() and p.stat().st_mtime < cutoff:
                p.unlink()
        except OSError:
            pass
