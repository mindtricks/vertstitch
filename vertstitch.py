#!/usr/bin/env python3
"""
vertstitch.py: Stitch a vertical-scroll phone screen recording into one tall PNG.

Give it a screen recording (.qt / .mov / .mp4) of you scrolling on your phone and it
produces a single tall image of everything that scrolled past.

    python vertstitch.py recording.mov                       # -> ./202612071508.png
    python vertstitch.py recording.mov -o chat               # -> ./chat.png
    python vertstitch.py recording.mov -o chat -d ~/Pictures/stitched
    python vertstitch.py recording.mov -o ~/Desktop/chat.png

Run the tests after any change: see tests/README.md.


HOW IT WORKS
============
1. Chrome detection (automatic). A quick first pass over the video finds the bars at the
   top and bottom of the screen: status bar, navigation/header bar, tab bar, home
   indicator, message input box and so on. Two kinds are recognized:
     - opaque bars, which simply never change while the page scrolls;
     - translucent "glass" bars (iOS 26 style, including floating tab-bar pills), where
       the page stays visible, blurred, behind the bar. These are never still, so they
       are found because they don't move *along with* the page.
   Those rows are cropped off every frame so they don't confuse the matcher (and put
   back afterwards; see --keep-chrome). Any --crop-* flag you pass overrides the
   automatic value for that side.

2. Tracking. Every sampled frame is compared with the most recent "keyframe" to measure
   how far the content moved (in either direction, so scrolling back up is fine).
   Matching is done on a small grayscale copy for speed:
     - Candidate offsets come from template-matching the most textured bands of the
       new frame (never blank white bands) against the keyframe.
     - Each candidate is scored on the overlapping area, and the best one wins. Rows
       that carry no information are left out: blank background, and "sticky" content
       that stayed put while the page scrolled (a pinned ad banner, a section header).
       When two offsets score about the same, which happens with repetitive content
       such as chat bubbles or list rows, the one closest to the current scroll speed
       is chosen.
     - The winning offset is accepted if it passes --min-confidence and --max-diff.
       This check ignores the worst-matching 30% of rows, so a small area that changes
       on its own (a playing video ad, an animated GIF) doesn't get a correct match
       rejected.
   When the content has moved far enough (--keyframe-step), the frame becomes the new
   keyframe and its offset is refined to the exact pixel at full resolution. Positions
   are only chained between keyframes, so per-frame rounding error doesn't build up.

3. Recovery. When frames stop matching (an image blanking out while it reloads, a
   popup, the control-center animation), the tracker keeps comparing new frames with
   the last good keyframe for up to LOST_AFTER_SECONDS; brief glitches are simply
   skipped. If it still can't match, it tries to re-find its place among earlier
   keyframes, and failing that starts a new "segment". Segments with no real scrolling
   (e.g. the control-center swipe at the start/end of an iOS recording, or the popup
   itself) are discarded. Each remaining segment is then located within the earlier
   ones and merged back in. Only if that fails are the parts joined top-to-bottom with
   a magenta divider line and a warning printed, so content is never silently lost.

4. Composition. Keyframes are laid out by position. Each output row is taken from the
   keyframe whose *center* is nearest, so frame edges (where translucent bars, shadows
   and floating buttons usually live) are avoided. Each seam gets a short cross-fade
   (--blend-px).


OPTIONS
=======
  input              Video file (.qt, .mov, .mp4, anything OpenCV/FFmpeg can read).

  Output
  -o, --output NAME_OR_PATH
                     What to call the image. Either a plain file name ("chat" or
                     "chat.png", saved in --output-dir) or a path ("~/Desktop/chat.png",
                     "out/chat"). ".png" is added unless the name already ends in .png
                     (so "chat.final" -> chat.final.png); the image is always a PNG.
                     Default: a timestamp, <YYYYMMDDHHMM>.png, e.g. 202612071508.png.
  -d, --output-dir DIR
                     Folder for the image when --output is a plain name or not given.
                     Created if missing. Default: the current directory. Can't be
                     combined with an --output that already contains a folder.
  --overwrite        Replace an existing file with the same name. Without it, nothing is
                     ever overwritten: -2, -3 ... is appended instead (e.g. chat-2.png).
  --keep-chrome / --no-keep-chrome
                     The top bar (status bar + app header, e.g. the contact's name) is
                     cropped off for matching. By default it is put back above the stitched
                     image and the bottom bar (home indicator / tab bar / input box) below
                     it, so the result looks like one very tall screenshot. Pass
                     --no-keep-chrome to get only the scrolled content. Default: on.

  Which frames to use
  --interval S       Seconds between sampled frames. 0 = use every frame. Tracking every
                     frame is what makes fast flings and scrolling back up reliable; a
                     larger value is faster but can lose track. Default 0.
  --start S / --end S  Only use this time range of the video (seconds).

  Cropping
  --crop-top PX      Pixels removed from the top of every frame (status bar, header).
  --crop-bottom PX   Pixels removed from the bottom (home indicator / tab bar).
                     Both are detected automatically unless given; pass 0 to force no
                     cropping on that side.
  --crop-left PX     Pixels removed from the left edge. Default 0 (not auto-detected).
  --crop-right PX    Pixels removed from the right edge. Default 0 (not auto-detected).
  --no-auto-crop     Turn off automatic bar detection (crop only what the --crop-* flags
                     say, defaulting to 0).

  Matching (rarely needs changing)
  --min-confidence C 0-1. Minimum match confidence (normalized cross-correlation over
                     the overlapping area) to accept a frame; a low pixel difference is
                     also required, see --max-diff. Lower it if frames are dropped; raise
                     it if seams are misaligned. Default 0.5.
  --max-diff D       Besides --min-confidence (which ignores brightness), a match must have
                     a mean grayscale difference (0-255) over the overlap of at most D.
                     Real matches in screen recordings score about 1-5. This rejects
                     dimmed or overlaid frames such as the control-center animation,
                     which otherwise correlate well with the clean page underneath.
                     Raise it (e.g. 12) if frames are still being rejected. Default 8.
  --strip-height PX  Height of the bands used to propose offsets. Bigger = more context
                     per band, smaller = works with less overlap. Default 150.
  --keyframe-step F  How far (as a fraction of the visible height) the content must move
                     before a new keyframe is taken. Default 0.4. Lower = more seams but
                     more tolerance to jerky motion.
  --blend-px PX      Height of the cross-fade at each seam. 0 disables. Default 10.

  Troubleshooting
  --show-seams       Draw a thin red line at every seam.
  --verbose          Print per-frame tracking details.


TROUBLESHOOTING
===============
  * "Lost tracking" warnings / magenta divider in the output: lower --min-confidence
    (e.g. 0.3), make sure --interval is 0, or scroll a little slower while recording.
  * Doubled or missing strip at a seam: run with --show-seams to see where the seams
    are. If a static bar is leaking in, set --crop-top/--crop-bottom by hand.
  * Visible brightness step at seams: raise --blend-px (e.g. 20).


DEPENDENCIES
============
    pip install opencv-python numpy
"""

