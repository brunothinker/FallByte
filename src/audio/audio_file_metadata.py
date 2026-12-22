"""Lossless audio metadata and embedded cover art removal (stream copy, no re-encoding)."""

import logging
import os
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

from src.audio.utils.audio_ffmpeg_utils import (
    RESCUE_INPUT_ARGS,
    SAFE_AUDIO_MAP,
    base_command,
    is_same_file,
    probe_audio_streams,
    run_audio_strategies,
)
from src.utils.binary_manager import get_ffmpeg_path
from src.utils.file_result import FileResult

logger = logging.getLogger(__name__)

# Strip global tags, stream tags, and chapters; keep audio bitstream untouched.
# +bitexact prevents FFmpeg from writing its own encoder/software tags.
_STRIP_ARGS: list[str] = [
    "-map_metadata",
    "-1",
    "-map_metadata:s",
    "-1",
    "-map_chapters",
    "-1",
    "-c:a",
    "copy",
    "-fflags",
    "+bitexact",
    "-flags:a",
    "+bitexact",
]


def _container_flags(target_fmt: str) -> list[str]:
    """Container-specific muxer flags for lossless audio metadata stripping."""
    fmt = target_fmt.lower().lstrip(".")
    if fmt == "m4a":
        return ["-movflags", "+faststart"]
    if fmt == "aac":
        return ["-f", "adts"]
    if fmt == "mp3":
        # Avoid writing an empty ID3v2 header when all tags are stripped.
        return ["-write_id3v1", "0", "-id3v2_version", "0"]
    return []


def _build_strategies(
    ffmpeg_bin: Path,
    input_path: Path,
    tmp_path: Path,
    target_fmt: str,
) -> list[tuple[str, list[str]]]:
    """Builds ordered (label, command) strategies targeting a temporary file."""
    args = [
        *SAFE_AUDIO_MAP,
        *_STRIP_ARGS,
        *_container_flags(target_fmt),
        str(tmp_path),
    ]
    return [
        ("strip audio metadata", base_command(ffmpeg_bin, input_path) + args),
        (
            "rescue strip audio metadata",
            base_command(ffmpeg_bin, input_path, RESCUE_INPUT_ARGS) + args,
        ),
    ]


def file_metadata_remover(
    input_path: Path,
    output_path: Path,
    cancel_event: threading.Event | None = None,
    file_progress_callback: Callable[[float, float, float, float], None] | None = None,
) -> FileResult:
    """Removes tags and embedded cover art from an audio file without re-encoding.

    Preserves the container format and primary audio stream bit-for-bit.
    Writes output atomically via temporary file + `os.replace`.

    Args:
        input_path (Path): Path to the source audio file.
        output_path (Path): Destination path of the sanitized audio file.
        cancel_event (threading.Event | None, optional): Event that, when set,
            terminates the running FFmpeg process. Defaults to None.
        file_progress_callback (Callable[[float, float, float, float], None] | None, optional):
            Callback receiving (duration_seconds, processed_seconds, fps, speed).

    Returns:
        FileResult: Outcome of the metadata removal operation.

    Raises:
        InterruptedError: If cancellation was requested via cancel_event.
    """
    tmp_path: Path | None = None
    try:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("CANCELLED_BY_USER")

        if not input_path.exists() or input_path.stat().st_size == 0:
            logger.error(
                f"Refusing to strip metadata from '{input_path.name}': "
                "file does not exist or is empty."
            )
            return FileResult.failed()

        if is_same_file(input_path, output_path):
            logger.error(
                f"Refusing to strip metadata from '{input_path.name}': "
                "output path is the source file."
            )
            return FileResult.failed()

        output_path.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_bin = get_ffmpeg_path()
        info = probe_audio_streams(ffmpeg_bin, input_path)

        if not info.audio_codecs:
            logger.error(
                f"Failed to probe audio stream for '{input_path.name}': "
                "corrupted or unsupported file."
            )
            return FileResult.failed()

        with tempfile.NamedTemporaryFile(
            dir=output_path.parent,
            prefix=f".{output_path.stem}_tmp_",
            suffix=output_path.suffix,
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)

        target_fmt = output_path.suffix.lower().lstrip(".")
        strategies = _build_strategies(ffmpeg_bin, input_path, tmp_path, target_fmt)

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
            tmp_path.unlink(missing_ok=True)
            return FileResult.failed()

        os.replace(tmp_path, output_path)
        logger.info(f"Successfully removed metadata from '{input_path.name}'.")
        return FileResult.processed()

    except InterruptedError:
        if tmp_path:
            tmp_path.unlink(missing_ok=True)
        raise

    except Exception:
        logger.exception(f"Failed to remove metadata from '{input_path.name}'.")
        if tmp_path:
            tmp_path.unlink(missing_ok=True)
        return FileResult.failed()
