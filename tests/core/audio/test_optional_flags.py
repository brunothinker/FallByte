"""Tests for optional light_compression and remove_metadata flags across audio engines."""

from pathlib import Path

from src.audio import (
    audio_file_compression,
    audio_file_conversion,
    audio_file_extraction,
    audio_file_normalization,
)
from src.audio.utils.audio_ffmpeg_utils import METADATA_STRIP_ARGS
from src.utils.file_result import FileResult


def test_conversion_build_strategies_flags():
    ffmpeg_bin = Path("ffmpeg")
    src = Path("in.wav")
    tmp = Path("tmp.mp3")

    plain = audio_file_conversion._build_strategies(
        ffmpeg_bin, src, tmp, "mp3", light_compression=False, remove_metadata=False
    )[0][1]
    assert "-map_metadata" not in plain

    flagged = audio_file_conversion._build_strategies(
        ffmpeg_bin, src, tmp, "mp3", light_compression=True, remove_metadata=True
    )[0][1]
    for arg in METADATA_STRIP_ARGS:
        assert arg in flagged
    assert "-write_id3v1" in flagged
    assert "-id3v2_version" in flagged


def test_conversion_same_format_remove_metadata_calls_remover(tmp_path, monkeypatch):
    src = tmp_path / "song.mp3"
    dst = tmp_path / "out.mp3"
    src.write_bytes(b"fake-audio-data")

    class DummyInfo:
        audio_codecs = ["mp3"]
        channels = 2
        duration_seconds = 1.0

    monkeypatch.setattr(audio_file_conversion, "get_ffmpeg_path", lambda: Path("ffmpeg"))
    monkeypatch.setattr(audio_file_conversion, "probe_audio_streams", lambda *_: DummyInfo())

    called = {}
    def fake_remover(input_path, output_path, cancel_event=None, file_progress_callback=None):
        called["input"] = input_path
        called["output"] = output_path
        return FileResult.processed()

    monkeypatch.setattr(audio_file_conversion, "file_metadata_remover", fake_remover)

    res = audio_file_conversion.file_converter(
        src, dst, target_format="mp3", light_compression=False, remove_metadata=True
    )
    assert res == FileResult.processed()
    assert called == {"input": src, "output": dst}


def test_compression_build_strategies_remove_metadata():
    ffmpeg_bin = Path("ffmpeg")
    src = Path("in.mp3")
    tmp = Path("tmp.mp3")

    cmd = audio_file_compression._build_strategies(
        ffmpeg_bin, src, tmp, "mp3", quality=80, channels=2, remove_metadata=True
    )[0][1]
    for arg in METADATA_STRIP_ARGS:
        assert arg in cmd
    assert "-write_id3v1" in cmd


def test_compression_uncompressible_with_remove_metadata_calls_remover(tmp_path, monkeypatch):
    src = tmp_path / "track.flac"
    dst = tmp_path / "out.flac"
    src.write_bytes(b"fake-flac-data")

    class DummyInfo:
        audio_codecs = ["flac"]
        channels = 2
        duration_seconds = 1.0

    monkeypatch.setattr(audio_file_compression, "get_ffmpeg_path", lambda: Path("ffmpeg"))
    monkeypatch.setattr(audio_file_compression, "probe_audio_streams", lambda *_: DummyInfo())

    called = {}
    def fake_remover(input_path, output_path, cancel_event=None, file_progress_callback=None):
        called["input"] = input_path
        called["output"] = output_path
        return FileResult.processed()

    monkeypatch.setattr(audio_file_compression, "file_metadata_remover", fake_remover)

    res = audio_file_compression.file_compressor(
        src, dst, quality=80, remove_metadata=True
    )
    assert res == FileResult.processed()
    assert called == {"input": src, "output": dst}


def test_extraction_build_strategies_flags():
    ffmpeg_bin = Path("ffmpeg")
    src = Path("in.mp4")
    tmp = Path("tmp.mp3")

    cmd = audio_file_extraction._build_strategies(
        ffmpeg_bin,
        src,
        tmp,
        "mp3",
        light_compression=True,
        remove_metadata=True,
    )[0][1]
    for arg in METADATA_STRIP_ARGS:
        assert arg in cmd
    assert "-write_id3v1" in cmd


def test_normalization_build_strategies_flags():
    ffmpeg_bin = Path("ffmpeg")
    src = Path("in.mp3")
    tmp = Path("tmp.mp3")
    preset = audio_file_normalization.resolve_loudness_preset("podcast")

    cmd = audio_file_normalization._build_strategies(
        ffmpeg_bin,
        src,
        tmp,
        "mp3",
        preset=preset,
        channels=2,
        sample_rate=44100,
        source_bitrate_kbps=320,
        light_compression=True,
        remove_metadata=True,
    )[0][1]
    for arg in METADATA_STRIP_ARGS:
        assert arg in cmd
    assert "-write_id3v1" in cmd
    assert "-af" in cmd
