"""Upload handling and report data shared by the HTTP routes."""

import base64
import json
from io import BytesIO

import pandas as pd

from . import database as db
from .engine import FILE_REGISTRY, REQUIRED_FILE_TYPES, detect_file_type, validate_file, run_validation, result_to_json
from .pdf_parser import parse_dashboard_pdf
from .time_utils import parse_datetime_string, german_local_to_utc, gap_seconds, format_dt


def read_signal(upload):
    data = upload.read()
    extension = upload.filename.rsplit('.', 1)[-1].lower()
    if extension == 'csv':
        try:
            return pd.read_csv(BytesIO(data), encoding='utf-8')
        except UnicodeDecodeError:
            return pd.read_csv(BytesIO(data), encoding='latin1')
    if extension in {'xls', 'xlsx'}:
        return pd.read_excel(BytesIO(data))
    raise ValueError('Use CSV, XLSX or XLS signal files.')


def analyse_uploads(form, files):
    try:
        analyst_id = int(form.get('analyst_id', ''))
    except (TypeError, ValueError):
        raise ValueError('Select an analyst before running validation.')
    analyst = next((a for a in db.get_all_analysts() if a['id'] == analyst_id), None)
    if analyst is None:
        raise ValueError('The selected analyst no longer exists.')
    detected, file_status = {}, []
    uploads = files.getlist('signals')
    if len(uploads) != 4:
        raise ValueError('Upload exactly four signal files, one for each required type.')
    for upload in uploads:
        try:
            frame = read_signal(upload)
            file_type = detect_file_type(frame)
            if file_type is None:
                raise ValueError('The required signal columns were not found.')
            if file_type in detected:
                raise ValueError('Duplicate signal type. Upload one file for each type.')
            errors = validate_file(frame, file_type)
            time_column = next((column for column in frame if str(column).strip().strip('"').lower() == 'trelms'), None)
            if time_column is not None:
                timestamps = pd.to_numeric(frame[time_column], errors='coerce')
                if timestamps.isna().any() or timestamps.isin([float('inf'), float('-inf')]).any():
                    errors.append('All trelms timestamps must be finite numbers.')
                frame[time_column] = timestamps
            if errors:
                raise ValueError('; '.join(errors))
            detected[file_type] = frame
            file_status.append({'name': upload.filename, 'type': FILE_REGISTRY[file_type]['description']})
        except Exception as error:
            raise ValueError(f'{upload.filename}: {error}') from error
    missing = [FILE_REGISTRY[key]['description'] for key in REQUIRED_FILE_TYPES if key not in detected]
    if missing:
        raise ValueError('Still required: ' + ', '.join(missing))
    ecall = form.get('safer_email_time', '').strip()
    cdc = form.get('cdc_utc_time', '').strip()
    for label, value in [('E-Call', ecall), ('CDC', cdc)]:
        if value and parse_datetime_string(value) is None:
            raise ValueError(f'Check the {label} date and time.')
    dashboard = None
    pdf = files.get('dashboard')
    if pdf and pdf.filename:
        if not pdf.filename.lower().endswith('.pdf'):
            raise ValueError('The dashboard must be a PDF file.')
        dashboard = parse_dashboard_pdf(pdf.read())
        if dashboard.errors:
            raise ValueError('Dashboard PDF: ' + '; '.join(dashboard.errors))
    result = run_validation(
        active_control_df=detected['active_control'], swa_df=detected['swa'],
        crash_df=detected['is_crash'], airbag_df=detected['airbag'],
        event_id=form.get('event_id', '').strip() or 'N/A',
        vehicle_van=form.get('vehicle_van', '').strip() or 'N/A',
        session_id=dashboard.session_id if dashboard else 'N/A',
        dashboard_timestamp=dashboard.date_range if dashboard else 'N/A',
        safer_email_time=ecall or 'N/A', cdc_utc_time=cdc or 'N/A',
    )
    if result.errors:
        raise ValueError('; '.join(result.errors))
    return result, dashboard, analyst, file_status


def serialise_result(result, dashboard, analyst_name):
    payload = json.loads(result_to_json(result))
    payload['user_name'] = analyst_name
    if dashboard and dashboard.images:
        payload['dashboard_images'] = {key: base64.b64encode(image).decode('ascii')
                                       for key, image in dashboard.images.items()}
    return json.dumps(payload)


def read_saved_result(record):
    if not record.get('result_json'):
        raise ValueError('This older record has no saved validation result.')
    try:
        result = json.loads(record['result_json'])
    except (TypeError, ValueError):
        raise ValueError('The saved result could not be read.')
    if not isinstance(result, dict):
        raise ValueError('The saved result is not valid report data.')
    for key, value in [('event_id', record['event_id']), ('vehicle_van', record['van_number']),
                       ('user_name', record['user_name'])]:
        result[key] = value or 'N/A'
    return result


def update_record(record, data):
    event_id = str(data.get('event_id', record['event_id'] or '')).strip()
    van = str(data.get('van_number', record['van_number'] or '')).strip()
    link = str(data.get('onenote_link', record['onenote_link'] or '')).strip()
    notes = str(data.get('notes', record['notes'] or '')).strip()
    ecall = str(data.get('safer_email_time', record['safer_email_time'] or '')).strip()
    if ecall and ecall != 'N/A' and parse_datetime_string(ecall) is None:
        raise ValueError('Check the E-Call date and time.')
    if link:
        if '://' not in link:
            link = 'https://' + link
        if not link.lower().startswith(('http://', 'https://')):
            raise ValueError('Use an http or https OneNote link.')
    payload = record.get('result_json')
    if payload:
        result = read_saved_result(record)
        result.update(event_id=event_id or 'N/A', vehicle_van=van or 'N/A', safer_email_time=ecall or 'N/A')
        if ecall != (record.get('safer_email_time') or ''):
            local = parse_datetime_string(ecall)
            utc = german_local_to_utc(local) if local else None
            result.update(ecall_local_dt=local.isoformat() if local else None,
                          ecall_utc_dt=utc.isoformat() if utc else None, ecall_utc_time=format_dt(utc),
                          utc_gap_seconds=gap_seconds(utc, parse_datetime_string(result.get('cdc_utc_time', ''))))
        payload = json.dumps(result)
    connection = db.get_connection()
    try:
        with connection:
            connection.execute('''UPDATE events SET event_id=?, van_number=?, onenote_link=?,
                                notes=?, safer_email_time=?, result_json=? WHERE id=?''',
                               (event_id, van, link, notes, ecall, payload, record['id']))
    finally:
        connection.close()
