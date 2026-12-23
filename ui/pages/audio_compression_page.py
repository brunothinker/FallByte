from collections.abc import Callable
from typing import Any

import flet as ft

from ui.components.quality_selector import QualitySelector
from ui.components.tool_page import build_tool_page
from ui.controllers.audio_compression_controller import (
    AudioCompressionController,
    AudioCompressionOptions,
)
from ui.i18n import t
from ui.theme import get_color
from ui.utils.compression_utils import validate_quality_value
from ui.utils.format_utils import audio_compression_formats

ROUTE_KEY = "audio_compression"


def create_audio_compression_page(
    page: ft.Page,
    selected_paths: dict[str, Any],
    _on_navigate: Callable[[str], None],
) -> ft.Container:
    """Builds the audio compression page."""
    saved_opts = (selected_paths.get(ROUTE_KEY) or {}).get("options") or {}
    initial_quality = validate_quality_value(saved_opts.get("quality", 80), default=80)

    quality_selector = QualitySelector(
        initial_value=initial_quality, label_text=t("lbl_quality_title")
    )

    cb_remove_metadata = ft.Checkbox(
        label=t("lbl_audio_remove_metadata"),
        value=bool(saved_opts.get("remove_metadata", False)),
    )
    cb_remove_metadata_hint = ft.Column(
        spacing=0,
        tight=True,
        controls=[
            cb_remove_metadata,
            ft.Container(
                padding=ft.Padding(left=34, right=0, top=0, bottom=0),
                content=ft.Text(
                    t("tooltip_audio_remove_metadata"),
                    size=11,
                    color=get_color("subtext"),
                ),
            ),
        ],
    )

    return build_tool_page(
        page=page,
        controller=AudioCompressionController(),
        title_key="audio_hub_card_compression_title",
        formats=audio_compression_formats(),
        file_icon=ft.Icons.AUDIO_FILE,
        extra_controls=[quality_selector, cb_remove_metadata_hint],
        get_params=lambda: AudioCompressionOptions(
            quality=quality_selector.get_value(),
            remove_metadata=bool(cb_remove_metadata.value),
        ),
        selected_paths=selected_paths,
        route_key=ROUTE_KEY,
        get_state=lambda: {
            "quality": quality_selector.get_value(),
            "remove_metadata": bool(cb_remove_metadata.value),
        },
    )
