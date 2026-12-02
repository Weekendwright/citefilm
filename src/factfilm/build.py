# SPDX-License-Identifier: Apache-2.0
"""spec.yaml → a finished film.

Narration → word clocks → scene timeline → captions → scene renders (parallel, cached) → one MP4 with chapters,
plus side files. The output paths are stable (see :class:`Outputs`)::

    out/<slug>/<slug>.mp4      the film
    out/<slug>/captions.srt    the captions as a file (for players and upload sites)
    out/<slug>/chapters.txt    "0:00 Title" lines for a video description
    out/<slug>/sources.md      every source with the facts and quotes used
    out/<slug>/script.md       the narration, scene by scene
    out/<slug>/contact.jpg     one frame of every scene, taken after its last reveal
    out/<slug>/build.json      timings, render speeds, caption-sync numbers
    out/<slug>/scenes/         scene videos (only with ``only=``)

The timing is planned by the pure functions in :mod:`factfilm.plan`; :func:`build` does the I/O through three
swappable backends (:mod:`factfilm.backends`).
"""

from __future__ import annotations

import logging
import shutil
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import assemble, factcheck
from .backends import Aligner, Narrator, RenderSettings, SceneJob, SceneRenderer, SceneResult, VoicedLine
from .cache import write_json
from .captions import srt
from .config import Settings, load_settings
from .errors import DependencyError, FactCheckError, SpecError, ToolError
from .jsontypes import JSONObject
from .markup import tts_text
from .narration import WorkerAligner, WorkerNarrator, narration_track
from .plan import Plan, caption_sync, plan, scene_payload, script_md, still_time
from .render import HyperFramesRenderer, use_gpu
from .spec import Spec, load_spec
from .speed import RenderPreset, WordsMode, check_mode, render_preset
from .timing import WordTime, length_problem

__all__ = ["BuildReport", "Outputs", "build"]

log = logging.getLogger(__name__)
Chapter = tuple[float, str]


# ── outputs and report ───────────────────────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Outputs:
    """The stable output paths of a build."""

    folder: Path
    film: Path
    captions: Path
    chapters: Path
    sources: Path
    script: Path
    contact: Path
    report: Path
    scenes: Path

    @classmethod
    def for_slug(cls, folder: Path, slug: str) -> Outputs:
        """Return the output paths inside ``folder``."""
        return cls(
            folder,
            folder / f"{slug}.mp4",
            folder / "captions.srt",
            folder / "chapters.txt",
            folder / "sources.md",
            folder / "script.md",
            folder / "contact.jpg",
            folder / "build.json",
            folder / "scenes",
        )


@dataclass
class BuildReport:
    """What a build did; written to ``build.json`` and printed by ``build --json``."""

    title: str
    slug: str
    speed: str
    size: tuple[int, int]
    fps: int
    duration_s: float
    word_clock: str
    voice_s: float
    render_s: float
    scenes: list[JSONObject] = field(default_factory=list)
    outputs: dict[str, str] = field(default_factory=dict)
    captions: JSONObject = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    total_s: float = 0.0

    def to_json(self) -> JSONObject:
        """Return the report as JSON data."""
        data: JSONObject = asdict(self)
        data["size"] = list(self.size)
        return data


def _even(x: float) -> int:
    return max(2, round(x / 2.0) * 2)


def _hear(
    aligner: Aligner | None, voiced: Sequence[VoicedLine], mode: WordsMode
) -> tuple[list[list[WordTime]] | None, str]:
    if mode == "off" or aligner is None:
        return None, "voice model only"
    try:
        return aligner.hear([v.wav for v in voiced]), "voice model + recogniser"
    except (ToolError, DependencyError) as e:
        if mode == "required":
            raise
        note = f"voice model only ({str(e).splitlines()[0][:120]})"
        log.warning("word clock skipped: %s", note)
        return None, note


def _jobs(
    spec: Spec,
    p: Plan,
    *,
    only: set[str] | None,
    size: tuple[int, int],
    preset: RenderPreset,
    settings: Settings,
    work: Path,
) -> list[SceneJob]:
    jobs: list[SceneJob] = []
    for i, sc in enumerate(spec.scenes):
        if only and sc.id not in only:
            continue
        rs = RenderSettings(crf=preset.crf, quality=preset.quality, gpu=use_gpu(settings, sc.visual.type))
        jobs.append(
            SceneJob(
                id=sc.id,
                type=sc.visual.type,
                payload=scene_payload(spec, i, p),
                duration=p.slots[i].duration,
                width=size[0],
                height=size[1],
                fps=spec.video.fps,
                out=work / "scenes" / f"{i:02d}-{sc.id}.mp4",
                settings=rs,
            )
        )
    return jobs


def _film(spec: Spec, p: Plan, *, jobs: Sequence[SceneJob], narration: Path, out: Outputs, work: Path) -> list[str]:
    picture = assemble.concat([j.out for j in jobs], work / "picture.mp4")
    meta = work / "chapters.ffmeta"
    meta.write_text(assemble.chapters_ffmeta(p.chapters, p.total, spec.title), encoding="utf-8")
    music = assemble.music_file(spec.music.file, spec.path) if spec.music else None
    assemble.mux(picture, narration, out.film, meta, music=music, music_db=spec.music.level_db if spec.music else -22.0)
    out.captions.write_text(srt(p.captions), encoding="utf-8")
    out.chapters.write_text(assemble.chapters_text(p.chapters), encoding="utf-8")
    out.sources.write_text(assemble.sources_md(spec), encoding="utf-8")
    out.script.write_text(script_md(spec, p), encoding="utf-8")
    assemble.contact_sheet(out.film, [still_time(spec, i, p) for i in range(len(p.slots))], out.contact)
    return assemble.check_film(out.film, p.total, spec.video.fps)


