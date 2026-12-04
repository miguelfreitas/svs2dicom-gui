"""Slide inspection and preview images via tiffslide."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image
from tiffslide import TiffSlide

PREVIEW_SIZE = (1400, 1400)


class SlideError(RuntimeError):
    pass


@dataclass
class SlideInfo:
    path: str
    width: int
    height: int
    level_count: int
    level_dimensions: tuple[tuple[int, int], ...]
    mpp_x: float | None
    mpp_y: float | None
    objective_power: float | None
    vendor: str | None
    label: Image.Image | None
    macro: Image.Image | None
    thumbnail: Image.Image | None

    @property
    def summary(self) -> str:
        parts = [f"{self.width} x {self.height} px", f"{self.level_count} level(s)"]
        if self.mpp_x:
            parts.append(f"{self.mpp_x:.3f} um/px")
        if self.objective_power:
            parts.append(f"{self.objective_power:g}x")
        if self.vendor:
            parts.append(self.vendor)
        parts.append("label" if self.label else "no label")
        parts.append("macro" if self.macro else "no macro")
        return ", ".join(parts)


def _number(properties: dict[str, str], key: str) -> float | None:
    for candidate in (f"tiffslide.{key}", f"openslide.{key}"):
        value = properties.get(candidate)
        if value:
            try:
                return float(value)
            except ValueError:
                return None
    return None


def _copy(image: Image.Image | None, max_size: tuple[int, int]) -> Image.Image | None:
    if image is None:
        return None
    copied = image.convert("RGB")
    copied.thumbnail(max_size)
    return copied


def read_slide(path: str | Path) -> SlideInfo:
    path = Path(path)
    try:
        with TiffSlide(str(path)) as slide:
            properties = dict(slide.properties)
            associated = slide.associated_images
            label = _copy(associated.get("label"), PREVIEW_SIZE)
            macro = _copy(associated.get("macro"), PREVIEW_SIZE)
            thumbnail = slide.get_thumbnail(PREVIEW_SIZE).convert("RGB")
            return SlideInfo(
                path=str(path),
                width=slide.dimensions[0],
                height=slide.dimensions[1],
                level_count=slide.level_count,
                level_dimensions=tuple(slide.level_dimensions),
                mpp_x=_number(properties, "mpp-x"),
                mpp_y=_number(properties, "mpp-y"),
                objective_power=_number(properties, "objective-power"),
                vendor=properties.get("tiffslide.vendor")
                or properties.get("openslide.vendor"),
                label=label,
                macro=macro,
                thumbnail=thumbnail,
            )
    except Exception as error:
        raise SlideError(f"Could not read slide: {error}") from error
