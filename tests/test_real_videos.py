"""
Local-only checks against real screen recordings.

Real recordings contain personal information, so they live in tests/real/, which git
ignores. There is no exact answer for a real video, so each one is compared with an
*approved* result: an output you've looked at and judged correct.

    tests/real/videos/<name>.MP4      the recording (any extension OpenCV reads)
    tests/real/approved/<name>.png    the approved stitched image
    tests/real/approved/<name>.json   how cleanly it was tracked (rejected frames,
                                      recoveries, tracking losses) on that run

To add a recording: put it in tests/real/videos/, run

    VERTSTITCH_APPROVE=1 pytest tests/test_real_videos.py

then LOOK at the new image in tests/real/approved/ before trusting it. After that, the
test fails if a change alters the output for that recording, or makes tracking struggle
noticeably more (more recoveries or losses, or 10+ extra rejected frames) even when the
image comes out the same: an early warning that a safeguard has stopped working. If the
change is an improvement, check the new image and approve it the same way.

If tests/real/ is empty or missing (e.g. on someone else's machine) these tests are
skipped.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest

from conftest import run_script

REAL = Path(__file__).parent / "real"
VIDEO_EXT = {".mp4", ".mov", ".qt", ".m4v"}
VIDEOS = sorted(p for p in (REAL / "videos").glob("*") if p.suffix.lower() in VIDEO_EXT) \
    if (REAL / "videos").is_dir() else []

# Same image = same size and a mean pixel difference below this (allows for tiny
# differences between OpenCV/FFmpeg versions).
MAX_MEAN_DIFF = 1.0
# How many more rejected frames than the approved run are tolerated.
EXTRA_REJECTED_ALLOWED = 10


def tracking_stats(output: str) -> dict[str, int]:
    m = re.search(r"(\d+) rejected, (\d+) recoveries, (\d+) tracking losses", output)
    assert m, "couldn't find the tracking summary in the script output:\n" + output
    return dict(zip(("rejected", "recoveries", "losses"), map(int, m.groups())))


@pytest.mark.skipif(not VIDEOS, reason="no local recordings in tests/real/videos/")
@pytest.mark.parametrize("video", VIDEOS, ids=[v.stem for v in VIDEOS])
def test_real_recording_matches_approved(video, tmp_path):
    r = run_script(video, "-o", tmp_path / "out.png")
    assert r.code == 0, r.out
    approved = REAL / "approved" / f"{video.stem}.png"
    approved_stats = approved.with_suffix(".json")
    stats = tracking_stats(r.out)

    if os.environ.get("VERTSTITCH_APPROVE"):
        approved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(tmp_path / "out.png", approved)
        approved_stats.write_text(json.dumps(stats, indent=2) + "\n")
        pytest.skip(f"approved new result -> {approved} (check it by eye!)")
    if not approved.exists():
        pytest.skip(f"no approved result yet for {video.name}; see this file's docstring")

    assert not r.warned, r.out
    new = cv2.imread(str(tmp_path / "out.png"))
    ref = cv2.imread(str(approved))
    assert new.shape == ref.shape, (
        f"{video.name}: output size changed {ref.shape[1]}x{ref.shape[0]} -> "
        f"{new.shape[1]}x{new.shape[0]}. If this is an improvement, inspect "
        f"{tmp_path / 'out.png'} and re-approve.\n{r.out}")
    diff = float(np.abs(new.astype(np.float32) - ref.astype(np.float32)).mean())
    assert diff < MAX_MEAN_DIFF, (
        f"{video.name}: output changed (mean pixel difference {diff:.2f}). If this is an "
        f"improvement, inspect {tmp_path / 'out.png'} and re-approve.\n{r.out}")

    if approved_stats.exists():
        was = json.loads(approved_stats.read_text())
        worse = (stats["recoveries"] > was["recoveries"] or stats["losses"] > was["losses"]
                 or stats["rejected"] > was["rejected"] + EXTRA_REJECTED_ALLOWED)
        assert not worse, (
            f"{video.name}: same image, but tracking struggled more than the approved run "
            f"({was} -> {stats}). A safeguard may have stopped working.\n{r.out}")
