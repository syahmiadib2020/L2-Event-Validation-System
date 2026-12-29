# L2 Event Validator

Final year project by Adib Syahmi Bin Azman, focused on L2 event validation and reporting.

The website uses dark-mode HTML, CSS and vanilla JavaScript with no frontend build step. Flask connects the pages to the Python validation engine, SQLite database and ReportLab PDF generator.

## Start the app

Double-click `start_app.bat` in this folder, then open http://127.0.0.1:5000 in your browser.

Or open PowerShell and run:

```powershell
cd C:\Users\adib\Desktop\l2_validator_new
.\.venv\Scripts\python.exe app.py
```

Keep the terminal open while using the app. Press Ctrl+C or double-click `stop_app.bat` in the project folder to stop it. The stop script checks that the server on port 5000 belongs to this project.

## First-time setup on another computer

Tested with Python 3.13 on Windows. Open PowerShell in the extracted project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

There is no Node.js install, package manager or frontend build command needed to run the website.

## Where to change the design

| File | What it controls |
| --- | --- |
| `frontend/html/base.html` | Shared page shell, dark sidebar, navigation and project details |
| `frontend/html/dashboard.html` | Dashboard metrics, classification mix and recent events |
| `frontend/html/analysis.html` | 4-slot signal uploader, sample loader, event details and analyst dialog |
| `frontend/html/history.html` | History search, quick filter chips, CSV export, table and edit dialog |
| `frontend/html/reports.html` | Split-pane saved report browser, print and PDF download controls |
| `frontend/html/_report.html` | Report layout, 4-step decision summary and timeline mount shared by Analysis and Report View |
| `frontend/html/error.html` | Error page |
| `frontend/assets/css/style.css` | Dark-mode palette, typography, spacing, responsive layout and print styles |
| `frontend/assets/js/common.js` | API requests, escaping, badge helpers, notifications and dialog controls |
| `frontend/assets/js/timeline.js` | Interactive 30-second pre-crash SVG signal timeline renderer |
| `frontend/assets/js/analysis.js` | Drag-and-drop 4-slot upload, sample loader, live UTC preview, non-destructive edits and save |
| `frontend/assets/js/history.js` | Instant search, filter chips, selection, editing (E-Call & CDC UTC) and deletion |
| `frontend/assets/js/reports.js` | Searchable split-pane report list, loading saved reports and print/PDF controls |

Save your HTML, CSS or JavaScript edits, then refresh the browser (press **Ctrl+F5** if an old style is cached). Open pages through the local server rather than double-clicking HTML files.

## Python backend

| File | Responsibility |
| --- | --- |
| `app.py` | Flask routes, browser sessions, CSRF checks, JSON endpoints, CSV export and PDF downloads |
| `backend/services.py` | File inspection, upload handling, sample loading, metadata patching and report serialization |
| `backend/engine.py` | Signal detection, 30-second pre-crash window and ALC/SWA/eSWA classification rules |
| `backend/database.py` | SQLite schema, indexes and CRUD queries for events and analysts |
| `backend/pdf_parser.py` | Extract metadata and graph images from K2 Dashboard PDFs |
| `backend/report_generator.py` | Generate downloadable ReportLab PDFs |
| `backend/time_utils.py` | Parse dates and convert Germany local time (CET/CEST) to UTC |

PDF generation is handled separately in `backend/report_generator.py`; changing the website stylesheet does not alter exported PDFs. Restart the server after editing Python code.

## Using the app

1. Open **Analysis** and select or add an analyst (the selected analyst is remembered locally).
2. Drop all four signal files (`CSV`, `XLSX` or `XLS`) into the upload box, replace individual slots as needed, or load a bundled sample event from the top-right selector.
3. Optionally attach a K2 Dashboard PDF to extract session details and graph screenshots.
4. Enter Event ID, VAN number and timestamps. E-Call uses Germany local time (`CET`/`CEST`) and CDC uses UTC; a live preview shows the converted UTC time and gap.
5. Click **Run validation**, inspect the decision summary and 30-second signal timeline, optionally add a OneNote link and notes, then download the PDF or save the event.
6. Editing Event ID, VAN or timestamps after running validation does not clear the result—click **Apply detail changes** (or save/download directly to sync automatically).
7. Use **Event History** for instant search, quick filters, editing records (including CDC UTC time), bulk deletion and CSV export, and **Report View** to browse saved reports side by side.

Unsaved analyses expire after two hours or a server restart; saved records persist in SQLite. Repeated clicks on **Save event** do not create duplicate records for the same analysis.

## Data and backups

`database/l2_events.db` stores saved events and analysts and is created automatically if missing. Back it up before moving or replacing the project folder. `sample_files/` contains 12 bundled sample events (48 CSV files).

## Validation rules

- The 30-second window ends at the earliest crash (`is_crash == 1`) or airbag (`is_airbag_deployed == 1`) signal, or at the session's last timestamp if neither occurs.
- HOO is active when `is_hoo_active == 1` within the window.
- SWA states `145`, `146`, `147` and `148` indicate lane-change activity.
- An event is reporting relevant when HOO or lane change is active in the window.
- For a `145 -> 146` transition, an inactive indicator yields `ALC`; an active indicator with duration >= 1.0s yields `SWA`, and < 1.0s yields `eSWA`.

## Checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The eight tests run against a temporary database inside `tests/`, verify all 12 sample events against `tests/baseline-results.json`, and test file inspection, sample loading, non-destructive metadata edits, inline save, CSV export, PDF generation, analyst creation and browser-session isolation without modifying `database/l2_events.db`.

## Troubleshooting

- **No module named flask:** run `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
- **Address already in use:** an instance may already be running at http://127.0.0.1:5000. Run `stop_app.bat` before starting another copy.
- **Page cannot be reached:** check the terminal window for startup errors and keep it running.
- **Expired analysis or session:** refresh the page and run validation again.
- **Duplicate signal type:** load one file for each of the four required signal slots.
