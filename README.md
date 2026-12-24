# Metadata Studio (local, v1.1)

A private web app to inspect and remove supported editable metadata in **JPEG, PNG, WebP, MP4 and MOV**. No accounts, subscriptions, internet calls or external uploads. Use it on files you own or are authorized to edit.

## Start on Windows
1. Extract the ZIP (do not open inside a compressed folder).
2. Double-click `Start-Windows.bat`. Requires Python 3.10+ installed; no pip packages are required.
3. If the browser does not open, visit http://127.0.0.1:8766/ in Chrome or Edge.
4. Drop files, inspect tags, and click **Clean & download** on an eligible file. Original stays untouched.
5. Close the terminal window when finished. Mac/Linux: run `./start.sh` or `python3 app.py`.

Optional video support requires FFmpeg and ffprobe to be installed and available on PATH. Obtain FFmpeg from https://ffmpeg.org/download.html. The status in the app tells you whether video support is available. No installation or purchase is necessary for supported images.

## Verification
The app re-inspects the cleaned output before downloading and shows the detected before/after groups and remaining metadata.

## What is removed
Supported JPEG EXIF, XMP, APP metadata and comments; PNG text (including common AI prompt/workflow fields), EXIF, timestamps; WebP EXIF/XMP; MP4/MOV descriptive container and stream metadata using FFmpeg packet stream copy. JPEG/PNG/WebP encoded image data is not recompressed; ICC profile/rendering chunks retained, EXIF orientation reduced to the minimum where needed. Video may have different container structures, file size, technical tags and stream arrangement after remux; no guarantee of exact byte identity. Video data/subtitle codecs that cannot be muxed will fail without modifying the original.

## Limits and safety
- Recognizable signed Content Credentials / C2PA or special multipicture media are flagged and not altered. Detection is heuristic, not comprehensive. Never treat absence of a detected marker as proof of authenticity or human authorship.
- Descriptive metadata is only one input to platform classifiers. This app does not change an existing social-media post, remove an invisible watermark, guarantee removal of an AI label, or determine whether an image was AI-generated. Follow applicable disclosure rules.
- 30 files per queue, 256 MiB each. Unknown formats (HEIC/AVIF, TIFF, GIF, RAW) are unsupported. Unknown metadata, proprietary chunks and technical metadata may remain. Use a separate copy and independently check if precise forensic cleaning is necessary.
- Files are handled locally in browser and memory; video processing uses a temporary folder automatically deleted on completion. The localhost server is bound to 127.0.0.1, uses an ephemeral per-launch request token and does not persist media. Don't expose it to other hosts.
- Tests: `python -m unittest discover -s tests -v`. Test suite uses synthetic fixtures; optional FFmpeg/Pillow checks are skipped if not installed.

## License
Copyright © 2026 RitualWorks. All rights reserved. No affiliation with any social-media service.
