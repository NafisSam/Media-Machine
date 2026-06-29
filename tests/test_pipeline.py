import os
from unittest.mock import patch

from core.brand_kit import load_brand_kit
from core import pipeline

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "..", "config", "brand_kits")


def _kit():
    return load_brand_kit(os.path.join(FIXTURES_DIR, "src_tms_iau.json"))


def test_mode1_happy_path(tmp_path):
    fake = {
        "caption": "Test caption",
        "card_title": "Test title",
        "card_body": "Test body",
        "department_id": "education",
        "needs_human_review": False,
        "review_note": None,
    }
    with patch("core.llm_client.chat_json", return_value=fake):
        result = pipeline.mode1_generate_post(
            brand_kit=_kit(),
            platform_id="telegram",
            idea="some idea",
            output_dir=str(tmp_path),
        )
    assert result["caption"] == "Test caption"
    assert os.path.exists(result["image_path"])
    assert result["needs_human_review"] is False


def test_mode1_truncates_caption_over_platform_limit(tmp_path):
    fake = {
        "caption": "x" * 2000,  # over telegram's 1024 limit
        "card_title": "Title",
        "card_body": "Body",
        "department_id": None,
        "needs_human_review": False,
        "review_note": None,
    }
    with patch("core.llm_client.chat_json", return_value=fake):
        result = pipeline.mode1_generate_post(
            brand_kit=_kit(),
            platform_id="telegram",
            idea="idea",
            output_dir=str(tmp_path),
        )
    assert len(result["caption"]) <= 1024
    assert result["caption"].endswith("…")


def test_mode1_unknown_department_id_falls_back_gracefully(tmp_path):
    fake = {
        "caption": "Caption",
        "card_title": "Title",
        "card_body": "Body",
        "department_id": "not_a_real_department",
        "needs_human_review": False,
        "review_note": None,
    }
    with patch("core.llm_client.chat_json", return_value=fake):
        result = pipeline.mode1_generate_post(
            brand_kit=_kit(),
            platform_id="telegram",
            idea="idea",
            output_dir=str(tmp_path),
        )
    # should not raise, image still produced without a department tag
    assert os.path.exists(result["image_path"])


def test_mode1_needs_human_review_flag_passed_through(tmp_path):
    fake = {
        "caption": "Caption",
        "card_title": "Title",
        "card_body": "Body",
        "department_id": None,
        "needs_human_review": True,
        "review_note": "Unverified statistic in input",
    }
    with patch("core.llm_client.chat_json", return_value=fake):
        result = pipeline.mode1_generate_post(
            brand_kit=_kit(),
            platform_id="telegram",
            idea="idea with a stat",
            output_dir=str(tmp_path),
        )
    assert result["needs_human_review"] is True
    assert "Unverified" in result["review_note"]


def test_mode2_brainstorm_returns_idea_list():
    fake = {
        "ideas": [
            {"format": "educational_tip", "idea": "Tip about citations", "department_id": "education"},
            {"format": "event_recap", "idea": "Recap of journal club", "department_id": "research"},
        ]
    }
    with patch("core.llm_client.chat_json", return_value=fake):
        ideas = pipeline.mode2_brainstorm(_kit(), n=2)
    assert len(ideas) == 2
    assert ideas[0]["format"] == "educational_tip"


def test_mode2_brainstorm_empty_response_does_not_crash():
    with patch("core.llm_client.chat_json", return_value={}):
        ideas = pipeline.mode2_brainstorm(_kit(), n=3)
    assert ideas == []


def test_unknown_platform_raises_clear_error():
    import pytest
    with pytest.raises(ValueError):
        pipeline.mode1_generate_post(
            brand_kit=_kit(),
            platform_id="not_a_real_platform",
            idea="idea",
        )
