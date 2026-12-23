import logging
import os
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

from src.audio.audio_file_metadata import file_metadata_remover
from src.audio.utils.audio_ffmpeg_utils import (
    METADATA_STRIP_ARGS,
    RESCUE_INPUT_ARGS,
    SAFE_AUDIO_MAP,
    base_command,
    get_audio_codec_args,
    is_same_file,
    metadata_container_flags,
    probe_audio_streams,
    run_audio_strategies,
)
from src.utils.binary_manager import get_ffmpeg_path
from src.utils.cleanup import copy_original_file_atomically
from src.utils.file_result import FileResult

LIGHT_COMPRESSION_QUALITY = 85

logger = logging.getLogger(__name__)


def _build_strategies(
    ffmpeg_bin: Path,
    input_path: Path,
    tmp_path: Path,
    target_fmt: str,
    light_compression: bool = False,
    remove_metadata: bool = False,
) -> list[tuple[str, list[str]]]:
    """Builds ordered (label, command) strategies targeting a temporary audio file."""
    out = [str(tmp_path)]
    quality = LIGHT_COMPRESSION_QUALITY if light_compression else None
    codec_args = get_audio_codec_args(target_fmt, quality=quality)
    strip_args = (
        [*METADATA_STRIP_ARGS, *metadata_container_flags(target_fmt)]
        if remove_metadata
        else []
    )

    strategies: list[tuple[str, list[str]]] = [
        (
            "standard audio transcode",
            base_command(ffmpeg_bin, input_path)
            + SAFE_AUDIO_MAP
            + strip_args
            + codec_args
            + out,
        ),
        (
            "rescue stereo transcode",
            base_command(ffmpeg_bin, input_path, RESCUE_INPUT_ARGS)
            + SAFE_AUDIO_MAP
            + strip_args
            + ["-ac", "2"]
            + codec_args
            + out,
        ),
    ]
    return strategies


def file_converter(
    input_path: Path,
    output_path: Path,
    target_format: str,
    cancel_event: threading.Event | None = None,
    file_progress_callback: Callable[[float, float, float, float], None] | None = None,
    light_compression: bool = False,
    remove_metadata: bool = False,
) -> FileResult:
    """Converts a single audio file to the specified target format using FFmpeg.

    Isolates the primary audio stream (`-vn`) to avoid failures caused by
    embedded cover art. Falls back to stereo downmix and timestamp regeneration
    if the primary transcode fails.

    Args:
        input_path (Path): Path to the source audio file.
        output_path (Path): Path where the converted audio will be saved.
        target_format (str): Desired output format ('mp3', 'm4a', 'opus',
            'ogg', 'flac', 'wav').
        cancel_event (threading.Event, optional): Event terminating the FFmpeg
            process when set. Defaults to None.
        file_progress_callback (Callable[[float, float, float, float], None], optional):
            Callback receiving (duration_seconds, processed_seconds, fps, speed).

    Returns:
        FileResult: Outcome of the conversion operation.

    Raises:
        InterruptedError: If cancellation was requested via cancel_event.
    """
    tmp_path = None
    try:
        if not input_path.exists() or input_path.stat().st_size == 0:
            logger.error(
                f"Refusing to convert '{input_path.name}': file does not exist or is empty."
            )
            return FileResult.failed()

        if is_same_file(input_path, output_path):
            logger.error(
                f"Refusing to convert '{input_path.name}': output path is the source file."
            )
            return FileResult.failed()

        output_path.parent.mkdir(parents=True, exist_ok=True)

        input_ext = input_path.suffix.lower().lstrip(".")
        target_fmt = target_format.lower().lstrip(".")

        ffmpeg_bin = get_ffmpeg_path()
        info = probe_audio_streams(ffmpeg_bin, input_path)

        if not info.audio_codecs:
            logger.error(
                f"Failed to probe audio streams for '{input_path.name}': "
                "no audio track found or file is corrupted."
            )
            return FileResult.failed()

        if input_ext == target_fmt and not light_compression:
            if remove_metadata:
                return file_metadata_remover(
                    input_path=input_path,
                    output_path=output_path,
                    cancel_event=cancel_event,
                    file_progress_callback=file_progress_callback,
                )
            return copy_original_file_atomically(
                input_path,
                output_path,
                "skip_same_format",
                fmt=target_fmt,
            )

        with tempfile.NamedTemporaryFile(
            dir=output_path.parent,
            prefix=f".{output_path.stem}_tmp_",
            suffix=output_path.suffix,
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)

        strategies = _build_strategies(
            ffmpeg_bin,
            input_path,
            tmp_path,
            target_fmt,
            light_compression=light_compression,
            remove_metadata=remove_metadata,
        )

        def _inner_progress(out_time: float, fps: float, speed: float) -> None:
            if file_progress_callback:
                file_progress_callback(info.duration_seconds, out_time, fps, speed)

        used = run_audio_strategies(
            strategies,
            tmp_path,
            input_path.name,
            cancel_event,
            progress_callback=_inner_progress,
        )
        if used is None:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            return FileResult.failed()

        os.replace(tmp_path, output_path)

        logger.info(f"Successfully converted '{input_path.name}' to '{target_fmt}'.")
        return FileResult.processed()

    except InterruptedError:
        if tmp_path and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

    except Exception:
        logger.exception(f"Failed to convert '{input_path.name}'.")
        if tmp_path and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        return FileResult.failed()
