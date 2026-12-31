"""The settings of ``config.yaml`` without starting the app: their defaults, their values, and what is wrong with one.

``modules.core.config`` probes the hardware and exits on a bad file as soon as it is imported, so the text interface
(``modules/tui``) reads and judges settings here. It imports nothing of the app.
"""

import math
import tomllib
from pathlib import Path

import yaml

APP_DIR = Path(__file__).resolve().parents[2]
CONFIG_PATH = APP_DIR / "config.yaml"

# What the app uses for a setting the file leaves out.
DEFAULTS = {
    "input_file": r"C:\Videos\My_Capture.mp4",
    "output_file": r"C:\Videos\Restored_Master.mp4",
    "debug_logging": False,
    "deinterlace_mode": "QTGMC",
    "encoder": "prores",
    "resume_segment_minutes": 5,
    "tv_standard": "ntsc",
    "field_order": "tff",
    "audio_codec": "aac",
    "auto_drift_correction": True,
    "audio_bitrate": "320k",
    "audio_sync_offset": 0.0,
    "audio_drift_min_seconds": 0.05,
    "audio_drift_max_percent": 0.5,
    "performance_profile": "auto",
    "output_suffix": "_deinterlaced_prores",
    "output_suffix_av1": "_deinterlaced_av1",
}
CHOICES = {
    "deinterlace_mode": ("QTGMC",),
    "encoder": ("prores", "av1"),
    "tv_standard": ("auto", "ntsc", "pal"),
    "field_order": ("tff", "bff"),
    "audio_codec": ("aac", "flac", "pcm_s24le"),
    "performance_profile": ("auto", "manual"),
}
_NOT_NEGATIVE = frozenset(("resume_segment_minutes", "audio_drift_min_seconds", "audio_drift_max_percent"))
_SUFFIXES = frozenset(("output_suffix", "output_suffix_av1"))
_FOLDER_MARKS = frozenset("/\\")


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _number_problem(key, value):
    if not _is_number(value):
        return f"{key} must be a number, not {value!r}"
    return f"{key} must be 0 or more" if key in _NOT_NEGATIVE and value < 0 else None


def _text_problem(key, value):
    if not isinstance(value, str) or not value.strip():
        return f"{key} cannot be {value!r}"
    # An output named like its source would replace it, and a folder scan would take it for a new tape.
    return f"{key} cannot hold a folder" if key in _SUFFIXES and _FOLDER_MARKS.intersection(value) else None


def _kind_problem(key, value):
    default = DEFAULTS.get(key)
    if isinstance(default, bool):
        return None if isinstance(value, bool) else f"{key} is on or off, not {value!r}"
    if _is_number(default):
        return _number_problem(key, value)
    return _text_problem(key, value) if isinstance(default, str) else None


def problem(key, value, settings):
    """Why the app could not run with ``key`` set to ``value`` beside the other ``settings``, in words, or None."""
    if key in CHOICES and value not in CHOICES[key]:
        return f"{key} cannot be {value!r}: it is one of {', '.join(CHOICES[key])}"
    if key in ("encoder", "audio_codec") and (settings.get("encoder"), settings.get("audio_codec")) == ("prores", "flac"):
        return "FLAC sound does not fit the ProRes .mov file: use aac or pcm_s24le with prores, or encode to av1"
    return _kind_problem(key, value)


def with_defaults(content):
    """The settings a parsed file gives, with the defaults for what it leaves out."""
    return {**DEFAULTS, **content}


def current(path=CONFIG_PATH):
    """The settings of the next run; the defaults when the file cannot be used (the run itself says why)."""
    try:
        content = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError):
        content = None
    return with_defaults(content if isinstance(content, dict) else {})


def app_version():
    """The version in ``pyproject.toml``, or an empty text."""
    try:
        with open(APP_DIR / "pyproject.toml", "rb") as handle:
            return str(tomllib.load(handle)["project"]["version"])
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return ""
