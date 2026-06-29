"""
Loads a brand kit JSON file into a plain dict, with light validation.
This is the ONLY place that should know the brand kit's file structure --
everything downstream (renderer, llm prompts, bot) takes the loaded dict
and never re-parses JSON itself.
"""

import json
import os

REQUIRED_TOP_LEVEL = ["brand_id", "name", "voice", "colors", "fonts", "departments", "platforms"]
REQUIRED_COLORS = ["primary", "secondary", "accent", "background", "text"]
REQUIRED_FONTS = ["heading", "body"]

FONTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fonts")


class BrandKitError(ValueError):
    pass


def load_brand_kit(path: str) -> dict:
    if not os.path.exists(path):
        raise BrandKitError(f"Brand kit file not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        kit = json.load(f)

    missing = [k for k in REQUIRED_TOP_LEVEL if k not in kit]
    if missing:
        raise BrandKitError(f"Brand kit '{path}' missing required keys: {missing}")

    missing_colors = [k for k in REQUIRED_COLORS if k not in kit["colors"]]
    if missing_colors:
        raise BrandKitError(f"Brand kit '{path}' colors missing: {missing_colors}")

    missing_fonts = [k for k in REQUIRED_FONTS if k not in kit["fonts"]]
    if missing_fonts:
        raise BrandKitError(f"Brand kit '{path}' fonts missing: {missing_fonts}")

    # sensible defaults for optional fields
    kit.setdefault("text_muted", kit["colors"].get("text_muted", kit["colors"]["text"]))
    kit["colors"].setdefault("text_muted", kit["colors"]["text"])
    kit.setdefault("rtl", False)
    kit.setdefault("language", "en")
    kit.setdefault("logo_path", None)
    kit.setdefault("safety", {})
    kit["safety"].setdefault("no_unverified_claims", True)
    kit["safety"].setdefault("banned_phrases", [])
    kit["safety"].setdefault("require_source_for_topics", [])

    # resolve + verify font files actually exist so failures happen at load time, not render time
    for role in ("heading", "body", "mono"):
        fname = kit["fonts"].get(role)
        if fname:
            full_path = os.path.join(FONTS_DIR, fname)
            if not os.path.exists(full_path):
                raise BrandKitError(
                    f"Brand kit '{path}' references font '{fname}' (role={role}) "
                    f"but it's not in {FONTS_DIR}"
                )
            kit["fonts"][role] = full_path  # swap filename for resolved absolute path

    return kit


def font_path(kit: dict, role: str) -> str:
    """role: 'heading' | 'body' | 'mono'. Falls back to body if mono not set."""
    return kit["fonts"].get(role) or kit["fonts"]["body"]
