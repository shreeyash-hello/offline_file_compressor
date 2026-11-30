from __future__ import annotations

from io import BytesIO

import pypdfium2 as pdfium
from PIL import Image
from pypdf import PdfReader, PdfWriter

from .common import CompressionResult, CompressionSettings, compressed_name, format_bytes


def _open_reader(source_data: bytes, password: str) -> PdfReader:
    reader = PdfReader(BytesIO(source_data))
    if reader.is_encrypted:
        if not password:
            raise ValueError("This PDF is password-protected. Enter its password.")
        if not reader.decrypt(password):
            raise ValueError("The PDF password is incorrect.")
    return reader


def _image_key(image_object: object) -> tuple[int, int] | int:
    reference = getattr(image_object, "indirect_reference", None)
    if reference is None:
        return id(image_object)
    return (getattr(reference, "idnum", 0), getattr(reference, "generation", 0))


def _prepare_pdf_image(image: Image.Image, scale: float, grayscale: bool) -> Image.Image:
    if grayscale:
        prepared = image.convert("L")
    elif image.mode in {"RGBA", "LA"}:
        rgba = image.convert("RGBA")
        prepared = Image.new("RGB", rgba.size, "white")
        prepared.paste(rgba, mask=rgba.getchannel("A"))
    else:
        prepared = image.convert("RGB")

    if scale < 0.999:
        size = (
            max(1, round(prepared.width * scale)),
            max(1, round(prepared.height * scale)),
        )
        prepared = prepared.resize(size, Image.Resampling.LANCZOS)
    return prepared


def _preserve_candidate(
    source_data: bytes,
    password: str,
    quality: int,
    scale: float,
    grayscale: bool,
) -> tuple[bytes, int]:
    reader = _open_reader(source_data, password)
    writer = PdfWriter()
    writer.clone_document_from_reader(reader)
    processed: set[tuple[int, int] | int] = set()
    replaced = 0

    for page in writer.pages:
        try:
            page.compress_content_streams()
        except Exception:
            # Some PDFs use content structures that cannot be rewritten safely.
            pass

        try:
            page_images = list(page.images)
        except Exception:
            page_images = []

        for image_object in page_images:
            key = _image_key(image_object)
            if key in processed:
                continue
            processed.add(key)
            try:
                prepared = _prepare_pdf_image(
                    image_object.image, scale=scale, grayscale=grayscale
                )
                image_object.replace(prepared, quality=quality)
                replaced += 1
            except Exception:
                # Keep unsupported masks and uncommon image encodings unchanged.
                continue

    try:
        writer.compress_identical_objects(
            remove_identicals=True,
            remove_orphans=True,
        )
    except (AttributeError, TypeError):
        pass

    output = BytesIO()
    writer.write(output)
    return output.getvalue(), replaced


def _pdfium_document(source_data: bytes, password: str):
    try:
        return pdfium.PdfDocument(source_data, password=password or None)
    except Exception as exc:
        message = str(exc).lower()
        if "password" in message or "security" in message:
            raise ValueError("The PDF password is missing or incorrect.") from exc
        raise ValueError("The PDF is damaged or cannot be rendered.") from exc


def _raster_candidate(
    source_data: bytes,
    password: str,
    quality: int,
    dpi: int,
    grayscale: bool,
) -> bytes:
    document = _pdfium_document(source_data, password)
    pages: list[Image.Image] = []
    try:
        for index in range(len(document)):
            page = document[index]
            bitmap = page.render(scale=dpi / 72)
            image = bitmap.to_pil().copy()
            image = image.convert("L" if grayscale else "RGB")
            pages.append(image)
            bitmap.close()
            page.close()
    finally:
        document.close()

    if not pages:
        raise ValueError("The PDF has no pages.")

    output = BytesIO()
    first, remaining = pages[0], pages[1:]
    first.save(
        output,
        format="PDF",
        save_all=True,
        append_images=remaining,
        resolution=dpi,
        quality=quality,
        optimize=True,
    )
    for page_image in pages:
        page_image.close()
    return output.getvalue()


