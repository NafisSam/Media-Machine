"""
Platform specs: pure data. Add a new platform by adding a dict here --
nothing else in the codebase should need to change.
"""

PLATFORM_SPECS = {
    "telegram": {
        "display_name": "Telegram",
        "image_size": (1280, 1280),       # square, renders cleanly in-channel and as a link preview
        "caption_max_chars": 1024,         # Telegram caption hard limit
        "supports_markdown": True,
        "supports_multiple_images": True,
        "notes": "Primary v1 platform. Posting is manual: bot generates caption+image, you forward to the channel yourself.",
    },
    "instagram_post": {
        "display_name": "Instagram (feed post)",
        "image_size": (1080, 1350),        # 4:5, current recommended feed ratio
        "caption_max_chars": 2200,
        "supports_markdown": False,
        "supports_multiple_images": True,
        "notes": "Not yet wired to auto-post (needs Meta Graph API + app review). Generates assets only.",
    },
    "instagram_story": {
        "display_name": "Instagram (story)",
        "image_size": (1080, 1920),
        "caption_max_chars": 0,
        "supports_markdown": False,
        "supports_multiple_images": False,
        "notes": "Vertical full-bleed card, no caption field -- text must live on the image itself.",
    },
    "twitter_x": {
        "display_name": "X / Twitter",
        "image_size": (1600, 900),         # 16:9
        "caption_max_chars": 280,
        "supports_markdown": False,
        "supports_multiple_images": True,
        "notes": "Caption needs to be much tighter than other platforms -- the LLM prompt should branch on this limit.",
    },
    "linkedin": {
        "display_name": "LinkedIn",
        "image_size": (1200, 627),
        "caption_max_chars": 3000,
        "supports_markdown": False,
        "supports_multiple_images": True,
        "notes": "More formal register than Telegram/Instagram -- voice.tone_adjectives still applies, but the LLM prompt should nudge slightly more formal.",
    },
}


def get_spec(platform_id: str) -> dict:
    if platform_id not in PLATFORM_SPECS:
        raise ValueError(
            f"Unknown platform '{platform_id}'. Available: {list(PLATFORM_SPECS.keys())}"
        )
    return PLATFORM_SPECS[platform_id]
