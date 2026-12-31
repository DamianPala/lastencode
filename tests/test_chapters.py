"""Chapters through every path that writes an MP4 or MOV (R17a); synthetic clips only."""

import json
import subprocess
from pathlib import Path

import pytest

from fixture_builders import _run
from lastencode.chapters import Chapter, chapter_list, chapter_mismatch, stored_chapters
from lastencode.encoding import no_gain_dropped, stream_arguments
from lastencode.fast_check import Context, check_streams
from lastencode.metadata import is_faststart, remux_faststart
from lastencode.probe import probe, stream_list
from test_encoding import completed, convert

LONG = [Chapter(0, 30, "One"), Chapter(30, 830, "Two"), Chapter(830, 900, "Three")]
MP4 = "mov,mp4,m4a,3gp,3g2,mj2"
MKV = "matroska,webm"
SHAPES = {
    "untitled": (
        [Chapter(0, 2, ""), Chapter(2, 4, "")],
        [Chapter(0, 2, "Chapter 1"), Chapter(2, 4, "Chapter 2")],
    ),
    "partly-titled": (
        [Chapter(0, 1, "One"), Chapter(1, 3, ""), Chapter(3, 4, "Three")],
        [Chapter(0, 1, "One"), Chapter(1, 3, "Chapter 2"), Chapter(3, 4, "Three")],
    ),
    "gaps": (
        [Chapter(0, 1, "One"), Chapter(2, 3, "Two")],
        [Chapter(0, 2, "One"), Chapter(2, 3, "Two")],
    ),
    "late-start": (
        [Chapter(1, 2, "One"), Chapter(2, 4, "Two")],
        [Chapter(0, 2, "One"), Chapter(2, 4, "Two")],
    ),
    "overlap": (
        [Chapter(0, 3, "One"), Chapter(2, 4, "Two")],
        [Chapter(0, 2, "One"), Chapter(2, 4, "Two")],
    ),
}


