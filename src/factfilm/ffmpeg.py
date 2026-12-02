# SPDX-License-Identifier: Apache-2.0
"""Small FFmpeg / ffprobe wrappers. Arguments are always lists; nothing runs through a shell."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import DependencyError, ToolError

__all__ = ["MediaInfo", "find", "probe", "run"]

INSTALL_HINT = "install FFmpeg (macOS: brew install ffmpeg; Debian/Ubuntu: sudo apt install ffmpeg)"


def find(name: str = "ffmpeg") -> str:
    """Return the path of ``ffmpeg`` or ``ffprobe``.

    Raises:
        DependencyError: It is not on PATH.
    """
    path = shutil.which(name)
    if not path:
        raise DependencyError(f"{name} not found", hint=INSTALL_HINT)
    return path


def run(*args: str, timeout: float = 1800) -> None:
    """Run ffmpeg with ``args`` (overwriting outputs, errors only).

    Raises:
        ToolError: ffmpeg failed or took longer than ``timeout`` seconds.
    """
    try:
        p = subprocess.run(
            [find(), "-y", "-hide_banner", "-loglevel", "error", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise ToolError(f"ffmpeg took longer than {timeout:.0f} s ({' '.join(args[:6])} ...)") from None
    if p.returncode != 0:
        raise ToolError(f"ffmpeg failed ({' '.join(args[:6])} ...): {p.stderr[-800:].strip()}")


@dataclass(frozen=True)
class MediaInfo:
    """What ffprobe reports about a media file."""

    duration: float
    width: int | None
    height: int | None
    fps: str | None
    has_audio: bool


def probe(path: Path) -> MediaInfo:
    """Return the duration, picture size, frame rate and audio presence of a file.

    Raises:
        ToolError: ffprobe cannot read the file.
    """
    cmd = [
        find("ffprobe"),
        "-v",
        "error",
        "-show_entries",
        "stream=codec_type,width,height,r_frame_rate:format=duration",
        "-of",
        "json",
        str(path),
    ]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    except subprocess.TimeoutExpired:
        raise ToolError(f"ffprobe took longer than 60 s on {path}") from None
    if p.returncode != 0:
        raise ToolError(f"ffprobe cannot read {path}: {p.stderr.strip()[-300:]}")
    try:
        data: dict[str, Any] = json.loads(p.stdout or "{}")
    except ValueError:
        raise ToolError(f"ffprobe gave unreadable output for {path}") from None
    streams: list[dict[str, Any]] = data.get("streams", [])
    video: dict[str, Any] = next((s for s in streams if s.get("codec_type") == "video"), {})
    return MediaInfo(
        duration=float((data.get("format") or {}).get("duration") or 0.0),
        width=video.get("width"),
        height=video.get("height"),
        fps=video.get("r_frame_rate"),
        has_audio=any(s.get("codec_type") == "audio" for s in streams),
    )
