"""Vẽ icon app (assets/icon.ico): màn hình dọc nhỏ trên nền bàn phím."""

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "assets" / "icon.ico"


def draw(size: int = 256) -> Image.Image:
    s = size / 256
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # thân bàn phím
    d.rounded_rectangle((8 * s, 40 * s, 248 * s, 216 * s), radius=36 * s, fill=(32, 36, 44, 255))
    # các phím
    for row in range(3):
        for col in range(4):
            x0 = (28 + col * 34) * s
            y0 = (66 + row * 44) * s
            d.rounded_rectangle((x0, y0, x0 + 26 * s, y0 + 32 * s), radius=6 * s, fill=(70, 78, 92, 255))
    # màn hình dọc với dải màu kiểu GIF
    sx0, sy0, sx1, sy1 = 172 * s, 58 * s, 230 * s, 198 * s
    d.rounded_rectangle((sx0 - 4 * s, sy0 - 4 * s, sx1 + 4 * s, sy1 + 4 * s), radius=10 * s, fill=(10, 10, 14, 255))
    grad = Image.new("RGBA", (int(sx1 - sx0), int(sy1 - sy0)))
    gd = ImageDraw.Draw(grad)
    h = grad.height
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(87 + (255 - 87) * t)
        g = int(200 - 120 * t)
        b = int(255 - 80 * t)
        gd.line((0, y, grad.width, y), fill=(r, g, b, 255))
    mask = Image.new("L", grad.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, grad.width - 1, grad.height - 1), radius=6 * s, fill=255)
    im.paste(grad, (int(sx0), int(sy0)), mask)
    # nút play
    cx, cy = (sx0 + sx1) / 2, (sy0 + sy1) / 2
    d.polygon([(cx - 10 * s, cy - 14 * s), (cx - 10 * s, cy + 14 * s), (cx + 14 * s, cy)], fill=(255, 255, 255, 230))
    return im


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    draw().save(OUT, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    draw().save(OUT.with_suffix(".png"))
    print("saved", OUT)