def build(
    spec: Spec | str | Path,
    *,
    out_dir: Path | None = None,
    settings: Settings | None = None,
    speed: str | None = None,
    only: Sequence[str] | None = None,
    words: WordsMode | None = None,
    narrator: Narrator | None = None,
    aligner: Aligner | None = None,
    renderer: SceneRenderer | None = None,
    check: bool = True,
) -> BuildReport:
    """Render a spec into a film.

    Args:
        spec: A validated spec, or the path of a spec file.
        out_dir: Output folder (default ``out/<slug>``).
        settings: Settings (default: :func:`~factfilm.config.load_settings`).
        speed: Speed mode for this build (default: the ``speed`` setting).
        only: Render only these scene ids (no film); the scene videos land in ``<out>/scenes/``.
        words: The second word clock: ``off``, ``auto`` or ``required`` (default: from the speed mode).
        narrator: Speech backend (default: Kokoro in a worker process).
        aligner: Word-clock backend (default: a Whisper recogniser in a worker process).
        renderer: Scene renderer (default: HyperFrames).
        check: Run the fact check first and stop on errors (turn off only for drafts).

    Returns:
        The build report; ``problems`` is empty when the film passed its checks.

    Raises:
        SpecError: The spec is invalid or ``only`` names an unknown scene.
        FactCheckError: The fact check found errors (with ``check=True``).
        DependencyError: A required tool is missing.
        ToolError: A tool failed.
    """
    t_all = time.monotonic()
    spec = spec if isinstance(spec, Spec) else load_spec(spec)
    if check:
        bad = factcheck.errors(factcheck.check(spec))
        if bad:
            raise FactCheckError(
                f"{len(bad)} fact-check error(s): " + "; ".join(f"{i.where}: {i.message}" for i in bad[:4]),
                hint="`factfilm validate` lists them all; fix them, or build a draft with --no-check",
            )
    settings = settings or load_settings()
    mode = check_mode(speed or settings.speed)
    preset = render_preset(mode)
    wanted = set(only) if only else None
    unknown = sorted((wanted or set()) - {s.id for s in spec.scenes})
    if unknown:
        raise SpecError(f"--only names unknown scene(s): {', '.join(unknown)}", hint="use the scene ids of the spec")
    out = Outputs.for_slug((out_dir or Path("out") / spec.slug).resolve(), spec.slug)
    out.folder.mkdir(parents=True, exist_ok=True)
    cache = (settings.cache or out.folder / ".cache").resolve()
    work = cache / "build"
    work.mkdir(parents=True, exist_ok=True)
    size = (_even(spec.video.width * preset.scale), _even(spec.video.height * preset.scale))
    log.info(
        "%s: %d scenes, speed %s, %dx%d @ %d fps, %d render worker(s)",
        spec.title,
        len(spec.scenes),
        mode,
        *size,
        spec.video.fps,
        settings.workers,
    )

    t0 = time.monotonic()
    narrator = narrator or WorkerNarrator(cache, backend=settings.voice_backend, python=settings.voice_python)
    voiced = narrator.speak(
        [tts_text(sc.units) for sc in spec.scenes], voice=spec.voice.name, speed=spec.voice.speed, lang=spec.voice.lang
    )
    t_voice = time.monotonic() - t0

    words_mode: WordsMode = words or ("off" if settings.words_backend == "off" else preset.words_check)
    if aligner is None and words_mode != "off":
        aligner = WorkerAligner(
            cache, backend=settings.words_backend, python=settings.words_python, model=settings.words_model
        )
    heard, word_note = _hear(aligner, voiced, words_mode)

    p = plan(spec, voiced, heard, spec.video.fps)
    length_note = length_problem(p.total, spec.length.min, spec.length.max)
    if length_note:
        log.warning("the film is %s", length_note)
    narration = narration_track(voiced, [s.voice for s in p.slots], p.total, work / "narration.wav")

    jobs = _jobs(spec, p, only=wanted, size=size, preset=preset, settings=settings, work=work)
    t0 = time.monotonic()
    results: list[SceneResult] = (renderer or HyperFramesRenderer(settings, cache)).render(jobs)
    report = BuildReport(
        title=spec.title,
        slug=spec.slug,
        speed=mode,
        size=size,
        fps=spec.video.fps,
        duration_s=round(p.total, 2),
        word_clock=word_note,
        voice_s=round(t_voice, 1),
        render_s=round(time.monotonic() - t0, 1),
        scenes=[
            {"type": j.type, "duration_s": round(j.duration, 3), **asdict(r)}
            for j, r in zip(jobs, results, strict=True)
        ],
    )
    if wanted:
        out.scenes.mkdir(exist_ok=True)
        for j in jobs:
            shutil.copy2(j.out, out.scenes / j.out.name)
        report.outputs = {"scenes": str(out.scenes), "report": str(out.report)}
    else:
        report.problems = _film(spec, p, jobs=jobs, narration=narration, out=out, work=work) + (
            [length_note] if length_note else []
        )
        report.captions = {"lines": len(p.captions), "words": len(p.words), **caption_sync(spec, heard, p)}
        report.outputs = {k: str(v) for k, v in asdict(out).items() if k not in ("folder", "scenes")}
    report.total_s = round(time.monotonic() - t_all, 1)
    write_json(out.report, report.to_json())
    log.info("done: %s (%.1fs film, built in %.0fs)", out.folder, p.total, report.total_s)
    return report
