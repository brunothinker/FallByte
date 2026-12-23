"""Core (video): optional light_compression, remove_metadata, and remove_subtitles flags."""

from pathlib import Path

from src.video import (
    video_file_compression,
    video_file_conversion,
    video_file_downscale,
    video_track_selector,
)


def test_conversion_strategies_apply_light_compression_and_metadata_strip():
    strategies = dict(
        video_file_conversion._build_strategies(
            Path("ffmpeg"),
            Path("in.avi"),
            Path("out.mp4"),
            "mp4",
            "h264",
            True,
            True,
            light_compression=True,
            remove_metadata=True,
        )
    )
    assert "-map_metadata" in strategies["remux"]
    assert "-1" in strategies["remux"]
    assert "-crf" in strategies["safe re-encode"]


def test_compression_strategies_respect_remove_metadata_and_subtitles():
    strategies = dict(
        video_file_compression._build_strategies(
            Path("ffmpeg"),
            Path("in.mkv"),
            Path("out.mkv"),
            "mkv",
            80,
            "h264",
            False,
            False,
            remove_metadata=True,
            remove_subtitles=True,
        )
    )
    assert "re-encode keeping subtitles" not in strategies
    assert "-map_metadata" in strategies["safe re-encode"]
    assert "-sn" in strategies["safe re-encode"]


def test_downscale_strategies_apply_light_compression_and_metadata_strip():
    strategies = dict(
        video_file_downscale._build_strategies(
            Path("ffmpeg"),
            Path("in.mp4"),
            Path("out.mp4"),
            "mp4",
            720,
            "h264",
            True,
            True,
            light_compression=True,
            remove_metadata=True,
        )
    )
    cmd = strategies["downscale (audio copy)"]
    assert "-map_metadata" in cmd
    assert "-1" in cmd


def test_remux_strategies_strip_metadata_when_requested():
    strategies = dict(
        video_track_selector._build_remux_strategies(
            Path("ffmpeg"),
            Path("in.mkv"),
            Path("out.mkv"),
            ["-map", "0:V?", "-map", "0:1"],
            [],
            remove_metadata=True,
        )
    )
    primary = strategies["lossless_remux_with_metadata"]
    assert "-map_metadata" in primary
    assert primary[primary.index("-map_metadata") + 1] == "-1"
