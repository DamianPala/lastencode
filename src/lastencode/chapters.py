"""Carry chapters into MP4 and MOV files, and describe the form those files store them in."""

import json
from itertools import pairwise, zip_longest
from pathlib import Path
from typing import NamedTuple

from lastencode.check_media import finite
from lastencode.probe import object_dict, stream_list
from lastencode.tools import capture

# The mp4 muxer's own movie timescale can reach millions of ticks per second (seen with 44.1 kHz
# audio); a chapter longer than 2^31 ticks then overflows and corrupts the chapter list.
MOVIE_TIMESCALE = 48000


class Chapter(NamedTuple):
    start: float
    end: float
    title: str


def chapter_title(chapter: dict[str, object]) -> str:
    # Matroska can carry the name as an upper-case TITLE tag, which the muxer accepts too.
    tags = {key.lower(): value for key, value in object_dict(chapter.get("tags")).items()}
    return str(tags.get("title") or "")


def chapter_list(document: dict[str, object]) -> list[Chapter]:
    return [
        Chapter(
            finite(chapter.get("start_time")),
            finite(chapter.get("end_time")),
            chapter_title(chapter),
        )
        for chapter in stream_list(document.get("chapters"))
    ]


def titled(chapters: list[Chapter]) -> list[Chapter]:
    return [
        chapter._replace(title=chapter.title or f"Chapter {position}")
        for position, chapter in enumerate(chapters, start=1)
    ]


def stored_chapters(chapters: list[Chapter]) -> list[Chapter]:
    """The source's chapters as an MP4 holds them: titled, from 0, each up to the next one."""
    starts = [0.0, *(chapter.start for chapter in chapters[1:])]
    ends = [*starts[1:], *(chapter.end for chapter in chapters[-1:])]
    return [
        Chapter(start, end, chapter.title)
        for chapter, start, end in zip(titled(chapters), starts, ends, strict=False)
    ]


def chapter_mismatch(
    source: list[Chapter], output: list[Chapter], source_format: str
) -> dict[str, object] | None:
    exact = first_difference(titled(source), output)
    # An MP4 or MOV source already has chapters that touch. Where they do not, a timescale
    # overflow damaged its list; adjusting that would hide the loss and free the original for
    # the trash. Equal starts mean nested chapters, which the output cannot keep.
    if (
        exact is None
        or "mp4" in source_format.split(",")
        or any(b.start <= a.start for a, b in pairwise(source))
    ):
        return exact
    return first_difference(stored_chapters(source), output)


def first_difference(expected: list[Chapter], output: list[Chapter]) -> dict[str, object] | None:
    for index, (wanted, actual) in enumerate(zip_longest(expected, output)):
        if (
            wanted is None
            or actual is None
            or abs(wanted.start - actual.start) > 0.002
            or abs(wanted.end - actual.end) > 0.002
            or wanted.title != actual.title
        ):
            return {"index": index, "expected": wanted, "output": actual}
    return None


def chapter_arguments(path: Path) -> list[str]:
    command = ["ffprobe", "-v", "error", "-show_chapters", "-of", "json", str(path)]
    chapters = chapter_list(object_dict(json.loads(capture(command))))
    arguments = ["-map_chapters", "0", "-movie_timescale", str(MOVIE_TIMESCALE)]
    for index, (chapter, named) in enumerate(zip(chapters, titled(chapters), strict=True)):
        # The muxer leaves an untitled chapter out, which stretches the one before it.
        if not chapter.title:
            arguments += [f"-metadata:c:{index}", f"title={named.title}"]
    return arguments


def is_chapter_track(stream: dict[str, object]) -> bool:
    """The text track an MP4 or MOV keeps its chapters in, which ffprobe lists as data."""
    return stream.get("codec_name") == "bin_data" and stream.get("codec_tag_string") in (
        "text",
        "tx3g",
    )


def rewritten_track(streams: list[dict[str, object]]) -> object:
    """Index of the chapter track the output gets back; a second one, say a language, is lost."""
    return next((stream["index"] for stream in streams if is_chapter_track(stream)), None)


def without_chapter_track(streams: list[dict[str, object]]) -> list[str]:
    """Unmap the chapter track: -map_chapters writes a new one, and MOV refuses a copy."""
    return [
        argument
        for stream in streams
        if is_chapter_track(stream)
        for argument in ("-map", f"-0:{stream['index']}")
    ]
