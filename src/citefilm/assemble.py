# SPDX-License-Identifier: Apache-2.0
"""Joining the scenes into the finished film, and the side files that go with it.

Picture concat, narration (+ optional music), loudness, chapters, captions file, contact sheet, sources list.
"""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from pathlib import Path

from . import ffmpeg
from .errors import SpecError, ToolError
from .spec import Spec
from .timing import clock

__all__ = [
    "AUDIO_FORMATS",
    "LOUDNESS",
    "chapters_ffmeta",
    "chapters_text",
    "check_film",
    "concat",
    "contact_sheet",
    "music_file",
    "mux",
    "sources_md",
]

LOUDNESS = "loudnorm=I=-14:TP=-1.5:LRA=11"
"""Streaming-site loudness target (-14 LUFS)."""
AUDIO_FORMATS = {".mp3": "mp3", ".wav": "wav", ".m4a": "mov", ".aac": "aac", ".flac": "flac", ".ogg": "ogg"}
Chapter = tuple[float, str]


def concat(parts: Sequence[Path], out: Path) -> Path:
    """Join scene videos into one silent video (streams are copied; re-encoded only if that fails)."""
    listing = out.with_suffix(".txt")
    quoted = (str(p.resolve()).replace("'", "'\\''") for p in parts)  # the concat format's own quoting
    listing.write_text("".join(f"file '{q}'\n" for q in quoted), encoding="utf-8")
    try:
        ffmpeg.run("-f", "concat", "-safe", "0", "-i", str(listing), "-an", "-c", "copy", str(out))
    except ToolError:
        ffmpeg.run(
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(listing),
            "-an",
            "-c:v",
            "libx264",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            str(out),
        )
    listing.unlink(missing_ok=True)
    return out


def _escape(s: str) -> str:
    return "".join("\\" + c if c in "=;#\\\n" else c for c in s)


def chapters_ffmeta(chapters: Sequence[Chapter], total: float, title: str) -> str:
    """Return FFMETADATA1 text: the film title and one ``[CHAPTER]`` per (start, title)."""
    out = [";FFMETADATA1", f"title={_escape(title)}"]
    for i, (t0, name) in enumerate(chapters):
        t1 = chapters[i + 1][0] if i + 1 < len(chapters) else total
        out += [
            "[CHAPTER]",
            "TIMEBASE=1/1000",
            f"START={round(t0 * 1000)}",
            f"END={round(t1 * 1000)}",
            f"title={_escape(name)}",
        ]
    return "\n".join(out) + "\n"


def chapters_text(chapters: Sequence[Chapter]) -> str:
    """Return the chapter list for a video description: ``0:00 Title`` per line."""
    return "".join(f"{clock(t)} {name}\n" for t, name in chapters)


def music_file(name: str, spec_path: Path | None) -> Path:
    """Return the spec's music file, which must be an audio file inside the spec's own folder.

    Specs may come from other people, so they may not point anywhere else on the computer.

    Raises:
        SpecError: The file is outside the spec's folder, not a supported format, or missing.
    """
    base = (spec_path.parent if spec_path else Path.cwd()).resolve()
    path = (base / name).resolve()
    if not path.is_relative_to(base):
        raise SpecError(
            f"music.file {name!r} is outside the spec's folder ({base})", hint="copy the music file next to the spec"
        )
    if path.suffix.lower() not in AUDIO_FORMATS:
        raise SpecError(
            f"music.file {name!r}: not a supported audio file", hint=f"use one of {', '.join(sorted(AUDIO_FORMATS))}"
        )
    if not path.is_file():
        raise SpecError(f"music file not found: {path}")
    return path


def mux(
    video: Path, narration: Path, out: Path, meta: Path, *, music: Path | None = None, music_db: float = -22.0
) -> Path:
    """Combine picture + narration (+ music under it) into the finished MP4 with loudness, chapters and title."""
    args = ["-i", str(video), "-i", str(narration)]
    if music is not None:
        args += [
            "-protocol_whitelist",
            "file",
            "-f",
            AUDIO_FORMATS[music.suffix.lower()],
            "-stream_loop",
            "-1",
            "-i",
            str(music),
        ]
        mix = (
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo[v];"
            f"[2:a]aresample=48000,aformat=channel_layouts=stereo,volume={music_db}dB[m];"
            f"[v][m]amix=inputs=2:duration=first:normalize=0,{LOUDNESS}[a]"
        )
    else:
        mix = f"[1:a]aresample=48000,aformat=channel_layouts=stereo,{LOUDNESS}[a]"
    meta_idx = "3" if music is not None else "2"
    args += [
        "-f",
        "ffmetadata",
        "-i",
        str(meta),
        "-filter_complex",
        mix,
        "-map",
        "0:v",
        "-map",
        "[a]",
        "-map_metadata",
        meta_idx,
        "-map_chapters",
        meta_idx,
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-shortest",
        "-movflags",
        "+faststart",
        str(out),
    ]
    ffmpeg.run(*args)
    return out


def contact_sheet(film: Path, times: Sequence[float], out: Path, *, cols: int = 4, width: int = 480) -> Path:
    """Tile one frame per time (scene middles) into a JPEG, for a quick look at every scene."""
    frames = out.parent / (out.stem + "-frames")
    shutil.rmtree(frames, ignore_errors=True)
    frames.mkdir(parents=True)
    for i, t in enumerate(times):
        ffmpeg.run(
            "-ss",
            f"{t:.3f}",
            "-i",
            str(film),
            "-frames:v",
            "1",
            "-vf",
            f"scale={width}:-2",
            str(frames / f"{i:03d}.png"),
        )
    rows = (len(times) + cols - 1) // cols
    ffmpeg.run(
        "-framerate",
        "1",
        "-i",
        str(frames / "%03d.png"),
        "-vf",
        f"tile={cols}x{rows}:padding=6:color=black",
        "-frames:v",
        "1",
        "-q:v",
        "3",
        str(out),
    )
    shutil.rmtree(frames, ignore_errors=True)
    return out


def sources_md(spec: Spec) -> str:
    """Return ``sources.md``: every source with the facts and quotes taken from it."""
    out = [f"# Sources: {spec.title}", ""]
    for s in spec.sources:
        extra = ", ".join(x for x in (s.publisher, s.date) if x)
        out.append(f"- **{s.title}**{f' ({extra})' if extra else ''}. {s.url}")
        for f in spec.facts:
            if f.source == s.id:
                page = f", p. {f.page}" if f.page is not None else ""
                quote = f' "{f.quote}"' if f.quote else ""
                out.append(f"  - {f.claim}{quote}{page}")
    out.append("")
    return "\n".join(out)


def check_film(film: Path, total: float, fps: int) -> list[str]:
    """Return problems with the finished file: no audio, or the wrong length."""
    info = ffmpeg.probe(film)
    problems: list[str] = []
    if not info.has_audio:
        problems.append("no audio stream")
    if abs(info.duration - total) > max(0.2, 3.0 / fps):
        problems.append(f"length {info.duration:.2f}s, expected {total:.2f}s")
    return problems
