# L2 Event Validator

Rule-based validation, signal timeline visualization, and PDF reporting for L2 vehicle crash events. Built with **Python, Flask, SQLite, HTML, CSS and JavaScript** as a final year project.

## Screenshots

All screenshots below use the bundled sample files and isolated demonstration records (not saved vehicle data). Click any image to view it at full size.

| Dashboard | Analysis: 4-slot signal upload |
| --- | --- |
| [![Dark-mode dashboard with event totals, classification breakdown and recent events](documentation/images/dashboard.jpg)](documentation/images/dashboard.jpg) | [![Analysis page with analyst bar, sample loader and four auto-detected signal slots](documentation/images/analysis-upload.jpg)](documentation/images/analysis-upload.jpg) |
| Saved-event metrics, classification mix, CSV export and recent analyses. | Drop all four signal files at once or replace individual slots; load bundled samples in one click. |

| Event details & live UTC preview | Add analyst |
| --- | --- |
| [![Event details form with Germany local E-Call time, CDC UTC time and live CET/CEST gap preview](documentation/images/event-details.jpg)](documentation/images/event-details.jpg) | [![Add analyst modal dialog with name and employee ID fields](documentation/images/add-analyst.jpg)](documentation/images/add-analyst.jpg) |
| Enter event details with live Germany (CET/CEST) to UTC conversion and non-destructive detail updates. | Register an analyst; the selected analyst is remembered across sessions. |

| Validation result & 30s signal timeline | Event History |
| --- | --- |
| [![Validation result with four-step decision summary, 30-second pre-crash SVG timeline and inline notes fields](documentation/images/validation-result.jpg)](documentation/images/validation-result.jpg) | [![Event History with instant search, quick filter chips, CSV export and row-level Report/PDF/Edit actions](documentation/images/event-history.jpg)](documentation/images/event-history.jpg) |
| Review the verdict, interactive 30-second signal timeline, and attach notes or a OneNote link before saving. | Instant search, quick relevance/classification chips, CSV export, direct PDF download and bulk delete. |

| Edit record | Report View |
| --- | --- |
| [![Edit record dialog with Event ID, VAN, E-Call time, CDC UTC time, OneNote link and notes](documentation/images/edit-record.jpg)](documentation/images/edit-record.jpg) | [![Split-pane Report View with searchable saved event sidebar and interactive signal timeline](documentation/images/report-view.jpg)](documentation/images/report-view.jpg) |
| Update Event ID, VAN, E-Call and CDC UTC timestamps, OneNote link and analyst notes. | Search saved events in the sidebar, inspect the full report and timeline, print or download PDF. |

### Signal evidence

Expand the indicator evidence table inside any report to inspect the raw timestamps and SWA states around lane-change initiation (State 145).

[![Expanded indicator evidence table around state 145](documentation/images/signal-evidence.jpg)](documentation/images/signal-evidence.jpg)

## Features

- **4-slot signal ingestion:** Drag-and-drop or upload Active Control, SWA/Indicator, Is Crash and Airbag Deploy files (`CSV`, `XLSX`, `XLS`) with automatic header detection and per-slot replacement.
- **30-second pre-crash validation:** Anchors the window to the earliest crash or airbag signal (or session end), checks HOO and ALC/SWA activity, and classifies events as `ALC`, `SWA` (>= 1.0s) or `eSWA` (< 1.0s).
- **Interactive signal timeline:** Renders an SVG timeline directly from the uploaded signal timestamps showing HOO spans, SWA `145 -> 146` transitions, indicator activity and crash/airbag anchors.
- **Live UTC conversion:** Converts Germany local E-Call time (`CET`/`CEST`) to UTC and calculates the gap against CDC UTC time in real time.
- **K2 Dashboard PDF integration:** Optionally attach a K2 Dashboard PDF to extract session metadata and embed graph screenshots into the web report and exported PDF.
- **History, notes & exports:** Save events with OneNote references and notes in one step, filter history with instant search and quick chips, edit both E-Call and CDC timestamps, export filtered records to CSV, and download formatted PDF reports.
- **Bundled sample loader:** Test or demonstrate the full workflow directly using the sample events in [`sample_files/`](sample_files/).

## Quick start

