# AGENTS.md — csv2json (~/Builder_App)

## Environment

- Termux on Android, Python 3.14. **No tkinter** — UI is a Flask web app opened in the Android browser, never a desktop GUI.
- Only deps: `flask` + `chardet` (`pip install -r requirements.txt`). The engine deliberately uses stdlib `csv`, **not pandas** (the old `~/python-test/data/builder.py` used pandas; this app replicates its output without it).
- CSV paths often contain spaces (e.g. `pipe-schedule-chart new.csv`) — always quote.
- Not a git repo.

## Commands

```bash
./run_web.sh                                   # web UI on http://127.0.0.1:5000 (localhost only)
python3 -m csv2json.server --open-browser      # same, explicit
python3 -m csv2json.cli                        # interactive wizard
python3 -m csv2json.cli in.csv --format ansi -o out.json -q
```

No test suite exists. The verification contract is:

```bash
python3 -m csv2json.cli ~/python-test/data/input/ansi_pipe.csv --format ansi -o "$TMPDIR/check.json" -q
# "$TMPDIR/check.json" must be EXACTLY equal (records and order) to
# ~/python-test/data/output/pipe_data.json  (288 records)
```

Run this after touching `core.py` or `ansi_profile.py`. Note: `/tmp` is not writable in Termux — use `"$TMPDIR"` or `$PREFIX/tmp`.

## ANSI profile invariants (ansi_profile.py)

Must stay byte-compatible with `~/python-test/data/builder.py` (source of truth):

- Rounding order matters: `area_mm` is computed from the **unrounded** in² area; `id` is rounded to 3 before use.
- `weight: kgPerM` uses `if weight else None` → a weight of `0.0` becomes `None`. Keep it.
- `parse_cell` accepts two cell formats: multiline `"0.035\n0.138"` (ansi_pipe.csv) and space-separated `"0.035 0.138"` (pipe-schedule-chart new.csv). Both must keep working.
- Header row is auto-detected by highest fill ratio; `ansi_pipe.csv` has junk title rows so its detected header is row index 1 **after** empty rows are filtered out.

## Gotchas

- **Server startup wipes `csv2json/uploads/`** (temp browser uploads). Files under `/sdcard/...` can be read directly by the server — pass the path instead of re-uploading.
- Do **not** import submodules in `csv2json/__init__.py` — it triggers a `RuntimeWarning` and breaks `python -m csv2json.cli`.
- `chardet` may misreport `windows-1252` CSVs as `cp874`; encoding is user-overridable via UI field or `--encoding`.
- Flask dev server binds `127.0.0.1` by design; don't change to `0.0.0.0` (single-user device app).
- When killing the server, avoid `pkill -f csv2json.server` typed literally — the pattern matches the wrapping shell and hangs the session. Use `pkill -f "csv2json[.]server"`.
