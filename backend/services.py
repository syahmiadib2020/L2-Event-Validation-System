"""Upload handling, sample loading, and report serialization shared by HTTP routes."""

import base64
from dataclasses import fields
from io import BytesIO
import json
from pathlib import Path

import pandas as pd

from . import database as db
from .engine import (
    FILE_REGISTRY,
    LARGE_UTC_GAP_WARNING_SECONDS,
    REQUIRED_FILE_TYPES,
    ValidationResult,
    detect_file_type,
    result_to_json,
    run_validation,
    validate_file,
)
from .pdf_parser import DashboardData, parse_dashboard_pdf
from .time_utils import (
    extract_tz_abbr,
    format_dt,
    gap_seconds,
    german_local_to_utc,
    is_german_dst,
    parse_datetime_string,
)

SAMPLE_DIRECTORY = Path(__file__).resolve().parents[1] / "sample_files"
SAMPLE_SUFFIXES = ("Active_Control", "SWA_Indicator", "Is_Crash", "Airbag_Deploy")


def read_signal(upload):
    return read_signal_bytes(upload.read(), upload.filename or "")


def read_signal_bytes(data: bytes, filename: str) -> pd.DataFrame:
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension == "csv":
        try:
            return pd.read_csv(BytesIO(data), encoding="utf-8")
        except UnicodeDecodeError:
            return pd.read_csv(BytesIO(data), encoding="latin1")
    if extension in {"xls", "xlsx"}:
        return pd.read_excel(BytesIO(data))
    raise ValueError("Use CSV, XLSX or XLS signal files.")


def normalise_link(raw: str) -> str:
    link = str(raw or "").strip()
    if not link:
        return ""
    if "://" not in link:
        link = "https://" + link
    if not link.lower().startswith(("http://", "https://")):
        raise ValueError("Use an http or https OneNote link.")
    return link


def _validate_signal_frame(frame: pd.DataFrame, filename: str):
    file_type = detect_file_type(frame)
    if file_type is None:
        raise ValueError("The required signal columns were not found.")
    errors = validate_file(frame, file_type)
    time_column = next(
        (col for col in frame if str(col).strip().strip('"').lower() == "trelms"),
        None,
    )
    if time_column is not None:
        timestamps = pd.to_numeric(frame[time_column], errors="coerce")
        if timestamps.isna().any() or timestamps.isin([float("inf"), float("-inf")]).any():
            errors.append("All trelms timestamps must be finite numbers.")
        frame[time_column] = timestamps
    if errors:
        raise ValueError("; ".join(errors))
    return file_type, frame


def inspect_uploads(uploads) -> list:
    """Identify which required signal slot each uploaded file belongs to."""
    inspected = []
    for upload in uploads:
        name = upload.filename or "unnamed"
        try:
            frame = read_signal(upload)
            file_type, _ = _validate_signal_frame(frame, name)
            inspected.append({
                "name": name,
                "slot": file_type,
                "label": FILE_REGISTRY[file_type]["description"],
                "rows": int(len(frame)),
                "ok": True,
                "error": None,
            })
        except Exception as error:
            inspected.append({
                "name": name,
                "slot": None,
                "label": None,
                "rows": 0,
                "ok": False,
                "error": str(error),
            })
    return inspected


def list_sample_events() -> list:
    """Return available complete sample event prefixes from sample_files/."""
    if not SAMPLE_DIRECTORY.is_dir():
        return []
    prefixes = []
    for path in sorted(SAMPLE_DIRECTORY.glob("*_Active_Control.csv")):
        prefix = path.name[:-len("_Active_Control.csv")]
        if all((SAMPLE_DIRECTORY / f"{prefix}_{suffix}.csv").is_file() for suffix in SAMPLE_SUFFIXES):
            prefixes.append(prefix)
    return prefixes


def _resolve_analyst(form):
    try:
        analyst_id = int(form.get("analyst_id", ""))
    except (TypeError, ValueError):
        raise ValueError("Select an analyst before running validation.")
    analyst = next((a for a in db.get_all_analysts() if a["id"] == analyst_id), None)
    if analyst is None:
        raise ValueError("The selected analyst no longer exists.")
    return analyst


def _parse_optional_times(ecall: str, cdc: str):
    for label, value in (("E-Call", ecall), ("CDC", cdc)):
        if value and value != "N/A" and parse_datetime_string(value) is None:
            raise ValueError(f"Check the {label} date and time.")


