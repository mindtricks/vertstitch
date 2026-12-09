"""Command-line behaviour: output naming, overwrite protection, errors, flags."""

from __future__ import annotations

import re

import cv2

from conftest import run_script


def pngs(d):
    return sorted(p.relative_to(d).as_posix() for p in d.rglob("*.png"))


def test_default_name_is_timestamp_in_current_dir(videos, tmp_path):
    video, _ = videos["tiny"]
    assert run_script(video, cwd=tmp_path).code == 0
    assert run_script(video, cwd=tmp_path).code == 0
    names = pngs(tmp_path)
    # Two separate files (a second run in the same minute gets "-2"), both YYYYMMDDHHMM.
    assert len(names) == 2, f"second run must not overwrite the first: {names}"
    assert all(re.fullmatch(r"\d{12}(-2)?\.png", n) for n in names), names


def test_custom_name_and_no_overwrite(videos, tmp_path):
    video, _ = videos["tiny"]
    for _ in range(2):
        assert run_script(video, "-o", "chat", cwd=tmp_path).code == 0
    assert pngs(tmp_path) == ["chat-2.png", "chat.png"]


def test_overwrite_flag(videos, tmp_path):
    video, _ = videos["tiny"]
    for _ in range(2):
        assert run_script(video, "-o", "chat", "--overwrite", cwd=tmp_path).code == 0
    assert pngs(tmp_path) == ["chat.png"]


def test_png_extension_always_added(videos, tmp_path):
    video, _ = videos["tiny"]
    assert run_script(video, "-o", "chat.final", cwd=tmp_path).code == 0
    assert pngs(tmp_path) == ["chat.final.png"]


def test_output_dir_with_and_without_name(videos, tmp_path):
    video, _ = videos["tiny"]
    assert run_script(video, "-o", "chat", "-d", "sub/dir", cwd=tmp_path).code == 0
    assert run_script(video, "-d", "sub/dir", cwd=tmp_path).code == 0
    names = pngs(tmp_path)
    assert "sub/dir/chat.png" in names
    assert any(re.fullmatch(r"sub/dir/\d{12}\.png", n) for n in names), names


def test_output_path(videos, tmp_path):
    video, _ = videos["tiny"]
    assert run_script(video, "-o", "other/x.png", cwd=tmp_path).code == 0
    assert pngs(tmp_path) == ["other/x.png"]


def test_argument_errors(videos, tmp_path):
    video, _ = videos["tiny"]
    cases = {
        ("-o", "other/x.png", "-d", "sub"): "already includes a folder",
        ("-o", "folder/"): "not a folder",
        ("--no-such-flag",): "unrecognized arguments",
        ("--min-confidence", "2"): "between 0 and 1",
    }
    for args, message in cases.items():
        r = run_script(video, *args, cwd=tmp_path)
        assert r.code != 0 and message in r.out, (args, r.out)
    r = run_script(tmp_path / "missing.mov", cwd=tmp_path)
    assert r.code != 0 and "not found" in r.out
    assert pngs(tmp_path) == [], "nothing should be written on an error"


def test_keep_chrome_adds_bars_back(videos, tmp_path):
    video, _ = videos["tiny"]
    with_bars = run_script(video, "-o", "a", cwd=tmp_path)
    without = run_script(video, "-o", "b", "--no-keep-chrome", cwd=tmp_path)
    assert with_bars.code == 0 and without.code == 0
    h_with = cv2.imread(str(tmp_path / "a.png")).shape[0]
    h_without = cv2.imread(str(tmp_path / "b.png")).shape[0]
    # The tiny video has 150 px of top bars and 40 px of bottom bar.
    assert 150 <= h_with - h_without <= 300, (h_with, h_without)
