"""Core (video): lossless metadata removal tests."""

import subprocess
import threading
from pathlib import Path

import pytest

from src.utils.binary_manager import get_ffmpeg_path
from src.video import video_file_metadata as engine
from src.video.video_directory_metadata import directory_metadata_remover
from src.video.video_file_metadata import file_metadata_remover

SECRET = "SECRET-METADATA"
LOCATION = "-23.5505-046.6333/"


def _ffmpeg(*args: str) -> None:
    subprocess.run(
        [str(get_ffmpeg_path()), "-v", "error", "-y", *args],
        check=True,
        capture_output=True,
    )


def _describe(path: Path) -> str:
    """Returns the `ffmpeg -i` report of a file."""
    result = subprocess.run(
        [str(get_ffmpeg_path()), "-hide_banner", "-i", str(path)],
        check=False,
        capture_output=True,
    )
    return result.stderr.decode("utf-8", errors="ignore")


def _stream_hashes(path: Path) -> list[str]:
    """Hashes the video and audio packets, to prove nothing was re-encoded."""
    result = subprocess.run(
        [
            str(get_ffmpeg_path()), "-v", "error", "-i", str(path),
            "-map", "0:V", "-map", "0:a", "-c", "copy",
            "-f", "streamhash", "-hash", "md5", "-",
        ],
        check=True,
        capture_output=True,
    )
    return result.stdout.decode().splitlines()


def _leftovers(folder: Path) -> list[Path]:
    return [*folder.glob(".*_tmp_*"), *folder.glob(".*_chapters_*")]


@pytest.fixture
def tagged_video(create_sample_video, tmp_path):
    """Factory: sample video carrying title, location and creation date."""

    def _create(path: Path) -> Path:
        plain = create_sample_video(tmp_path / f"plain{path.suffix}")
        _ffmpeg(
            "-i", str(plain), "-c", "copy",
            "-metadata", f"title={SECRET}",
            "-metadata", f"comment={SECRET}",
            "-metadata", f"location={LOCATION}",
            "-metadata", "creation_time=2020-01-02T03:04:05Z",
            str(path),
        )
        return path

    return _create


@pytest.fixture
def rich_video(create_sample_video, tmp_path):
    """Factory: video with named tracks, subtitle and titled chapters."""

    def _create(path: Path, subtitle_codec: str, extra: list[str] | None = None) -> Path:
        base = create_sample_video(tmp_path / "base.mp4")
        subtitle = tmp_path / "sub.srt"
        subtitle.write_text(
            "1\n00:00:00,000 --> 00:00:01,000\nhello\n", encoding="utf-8"
        )
        chapters = tmp_path / "chapters.txt"
        chapters.write_text(
            f";FFMETADATA1\ntitle={SECRET}\n"
            "[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=500\ntitle=Intro\n"
            "[CHAPTER]\nTIMEBASE=1/1000\nSTART=500\nEND=1000\ntitle=Outro\n",
            encoding="utf-8",
        )
        _ffmpeg(
            "-i", str(base), "-i", str(subtitle), "-i", str(chapters),
            "-map", "0", "-map", "1",
            "-map_metadata", "2", "-map_chapters", "2",
            "-c", "copy", "-c:s", subtitle_codec,
            "-metadata:s:a:0", "language=por",
            "-metadata:s:a:0", "title=Commentary",
            "-metadata:s:s:0", "language=eng",
            *(extra or []),
            str(path),
        )
        return path

    return _create


@pytest.mark.parametrize("ext", ["mp4", "mkv", "mov", "avi"])
def test_removes_tags_without_reencoding(tmp_workspace, tagged_video, ext):
    """Tags are stripped and video/audio packets stay identical."""
    in_dir, out_dir = tmp_workspace
    src = tagged_video(in_dir / f"input.{ext}")
    dst = out_dir / f"clean.{ext}"

    result = file_metadata_remover(src, dst)

    assert result.is_processed
    report = _describe(dst)
    assert SECRET not in report
    assert LOCATION not in report
    assert "2020-01-02" not in report
    assert _stream_hashes(dst) == _stream_hashes(src)
    assert _leftovers(out_dir) == []


