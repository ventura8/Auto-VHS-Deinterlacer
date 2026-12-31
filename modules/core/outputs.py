"""Which files are captures to deinterlace, and where each result goes: one rule for the console and the text interface.

The settings are passed in, so this module imports nothing of the app and starts no hardware detection.
"""

from pathlib import Path

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".avi", ".mov", ".ts", ".m2ts", ".mpg", ".mpeg"}
_LEGACY_OUTPUT_TOKENS = ("_deinterlaced", "_intermediate")


def excluded_name_tokens(settings) -> tuple[str, ...]:
    """Name fragments that mark a file as one of our own outputs.

    The configured ``output_suffix`` values are included, not just the historic
    defaults: with a custom suffix such as ``_restored`` a folder scan would
    otherwise queue a finished output and deinterlace it a second time.
    """
    configured = (
        settings.get("output_suffix", "_deinterlaced_prores"),
        settings.get("output_suffix_av1", "_deinterlaced_av1"),
    )
    return _LEGACY_OUTPUT_TOKENS + tuple(token for token in configured if isinstance(token, str) and token)


def is_capture_name(path: Path, settings, extensions=frozenset(VIDEO_EXTENSIONS)) -> bool:
    """Whether the name is a video's, and not one of our own outputs."""
    return path.suffix.lower() in extensions and not any(token in path.name for token in excluded_name_tokens(settings))


def output_path(source: Path, encoder: str, settings) -> Path:
    """Where the result of ``source`` goes: beside it, named after the encoder."""
    if encoder == "av1":
        suffix = settings.get("output_suffix_av1", "_deinterlaced_av1")
    else:
        suffix = settings.get("output_suffix", "_deinterlaced_prores")
    extension = ".mov" if encoder == "prores" else ".mkv"
    return source.parent / f"{source.stem}{suffix}{extension}"
