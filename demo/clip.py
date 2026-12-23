"""A short clip of a recorded call, with the words on the picture: most people see it without sound first.

    python demo/clip.py draw RECORDINGS flat            # on the Mac: one picture per line, with Chrome
    tools/remote.sh python demo/clip.py join            # on the server: pictures and sound to /out/clip.mp4

Which parts are shown stands in demo/calls/<call>.json under "clip". Between two parts the clip says that something
was left out.
"""

from __future__ import annotations

import argparse
import html
import json
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from demo.build import HERE, SCENARIOS, Said, told
from demo.sound import heard, louder, save

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
WIDTH, HEIGHT, FPS = 1080, 1350, 25
BAR = slice(296, 308)  # rows of the progress bar
INK = (23, 21, 12)
PAUSE = 1.6  # seconds a card stays
PARTS = HERE / "out" / "clip"
_SHORT = 40  # letters
_SIZES = ((40, 84), (110, 66), (190, 54), (10_000, 44))  # letters, pixels


@dataclass(frozen=True)
class Scene:
    start: float
    end: float
    said: Said | None = None
    card: str = ""
    opens: bool = False  # the speaker begins here, so this is where the wait is shown


def size_of(text: str) -> int:
    return next(pixels for letters, pixels in _SIZES if len(text) <= letters)


def scenes(lines: Sequence[Said], parts: Sequence[Sequence[float]], changes: Sequence[float] = ()) -> list[Scene]:
    """What is on the picture when. `changes` are the moments where a new point of a long answer begins."""
    shown: list[Scene] = []
    for number, (begin, end) in enumerate(parts):
        if number:
            card = "After the goodbye" if number == len(parts) - 1 and number > 1 else "A little later"
            shown.append(Scene(shown[-1].end, shown[-1].end, card=card))
        inside = [line for line in lines if begin <= line.at < end]
        edges = [begin, *(line.at for line in inside[1:]), end]
        for line, start, stop in zip(inside, edges, edges[1:], strict=False):
            shown += _pieces(line, start, stop, [moment for moment in changes if start < moment < stop])
    return shown


def _pieces(line: Said, start: float, stop: float, changes: Sequence[float]) -> list[Scene]:
    """A review takes half a minute, so every point gets its own picture."""
    cuts = [start, *changes]
    points = _together(line.html.split("<br>")) if changes else [line.html]
    return [
        Scene(begin, end, replace(line, html=point), opens=begin == start)
        for begin, end, point in zip(cuts, [*cuts[1:], stop], points, strict=False)
    ]


def _together(points: Sequence[str]) -> list[str]:
    """Nobody can read a picture that is gone after a second: a very short point shares one with the next."""
    joined: list[str] = []
    for point in points:
        if joined and len(_plain(joined[-1])) < _SHORT:
            joined[-1] += f"<br>{point}"
        else:
            joined.append(point)
    return joined


def _plain(markup: str) -> str:
    return html.unescape("".join(part.split(">", 1)[-1] for part in markup.split("<")))


def picture(scene: Scene, words: Mapping, before: Said | None) -> str:
    if scene.said is None:
        body, side = f'<p class="card">{html.escape(scene.card)}</p>', "between"
    else:
        said, side = scene.said, scene.said.side
        wait = f"<b>answered after {before.wait:.1f} s</b>" if before and before.wait and side != "caller" else ""
        gloss = f'<p class="gloss">{html.escape(words["english"][said.german])}</p>' if said.german else ""
        body = (
            f'<p class="speaker">{html.escape(said.name)} {wait}</p>'
            f'<p class="words" style="font-size:{size_of(_plain(said.html))}px">{said.html}</p>{gloss}'
        )
    slots = {"side": side, "body": body, "title": words["clip"]["title"], "note": words["clip"]["note"]}
    page = (HERE / "clip.html").read_text(encoding="utf-8")
    for name, value in slots.items():
        page = page.replace(f"{{{name}}}", value)
    return page


def draw(recordings: Path, call: str) -> None:
    words = json.loads((HERE / "calls" / f"{call}.json").read_text(encoding="utf-8"))
    story = json.loads((recordings / f"{call}.json").read_text(encoding="utf-8"))["story"]
    sound, rate = heard(recordings / f"{call}.wav")
    lines = told(story, SCENARIOS[call])
    shown = scenes(lines, words["clip"]["parts"], words["clip"]["changes"])
    PARTS.mkdir(parents=True, exist_ok=True)
    pieces, plan = [], []
    for number, scene in enumerate(shown):
        before = max((line for line in lines if scene.said and line.at < scene.said.at), key=lambda line: line.at, default=None)
        source = PARTS / f"{number:02d}.html"
        source.write_text(picture(scene, words, before if scene.opens else None), encoding="utf-8")
        shot = PARTS / f"{number:02d}.png"
        options = ["--headless=new", "--hide-scrollbars", f"--window-size={WIDTH},{HEIGHT}", f"--screenshot={shot}"]
        subprocess.run([CHROME, *options, source.as_uri()], check=True, capture_output=True, timeout=60)
        piece = sound[int(scene.start * rate) : int(scene.end * rate)] if scene.said else np.zeros(int(PAUSE * rate), np.int16)
        pieces.append(piece)
        plan.append({"picture": shot.name, "seconds": len(piece) / rate})
    save(PARTS / "sound.wav", louder(np.concatenate(pieces)), rate)
    (PARTS / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
    print(len(plan), "pictures,", round(sum(part["seconds"] for part in plan), 1), "seconds")


def join(out: Path) -> None:
    import av

    plan = json.loads((PARTS / "plan.json").read_text(encoding="utf-8"))
    sound, rate = heard(PARTS / "sound.wav")
    total = sum(part["seconds"] for part in plan)
    with av.open(str(out), "w", options={"movflags": "faststart"}) as film:
        video = film.add_stream("libx264", rate=FPS, options={"crf": "20", "preset": "medium", "tune": "stillimage"})
        video.width, video.height, video.pix_fmt = WIDTH, HEIGHT, "yuv420p"
        audio = film.add_stream("aac", rate=48000, layout="mono", bit_rate=128_000)
        shown, until = 0, 0.0
        for part in plan:
            with av.open(str(PARTS / part["picture"])) as file:
                still = next(file.decode(video=0)).to_ndarray(format="rgb24")[:HEIGHT, :WIDTH].copy()
            until += part["seconds"]
            while shown / FPS < until:
                still[BAR, : int(WIDTH * shown / FPS / total)] = INK
                film.mux(video.encode(av.VideoFrame.from_ndarray(still, format="rgb24")))
                shown += 1
        film.mux(video.encode())
        resampler = av.AudioResampler(format="fltp", layout="mono", rate=48000)
        for at in range(0, len(sound), rate):
            block = av.AudioFrame.from_ndarray(sound[None, at : at + rate].copy(), format="s16", layout="mono")
            block.sample_rate, block.pts = rate, at
            for frame in resampler.resample(block):
                film.mux(audio.encode(frame))
        film.mux(audio.encode())
    print(out, f"{out.stat().st_size / 1e6:.1f} MB, {total:.1f} s")


def main() -> None:
    parser = argparse.ArgumentParser()
    steps = parser.add_subparsers(dest="step", required=True)
    drawing = steps.add_parser("draw")
    drawing.add_argument("recordings", type=Path)
    drawing.add_argument("call", choices=SCENARIOS)
    steps.add_parser("join").add_argument("--out", type=Path, default=Path("/out/clip.mp4"))
    args = parser.parse_args()
    if args.step == "draw":
        draw(args.recordings, args.call)
    else:
        join(args.out)


if __name__ == "__main__":
    main()
