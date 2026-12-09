"""
Synthetic screen recordings with a known answer.

Each scenario draws a tall "page" (the ground truth), then renders a video of a phone
screen scrolling through it, with whatever UI the scenario calls for (opaque or glass
bars, a control-center swipe, a sticky animated banner, ...). Because the page is known
exactly, a test can check the stitched output row-for-row instead of just "it ran".

Everything is generated from a fixed random seed, so runs are reproducible.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

W, H = 590, 1280          # phone screen size in the synthetic videos
FPS = 60
STATUS, NAV, HOME = 60, 90, 40         # opaque bar heights (top = STATUS + NAV)
GLASS_TOP = 150                        # translucent top bar height
PILL_TOP, PILL_BOTTOM = H - 130, H - 30  # floating tab-bar pill rows
WORDS = "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor".split()


# ---------------------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------------------

def chat_page(height: int, seed: int, repetitive: bool = False) -> np.ndarray:
    """A chat-like page: bubbles of text, blank gaps and photo blocks.

    repetitive=True uses the same text in every bubble, the hardest case for matching.
    """
    rng = np.random.default_rng(seed)
    page = np.full((height, W, 3), 250, np.uint8)
    y = 20
    while y < height - 420:
        kind = rng.integers(0, 10)
        if kind < 6 or repetitive and kind < 9:
            left = rng.integers(0, 2) == 0
            bw = int(rng.integers(200, 420))
            bh = int(rng.integers(50, 140))
            x0 = 20 if left else W - 20 - bw
            cv2.rectangle(page, (x0, y), (x0 + bw, y + bh),
                          (235, 235, 235) if left else (250, 140, 40), -1)
            for ly in range(y + 30, y + bh - 5, 28):
                txt = "ok see you soon" if repetitive else " ".join(rng.choice(WORDS, 3))
                cv2.putText(page, txt, (x0 + 12, ly), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
            y += bh + int(rng.integers(10, 30))
        elif kind < 8:
            y += int(rng.integers(100, 300))  # blank gap
        else:
            ph = int(rng.integers(150, 300))
            small = rng.integers(0, 255, (ph // 10, (W - 80) // 10, 3), dtype=np.uint8)
            page[y : y + ph, 40 : W - 40] = cv2.resize(small, (W - 80, ph), interpolation=cv2.INTER_CUBIC)
            y += ph + 20
    return page


# ---------------------------------------------------------------------------------------
# Scroll trajectories (content position of the top visible row, per frame)
# ---------------------------------------------------------------------------------------

def ease(a: float, b: float, n: int) -> list[float]:
    """Smooth (cosine) move from a to b over n frames, like a finger scroll."""
    return [a + (b - a) * (1 - np.cos(np.pi * i / (n - 1))) / 2 for i in range(n)]


def hold(p: float, n: int) -> list[float]:
    return [p] * n


# ---------------------------------------------------------------------------------------
# Scenario description and rendering
# ---------------------------------------------------------------------------------------

@dataclass
class Scenario:
    name: str
    page: np.ndarray
    trajectory: list[float]
    bars: str = "opaque"             # "opaque" or "glass"
    cc_intro: bool = False           # control-center overlay sliding away at the start
    cc_outro: bool = False           # control-center overlay sliding in at the end
    banner_until: int | None = None  # frame index when a sticky animated banner slides away
    banner_h: int = 100
    flicker: tuple[int, int] | None = None  # frames [a, b) during which a page image is blank
    popup: tuple[int, int] | None = None    # frames [a, b) during which a dialog covers the screen
    notes: str = ""
    positions: list[int] = field(default_factory=list)

    # Rows of the page that the stitched output (with --no-keep-chrome) should cover.
    @property
    def content_top(self) -> int:
        """Screen row where page content starts being clearly visible."""
        return STATUS + NAV if self.bars == "opaque" else GLASS_TOP

    @property
    def content_bottom(self) -> int:
        """Screen row where page content stops being clearly visible."""
        return H - HOME if self.bars == "opaque" else PILL_TOP

    @property
    def expected_start(self) -> int:
        # Page rows that were only ever seen underneath the sticky banner can't be in
        # the output; the banner is cropped along with the top bar.
        banner = self.banner_h if self.banner_until is not None else 0
        return min(self.positions) + self.content_top + banner

    @property
    def expected_end(self) -> int:
        return max(self.positions) + self.content_bottom


def _screen(sc: Scenario, pos: int, i: int, rng: np.random.Generator) -> np.ndarray:
    page = sc.page
    f = np.zeros((H, W, 3), np.uint8)
    if sc.bars == "opaque":
        vis = H - STATUS - NAV - HOME
        f[STATUS + NAV : H - HOME] = page[pos + STATUS + NAV : pos + STATUS + NAV + vis]
        f[:STATUS] = 255
        cv2.putText(f, f"9:{41 + i // 400:02d}", (30, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)
        cv2.rectangle(f, (W - 80, 20), (W - 30, 40), (0, 0, 0), 2)
        f[STATUS : STATUS + NAV] = (245, 245, 245)
        cv2.putText(f, "Chat", (W // 2 - 35, STATUS + 55), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
        f[H - HOME :] = 255
        cv2.rectangle(f, (W // 2 - 70, H - 20), (W // 2 + 70, H - 14), (0, 0, 0), -1)
    else:
        # Glass UI: the page fills the whole screen; bars float on top, blurring it.
        f[:] = page[pos : pos + H]
        # Like iOS's scroll-edge effect: blurred, and fading darker toward the edge.
        top = cv2.GaussianBlur(f[:GLASS_TOP], (0, 0), 12).astype(np.float32)
        fade = np.linspace(0.25, 0.85, GLASS_TOP, dtype=np.float32)[:, None, None]
        f[:GLASS_TOP] = (top * fade + 20).astype(np.uint8)
        cv2.putText(f, "9:41", (30, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
        cv2.putText(f, "The Page", (W // 2 - 70, 115), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
        x0, x1 = 60, W - 60
        pill = cv2.GaussianBlur(f[PILL_TOP:PILL_BOTTOM, x0:x1], (0, 0), 12).astype(np.float32)
        fade = np.linspace(0.7, 0.4, PILL_BOTTOM - PILL_TOP, dtype=np.float32)[:, None, None]
        f[PILL_TOP:PILL_BOTTOM, x0:x1] = (pill * fade + 50).astype(np.uint8)
        for k in range(3):
            cx = x0 + (x1 - x0) * (2 * k + 1) // 6
            cv2.circle(f, (cx, (PILL_TOP + PILL_BOTTOM) // 2), 22, (255, 255, 255), 3)

    if sc.flicker is not None and sc.flicker[0] <= i < sc.flicker[1]:
        # A page image goes black while the app reloads it. It's part of the page, so
        # it sits at fixed PAGE rows (picked to be on screen when the flicker starts).
        r0 = sc.positions[sc.flicker[0]] + sc.content_top + 150
        y0, y1 = max(r0 - pos, sc.content_top), min(r0 + 750 - pos, sc.content_bottom)
        if y1 > y0:
            f[y0:y1, 40 : W - 40] = 0

    if sc.popup is not None and sc.popup[0] <= i < sc.popup[1]:
        f[:] = (f * 0.45).astype(np.uint8)
        cv2.rectangle(f, (50, 420), (W - 50, 860), (255, 255, 255), -1)
        cv2.putText(f, "Enjoying the app?", (95, 560), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
        cv2.putText(f, "Not now", (220, 780), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (200, 100, 0), 2)
        # A spinning indicator, so the popup frames keep changing (a still popup is
        # skipped as unchanged frames and never causes a tracking loss).
        ang = i * 0.4
        cx, cy = W // 2, 660
        cv2.line(f, (cx, cy), (int(cx + 50 * np.cos(ang)), int(cy + 50 * np.sin(ang))), (0, 0, 0), 8)

    if sc.banner_until is not None:
        # Sticky banner pinned under the top bar, with a "playing video" region; when
        # banner_until is reached it slides up and away over 10 frames.
        slide = 0 if i < sc.banner_until else min(sc.banner_h, (i - sc.banner_until) * sc.banner_h // 10)
        bh = sc.banner_h - slide
        if bh > 0:
            y0 = sc.content_top
            banner = np.zeros((sc.banner_h, W, 3), np.uint8)
            banner[:] = (60, 200, 60)
            vid = cv2.resize(rng.integers(0, 255, (6, 16, 3), dtype=np.uint8), (240, 80),
                             interpolation=cv2.INTER_NEAREST)
            banner[10:90, 10:250] = vid
            cv2.putText(banner, "Sponsored", (300, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)
            f[y0 : y0 + bh] = banner[slide:]
    return f


def _control_center(base: np.ndarray, k: int, n: int, closing: bool) -> np.ndarray:
    """A dimmed screen with a control-center panel sliding over it."""
    f = (base * 0.4).astype(np.uint8)
    frac = k / n if closing else 1 - k / n
    off = int(H * frac)
    cc = np.full((H, W, 3), 60, np.uint8)
    for j in range(6):
        x, y = 40 + (j % 3) * 180, 200 + (j // 3) * 180
        cv2.rectangle(cc, (x, y), (x + 140, y + 140), (120, 120, 120), -1)
    if off < H:
        f[: H - off] = cv2.addWeighted(f[: H - off], 0.3, cc[off:], 0.7, 0)
    return f


def render(sc: Scenario, path: Path) -> Scenario:
    """Write the scenario's video to `path` and return the scenario with positions set."""
    rng = np.random.default_rng(7)
    sc.positions = [int(round(p)) for p in sc.trajectory]
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    n_cc = 15
    if sc.cc_intro:
        base = _screen(sc, sc.positions[0], 0, rng)
        for k in range(n_cc):
            vw.write(_control_center(base, k, n_cc, closing=True))
    for i, pos in enumerate(sc.positions):
        vw.write(_screen(sc, pos, i, rng))
    if sc.cc_outro:
        base = _screen(sc, sc.positions[-1], len(sc.positions), rng)
        for k in range(n_cc):
            vw.write(_control_center(base, k, n_cc, closing=False))
    vw.release()
    return sc


