from collections.abc import Callable
from typing import Any

import flet as ft

from ui.components.tool_page import build_tool_page
from ui.controllers.video_metadata_controller import VideoMetadataController
from ui.i18n import t
from ui.theme import get_color
from ui.utils.format_utils import video_input_formats

ROUTE_KEY = "video_metadata"


def create_video_metadata_page(
    page: ft.Page,
    selected_paths: dict[str, Any],
    _on_navigate: Callable[[str], None],
) -> ft.Container:
    """Builds the video metadata removal page."""
    privacy_hint = ft.Text(
        t("msg_video_metadata_privacy_hint"),
        size=12,
        color=get_color("subtext"),
        text_align=ft.TextAlign.CENTER,
    )

    return build_tool_page(
        page=page,
        controller=VideoMetadataController(),
        title_key="video_hub_card_metadata_title",
        formats=video_input_formats(),
        notice_key="msg_supported_formats_notice_metadata",
        file_icon=ft.Icons.VIDEO_FILE,
        extra_controls=[privacy_hint],
        selected_paths=selected_paths,
        route_key=ROUTE_KEY,
    )
