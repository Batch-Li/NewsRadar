import pytest
from pydantic import ValidationError

from src.cli.icons import get_icons
from src.models import Config, DisplayConfig


@pytest.mark.parametrize("style", ["emoji", "nerd", "ascii"])
def test_configured_console_can_render_a_full_run(style):
    settings = Config(
        ai={"provider": "ollama", "api_key_env": "", "model": "local"},
        sources={},
        display={"icon_style": style},
    )
    glyphs = get_icons(settings.display.icon_style)
    assert glyphs.keys() == get_icons().keys()
    assert {"fetch", "filter", "summary", "tokens", "warning", "success", "error"} <= glyphs.keys()
    assert all(value.strip() for value in glyphs.values())
    if style == "ascii":
        assert all(value.isascii() for value in glyphs.values())


def test_default_console_and_display_agree():
    assert DisplayConfig().icon_style == "emoji"
    assert get_icons() == get_icons("emoji")
    assert get_icons("emoji") != get_icons("nerd")


def test_invalid_console_style_is_reported_at_configuration_time():
    with pytest.raises(ValidationError, match="icon_style"):
        DisplayConfig(icon_style="compact")
