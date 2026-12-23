# FallByte Architecture

Overview of FallByte's module boundaries, data flow, and testing layout.

---

## 1. System Overview

FallByte keeps a strict boundary between the **Presentation Layer (`ui/`)** and the **Media Processing Engine (`src/`)**. Views never call media libraries or external binaries directly; **Controllers** validate inputs, run jobs in background threads, and stream progress and structured logs back to the UI.

```mermaid
flowchart TD
    Entry["main.py<br/>(Bootstrap & CLI)"] --> UI

    subgraph Presentation ["Presentation Layer (ui/)"]
        UI["Pages & Components<br/>(ui/pages/, ui/components/)"]
        Router["Router & Registry<br/>(router.py, registry.py)"]
        I18n["i18n Engine<br/>(ui/i18n.py)"]
        Ctrl["Controllers<br/>(ui/controllers/)"]

        UI <--> Router
        UI --> I18n
        UI <--> Ctrl
    end

    subgraph Resources ["Static Resources (resources/)"]
        Locales["YAML Locales<br/>(10 languages + _template.yaml)"]
        Binaries["Bundled Binaries<br/>(FFmpeg)"]
    end

    subgraph Engine ["Core Processing Engine (src/)"]
        Utils["Batch Runner, FileResult & Helpers<br/>(src/utils/)"]
        Img["Image Engine<br/>(src/image/)"]
        Vid["Video Engine<br/>(src/video/)"]
        Aud["Audio Engine<br/>(src/audio/)"]

        Utils --> Img
        Utils --> Vid
        Utils --> Aud
    end

    I18n -.->|Loads| Locales
    Ctrl -->|Dispatches Jobs & Reads Logs| Utils
    Ctrl -->|Single-File Jobs| Img
    Ctrl -->|Single-File Jobs| Vid
    Ctrl -->|Single-File Jobs| Aud
    Vid -->|Locates| Binaries
    Aud -->|Locates| Binaries
    Entry -.->|Loads Config| Utils
```

---

## 2. Directory Structure

```text
FallByte/
├── main.py                  # App entry point, logging setup, and CLI flags (--version, --smoke-test, --debug)
├── FallByte.spec            # PyInstaller build configuration
├── docs/                    # Project documentation (ARCHITECTURE, CONTRIBUTING, SECURITY, etc.)
├── packaging/               # Distro packaging scripts (.deb, .rpm, .AppImage) & Docker test runners
├── resources/
│   ├── bin/                 # Bundled platform-specific static FFmpeg binaries (linux/, windows/)
│   ├── icons/               # Application icons (.ico, .png)
│   └── locales/             # YAML translation files (en, pt, es, fr, de, it, ja, ko, ru, zh + _template)
├── src/                     # Core domain & media processing engine (zero imports from ui/)
│   ├── formats.py           # Supported extensions, target formats, and uncompressible format sets
│   ├── image/               # Image compression, conversion, resize, and metadata removal
│   ├── video/               # Video compression, conversion, downscale, track remuxing, and metadata removal
│   ├── audio/               # Audio compression, conversion, extraction, EBU R128 normalization, and metadata removal
│   └── utils/               # Batch runner, FileResult, binary_manager, config_manager, naming, cleanup
├── tests/                   # Pytest suite mirroring src/ and ui/
│   ├── test_main.py         # Entry point, CLI flags, and window configuration tests
│   ├── core/                # Engine & utility tests (audio/, image/, video/, utils/, isolation checks)
│   └── ui/                  # UI, controller, theme, i18n, component, and log coloring tests
└── ui/                      # Presentation & interaction layer (Flet)
    ├── app_layout.py        # Main window shell, sidebar navigation, and modal overlays
    ├── router.py            # View routing
    ├── registry.py          # Module and tool route definitions
    ├── theme.py             # Dark/light color presets and Flet Theme builder
    ├── i18n.py              # Locale loader, OS language detection, and translation lookup
    ├── components/          # Reusable widgets (tool_page scaffold, option_checkbox, pickers, summary/settings dialogs)
    ├── controllers/         # BaseController and per-tool controllers
    ├── pages/               # Home, media hubs, and tool page builders
    └── utils/               # UI helpers (path validation, format lists, structured log capture)
```

---

## 3. Key Responsibilities

### Processing Engine (`src/`)
- **Single vs. Batch Modules:** Each media domain (`src/image/`, `src/video/`, `src/audio/`) separates single-file workers (`*_file_*.py`) returning a unified `FileResult` (`PROCESSED`, `SKIPPED`, `FAILED`) from directory orchestrators (`*_directory_*.py`).
- **Batch Runner (`src/utils/batch_runner.py`):** Coordinates folder scans, progress updates (`src/utils/progress.py`), safe output naming (`src/utils/output_naming.py`), and session cleanup (`src/utils/cleanup.py`).
  - **Per-file errors** are caught, logged, and counted in `failed` without aborting the remaining queue.
  - **Cancellation (`InterruptedError`)** stops processing and removes only newly created files tracked in the current session, preserving any pre-existing files.
  - **Batch-level errors** (e.g., scan or setup failures) abort the batch and populate `stats["error"]`.
