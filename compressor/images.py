from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .common import CompressionResult, CompressionSettings, compressed_name, format_bytes

SUPPORTED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def _has_alpha(image: Image.Image) -> bool:
    return image.mode in {"RGBA", "LA"} or (
        image.mode == "P" and "transparency" in image.info
    )


def _choose_format(source_suffix: str, requested: str) -> tuple[str, str]:
    if requested == "auto":
        source_formats = {
            ".jpg": "JPEG",
            ".jpeg": "JPEG",
            ".png": "PNG",
            ".webp": "WEBP",
            ".bmp": "BMP",
            ".tif": "TIFF",
            ".tiff": "TIFF",
        }
        return source_formats[source_suffix], source_suffix

    selected = requested.upper()
    extensions = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
    return selected, extensions[selected]


def _prepare_for_format(image: Image.Image, output_format: str, grayscale: bool) -> Image.Image:
    image = ImageOps.exif_transpose(image)
    if grayscale:
        return image.convert("L")

    if output_format in {"JPEG", "BMP"}:
        if _has_alpha(image):
            rgba = image.convert("RGBA")
            background = Image.new("RGB", rgba.size, "white")
            background.paste(rgba, mask=rgba.getchannel("A"))
            return background
        return image.convert("RGB")

    return image.convert("RGBA" if _has_alpha(image) else "RGB")


def _resize(image: Image.Image, scale: float) -> Image.Image:
    if scale >= 0.999:
        return image.copy()
    size = (
        max(1, round(image.width * scale)),
        max(1, round(image.height * scale)),
    )
    return image.resize(size, Image.Resampling.LANCZOS)


def _encode(image: Image.Image, output_format: str, quality: int) -> bytes:
    output = BytesIO()
    if output_format == "JPEG":
        image.save(
            output,
            format="JPEG",
            quality=quality,
            optimize=True,
            progressive=True,
            subsampling=2,
        )
    elif output_format == "WEBP":
        image.save(output, format="WEBP", quality=quality, method=6)
    elif output_format == "PNG":
        # PNG has no lossy quality setting. Quantization gives target mode a
        # useful size control while retaining transparency where possible.
        colors = max(16, min(256, round(16 + quality / 100 * 240)))
        if image.mode == "RGBA":
            encoded_image = image.quantize(
                colors=colors,
                method=Image.Quantize.FASTOCTREE,
                dither=Image.Dither.FLOYDSTEINBERG,
            )
        else:
            encoded_image = image.quantize(
                colors=colors,
                method=Image.Quantize.MEDIANCUT,
                dither=Image.Dither.FLOYDSTEINBERG,
            )
        encoded_image.save(output, format="PNG", optimize=True, compress_level=9)
    elif output_format == "TIFF":
        if image.mode in {"RGB", "L"}:
            image.save(output, format="TIFF", compression="jpeg", quality=quality)
        else:
            image.save(output, format="TIFF", compression="tiff_adobe_deflate")
    else:
        # BMP is intentionally kept as BMP in automatic mode. Its format has
        # little compression, so reaching small targets may require resizing.
        image.save(output, format="BMP")
    return output.getvalue()


def _quality_search(
    image: Image.Image,
    output_format: str,
    maximum: int,
    minimum_quality: int,
) -> tuple[bytes | None, int]:
    low = minimum_quality
    high = 95
    best: bytes | None = None
    best_quality = minimum_quality

    while low <= high:
        quality = (low + high) // 2
        candidate = _encode(image, output_format, quality)
        if len(candidate) <= maximum:
            best = candidate
            best_quality = quality
            low = quality + 1
        else:
            high = quality - 1

    return best, best_quality


def compress_image(
    source_data: bytes,
    filename: str,
    settings: CompressionSettings,
) -> CompressionResult:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_IMAGE_EXTENSIONS:
        raise ValueError(f"Unsupported image type: {suffix or 'unknown'}")

    try:
        with Image.open(BytesIO(source_data)) as opened:
            opened.load()
            image = opened.copy()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("The image is damaged or cannot be read.") from exc

    output_format, extension = _choose_format(suffix, settings.image_format)
    prepared = _prepare_for_format(image, output_format, settings.grayscale)
    warnings: list[str] = []

    if settings.mode == "quality":
        result = _encode(prepared, output_format, settings.quality)
    elif settings.mode == "smallest":
        scales = [1.0, 0.85, 0.7, 0.55, 0.4]
        candidates = [
            _encode(_resize(prepared, scale), output_format, settings.minimum_quality)
            for scale in scales
        ]
        result = min(candidates, key=len)
    else:
        maximum = settings.target_max_bytes
        if maximum <= 0:
            raise ValueError("The maximum target size must be greater than zero.")

        scales = [1.0]
        if settings.allow_resize:
            scales.extend([0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.25])

        result: bytes | None = None
        selected_scale = 1.0
        selected_quality = settings.minimum_quality
        smallest: bytes | None = None

        for scale in scales:
            resized = _resize(prepared, scale)
            candidate, quality = _quality_search(
                resized,
                output_format,
                maximum,
                settings.minimum_quality,
            )
            lowest = _encode(resized, output_format, settings.minimum_quality)
            if smallest is None or len(lowest) < len(smallest):
                smallest = lowest
            if candidate is not None:
                result = candidate
                selected_scale = scale
                selected_quality = quality
                break

        if result is None:
            result = smallest or _encode(
                prepared, output_format, settings.minimum_quality
            )
            warnings.append(
                f"The requested maximum of {format_bytes(maximum)} could not be "
                f"reached without going below the allowed quality/resolution."
            )
        else:
            if selected_scale < 0.999:
                warnings.append(
                    f"Dimensions were reduced to {round(selected_scale * 100)}% "
                    "to meet the requested size."
                )
            if selected_quality <= settings.minimum_quality + 2:
                warnings.append("The result is near the selected minimum quality.")

        if settings.target_min_bytes and len(result) < settings.target_min_bytes:
            warnings.append(
                "The compressed file is below the requested minimum. It was not "
                "padded with useless data."
            )

    if len(result) >= len(source_data):
        warnings.append(
            "This file was already efficient; the compressed version is not smaller."
        )

    return CompressionResult(
        data=result,
        output_name=compressed_name(filename, extension),
        original_size=len(source_data),
        warnings=warnings,
    )
