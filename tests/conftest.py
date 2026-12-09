"""Shared fixtures and helpers for the vertstitch tests."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import synth  # noqa: E402

import os  # noqa: E402

# The script under test. VERTSTITCH_SCRIPT can point at another copy (e.g. to check that
# the tests catch a deliberately broken version).
SCRIPT = Path(os.environ.get("VERTSTITCH_SCRIPT", Path(__file__).resolve().parent.parent / "vertstitch.py"))


# ---------------------------------------------------------------------------------------
# Running the script
# ---------------------------------------------------------------------------------------

@dataclass
class Run:
    code: int
    out: str          # stdout + stderr

    @property
    def warned(self) -> bool:
        return "WARNING" in self.out

    @property
    def saved(self) -> Path | None:
        for line in self.out.splitlines():
            if line.startswith("Saved: "):
                return Path(line[len("Saved: "):].strip())
        return None


def run_script(*args: str | Path, cwd: Path | None = None) -> Run:
    """Run vertstitch.py as a user would, from the command line."""
    p = subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        cwd=cwd, capture_output=True, text=True, timeout=600,
    )
    return Run(p.returncode, p.stdout + p.stderr)


# ---------------------------------------------------------------------------------------
# Synthetic videos (rendered once per test session)
# ---------------------------------------------------------------------------------------

@pytest.fixture(scope="session")
def videos(tmp_path_factory) -> dict[str, tuple[Path, synth.Scenario]]:
    d = tmp_path_factory.mktemp("videos")
    out = {}
    for name, sc in synth.scenarios().items():
        path = d / f"{name}.mp4"
        out[name] = (path, synth.render(sc, path))
    return out


# ---------------------------------------------------------------------------------------
# Checking output against the known page
# ---------------------------------------------------------------------------------------

@dataclass
class Check:
    offset: int              # page row that the output's first row corresponds to
    consistent: bool         # every chunk of the output matches the page at that offset
    worst_chunk: tuple[int, float]  # (output row, error) of the worst-matching chunk
    mean_error: float        # mean absolute pixel difference vs the page (0-255)
    start: int               # page row of the output's first row
    end: int                 # page row just past the output's last row

    def summary(self) -> str:
        return (f"consistent={self.consistent} offset={self.offset} "
                f"worst chunk at output row {self.worst_chunk[0]} (error "
                f"{self.worst_chunk[1]:.1f}) mean error={self.mean_error:.2f} "
                f"covers page rows {self.start}..{self.end}")


CHUNK = 100            # output rows per chunk
MAX_CHUNK_ERROR = 15.0 # compression noise is ~2-6; a misplaced chunk scores 30+


def compare_to_page(out_png: Path, page: np.ndarray, ignore_top: int = 0) -> Check:
    """
    A correct stitch IS the page, shifted by one offset. Find that offset (from the
    most textured part of the output, matched against the whole page), then verify the
    output chunk by chunk at that offset: a duplicated, missing or misplaced strip
    makes the chunks after it mismatch.
    """
    img = cv2.imread(str(out_png))
    assert img is not None, f"could not read {out_png}"
    assert img.shape[1] == page.shape[1], f"width {img.shape[1]} != page width {page.shape[1]}"
    og = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    pg = cv2.cvtColor(page, cv2.COLOR_BGR2GRAY).astype(np.float32)
    h = og.shape[0]

    # Offset: try a few tall, textured windows and keep the one that fits best overall.
    best = None
    win = min(400, h - ignore_top)
    for y in np.linspace(ignore_top, h - win, 5).astype(int):
        tmpl = og[y : y + win]
        if tmpl.std() < 8:
            continue
        res = cv2.matchTemplate(pg, tmpl, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(res)
        if best is None or score > best[0]:
            best = (score, int(loc[1] - y))
    assert best is not None, "no textured content found in the output"
    offset = best[1]

    # Chunk-by-chunk check at that offset.
    errors = []
    for y in range(ignore_top, h, CHUNK):
        p0 = offset + y
        n = min(CHUNK, h - y, pg.shape[0] - p0)
        if p0 < 0 or n <= 0:
            errors.append((y, 999.0))  # output extends beyond the page: invented content
            continue
        errors.append((y, float(np.abs(og[y : y + n] - pg[p0 : p0 + n]).mean())))
    worst = max(errors, key=lambda e: e[1])
    mean_error = float(np.mean([e for _, e in errors]))
    return Check(offset, worst[1] < MAX_CHUNK_ERROR, worst, mean_error, offset, offset + h)


def magenta_rows(out_png: Path) -> int:
    """Number of segment-divider rows (tracking was lost and could not be recovered)."""
    img = cv2.imread(str(out_png))
    m = (img[:, :, 0] == 255) & (img[:, :, 1] == 0) & (img[:, :, 2] == 255)
    return int((m.mean(axis=1) > 0.9).sum())
