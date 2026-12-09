# Tests

Run everything from the project folder:

```bash
pip install -r requirements-dev.txt   # once
pytest                                # ~1.5 minutes
```

Run them after **any** change to `vertstitch.py`. A fix for one kind of recording
has broken another before; these tests are how you find out.

## What's tested

| File | What it checks |
|---|---|
| `test_scenarios.py` | Synthetic recordings with a known answer (`synth.py`). The stitched image must **be** the original page: every 100-row chunk matches it at one consistent offset, so a duplicated, missing or misplaced strip fails. Scenarios: control-center intro, fast fling, scrolling back up, near-identical chat bubbles with blank gaps, iOS "glass" translucent bars with a floating tab bar, a sticky ad with a playing video, no scrolling at all, and sparse `--interval` sampling (allowed to lose tracking, never silently). |
| `test_cli.py` | Output naming (`-o`, `-d`, timestamp default), never overwriting without `--overwrite`, `.png` handling, error messages, `--keep-chrome`. |
| `test_real_videos.py` | Your own recordings, **local only** (see below). |

## Real recordings (local only)

Real recordings contain personal information (notifications, status bar, whatever app
was open), so they live in `tests/real/`, which git ignores. Each is compared with an
**approved** result you've checked by eye.

```
tests/real/videos/<name>.MP4      the recording
tests/real/approved/<name>.png    the approved stitched image
tests/real/approved/<name>.json   tracking stats from that run
```

To add one: copy the recording into `tests/real/videos/`, run
`VERTSTITCH_APPROVE=1 pytest tests/test_real_videos.py`, then **look at** the image in
`tests/real/approved/` before trusting it. Re-approve the same way when a change
deliberately improves the output.

When a recording stitches badly, add it here once it's fixed, so it stays fixed.

## Checking that the tests still catch bugs

`VERTSTITCH_SCRIPT=/path/to/other_copy.py pytest` runs the tests against a different
copy of the script, e.g. one with a fix deliberately undone, to confirm a test fails.
