"""Image redaction, OCR masking, and synthetic campus-item photo utilities."""

from __future__ import annotations

import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def mask_ocr_text(text: str) -> str:
    """Mask sensitive numeric digits and serial tokens in OCR text for public display."""
    if not text:
        return ""
    # Mask sequences of 3 or more digits (e.g. student IDs, phone numbers, serial numbers)
    masked = re.sub(r"\b([A-Z0-9-]*?)\d{3,}([A-Z0-9-]*)\b", lambda m: f"{m.group(1)}****{m.group(2)}", text)
    # Also mask remaining standalone 2+ digit runs inside codes
    masked = re.sub(r"\d{2,}", "****", masked)
    return masked.strip()


def _load_font(size: int) -> ImageFont.ImageFont:
    for candidate in ("arial.ttf", "DejaVuSans.ttf", "seguiemj.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    return ImageFont.load_default()


def create_redacted_preview(src_path: Path, dest_path: Path) -> Path:
    """Generate a blurred & watermarked public preview image to hide private details."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src_path) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        # Downsample + upsample pixelation followed by strong Gaussian blur
        small_w = max(24, w // 18)
        small_h = max(24, h // 18)
        pixelated = rgb.resize((small_w, small_h), Image.Resampling.BILINEAR).resize(
            (w, h), Image.Resampling.NEAREST
        )
        blurred = pixelated.filter(ImageFilter.GaussianBlur(radius=14))

        overlay = Image.new("RGBA", (w, h), (15, 23, 42, 70))
        composed = Image.alpha_composite(blurred.convert("RGBA"), overlay)
        draw = ImageDraw.Draw(composed)

        banner_h = max(38, h // 8)
        y0 = (h - banner_h) // 2
        draw.rectangle([(0, y0), (w, y0 + banner_h)], fill=(15, 23, 42, 185))

        font = _load_font(max(14, w // 26))
        label = "REDACTED PREVIEW  •  VERIFY OWNERSHIP TO UNLOCK"
        bbox = draw.textbbox((0, 0), label, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.text(
            ((w - tw) // 2, y0 + (banner_h - th) // 2 - 2),
            label,
            fill=(226, 232, 240, 245),
            font=font,
        )

        composed.convert("RGB").save(dest_path, format="JPEG", quality=88)
    return dest_path


def generate_campus_item_photo(
    dest_path: Path,
    *,
    bg_color: tuple[int, int, int],
    item_color: tuple[int, int, int],
    accent_color: tuple[int, int, int],
    shape: str,
    title_label: str,
    detail_lines: list[str],
    badge_text: str = "",
) -> Path:
    """Render a crisp, realistic studio-style campus item photo for demo/seed data."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    w, h = 640, 480
    img = Image.new("RGB", (w, h), bg_color)
    draw = ImageDraw.Draw(img)

    # Subtle tabletop surface gradient / shadow
    draw.rectangle([(0, 330), (w, h)], fill=(max(0, bg_color[0] - 18), max(0, bg_color[1] - 18), max(0, bg_color[2] - 18)))
    draw.ellipse([(130, 335), (510, 395)], fill=(max(0, bg_color[0] - 38), max(0, bg_color[1] - 38), max(0, bg_color[2] - 38)))

    font_lg = _load_font(26)
    font_md = _load_font(19)
    font_sm = _load_font(15)

    if shape == "card":
        # Campus ID card
        draw.rounded_rectangle([(135, 110), (505, 345)], radius=22, fill=item_color, outline=accent_color, width=4)
        draw.rectangle([(135, 110), (505, 168)], fill=accent_color)
        draw.text((160, 126), title_label, fill=(255, 255, 255), font=font_md)
        # Photo box
        draw.rounded_rectangle([(160, 190), (255, 305)], radius=10, fill=(215, 224, 238), outline=accent_color, width=2)
        draw.ellipse([(186, 206), (229, 249)], fill=(148, 163, 184))
        draw.chord([(172, 254), (243, 308)], 180, 360, fill=(148, 163, 184))
        for idx, line in enumerate(detail_lines[:4]):
            draw.text((275, 194 + idx * 30), line, fill=(30, 41, 59), font=font_sm)
    elif shape == "earbuds":
        # Charging case
        draw.rounded_rectangle([(205, 120), (435, 345)], radius=64, fill=item_color, outline=accent_color, width=4)
        draw.line([(208, 205), (432, 205)], fill=accent_color, width=4)
        draw.ellipse([(312, 224), (328, 240)], fill=(34, 197, 94))
        for idx, line in enumerate(detail_lines[:3]):
            draw.text((232, 252 + idx * 24), line, fill=(226, 232, 240), font=font_sm)
    elif shape == "powerbank":
        draw.rounded_rectangle([(185, 95), (455, 360)], radius=24, fill=item_color, outline=accent_color, width=4)
        draw.rectangle([(230, 125), (410, 145)], fill=accent_color)
        draw.text((215, 175), title_label, fill=(248, 250, 252), font=font_lg)
        for idx, line in enumerate(detail_lines[:3]):
            draw.text((215, 230 + idx * 28), line, fill=(203, 213, 225), font=font_sm)
    elif shape == "wallet":
        draw.rounded_rectangle([(150, 125), (490, 340)], radius=20, fill=item_color, outline=accent_color, width=4)
        draw.line([(165, 145), (475, 145)], fill=accent_color, width=2)
        draw.line([(165, 320), (475, 320)], fill=accent_color, width=2)
        # Peeking card/receipt
        draw.rectangle([(210, 95), (345, 130)], fill=(248, 250, 252), outline=(148, 163, 184), width=2)
        draw.text((222, 103), detail_lines[0] if detail_lines else "CARD", fill=(30, 41, 59), font=font_sm)
        for idx, line in enumerate(detail_lines[1:4]):
            draw.text((180, 185 + idx * 32), line, fill=(254, 243, 199), font=font_md)
    elif shape == "book":
        draw.rounded_rectangle([(175, 85), (470, 365)], radius=12, fill=item_color, outline=accent_color, width=4)
        draw.rectangle([(175, 85), (212, 365)], fill=accent_color)
        draw.rounded_rectangle([(245, 130), (435, 225)], radius=8, fill=(255, 255, 255))
        draw.text((258, 145), title_label, fill=(15, 23, 42), font=font_md)
        for idx, line in enumerate(detail_lines[:3]):
            draw.text((258, 182 + idx * 24), line, fill=(51, 65, 85), font=font_sm)
    elif shape == "bottle":
        # Water bottle
        draw.rounded_rectangle([(265, 72), (375, 118)], radius=10, fill=(30, 41, 59))
        draw.rounded_rectangle([(242, 112), (398, 362)], radius=32, fill=item_color, outline=accent_color, width=4)
        draw.text((262, 170), title_label, fill=(255, 255, 255), font=font_md)
        for idx, line in enumerate(detail_lines[:3]):
            draw.text((258, 220 + idx * 26), line, fill=(241, 245, 249), font=font_sm)
    else:
        # Generic tech/accessory (phone, glasses case, backpack/umbrella/watch)
        draw.rounded_rectangle([(175, 105), (465, 355)], radius=28, fill=item_color, outline=accent_color, width=4)
        draw.text((205, 145), title_label, fill=(248, 250, 252), font=font_lg)
        for idx, line in enumerate(detail_lines[:4]):
            draw.text((205, 200 + idx * 28), line, fill=(226, 232, 240), font=font_sm)

    if badge_text:
        draw.rounded_rectangle([(410, 285), (535, 330)], radius=14, fill=(250, 204, 21), outline=(161, 98, 7), width=3)
        draw.text((422, 298), badge_text, fill=(66, 32, 6), font=font_sm)

    img.save(dest_path, format="JPEG", quality=92)
    return dest_path