@pytest.mark.parametrize(("ext", "subtitle_codec"), [("mkv", "srt"), ("mp4", "mov_text")])
def test_keeps_subtitles_chapters_and_languages(
    tmp_workspace, rich_video, ext, subtitle_codec
):
    """Subtitles, chapter titles and track languages survive the cleanup."""
    in_dir, out_dir = tmp_workspace
    src = rich_video(in_dir / f"input.{ext}", subtitle_codec)
    dst = out_dir / f"clean.{ext}"

    assert file_metadata_remover(src, dst).is_processed

    report = _describe(dst)
    assert "Subtitle:" in report
    assert "Intro" in report and "Outro" in report
    assert "(por)" in report and "(eng)" in report
    assert SECRET not in report


def test_mkv_keeps_track_names_and_fonts_only(tmp_workspace, rich_video, tmp_path):
    """Fonts needed by subtitles are kept; other attachments are removed."""
    in_dir, out_dir = tmp_workspace
    font = tmp_path / "style.ttf"
    font.write_bytes(b"\x00\x01\x00\x00" + b"f" * 64)
    note = tmp_path / "private-note.txt"
    note.write_text(SECRET, encoding="utf-8")
    src = rich_video(
        in_dir / "input.mkv",
        "ass",
        extra=[
            "-attach", str(font),
            "-metadata:s:t:0", "mimetype=application/x-truetype-font",
            "-attach", str(note),
            "-metadata:s:t:1", "mimetype=text/plain",
        ],
    )
    dst = out_dir / "clean.mkv"

    assert file_metadata_remover(src, dst).is_processed

    report = _describe(dst)
    assert "Commentary" in report
    assert "style.ttf" in report
    assert "private-note.txt" not in report


def test_removes_data_tracks(tmp_workspace, create_sample_video, tmp_path):
    """Data streams (here a timecode track) are not copied to the output."""
    in_dir, out_dir = tmp_workspace
    base = create_sample_video(tmp_path / "base.mp4")
    src = in_dir / "input.mov"
    _ffmpeg("-i", str(base), "-c", "copy", "-timecode", "01:02:03:04", str(src))
    assert "Data:" in _describe(src)

    dst = out_dir / "clean.mov"
    assert file_metadata_remover(src, dst).is_processed

    report = _describe(dst)
    assert "Data:" not in report
    assert "01:02:03:04" not in report


def test_removes_cover_art(tmp_workspace, create_sample_video, create_sample_image, tmp_path):
    """Embedded cover pictures are dropped."""
    in_dir, out_dir = tmp_workspace
    base = create_sample_video(tmp_path / "base.mp4")
    cover = create_sample_image(tmp_path / "cover.png")
    src = in_dir / "input.mp4"
    _ffmpeg(
        "-i", str(base), "-i", str(cover), "-map", "0", "-map", "1", "-c", "copy",
        "-disposition:v:1", "attached_pic", str(src),
    )
    assert "attached pic" in _describe(src)

    dst = out_dir / "clean.mp4"
    assert file_metadata_remover(src, dst).is_processed

    assert "attached pic" not in _describe(dst)


def test_corrupted_input_keeps_existing_destination(tmp_workspace):
    """A failure never touches a pre-existing file nor leaves temporary files."""
    in_dir, out_dir = tmp_workspace
    src = in_dir / "broken.mp4"
    src.write_bytes(b"not a video")
    dst = out_dir / "existing.mp4"
    dst.write_bytes(b"intact")

    assert file_metadata_remover(src, dst).is_failed

    assert dst.read_bytes() == b"intact"
    assert _leftovers(out_dir) == []


