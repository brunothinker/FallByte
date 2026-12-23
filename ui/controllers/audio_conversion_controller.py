from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.audio.audio_directory_conversion import directory_converter
from src.audio.audio_file_conversion import file_converter
from src.formats import (
    AUDIO_TARGET_FORMATS as SUPPORTED_AUDIO_CONVERSION_FORMATS,
)
from src.utils.file_result import FileResult
from src.utils.output_naming import unique_conversion_output_path
from src.utils.progress import ProgressInfo
from ui.controllers.base_controller import BaseController, ProgressCallback
from ui.utils.format_utils import audio_input_formats

__all__ = [
    "SUPPORTED_AUDIO_CONVERSION_FORMATS",
    "AudioConversionController",
    "AudioConversionOptions",
]


@dataclass(frozen=True)
class AudioConversionOptions:
    """Validated user configuration for audio conversion."""

    target_format: str
    light_compression: bool = False
    remove_metadata: bool = False


def _resolve_params(params: Any) -> tuple[str, bool, bool]:
    if isinstance(params, AudioConversionOptions):
        return (
            params.target_format.lower(),
            bool(params.light_compression),
            bool(params.remove_metadata),
        )
    return str(params).lower(), False, False


class AudioConversionController(BaseController):
    """Audio conversion. ``params`` is ``AudioConversionOptions`` or format str."""

    progress_i18n_key = "msg_converting_progress"
    show_speed = True

    def supported_formats(self) -> list[str]:
        return audio_input_formats()

    def build_output_path(self, input_path: Path, output_dir: Path, params: Any) -> Path:
        target_fmt, _, _ = _resolve_params(params)
        return unique_conversion_output_path(
            input_path=input_path,
            output_dir=output_dir,
            target_format=target_fmt,
        )

    def run_single_engine(
        self,
        input_path: Path,
        output_path: Path,
        params: Any,
        progress_cb: ProgressCallback,
    ) -> FileResult:
        target_fmt, light_compression, remove_metadata = _resolve_params(params)
        return file_converter(
            input_path=input_path,
            output_path=output_path,
            target_format=target_fmt,
            cancel_event=self.cancel_event,
            file_progress_callback=progress_cb,
            light_compression=light_compression,
            remove_metadata=remove_metadata,
        )

    def run_batch_engine(
        self,
        input_dir: Path,
        output_dir: Path,
        params: Any,
        progress_callback: Callable[[ProgressInfo], None],
    ) -> dict[str, Any]:
        target_fmt, light_compression, remove_metadata = _resolve_params(params)
        return directory_converter(
            input_dir=input_dir,
            output_dir=output_dir,
            target_format=target_fmt,
            progress_callback=progress_callback,
            cancel_event=self.cancel_event,
            light_compression=light_compression,
            remove_metadata=remove_metadata,
        )