- **Binary Management (`src/utils/binary_manager.py`):** Resolves the bundled static `ffmpeg` binary inside `resources/bin/` (and inside PyInstaller's `sys._MEIPASS` bundle when packaged).
- **Image Pixel Limit (`src/image/utils/image_limits.py`):** Raises Pillow's `Image.MAX_IMAGE_PIXELS` from its server-oriented ~89.5 MP default to `250_000_000` (500 MP hard error ceiling, ~2 GB max RGBA buffer) and silences `DecompressionBombWarning` so local desktop workflows (high-resolution photography, panoramas, scans, and 3D renders) succeed without false alarms. Images exceeding the ceiling raise `Image.DecompressionBombError`, which all four image workers catch explicitly to log `<filename>: image too large (<X.X> MP)`.
- **Hybrid JPEG Metadata Stripping (`src/image/utils/jpeg_lossless_metadata.py`):** Unrotated JPEGs (`EXIF Orientation` absent or `1`) have metadata segments (`APP1` EXIF/XMP/GPS, `APP2` ICC, `APP13` IPTC, `COM`) stripped directly from the bitstream without re-encoding DCT coefficients, avoiding generational quality loss and file bloat while preserving `APP0` (JFIF) and `APP14` (Adobe color transform). Rotated JPEGs (`Orientation` `2..8`) fall back to `ImageOps.exif_transpose` + re-encode so orientation is baked into pixel layout before tags are removed. ICC profiles are stripped across all formats by privacy policy.
- **Lossless Video Metadata Removal (`src/video/video_file_metadata.py`):** Remuxes with `-c copy` into the same container. Global tags and chapters are read from a temporary chapters-only FFmetadata file (`-map_metadata -1` would also erase chapter titles), per-stream tags are dropped, and only audio/subtitle language and title, plus the tags Matroska requires for fonts, are restored. Data streams, cover art, and non-font attachments are not mapped. No strategy drops subtitles: if they cannot be copied, the file fails.
- **Two-Pass Linear Loudness Normalization (`src/audio/audio_file_normalization.py`):** Runs a Pass-1 EBU R128 measurement (`print_format=json` -> `-f null -`) mapped to 0-50% progress, then injects `measured_*` parameters and `linear=true` in Pass 2 (50-100% progress) so uniform linear gain preserves track dynamics. Falls back automatically to single-pass dynamic `loudnorm` if Pass 1 yields non-finite metrics (such as silent tracks).
- **Lossless Audio Metadata Removal (`src/audio/audio_file_metadata.py`):** Remuxes the primary audio stream with `-c:a copy` and centralized `METADATA_STRIP_ARGS` / `metadata_container_flags()` from `src/audio/utils/audio_ffmpeg_utils.py` to strip ID3/Vorbis tags, chapters, and embedded cover art without re-encoding or writing empty MP3 ID3 headers.
- **Shared Processing Option Flags (`src/video/utils/video_ffmpeg_utils.py` & `src/audio/utils/audio_ffmpeg_utils.py`):** Centralizes `METADATA_STRIP_ARGS`, `metadata_container_flags()`, and `LIGHT_COMPRESSION_QUALITY = 85` so optional light compression, metadata stripping, and subtitle removal behave consistently across conversion, compression, downscale, extraction, normalization, and track remuxing.

### Presentation & Controllers (`ui/`)
- **Tool Pages (`ui/pages/` & `ui/components/tool_page.py`):** Declarative Flet views built on a shared card scaffold aligned to `FORM_INNER_WIDTH = 500` (`ui/theme.py`), with `CARD_WIDTH = 240` picker cards and a reusable `build_option_checkbox` helper (`ui/components/option_checkbox.py`) for inline optional flags persisted via typed `*Options` dataclasses.
- **Controllers (`ui/controllers/`):** Subclass `BaseController` to handle path validation, background execution, cancellation dialogs, and structured log capture (`ui/utils/log_capture.py`) colored by semantic `LogLevel` (`INFO`, `SUCCESS`, `WARNING`, `ERROR`).
- **Localization (`ui/i18n.py` & `resources/locales/`):** Validates every locale file against `resources/locales/_template.yaml` at startup and falls back to `en.yaml` when needed.

---

## 4. Contributor Guidelines

1. **Layer Isolation:** Keep all processing logic inside `src/` and never import `ui` from `src/` (enforced by `tests/core/test_src_import_isolation.py` and `tests/core/test_architecture_isolation.py`).
2. **Code Style:** Follow PEP 8 as checked by `ruff check .`.
3. **Tests:** Add unit or integration tests in the matching directory (`tests/core/` or `tests/ui/`):
   - `tests/core/utils/test_batch_runner.py` covers batch execution, per-file failures, cancellation cleanup, and batch-level errors.
   - `tests/ui/test_base_controller.py` and `tests/ui/test_controllers_common.py` cover controller lifecycle, error handling, cancellation, and UI state restoration.
4. **i18n Sync:** Any new or changed UI string key must be updated in both `resources/locales/en.yaml` and `resources/locales/_template.yaml`.