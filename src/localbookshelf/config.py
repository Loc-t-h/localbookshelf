"""Runtime configuration and platform-specific paths."""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

APP_NAME = "localbookshelf"

# The library folder is configuration, not state, so it is read from the
# environment rather than stored in the database. The database stays a
# disposable cache: delete the data directory and only the cache is lost.
LIBRARY_PATH_VAR = "LIBRARY_PATH"

# Extensions we will attempt to open. Anything else in the library is ignored.
SUPPORTED_EXTENSIONS = {
    ".epub": "epub",
    ".pdf": "pdf",
    ".cbz": "cbz",
    ".cbr": "cbr",
    ".mobi": "mobi",
    ".azw": "mobi",
    ".azw3": "mobi",
}

# A directory named "[Folder] Fiction" becomes a folder you can click into on
# the shelf; everything else is flattened as before. Opting in by name keeps
# the library folder the source of truth -- you decide what is a shelf folder
# by how you name it, and the app never reorganises anything itself.
FOLDER_MARKER_RE = re.compile(r"^\[folder\]\s*", re.I)


def folder_label(dirname: str) -> str | None:
    """"[Folder] Fiction" -> "Fiction". None if it is not a marked folder."""
    if not FOLDER_MARKER_RE.match(dirname):
        return None
    return FOLDER_MARKER_RE.sub("", dirname).strip() or None


# Junk that shows up in libraries shared between macOS, Linux and NAS boxes.
IGNORED_DIR_NAMES = {
    "@eaDir",
    "#recycle",
    ".git",
    ".Trash",
    ".Trashes",
    "__MACOSX",
    "lost+found",
}


def env_file_candidates() -> list[Path]:
    """Where we look for a .env, nearest first.

    The working directory comes first so a repo checkout's .env wins during
    development; the user config directory is what a globally installed CLI
    falls back on.
    """
    xdg = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(xdg) if xdg else Path.home() / ".config"
    return [Path.cwd() / ".env", config_home / APP_NAME / ".env"]


def load_env_file(candidates: list[Path] | None = None) -> Path | None:
    """Populate os.environ from the first .env that exists.

    Variables already set in the real environment win, which is what makes
    `LIBRARY_PATH=/other localbookshelf serve` and compose's `environment:`
    block override the file instead of fighting it.
    """
    from dotenv import load_dotenv

    for path in candidates if candidates is not None else env_file_candidates():
        if path.is_file():
            load_dotenv(path, override=False)
            return path
    return None


def roots_from_env() -> list[Path]:
    """Library folders from $LIBRARY_PATH, separated by os.pathsep (":")."""
    raw = os.environ.get(LIBRARY_PATH_VAR, "")
    return [
        Path(part.strip()).expanduser()
        for part in raw.split(os.pathsep)
        if part.strip()
    ]


def default_data_dir() -> Path:
    """Where the database and cover cache live. Never inside the library."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / APP_NAME


@dataclass
class Config:
    data_dir: Path = field(default_factory=default_data_dir)
    roots: list[Path] = field(default_factory=list)
    host: str = "127.0.0.1"
    port: int = 8080
    offline: bool = False

    @property
    def db_path(self) -> Path:
        return self.data_dir / "library.db"

    @property
    def covers_dir(self) -> Path:
        return self.data_dir / "covers"

    @property
    def http_cache_dir(self) -> Path:
        return self.data_dir / "http-cache"

    def ensure_dirs(self) -> None:
        self.covers_dir.mkdir(parents=True, exist_ok=True)
        self.http_cache_dir.mkdir(parents=True, exist_ok=True)
