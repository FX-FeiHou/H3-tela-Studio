# -*- coding: utf-8 -*-
"""做启动器图标：把小肥猴头像从原图标里抠出来，放到重新画的紫色底上，下面配 tela 字标。

用法：python make_icon.py <源图标.ico 或 .png> [输出目录] [方案 a|b|c]
产出：launcher.ico（多尺寸；32 像素以下的小尺寸不放字，只留头像）、icon-256.png、icon-preview.png
"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

HERE = Path(__file__).resolve().parent
SRC = Path(sys.argv[1])
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE
STYLE = sys.argv[3] if len(sys.argv) > 3 else "a"
S = 1024


def load(src):
    im = Image.open(src)
    if src.suffix.lower() == ".ico":
        im.size = max(im.info.get("sizes", {(256, 256)}))
        im.load()
    return im.convert("RGBA").resize((S, S), Image.LANCZOS)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vgrad(size, stops):
    """竖向多段渐变。stops = [(位置 0-1, (r,g,b)), ...]"""
    w, h = size
    col = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / (h - 1)
        for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
            if p0 <= t <= p1:
                col.putpixel((0, y), lerp(c0, c1, (t - p0) / max(1e-6, p1 - p0)))
                break
    return col.resize((w, h))


def mascot_matte(src):
    """原图标里头像是亮的、底是暗的：按亮度抠出头像（连带星星），去掉外圈那条环线。"""
    v = src.convert("HSV").getchannel("V")
    m = v.point(lambda x: 0 if x < 120 else min(255, int((x - 120) * 255 / 70)))
    # 外圈环线在半径 0.43S 以外，头像在里面
    keep = Image.new("L", (S, S), 0)
    r = int(S * 0.405)
    ImageDraw.Draw(keep).ellipse((S // 2 - r, S // 2 - r, S // 2 + r, S // 2 + r), fill=255)
    return ImageChops.multiply(m, keep.filter(ImageFilter.GaussianBlur(4)))


def rounded(size, radius):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return m


def font(size):
    for name in ("seguibl.ttf", "segoeuib.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            pass
    return ImageFont.load_default()


def wordmark(height, tracking=0.02):
    """tela 字标：白到浅粉的渐变字，返回 RGBA 小图。"""
    f = font(height)
    txt = "tela"
    d = ImageDraw.Draw(Image.new("L", (10, 10)))
    widths = [d.textlength(c, font=f) for c in txt]
    gap = height * tracking
    w = int(sum(widths) + gap * (len(txt) - 1)) + 8
    box = d.textbbox((0, 0), txt, font=f)
    h = box[3] + 8
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    x = 4
    for c, cw in zip(txt, widths):
        md.text((x, 0), c, font=f, fill=255)
        x += cw + gap
    bb = mask.getbbox()
    mask = mask.crop(bb)
    fill = vgrad(mask.size, [(0, (255, 255, 255)), (1, (247, 205, 240))]).convert("RGBA")
    fill.putalpha(mask)
    return fill


def build(with_text=True, style="a"):
    src = load(SRC)
    # 底：深紫到紫红的斜向光感
    bg = vgrad((S, S), [(0, (64, 38, 140)), (0.55, (44, 24, 104)), (1, (30, 14, 74))]).convert("RGBA")
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((int(S * 0.10), int(-S * 0.28), int(S * 0.90), int(S * 0.52)), fill=(164, 110, 255, 120))
    gd.ellipse((int(S * 0.30), int(S * 0.62), int(S * 1.20), int(S * 1.40)), fill=(226, 92, 190, 105))
    bg = Image.alpha_composite(bg, glow.filter(ImageFilter.GaussianBlur(S * 0.11)))

    # 头像：带字时缩小上移，给字标让位置；不带字时居中放大
    matte = mascot_matte(src)
    hair = src.copy()
    hair.putalpha(matte)
    box = matte.getbbox()
    hair = hair.crop(box)
    scale = (0.60 if with_text else 0.84) * S / hair.height
    if hair.width * scale > S * 0.80:
        scale = S * 0.80 / hair.width
    hair = hair.resize((int(hair.width * scale), int(hair.height * scale)), Image.LANCZOS)
    hx, hy = (S - hair.width) // 2, int(S * (0.075 if with_text else 0.08))
    halo = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    halo.paste(Image.new("RGBA", hair.size, (214, 170, 255, 255)), (hx, hy), hair.getchannel("A"))
    halo.putalpha(halo.getchannel("A").filter(ImageFilter.GaussianBlur(S * 0.03)).point(lambda x: int(x * 0.45)))
    bg = Image.alpha_composite(bg, halo)
    bg.alpha_composite(hair, (hx, hy))

    if with_text:
        wm = wordmark(int(S * 0.27))
        target_w = int(S * (0.50 if style != "c" else 0.44))
        wm = wm.resize((target_w, int(wm.height * target_w / wm.width)), Image.LANCZOS)
        wx, wy = (S - wm.width) // 2, int(S * 0.905) - wm.height
        if style == "b":
            # 字标垫一条磨砂胶囊
            pad_x, pad_y = int(S * 0.07), int(S * 0.035)
            pill = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            ImageDraw.Draw(pill).rounded_rectangle((wx - pad_x, wy - pad_y, wx + wm.width + pad_x, wy + wm.height + pad_y), radius=S, fill=(20, 8, 52, 150), outline=(205, 170, 255, 110), width=4)
            bg = Image.alpha_composite(bg, pill)
        sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        sh.paste(Image.new("RGBA", wm.size, (24, 8, 60, 255)), (wx, wy + int(S * 0.008)), wm.getchannel("A"))
        sh.putalpha(sh.getchannel("A").filter(ImageFilter.GaussianBlur(S * 0.012)).point(lambda x: int(x * 0.7)))
        bg = Image.alpha_composite(bg, sh)
        bg.alpha_composite(wm, (wx, wy))

    # 圆角方形 + 一圈很淡的亮边
    mask = rounded(S, int(S * 0.225))
    edge = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(edge).rounded_rectangle((5, 5, S - 6, S - 6), radius=int(S * 0.22), outline=(210, 180, 255, 95), width=7)
    bg = Image.alpha_composite(bg, edge)
    bg.putalpha(mask)
    return bg


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    big, small = build(True, STYLE), build(False, STYLE)
    big.resize((256, 256), Image.LANCZOS).save(OUT / "icon-256.png")
    big.resize((512, 512), Image.LANCZOS).save(OUT / "icon-preview.png")
    small.resize((128, 128), Image.LANCZOS).save(OUT / "icon-small-preview.png")
    # 多尺寸 ico：大尺寸带字，40 像素以下只留头像（字太小看不清）
    frames = [(big if s >= 48 else small).resize((s, s), Image.LANCZOS) for s in (256, 128, 96, 64, 48, 40, 32, 24, 20, 16)]
    frames[0].save(OUT / "launcher.ico", format="ICO", append_images=frames[1:], sizes=[f.size for f in frames])
    print("ok", STYLE)
