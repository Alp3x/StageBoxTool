# Stage Box Manager

Festival patch manager for live audio. One file holds a whole event: days, a schedule of acts, a complete
patch per act, stage box labels, and the changeover plan between consecutive acts. Phones and other
computers on the same network can follow and edit the show live.

## Run

```bash
pip install -e ".[qr]"        # PySide6 + segno (QR code in the share dialog)
python -m stagebox [show.json]
```

Optional: `pip install pdfplumber` and put `rider_import.py` next to the package to import artist riders
from PDF.

## Build a standalone app

```bash
pip install pyinstaller
pyinstaller --noconfirm --windowed --name "Stage Box Manager" --add-data "stagebox/live/web:stagebox/live/web" stagebox/__main__.py
```

On Windows use `;` instead of `:` in `--add-data`.

## Code layout

| Folder | What lives there | Qt? |
| --- | --- | --- |
| `stagebox/core/` | The patch (`state.py`), acts and event (`event.py`), auto-patch and box placement, name matching (`similarity.py`), changeovers and schedule checks, gear and inventory, RF list, console export, cable labels, artist library | No: plain Python, unit-tested |
| `stagebox/doc/` | `Doc`: the open show, undo stack, lock and activity log | QtCore / QtGui |
| `stagebox/export/` | HTML documents for print / PDF, text and CSV export, CSV import | QtGui for plots |
| `stagebox/live/` | Live sharing server, HTTP handler and the phone web client (`web/index.html`) | QtCore |
| `stagebox/ui/` | Main window, pages, dialogs, models, theme, translation | Qt Widgets |
| `tests/` | Golden tests (behaviour matches the original single file), unit, live-server and GUI smoke tests | |
| `legacy/` | The original single-file version, kept to re-record the golden file | |

Rules of thumb: `core/` never imports Qt; anything that changes a patch goes through `Doc.edit()` (one act)
or `Doc.edit_project()` (event, schedule, or every act with `patches=True`) so it can be undone.

## Tests

```bash
pip install -e ".[dev]"
pytest
ruff check stagebox tests
```

`tests/golden.json` records what the logic produces for a sample festival. After an intentional
behaviour change, re-record it with `python -m tests.make_golden --package` and check the diff.

## Live sharing

The host computer serves a web page on the local network (File › Share live session). Guests sign in
once with the edit or view code and get a session cookie; codes never appear in URLs. Every guest picks
their own act (or follows the host), edits name the act they belong to, and a text edit made on stale
data is rejected instead of overwriting a newer change. Traffic is plain HTTP, so share only on a crew
network.
