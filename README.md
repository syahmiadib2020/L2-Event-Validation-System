# L2 Event Validator

Rule-based validation and PDF reporting for L2 vehicle events. Built with **Python, Flask, SQLite, HTML, CSS and JavaScript** as a final year project.

## Screenshots

The screenshots cover all four pages and the main supporting workflows. They use bundled sample files and demonstration records, not saved vehicle data. Click any image to view it at full size.

| Dashboard | Analysis: upload files |
| --- | --- |
| [![Dashboard with event totals, classification counts and recent analyses](documentation/images/dashboard.jpg)](documentation/images/dashboard.jpg) | [![Analysis page with analyst selection and four uploaded sample signal files](documentation/images/analysis-upload.jpg)](documentation/images/analysis-upload.jpg) |
| Saved-event totals and classification overview. | Select an analyst and upload the four required signal files. |

| Event details | Add analyst |
| --- | --- |
| [![Event details with Germany local E-Call time, UTC CDC time and validation controls](documentation/images/event-details.jpg)](documentation/images/event-details.jpg) | [![Add analyst dialog with sample name and employee ID](documentation/images/add-analyst.jpg)](documentation/images/add-analyst.jpg) |
| Enter event information and timestamps; optionally attach a dashboard PDF. | Add an analyst to attribute saved events. |

| Validation result | Event History |
| --- | --- |
| [![Sample SWA validation result with reporting relevance and event details](documentation/images/validation-result.jpg)](documentation/images/validation-result.jpg) | [![Event History showing sample records, search filters and report and edit actions](documentation/images/event-history.jpg)](documentation/images/event-history.jpg) |
| Review the computed result before saving or downloading its PDF. | Search and filter saved events, open reports and select records to delete. |

| Edit record | Report View |
| --- | --- |
| [![Edit record dialog with event details, OneNote reference and demonstration notes](documentation/images/edit-record.jpg)](documentation/images/edit-record.jpg) | [![Report View with a saved sample event selected and a PDF download link](documentation/images/report-view.jpg)](documentation/images/report-view.jpg) |
| Update event details, notes and reference links. | Reopen a saved report and download its PDF. |

### Signal evidence

Expand the indicator evidence section to inspect the readings around lane-change initiation.

[![Saved report with the indicator evidence table expanded](documentation/images/signal-evidence.jpg)](documentation/images/signal-evidence.jpg)

## Features

- Analyse Active Control, SWA/Indicator, Is Crash and Airbag Deploy signal files.
- Check activity in a 30-second pre-crash window and classify events as ALC, SWA or eSWA.
- Include graph images from an optional K2 Dashboard PDF.
- Save results, search event history, edit notes and download PDF reports.

## Quick start

Tested on Windows with Python 3.13. Run these commands in PowerShell:

```powershell
git clone https://github.com/syahmiadib2020/l2-event-validator.git
cd l2-event-validator
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open **[http://127.0.0.1:5000](http://127.0.0.1:5000)** in your browser.

After setup, double-click **`start_app.bat`** to start the server. Use **`stop_app.bat`** or press **Ctrl+C** in its terminal to stop it.

> Already downloaded the project? Open PowerShell in that folder and skip the first two commands.

## Using the app

1. Open **Analysis** and select or add an analyst.
2. Upload the four signal files for one event: CSV, XLSX or XLS.
3. Add event details and, optionally, a K2 Dashboard PDF.
4. Click **Run validation**, review the result, then download the PDF or save the event.
5. Use **Event History** and **Report View** to review saved events.

Try the files in [`sample_files/`](sample_files/). Select all four files with the same event prefix, such as `SWA_01_`.

## Folder structure

```text
l2-event-validator/
├── app.py                  # Start the Python web server
├── start_app.bat           # Double-click to run on Windows
├── stop_app.bat            # Stop this project's server
├── requirements.txt        # Python packages
├── README.md               # Start here
├── frontend/               # Website design
│   ├── html/               # Page layouts
│   └── assets/
│       ├── css/            # Colours, fonts and layout
│       ├── js/             # Buttons, forms and browser actions
│       └── images/         # Website images
├── backend/                # Python validation and reporting functions
├── sample_files/           # Example signal files
├── tests/                  # Automated checks
└── documentation/          # Detailed guide and screenshots
```

The app creates `database/l2_events.db` locally for saved events and analysts. The database, virtual environment, editor settings, backups and logs are excluded from Git.

## Where to make changes

| Change | File or folder |
| --- | --- |
| Shared sidebar and navigation | `frontend/html/base.html` |
| Page layouts | `frontend/html/` |
| Colours, fonts, spacing and mobile layout | `frontend/assets/css/style.css` |
| Buttons, forms and browser interactions | `frontend/assets/js/` |
| Validation rules | `backend/engine.py` |
| Saved event queries | `backend/database.py` |
| PDF report layout | `backend/report_generator.py` |

Refresh the browser after HTML, CSS or JavaScript edits. Use **Ctrl+F5** if a previous style is cached. Restart the app after Python edits.

## QA & Testing

The project includes seven automated tests using Python's `unittest` framework and Flask's test client.

| Area | What is checked |
| --- | --- |
| Validation results | All 12 bundled sample events match the recorded baseline results. |
| File handling | Missing files, duplicate signal types, invalid dates and unreadable PDFs are rejected. |
| Saved records | Save, search, edit and delete operations work; repeated saves do not create duplicate records. |
| Reports | PDF exports open successfully, including reports with embedded dashboard graphs. |
| Browser sessions | An unsaved analysis cannot be accessed from another session; requests that change data require a CSRF token. |
| Pages and assets | The four main pages and their CSS/JavaScript files respond successfully. |

The sample upload-to-result workflow was also checked in a browser; the validation screenshot above comes from that check.

Run the checks locally:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests use a temporary database and verify that the existing database remains unchanged. They do not edit your saved events. These checks cover the application routes and sample data; they are not a load test or a full security audit.

## Documentation

See the [project guide](documentation/PROJECT_GUIDE.md) for validation rules, backend details and troubleshooting. This is a local development app with no login system. Back up `database/l2_events.db` before moving or replacing your project folder.

## Author

**Adib Syahmi Bin Azman** · Final Year Project
