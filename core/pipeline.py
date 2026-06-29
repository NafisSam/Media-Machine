"""
Mode 1: raw idea -> caption + rendered image card.
Mode 2: brainstorm N ideas -> user picks one -> feeds into Mode 1.

This is the only file that orchestrates llm_client + prompts + card_renderer.
bot.py should only ever call functions from here, never the lower-level
modules directly.
"""

import os
import time
import uuid

from config.platform_specs import get_spec
from core import llm_client, prompts
from core.card_renderer import render_card


def _department_lookup(brand_kit: dict, department_id: str):
    if not department_id:
        return None, None
    for d in brand_kit.get("departments", []):
        if d["id"] == department_id:
            return d["label"], d["color"]
    return None, None


def mode1_generate_post(
    brand_kit: dict,
    platform_id: str,
    idea: str,
    department_hint: str = None,
    output_dir: str = "output",
) -> dict:
    """
    Returns:
      {
        "caption": str,
        "image_path": str,
        "needs_human_review": bool,
        "review_note": str | None,
        "department_id": str | None,
      }
    """
    platform_spec = get_spec(platform_id)

    system_prompt = prompts.build_system_prompt(brand_kit, platform_spec)
    user_prompt = prompts.build_user_prompt_mode1(idea, department_hint)

    result = llm_client.chat_json(system_prompt, user_prompt)

    # enforce the platform's char limit even if the LLM overshoots
    caption = result.get("caption", "")
    max_chars = platform_spec["caption_max_chars"]
    if max_chars and len(caption) > max_chars:
        caption = caption[: max_chars - 1].rstrip() + "…"

    dept_label, dept_color = _department_lookup(brand_kit, result.get("department_id"))

    file_name = f"{brand_kit['brand_id']}_{int(time.time())}_{uuid.uuid4().hex[:6]}.png"
    output_path = os.path.join(output_dir, file_name)

    image_path = render_card(
        brand_kit=brand_kit,
        image_size=platform_spec["image_size"],
        card_title=result.get("card_title", ""),
        card_body=result.get("card_body", ""),
        department_label=dept_label,
        department_color=dept_color,
        output_path=output_path,
    )

    return {
        "caption": caption,
        "image_path": image_path,
        "needs_human_review": result.get("needs_human_review", False),
        "review_note": result.get("review_note"),
        "department_id": result.get("department_id"),
    }


def mode2_brainstorm(brand_kit: dict, n: int = 5) -> list:
    """
    Returns a list of dicts: [{"format": str, "idea": str, "department_id": str|None}, ...]
    Each one can be passed straight into mode1_generate_post(idea=...).
    """
    system_prompt = prompts.build_brainstorm_system_prompt(brand_kit, n)
    result = llm_client.chat_json(system_prompt, "Generate the ideas now.", temperature=1.0)
    return result.get("ideas", [])
