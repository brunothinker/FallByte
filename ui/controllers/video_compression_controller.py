from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.formats import SUPPORTED_VIDEO_EXTENSIONS
from src.utils.file_result import FileResult
from src.utils.output_naming import unique_compression_output_path
from src.utils.progress import ProgressInfo
from src.video.video_directory_compression import directory_compressor
from src.video.video_file_compression import file_compressor
from ui.controllers.base_controller import BaseController, JobUI, ProgressCallback
from ui.utils.format_utils import video_input_formats


@dataclass(frozen=True)
class VideoCompressionOptions:
    """Validated user configuration for a video compression execution."""

    quality: int
    remove_metadata: bool = False
    remove_subtitles: bool = False


def _unpack(params: Any) -> VideoCompressionOptions:
    if isinstance(params, VideoCompressionOptions):
        return params
    return VideoCompressionOptions(quality=int(params))


class VideoCompressionController(BaseController):
    """Video compression. ``params`` is a ``VideoCompressionOptions`` or quality int."""

    progress_i18n_key = "msg_compressing_progress"
    show_speed = True
    show_fps = True

    _COMPRESSIBLE_EXTS = frozenset(ext.lower() for ext in SUPPORTED_VIDEO_EXTENSIONS)

    def supported_formats(self) -> list[str]:
        return video_input_formats()

    def preflight_batch(
        self, ui: JobUI, params: Any, proceed: Callable[[], None]
    ) -> None:
        self._preflight_by_support(
            ui, proceed, lambda f: f.suffix.lower() in self._COMPRESSIBLE_EXTS
        )

    def build_output_path(self, input_path: Path, output_dir: Path, params: Any) -> Path:
        return unique_compression_output_path(
            input_path=input_path, output_dir=output_dir
        )

    def run_single_engine(
        self,
        input_path: Path,
        output_path: Path,
        params: Any,
        progress_cb: ProgressCallback,
    ) -> FileResult:
        opts = _unpack(params)
        return file_compressor(
            input_path=input_path,
            output_path=output_path,
            quality=opts.quality,
            remove_metadata=opts.remove_metadata,
            remove_subtitles=opts.remove_subtitles,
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
        return directory_compressor(
            input_dir=input_dir,
            output_dir=output_dir,
            quality=opts.quality,
            remove_metadata=opts.remove_metadata,
            remove_subtitles=opts.remove_subtitles,
            progress_callback=progress_callback,
            cancel_event=self.cancel_event,
        )
