# L2 Event Validator

Final year project by Adib Syahmi Bin Azman (2023114045), for the L2 event analysis workflow at EDAG Holding Sdn Bhd.

The website uses HTML, CSS and JavaScript for its interface. Flask connects the pages to the Python validation engine, SQLite database and PDF generator.

## Start the app

Double-click `start_app.bat` in this folder, then open http://127.0.0.1:5000 in your browser.

Or open PowerShell and run:

```powershell
cd C:\Users\adib\Desktop\l2_validator_new
.\.venv\Scripts\python.exe app.py
```

Keep the terminal open while using the app. Press Ctrl+C or double-click `stop_app.bat` in the project folder to stop it. The stop script checks that the server on port 5000 belongs to this project. The app now runs on port 5000. The old `streamlit run app.py` command is no longer used.

## First-time setup on another computer

Tested with Python 3.13 on Windows. Open PowerShell in the extracted project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Use the folder where you placed the project. There is no Node.js install, package manager or frontend build command needed to run the website.

## Where to change the design

| File | What it controls |
| --- | --- |
| `frontend/html/base.html` | Shared page shell, sidebar, navigation and project details |
| `frontend/html/dashboard.html` | Dashboard totals, classification bars and recent events |
| `frontend/html/analysis.html` | Upload form, event details and analyst dialog |
| `frontend/html/history.html` | History filters, table headings and edit dialog |
| `frontend/html/reports.html` | Saved report selector and download link |
| `frontend/html/_report.html` | Report content shown in both Analysis and Report View |
| `frontend/html/error.html` | Error page |
| `frontend/assets/css/style.css` | Colours, fonts, spacing, layout, buttons and mobile layout |
| `frontend/assets/js/common.js` | API requests, notifications and shared dialog controls |
| `frontend/assets/js/analysis.js` | Upload form, validation, save and reset interactions |
| `frontend/assets/js/history.js` | Loading/filtering records, selection, editing and deletion |
| `frontend/assets/js/reports.js` | Loading a saved report and its PDF link |

For example, change `--primary` at the top of `frontend/assets/css/style.css` to change the main accent colour. Edit the navigation labels in `frontend/html/base.html`. Edit the upload layout in `frontend/html/analysis.html`.

Save your HTML, CSS or JavaScript edits, then refresh the browser. If an old style is cached, press Ctrl+F5. Keep element IDs and form input names the same unless you update the JavaScript that uses them. Templates use Jinja syntax (`{{ ... }}` and `{% ... %}`) to show data from Python. Open pages through the local server rather than double-clicking HTML files.

## Python backend

| File | Responsibility |
| --- | --- |
| `app.py` | Flask routes, browser sessions, JSON endpoints and file downloads |
| `backend/services.py` | Read uploads, prepare validation input and update saved report data |
| `backend/engine.py` | Signal detection, 30-second window and classification rules |
| `backend/database.py` | SQLite queries for events and analysts |
| `backend/pdf_parser.py` | Extract details and graph images from K2 Dashboard PDFs |
| `backend/report_generator.py` | Generate downloadable PDFs; PDF-specific layout stays here |
| `backend/time_utils.py` | Parse dates and convert Germany local time to UTC |

The backend Python files do not contain the website layout or CSS. PDF creation is a separate backend function; changing the website stylesheet will not change the generated PDF. Restart the server after editing Python code.

## Using the app

1. Open Analysis and select an analyst, or click Add analyst.
2. Upload exactly four signal files: Active Control, SWA/Indicator, Is Crash and Airbag Deploy. CSV, XLSX and XLS are supported.
3. Optionally add a K2 Dashboard PDF to include its session details and graphs.
4. Enter the event ID, VAN and timestamps. Use Germany local time for E-Call and UTC for CDC. Unknown times can be left blank.
5. Click Run validation, review the report, then download its PDF or save the event.
6. Use Event History to search and filter records, edit details, add notes or OneNote links, and delete selected records after confirmation.
7. Open Report View to read saved results and download their PDFs.

Changing inputs clears the current result. Run validation again before saving or downloading. Unsaved analyses expire after two hours or a server restart; saved records stay in the database. Repeated clicks on Save event do not create duplicate records for the same analysis.

## Data and backups

`database/l2_events.db` stores saved events and analysts. It is created automatically if missing. Back it up before moving the app or replacing the project folder. The `sample_files` folder contains sample signal files.

`backups/` contains the source and database backup made before the HTML/CSS/JavaScript migration. It excludes the virtual environment, editor settings and caches. `logs/` contains logs and the process ID when started by an external helper. These folders stay inside this project. `backups/legacy-files/` contains the previous saved webpage, its helper script and old Streamlit settings.

## Validation rules

- The window ends at the earliest crash or airbag signal. If neither exists, it ends at the session's last timestamp.
- HOO is active when `is_hoo_active` equals 1 in the window.
- SWA states 145, 146, 147 and 148 indicate lane change activity.
- An event is reporting relevant when HOO or lane change is active in the window.
- For a 145-to-146 transition, an inactive indicator gives ALC. Otherwise, a duration of at least 1 second gives SWA and a shorter duration gives eSWA.

These describe the current implementation. Incomplete state pairs are reported separately. Review the rules and PDF wording against the project requirements.

## Checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests use a temporary database inside `tests/`, check all 12 sample results against the pre-migration baseline, and exercise uploads, reports, PDF export, save/search/edit/delete, analyst creation and browser-session isolation. They do not edit your saved records.

## Troubleshooting

- **No module named flask:** run `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
- **Address already in use:** an app may already be running. Open http://127.0.0.1:5000 first. Stop the existing process before starting another copy.
- **Page cannot be reached:** check the terminal for startup errors and keep it open.
- **Expired analysis or session:** refresh the page and run validation again.
- **Duplicate signal type:** select one file for each of the four required signal types.

This is a local development app with no login system, bound to 127.0.0.1. The PDF parser depends on the expected K2 layout. Timestamp handling and PDF wording retain the existing project behaviour and need separate review at daylight-saving boundaries or for formal reporting use.
