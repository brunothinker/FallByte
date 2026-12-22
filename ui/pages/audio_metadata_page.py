from collections.abc import Callable
from typing import Any

import flet as ft

from ui.components.tool_page import build_tool_page
from ui.controllers.audio_metadata_controller import AudioMetadataController
from ui.i18n import t
from ui.theme import get_color
from ui.utils.format_utils import audio_input_formats

ROUTE_KEY = "audio_metadata"


def create_audio_metadata_page(
    page: ft.Page,
    selected_paths: dict[str, Any],
    _on_navigate: Callable[[str], None],
) -> ft.Container:
    """Builds the audio metadata removal page."""
    privacy_hint = ft.Text(
        t("msg_audio_metadata_privacy_hint"),
        size=12,
        color=get_color("subtext"),
        text_align=ft.TextAlign.CENTER,
    )

    return build_tool_page(
        page=page,
        controller=AudioMetadataController(),
        title_key="audio_hub_card_metadata_title",
        formats=audio_input_formats(),
        notice_key="msg_supported_formats_notice_metadata",
        file_icon=ft.Icons.AUDIO_FILE,
        extra_controls=[privacy_hint],
        selected_paths=selected_paths,
        route_key=ROUTE_KEY,
    )
