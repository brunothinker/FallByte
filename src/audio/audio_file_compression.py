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
from src.formats import UNCOMPRESSIBLE_AUDIO_FORMATS
from src.utils.binary_manager import get_ffmpeg_path
from src.utils.cleanup import copy_original_file_atomically
from src.utils.file_result import FileResult

logger = logging.getLogger(__name__)


def _build_strategies(
    ffmpeg_bin: Path,
    input_path: Path,
    tmp_path: Path,
    target_ext: str,
    quality: int,
    channels: int = 2,
    remove_metadata: bool = False,
) -> list[tuple[str, list[str]]]:
    """Builds ordered (label, command) strategies for audio compression."""
    out = [str(tmp_path)]
    primary_codec_args = get_audio_codec_args(
        target_ext, quality=quality, channels=channels
    )
    stereo_codec_args = get_audio_codec_args(target_ext, quality=quality, channels=2)
    strip_args = (
        [*METADATA_STRIP_ARGS, *metadata_container_flags(target_ext)]
        if remove_metadata
        else []
    )

    return [
        (
            "standard audio compression",
            base_command(ffmpeg_bin, input_path)
            + SAFE_AUDIO_MAP
            + strip_args
            + primary_codec_args
            + out,
        ),
        (
            "rescue stereo compression",
            base_command(ffmpeg_bin, input_path, RESCUE_INPUT_ARGS)
            + SAFE_AUDIO_MAP
            + strip_args
            + ["-ac", "2"]
            + stereo_codec_args
            + out,
        ),
    ]


def file_compressor(
    input_path: Path,
    output_path: Path,
    quality: int = 80,
    cancel_event: threading.Event | None = None,
    file_progress_callback: Callable[[float, float, float, float], None] | None = None,
    remove_metadata: bool = False,
) -> FileResult:
    """Compresses a single audio file while preserving its original container/format.

    Lossy formats (MP3, M4A, AAC, OGG, OPUS) are re-encoded using a bitrate mapped
    from `quality` (1-100). Non-compressible formats (FLAC, WAV, WMA, AIFF)
    are copied untouched via `copy_original_file_atomically`, matching the image
    compression behavior. If the compressed result is not smaller than the
    original, the original file is kept as the output.
    """
    tmp_path = None
    try:
        quality = max(1, min(100, int(quality)))

        if not input_path.exists() or input_path.stat().st_size == 0:
            logger.error(
                f"Refusing to compress '{input_path.name}': file does not exist or is empty."
            )
            return FileResult.failed()

        if is_same_file(input_path, output_path):
            logger.error(
                f"Refusing to compress '{input_path.name}': output path is the source file."
            )
            return FileResult.failed()

        output_path.parent.mkdir(parents=True, exist_ok=True)
        target_ext = output_path.suffix.lower().lstrip(".")
        fmt_upper = target_ext.upper()

        ffmpeg_bin = get_ffmpeg_path()
        info = probe_audio_streams(ffmpeg_bin, input_path)

        if not info.audio_codecs:
            logger.error(
                f"Failed to probe audio streams for '{input_path.name}': "
                "no audio track found or file is corrupted."
            )
            return FileResult.failed()

        if fmt_upper in UNCOMPRESSIBLE_AUDIO_FORMATS:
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
                "skip_audio_not_reencoded",
                fmt=fmt_upper,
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
            target_ext,
            quality,
            channels=info.channels,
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

        original_size = input_path.stat().st_size
        output_size = tmp_path.stat().st_size
        if output_size >= original_size:
            tmp_path.unlink(missing_ok=True)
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
                "skip_not_smaller",
                quality=quality,
            )

        os.replace(tmp_path, output_path)
        logger.info(
            f"Successfully compressed '{input_path.name}' "
            f"[Format: {fmt_upper} | Quality: {quality}%]."
        )
        return FileResult.processed()

    except InterruptedError:
        if tmp_path and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

    except Exception:
        logger.exception(f"Failed to compress '{input_path.name}'")
        if tmp_path and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        return FileResult.failed()