def _search_preserving(
    source_data: bytes,
    settings: CompressionSettings,
) -> tuple[bytes, int, float, bool]:
    scales = [1.0]
    if settings.allow_resize:
        scales.extend([0.85, 0.7, 0.55, 0.4])

    smallest: bytes | None = None
    smallest_replaced = 0
    for scale in scales:
        low = settings.minimum_quality
        high = 92
        best: bytes | None = None
        best_quality = settings.minimum_quality
        replaced_for_best = 0

        while low <= high:
            quality = (low + high) // 2
            candidate, replaced = _preserve_candidate(
                source_data,
                settings.password,
                quality,
                scale,
                settings.grayscale,
            )
            if smallest is None or len(candidate) < len(smallest):
                smallest = candidate
                smallest_replaced = replaced
            if len(candidate) <= settings.target_max_bytes:
                best = candidate
                best_quality = quality
                replaced_for_best = replaced
                low = quality + 1
            else:
                high = quality - 1

        if best is not None:
            return best, replaced_for_best, scale, True

    return smallest or source_data, smallest_replaced, scales[-1], False


def _search_rasterized(
    source_data: bytes,
    settings: CompressionSettings,
) -> tuple[bytes, int, int, bool]:
    dpis = [150, 130, 110, 96, 84, 72, 60, 48]
    if not settings.allow_resize:
        dpis = [150]

    smallest: bytes | None = None
    for dpi in dpis:
        low = settings.minimum_quality
        high = 90
        best: bytes | None = None
        best_quality = settings.minimum_quality

        while low <= high:
            quality = (low + high) // 2
            candidate = _raster_candidate(
                source_data,
                settings.password,
                quality,
                dpi,
                settings.grayscale,
            )
            if smallest is None or len(candidate) < len(smallest):
                smallest = candidate
            if len(candidate) <= settings.target_max_bytes:
                best = candidate
                best_quality = quality
                low = quality + 1
            else:
                high = quality - 1

        if best is not None:
            return best, best_quality, dpi, True

    return smallest or source_data, settings.minimum_quality, dpis[-1], False


def compress_pdf(
    source_data: bytes,
    filename: str,
    settings: CompressionSettings,
) -> CompressionResult:
    # Validate encryption and structure before beginning repeated attempts.
    _open_reader(source_data, settings.password)
    warnings: list[str] = []

    if settings.mode == "quality":
        if settings.pdf_mode == "rasterize":
            result = _raster_candidate(
                source_data,
                settings.password,
                settings.quality,
                150,
                settings.grayscale,
            )
            warnings.append(
                "Pages were converted to images. Selectable text, links, forms, "
                "and accessibility data may be lost."
            )
        else:
            result, replaced = _preserve_candidate(
                source_data,
                settings.password,
                settings.quality,
                1.0,
                settings.grayscale,
            )
            if replaced == 0:
                warnings.append("No compressible embedded images were found.")
    elif settings.mode == "smallest":
        result = _raster_candidate(
            source_data,
            settings.password,
            settings.minimum_quality,
            48,
            settings.grayscale,
        )
        warnings.append(
            "Smallest mode converts every page to a low-resolution image. "
            "Selectable text, links, forms, and accessibility data may be lost."
        )
    else:
        if settings.target_max_bytes <= 0:
            raise ValueError("The maximum target size must be greater than zero.")

        if settings.pdf_mode == "rasterize":
            result, quality, dpi, reached = _search_rasterized(source_data, settings)
            warnings.append(
                "Pages were converted to images. Selectable text, links, forms, "
                "and accessibility data may be lost."
            )
            if dpi < 150:
                warnings.append(f"Page resolution was reduced to {dpi} DPI.")
        else:
            result, replaced, scale, reached = _search_preserving(
                source_data, settings
            )
            if scale < 0.999:
                warnings.append(
                    f"Embedded image dimensions were reduced to {round(scale * 100)}%."
                )
            if replaced == 0:
                warnings.append("No compressible embedded images were found.")

            if not reached and settings.pdf_mode == "auto":
                result, quality, dpi, reached = _search_rasterized(
                    source_data, settings
                )
                warnings.append(
                    "The preserving method could not reach the target, so pages "
                    "were converted to images. Selectable text, links, forms, and "
                    "accessibility data may be lost."
                )
                if dpi < 150:
                    warnings.append(f"Page resolution was reduced to {dpi} DPI.")

        if not reached:
            warnings.append(
                f"The requested maximum of {format_bytes(settings.target_max_bytes)} "
                "could not be reached within the allowed quality and resolution."
            )
        if settings.target_min_bytes and len(result) < settings.target_min_bytes:
            warnings.append(
                "The compressed file is below the requested minimum. It was not "
                "padded with useless data."
            )

    if len(result) >= len(source_data):
        warnings.append(
            "This PDF was already efficient; the generated version is not smaller."
        )

    return CompressionResult(
        data=result,
        output_name=compressed_name(filename, ".pdf"),
        original_size=len(source_data),
        warnings=warnings,
    )
