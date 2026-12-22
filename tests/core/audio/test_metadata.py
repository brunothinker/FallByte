"""Core (audio): lossless metadata and cover art removal tests."""

import subprocess
import threading
from pathlib import Path

import pytest

from src.audio.audio_directory_metadata import directory_metadata_remover
from src.audio.audio_file_metadata import file_metadata_remover
from src.utils.binary_manager import get_ffmpeg_path

SECRET = "SECRET-AUDIO-TAG"


def _ffmpeg(*args: str) -> None:
    subprocess.run(
        [str(get_ffmpeg_path()), "-v", "error", "-y", *args],
        check=True,
        capture_output=True,
    )


def _describe(path: Path) -> str:
    result = subprocess.run(
        [str(get_ffmpeg_path()), "-hide_banner", "-i", str(path)],
        check=False,
        capture_output=True,
    )
    return result.stderr.decode("utf-8", errors="ignore")


def _audio_stream_hash(path: Path) -> list[str]:
    result = subprocess.run(
        [
            str(get_ffmpeg_path()),
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-c",
            "copy",
            "-f",
            "streamhash",
            "-hash",
            "md5",
            "-",
        ],
        check=True,
        capture_output=True,
    )
    return result.stdout.decode().splitlines()


def _leftovers(folder: Path) -> list[Path]:
    return list(folder.glob(".*_tmp_*"))


@pytest.mark.parametrize("ext", ["mp3", "m4a", "flac", "ogg", "wav"])
def test_removes_tags_without_reencoding(sample_audio_factory, tmp_path, ext):
    plain = sample_audio_factory(filename=f"plain.{ext}")
    src = tmp_path / f"tagged.{ext}"
    dst = tmp_path / "out" / f"clean.{ext}"
    _ffmpeg(
        "-i",
        str(plain),
        "-c",
        "copy",
        "-metadata",
        f"title={SECRET}",
        "-metadata",
        f"artist={SECRET}",
        "-metadata",
        f"comment={SECRET}",
        str(src),
    )

    result = file_metadata_remover(src, dst)

    assert result.is_processed
    assert SECRET not in _describe(dst)
    assert _audio_stream_hash(dst) == _audio_stream_hash(src)
    assert _leftovers(dst.parent) == []


def test_removes_embedded_cover_art(sample_audio_factory, tmp_path):
    src = sample_audio_factory(filename="with_cover.mp3", with_cover_art=True)
    dst = tmp_path / "out" / "clean.mp3"

    assert "attached pic" in _describe(src)
    assert file_metadata_remover(src, dst).is_processed
    assert "attached pic" not in _describe(dst)


def test_corrupted_input_keeps_existing_destination(tmp_path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    out_dir.mkdir()
    src = in_dir / "broken.mp3"
    src.write_bytes(b"not audio")
    dst = out_dir / "existing.mp3"
    dst.write_bytes(b"intact")

    assert file_metadata_remover(src, dst).is_failed
    assert dst.read_bytes() == b"intact"
    assert _leftovers(out_dir) == []


def test_refuses_to_overwrite_source(sample_audio_factory):
    src = sample_audio_factory(filename="source.mp3")
    original = src.read_bytes()

    assert file_metadata_remover(src, src).is_failed
    assert src.read_bytes() == original


def test_raises_when_cancelled(sample_audio_factory, tmp_path):
    src = sample_audio_factory(filename="source.mp3")
    out_dir = tmp_path / "out"
    cancel_event = threading.Event()
    cancel_event.set()

    with pytest.raises(InterruptedError):
        file_metadata_remover(src, out_dir / "clean.mp3", cancel_event=cancel_event)

    assert not out_dir.exists() or list(out_dir.iterdir()) == []


def test_batch_preserves_hierarchy_and_strips(sample_audio_factory, tmp_path):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    (in_dir / "album").mkdir(parents=True)
    plain_a = sample_audio_factory(filename="plain_a.mp3")
    plain_b = sample_audio_factory(filename="plain_b.flac")
    _ffmpeg("-i", str(plain_a), "-c", "copy", "-metadata", f"title={SECRET}", str(in_dir / "a.mp3"))
    _ffmpeg("-i", str(plain_b), "-c", "copy", "-metadata", f"artist={SECRET}", str(in_dir / "album" / "b.flac"))

    stats = directory_metadata_remover(in_dir, out_dir)

    assert stats["success"] == 2 and stats["failed"] == 0
    session = out_dir / "clean_metadata"
    for output in (session / "a.mp3", session / "album" / "b.flac"):
        assert output.exists()
        assert SECRET not in _describe(output)
