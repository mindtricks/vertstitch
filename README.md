# vertstitch

Turn a screen recording of you scrolling on your phone into **one tall image** of
everything that scrolled past.

```bash
python3 vertstitch.py ScreenRecording.MP4            # -> ./202612081015.png
python3 vertstitch.py ScreenRecording.MP4 -o chat    # -> ./chat.png
```

It works out how far the page moved between frames and stitches the new parts together
seamlessly. It handles:

- the status bar, headers and tab bars, including iOS's translucent "glass" bars and
  floating tab bar, which are detected, cropped while stitching, and put back on the
  final image (`--no-keep-chrome` to leave them off)
- fast flings, scrolling back up, pauses
- the Control Center swipe at the start/end of an iOS recording
- sticky elements and autoplaying video ads
- repetitive content like chat bubbles and lists

If tracking is ever lost and can't be recovered, the parts are joined with a magenta
line and a warning is printed, so the result is never silently wrong.

## Install

Requires Python 3.10+.

```bash
pip install -r requirements.txt     # opencv-python, numpy
```

## Usage

```bash
python3 vertstitch.py VIDEO [options]
```

| Option | Meaning |
|---|---|
| `-o NAME_OR_PATH` | Output name (`chat` -> `chat.png`) or path (`~/Desktop/chat.png`). Default: a timestamp, `YYYYMMDDHHMM.png`. |
| `-d DIR` | Folder to save in (default: the current folder). |
| `--overwrite` | Replace an existing file instead of saving as `chat-2.png`. |
| `--no-keep-chrome` | Output only the scrolled content, without the top/bottom bars. |
| `--start S` / `--end S` | Only use part of the video (seconds). |
| `--show-seams` | Draw a red line at each seam (troubleshooting). |
| `--verbose` | Per-frame tracking details. |

All options, including the tuning ones (`--min-confidence`, `--max-diff`, `--crop-*`,
...), are documented in `python3 vertstitch.py --help` and at the top of
`vertstitch.py`.

**Tips for recording:** scroll at a normal pace; very fast flings are handled, but
there's no benefit to rushing. Everything runs locally; nothing is uploaded.

## Troubleshooting

- **Magenta line / "tracking could not be recovered" warning:** try
  `--min-confidence 0.3`, or record again scrolling a bit slower.
- **A seam looks wrong:** run with `--show-seams --verbose` to see where the seams are
  and how each frame was matched.

## Development

See [`tests/README.md`](tests/README.md). Run `pytest` after every change.
