"""Lossless video metadata removal (stream copy, no re-encoding)."""

import logging
import os
import re
import subprocess
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

from src.utils.binary_manager import get_ffmpeg_path
from src.utils.file_result import FileResult
from src.video.utils.video_ffmpeg_utils import (
    RESCUE_INPUT_ARGS,
    MediaTrack,
    base_command,
    container_flags,
    is_same_file,
    probe_media_tracks,
    probe_streams,
    run_strategies,
)

logger = logging.getLogger(__name__)

# Real video (0:V skips cover art), audio and subtitles. Data streams (GPS and
# camera telemetry) are intentionally left out.
_STREAM_MAP: list[str] = ["-map", "0:V?", "-map", "0:a?", "-map", "0:s?", "-dn"]

# Global tags and chapters come from the second input (a chapters-only metadata
# file), so no source tag is copied. "-map_metadata -1" is not used because it
# also erases chapter titles. "bitexact" stops FFmpeg from writing its own tags.
_STRIP_ARGS: list[str] = [
    "-map_metadata",
    "1",
    "-map_metadata:s",
    "-1",
    "-map_chapters",
    "1",
    "-c",
    "copy",
    "-fflags",
    "+bitexact",
    "-flags:v",
    "+bitexact",
    "-flags:a",
    "+bitexact",
]

_ATTACHMENT_RE = re.compile(r"^\s*Stream #0:(\d+).*?: Attachment:")
_TAG_RE = re.compile(r"^\s*(filename|mimetype)\s*:\s*(.+?)\s*$", re.IGNORECASE)
_FONT_MIME_HINTS = ("font", "truetype", "opentype", "sfnt")
_FONT_EXTENSIONS = (".ttf", ".otf", ".ttc")


def _parse_font_attachments(stderr_text: str) -> list[tuple[int, dict[str, str]]]:
    """Returns (stream_index, tags) for every font attached to the container."""
    attachments: list[tuple[int, dict[str, str]]] = []
    current: dict[str, str] | None = None

    for line in stderr_text.splitlines():
        if line.lstrip().startswith("Stream #"):
            match = _ATTACHMENT_RE.match(line)
            current = {} if match else None
            if match:
                attachments.append((int(match.group(1)), current))
            continue

        if current is not None:
            tag = _TAG_RE.match(line)
            if tag:
                current[tag.group(1).lower()] = tag.group(2)

    return [
        (index, tags)
        for index, tags in attachments
        if any(hint in tags.get("mimetype", "").lower() for hint in _FONT_MIME_HINTS)
        or tags.get("filename", "").lower().endswith(_FONT_EXTENSIONS)
    ]


def _filter_chapters(ffmetadata: str) -> str:
    """Keeps only chapter times and titles from an FFmpeg metadata dump."""
    entries: list[str] = []
    pending = ""
    for line in ffmetadata.split("\n"):
        pending += line
        # An odd number of trailing backslashes escapes the line break.
        if (len(pending) - len(pending.rstrip("\\"))) % 2:
            pending += "\n"
            continue
        entries.append(pending)
        pending = ""

    kept = [";FFMETADATA1"]
    in_chapter = False
    for entry in entries:
        if entry.startswith("["):
            in_chapter = entry == "[CHAPTER]"
            if in_chapter:
                kept.append(entry)
        elif in_chapter and entry.split("=", 1)[0] in (
            "TIMEBASE",
            "START",
            "END",
            "title",
        ):
            kept.append(entry)
    return "\n".join(kept) + "\n"


