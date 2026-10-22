# L2 Event Validator

A final year project by Adib Syahmi Bin Azman (2023114045), for the L2 event analysis workflow at EDAG Holding Sdn Bhd.

The app checks vehicle signal files, classifies L2 events and creates PDF reports. Python handles the backend. HTML, CSS and JavaScript handle the website interface.

## Run the app

Double-click **start_app.bat**, then open **http://127.0.0.1:5000**.

Or run these commands in PowerShell:

```powershell
cd C:\Users\adib\Desktop\l2_validator_new
.\.venv\Scripts\python.exe app.py
```

Keep the terminal open. Press **Ctrl+C** or double-click **stop_app.bat** to stop the app. The stop script checks that the server on port 5000 belongs to this project before stopping it.

For first-time setup on another computer:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

## Folder structure

```text
l2_validator_new/
├── app.py                  # Start the Python web server
├── start_app.bat           # Double-click to run on Windows
├── requirements.txt        # Python packages
├── README.md               # Start here
├── frontend/               # Website design
│   ├── html/               # Page layouts
│   └── assets/
│       ├── css/            # Colours, fonts and layout
│       ├── js/             # Buttons, forms and browser actions
│       └── images/         # Website images
├── backend/                # Python validation and reporting functions
├── database/               # Saved events and analysts
├── sample_files/           # Example signal files
├── tests/                  # Automated checks
├── documentation/          # Detailed guide
├── backups/                # Backups and archived files
└── logs/                   # Local server logs
```

`.venv/` is the local Python environment, `backups/` holds backups and archived files, and `logs/` holds local server logs. These are local working folders rather than application source. `.idea/` contains personal editor settings. Python may create `__pycache__/` folders automatically; the Windows launcher avoids creating new bytecode caches.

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

## Checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests use a temporary database and compare all 12 sample events with their expected results. They do not edit your saved events.

See [documentation/PROJECT_GUIDE.md](documentation/PROJECT_GUIDE.md) for usage steps, validation rules and troubleshooting. Saved events and analysts are stored in `database/l2_events.db`; back up that file before moving or replacing the project.
