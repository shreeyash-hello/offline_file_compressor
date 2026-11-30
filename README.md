# Offline File Compressor

A free, private PDF and image compressor that runs entirely on your computer. Start it from a terminal and it automatically opens a browser interface. Files are processed locally and are never uploaded to an external server.

## Features

- Compress PDF, JPG, JPEG, PNG, WebP, BMP and TIFF files
- Request a target range such as 20–500 KB
- Compress by quality or prioritize the smallest result
- Process multiple files and download them as a ZIP archive
- Preserve the original image format by default
- Preserve PDF text and links when possible
- Use optional strong PDF compression for difficult size targets
- Compress password-protected PDFs by entering the password locally
- Reduce image resolution or convert files to grayscale
- Run on Windows, macOS and Linux from one codebase
- No accounts, advertisements, analytics, paid APIs or cloud processing

## Requirements

- Python 3.10 or newer
- A modern web browser
- Internet access during the first run only, to download the open-source Python dependencies

After the first successful setup, the compressor works without an internet connection.

## Download the project

### Option 1: Download ZIP

1. Open this repository on GitHub.
2. Select **Code**.
3. Select **Download ZIP**.
4. Extract the downloaded ZIP file.
5. Open a terminal inside the extracted `offline-file-compressor` folder.

### Option 2: Clone with Git

Replace `YOUR-USERNAME` with the repository owner's GitHub username:

```bash
git clone https://github.com/YOUR-USERNAME/offline-file-compressor.git
cd offline-file-compressor
```

## Start on Windows

1. Install [Python 3](https://www.python.org/downloads/) if it is not already installed.
2. During Python installation, enable **Add Python to PATH**.
3. Open PowerShell or Command Prompt inside the project folder.
4. Run:

```bat
py start.py
```

You can also run the included launcher:

```bat
run-windows.bat
```

## Start on macOS

1. Open Terminal inside the project folder.
2. Run:

```bash
python3 start.py
```

You can also run:

```bash
sh run-macos-linux.sh
```

## Start on Linux

1. Ensure Python 3 and the Python `venv` module are installed.
2. Open a terminal inside the project folder.
3. Run:

```bash
python3 start.py
```

You can also run:

```bash
sh run-macos-linux.sh
```

## What happens on the first run?

`start.py` automatically:

1. Creates an isolated Python environment in `.venv`.
2. Downloads the dependencies listed in `requirements.txt`.
3. Starts the compressor on a private local address.
4. Opens the interface in your default browser.

Later runs reuse `.venv`, so dependency installation is not repeated and the application can run offline.

The terminal displays an address similar to:

```text
http://127.0.0.1:54321
```

If the browser does not open automatically, copy that address into your browser.

## How to use

1. Choose or drag one or more supported files into the page.
2. Select a compression mode.
3. Enter the target size or quality settings.
4. Choose the image output and PDF method.
5. Select **Compress files**.
6. Review the original and compressed sizes.
7. Select **Download** to save the result.

The original file is never overwritten.

## Compression modes

### Target size

Enter a minimum and maximum size in KB. The tool searches for the highest practical quality under the maximum.

The maximum cannot be guaranteed for every file. A document may have a minimum structural size, and an extremely small target may require unreadable quality. The application reports when it cannot reach the requested maximum.

The minimum does not cause padding. If a valid result is smaller than the requested minimum, the tool keeps the smaller file instead of adding useless bytes.

### Quality

Uses the selected quality level. This is useful when visual consistency matters more than a specific file size.

### Smallest

Prioritizes minimum size and may substantially reduce quality and resolution. For PDFs, this mode converts pages to images.

## PDF compression methods

### Preserve text and links

Recompresses embedded images and optimizes the PDF while retaining its document structure when possible. Use this for digitally generated PDFs, searchable documents and documents containing links.

### Auto

Attempts structure-preserving compression first. If that cannot reach the target, it converts pages to compressed images.

### Strong

Always converts PDF pages to images. This can make scanned documents much smaller, but it may remove:

- selectable and searchable text,
- links and bookmarks,
- forms and annotations,
- digital signatures,
- accessibility information.

Always retain the original copy of signed, archival or important documents.

## Image output formats

The default **Same as input** option preserves the uploaded format and extension:

- PNG remains PNG
- JPG remains JPG
- JPEG remains JPEG
- WebP remains WebP
- BMP remains BMP
- TIF remains TIF
- TIFF remains TIFF

Select JPEG, WebP or PNG explicitly only when you want to convert the image. BMP and some lossless formats may require substantial resolution reduction to meet a very small target.

## Privacy and offline operation

- The application listens only on `127.0.0.1`, which means the current computer.
- The browser sends files to the Python process on the same computer.
- The interface contains no external scripts, fonts, trackers or analytics.
- Files are processed in the operating system's temporary directory.
- Temporary files are removed when the program stops.
- Completed jobs expire automatically after two hours.
- Other devices on the local network cannot access the application.

A browser developer tool may show a POST request to `/api/compress`. This request goes to `127.0.0.1` on the same computer and does not use the internet.

## Stop the application

Return to the terminal and press:

```text
Ctrl+C
```

Closing only the browser tab does not stop the local Python process.

## About the Flask development-server warning

Flask may display:

```text
WARNING: This is a development server. Do not use it in a production deployment.
```

This is expected for this local application. The compressor is not a public website and is restricted to `127.0.0.1`. Do not change the host to `0.0.0.0` unless you understand the security implications.

## Troubleshooting

### `Python was not found` or `py is not recognized`

Install Python from [python.org](https://www.python.org/downloads/). On Windows, enable **Add Python to PATH** during installation. Close and reopen the terminal after installing Python.

### Dependency installation failed

Confirm that the computer has internet access during the first run, then run `start.py` again.

### The browser did not open

Copy the `http://127.0.0.1:...` address shown in the terminal and paste it into a browser.

### A PDF became non-searchable

Use **Preserve text and links** instead of **Auto**, **Strong**, or **Smallest**.

### The result is larger than the original

The source may already be optimized, or the chosen format may be inefficient for the content. Try a lower quality, allow resolution reduction, or explicitly choose JPEG or WebP when format conversion is acceptable.

### The requested size could not be reached

Enable resolution reduction, lower the minimum acceptable quality, use grayscale, or select a stronger PDF method. Very small targets are not possible for every file.

## Project structure

```text
offline-file-compressor/
├── app.py                    # Local Flask application and API
├── start.py                  # One-command environment setup and launcher
├── requirements.txt          # Python dependencies
├── run-windows.bat           # Windows launcher
├── run-macos-linux.sh        # macOS and Linux launcher
├── compressor/
│   ├── __init__.py
│   ├── common.py             # Shared settings and result types
│   ├── images.py             # Image compression
│   └── pdfs.py               # PDF compression
├── templates/
│   └── index.html            # Browser interface
├── static/
│   ├── app.js                # Interface behavior
│   └── styles.css            # Interface styling
├── .gitignore
├── LICENSE
└── README.md
```

Do not commit `.venv`, `__pycache__`, `.pyc` files or generated compressed files. The included `.gitignore` excludes the Python environment and cache files.

## Open-source dependencies

- [Flask](https://flask.palletsprojects.com/) — BSD-3-Clause
- [Pillow](https://python-pillow.github.io/) — HPND
- [pypdf](https://pypdf.readthedocs.io/) — BSD-3-Clause
- [pypdfium2](https://pypdfium2.readthedocs.io/) — BSD-3-Clause and Apache-2.0 components

Review dependency notices before redistributing bundled binaries.

## License

This project is available under the [MIT License](LICENSE).
