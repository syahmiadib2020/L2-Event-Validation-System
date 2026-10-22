"""HTTP routes for the L2 validator. Start with: python app.py"""

import base64
import json
import os
import secrets
import sqlite3
import time
from dataclasses import fields
from threading import Lock

from flask import Flask, abort, jsonify, render_template, request, send_file, session
from werkzeug.exceptions import HTTPException

from backend import database as db
from backend.engine import ValidationResult, SWA_STATE_NAMES
from backend.report_generator import generate_pdf_report_with_dashboard
from backend.pdf_parser import DashboardData
from backend.services import analyse_uploads, read_saved_result, serialise_result, update_record

app = Flask(__name__, template_folder='frontend/html', static_folder='frontend/assets', static_url_path='/static')
app.config.update(
    SECRET_KEY=os.environ.get('L2_SECRET_KEY') or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=64 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Strict',
)
db.init_db()

# Unsaved results stay on the server for two hours, scoped to one browser session.
analyses = {}
analysis_lock = Lock()


@app.before_request
def prepare_session():
    if 'browser_id' not in session:
        session['browser_id'] = secrets.token_urlsafe(24)
        session['csrf_token'] = secrets.token_urlsafe(24)
    if request.method in {'POST', 'PATCH', 'DELETE'}:
        if not secrets.compare_digest(request.headers.get('X-CSRF-Token', ''), session['csrf_token']):
            abort(403, 'Refresh this page before submitting the form.')


@app.context_processor
def template_helpers():
    return {'state_names': SWA_STATE_NAMES}


@app.errorhandler(HTTPException)
def http_error(error):
    if request.path.startswith('/api/'):
        return jsonify(error=error.description), error.code
    return render_template('error.html', error=error), error.code


@app.errorhandler(ValueError)
def invalid_input(error):
    return jsonify(error=str(error)), 400


@app.errorhandler(sqlite3.Error)
def database_error(error):
    app.logger.exception('Database operation failed')
    return jsonify(error='Could not access the database. Please try again.'), 500


def request_data():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, 'A JSON object is required.')
    return data


def get_analysis(token):
    now = time.time()
    with analysis_lock:
        for key in list(analyses):
            if now - analyses[key]['created'] > 7200:
                del analyses[key]
        entry = analyses.get(token)
        if not entry or entry['owner'] != session['browser_id']:
            abort(404, 'This analysis has expired. Upload the files and run validation again.')
        return entry


def get_record(row_id):
    record = db.get_event_by_id(row_id)
    if not record:
        abort(404, 'Record not found.')
    return record


@app.get('/')
def dashboard():
    records = db.get_all_events()
    relevant = sum(record['relevant'] == 'Relevant' for record in records)
    counts = {'SWA': 0, 'eSWA': 0, 'ALC': 0, 'Other / N/A': 0}
    for record in records:
        key = record['classification'] if record['classification'] in counts else 'Other / N/A'
        counts[key] += 1
    return render_template('dashboard.html', records=records[:6], total=len(records),
                           relevant=relevant, counts=counts)


@app.get('/analysis')
def analysis_page():
    return render_template('analysis.html', analysts=db.get_all_analysts())


@app.get('/event-history')
def history_page():
    return render_template('history.html', users=db.get_distinct_users())


@app.get('/reports')
def reports_page():
    return render_template('reports.html', records=db.get_all_events())


@app.post('/api/analysts')
def create_analyst():
    data = request_data()
    name = str(data.get('name', '')).strip()
    employee_id = str(data.get('employee_id', '')).strip()
    if not name or not employee_id:
        abort(400, 'Name and employee ID are required.')
    if db.get_analyst_by_employee_id(employee_id):
        abort(409, 'That employee ID already exists. Select the analyst from the list.')
    row_id = db.save_analyst(name, employee_id)
    return jsonify(id=row_id, name=name, employee_id=employee_id), 201


