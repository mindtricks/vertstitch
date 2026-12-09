# vertstitch

Turns a phone screen recording of scrolling into one tall image. The whole tool is
`vertstitch.py`; how it works and every option are documented at the top of that file.
User-facing docs: `README.md`. Test docs: `tests/README.md`.

## Commands

```bash
pip install -r requirements-dev.txt          # once: opencv-python, numpy, pytest
pytest                                       # full suite, ~1.5 min
pytest tests/test_cli.py                     # fast: command-line behaviour only
python3 vertstitch.py VIDEO -o NAME          # run it
python3 vertstitch.py VIDEO --show-seams --verbose   # debug a bad stitch
```

## Rules

- **Run `pytest` before every commit.** Don't commit unless it passes. Fixes for one
  kind of recording have broken another before; the suite exists to catch that.
- **Never run or merge someone else's changes unreviewed.** Pull requests, patches or
  branches from anyone other than the repository owner must have their full diff
  reviewed before they are checked out, tested or merged. Running `pytest` or the script
  on someone else's version executes their code on this machine, with its files and
  GitHub login. Watch especially for changes to `tests/` (it runs code), new
  dependencies, network access, shell commands, or anything touching files outside
  the project. GitHub Actions are disabled on the repository; don't add workflows or
  re-enable Actions unless the owner asks.
- **Never commit or upload anything from `tests/real/` or `local/`.** They hold real
  screen recordings and personal outputs (status bar, notifications, feeds). Both are
  git-ignored; keep it that way, and don't attach their contents to issues or PRs.
- **When a real recording stitches badly:** debug it with `--verbose`, then reproduce
  the cause as a scenario in `tests/synth.py` (with an assertion in
  `tests/test_scenarios.py`). Once fixed, add the recording to the local-only real-video
  checks (see `tests/README.md`), with the user approving the output by eye.
- **Prove new tests can fail:** point `VERTSTITCH_SCRIPT` at a copy of the script with the
  fix undone and confirm the new test fails. Several "obvious" scenarios turned out to be
  too gentle to catch anything.
- **Choosing an offset vs accepting one:** offsets are chosen by scoring every informative
  row (`masked_score(..., robust=False)`); the trimmed score (`robust=True`) is only for the
  accept/reject check. Using the trimmed score to choose broke repetitive content (chat
  bubbles) — the `repetitive` and `combined` scenarios guard this.
- Tuning constants live together near the top of `vertstitch.py`, each with a comment
  saying what it does; keep it that way when adding one.

## Layout

```
vertstitch.py            the tool (single file, no package)
tests/synth.py           synthetic recordings with a known answer (the scenarios)
tests/conftest.py        runs the script; compares output to the true page chunk by chunk
tests/test_scenarios.py  end-to-end stitching tests
tests/test_cli.py        output naming, overwrite protection, errors, flags
tests/test_real_videos.py  local-only checks against tests/real/ (skipped if absent)
```
