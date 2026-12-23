from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.audio.audio_directory_normalization import directory_normalizer
from src.audio.audio_file_normalization import DEFAULT_LOUDNESS_PRESET
from src.formats import NORMALIZABLE_AUDIO_FORMATS
from src.utils.progress import ProgressInfo
from ui.controllers.base_controller import BaseController

__all__ = [
    "AudioNormalizationController",
    "AudioNormalizationOptions",
    "normalizable_audio_formats",
]


@dataclass(frozen=True)
class AudioNormalizationOptions:
    """Validated user configuration for batch audio loudness normalization."""

    preset: str = DEFAULT_LOUDNESS_PRESET
    light_compression: bool = False
    remove_metadata: bool = False


def _resolve_params(params: Any) -> tuple[str, bool, bool]:
    if isinstance(params, AudioNormalizationOptions):
        return (
            params.preset or DEFAULT_LOUDNESS_PRESET,
            bool(params.light_compression),
            bool(params.remove_metadata),
        )
    return params or DEFAULT_LOUDNESS_PRESET, False, False


def normalizable_audio_formats() -> list[str]:
    """Returns sorted uppercase audio format names supported by loudness normalization."""
    return sorted(fmt.upper() for fmt in NORMALIZABLE_AUDIO_FORMATS)


class AudioNormalizationController(BaseController):
    """Batch loudness normalization. ``params`` is ``AudioNormalizationOptions`` or preset key."""

    progress_i18n_key = "msg_normalizing_progress"
    show_speed = True
    supports_single_file = False

    def supported_formats(self) -> list[str]:
        return normalizable_audio_formats()

    def run_batch_engine(
        self,
        input_dir: Path,
        output_dir: Path,
        params: Any,
        progress_callback: Callable[[ProgressInfo], None],
    ) -> dict[str, Any]:
        preset, light_compression, remove_metadata = _resolve_params(params)
        return directory_normalizer(
            input_dir=input_dir,
            output_dir=output_dir,
            preset_key=preset,
            progress_callback=progress_callback,
            cancel_event=self.cancel_event,
            light_compression=light_compression,
            remove_metadata=remove_metadata,
        )
