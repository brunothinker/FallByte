from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.formats import (
    VIDEO_TARGET_FORMATS as SUPPORTED_VIDEO_CONVERSION_FORMATS,
)
from src.utils.file_result import FileResult
from src.utils.output_naming import unique_conversion_output_path
from src.utils.progress import ProgressInfo
from src.video.video_directory_conversion import directory_converter
from src.video.video_file_conversion import file_converter
from ui.controllers.base_controller import BaseController, ProgressCallback
from ui.utils.format_utils import video_input_formats

__all__ = [
    "SUPPORTED_VIDEO_CONVERSION_FORMATS",
    "VideoConversionController",
    "VideoConversionOptions",
]


@dataclass(frozen=True)
class VideoConversionOptions:
    """Validated user configuration for a video conversion execution."""

    target_format: str
    light_compression: bool = False
    remove_metadata: bool = False


def _unpack(params: Any) -> VideoConversionOptions:
    if isinstance(params, VideoConversionOptions):
        return params
    return VideoConversionOptions(target_format=str(params))


class VideoConversionController(BaseController):
    """Video conversion. ``params`` is a ``VideoConversionOptions`` or target format string."""

    progress_i18n_key = "msg_converting_progress"
    show_speed = True
    show_fps = True

    def supported_formats(self) -> list[str]:
        return video_input_formats()

    def build_output_path(self, input_path: Path, output_dir: Path, params: Any) -> Path:
        opts = _unpack(params)
        return unique_conversion_output_path(
            input_path=input_path,
            output_dir=output_dir,
            target_format=opts.target_format.lower(),
        )

    def run_single_engine(
        self,
        input_path: Path,
        output_path: Path,
        params: Any,
        progress_cb: ProgressCallback,
    ) -> FileResult:
        opts = _unpack(params)
        return file_converter(
            input_path=input_path,
            output_path=output_path,
            target_format=opts.target_format.lower(),
            light_compression=opts.light_compression,
            remove_metadata=opts.remove_metadata,
            cancel_event=self.cancel_event,
            file_progress_callback=progress_cb,
        )

    def run_batch_engine(
        self,
        input_dir: Path,
        output_dir: Path,
        params: Any,
        progress_callback: Callable[[ProgressInfo], None],
    ) -> dict[str, Any]:
        opts = _unpack(params)
        return directory_converter(
            input_dir=input_dir,
            output_dir=output_dir,
            target_format=opts.target_format.lower(),
            light_compression=opts.light_compression,
            remove_metadata=opts.remove_metadata,
            progress_callback=progress_callback,
            cancel_event=self.cancel_event,
        )