from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterator

import cv2
import numpy as np

# ---------------------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------------------

# Tracking runs on a downscaled grayscale copy of each frame of about this width (px).
# Bigger is more precise but slower. Keyframes are always refined at full resolution.
TRACK_WIDTH = 320

# The overlap between two frames must be at least this fraction of the visible height
# for an offset to be trusted.
MIN_OVERLAP_FRAC = 0.15

# Bands with a grayscale standard deviation below this count as "blank" and are not used
# to propose offsets.
MIN_BAND_TEXTURE = 3.0


# Sticky content: a row whose mean difference from the same row of the other frame is
# below STICKY_ROW_DIFF didn't move, and is ignored when measuring the scroll (e.g. a
# pinned ad banner). Only applied when at most STICKY_MAX_FRAC of rows are still, so a
# frame that genuinely didn't move is still recognized as such.
STICKY_ROW_DIFF = 2.0
# Rows whose horizontal grayscale standard deviation is below this are blank background.
MIN_ROW_TEXTURE = 2.0
STICKY_MAX_FRAC = 0.6

# When deciding whether to ACCEPT a match (--min-confidence / --max-diff), only this
# fraction of the informative rows, the best-matching ones, is used. The rest are
# treated as local changes (playing video ads, animations). Choosing the offset always
# uses every informative row.
ROBUST_KEEP_FRAC = 0.7

# After this many consecutive failed frames, tracking is considered lost.
LOST_AFTER_FAILS = 5
# ... and only once those failures have lasted at least this long (seconds). Apps often
# blank out and reload an image for a few frames mid-scroll; waiting lets tracking pick
# up again once the image is back, instead of starting a new segment. (The failed frames
# are held in memory meanwhile: roughly 8 MB per frame for a full-size iPhone recording.)
LOST_AFTER_SECONDS = 0.75

# Two consecutive frames whose mean absolute difference (on the small grayscale copy) is
# below this count as identical, and the second one is skipped.
DUPLICATE_FRAME_MAD = 0.25

# A segment whose scroll span is below this fraction of the visible height is treated as
# "no real scrolling" (e.g. the control-center swipe) and discarded.
MIN_SEGMENT_SPAN_FRAC = 0.15

# ... and must contain at least this many successfully tracked frames.
MIN_SEGMENT_FRAMES = 3
# ... and must last at least this long (the control-center swipe takes ~0.1-0.3 s).
MIN_SEGMENT_SECONDS = 0.4

# Keyframes in the final layout that are closer than this fraction of the visible height
# are de-duplicated (the later one wins, so lazily loaded images are captured).
DEDUPE_FRAC = 0.08

# When re-joining segments after a tracking loss, this many keyframes from the start of
# the later segment are tried against every keyframe of the earlier one.
LINK_TRY_KEYFRAMES = 8

# Divider drawn between independent segments when tracking could not be recovered (BGR).
SEGMENT_DIVIDER_COLOR = (255, 0, 255)
SEGMENT_DIVIDER_PX = 6

# Auto-crop: a row counts as "static" if it changes in at most this fraction of the frame
# pairs where the screen was clearly scrolling.
STATIC_ROW_MAX_CHANGE_RATE = 0.10
# Auto-crop never removes more than this fraction of the height from either edge.
AUTO_CROP_MAX_FRAC = 0.35
# Auto-crop, translucent bars: a row "doesn't follow the scroll" in a frame pair if its
# mean difference after shifting by the page's movement exceeds BAR_RESIDUAL, and it is
# a bar if that happens in at least BAR_MIN_BAD_RATE of the pairs.
BAR_RESIDUAL = 8.0
BAR_MIN_BAD_RATE = 0.35
# Gaps of ordinary page rows up to this fraction of the height are bridged when finding
# a bar's extent (e.g. page visible between a floating tab bar and the screen edge).
BAR_MAX_GAP_FRAC = 0.04
# Number of frames sampled by the auto-crop pre-pass.
AUTO_CROP_SAMPLES = 150