def test_refuses_to_overwrite_source(tmp_workspace, create_sample_video):
    in_dir, _ = tmp_workspace
    src = create_sample_video(in_dir / "input.mp4")
    original = src.read_bytes()

    assert file_metadata_remover(src, src).is_failed
    assert src.read_bytes() == original


def test_raises_when_cancelled(tmp_workspace, create_sample_video):
    in_dir, out_dir = tmp_workspace
    src = create_sample_video(in_dir / "input.mp4")
    cancel_event = threading.Event()
    cancel_event.set()

    with pytest.raises(InterruptedError):
        file_metadata_remover(src, out_dir / "clean.mp4", cancel_event=cancel_event)

    assert list(out_dir.iterdir()) == []


def test_no_strategy_drops_subtitles():
    """If subtitles cannot be copied the file must fail, not lose them."""
    strategies = engine._build_strategies(
        Path("ffmpeg"), Path("in.mkv"), Path("out.mkv"), Path("chapters.txt"),
        "mkv", [], [], [],
    )

    for label, command in strategies:
        assert "0:s?" in command, label
        assert "-sn" not in command, label


def test_chapter_filter_keeps_only_times_and_titles():
    dump = (
        f";FFMETADATA1\ntitle={SECRET}\n"
        "[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=5\n"
        f"title=Line one\\\nLine two\nartist={SECRET}\n"
        f"[STREAM]\ntitle={SECRET}\n"
    )

    filtered = engine._filter_chapters(dump)

    assert SECRET not in filtered
    assert "title=Line one\\\nLine two" in filtered
    assert "START=0" in filtered and "END=5" in filtered


def test_font_parser_ignores_other_attachments():
    report = (
        "  Stream #0:2: Attachment: ttf\n    Metadata:\n"
        "      filename        : a.ttf\n"
        "      mimetype        : application/x-truetype-font\n"
        "  Stream #0:3: Attachment: none\n    Metadata:\n"
        "      filename        : note.txt\n"
        "      mimetype        : text/plain\n"
    )

    fonts = engine._parse_font_attachments(report)

    assert [index for index, _ in fonts] == [2]


def test_batch_preserves_hierarchy_and_strips(tmp_workspace, tagged_video):
    in_dir, out_dir = tmp_workspace
    (in_dir / "trip").mkdir()
    tagged_video(in_dir / "a.mp4")
    tagged_video(in_dir / "trip" / "b.mkv")

    stats = directory_metadata_remover(in_dir, out_dir)

    assert stats["success"] == 2 and stats["failed"] == 0
    session = out_dir / "clean_metadata"
    for output in (session / "a.mp4", session / "trip" / "b.mkv"):
        assert output.exists()
        assert SECRET not in _describe(output)


def test_batch_continues_after_a_broken_file(tmp_workspace, create_sample_video):
    in_dir, out_dir = tmp_workspace
    (in_dir / "a_broken.mp4").write_bytes(b"not a video")
    create_sample_video(in_dir / "b_good.mp4")

    stats = directory_metadata_remover(in_dir, out_dir)

    assert stats["success"] == 1 and stats["failed"] == 1
    assert (out_dir / "clean_metadata" / "b_good.mp4").exists()


def test_batch_without_videos_creates_nothing(tmp_workspace):
    in_dir, out_dir = tmp_workspace
    (in_dir / "notes.txt").write_text("text", encoding="utf-8")

    stats = directory_metadata_remover(in_dir, out_dir)

    assert stats.get("no_files") is True
    assert list(out_dir.iterdir()) == []


def test_batch_cancellation_leaves_nothing_behind(tmp_workspace):
    in_dir, out_dir = tmp_workspace
    (in_dir / "clip.mp4").write_bytes(b"source")
    cancel_event = threading.Event()
    cancel_event.set()

    stats = directory_metadata_remover(in_dir, out_dir, cancel_event=cancel_event)

    assert stats["cancelled"] is True
    assert list(out_dir.iterdir()) == []
