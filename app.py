"""HTTP routes for the L2 validator. Start with: python app.py"""

import csv
import io
import json
import os
import secrets
import sqlite3
import time
from threading import Lock

from flask import Flask, Response, abort, jsonify, render_template, request, send_file, session
from werkzeug.exceptions import HTTPException

from backend import database as db
from backend.engine import SWA_STATE_NAMES
from backend.report_generator import generate_pdf_report_with_dashboard
from backend.services import (
    analyse_sample,
    analyse_uploads,
    inspect_uploads,
    list_sample_events,
    normalise_link,
    read_saved_result,
    result_from_dict,
    serialise_result,
    update_analysis_metadata,
    update_record,
)

app = Flask(__name__, template_folder="frontend/html", static_folder="frontend/assets", static_url_path="/static")
app.config.update(
    SECRET_KEY=os.environ.get("L2_SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=64 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Strict",
)
db.init_db()

# Unsaved results stay on the server for two hours, scoped to one browser session.
analyses = {}
analysis_lock = Lock()


@app.before_request
def prepare_session():
    if "browser_id" not in session:
        session["browser_id"] = secrets.token_urlsafe(24)
        session["csrf_token"] = secrets.token_urlsafe(24)
    if request.method in {"POST", "PATCH", "DELETE"}:
        if not secrets.compare_digest(request.headers.get("X-CSRF-Token", ""), session["csrf_token"]):
            abort(403, "Refresh this page before submitting the form.")


@app.context_processor
def template_helpers():
    return {"state_names": SWA_STATE_NAMES}


@app.errorhandler(HTTPException)
def http_error(error):
    if request.path.startswith("/api/"):
        return jsonify(error=error.description), error.code
    return render_template("error.html", error=error), error.code


@app.errorhandler(ValueError)
def invalid_input(error):
    return jsonify(error=str(error)), 400


@app.errorhandler(sqlite3.Error)
def database_error(error):
    app.logger.exception("Database operation failed")
    return jsonify(error="Could not access the database. Please try again."), 500


def request_data():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, "A JSON object is required.")
    return data


def _store_analysis(result, dashboard, analyst):
    payload = serialise_result(result, dashboard, analyst["name"])
    token = secrets.token_urlsafe(24)
    with analysis_lock:
        for key in list(analyses):
            entry = analyses[key]
            if time.time() - entry["created"] > 7200 or entry["owner"] == session["browser_id"]:
                del analyses[key]
        if len(analyses) >= 32:
            abort(503, "Too many open analyses. Please try again later.")
        analyses[token] = dict(
            result=result,
            dashboard=dashboard,
            analyst=analyst,
            payload=payload,
            owner=session["browser_id"],
            created=time.time(),
            saved_id=None,
        )
    return token, payload


def get_analysis(token):
    now = time.time()
    with analysis_lock:
        for key in list(analyses):
            if now - analyses[key]["created"] > 7200:
                del analyses[key]
        entry = analyses.get(token)
        if not entry or entry["owner"] != session["browser_id"]:
            abort(404, "This analysis has expired. Upload the files and run validation again.")
        return entry


def get_record(row_id):
    record = db.get_event_by_id(row_id)
    if not record:
        abort(404, "Record not found.")
    return record


def _csv_safe(value):
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


@app.get("/")
def dashboard():
    records = db.get_all_events()
    total = len(records)
    relevant = sum(record["relevant"] == "Relevant" for record in records)
    not_relevant = total - relevant
    relevance_pct = round((relevant / total) * 100) if total else 0
    missing_ref = sum(1 for record in records if not (record.get("onenote_link") or "").strip())
    analyst_count = len(db.get_all_analysts())
    counts = {"SWA": 0, "eSWA": 0, "ALC": 0, "Other / N/A": 0}
    for record in records:
        key = record["classification"] if record["classification"] in counts else "Other / N/A"
        counts[key] += 1
    return render_template(
        "dashboard.html",
        records=records[:8],
        total=total,
        relevant=relevant,
        not_relevant=not_relevant,
        relevance_pct=relevance_pct,
        missing_ref=missing_ref,
        analyst_count=analyst_count,
        counts=counts,
    )


@app.get("/analysis")
def analysis_page():
    return render_template(
        "analysis.html",
        analysts=db.get_all_analysts(),
        samples=list_sample_events(),
    )


@app.get("/event-history")
def history_page():
    return render_template("history.html", users=db.get_distinct_users())


@app.get("/reports")
def reports_page():
    return render_template("reports.html", records=db.get_all_events())


@app.get("/api/samples")
def get_samples():
    return jsonify(samples=list_sample_events())


@app.post("/api/inspect-files")
def inspect_files():
    uploads = request.files.getlist("signals")
    if not uploads:
        abort(400, "No signal files provided.")
    return jsonify(files=inspect_uploads(uploads))


@app.post("/api/analysts")
def create_analyst():
    data = request_data()
    name = str(data.get("name", "")).strip()
    employee_id = str(data.get("employee_id", "")).strip()
    if not name or not employee_id:
        abort(400, "Name and employee ID are required.")
    if db.get_analyst_by_employee_id(employee_id):
        abort(409, "That employee ID already exists. Select the analyst from the list.")
    row_id = db.save_analyst(name, employee_id)
    return jsonify(id=row_id, name=name, employee_id=employee_id), 201


@app.post("/api/analyses")
def create_analysis():
    result, dashboard_data, analyst, file_status = analyse_uploads(request.form, request.files)
    token, payload = _store_analysis(result, dashboard_data, analyst)
    return jsonify(token=token, result=json.loads(payload), files=file_status), 201


