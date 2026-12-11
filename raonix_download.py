# -*- coding: utf-8 -*-
"""Resumable, checksum-verified model download for Raonix.

Used by the installed desktop builds so a fresh user can fetch the GGUF without
opening a terminal. The download resumes from a ``.part`` file and verifies the
SHA-256 before renaming it into place.
"""

from __future__ import annotations

import hashlib
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

BASE_URL = "https://huggingface.co/KRAFTON/Raon-1-mini-gguf/resolve/main"

AVAILABLE_MODELS: dict[str, tuple[str, str, str]] = {
    "raon-1-mini-IQ4_XS.gguf": (
        "IQ4_XS · 16.2 GB · recommended",
        "15d2fca1851f66296d29f2d0db39d9a09762c78a76209cd28c4f4e9ce29e38ff",
        "~16.2 GB",
    ),
    "raon-1-mini-Q4_K_M.gguf": (
        "Q4_K_M · larger, a little better",
        "38e9910ce20dc2a48b88f017b2348d76a093775550f267ef60f12a8e56e704c8",
        "~17.4 GB",
    ),
    "raon-1-mini-Q5_K_M.gguf": (
        "Q5_K_M · high quality",
        "10ac74c67308b95ca780e29582f8ee27b172878ea00c93f89dbe6d101fe4286a",
        "~20.3 GB",
    ),
    "raon-1-mini-Q8_0.gguf": (
        "Q8_0 · near-lossless, heavy",
        "8314a4282661ba312bb710048b90cf0121477e673c177a95e92de5b83f08c2d4",
        "~31.5 GB",
    ),
}

DEFAULT_MODEL = "raon-1-mini-IQ4_XS.gguf"


def expected_size_bytes(filename: str) -> int | None:
    """Parse the human size ("~16.2 GB") from the catalogue, for disk checks."""
    import re

    entry = AVAILABLE_MODELS.get(filename)
    if not entry:
        return None
    match = re.search(r"([\d.]+)\s*(GB|MB)", entry[2])
    if not match:
        return None
    value = float(match.group(1))
    return int(value * (1e9 if match.group(2) == "GB" else 1e6))


def download_model(
    destination: Path,
    filename: str = DEFAULT_MODEL,
    progress: Callable[[int, int | None, str], None] | None = None,
    stop_requested=None,
) -> Path:
    if filename not in AVAILABLE_MODELS:
        raise ValueError(f"Unknown model: {filename}")
    _, expected, _ = AVAILABLE_MODELS[filename]
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / filename
    part = destination / (filename + ".part")

    if target.is_file() and target.stat().st_size > 0:
        if not expected or _sha256(target) == expected:
            if progress:
                progress(target.stat().st_size, target.stat().st_size, "already downloaded")
            return target

    have = part.stat().st_size if part.is_file() else 0
    headers = {"User-Agent": "Raonix/1.1"}
    if have:
        headers["Range"] = f"bytes={have}-"
    token = os.environ.get("HF_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = f"{BASE_URL}/{filename}?download=true"
    request = urllib.request.Request(url, headers=headers)
    try:
        response = urllib.request.urlopen(request, timeout=60)
    except urllib.error.HTTPError as exc:
        if exc.code == 416 and part.is_file():
            response = None
        else:
            raise
    if response is not None:
        total = None
        length = response.headers.get("Content-Length")
        if length and length.isdigit():
            total = have + int(length)
        mode = "ab" if have and response.status == 206 else "wb"
        if mode == "wb":
            have = 0
        with part.open(mode) as handle, response:
            done = have
            last = 0
            while True:
                if stop_requested is not None and stop_requested.is_set():
                    raise InterruptedError("Download cancelled")
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                handle.write(chunk)
                done += len(chunk)
                if progress and done - last > 8 * 1024 * 1024:
                    last = done
                    progress(done, total, f"{done / 1e9:.2f} GB")
        if progress:
            progress(done, total, "verifying")

    if expected:
        actual = _sha256(part)
        if actual != expected:
            # Keep the partial file: deleting 16 GB of progress on one
            # mismatch is hostile. A retry resumes/verifies from here.
            raise ValueError(
                f"Checksum mismatch for {filename}. Expected {expected}, got {actual}. "
                f"The partial download was kept at {part} so you can resume instead of "
                "starting over."
            )
    part.replace(target)
    if progress:
        progress(target.stat().st_size, target.stat().st_size, "done")
    return target


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