def analyse_uploads(form, files):
    analyst = _resolve_analyst(form)
    detected, file_status = {}, []
    uploads = files.getlist("signals")
    if len(uploads) != 4:
        raise ValueError("Upload exactly four signal files, one for each required type.")
    for upload in uploads:
        try:
            frame = read_signal(upload)
            file_type, frame = _validate_signal_frame(frame, upload.filename or "")
            if file_type in detected:
                raise ValueError("Duplicate signal type. Upload one file for each type.")
            detected[file_type] = frame
            file_status.append({
                "name": upload.filename,
                "slot": file_type,
                "type": FILE_REGISTRY[file_type]["description"],
            })
        except Exception as error:
            raise ValueError(f"{upload.filename}: {error}") from error
    missing = [FILE_REGISTRY[key]["description"] for key in REQUIRED_FILE_TYPES if key not in detected]
    if missing:
        raise ValueError("Still required: " + ", ".join(missing))

    ecall = form.get("safer_email_time", "").strip()
    cdc = form.get("cdc_utc_time", "").strip()
    _parse_optional_times(ecall, cdc)

    dashboard = None
    pdf = files.get("dashboard")
    if pdf and pdf.filename:
        if not pdf.filename.lower().endswith(".pdf"):
            raise ValueError("The dashboard must be a PDF file.")
        dashboard = parse_dashboard_pdf(pdf.read())
        if dashboard.errors:
            raise ValueError("Dashboard PDF: " + "; ".join(dashboard.errors))

    result = run_validation(
        active_control_df=detected["active_control"],
        swa_df=detected["swa"],
        crash_df=detected["is_crash"],
        airbag_df=detected["airbag"],
        event_id=form.get("event_id", "").strip() or "N/A",
        vehicle_van=form.get("vehicle_van", "").strip() or "N/A",
        session_id=dashboard.session_id if dashboard else "N/A",
        dashboard_timestamp=dashboard.date_range if dashboard else "N/A",
        safer_email_time=ecall or "N/A",
        cdc_utc_time=cdc or "N/A",
    )
    if result.errors:
        raise ValueError("; ".join(result.errors))
    return result, dashboard, analyst, file_status


def analyse_sample(prefix: str, data: dict):
    """Run validation on a bundled sample event prefix."""
    valid_prefixes = list_sample_events()
    if prefix not in valid_prefixes:
        raise ValueError("Selected sample event was not found.")
    analyst = _resolve_analyst(data)

    detected, file_status = {}, []
    for suffix in SAMPLE_SUFFIXES:
        path = SAMPLE_DIRECTORY / f"{prefix}_{suffix}.csv"
        frame = read_signal_bytes(path.read_bytes(), path.name)
        file_type, frame = _validate_signal_frame(frame, path.name)
        detected[file_type] = frame
        file_status.append({
            "name": path.name,
            "slot": file_type,
            "type": FILE_REGISTRY[file_type]["description"],
        })

    ecall = str(data.get("safer_email_time", "") or "").strip()
    cdc = str(data.get("cdc_utc_time", "") or "").strip()
    _parse_optional_times(ecall, cdc)

    event_id = str(data.get("event_id", "") or "").strip() or prefix
    vehicle_van = str(data.get("vehicle_van", "") or "").strip() or "SAMPLE-VAN"

    result = run_validation(
        active_control_df=detected["active_control"],
        swa_df=detected["swa"],
        crash_df=detected["is_crash"],
        airbag_df=detected["airbag"],
        event_id=event_id,
        vehicle_van=vehicle_van,
        session_id="N/A",
        dashboard_timestamp="N/A",
        safer_email_time=ecall or "N/A",
        cdc_utc_time=cdc or "N/A",
    )
    if result.errors:
        raise ValueError("; ".join(result.errors))
    return result, None, analyst, file_status


def _recompute_time_fields(result: ValidationResult, ecall: str, cdc: str):
    _parse_optional_times(ecall, cdc)
    result.safer_email_time = ecall or "N/A"
    result.cdc_utc_time = cdc or "N/A"

    local = parse_datetime_string(ecall)
    tz = extract_tz_abbr(ecall)
    cdc_dt = parse_datetime_string(cdc)

    result.ecall_local_dt = local
    result.cdc_utc_dt = cdc_dt
    if local is not None:
        if not tz:
            tz = "CEST" if is_german_dst(local) else "CET"
        result.ecall_tz = tz
        result.ecall_utc_dt = german_local_to_utc(local)
        result.ecall_utc_time = format_dt(result.ecall_utc_dt)
    else:
        result.ecall_tz = ""
        result.ecall_utc_dt = None
        result.ecall_utc_time = "N/A"

    result.utc_gap_seconds = gap_seconds(result.ecall_utc_dt, result.cdc_utc_dt)
    result.warnings = [w for w in result.warnings if not w.startswith("UTC Time Gap is unusually large")]
    if result.utc_gap_seconds is not None and result.utc_gap_seconds >= LARGE_UTC_GAP_WARNING_SECONDS:
        gap_min = result.utc_gap_seconds / 60
        result.warnings.append(
            f"UTC Time Gap is unusually large ({gap_min:.0f} min). This commonly happens when the same clock "
            f"reading was typed into both 'E-Call (Safer Email Time)' and 'CDC Time (UTC)' — the E-Call time is "
            f"converted from Germany local time (CET/CEST) to UTC, while the CDC time is used as-is. Double-check "
            f"that 'CDC Time (UTC)' is the CDC dashboard's own UTC timestamp, not a copy of the E-Call time."
        )