# ---------------------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Stitch a vertical-scroll phone screen recording into a single tall PNG. "
            "Status/home bars are detected and cropped automatically; frames are tracked "
            "continuously (scrolling up and down are both handled) and composited with "
            "short cross-faded seams. See the top of this file for full documentation."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    parser.add_argument("input", help="Path to the screen recording (.qt, .mov, .mp4, ...).")

    # ---- Sampling -------------------------------------------------------------------
    parser.add_argument(
        "--interval", type=float, default=0.0, metavar="SECONDS",
        help="Seconds between sampled frames. 0 = every frame (most robust); larger "
             "values are faster but can lose track on fast scrolls.",
    )
    parser.add_argument(
        "--start", type=float, default=0.0, metavar="SECONDS",
        help="Ignore the video before this time.",
    )
    parser.add_argument(
        "--end", type=float, default=None, metavar="SECONDS",
        help="Ignore the video after this time. Default: until the end.",
    )

    # ---- Cropping -------------------------------------------------------------------
    parser.add_argument(
        "--crop-top", type=int, default=None, metavar="PX",
        help="Pixels to remove from the TOP of each frame (status bar). "
             "Default: auto-detected. Pass 0 to force no top crop.",
    )
    parser.add_argument(
        "--crop-bottom", type=int, default=None, metavar="PX",
        help="Pixels to remove from the BOTTOM of each frame (home indicator / tab bar). "
             "Default: auto-detected. Pass 0 to force no bottom crop.",
    )
    parser.add_argument(
        "--crop-left", type=int, default=0, metavar="PX",
        help="Pixels to remove from the LEFT edge of each frame.",
    )
    parser.add_argument(
        "--crop-right", type=int, default=0, metavar="PX",
        help="Pixels to remove from the RIGHT edge of each frame.",
    )
    parser.add_argument(
        "--no-auto-crop", action="store_true",
        help="Disable automatic top/bottom bar detection (unset --crop-* sides become 0).",
    )
    parser.add_argument(
        "--keep-chrome", action=argparse.BooleanOptionalAction, default=True,
        help="Put the cropped top bar (status bar + app header) back above the stitched "
             "image and the bottom bar below it. --no-keep-chrome outputs only the "
             "scrolled content.",
    )

    # ---- Matching -------------------------------------------------------------------
    parser.add_argument(
        "--min-confidence", type=float, default=0.5, metavar="0-1",
        help="Minimum match confidence (correlation over the overlapping area) to accept "
             "a frame. Lower if frames are dropped; raise if seams are misaligned.",
    )
    parser.add_argument(
        "--strip-height", type=int, default=150, metavar="PX",
        help="Height (full-resolution px) of the textured bands used to propose "
             "candidate offsets between frames.",
    )
    parser.add_argument(
        "--max-diff", type=float, default=8.0, metavar="0-255",
        help="Maximum mean grayscale difference over the overlap for a match to be "
             "accepted. Rejects dimmed/overlaid frames (control center, popups). Raise if "
             "frames are still rejected (e.g. 12).",
    )
    parser.add_argument(
        "--keyframe-step", type=float, default=0.4, metavar="FRACTION",
        help="Content movement (fraction of visible height) that triggers a new keyframe. "
             "Must be between 0.05 and 0.7.",
    )

    # ---- Composition ----------------------------------------------------------------
    parser.add_argument(
        "--blend-px", type=int, default=10, metavar="PX",
        help="Height of the cross-fade at each seam. 0 disables blending.",
    )
    parser.add_argument(
        "--show-seams", action="store_true",
        help="Draw a thin red line at each seam (debugging aid).",
    )

    # ---- Output ---------------------------------------------------------------------
    out = parser.add_argument_group(
        "output",
        "Default: <YYYYMMDDHHMM>.png in the current directory. Existing files are never "
        "overwritten unless --overwrite is given (-2, -3 ... is appended instead).",
    )
    out.add_argument(
        "-o", "--output", default=None, metavar="NAME_OR_PATH",
        help="File name (\"chat\" -> chat.png in --output-dir) or path "
             "(\"~/Desktop/chat.png\"). .png is added unless the name ends in .png. "
             "Default: a timestamp.",
    )
    out.add_argument(
        "-d", "--output-dir", default=None, metavar="DIR",
        help="Folder for the image (created if missing). Default: current directory.",
    )
    out.add_argument(
        "--overwrite", action="store_true",
        help="Replace an existing file instead of appending -2, -3 ...",
    )
    parser.add_argument("--verbose", action="store_true", help="Print per-frame tracking details.")

    args = parser.parse_args(argv)

    # ---- Validation -----------------------------------------------------------------
    for flag in ("crop_top", "crop_bottom", "crop_left", "crop_right"):
        v = getattr(args, flag)
        if v is not None and v < 0:
            parser.error(f"--{flag.replace('_', '-')} must be >= 0")
    if args.interval < 0:
        parser.error("--interval must be >= 0")
    if not 0.0 <= args.min_confidence <= 1.0:
        parser.error("--min-confidence must be between 0 and 1")
    if args.strip_height < 8:
        parser.error("--strip-height must be at least 8")
    if args.blend_px < 0:
        parser.error("--blend-px must be >= 0")
    if args.max_diff <= 0:
        parser.error("--max-diff must be > 0")
    if not 0.05 <= args.keyframe_step <= 0.7:
        parser.error("--keyframe-step must be between 0.05 and 0.7")
    if args.end is not None and args.end <= args.start:
        parser.error("--end must be greater than --start")
    if args.output is not None:
        if not args.output.strip() or args.output.endswith(("/", "\\")):
            parser.error("--output must be a file name or file path, not a folder (use --output-dir)")
        if args.output_dir and Path(args.output).parent != Path("."):
            parser.error("--output already includes a folder; don't combine it with --output-dir")
    if not Path(args.input).expanduser().is_file():
        parser.error(f"input file not found: {args.input}")
    return args


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------------------------------
# Video reading
# ---------------------------------------------------------------------------------------

@dataclass
class VideoInfo:
    width: int
    height: int
    fps: float
    frame_count: int

    @property
    def duration(self) -> float:
        return self.frame_count / self.fps if self.fps > 0 else 0.0


def probe_video(path: str) -> VideoInfo:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        sys.exit(f"Error: could not open video file '{path}'")
    info = VideoInfo(
        width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        fps=float(cap.get(cv2.CAP_PROP_FPS) or 0.0),
        frame_count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0),
    )
    cap.release()
    return info


def iter_frames(
    path: str, interval: float, start: float, end: float | None, every_nth: int = 1
) -> Iterator[tuple[float, np.ndarray]]:
    """
    Yield (timestamp_seconds, BGR frame) for the sampled frames.

    Uses the real per-frame timestamps, because iPhone recordings have a variable frame
    rate. grab() is used for frames that are skipped, so they are never converted.
    """
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        sys.exit(f"Error: could not open video file '{path}'")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    idx = -1
    next_t = start
    try:
        while True:
            if not cap.grab():
                break
            idx += 1
            t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
            if t <= 0 and idx > 0:  # some backends don't report timestamps
                t = idx / fps
            if t + 1e-6 < start:
                continue
            if end is not None and t > end + 1e-6:
                break
            if every_nth > 1 and idx % every_nth:
                continue
            if interval > 0:
                if t + 1e-6 < next_t:
                    continue
                while next_t <= t + 1e-6:
                    next_t += interval
            ok, frame = cap.retrieve()
            if ok and frame is not None:
                yield t, frame
    finally:
        cap.release()


# ---------------------------------------------------------------------------------------
# Image helpers
# ---------------------------------------------------------------------------------------

