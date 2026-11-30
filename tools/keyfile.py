"""The owner's API key file.

The key is read here and handed to the one child process or request that needs
it. It is never printed, logged or written to a file by our tools.
"""

import stat
from pathlib import Path

DEFAULT_KEY_FILE = Path.home() / ".claude_key" / "key_2026_11_30"


class KeyFileError(Exception):
    pass


def read_key(path: Path) -> str:
    """The key, or KeyFileError if the file is missing, empty, or readable by anyone but its owner."""
    try:
        info = path.stat()
    except OSError:
        raise KeyFileError(f"key file {path} is missing or cannot be read") from None
    if not stat.S_ISREG(info.st_mode):
        raise KeyFileError(f"key file {path} is not a regular file")
    if info.st_mode & 0o077:
        raise KeyFileError(f"key file {path} is accessible to users other than its owner (mode "
                           f"{stat.S_IMODE(info.st_mode):o}); run: chmod 600 {path}")
    try:
        key = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        raise KeyFileError(f"key file {path} is missing or cannot be read") from None
    if not key:
        raise KeyFileError(f"key file {path} is empty")
    if not key.isprintable() or " " in key:
        raise KeyFileError(f"key file {path} must hold one key and nothing else")
    return key


def files_containing(key: str, root: Path, skip: tuple[str, ...] = ()) -> list[str]:
    """Names of the files under root that contain the key, apart from those named in skip."""
    needle = key.encode()
    found = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.name not in skip and needle in path.read_bytes():
            found.append(str(path.relative_to(root)))
    return found
