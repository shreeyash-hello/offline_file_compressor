from __future__ import annotations

import atexit
import os
import shutil
import socket
import tempfile
import threading
import time
import uuid
import webbrowser
import zipfile
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.utils import secure_filename

from compressor.common import CompressionSettings, format_bytes
from compressor.images import SUPPORTED_IMAGE_EXTENSIONS, compress_image
from compressor.pdfs import compress_pdf

BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024

TEMP_ROOT = Path(tempfile.mkdtemp(prefix="offline-file-compressor-"))
JOBS: dict[str, dict[str, object]] = {}
JOBS_LOCK = threading.Lock()
JOB_TTL_SECONDS = 2 * 60 * 60


def _remove_temp_root() -> None:
    shutil.rmtree(TEMP_ROOT, ignore_errors=True)


atexit.register(_remove_temp_root)


def _form_bool(name: str, default: bool = False) -> bool:
    value = request.form.get(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def _form_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = request.form.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name.replace('_', ' ').title()} must be a whole number.") from exc
    if not minimum <= value <= maximum:
        raise ValueError(
            f"{name.replace('_', ' ').title()} must be between {minimum} and {maximum}."
        )
    return value


def _settings_from_form() -> CompressionSettings:
    mode = request.form.get("mode", "target")
    if mode not in {"target", "quality", "smallest"}:
        raise ValueError("Unknown compression mode.")

    minimum_kb = _form_int("target_min_kb", 0, 0, 500_000)
    maximum_kb = _form_int("target_max_kb", 500, 1, 500_000)
    if minimum_kb > maximum_kb:
        raise ValueError("The minimum target cannot exceed the maximum target.")

    quality = _form_int("quality", 75, 10, 95)
    minimum_quality = _form_int("minimum_quality", 35, 10, 80)
    image_format = request.form.get("image_format", "auto").lower()
    if image_format not in {"auto", "jpeg", "png", "webp"}:
        raise ValueError("Unknown image output format.")

    pdf_mode = request.form.get("pdf_mode", "preserve").lower()
    if pdf_mode not in {"preserve", "auto", "rasterize"}:
        raise ValueError("Unknown PDF compression method.")

    return CompressionSettings(
        mode=mode,
        target_min_bytes=minimum_kb * 1024,
        target_max_bytes=maximum_kb * 1024,
        quality=quality,
        minimum_quality=minimum_quality,
        allow_resize=_form_bool("allow_resize", True),
        grayscale=_form_bool("grayscale"),
        image_format=image_format,
        pdf_mode=pdf_mode,
        password=request.form.get("password", ""),
    )


def _cleanup_expired_jobs() -> None:
    cutoff = time.time() - JOB_TTL_SECONDS
    with JOBS_LOCK:
        expired = [job_id for job_id, job in JOBS.items() if job["created"] < cutoff]
        for job_id in expired:
            job = JOBS.pop(job_id)
            shutil.rmtree(job["directory"], ignore_errors=True)


def _unique_name(name: str, used: set[str]) -> str:
    path = Path(name)
    candidate = name
    counter = 2
    while candidate.lower() in used:
        candidate = f"{path.stem}-{counter}{path.suffix}"
        counter += 1
    used.add(candidate.lower())
    return candidate


@app.after_request
def _privacy_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.errorhandler(413)
def too_large(_error):
    return jsonify({"error": "The upload is larger than the 500 MB limit."}), 413


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/status")
def status():
    return jsonify(
        {
            "online": True,
            "localOnly": request.host.startswith("127.0.0.1")
            or request.host.startswith("localhost"),
        }
    )


@app.post("/api/compress")
def compress_files():
    _cleanup_expired_jobs()
    try:
        settings = _settings_from_form()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    uploads = [item for item in request.files.getlist("files") if item.filename]
    if not uploads:
        return jsonify({"error": "Select at least one file."}), 400
    if len(uploads) > 50:
        return jsonify({"error": "A maximum of 50 files can be processed at once."}), 400

    job_id = uuid.uuid4().hex
    job_directory = TEMP_ROOT / job_id
    job_directory.mkdir(parents=True)
    results: list[dict[str, object]] = []
    output_paths: list[tuple[Path, str]] = []
    used_names: set[str] = set()

    for upload in uploads:
        original_name = secure_filename(upload.filename) or "file"
        suffix = Path(original_name).suffix.lower()
        source_data = upload.read()

        try:
            if suffix == ".pdf":
                result = compress_pdf(source_data, original_name, settings)
            elif suffix in SUPPORTED_IMAGE_EXTENSIONS:
                result = compress_image(source_data, original_name, settings)
            else:
                raise ValueError(
                    "Unsupported type. Use PDF, JPG, JPEG, PNG, WebP, BMP, or TIFF."
                )

            output_name = _unique_name(result.output_name, used_names)
            output_path = job_directory / f"{uuid.uuid4().hex}-{output_name}"
            output_path.write_bytes(result.data)
            output_paths.append((output_path, output_name))
            results.append(
                {
                    "name": original_name,
                    "outputName": output_name,
                    "originalBytes": result.original_size,
                    "compressedBytes": result.compressed_size,
                    "originalSize": format_bytes(result.original_size),
                    "compressedSize": format_bytes(result.compressed_size),
                    "reduction": result.reduction_percent,
                    "warnings": result.warnings,
                    "success": True,
                }
            )
        except Exception as exc:
            results.append(
                {
                    "name": original_name,
                    "success": False,
                    "error": str(exc) or "Compression failed.",
                }
            )

    if not output_paths:
        shutil.rmtree(job_directory, ignore_errors=True)
        return jsonify({"error": "No files could be compressed.", "results": results}), 400

    if len(output_paths) == 1:
        download_path, download_name = output_paths[0]
    else:
        download_path = job_directory / "compressed-files.zip"
        download_name = "compressed-files.zip"
        with zipfile.ZipFile(download_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path, name in output_paths:
                archive.write(path, arcname=name)

    with JOBS_LOCK:
        JOBS[job_id] = {
            "created": time.time(),
            "directory": job_directory,
            "path": download_path,
            "name": download_name,
        }

    return jsonify(
        {
            "jobId": job_id,
            "downloadUrl": f"/api/download/{job_id}",
            "downloadName": download_name,
            "results": results,
        }
    )


@app.get("/api/download/<job_id>")
def download(job_id: str):
    _cleanup_expired_jobs()
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job:
        return jsonify({"error": "This download expired or does not exist."}), 404
    return send_file(
        job["path"],
        as_attachment=True,
        download_name=job["name"],
        max_age=0,
    )


def _available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        return server.getsockname()[1]


def main() -> None:
    port = int(os.environ.get("COMPRESSOR_PORT", "0")) or _available_port()
    address = f"http://127.0.0.1:{port}"
    print("\nOffline File Compressor")
    print(f"Open {address} if the browser does not open automatically.")
    print("Files stay on this computer. Press Ctrl+C to stop.\n")
    threading.Timer(0.8, lambda: webbrowser.open(address)).start()
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
