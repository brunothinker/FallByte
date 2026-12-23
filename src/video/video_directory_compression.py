import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.utils.batch_runner import run_batch
from src.utils.file_result import FileResult
from src.utils.output_naming import unique_batch_output_path
from src.utils.progress import BatchProgressBridge, ProgressInfo
from src.video.utils.video_scanner import scan_video_files
from src.video.video_file_compression import file_compressor

# Setup module logger
logger = logging.getLogger(__name__)


def directory_compressor(
    input_dir: Path,
    output_dir: Path,
    quality: int = 80,
    remove_metadata: bool = False,
    remove_subtitles: bool = False,
    progress_callback: Callable[[ProgressInfo], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Scans an input directory for video files, compresses each file, and saves them to output_dir.

    Supports real-time progress callbacks, user cancellation, and cleanup of
    generated files. Maintains original container formats. A failure on one
    file never aborts the batch.

    Args:
        input_dir (Path): Path to the source directory containing videos.
        output_dir (Path): Path to the destination directory where compressed
          videos will be saved.
        quality (int, optional): Compression quality percentage (1-100). Defaults
          to 80.
        progress_callback (Callable[[ProgressInfo], None], optional): Callback
          function invoked during and after processing each file. Defaults to None.
        cancel_event (threading.Event, optional): Event terminating batch execution.
          Defaults to None.

    Returns:
        Dict[str, Any]: Summary dictionary containing compression statistics.
    """
    bridge = BatchProgressBridge(progress_callback)

    def process_file(src: Path, dst: Path) -> FileResult:
        return file_compressor(
            input_path=src,
            output_path=dst,
            quality=quality,
            remove_metadata=remove_metadata,
            remove_subtitles=remove_subtitles,
            cancel_event=cancel_event,
            file_progress_callback=bridge.on_file_progress,
        )

    reserved_paths: set[str] = set()

    def build_destination(src_file: Path, session_out_dir: Path) -> Path:
        return unique_batch_output_path(
            input_path=src_file,
            output_dir=session_out_dir,
            reserved_paths=reserved_paths,
            relative_path=src_file.relative_to(input_dir),
        )

    return run_batch(
        input_dir=input_dir,
        output_dir=output_dir,
        session_name="compressed",
        scanner=scan_video_files,
        process_file=process_file,
        build_destination=build_destination,
        progress_callback=bridge.on_batch_progress,
        cancel_event=cancel_event,
        sort=True,
        remove_empty_session_dir=True,
    )