@app.post('/api/analyses')
def create_analysis():
    result, dashboard, analyst, file_status = analyse_uploads(request.form, request.files)
    payload = serialise_result(result, dashboard, analyst['name'])
    token = secrets.token_urlsafe(24)
    with analysis_lock:
        for key in list(analyses):
            entry = analyses[key]
            if time.time() - entry['created'] > 7200 or entry['owner'] == session['browser_id']:
                del analyses[key]
        if len(analyses) >= 32:
            abort(503, 'Too many open analyses. Please try again later.')
        analyses[token] = dict(result=result, dashboard=dashboard, analyst=analyst,
                               payload=payload, owner=session['browser_id'],
                               created=time.time(), saved_id=None)
    return jsonify(token=token, result=json.loads(payload), files=file_status), 201


@app.get('/api/analyses/<token>/report')
def analysis_report(token):
    return render_template('_report.html', result=json.loads(get_analysis(token)['payload']))


@app.get('/api/analyses/<token>/pdf')
def analysis_pdf(token):
    entry = get_analysis(token)
    report = generate_pdf_report_with_dashboard(entry['result'], entry['dashboard'])
    return send_file(report, mimetype='application/pdf', as_attachment=True,
                     download_name=f"L2_Report_{entry['result'].analysis_date[:10]}.pdf")


@app.post('/api/analyses/<token>/save')
def save_analysis(token):
    entry = get_analysis(token)
    with analysis_lock:
        if entry['saved_id'] is None:
            result = entry['result']
            entry['saved_id'] = db.save_event(
                date_time=result.analysis_date, van_number=result.vehicle_van,
                event_id=result.event_id, relevant='Relevant' if result.is_relevant else 'Not Relevant',
                classification=result.classification, user_name=entry['analyst']['name'],
                analyst_id=entry['analyst']['id'], session_id=result.session_id,
                result_json=entry['payload'], safer_email_time=result.safer_email_time,
            )
    return jsonify(id=entry['saved_id'])


@app.delete('/api/analyses/<token>')
def discard_analysis(token):
    get_analysis(token)
    with analysis_lock:
        analyses.pop(token, None)
    return jsonify(ok=True)


@app.get('/api/events')
def list_events():
    records = db.get_all_events(
        request.args.get('search', ''), request.args.get('relevance', 'All'),
        request.args.get('classification', 'All'), request.args.get('user', 'All'),
    )
    return jsonify([{key: value for key, value in record.items() if key != 'result_json'}
                    for record in records])


@app.patch('/api/events/<int:row_id>')
def edit_event(row_id):
    update_record(get_record(row_id), request_data())
    return jsonify(ok=True)


@app.post('/api/events/delete')
def delete_events():
    ids = request_data().get('ids')
    if not isinstance(ids, list) or not ids or len(ids) > 500 or any(type(i) is not int or i < 1 for i in ids):
        abort(400, 'Select between 1 and 500 valid records.')
    return jsonify(deleted=db.delete_events(ids))


@app.get('/api/events/<int:row_id>/report')
def saved_report(row_id):
    return render_template('_report.html', result=read_saved_result(get_record(row_id)))


@app.get('/api/events/<int:row_id>/pdf')
def saved_pdf(row_id):
    payload = read_saved_result(get_record(row_id))
    allowed = {field.name for field in fields(ValidationResult)}
    result = ValidationResult(**{key: value for key, value in payload.items() if key in allowed})
    for attribute in ['alc_state_timestamps', 'swa_all_state_timestamps']:
        setattr(result, attribute, {int(key): value for key, value in getattr(result, attribute).items()})
    from backend.time_utils import parse_datetime_string
    for attribute in ['ecall_local_dt', 'ecall_utc_dt', 'cdc_utc_dt']:
        value = getattr(result, attribute)
        if isinstance(value, str):
            setattr(result, attribute, parse_datetime_string(value))
    dashboard = DashboardData(images={key: base64.b64decode(value)
                                     for key, value in payload.get('dashboard_images', {}).items()})
    report = generate_pdf_report_with_dashboard(result, dashboard)
    return send_file(report, mimetype='application/pdf', as_attachment=True,
                     download_name=f'L2_Report_{row_id}.pdf')


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False, use_reloader=False)
