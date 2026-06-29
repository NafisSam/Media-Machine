import json
import os
import pytest

from core.brand_kit import load_brand_kit, BrandKitError, font_path

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "..", "config", "brand_kits")


def test_load_real_brand_kit():
    kit = load_brand_kit(os.path.join(FIXTURES_DIR, "src_tms_iau.json"))
    assert kit["brand_id"] == "src_tms_iau"
    assert kit["colors"]["primary"] == "#0B2545"
    assert kit["rtl"] is True


def test_load_example_brand_kit():
    kit = load_brand_kit(os.path.join(FIXTURES_DIR, "example_org.json"))
    assert kit["brand_id"] == "example_org"
    assert kit["rtl"] is False
    assert kit["departments"] == []


def test_font_paths_resolved_to_absolute_existing_files():
    kit = load_brand_kit(os.path.join(FIXTURES_DIR, "src_tms_iau.json"))
    for role in ("heading", "body", "mono"):
        path = font_path(kit, role)
        assert os.path.isabs(path)
        assert os.path.exists(path)


def test_missing_file_raises():
    with pytest.raises(BrandKitError):
        load_brand_kit("/nonexistent/path.json")


def test_missing_required_key_raises(tmp_path):
    bad_kit = {"brand_id": "x", "name": "X"}  # missing voice, colors, fonts, etc.
    p = tmp_path / "bad.json"
    p.write_text(json.dumps(bad_kit))
    with pytest.raises(BrandKitError):
        load_brand_kit(str(p))


def test_missing_required_color_raises(tmp_path):
    bad_kit = {
        "brand_id": "x", "name": "X", "voice": {}, "departments": [], "platforms": [],
        "colors": {"primary": "#000"},  # missing secondary/accent/background/text
        "fonts": {"heading": "Vazirmatn-Bold.ttf", "body": "Vazirmatn-Regular.ttf"},
    }
    p = tmp_path / "bad_color.json"
    p.write_text(json.dumps(bad_kit))
    with pytest.raises(BrandKitError):
        load_brand_kit(str(p))


def test_nonexistent_font_file_raises(tmp_path):
    bad_kit = {
        "brand_id": "x", "name": "X", "voice": {}, "departments": [], "platforms": [],
        "colors": {"primary": "#000", "secondary": "#111", "accent": "#222", "background": "#fff", "text": "#000"},
        "fonts": {"heading": "DoesNotExist.ttf", "body": "DoesNotExist.ttf"},
    }
    p = tmp_path / "bad_font.json"
    p.write_text(json.dumps(bad_kit))
    with pytest.raises(BrandKitError):
        load_brand_kit(str(p))
