"""
Renders a branded image card from brand kit + content, using Pillow only
(no headless browser dependency -- keeps this portable to run anywhere,
including a small VPS with no GPU/display).

Handles RTL (Persian/Arabic) shaping via arabic_reshaper + python-bidi.
"""

import os
from PIL import Image, ImageDraw, ImageFont

import arabic_reshaper
from bidi.algorithm import get_display

from core.brand_kit import font_path


def _shape_text(text: str, rtl: bool) -> str:
    if not rtl:
        return text
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int, rtl: bool) -> list:
    """
    Word-wraps text to fit max_width. Wraps on the LOGICAL (unshaped) text
    first, then shapes each finished line -- shaping per-line, not per-word,
    keeps Arabic/Persian letter joining correct within a line.
    """
    words = text.split()
    lines = []
    current = []

    for word in words:
        trial = current + [word]
        trial_text = " ".join(trial)
        shaped_trial = _shape_text(trial_text, rtl)
        w = draw.textlength(shaped_trial, font=font)
        if w <= max_width or not current:
            current = trial
        else:
            lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))

    return [_shape_text(line, rtl) for line in lines]


def render_card(
    brand_kit: dict,
    image_size: tuple,
    card_title: str,
    card_body: str,
    department_label: str = None,
    department_color: str = None,
    output_path: str = "output/card.png",
) -> str:
    width, height = image_size
    colors = brand_kit["colors"]
    rtl = brand_kit.get("rtl", False)

    bg = Image.new("RGB", (width, height), colors["background"])
    draw = ImageDraw.Draw(bg)

    margin = int(width * 0.08)
    content_width = width - 2 * margin

    # --- top accent bar ---
    bar_height = int(height * 0.018)
    draw.rectangle([0, 0, width, bar_height], fill=colors["primary"])

    # --- department tag (top) ---
    y = margin
    if department_label:
        # mono fonts (e.g. JetBrains Mono) typically lack Persian/Arabic glyphs --
        # fall back to the heading font for RTL brands so tags don't render as boxes.
        tag_font_path = font_path(brand_kit, "body") if rtl else font_path(brand_kit, "mono")
        tag_font = ImageFont.truetype(tag_font_path, size=int(width * 0.028))
        tag_text = _shape_text(department_label.upper() if not rtl else department_label, rtl)
        tag_color = department_color or colors["accent"]

        text_w = draw.textlength(tag_text, font=tag_font)
        pad_x, pad_y = int(width * 0.02), int(width * 0.012)
        tag_box = [margin, y, margin + text_w + 2 * pad_x, y + int(width * 0.05)]
        draw.rounded_rectangle(tag_box, radius=int(width * 0.012), fill=tag_color)
        text_x = margin + pad_x
        text_y = y + (tag_box[3] - tag_box[1] - tag_font.size) // 2
        draw.text((text_x, text_y), tag_text, font=tag_font, fill=colors["background"])
        y = tag_box[3] + int(height * 0.04)
    else:
        y += int(height * 0.02)

    # --- title ---
    heading_font_path = font_path(brand_kit, "heading")
    title_size = int(width * 0.078)
    title_font = ImageFont.truetype(heading_font_path, size=title_size)
    title_lines = _wrap_text(draw, card_title, title_font, content_width, rtl)

    line_height = int(title_size * 1.28)
    for line in title_lines:
        line_w = draw.textlength(line, font=title_font)
        x = (width - line_w - margin) if rtl else margin
        # for RTL we still left/right-align to the margin side, not centered
        x = margin if not rtl else (width - margin - line_w)
        draw.text((x, y), line, font=title_font, fill=colors["primary"])
        y += line_height

    y += int(height * 0.035)

    # --- divider ---
    divider_w = int(width * 0.14)
    div_x = margin if not rtl else (width - margin - divider_w)
    draw.rectangle([div_x, y, div_x + divider_w, y + int(height * 0.007)], fill=colors["secondary"])
    y += int(height * 0.05)

    # --- body ---
    body_font_path = font_path(brand_kit, "body")
    body_size = int(width * 0.034)
    body_font = ImageFont.truetype(body_font_path, size=body_size)
    body_lines = _wrap_text(draw, card_body, body_font, content_width, rtl)

    body_line_height = int(body_size * 1.5)
    for line in body_lines:
        line_w = draw.textlength(line, font=body_font)
        x = margin if not rtl else (width - margin - line_w)
        draw.text((x, y), line, font=body_font, fill=colors["text_muted"])
        y += body_line_height

    # --- footer: brand name, bottom ---
    footer_font = ImageFont.truetype(heading_font_path, size=int(width * 0.03))
    footer_text = _shape_text(brand_kit.get("name_local") or brand_kit["name"], rtl)
    footer_y = height - margin - int(width * 0.03)
    footer_w = draw.textlength(footer_text, font=footer_font)
    footer_x = margin if not rtl else (width - margin - footer_w)
    draw.text((footer_x, footer_y), footer_text, font=footer_font, fill=colors["secondary"])

    # bottom accent bar mirrors the top one
    draw.rectangle([0, height - bar_height, width, height], fill=colors["primary"])

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    bg.save(output_path, "PNG")
    return output_path