def _export_chapters(ffmpeg_bin: Path, input_path: Path) -> str:
    """Reads the source chapters. Raises if FFmpeg cannot read the file."""
    result = subprocess.run(
        [str(ffmpeg_bin), "-v", "error", "-i", str(input_path), "-f", "ffmetadata", "-"],
        check=True,
        timeout=60,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return _filter_chapters(result.stdout.decode("utf-8", errors="replace"))


def _probe_font_attachments(
    ffmpeg_bin: Path, input_path: Path
) -> list[tuple[int, dict[str, str]]]:
    """Lists embedded fonts, which ASS subtitles need to render correctly."""
    result = subprocess.run(
        [str(ffmpeg_bin), "-hide_banner", "-i", str(input_path)],
        check=False,
        timeout=60,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return _parse_font_attachments(result.stderr.decode("utf-8", errors="ignore"))


def _font_args(fonts: list[tuple[int, dict[str, str]]]) -> list[str]:
    """Maps each font and restores the tags Matroska requires for attachments."""
    args: list[str] = []
    for position, (stream_index, tags) in enumerate(fonts):
        args.extend(["-map", f"0:{stream_index}"])
        filename = tags.get("filename") or f"font_{position}.ttf"
        mimetype = tags.get("mimetype") or "application/x-truetype-font"
        args.extend([f"-metadata:s:t:{position}", f"filename={filename}"])
        args.extend([f"-metadata:s:t:{position}", f"mimetype={mimetype}"])
    return args


def _track_tag_args(tracks: list[MediaTrack], stream_type: str) -> list[str]:
    """Restores language and track name, which the user needs to pick tracks."""
    args: list[str] = []
    for index, track in enumerate(tracks):
        specifier = f"-metadata:s:{stream_type}:{index}"
        if track.language and track.language.lower() != "und":
            args.extend([specifier, f"language={track.language}"])
        if track.title:
            args.extend([specifier, f"title={track.title}"])
    return args


def _build_strategies(
    ffmpeg_bin: Path,
    input_path: Path,
    tmp_path: Path,
    chapters_path: Path,
    target_fmt: str,
    audio_tracks: list[MediaTrack],
    subtitle_tracks: list[MediaTrack],
    fonts: list[tuple[int, dict[str, str]]],
) -> list[tuple[str, list[str]]]:
    """Builds the ordered (label, command) strategies targeting a temporary file.

    No strategy drops subtitles: if they cannot be copied, the file fails.
    """
    # MP4 "bin_data" text tracks are data streams and are not mapped by 0:s.
    subtitles = [track for track in subtitle_tracks if track.codec != "text"]
    args = [
        "-f",
        "ffmetadata",
        "-i",
        str(chapters_path),
        *_STREAM_MAP,
        *_STRIP_ARGS,
        *_track_tag_args(audio_tracks, "a"),
        *_track_tag_args(subtitles, "s"),
        # Only Matroska supports attachments among the supported containers.
        *(_font_args(fonts) if target_fmt == "mkv" else []),
        *container_flags(target_fmt),
        str(tmp_path),
    ]
    return [
        ("strip metadata", base_command(ffmpeg_bin, input_path) + args),
        (
            "rescue strip",
            base_command(ffmpeg_bin, input_path, RESCUE_INPUT_ARGS) + args,
        ),
    ]


def file_metadata_remover(
    input_path: Path,
    output_path: Path,
    cancel_event: threading.Event | None = None,
    file_progress_callback: Callable[[float, float, float, float], None] | None = None,
) -> FileResult:
    """Removes embedded metadata from a video without re-encoding its streams.

    The container format is preserved. Global and per-stream tags (GPS, device,
    dates, software), cover art, data tracks and non-font attachments are
    removed. Subtitles, chapters, attached fonts, track languages and names,
    dispositions and display rotation are kept.

    Writes output atomically via temporary file + `os.replace`.

    Args:
        input_path (Path): Path to the source video file.
        output_path (Path): Destination path of the sanitized video.
        cancel_event (threading.Event, optional): Event that, when set,
            terminates the running FFmpeg process. Defaults to None.
        file_progress_callback (Callable[[float, float, float, float], None], optional):
            Callback receiving (duration_seconds, processed_seconds, fps, speed).

    Returns:
        FileResult: Outcome of the metadata removal operation.

    Raises:
        InterruptedError: If cancellation was requested via cancel_event.
    """
    tmp_path: Path | None = None
    chapters_path: Path | None = None
    try:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("CANCELLED_BY_USER")

        if not input_path.exists() or input_path.stat().st_size == 0:
            logger.error(
                f"Refusing to strip metadata from '{input_path.name}': file does not exist or is empty."
            )
            return FileResult.failed()

        if is_same_file(input_path, output_path):
            logger.error(
                f"Refusing to strip metadata from '{input_path.name}': output path is the source file."
            )
            return FileResult.failed()

        output_path.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_bin = get_ffmpeg_path()
        info = probe_streams(ffmpeg_bin, input_path)

        if info.video_codec is None:
            logger.error(
                f"Failed to probe video stream for '{input_path.name}': corrupted or unsupported file."
            )
            return FileResult.failed()

        audio_tracks, subtitle_tracks = probe_media_tracks(ffmpeg_bin, input_path)

        with tempfile.NamedTemporaryFile(
            dir=output_path.parent,
            prefix=f".{output_path.stem}_tmp_",
            suffix=output_path.suffix,
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=output_path.parent,
            prefix=f".{output_path.stem}_chapters_",
            suffix=".txt",
            delete=False,
        ) as tmp_chapters:
            chapters_path = Path(tmp_chapters.name)
            tmp_chapters.write(_export_chapters(ffmpeg_bin, input_path))

        strategies = _build_strategies(
            ffmpeg_bin,
            input_path,
            tmp_path,
            chapters_path,
            output_path.suffix.lower().lstrip("."),
            audio_tracks,
            subtitle_tracks,
            _probe_font_attachments(ffmpeg_bin, input_path),
        )

        def _inner_progress(out_time: float, fps: float, speed: float) -> None:
            if file_progress_callback:
                file_progress_callback(info.duration_seconds, out_time, fps, speed)

        used = run_strategies(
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

    finally:
        if chapters_path:
            chapters_path.unlink(missing_ok=True)
