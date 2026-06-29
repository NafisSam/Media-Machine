import os
from PIL import Image

from core.brand_kit import load_brand_kit
from core.card_renderer import render_card

FIXTURES_DIR = os.path.join(os.path.dirname(__file__), "..", "config", "brand_kits")


def test_render_rtl_brand_with_department(tmp_path):
    kit = load_brand_kit(os.path.join(FIXTURES_DIR, "src_tms_iau.json"))
    out = render_card(
        brand_kit=kit,
        image_size=(1280, 1280),
        card_title="کارگاه رفرنس‌نویسی",
        card_body="سه‌شنبه، ساعت ۱۸.",
        department_label="آموزش",
        department_color="#E9B44C",
        output_path=str(tmp_path / "out.png"),
    )
    assert os.path.exists(out)
    img = Image.open(out)
    assert img.size == (1280, 1280)


def test_render_ltr_brand_no_department_different_size(tmp_path):
    kit = load_brand_kit(os.path.join(FIXTURES_DIR, "example_org.json"))
    out = render_card(
        brand_kit=kit,
        image_size=(1080, 1350),
        card_title="We shipped a faster onboarding flow",
        card_body="New users now get to their first result faster.",
        department_label=None,
        output_path=str(tmp_path / "out_en.png"),
    )
    assert os.path.exists(out)
    img = Image.open(out)
    assert img.size == (1080, 1350)


def test_render_handles_long_title_wrapping(tmp_path):
    kit = load_brand_kit(os.path.join(FIXTURES_DIR, "example_org.json"))
    out = render_card(
        brand_kit=kit,
        image_size=(1080, 1350),
        card_title="This is a deliberately very long headline meant to force multiple lines of wrapping behavior",
        card_body="Body text.",
        output_path=str(tmp_path / "out_long.png"),
    )
    assert os.path.exists(out)
    assert os.path.getsize(out) > 0


def test_render_handles_empty_body(tmp_path):
    kit = load_brand_kit(os.path.join(FIXTURES_DIR, "example_org.json"))
    out = render_card(
        brand_kit=kit,
        image_size=(1080, 1350),
        card_title="Title only",
        card_body="",
        output_path=str(tmp_path / "out_empty_body.png"),
    )
    assert os.path.exists(out)