Tested on Windows with Python 3.13. Run these commands in PowerShell:

```powershell
git clone https://github.com/syahmiadib2020/L2-Event-Validation-System.git
cd L2-Event-Validation-System
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open **[http://127.0.0.1:5000](http://127.0.0.1:5000)** in your browser.

After setup, double-click **`start_app.bat`** to start the server. Use **`stop_app.bat`** or press **Ctrl+C** in its terminal to stop it.

> Already downloaded the project? Open PowerShell in that folder and skip the first two commands.

## Using the app

1. Open **Analysis** and select or add an analyst.
2. Drop all four signal files (`CSV`, `XLSX` or `XLS`) into the upload area—or pick a bundled preset from **Load sample event** to try it immediately.
3. Enter Event ID, VAN number, optional E-Call (Germany local) and CDC (UTC) timestamps, and an optional K2 Dashboard PDF.
4. Click **Run validation**, inspect the verdict and 30-second signal timeline, add optional OneNote link/notes, then download the PDF or click **Save event**.
5. Use **Event History** to search, filter, edit details or export CSV, and **Report View** to browse saved reports side by side.

## Folder structure

```text
L2-Event-Validation-System/
├── app.py                  # Flask server and HTTP/API routes
├── start_app.bat           # Double-click to run on Windows
├── stop_app.bat            # Stop this project's server
├── requirements.txt        # Python packages
├── README.md               # Project overview
├── frontend/               # Dark-mode web interface (no build step)
│   ├── html/               # Jinja page templates and shared report view
│   └── assets/
│       ├── css/            # Dark-mode stylesheet and print layout
│       ├── js/             # Upload, timeline SVG, history and report scripts
│       └── images/         # Static web assets
├── backend/                # Validation engine, SQLite DB, PDF parser & generator
├── sample_files/           # 12 bundled sample events (48 CSV files)
├── tests/                  # Automated unit and route checks
└── documentation/          # Project guide and screenshots
```

The app creates `database/l2_events.db` locally for saved events and analysts. Local databases, virtual environments, editor settings, backups and logs are excluded from Git.

## Where to make changes

| Change | File or folder |
| --- | --- |
| Shared sidebar and navigation | `frontend/html/base.html` |
| Page layouts & report markup | `frontend/html/` |
| Dark-mode colours, layout and print rules | `frontend/assets/css/style.css` |
| 30-second SVG signal timeline | `frontend/assets/js/timeline.js` |
| Upload, history and report interactions | `frontend/assets/js/` |
| Validation rules | `backend/engine.py` |
| Upload handling, samples and serialization | `backend/services.py` |
| SQLite queries and indexes | `backend/database.py` |
| PDF report layout | `backend/report_generator.py` |

Refresh the browser after HTML, CSS or JavaScript edits (use **Ctrl+F5** to bypass cache). Restart the app after Python edits.

## QA & Testing

The project includes eight automated tests using Python's `unittest` framework and Flask's test client.

| Area | What is checked |
| --- | --- |
| Validation results | All 12 bundled sample events match the recorded baseline results in `tests/baseline-results.json`. |
| File inspection & samples | Signal header auto-detection, bundled sample loading, and path-traversal rejection. |
| File handling | Missing files, duplicate signal types, invalid dates and unreadable PDFs are rejected. |
| Non-destructive edits & save | Patching metadata on active analyses, saving with inline notes/OneNote link, and deduplicated saves. |
| Saved records & CSV export | Search, edit (including CDC UTC time gap recalculation), bulk delete, and formula-safe CSV export. |
| Reports | PDF exports open cleanly, including reports with embedded K2 Dashboard graphs. |
| Browser sessions | Unsaved analyses are isolated per browser session; mutating requests require a CSRF token. |
| Pages and assets | All four pages and static CSS/JavaScript assets respond with HTTP 200. |

Run the checks locally:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests run against a temporary database inside `tests/` and verify that `database/l2_events.db` remains untouched.

## Documentation

See the [project guide](documentation/PROJECT_GUIDE.md) for validation rules, backend module notes and troubleshooting. This is a local application bound to `127.0.0.1` with no login system—back up `database/l2_events.db` before moving or replacing your project folder.

## Author

**Adib Syahmi Bin Azman** · Final Year Project