# ---------------------------------------------------------------------------------------
# The scenarios
# ---------------------------------------------------------------------------------------

def scenarios() -> dict[str, Scenario]:
    vis = H - STATUS - NAV - HOME
    s = {}

    # Everything at once: control-center intro, pause, scroll, fast fling (~95 px/frame),
    # scroll back up, long scroll to the end.
    page = chat_page(9000, seed=1)
    end = 9000 - H
    s["combined"] = Scenario(
        "combined", page,
        hold(0, 30) + ease(0, 1800, 120) + hold(1800, 20) + ease(1800, 4200, 40)
        + ease(4200, 3300, 60) + ease(3300, end, 240) + hold(end, 40),
        cc_intro=True, notes="CC intro, fling, back-scroll")

    # Near-identical bubbles with blank gaps: wrong offsets look plausible here.
    page = chat_page(6000, seed=2, repetitive=True)
    end = 6000 - H
    s["repetitive"] = Scenario(
        "repetitive", page,
        hold(0, 20) + ease(0, 2000, 90) + hold(2000, 15) + ease(2000, 1500, 40)
        + ease(1500, end, 150) + hold(end, 20),
        notes="same text in every bubble")

    # iOS 26 style: translucent top bar and a floating tab-bar pill over the page.
    page = chat_page(6000, seed=3)
    end = 6000 - H
    s["glass"] = Scenario(
        "glass", page, hold(0, 20) + ease(0, end, 220) + hold(end, 20),
        bars="glass", cc_outro=True, notes="translucent bars, floating pill, CC outro")

    # Sticky banner with a playing-video region, which slides away mid-recording while
    # the page is still; scrolling continues after.
    page = chat_page(6000, seed=4)
    end = 6000 - H
    s["sticky_banner"] = Scenario(
        "sticky_banner", page,
        hold(0, 20) + ease(0, 1500, 90) + hold(1500, 40) + ease(1500, end, 150) + hold(end, 20),
        banner_until=20 + 90 + 10, notes="pinned animated ad that later slides away")

    # A large image goes black for 8 frames mid-scroll while it reloads, as social feeds do.
    page = chat_page(6000, seed=7)
    end = 6000 - H
    s["image_flicker"] = Scenario(
        "image_flicker", page,
        hold(0, 15) + ease(0, 2500, 100) + ease(2500, end, 150) + hold(end, 20),
        flicker=(15 + 45, 15 + 53), notes="image blanks out briefly while scrolling")

    # Scroll, stop, a dialog covers the screen for 1.5 s, dismiss, keep scrolling.
    page = chat_page(6000, seed=8)
    end = 6000 - H
    s["popup"] = Scenario(
        "popup", page,
        hold(0, 15) + ease(0, 1500, 80) + hold(1500, 120) + ease(1500, end, 150) + hold(end, 20),
        popup=(15 + 80 + 15, 15 + 80 + 105), notes="dialog for 1.5 s mid-recording")

    # No scrolling at all.
    page = chat_page(3000, seed=5)
    s["no_scroll"] = Scenario("no_scroll", page, hold(400, 90), notes="static screen")

    # Tiny, fast video for the command-line tests.
    page = chat_page(2600, seed=6)
    s["tiny"] = Scenario("tiny", page, ease(0, 2600 - H, 50), notes="for CLI tests")

    del vis
    return s