@app.post("/api/analyses/sample")
def create_sample_analysis():
    data = request_data()
    prefix = str(data.get("prefix", "")).strip()
    result, dashboard_data, analyst, file_status = analyse_sample(prefix, data)
    token, payload = _store_analysis(result, dashboard_data, analyst)
    return jsonify(token=token, result=json.loads(payload), files=file_status), 201


@app.patch("/api/analyses/<token>")
def patch_analysis(token):
    entry = get_analysis(token)
    data = request_data()
    with analysis_lock:
        update_analysis_metadata(entry, data)
    return jsonify(ok=True, result=json.loads(entry["payload"]))


@app.get("/api/analyses/<token>/report")
def analysis_report(token):
    return render_template("_report.html", result=json.loads(get_analysis(token)["payload"]))


@app.get("/api/analyses/<token>/pdf")
def analysis_pdf(token):
    entry = get_analysis(token)
    report = generate_pdf_report_with_dashboard(entry["result"], entry["dashboard"])
    return send_file(
        report,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"L2_Report_{entry['result'].analysis_date[:10]}.pdf",
    )


@app.post("/api/analyses/<token>/save")
def save_analysis(token):
    entry = get_analysis(token)
    data = request.get_json(silent=True) if request.is_json else {}
    if data is None:
        data = {}
    if not isinstance(data, dict):
        abort(400, "A JSON object is required.")

    onenote_link = normalise_link(data.get("onenote_link", ""))
    notes = str(data.get("notes", "") or "").strip()

    with analysis_lock:
        if any(k in data for k in ("event_id", "vehicle_van", "safer_email_time", "cdc_utc_time")):
            update_analysis_metadata(entry, data)
        if entry["saved_id"] is None:
            result = entry["result"]
            entry["saved_id"] = db.save_event(
                date_time=result.analysis_date,
                van_number=result.vehicle_van,
                event_id=result.event_id,
                relevant="Relevant" if result.is_relevant else "Not Relevant",
                classification=result.classification,
                user_name=entry["analyst"]["name"],
                analyst_id=entry["analyst"]["id"],
                session_id=result.session_id,
                onenote_link=onenote_link,
                notes=notes,
                result_json=entry["payload"],
                safer_email_time=result.safer_email_time,
            )
    return jsonify(id=entry["saved_id"])


@app.delete("/api/analyses/<token>")
def discard_analysis(token):
    get_analysis(token)
    with analysis_lock:
        analyses.pop(token, None)
    return jsonify(ok=True)


@app.get("/api/events")
def list_events():
    records = db.get_all_events(
        request.args.get("search", ""),
        request.args.get("relevance", "All"),
        request.args.get("classification", "All"),
        request.args.get("user", "All"),
    )
    return jsonify(records)


@app.get("/api/events/export.csv")
def export_events_csv():
    records = db.get_all_events(
        request.args.get("search", ""),
        request.args.get("relevance", "All"),
        request.args.get("classification", "All"),
        request.args.get("user", "All"),
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "ID", "Event ID", "VAN Number", "Analysis Date", "Analyst",
        "Relevance", "Classification", "Session ID", "E-Call Time",
        "OneNote Link", "Notes",
    ])
    for r in records:
        writer.writerow([
            r.get("id", ""),
            _csv_safe(r.get("event_id", "")),
            _csv_safe(r.get("van_number", "")),
            _csv_safe(r.get("date_time", "")),
            _csv_safe(r.get("user_name", "")),
            _csv_safe(r.get("relevant", "")),
            _csv_safe(r.get("classification", "")),
            _csv_safe(r.get("session_id", "")),
            _csv_safe(r.get("safer_email_time", "")),
            _csv_safe(r.get("onenote_link", "")),
            _csv_safe(r.get("notes", "")),
        ])
    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="l2_events_export.csv"'},
    )


@app.get("/api/events/<int:row_id>")
def get_event_detail(row_id):
    record = get_record(row_id)
    cdc_utc_time = ""
    if record.get("result_json"):
        try:
            cdc_val = json.loads(record["result_json"]).get("cdc_utc_time", "")
            cdc_utc_time = "" if cdc_val == "N/A" else cdc_val
        except (TypeError, ValueError):
            cdc_utc_time = ""
    summary = {k: v for k, v in record.items() if k != "result_json"}
    summary["cdc_utc_time"] = cdc_utc_time
    return jsonify(summary)


@app.patch("/api/events/<int:row_id>")
def edit_event(row_id):
    update_record(get_record(row_id), request_data())
    return jsonify(ok=True)


@app.post("/api/events/delete")
def delete_events():
    ids = request_data().get("ids")
    if not isinstance(ids, list) or not ids or len(ids) > 500 or any(type(i) is not int or i < 1 for i in ids):
        abort(400, "Select between 1 and 500 valid records.")
    return jsonify(deleted=db.delete_events(ids))


@app.get("/api/events/<int:row_id>/report")
def saved_report(row_id):
    return render_template("_report.html", result=read_saved_result(get_record(row_id)))


@app.get("/api/events/<int:row_id>/pdf")
def saved_pdf(row_id):
    payload = read_saved_result(get_record(row_id))
    result, dashboard_data = result_from_dict(payload)
    report = generate_pdf_report_with_dashboard(result, dashboard_data)
    return send_file(
        report,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"L2_Report_{row_id}.pdf",
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
