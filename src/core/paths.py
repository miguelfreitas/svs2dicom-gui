"""Filesystem helpers: safe names, free space, source fingerprints."""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

_INVALID_WINDOWS_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL"}
_RESERVED_NAMES.update(f"COM{index}" for index in range(1, 10))
_RESERVED_NAMES.update(f"LPT{index}" for index in range(1, 10))


class OutputExistsError(RuntimeError):
    """The destination directory already exists."""


def sanitize_component(value: str, fallback: str = "slide", max_length: int = 80) -> str:
    cleaned = _INVALID_WINDOWS_CHARS.sub("_", value.strip())
    cleaned = cleaned.rstrip(" .")
    if not cleaned:
        cleaned = fallback
    if cleaned.split(".")[0].upper() in _RESERVED_NAMES:
        cleaned = "_" + cleaned
    return cleaned[:max_length]


def output_dir_for(root: Path, accession: str, container: str) -> Path:
    accession_part = sanitize_component(accession, "accession")
    container_part = sanitize_component(container, "slide")
    return root / f"{accession_part}_{container_part}"


def sha256_head_tail(path: Path, chunk: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    size = path.stat().st_size
    with path.open("rb") as handle:
        digest.update(handle.read(chunk))
        if size > chunk:
            handle.seek(max(chunk, size - chunk))
            digest.update(handle.read(chunk))
    return digest.hexdigest()


def free_space_bytes(path: Path) -> int:
    return shutil.disk_usage(path).free
