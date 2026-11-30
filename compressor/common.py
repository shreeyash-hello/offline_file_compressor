from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class CompressionSettings:
    mode: str = "target"
    target_min_bytes: int = 0
    target_max_bytes: int = 500 * 1024
    quality: int = 75
    minimum_quality: int = 35
    allow_resize: bool = True
    grayscale: bool = False
    image_format: str = "auto"
    pdf_mode: str = "preserve"
    password: str = ""


@dataclass
class CompressionResult:
    data: bytes
    output_name: str
    original_size: int
    warnings: list[str] = field(default_factory=list)

    @property
    def compressed_size(self) -> int:
        return len(self.data)

    @property
    def reduction_percent(self) -> float:
        if not self.original_size:
            return 0.0
        return round((1 - self.compressed_size / self.original_size) * 100, 1)


def compressed_name(filename: str, extension: str | None = None) -> str:
    source = Path(filename)
    suffix = extension or source.suffix
    if suffix and not suffix.startswith("."):
        suffix = f".{suffix}"
    return f"{source.stem}-compressed{suffix.lower()}"


def format_bytes(value: int) -> str:
    if value < 1024:
        return f"{value} B"
    if value < 1024 * 1024:
        return f"{value / 1024:.1f} KB"
    return f"{value / (1024 * 1024):.2f} MB"