@dataclass
class Crop:
    top: int
    bottom: int
    left: int
    right: int

    def apply(self, frame: np.ndarray) -> np.ndarray:
        h, w = frame.shape[:2]
        return frame[self.top : h - self.bottom, self.left : w - self.right]

    def header(self, frame: np.ndarray) -> np.ndarray:
        w = frame.shape[1]
        return frame[: self.top, self.left : w - self.right]

    def footer(self, frame: np.ndarray) -> np.ndarray:
        h, w = frame.shape[:2]
        return frame[h - self.bottom :, self.left : w - self.right]


def small_gray(img_bgr: np.ndarray, scale: float) -> np.ndarray:
    g = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    if scale < 1.0:
        g = cv2.resize(g, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return g.astype(np.float32)


def overlap(ref: np.ndarray, cur: np.ndarray, dy: int) -> tuple[np.ndarray, np.ndarray]:
    """
    Overlapping regions of ref and cur when content has moved UP by dy rows, i.e. row r
    of `cur` shows the same content as row r+dy of `ref`. dy < 0 means it moved down.
    """
    h = ref.shape[0]
    if dy >= 0:
        return ref[dy:], cur[: h - dy]
    return ref[: h + dy], cur[-dy:]


def mean_abs_diff(a: np.ndarray, b: np.ndarray) -> float:
    return float(cv2.norm(a, b, cv2.NORM_L1)) / a.size


def overlap_confidence(a: np.ndarray, b: np.ndarray, mad: float) -> float:
    """Normalized cross-correlation of two equally sized regions, in [0, 1]."""
    sa, sb = float(a.std()), float(b.std())
    if sa < 2.0 or sb < 2.0:
        # Essentially blank overlap: correlation is meaningless, so judge on difference.
        return 1.0 if mad < 3.0 else 0.0
    ncc = float(((a - a.mean()) * (b - b.mean())).mean() / (sa * sb))
    return max(0.0, min(1.0, ncc))


def informative_rows(ref: np.ndarray, cur: np.ndarray) -> np.ndarray:
    """
    Boolean mask over the rows of `cur` that say something about how far the page moved:
      * blank rows (plain background) are left out: they match any offset equally well;
      * sticky rows (a pinned ad, a section header, a floating button) that stayed put
        while the page scrolled are left out: they aren't part of the scrolling page.
        This only applies when most of the frame did move, so a frame that genuinely
        didn't move is still recognized as such.
    """
    textured = cur.std(axis=1) >= MIN_ROW_TEXTURE
    still = np.abs(cur - ref).mean(axis=1) < STICKY_ROW_DIFF
    if not textured.any():
        return textured
    page_moved = (~still[textured]).mean() >= 1.0 - STICKY_MAX_FRAC
    return textured & ~still if page_moved else textured


def masked_score(
    ref: np.ndarray, cur: np.ndarray, dy: int, use: np.ndarray, robust: bool = False
) -> tuple[float, np.ndarray, np.ndarray]:
    """
    Mean absolute difference over the overlap at offset dy, counting only the rows of
    `cur` selected by `use`. Returns (score, ref rows, cur rows) for the rows counted.

    robust=False is used to CHOOSE the offset: every informative row counts, which is
    what tells apart similar-looking content (repeated chat bubbles, list rows).
    robust=True is used to ACCEPT a chosen offset: only the best-matching
    ROBUST_KEEP_FRAC of rows count, so a localized change (a playing video ad, an
    animated GIF) doesn't get a correct match rejected.
    """
    a, b = overlap(ref, cur, dy)
    rows = use[max(0, -dy) : max(0, -dy) + len(b)]
    if rows.sum() < max(4, 0.05 * len(use)):  # (almost) nothing informative: use every row
        rows = np.ones_like(rows)
    a, b = a[rows], b[rows]
    per_row = np.abs(a - b).mean(axis=1)
    if not robust:
        return float(per_row.mean()), a, b
    keep = max(1, int(math.ceil(len(per_row) * ROBUST_KEEP_FRAC)))
    if keep < len(per_row):
        best = np.argpartition(per_row, keep - 1)[:keep]
        best.sort()
        return float(per_row[best].mean()), a[best], b[best]
    return float(per_row.mean()), a, b


# ---------------------------------------------------------------------------------------
# Auto-crop: find the bars at the top/bottom of the screen
# ---------------------------------------------------------------------------------------
#
# Two kinds of bar are detected:
#   * Opaque bars (classic status bar / nav bar / tab bar): rows that stay the same
#     while the page scrolls.
#   * Translucent "glass" bars (iOS 26 style status bar, header and floating tab bar):
#     the page keeps scrolling visibly *behind* them, blurred, so they are never still.
#     They are found because they don't move *with* the page: the scroll is measured
#     from the middle of the screen, and edge rows that don't follow it are bars.

def _edge_extent(chrome: np.ndarray, limit: int, max_gap: int) -> int:
    """
    Walk inward from index 0 and return how many rows to crop: up to and including the
    last chrome row, allowing gaps of at most max_gap non-chrome rows (e.g. the strip of
    page visible between a floating tab bar and the screen edge).
    """
    extent, gap = 0, 0
    for r in range(min(limit, len(chrome))):
        if chrome[r]:
            extent, gap = r + 1, 0
        else:
            gap += 1
            if gap > max_gap:
                break
    return extent


def detect_bars(
    path: str, info: VideoInfo, crop_lr: tuple[int, int], start: float, end: float | None
) -> tuple[int, int] | None:
    """
    Return (top_px, bottom_px) to crop, or None if the video doesn't contain enough
    scrolling to tell.
    """
    total = info.frame_count
    if info.fps > 0 and total > 0:
        t_end = min(end, info.duration) if end is not None else info.duration
        total = max(1, int((t_end - start) * info.fps))
    every_nth = max(1, total // AUTO_CROP_SAMPLES)

    left, right = crop_lr
    scale = None
    prev = None
    change = valid = bad = None
    moving_pairs = 0
    for _, frame in iter_frames(path, 0.0, start, end, every_nth=every_nth):
        frame = frame[:, left : frame.shape[1] - right]
        if scale is None:
            scale = min(1.0, 270.0 / frame.shape[1])
        g = small_gray(frame, scale)
        hs = g.shape[0]
        if change is None:
            change = np.zeros(hs, np.int32)
            valid = np.zeros(hs, np.int32)
            bad = np.zeros(hs, np.int32)
        if prev is not None:
            row_changed = (np.abs(g - prev) > 12.0).mean(axis=1) > 0.04
            if row_changed.mean() > 0.30:  # the screen was clearly scrolling here
                moving_pairs += 1
                change += row_changed

                # How far did the page move? Measure it in the middle of the screen,
                # which is always page content.
                a0, a1 = int(hs * 0.30), int(hs * 0.60)
                res = cv2.matchTemplate(prev, g[a0:a1], cv2.TM_CCOEFF_NORMED).ravel()
                y = int(np.argmax(res))
                dy = y - a0
                if res[y] >= 0.90 and 2 <= abs(dy) <= hs * 0.25:
                    # Which rows of this frame did NOT follow that movement?
                    p_ov, c_ov = overlap(prev, g, dy)
                    resid = np.abs(p_ov - c_ov).mean(axis=1)
                    rows = np.arange(len(resid)) + max(0, -dy)
                    valid[rows] += 1
                    bad[rows] += resid > BAR_RESIDUAL
        prev = g

    if moving_pairs < 4 or change is None or scale is None:
        return None

    static = (change / moving_pairs) <= STATIC_ROW_MAX_CHANGE_RATE
    not_following = (valid >= 3) & (bad >= BAR_MIN_BAD_RATE * np.maximum(valid, 1))
    chrome = static | not_following

    hs = len(chrome)
    limit = int(hs * AUTO_CROP_MAX_FRAC)
    max_gap = max(1, int(hs * BAR_MAX_GAP_FRAC))
    top = _edge_extent(chrome, limit, max_gap)
    bottom = _edge_extent(chrome[::-1], limit, max_gap)

    # Back to full resolution, rounding outward by one small row (cropping a couple of
    # extra pixels is harmless; leaving a sliver of a bar is not).
    pad = math.ceil(1.0 / scale)
    cap = int(info.height * AUTO_CROP_MAX_FRAC)
    top_px = min(math.ceil(top / scale) + pad, cap) if top else 0
    bot_px = min(math.ceil(bottom / scale) + pad, cap) if bottom else 0
    return top_px, bot_px


# ---------------------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------------------

@dataclass
class Match:
    dy: int  # in small-image rows; content moved UP by dy (negative = scrolled back up)
    confidence: float
    mad: float


class Matcher:
    """Estimates vertical content shift between two small grayscale frames."""

    def __init__(self, small_h: int, band_h: int):
        self.h = small_h
        self.band_h = max(6, min(band_h, small_h // 3))
        self.min_overlap = max(self.band_h, int(small_h * MIN_OVERLAP_FRAC))
        self.max_dy = small_h - self.min_overlap

    def _textured_bands(self, cur: np.ndarray) -> list[int]:
        """Start rows of the most textured band in each third of the frame."""
        bh = self.band_h
        starts = np.arange(0, self.h - bh + 1, max(1, bh // 2))
        if len(starts) == 0:
            return []
        rm = cur.mean(axis=1, dtype=np.float64)
        rs = (cur.astype(np.float64) ** 2).mean(axis=1)
        c1 = np.concatenate([[0.0], np.cumsum(rm)])
        c2 = np.concatenate([[0.0], np.cumsum(rs)])
        mean = (c1[starts + bh] - c1[starts]) / bh
        var = (c2[starts + bh] - c2[starts]) / bh - mean**2
        std = np.sqrt(np.maximum(var, 0.0))
        centers = starts + bh / 2
        bands = []
        for k in range(3):
            m = (centers >= k * self.h / 3) & (centers < (k + 1) * self.h / 3)
            if m.any():
                i = int(np.argmax(np.where(m, std, -1.0)))
                if std[i] >= MIN_BAND_TEXTURE:
                    bands.append(int(starts[i]))
        return bands

    def estimate(self, ref: np.ndarray, cur: np.ndarray, predicted: float | None) -> Match:
        use = informative_rows(ref, cur)
        score = lambda d: masked_score(ref, cur, d, use)[0]  # noqa: E731
        candidates: set[int] = {0}
        if predicted is not None:
            candidates.add(int(round(predicted)))

        # 1. Propose offsets from textured bands of `cur` located inside `ref`.
        for r in self._textured_bands(cur):
            tmpl = cur[r : r + self.band_h]
            res = cv2.matchTemplate(ref, tmpl, cv2.TM_CCOEFF_NORMED).ravel()
            res = np.nan_to_num(res, nan=-1.0)
            taken: list[int] = []
            for y in np.argsort(res)[::-1][:20]:
                if all(abs(int(y) - t) > 2 for t in taken):
                    taken.append(int(y))
                    candidates.add(int(y) - r)
                if len(taken) == 3:
                    break

        candidates = {d for d in candidates if abs(d) <= self.max_dy}

        # 2. Score every candidate on the full overlap; break near-ties by predicted speed.
        scored = sorted((score(d), d) for d in candidates)
        best_mad = scored[0][0]
        near = [d for m, d in scored if m <= best_mad * 1.05 + 0.25]
        anchor = predicted if predicted is not None else scored[0][1]
        dy = min(near, key=lambda d: abs(d - anchor))

        # 3. Hill-climb a couple of rows (the predicted candidate may be off by one).
        cur_mad = score(dy)
        for _ in range(4):
            moved = False
            for step in (-1, 1):
                d2 = dy + step
                if abs(d2) <= self.max_dy:
                    m2 = score(d2)
                    if m2 < cur_mad - 1e-6:
                        dy, cur_mad, moved = d2, m2, True
            if not moved:
                break

        cur_mad, a, b = masked_score(ref, cur, dy, use, robust=True)
        return Match(dy=dy, confidence=overlap_confidence(a, b, cur_mad), mad=cur_mad)


def refine_full_res(ref_bgr: np.ndarray, cur_bgr: np.ndarray, guess: int, radius: int) -> int:
    """Exact integer offset at full resolution, searching guess ± radius."""
    ref = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    cur = cv2.cvtColor(cur_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    use = informative_rows(ref, cur)
    h = ref.shape[0]
    best, best_mad = guess, float("inf")
    for d in range(guess - radius, guess + radius + 1):
        if abs(d) >= h - 8:
            continue
        m = masked_score(ref, cur, d, use)[0]
        if m < best_mad:
            best, best_mad = d, m
    return best


# ---------------------------------------------------------------------------------------
# Tracking
# ---------------------------------------------------------------------------------------

@dataclass
class Frame:
    t: float
    image: np.ndarray        # cropped BGR, full resolution
    small: np.ndarray        # small grayscale float32 copy used for tracking
    header: np.ndarray       # cropped-off top bar (for --keep-chrome)
    footer: np.ndarray       # cropped-off bottom bar (for --keep-chrome)


@dataclass
class Keyframe:
    frame: Frame
    pos: int                 # content-space y (full-res px) of the frame's top row
    order: int               # creation order, used to prefer newer frames on overlap


@dataclass
class Segment:
    keyframes: list[Keyframe] = field(default_factory=list)
    tracked_frames: int = 0
    t_first: float = 0.0
    t_last: float = 0.0

    @property
    def span(self) -> int:
        ps = [k.pos for k in self.keyframes]
        return max(ps) - min(ps) if ps else 0


class Tracker:
    def __init__(self, frame_h: int, scale: float, small_h: int, args: argparse.Namespace):
        self.h = frame_h
        self.scale = scale
        self.matcher = Matcher(small_h, int(round(args.strip_height * scale)))
        self.min_conf = args.min_confidence
        self.max_diff = args.max_diff
        self.step_px = args.keyframe_step * frame_h
        self.refine_radius = math.ceil(1.0 / scale) + 1
        self.verbose = args.verbose

        self.segments: list[Segment] = []
        self.seg: Segment | None = None
        self.key: Keyframe | None = None
        self.order = 0

        self.prev_small: np.ndarray | None = None
        self.est_pos = 0.0           # estimated position of the latest tracked frame
        self.est_t = 0.0
        self.velocity = 0.0          # px per second, full resolution
        self.last_good: tuple[Frame, int] | None = None  # (frame, small dy vs key), not yet a keyframe
        self.fails = 0
        self.fail_buf: list[Frame] = []  # the frames of the current failure streak

        self.stats = {"frames": 0, "duplicates": 0, "rejected": 0, "lost": 0, "relocated": 0,
                      "merged": 0}

    # -- keyframe bookkeeping ---------------------------------------------------------

    def _add_keyframe(self, frame: Frame, pos: int) -> Keyframe:
        kf = Keyframe(frame=frame, pos=pos, order=self.order)
        self.order += 1
        assert self.seg is not None
        self.seg.keyframes.append(kf)
        self.key = kf
        return kf

    def _promote(self, frame: Frame, small_dy: int) -> None:
        assert self.key is not None
        guess = int(round(small_dy / self.scale))
        d = refine_full_res(self.key.frame.image, frame.image, guess, self.refine_radius)
        kf = self._add_keyframe(frame, self.key.pos + d)
        self.est_pos = float(kf.pos)
        self.last_good = None
        if self.verbose:
            log(f"    keyframe #{kf.order} at y={kf.pos} (t={frame.t:.2f}s)")

    def _flush_last_good(self) -> None:
        """Keep the last tracked frame if it shows anything beyond the current keyframe."""
        if self.last_good is not None:
            frame, small_dy = self.last_good
            if abs(small_dy) / self.scale >= 4:
                self._promote(frame, small_dy)
            self.last_good = None

    def _start_segment(self, frame: Frame) -> None:
        self.seg = Segment(t_first=frame.t, t_last=frame.t)
        self.segments.append(self.seg)
        self._add_keyframe(frame, 0)
        self.seg.tracked_frames = 1
        self.est_pos, self.est_t, self.velocity = 0.0, frame.t, 0.0
        self.prev_small = frame.small
        self.fails = 0
        self.fail_buf = []

    def _good(self, m: Match) -> bool:
        return m.confidence >= self.min_conf and m.mad <= self.max_diff

    # -- main entry -------------------------------------------------------------------

    def feed(self, frame: Frame) -> None:
        self.stats["frames"] += 1
        self._process(frame)

    def _process(self, frame: Frame) -> None:
        if self.key is None:
            self._start_segment(frame)
            return

        if self.prev_small is not None and mean_abs_diff(frame.small, self.prev_small) < DUPLICATE_FRAME_MAD:
            self.stats["duplicates"] += 1
            self.velocity = 0.0
            self.est_t = frame.t
            return
        self.prev_small = frame.small

        dt = max(frame.t - self.est_t, 1e-3)
        predicted = (self.est_pos + self.velocity * dt - self.key.pos) * self.scale
        m = self.matcher.estimate(self.key.frame.small, frame.small, predicted)

        if not self._good(m):
            self.stats["rejected"] += 1
            self.fails += 1
            self.fail_buf.append(frame)
            if self.verbose:
                log(f"  t={frame.t:7.2f}s  rejected (confidence {m.confidence:.2f}, diff {m.mad:.1f})")
            if (self.fails >= LOST_AFTER_FAILS
                    and frame.t - self.fail_buf[0].t >= LOST_AFTER_SECONDS):
                self._handle_lost(frame)
            return

        self._accept(frame, m)

    def _accept(self, frame: Frame, m: Match) -> None:
        assert self.key is not None and self.seg is not None
        self.fails = 0
        self.fail_buf = []
        self.seg.tracked_frames += 1
        self.seg.t_last = frame.t
        new_pos = self.key.pos + m.dy / self.scale
        dt = max(frame.t - self.est_t, 1e-3)
        inst_v = (new_pos - self.est_pos) / dt
        self.velocity = 0.5 * self.velocity + 0.5 * inst_v  # light smoothing
        self.est_pos, self.est_t = new_pos, frame.t
        if self.verbose:
            log(f"  t={frame.t:7.2f}s  y≈{new_pos:8.1f}  conf {m.confidence:.2f}  diff {m.mad:.1f}")

        if abs(m.dy) / self.scale >= self.step_px:
            self._promote(frame, m.dy)
        else:
            self.last_good = (frame, m.dy)

    def _handle_lost(self, frame: Frame) -> None:
        """Tracking lost: keep what we have, then try to re-find our place or start over."""
        assert self.seg is not None
        self._flush_last_good()

        # Try every keyframe of the current segment, newest first.
        best: tuple[Keyframe, Match] | None = None
        for kf in reversed(self.seg.keyframes[-40:]):
            m = self.matcher.estimate(kf.frame.small, frame.small, None)
            if self._good(m) and (best is None or m.confidence > best[1].confidence):
                best = (kf, m)
        if best is not None:
            self.stats["relocated"] += 1
            self.key = best[0]
            self.est_pos, self.est_t, self.velocity = float(self.key.pos), frame.t, 0.0
            if self.verbose:
                log(f"  t={frame.t:7.2f}s  tracking recovered against keyframe #{self.key.order}")
            self._accept(frame, best[1])
            return

        # Start a new segment at the FIRST frame of the failure streak (not the current
        # one) so nothing between the loss and now is thrown away, then replay the rest.
        self.stats["lost"] += 1
        replay = self.fail_buf
        if self.verbose:
            log(f"  t={frame.t:7.2f}s  tracking lost; new segment from t={replay[0].t:.2f}s")
        self._start_segment(replay[0])
        for f in replay[1:]:
            self._process(f)

    def finish(self) -> list[Segment]:
        if self.seg is not None:
            self._flush_last_good()
        return self.segments

    # -- re-joining segments ----------------------------------------------------------

    def link_segments(self, segments: list[Segment]) -> list[Segment]:
        """
        Merge each segment into an earlier one when its content can be found there.

        A segment starts when tracking was lost (a popup, a long-loading image, ...).
        Usually the page is the same before and after, so the new segment's keyframes
        can be located among the earlier segment's keyframes; then it is shifted into
        the same coordinates and merged, instead of being joined with a divider line.
        """
        groups = [segments[0]]
        for seg in segments[1:]:
            for g in reversed(groups):
                if self._merge_into(g, seg):
                    self.stats["merged"] += 1
                    break
            else:
                groups.append(seg)
        return groups

    def _merge_into(self, g: Segment, seg: Segment) -> bool:
        best: tuple[Keyframe, Keyframe, Match] | None = None
        for ks in seg.keyframes[:LINK_TRY_KEYFRAMES]:
            for kg in g.keyframes:
                m = self.matcher.estimate(kg.frame.small, ks.frame.small, None)
                if self._good(m) and (best is None or m.mad < best[2].mad):
                    best = (kg, ks, m)
        if best is None:
            return False
        kg, ks, m = best
        d = refine_full_res(kg.frame.image, ks.frame.image, int(round(m.dy / self.scale)), self.refine_radius)
        shift = kg.pos + d - ks.pos

        # Keep only the new keyframes that agree with the earlier segment where they
        # overlap it. The first frame of a segment is, by definition, one that failed to
        # match (e.g. the image was still blank), so it is often dropped here.
        kept = 0
        for k in seg.keyframes:
            new_pos = k.pos + shift
            near = min(g.keyframes, key=lambda x: abs(x.pos - new_pos))
            gap = new_pos - near.pos
            if abs(gap) < self.h * (1 - MIN_OVERLAP_FRAC):
                m2 = self.matcher.estimate(near.frame.small, k.frame.small, gap * self.scale)
                if not self._good(m2) or abs(m2.dy / self.scale - gap) > 2 / self.scale + 2:
                    continue
            k.pos = new_pos
            g.keyframes.append(k)
            kept += 1
        g.tracked_frames += seg.tracked_frames
        g.t_last = max(g.t_last, seg.t_last)
        if self.verbose:
            log(f"  merged a segment (t={seg.t_first:.2f}s) back in at y={shift}; "
                f"kept {kept}/{len(seg.keyframes)} keyframes")
        return True


# ---------------------------------------------------------------------------------------
# Composition
# ---------------------------------------------------------------------------------------

def compose_segment(seg: Segment, frame_h: int, blend_px: int, show_seams: bool) -> np.ndarray:
    """Lay out a segment's keyframes; each row comes from the keyframe centered nearest it."""
    kfs = sorted(seg.keyframes, key=lambda k: (k.pos, k.order))

    # De-duplicate keyframes that sit at (almost) the same position (from scrolling back
    # and forth). The newer one wins.
    dedupe = max(2, int(frame_h * DEDUPE_FRAC))
    kept: list[Keyframe] = []
    for kf in kfs:
        if kept and kf.pos - kept[-1].pos < dedupe:
            if kf.order > kept[-1].order:
                kept[-1] = kf
        else:
            kept.append(kf)

    top = kept[0].pos
    total_h = kept[-1].pos + frame_h - top
    w = kept[0].frame.image.shape[1]
    canvas = np.zeros((total_h, w, 3), dtype=np.uint8)

    n = len(kept)
    bounds = [top]
    for i in range(n - 1):
        c0 = kept[i].pos + frame_h / 2
        c1 = kept[i + 1].pos + frame_h / 2
        bounds.append(int(round((c0 + c1) / 2)))
    bounds.append(top + total_h)

    for i, kf in enumerate(kept):
        y0, y1 = bounds[i], bounds[i + 1]
        if y1 > y0:
            canvas[y0 - top : y1 - top] = kf.frame.image[y0 - kf.pos : y1 - kf.pos]

    # Cross-fade across each seam. Both frames cover the blend zone, as long as it stays
    # inside the overlap.
    half = blend_px // 2
    for i in range(1, n):
        if half <= 0:
            break
        b = bounds[i]
        a_kf, b_kf = kept[i - 1], kept[i]
        lo = max(b - half, b_kf.pos)
        hi = min(b + half, a_kf.pos + frame_h)
        if hi - lo < 2:
            continue
        a_rows = a_kf.frame.image[lo - a_kf.pos : hi - a_kf.pos].astype(np.float32)
        b_rows = b_kf.frame.image[lo - b_kf.pos : hi - b_kf.pos].astype(np.float32)
        alpha = np.linspace(0.0, 1.0, hi - lo, dtype=np.float32)[:, None, None]
        canvas[lo - top : hi - top] = (a_rows * (1 - alpha) + b_rows * alpha + 0.5).astype(np.uint8)

    if show_seams:
        for b in bounds[1:-1]:
            canvas[b - top] = (0, 0, 255)

    return canvas


def select_segments(segments: list[Segment], frame_h: int) -> list[Segment]:
    real = [s for s in segments
            if s.span >= frame_h * MIN_SEGMENT_SPAN_FRAC
            and s.tracked_frames >= MIN_SEGMENT_FRAMES
            and s.t_last - s.t_first >= MIN_SEGMENT_SECONDS]
    if real:
        return real
    # No scrolling at all: return the single longest-tracked view.
    return [max(segments, key=lambda s: s.tracked_frames)]


# ---------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------

def resolve_output_path(args: argparse.Namespace) -> Path:
    """
    Folder: the folder part of --output if it has one, else --output-dir, else the cwd.
    Name:   the file part of --output (".png" added unless it already ends in .png), else a
            timestamp <YYYYMMDDHHMM>.png.
    Unless --overwrite is given, an existing file is never replaced: -2, -3 ... is
    appended to the name instead.
    """
    if args.output:
        given = Path(args.output.strip()).expanduser()
        folder = given.parent if given.parent != Path(".") else None
        name = given.name if given.suffix.lower() == ".png" else given.name + ".png"
    else:
        folder = None
        name = datetime.now().strftime("%Y%m%d%H%M") + ".png"
    if folder is None:
        folder = Path(args.output_dir).expanduser() if args.output_dir else Path.cwd()
    folder = folder.resolve()

    path = folder / name
    if not args.overwrite:
        stem, suffix = Path(name).stem, Path(name).suffix
        n = 2
        while path.exists():
            path = folder / f"{stem}-{n}{suffix}"
            n += 1
    if path.is_dir():
        sys.exit(f"Error: output path '{path}' is a folder.")
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        sys.exit(f"Error: can't create output folder '{folder}': {e.strerror}")
    return path


def save_png(img_bgr: np.ndarray, path: Path) -> None:
    ok, buf = cv2.imencode(".png", img_bgr, [cv2.IMWRITE_PNG_COMPRESSION, 6])
    if not ok:
        sys.exit("Error: PNG encoding failed.")
    path.write_bytes(buf.tobytes())


# ---------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    path = str(Path(args.input).expanduser())
    out = resolve_output_path(args)  # resolved up front so a bad path fails fast
    log(f"Output will be saved to: {out}")

    info = probe_video(path)
    log(f"Video: {info.width}x{info.height}, {info.frame_count} frames @ {info.fps:.2f} fps "
        f"(~{info.duration:.1f}s)")

    # ---- Decide the crop --------------------------------------------------------------
    top, bottom = args.crop_top, args.crop_bottom
    if (top is None or bottom is None) and not args.no_auto_crop:
        log("Detecting top/bottom bars (status bar, header, tab bar) ...")
        detected = detect_bars(path, info, (args.crop_left, args.crop_right), args.start, args.end)
        if detected is None:
            log("  Not enough scrolling to detect bars; no automatic crop applied.")
            detected = (0, 0)
        else:
            log(f"  Detected top bar {detected[0]} px, bottom bar {detected[1]} px")
        top = detected[0] if top is None else top
        bottom = detected[1] if bottom is None else bottom
    crop = Crop(top or 0, bottom or 0, args.crop_left, args.crop_right)

    vis_h = info.height - crop.top - crop.bottom
    vis_w = info.width - crop.left - crop.right
    if vis_h < 50 or vis_w < 50:
        sys.exit(f"Error: crop leaves only {vis_w}x{vis_h} px of the {info.width}x{info.height} frame.")
    log(f"Cropping each frame: top={crop.top} bottom={crop.bottom} left={crop.left} right={crop.right} "
        f"-> {vis_w}x{vis_h}")

    # ---- Track ------------------------------------------------------------------------
    scale = min(1.0, TRACK_WIDTH / vis_w)
    tracker: Tracker | None = None
    sampling = "every frame" if args.interval == 0 else f"every {args.interval}s"
    log(f"Tracking ({sampling}) ...")
    last_report = 0.0
    for t, raw in iter_frames(path, args.interval, args.start, args.end):
        img = crop.apply(raw)
        frame = Frame(
            t=t,
            image=np.ascontiguousarray(img),
            small=small_gray(img, scale),
            header=crop.header(raw).copy(),
            footer=crop.footer(raw).copy(),
        )
        if tracker is None:
            tracker = Tracker(vis_h, scale, frame.small.shape[0], args)
        tracker.feed(frame)
        if not args.verbose and info.duration and t - last_report >= 5.0:
            last_report = t
            log(f"  {t:6.1f}s / {info.duration:.1f}s")

    if tracker is None:
        sys.exit("Error: no frames were read from the video (check --start/--end).")
    segments = tracker.finish()
    s = tracker.stats
    log(f"Processed {s['frames']} frames: {s['duplicates']} unchanged, {s['rejected']} rejected, "
        f"{s['relocated']} recoveries, {s['lost']} tracking losses")

    # ---- Compose ----------------------------------------------------------------------
    chosen = select_segments(segments, vis_h)
    dropped = len(segments) - len(chosen)
    if dropped:
        log(f"Discarded {dropped} segment(s) with no real scrolling (e.g. control center / transitions).")
    if len(chosen) > 1:
        chosen = tracker.link_segments(chosen)
        if tracker.stats["merged"]:
            log(f"Re-joined {tracker.stats['merged']} segment(s) after a tracking loss "
                f"(e.g. a popup or a slow-loading image).")
    if len(chosen) > 1:
        log(f"WARNING: tracking could not be recovered {len(chosen) - 1} time(s). The output contains "
            f"{len(chosen)} separately stitched parts separated by magenta lines. Content near those "
            f"lines may be missing or repeated. Try --min-confidence 0.3, --interval 0, or a slower scroll.")

    parts = [compose_segment(seg, vis_h, args.blend_px, args.show_seams) for seg in chosen]
    pieces: list[np.ndarray] = []
    for i, p in enumerate(parts):
        if i:
            pieces.append(np.full((SEGMENT_DIVIDER_PX, vis_w, 3), SEGMENT_DIVIDER_COLOR, dtype=np.uint8))
        pieces.append(p)

    if args.keep_chrome:
        first = min(chosen[0].keyframes, key=lambda k: k.pos).frame
        last = max(chosen[-1].keyframes, key=lambda k: k.pos).frame
        if first.header.size:
            pieces.insert(0, first.header)
        if last.footer.size:
            pieces.append(last.footer)

    stitched = np.vstack(pieces)
    h, w = stitched.shape[:2]
    n_kf = sum(len(seg.keyframes) for seg in chosen)
    log(f"Stitched {n_kf} keyframes -> {w} x {h} px")

    save_png(stitched, out)
    log(f"Saved: {out}")


if __name__ == "__main__":
    main()