def update_analysis_metadata(entry: dict, data: dict):
    """Update metadata fields on an active unsaved analysis without re-running signal checks."""
    result = entry["result"]
    if "event_id" in data:
        result.event_id = str(data.get("event_id") or "").strip() or "N/A"
    if "vehicle_van" in data:
        result.vehicle_van = str(data.get("vehicle_van") or "").strip() or "N/A"
    if "safer_email_time" in data or "cdc_utc_time" in data:
        ecall = str(
            data["safer_email_time"] if "safer_email_time" in data else (result.safer_email_time or "")
        ).strip()
        cdc = str(
            data["cdc_utc_time"] if "cdc_utc_time" in data else (result.cdc_utc_time or "")
        ).strip()
        if ecall == "N/A":
            ecall = ""
        if cdc == "N/A":
            cdc = ""
        _recompute_time_fields(result, ecall, cdc)
    entry["payload"] = serialise_result(result, entry["dashboard"], entry["analyst"]["name"])


def serialise_result(result, dashboard, analyst_name):
    payload = json.loads(result_to_json(result))
    payload["user_name"] = analyst_name
    if dashboard and dashboard.images:
        payload["dashboard_images"] = {
            key: base64.b64encode(image).decode("ascii")
            for key, image in dashboard.images.items()
        }
    return json.dumps(payload)


def result_from_dict(payload: dict):
    """Reconstruct (ValidationResult, DashboardData) from a saved JSON payload."""
    allowed = {field.name for field in fields(ValidationResult)}
    result = ValidationResult(**{key: value for key, value in payload.items() if key in allowed})
    for attribute in ("alc_state_timestamps", "swa_all_state_timestamps"):
        setattr(result, attribute, {int(key): value for key, value in getattr(result, attribute).items()})
    for attribute in ("ecall_local_dt", "ecall_utc_dt", "cdc_utc_dt"):
        value = getattr(result, attribute)
        if isinstance(value, str):
            setattr(result, attribute, parse_datetime_string(value))
    dashboard = DashboardData(
        images={
            key: base64.b64decode(value)
            for key, value in payload.get("dashboard_images", {}).items()
        }
    )
    return result, dashboard


def read_saved_result(record):
    if not record.get("result_json"):
        raise ValueError("This older record has no saved validation result.")
    try:
        result = json.loads(record["result_json"])
    except (TypeError, ValueError):
        raise ValueError("The saved result could not be read.")
    if not isinstance(result, dict):
        raise ValueError("The saved result is not valid report data.")
    for key, value in (
        ("event_id", record["event_id"]),
        ("vehicle_van", record["van_number"]),
        ("user_name", record["user_name"]),
    ):
        result[key] = value or "N/A"
    return result


def update_record(record, data):
    event_id = str(data.get("event_id", record["event_id"] or "")).strip()
    van = str(data.get("van_number", record["van_number"] or "")).strip()
    link = normalise_link(data.get("onenote_link", record["onenote_link"] or ""))
    notes = str(data.get("notes", record["notes"] or "")).strip()
    ecall = str(data.get("safer_email_time", record["safer_email_time"] or "")).strip()
    cdc_provided = "cdc_utc_time" in data
    cdc = str(data.get("cdc_utc_time", "") or "").strip()

    if ecall and ecall != "N/A" and parse_datetime_string(ecall) is None:
        raise ValueError("Check the E-Call date and time.")
    if cdc_provided and cdc and cdc != "N/A" and parse_datetime_string(cdc) is None:
        raise ValueError("Check the CDC date and time.")

    payload = record.get("result_json")
    if payload:
        result = read_saved_result(record)
        effective_cdc = cdc if cdc_provided else (result.get("cdc_utc_time") or "")
        if effective_cdc == "N/A":
            effective_cdc = ""
        effective_ecall = "" if ecall == "N/A" else ecall

        result.update(
            event_id=event_id or "N/A",
            vehicle_van=van or "N/A",
            safer_email_time=effective_ecall or "N/A",
            cdc_utc_time=effective_cdc or "N/A",
        )
        ecall_changed = ecall != (record.get("safer_email_time") or "")
        if ecall_changed or cdc_provided:
            local = parse_datetime_string(effective_ecall)
            utc = german_local_to_utc(local) if local else None
            cdc_dt = parse_datetime_string(effective_cdc)
            tz = extract_tz_abbr(effective_ecall)
            if local is not None and not tz:
                tz = "CEST" if is_german_dst(local) else "CET"
            result.update(
                ecall_tz=tz if local else "",
                ecall_local_dt=local.isoformat() if local else None,
                ecall_utc_dt=utc.isoformat() if utc else None,
                ecall_utc_time=format_dt(utc),
                cdc_utc_dt=cdc_dt.isoformat() if cdc_dt else None,
                utc_gap_seconds=gap_seconds(utc, cdc_dt),
            )
        payload = json.dumps(result)

    db.update_event_record(
        row_id=record["id"],
        event_id=event_id,
        van_number=van,
        onenote_link=link,
        notes=notes,
        safer_email_time=ecall,
        result_json=payload,
    )
