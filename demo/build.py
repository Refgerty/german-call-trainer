"""Builds the page "Listen to a call" from a recording made with bench/record.py.

    python demo/build.py RECORDINGS flat            # docs/index.html and docs/flat.m4a, which GitHub Pages serves
    python demo/build.py RECORDINGS flat --single   # everything in one file, demo/out/listen.html, to send it to somebody
    python demo/build.py RECORDINGS english_interview     # docs/interview.html

Needs afconvert, which is part of macOS. The words around the call are in demo/calls/<call>.json, the English under
the German lines too: they belong to one recording and are written by hand.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "src"), str(HERE.parent)]

from anruf_trainer.interview import ANY_JOB_IN_ENGLISH, Interview  # noqa: E402
from anruf_trainer.prompts import ONE_MOMENT  # noqa: E402
from anruf_trainer.scenarios import SCENARIOS, Scenario  # noqa: E402
from anruf_trainer.speech import Splitter  # noqa: E402
from demo.sound import heard, louder, save  # noqa: E402

CALLS: Mapping[str, Scenario | Interview] = {**SCENARIOS, ANY_JOB_IN_ENGLISH.id: ANY_JOB_IN_ENGLISH}
_PAGES = {ANY_JOB_IN_ENGLISH.id: "interview.html"}
_CORRECTED = re.compile(r"I heard <de>(.*?)[.?!]?</de>")
_NEW_POINT = re.compile(
    r" (?=(?:This was good|This was strong|First|Second|Third): |(?:One|Two|Three) things? to fix|One answer to practise"
    r"|The question was: |You said: |Do you want (?:the same|another round))"
)
_BITRATE = "48000"
_TOO_SOON = 0.3  # seconds; the other side was still talking, so this is not an answer


@dataclass(frozen=True)
class Said:
    at: float
    side: str
    name: str
    html: str
    german: str  # the German words, if the whole line is German
    wait: float | None = None


def told(story: Sequence[Mapping], scenario: Scenario | Interview) -> list[Said]:
    """The call with a name for everybody. Until the other side picks up and after the goodbye the coach speaks."""
    corrected = [words for part in story if part["who"] == "agent" for words in _CORRECTED.findall(part["text"])]
    german = getattr(scenario, "language", "de") == "de"
    practice, lines = False, []
    for part in story:
        text = part["text"].strip()
        practice = (practice or text.startswith(scenario.opening)) and ONE_MOMENT not in text
        if part["who"] == "caller":
            lines.append(_said(part, "caller", "Caller", text, practice and german, corrected))
        elif practice and not text.startswith("<en>"):
            lines.append(_said(part, "other", scenario.who.split(",")[0], text, german))
        else:
            lines.append(_said(part, "coach", "Coach", text, text.startswith("<en>")))
    return lines


def _said(part: Mapping, side: str, name: str, text: str, german: bool, corrected: Sequence[str] = ()) -> Said:
    words = "<br>".join(as_html(point, "de" if german else "en") for point in points(text))
    for quote in corrected:
        words = re.sub(re.escape(html.escape(quote)), lambda found: f"<mark>{found[0]}</mark>", words, flags=re.IGNORECASE)
    wait = part.get("wait") or 0.0
    return Said(part["at"], side, name, words, text if german and "<en>" not in text else "", wait if wait > _TOO_SOON else None)


def points(text: str) -> list[str]:
    """A review is one long answer for the ear, for the eye every point gets its own line."""
    return _NEW_POINT.split(text)


def as_html(text: str, base: str) -> str:
    splitter = Splitter(base)
    runs = [*splitter.feed(text), *splitter.close()]
    return "".join(f'<span lang="{run.lang}">{html.escape(run.text)}</span>' for run in runs)


def asked_for(english: Mapping[str, str], german: str) -> str:
    if german not in english:
        raise KeyError(f"no English for: {german}")
    return english[german]


def clock(seconds: float) -> str:
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def _line(said: Said, english: Mapping[str, str]) -> str:
    gloss = f'<span class="gloss" lang="en">{html.escape(asked_for(english, said.german))}</span>' if said.german else ""
    wait = f"<b>answered after {said.wait:.1f} s</b>" if said.wait else ""
    return (
        f'<li class="{said.side}"><button type="button" data-at="{said.at}" data-who="{html.escape(said.name)}">'
        f'<span class="speaker">{html.escape(said.name)} {wait}</span>'
        f'<span class="words">{said.html}</span>{gloss}</button></li>'
    )


def page(facts: Mapping, words: Mapping, scenario: Scenario | Interview, audio: str) -> str:
    lines = told(facts["story"], scenario)
    starts = {
        "The phone rings": next(line.at for line in lines if line.side == "other") - 4,
        "The review": next(line.at for line in lines if ONE_MOMENT in line.html),
    }
    filled = {
        "css": (HERE / "demo.css").read_text(encoding="utf-8"),
        "js": (HERE / "demo.js").read_text(encoding="utf-8"),
        "title": html.escape(words["title"]),
        "description": html.escape(words["description"]),
        "lead": html.escape(words["lead"]),
        "other": f'<a href="{words["other"]["page"]}">{html.escape(words["other"]["title"])}</a>',
        "what_you_hear": html.escape(words["what_you_hear"]),
        "who_calls": html.escape(words["who_calls"]),
        "length": clock(facts["seconds"]),
        "seconds": str(facts["seconds"]),
        "audio": audio,
        "jumps": "".join(f'<button type="button" data-at="{at:.1f}">{name}</button>' for name, at in starts.items()),
        "lines": "".join(_line(line, words.get("english", {})) for line in lines),
        "facts": "".join(f"<dt>{number}</dt><dd>{html.escape(meaning)}</dd>" for number, meaning in words["facts"]),
        "wrong": "".join(f"<li>{html.escape(line)}</li>" for line in words["wrong"]),
        "how": "".join(f"<p>{html.escape(line)}</p>" for line in words["how"]),
    }
    template = (HERE / "template.html").read_text(encoding="utf-8")
    return re.sub(r"\{(\w+)\}", lambda slot: filled[slot[1]], template)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("recordings", type=Path)
    parser.add_argument("call", choices=CALLS)
    parser.add_argument("--single", action="store_true", help="put the sound into the page")
    args = parser.parse_args()
    folder = HERE / "out" if args.single else HERE.parent / "docs"
    folder.mkdir(exist_ok=True)
    sound = folder / f"{args.call}.m4a"
    samples, rate = heard(args.recordings / f"{args.call}.wav")
    with tempfile.TemporaryDirectory() as scratch:
        save(wav := Path(scratch) / "loud.wav", louder(samples), rate)
        subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", _BITRATE, wav, sound], check=True)
    facts = json.loads((args.recordings / f"{args.call}.json").read_text(encoding="utf-8"))
    words = json.loads((HERE / "calls" / f"{args.call}.json").read_text(encoding="utf-8"))
    audio = f"data:audio/mp4;base64,{base64.b64encode(sound.read_bytes()).decode()}" if args.single else sound.name
    out = folder / ("listen.html" if args.single else _PAGES.get(args.call, "index.html"))
    out.write_text(page(facts, words, CALLS[args.call], audio), encoding="utf-8")
    print(out, f"{out.stat().st_size / 1e6:.2f} MB, sound {sound.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
