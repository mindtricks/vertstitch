"""
End-to-end checks on synthetic recordings with a known answer.

A stitch passes only if the output IS the page: every part of it found at one
consistent offset (no duplicated, missing or misplaced strips), pixel error at the
level of video-compression noise, and the right stretch of the page covered.
"""

from __future__ import annotations

import cv2
import pytest

from conftest import compare_to_page, magenta_rows, run_script

MAX_ERROR = 6.0     # mean abs pixel difference; mp4v compression noise is ~4
EDGE_TOL = 90       # px slack on where the covered page range starts/ends (auto-crop
                    # may trim a little extra; --no-keep-chrome is used throughout)


def stitch(videos, name, tmp_path, *extra):
    path, sc = videos[name]
    r = run_script(path, "-o", tmp_path / f"{name}.png", "--no-keep-chrome", *extra)
    assert r.code == 0, r.out
    assert r.saved and r.saved.exists(), r.out
    return r, sc


def assert_exact(r, sc, ignore_top=0):
    c = compare_to_page(r.saved, sc.page, ignore_top=ignore_top)
    detail = f"{sc.name}: {c.summary()}\n--- script output ---\n{r.out}"
    assert not r.warned, "unexpected tracking-loss warning\n" + detail
    assert c.consistent, "parts of the output are misplaced or duplicated\n" + detail
    assert c.mean_error < MAX_ERROR, "output doesn't match the page\n" + detail
    assert abs(c.start - sc.expected_start) <= EDGE_TOL, "wrong start of page\n" + detail
    assert abs(c.end - sc.expected_end) <= EDGE_TOL, "wrong end of page\n" + detail
    return c


@pytest.mark.parametrize("name", ["combined", "repetitive", "glass", "image_flicker", "popup"])
def test_stitch_matches_page(videos, tmp_path, name):
    """Control center, flings, back-scroll, repetitive content, glass bars, an image
    blanking out mid-scroll, and a popup dialog."""
    r, sc = stitch(videos, name, tmp_path)
    assert_exact(r, sc)


def test_glass_bars_are_detected(videos, tmp_path):
    r, _ = stitch(videos, "glass", tmp_path)
    line = next(l for l in r.out.splitlines() if "Detected top bar" in l)
    top, bottom = [int(w) for w in line.replace("px", "").split() if w.isdigit()]
    assert top > 0 and bottom > 0, line


def test_sticky_animated_banner(videos, tmp_path):
    """A pinned ad with a playing video must not break tracking or repeat in the output.

    Page rows that were only ever visible underneath the banner can't be recovered;
    the scenario's expected_start accounts for that.
    """
    r, sc = stitch(videos, "sticky_banner", tmp_path)
    assert_exact(r, sc)


def test_no_scrolling(videos, tmp_path):
    """A recording with no scrolling produces one screen's worth of image, no crash."""
    r, _ = stitch(videos, "no_scroll", tmp_path)
    img = cv2.imread(str(r.saved))
    assert img.shape[0] <= 1280


def test_sparse_sampling_never_fails_silently(videos, tmp_path):
    """With --interval 0.5 a fast fling can outrun tracking. That's acceptable, but it
    must be flagged (warning + divider line), never output as a silently wrong image."""
    r, sc = stitch(videos, "combined", tmp_path, "--interval", "0.5")
    if r.warned:
        assert magenta_rows(r.saved) > 0, r.out
    else:
        assert_exact(r, sc)


def test_brief_glitch_does_not_lose_tracking(videos, tmp_path):
    """An image blanking out for a few frames should just be skipped, not treated as a
    tracking loss (which would rely on re-joining segments afterwards)."""
    r, _ = stitch(videos, "image_flicker", tmp_path)
    assert "0 tracking losses" in r.out, r.out