def build(path: Path, chapters: list[Chapter], *, sample_rate: int = 48000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    metadata = path.with_suffix(".txt")
    # The extra tag has no place in an MP4 chapter, so it must not count as a difference.
    entries = "".join(
        f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={c.start * 1000:.0f}\nEND={c.end * 1000:.0f}\n"
        + (f"title={c.title}\nartist=X\n" if c.title else "")
        for c in chapters
    )
    metadata.write_text(f";FFMETADATA1\n{entries}")
    seconds = chapters[-1].end
    args = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s=160x120:r=2:d={seconds}"]
    args += ["-f", "lavfi", "-i", f"sine=sample_rate={sample_rate}:duration={seconds}"]
    args += ["-i", str(metadata), "-map", "0:v", "-map", "1:a", "-map_chapters", "2"]
    args += ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-b:a", "64k"]
    if path.suffix != ".mkv":
        args += ["-movie_timescale", "1000"]
    _run([*args, str(path)])
    metadata.unlink()
    return path


def read(path: Path) -> list[Chapter]:
    command = ["ffprobe", "-v", "error", "-show_chapters", "-of", "json", str(path)]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    # With a broken chapter track ffprobe exits 0 and reads the file's second chapter list.
    assert result.stderr == ""
    return [
        Chapter(float(c["start_time"]), float(c["end_time"]), c.get("tags", {}).get("title", ""))
        for c in json.loads(result.stdout)["chapters"]
    ]


def stream_types(path: Path) -> list[object]:
    return [stream["codec_type"] for stream in stream_list(probe(path)["streams"])]


@pytest.mark.parametrize("shape", SHAPES)
def test_r17a_stored_chapter_form(shape: str) -> None:
    source, stored = SHAPES[shape]
    assert stored_chapters(source) == stored
    assert chapter_mismatch(source, stored, MKV) is None


def test_r17a_no_chapters() -> None:
    assert stored_chapters([]) == []
    assert chapter_mismatch([], [], MP4) is None


@pytest.mark.parametrize(
    "output,index",
    [
        ([], 0),
        (LONG[:2], 2),
        ([*LONG, Chapter(900, 901, "Four")], 3),
        ([LONG[0], Chapter(30.003, 830, "Two"), LONG[2]], 1),
        ([LONG[0], LONG[1], Chapter(830, 899.997, "Three")], 2),
        ([LONG[0], Chapter(30, 830, "2"), LONG[2]], 1),
    ],
)
def test_r18_first_chapter_mismatch(output: list[Chapter], index: int) -> None:
    for source_format in (MP4, MKV):
        mismatch = chapter_mismatch(LONG, output, source_format)
        assert mismatch is not None and mismatch["index"] == index


@pytest.mark.parametrize(
    "source,output",
    [
        # What ffprobe reads from intact lists written with a movie timescale of 5644800.
        (
            [Chapter(0, 0, "One"), Chapter(0, 70, "Three"), Chapter(830, 900, "Three")],
            [Chapter(0, 0, "One"), Chapter(0, 830, "Three"), Chapter(830, 900, "Three")],
        ),
        (
            [Chapter(0, 200, "End"), Chapter(770, 1500, "Main"), Chapter(1500, 1700, "End")],
            [Chapter(0, 770, "End"), Chapter(770, 1500, "Main"), Chapter(1500, 1700, "End")],
        ),
    ],
    ids=["equal-starts", "increasing-starts"],
)
def test_r18_damaged_mp4_chapters_are_not_adjusted(
    source: list[Chapter], output: list[Chapter]
) -> None:
    assert chapter_mismatch(source, output, MP4) is not None


def test_r18_nested_chapters_are_not_adjusted() -> None:
    source = [Chapter(0, 4, "Part"), Chapter(0, 2, "One"), Chapter(2, 4, "Two")]
    output = [Chapter(0, 0, "Part"), Chapter(0, 2, "One"), Chapter(2, 4, "Two")]
    assert chapter_mismatch(source, output, MKV) is not None


def test_r17a_untitled_mp4_chapters_with_equal_starts() -> None:
    source = [Chapter(0, 2, ""), Chapter(2, 7, "Two"), Chapter(7, 7, "Three"), Chapter(7, 7, "")]
    output = [source[0]._replace(title="Chapter 1"), *source[1:3], Chapter(7, 7, "Chapter 4")]
    assert chapter_mismatch(source, output, MP4) is None


def test_r17a_upper_case_title_is_kept() -> None:
    chapter = {"start_time": "0.000000", "end_time": "2.000000", "tags": {"TITLE": "Opening"}}
    assert chapter_list({"chapters": [chapter]}) == [Chapter(0, 2, "Opening")]


@pytest.mark.parametrize("tag", ["text", "tx3g"])
@pytest.mark.parametrize("location", ["kept", "stripped"])
def test_r17a_second_chapter_track_is_named(tag: str, location: str) -> None:
    track = {"codec_type": "data", "codec_name": "bin_data", "codec_tag_string": tag}
    video = {"index": 0, "codec_type": "video", "codec_name": "h264"}
    info: dict[str, object] = {"streams": [video, {**track, "index": 1}, {**track, "index": 2}]}
    _, dropped = stream_arguments(info)
    assert [stream["source_stream_index"] for stream in dropped] == [2]
    dropped = no_gain_dropped({"probe": info, "location": location})
    assert [stream["source_stream_index"] for stream in dropped] == [2]


@pytest.mark.parametrize("no_gain", [False, True], ids=["encode", "no-gain"])
@pytest.mark.needs_media
def test_r17a_long_chapters_survive_44100_hz_audio(
    tmp_path: Path, fast_presets: Path, monkeypatch: pytest.MonkeyPatch, no_gain: bool
) -> None:
    source = build(tmp_path / "in" / "long.mp4", LONG, sample_rate=44100)
    assert read(source) == LONG
    monkeypatch.setattr("lastencode.encoding.not_smaller", lambda _encoded, _source: no_gain)
    record = convert(source, tmp_path / "out", fast_presets, force_encode=True)
    assert record["action"] == ("no-gain" if no_gain else "encode")
    assert read(completed(record)) == LONG
    assert record["dropped_streams"] == []


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.needs_media
def test_r17a_chapter_shapes_survive_encode(tmp_path: Path, fast_presets: Path, shape: str) -> None:
    chapters, stored = SHAPES[shape]
    source = build(tmp_path / "in" / "clip.mkv", chapters)
    assert read(source) == chapters
    record = convert(source, tmp_path / "out", fast_presets, force_encode=True, force_smaller=True)
    assert record["action"] == "encode"
    assert read(completed(record)) == stored


@pytest.mark.parametrize("strip", [False, True], ids=["kept", "stripped"])
@pytest.mark.parametrize("suffix", [".mov", ".mp4"])
@pytest.mark.needs_media
def test_r13b_no_gain_copy_keeps_one_chapter_track(
    tmp_path: Path, fast_presets: Path, monkeypatch: pytest.MonkeyPatch, suffix: str, strip: bool
) -> None:
    chapters = [Chapter(0, 1, "One"), Chapter(1, 4, "Two")]
    source = build(tmp_path / "in" / f"clip{suffix}", chapters)
    monkeypatch.setattr("lastencode.encoding.not_smaller", lambda _encoded, _source: True)
    record = convert(
        source, tmp_path / "out", fast_presets, force_encode=True, strip_location=strip
    )
    output = completed(record)
    assert record["dropped_streams"] == []
    assert output.suffix == suffix and record["action"] == "no-gain"
    # A byte copy, the fallback when the stream copy fails, reports the ByteCopy check instead.
    assert record["checks"][0]["name"] == "Probe"
    assert read(output) == chapters
    assert stream_types(output) == stream_types(source) == ["video", "audio", "data"]


@pytest.mark.needs_media
def test_r17a_chapters_survive_faststart_remux(tmp_path: Path) -> None:
    work = build(tmp_path / "work.mp4", LONG, sample_rate=44100)
    assert not is_faststart(work)
    remux_faststart(work, "2026-10-20T12:00:00Z", "kept")
    assert is_faststart(work)
    assert read(work) == LONG
    assert stream_types(work) == ["video", "audio", "data"]


@pytest.mark.needs_media
def test_r18_streams_check_records_first_mismatch(tmp_path: Path) -> None:
    source = build(tmp_path / "source.mkv", [Chapter(0, 4, "One")])
    broken = tmp_path / "broken.mp4"
    _run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(source),
            "-map_chapters",
            "-1",
            "-c",
            "copy",
            str(broken),
        ]
    )
    result = check_streams(Context(broken, {"source_path": str(source), "probe": probe(source)}))
    values = json.loads(json.dumps(result["values"]))
    assert result["passed"] is False
    assert values["first_chapter_mismatch"] == {
        "index": 0,
        "expected": [0.0, 4.0, "One"],
        "output": None,
    }
