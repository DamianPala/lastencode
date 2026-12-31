# Changelog

## [0.2.3] - 2026-12-31

### Fixed

- Recordings with chapters longer than about six minutes, such as Zoom recordings with 44.1 kHz audio, no longer fail the Streams check after a full encode; their chapters arrive intact
- Sources with untitled chapters no longer fail after a full encode; such a chapter is named `Chapter 2`, after its position
- MKV and other non-MP4 sources whose chapters overlap or leave gaps no longer fail after a full encode; in the output each chapter lasts until the next one starts
- A MOV file with chapters that would not shrink is now copied stream by stream; before, that copy failed, and the file failed with it when it had no recording date
- When a check fails because of chapters, the manifest records the first chapter that differs

## [0.2.2] - 2026-12-31

### Fixed

- Webinar and call recordings converted for desktop no longer fail the Frames check after a full encode when the source's frames are unevenly spaced, run at 23.976 fps or vary in rate; a source with a long pause between frames now keeps more of its repeated frames
- Such a recording no longer fails the Duration check when it ends on a still picture and has no audio, or audio that ends early, or when its last frame stays on screen longer than the others

## [0.2.1] - 2026-10-23

### Fixed

- On Windows, a valid video no longer fails now and then with "ffprobe: no presented video packets; cannot determine video end"

## [0.2.0] - 2026-10-23

### Added

- Runs on macOS and Windows as well as Linux, tested on all three in CI; the README lists the differences (for example, `--trash-originals` works on Linux only), and on Windows the preset file defaults to `%APPDATA%\lastencode\presets.toml`
- `convert` without `--output-dir` writes each output next to its source as `<name>.lastencode.mp4`, with the manifest and lock in the input folder; sources that would not shrink are skipped, other files stay where they are, and the run stops if another run holds a lock above or inside that folder
- A single source file can now use a subfolder of its own folder as `--output-dir`
- The tool check before a run requires ffmpeg's zscale filter, which the colour check uses, and says how to install a build that has it (on macOS, `brew install ffmpeg-full`)

### Changed

- **BREAKING:** exiftool 13.43 or newer is required, because older versions lose Android capture tags (12.76) or the Android time-zone key `samsung.android.utc_offset` (13.42). Migration: where the system package is older (Ubuntu 24.04 ships 12.76), install the Perl distribution from exiftool.org and put it first on `PATH`
- Files written by an earlier lastencode run are never sources, also when named on the command line or under `--force`; the summary lists them with the excluded files
- Copied non-video files count as up to date when their modification time is within 2 seconds of the source's, so copies on NAS shares are no longer redone on every run
- Inputs skip more system folders, in any letter case (`$RECYCLE.BIN`, `System Volume Information`, `.Trashes`, `.Spotlight-V100`, `.fseventsd`, `.TemporaryItems`, `.DocumentRevisions-V100`), and never treat a run's `.lastencode.lock` as a source
- ffmpeg, ffprobe and exiftool are looked up only in the folders listed on `PATH`, never in the current folder

[0.2.3]: https://github.com/DamianPala/lastencode/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/DamianPala/lastencode/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/DamianPala/lastencode/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/DamianPala/lastencode/compare/v0.1.0...v0.2.0
