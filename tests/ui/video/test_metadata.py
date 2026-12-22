"""UI (video): metadata removal tests (controller, page and registry)."""

from unittest.mock import MagicMock, patch

import flet as ft

from src.utils.file_result import FileResult
from tests.ui.helpers import make_job_ui
from ui.controllers.video_metadata_controller import VideoMetadataController


def test_batch_without_supported_files_shows_dialog(tmp_workspace, mock_page):
    in_dir, out_dir = tmp_workspace
    (in_dir / "notes.txt").write_bytes(b"text")
    controller = VideoMetadataController()
    controller.selected_input = in_dir
    controller.selected_output_dir = out_dir
    proceed = MagicMock()

    with patch(
        "ui.controllers.base_controller.show_no_supported_files_dialog"
    ) as mock_no_files:
        controller.preflight_batch(make_job_ui(mock_page), None, proceed)

    proceed.assert_not_called()
    mock_no_files.assert_called_once()
    assert "MP4" in mock_no_files.call_args.args[1]


def test_mixed_folder_asks_before_skipping_files(tmp_workspace, mock_page):
    in_dir, out_dir = tmp_workspace
    (in_dir / "clip.mp4").write_bytes(b"video")
    (in_dir / "notes.txt").write_bytes(b"text")
    controller = VideoMetadataController()
    controller.selected_input = in_dir
    proceed = MagicMock()

    with patch(
        "ui.controllers.base_controller.show_incompatible_files_dialog"
    ) as mock_dialog:
        controller.preflight_batch(make_job_ui(mock_page), None, proceed)

    proceed.assert_not_called()
    assert mock_dialog.call_args.kwargs["supported_count"] == 1


def test_single_file_does_not_overwrite_existing_output(
    tmp_workspace, mock_page, monkeypatch
):
    in_dir, out_dir = tmp_workspace
    src = in_dir / "clip.mp4"
    src.write_bytes(b"source")
    existing = out_dir / "clip_clean.mp4"
    existing.write_bytes(b"existing")
    controller = VideoMetadataController()
    controller.selected_input = src
    controller.selected_output_dir = out_dir

    def fake_remover(input_path, output_path, **_kwargs):
        output_path.write_bytes(b"new")
        return FileResult.processed()

    monkeypatch.setattr(
        "ui.controllers.base_controller.show_summary_dialog", MagicMock()
    )
    monkeypatch.setattr(
        "ui.controllers.video_metadata_controller.file_metadata_remover", fake_remover
    )

    controller._run_single_file_job(make_job_ui(mock_page), None)

    assert existing.read_bytes() == b"existing"
    assert (out_dir / "clip_clean_2.mp4").read_bytes() == b"new"


def test_page_renders(mock_page):
    from ui.pages.video_metadata_page import create_video_metadata_page

    view = create_video_metadata_page(mock_page, {}, lambda _: None)

    assert isinstance(view, ft.Container)
    assert len(mock_page.overlay) == 0


def test_tool_is_registered_in_video_module():
    from ui.registry import MODULE_REGISTRY

    video = next(mod for mod in MODULE_REGISTRY if mod.id == "video")

    assert "video_metadata" in [option.route_key for option in video.options]
