"""Preview picture (1200x630) shown when a job link is shared on WhatsApp, LinkedIn, etc.

Drawn with Pillow in the site's style. Fonts are Bricolage Grotesque and Public Sans
(SIL Open Font License, see jobs/fonts/OFL-*.txt).
"""
import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1200, 630
FONTS = Path(__file__).resolve().parent / "fonts"
INK, INK2, GREEN, GREEN_DEEP, GREEN_TINT = (23, 34, 30), (76, 91, 85), (30, 107, 87), (21, 77, 63), (220, 234, 227)
MARIGOLD, PAPER, GROUND, SAND, LINE = (240, 178, 58), (251, 252, 250), (238, 242, 238), (244, 235, 211), (211, 220, 214)


def _font(name, size, weight):
    try:
        f = ImageFont.truetype(str(FONTS / name), size)
        f.set_variation_by_name(weight)
        return f
    except (OSError, ValueError):
        return ImageFont.load_default(size)


def _wrap(draw, text, font, width, max_lines):
    words, lines, line = text.split(), [], ""
    for w in words:
        test = f"{line} {w}".strip()
        if draw.textlength(test, font=font) <= width:
            line = test
        else:
            if line:
                lines.append(line)
            line = w
    if line:
        lines.append(line)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and draw.textlength(lines[-1] + "…", font=font) > width:
            lines[-1] = lines[-1][:-1]
        lines[-1] = lines[-1].rstrip() + "…"
    return lines


def _background():
    img = Image.new("RGB", (W, H), GROUND)
    # diagonal green -> sand band across the top, like the home page hero
    band = Image.new("RGB", (W, H))
    bd = ImageDraw.Draw(band)
    for x in range(W):
        t = x / W
        c = tuple(int(GREEN_TINT[i] * (1 - t) + SAND[i] * t) for i in range(3))
        bd.line([(x, 0), (x, H)], fill=c)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon([(0, 0), (W, 0), (W, int(H * .78)), (0, H)], fill=255)
    img.paste(band, (0, 0), mask)
    # fine dot pattern
    d = ImageDraw.Draw(img)
    for y in range(14, H, 26):
        for x in range(14, W, 26):
            d.ellipse([x - 1, y - 1, x + 1, y + 1], fill=(205, 216, 209))
    # marigold accent along the band edge
    d.line([(0, H - 2), (W, int(H * .78))], fill=MARIGOLD, width=3)
    return img


def _card(size, angle, lines):
    """A paper card with a soft shadow, rotated, for the decorative stack."""
    cw, ch = size
    layer = Image.new("RGBA", (cw + 80, ch + 80), (0, 0, 0, 0))
    shadow = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([40, 52, 40 + cw, 52 + ch], 26, fill=(23, 34, 30, 70))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    layer.alpha_composite(shadow)
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([40, 40, 40 + cw, 40 + ch], 26, fill=PAPER + (255,), outline=LINE + (255,), width=2)
    y = 76
    for w, color, h in lines:
        d.rounded_rectangle([72, y, 72 + int((cw - 64) * w), y + h], h // 2, fill=color + (255,))
        y += h + 18
    return layer.rotate(angle, resample=Image.BICUBIC, expand=True)


def render(title, company, chips, footer, brand="Tharick HR"):
    img = _background().convert("RGBA")
    # decorative card stack on the right
    back = _card((330, 380), -8, [(.5, LINE, 18), (.8, LINE, 14), (.6, LINE, 14)])
    img.alpha_composite(back, (W - 420, 150))
    front = _card((330, 380), 4, [(.45, INK2, 16), (.85, INK, 26), (.7, LINE, 14),
                                  (.3, GREEN_TINT, 30), (.45, MARIGOLD, 34)])
    img.alpha_composite(front, (W - 470, 110))

    d = ImageDraw.Draw(img)
    x = 72
    # brand
    d.rounded_rectangle([x, 60, x + 44, 104], 11, fill=GREEN)
    d.rectangle([x + 11, 72, x + 33, 74], fill=MARIGOLD)
    d.rounded_rectangle([x + 11, 72, x + 33, 92], 4, outline=MARIGOLD, width=3)
    d.text((x + 60, 82), brand, font=_font("BricolageGrotesque.ttf", 32, "ExtraBold"), fill=INK, anchor="lm")
    bw = d.textlength(brand, font=_font("BricolageGrotesque.ttf", 32, "ExtraBold"))
    d.text((x + 76 + bw, 84), "Careers", font=_font("PublicSans.ttf", 26, "Regular"), fill=INK2, anchor="lm")

    text_w = W - 560
    y = 170
    if company:
        d.text((x, y), company[:48], font=_font("PublicSans.ttf", 30, "SemiBold"), fill=INK2)
        y += 52
    size = 80 if len(title) <= 22 else 68 if len(title) <= 40 else 58
    tf = _font("BricolageGrotesque.ttf", size, "ExtraBold")
    for line in _wrap(d, title, tf, text_w, 2):
        d.text((x - 3, y), line, font=tf, fill=INK)
        y += int(size * 1.06)
    y += 18
    cf = _font("PublicSans.ttf", 24, "SemiBold")
    cx = x
    for chip in [c for c in chips if c][:4]:
        tw = d.textlength(chip, font=cf)
        if cx + tw + 32 > x + text_w:
            break
        d.rounded_rectangle([cx, y, cx + tw + 32, y + 44], 12, fill=(255, 255, 255), outline=LINE, width=2)
        d.text((cx + 16, y + 22), chip, font=cf, fill=INK2, anchor="lm")
        cx += tw + 44
    # apply pill + address
    pf = _font("PublicSans.ttf", 28, "Bold")
    label = "Apply now"
    lw = d.textlength(label, font=pf)
    d.rounded_rectangle([x, H - 128, x + lw + 56, H - 64], 18, fill=MARIGOLD)
    d.text((x + 28, H - 96), label, font=pf, fill=(36, 26, 5), anchor="lm")
    d.text((x + lw + 80, H - 96), footer[:60], font=_font("PublicSans.ttf", 26, "Medium"), fill=GREEN_DEEP, anchor="lm")

    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=86, optimize=True, progressive=True)
    return out.getvalue()


@lru_cache(maxsize=64)
def job_image(job_id, version, title, company, chips, footer, brand):
    """Cached per job version (the job's last update time)."""
    return render(title, company, list(chips), footer, brand)
