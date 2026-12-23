from collections.abc import Callable
from typing import Any

import flet as ft

from ui.components.option_checkbox import build_option_checkbox
from ui.components.quality_selector import QualitySelector
from ui.components.tool_page import build_tool_page
from ui.controllers.video_compression_controller import (
    VideoCompressionController,
    VideoCompressionOptions,
)
from ui.i18n import t
from ui.utils.compression_utils import validate_quality_value
from ui.utils.format_utils import video_input_formats

ROUTE_KEY = "video_compression"


def create_video_compression_page(
    page: ft.Page,
    selected_paths: dict[str, Any],
    _on_navigate: Callable[[str], None],
) -> ft.Container:
    """Builds the video compression page with an interactive quality selector."""
    saved_opts = (selected_paths.get(ROUTE_KEY) or {}).get("options") or {}
    initial_quality = validate_quality_value(saved_opts.get("quality", 80), default=80)

    quality_selector = QualitySelector(
        initial_value=initial_quality, label_text=t("lbl_quality_title")
    )

    cb_remove_metadata, cb_remove_metadata_hint = build_option_checkbox(
        label=t("lbl_video_remove_metadata"),
        hint=t("tooltip_video_remove_metadata"),
        value=bool(saved_opts.get("remove_metadata", False)),
    )
    cb_remove_subtitles, cb_remove_subtitles_hint = build_option_checkbox(
        label=t("lbl_video_remove_subtitles"),
        hint=t("tooltip_video_remove_subtitles"),
        value=bool(saved_opts.get("remove_subtitles", False)),
    )

    return build_tool_page(
        page=page,
        controller=VideoCompressionController(),
        title_key="video_hub_card_compression_title",
        formats=video_input_formats(),
        file_icon=ft.Icons.VIDEO_FILE,
        extra_controls=[
            quality_selector,
            cb_remove_metadata_hint,
            cb_remove_subtitles_hint,
        ],
        get_params=lambda: VideoCompressionOptions(
            quality=quality_selector.get_value(),
            remove_metadata=bool(cb_remove_metadata.value),
            remove_subtitles=bool(cb_remove_subtitles.value),
        ),
        selected_paths=selected_paths,
        route_key=ROUTE_KEY,
        get_state=lambda: {
            "quality": quality_selector.get_value(),
            "remove_metadata": bool(cb_remove_metadata.value),
            "remove_subtitles": bool(cb_remove_subtitles.value),
        },
    )
