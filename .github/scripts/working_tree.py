"""Keep the paths given to the CI scripts inside the working tree."""

from pathlib import Path


def confine_to_working_tree(path_value: str, label: str) -> Path:
    """Resolve a command-line path and refuse it when it leaves the working tree.

    CI and both local pipelines run the scripts from the repository root, so any
    path that resolves elsewhere, through ``..``, an absolute path or a
    symlink, is rejected rather than read or written.
    """
    root = Path.cwd().resolve()
    resolved = (root / path_value).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError(f"{label} must stay inside {root}: {path_value}")
    return resolved
