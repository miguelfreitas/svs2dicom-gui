"""Remember the last case and per-slide metadata between sessions.

The entries live in a small JSON file in the user's config directory, keyed by
the absolute path of each .svs file. The file contains patient identifiers; it
never leaves the machine but it is not encrypted.
"""

from __future__ import annotations

import json
import os
from dataclasses import fields
from pathlib import Path
from typing import Mapping, Sequence

from src.core.models import CaseMetadata, SlideMetadata

CASE_FIELDS = tuple(field.name for field in fields(CaseMetadata))
SLIDE_FIELDS = tuple(
    field.name for field in fields(SlideMetadata) if field.name != "path"
)
MAX_REMEMBERED_SLIDES = 500
_FORMAT_VERSION = 1


def path_key(path: str) -> str:
    """Stable key for a slide path: absolute and case-normalized."""
    return os.path.normcase(os.path.abspath(path))


def _clean_case(values: Mapping[str, object]) -> dict[str, str | bool]:
    clean: dict[str, str | bool] = {}
    for name in CASE_FIELDS:
        value = values.get(name)
        if name == "include_confidential":
            if isinstance(value, bool):
                clean[name] = value
        elif isinstance(value, str):
            clean[name] = value
    return clean


def _clean_slide(values: Mapping[str, object]) -> dict[str, str]:
    clean: dict[str, str] = {}
    for name in SLIDE_FIELDS:
        value = values.get(name)
        if isinstance(value, str):
            clean[name] = value
    return clean


class SessionStore:
    """Case and slide metadata remembered from the previous run."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.case: dict[str, str | bool] = {}
        self.slides: dict[str, dict[str, str]] = {}
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return
        case = raw.get("case")
        if isinstance(case, dict):
            self.case = _clean_case(case)
        slides = raw.get("slides")
        if isinstance(slides, dict):
            self.slides = {
                key: _clean_slide(values)
                for key, values in slides.items()
                if isinstance(key, str) and isinstance(values, dict)
            }

    def remember(
        self,
        case: Mapping[str, object],
        slides: Sequence[tuple[str, Mapping[str, object]]],
    ) -> None:
        """Save this session, keeping older entries for files not in the queue."""
        self.case = _clean_case(case)
        current = {path_key(path): _clean_slide(values) for path, values in slides}
        merged = {key: values for key, values in self.slides.items() if key not in current}
        merged.update(current)
        self.slides = dict(list(merged.items())[-MAX_REMEMBERED_SLIDES:])
        payload = {
            "version": _FORMAT_VERSION,
            "case": self.case,
            "slides": self.slides,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        os.replace(temporary, self.path)
