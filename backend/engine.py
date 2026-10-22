"""
Automated L2 Event Validation Engine
EDAG Holding Sdn Bhd - FYP Adib Syahmi 2023114045

Required files (4):
  1. Active Control  (ACNS, Warning State, HOO130, is_hoo_active)
  2. SWA & Indicator Direction & Stalks
  3. Is Crash
  4. Airbag Deploy Status
"""

import json
import pandas as pd
from dataclasses import dataclass, field, asdict
from typing import Optional
from datetime import datetime

from .time_utils import (parse_datetime_string, german_local_to_utc, gap_seconds,
                        format_dt, extract_tz_abbr, is_german_dst)

FILE_REGISTRY = {
    "active_control": {
        "required_columns": ["trelms", "is_hoo_active"],
        "optional_columns": [
            "activecontrolnominalstate_val_lsadlt",
            "warningstate_val_lsadlt",
            "hoo130state_val_lsadlt",
        ],
        "description": "Active Control Nominal State & HOO Status",
    },
    "swa": {
        "required_columns": ["trelms", "qualifierfunctionswa_val_lateralfunctionsstatusandforesight"],
        "optional_columns": [
            "requestindicatordirection_val_requestindicatordirection",
            "opcolstalksupdown_val_indicatorsteeringcolumn",
        ],
        "description": "SWA / Indicator Direction & Stalks",
    },
    "is_crash": {
        "required_columns": ["trelms", "is_crash"],
        "optional_columns": [],
        "description": "Is Crash",
    },
    "airbag": {
        "required_columns": ["trelms", "is_airbag_deployed"],
        "optional_columns": [],
        "description": "Airbag Deploy Status",
    },
}

REQUIRED_FILE_TYPES = ["active_control", "swa", "is_crash", "airbag"]

STATE_145, STATE_146, STATE_147, STATE_148 = 145.0, 146.0, 147.0, 148.0
ALC_STATES = {STATE_145, STATE_146, STATE_147, STATE_148}
SWA_DURATION_THRESHOLD_MS = 1000
LARGE_UTC_GAP_WARNING_SECONDS = 600  # 10 min — real E-Call/CDC gaps are normally seconds, not tens of minutes

SWA_STATE_NAMES = {
    16:  "Function_Ready",
    145: "Function_Active_Lane_Change_Initiated",
    146: "Function_Active_Lane_Change_Executed",
    147: "Function_Active_Lane_Change_Completed",
    148: "Function_Active_Lane_Change_Aborted",
    224: "Function_Not_Available",
}

ACNS_NAMES = {
    0: "Init", 1: "HooLaneChange", 2: "HooLaneChangeAborted",
    3: "HooAborted", 4: "Hoo", 5: "HooFollowLaneWithObject",
    6: "HooFollowObject", 7: "HooFollowLaneAborted", 8: "HooFollowObjectAborted",
    9: "HooFollowLane", 10: "Hoo130FollowLane", 11: "Idle",
}

WARNING_STATE_NAMES = {
    0: "NoWarning", 1: "LsaNoControl", 2: "LsaWarning",
    3: "LsaControl", 4: "LsaEmergency",
}


@dataclass
class ValidationResult:
    event_id:            str = "N/A"
    analysis_date:       str = ""
    vehicle_van:         str = "N/A"
    session_id:          str = "N/A"
    safer_email_time:    str = "N/A"
    dashboard_timestamp: str = "N/A"
    cdc_utc_time:        str = "N/A"
    ecall_utc_time:       str = "N/A"
    ecall_tz:             str = ""
    ecall_local_dt:       Optional[datetime] = None
    ecall_utc_dt:         Optional[datetime] = None
    cdc_utc_dt:           Optional[datetime] = None
    utc_gap_seconds:     Optional[float] = None

    session_duration_ms:  Optional[float] = None
    session_duration_min: Optional[float] = None
    crash_minute:         Optional[float] = None
    window_start_ms:      Optional[float] = None
    window_start_min:     Optional[float] = None

    crash_anchor_trelms:  Optional[float] = None
    crash_anchor_source:  str = "session_end"
    window_end_ms:        Optional[float] = None
    airbag_first_trelms:  Optional[float] = None
    crash_first_trelms:   Optional[float] = None

    hoo_active:            bool = False
    hoo_active_timestamps: list = field(default_factory=list)
    hoo_start_trelms:      Optional[float] = None
    hoo_end_trelms:        Optional[float] = None
    hoo_start_min:         Optional[float] = None
    hoo_end_min:           Optional[float] = None
    acns_value:            Optional[float] = None
    acns_name:             str = "Unknown"
    warning_state_value:   Optional[float] = None
    warning_state_name:    str = "Unknown"

    alc_active:               bool = False
    alc_states_found:         list = field(default_factory=list)
    alc_state_timestamps:     dict = field(default_factory=dict)
    swa_all_states_found:     list = field(default_factory=list)
    swa_all_state_timestamps: dict = field(default_factory=dict)

    state_145_trelms:  Optional[float] = None
    state_145_min:     Optional[float] = None
    state_146_trelms:  Optional[float] = None
    state_146_min:     Optional[float] = None
    duration_ms:       Optional[float] = None
    duration_s:        Optional[float] = None
    classification:    str = "N/A"
    indicator_at_145:      Optional[float] = None
    indicator_active:      Optional[bool] = None
    indicator_context:     list = field(default_factory=list)  # rows near State 145 for evidence

    airbag_deployed:   Optional[bool] = None
    is_crash_visible:  Optional[bool] = None

    is_relevant:         bool = False
    not_relevant_reason: str = ""
    justification:       str = ""

    errors:   list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def _normalise_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    def _clean(c):
        try:
            c = c.encode("latin1").decode("utf-8-sig")
        except Exception:
            pass
        return (c.strip().strip('"').strip("'").lower()
                 .replace(" (min)", "").replace(" (max)", "").replace(" (avg)", ""))
    df.columns = [_clean(c) for c in df.columns]
    return df


def _find_column(df: pd.DataFrame, candidates: list) -> Optional[str]:
    for c in candidates:
        if c in df.columns:
            return c
    return None


def detect_file_type(df: pd.DataFrame) -> Optional[str]:
    df_norm = _normalise_columns(df)
    cols = set(df_norm.columns)
    for ftype, spec in FILE_REGISTRY.items():
        required = set(c.lower() for c in spec["required_columns"])
        if required.issubset(cols):
            return ftype
    return None


def validate_file(df: pd.DataFrame, file_type: str) -> list:
    errors = []
    df_norm = _normalise_columns(df)
    spec = FILE_REGISTRY.get(file_type, {})
    for col in spec.get("required_columns", []):
        if col.lower() not in df_norm.columns:
            errors.append(f"Missing required column: '{col}'")
    if "trelms" in df_norm.columns and df_norm["trelms"].isna().all():
        errors.append("Column 'trelms' contains no valid timestamps.")
    return errors


def _trelms_to_minutes(trelms: float, session_start: float) -> float:
    return round((trelms - session_start) / 60000, 2)


def _find_last_cluster(timestamps: list, gap_ms: float = 5000) -> list:
    if not timestamps:
        return []
    clusters, current = [], [timestamps[0]]
    for t in timestamps[1:]:
        if t - current[-1] <= gap_ms:
            current.append(t)
        else:
            clusters.append(current)
            current = [t]
    clusters.append(current)
    return clusters[-1]


def run_validation(
    active_control_df: pd.DataFrame,
    swa_df:            pd.DataFrame,
    crash_df:          pd.DataFrame,
    airbag_df:         pd.DataFrame,
    event_id:           str = "N/A",
    vehicle_van:        str = "N/A",
    session_id:         str = "N/A",
    safer_email_time:   str = "N/A",
    dashboard_timestamp: str = "N/A",
    cdc_utc_time:       str = "N/A",
) -> ValidationResult:

    result = ValidationResult(
        event_id=event_id,
        vehicle_van=vehicle_van,
        session_id=session_id,
        safer_email_time=safer_email_time,
        dashboard_timestamp=dashboard_timestamp,
        cdc_utc_time=cdc_utc_time,
        analysis_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )

    # E-Call (Germany local time) -> UTC, and gap against the CDC UTC time
    result.ecall_local_dt = parse_datetime_string(safer_email_time)
    result.ecall_tz       = extract_tz_abbr(safer_email_time)
    result.cdc_utc_dt     = parse_datetime_string(cdc_utc_time)
    if result.ecall_local_dt is not None:
        if not result.ecall_tz:  # no explicit zone typed — derive from the EU DST calendar
            result.ecall_tz = "CEST" if is_german_dst(result.ecall_local_dt) else "CET"
        result.ecall_utc_dt   = german_local_to_utc(result.ecall_local_dt)
        result.ecall_utc_time = format_dt(result.ecall_utc_dt)
    result.utc_gap_seconds = gap_seconds(result.ecall_utc_dt, result.cdc_utc_dt)
    if result.utc_gap_seconds is not None and result.utc_gap_seconds >= LARGE_UTC_GAP_WARNING_SECONDS:
        gap_min = result.utc_gap_seconds / 60
        result.warnings.append(
            f"UTC Time Gap is unusually large ({gap_min:.0f} min). This commonly happens when the same clock "
            f"reading was typed into both 'E-Call (Safer Email Time)' and 'CDC Time (UTC)' — the E-Call time is "
            f"converted from Germany local time (CET/CEST) to UTC, while the CDC time is used as-is. Double-check "
            f"that 'CDC Time (UTC)' is the CDC dashboard's own UTC timestamp, not a copy of the E-Call time."
        )

    ac = _normalise_columns(active_control_df)
    sw = _normalise_columns(swa_df)
    cr = _normalise_columns(crash_df)
    ab = _normalise_columns(airbag_df)

    session_start = ac["trelms"].min()
    session_end   = ac["trelms"].max()
    result.session_duration_ms  = session_end - session_start
    result.session_duration_min = round(result.session_duration_ms / 60000, 2)

    # Crash anchor & 30s window
    ab_col = _find_column(ab, ["is_airbag_deployed", "isairbagdeployed"])
    if ab_col:
        ab_ones = ab[ab[ab_col] == 1.0]
        result.airbag_deployed = not ab_ones.empty
        if not ab_ones.empty:
            result.airbag_first_trelms = ab_ones["trelms"].min()

    cr_col = _find_column(cr, ["is_crash", "iscrash"])
    if cr_col:
        cr_ones = cr[cr[cr_col] == 1.0]
        result.is_crash_visible = not cr_ones.empty
        if not cr_ones.empty:
            result.crash_first_trelms = cr_ones["trelms"].min()

    candidates = [t for t in (result.crash_first_trelms, result.airbag_first_trelms) if t is not None]
    if candidates:
        result.crash_anchor_trelms = min(candidates)
        result.crash_anchor_source = "is_crash" if result.crash_anchor_trelms == result.crash_first_trelms else "airbag"
    else:
        result.crash_anchor_trelms = session_end
        result.crash_anchor_source = "session_end"

    result.window_end_ms    = result.crash_anchor_trelms
    result.window_start_ms  = result.crash_anchor_trelms - 30000
    result.window_start_min = round((result.window_start_ms - session_start) / 60000, 2)
    result.crash_minute     = round((result.crash_anchor_trelms - session_start) / 60000, 2)

    def _in_window(df):
        return df[(df["trelms"] >= result.window_start_ms) & (df["trelms"] <= result.crash_anchor_trelms)]

    ac_win = _in_window(ac)
    sw_win = _in_window(sw)

    # HOO validation — only Is_HOO_Active == 1 counts as HOO active.
    # ActiveControlNominalState / WarningState / HOO130 are reported for
    # context only and must NEVER be used to infer HOO active status.
    hoo_col = _find_column(ac_win, ["is_hoo_active"])
    hoo_rows = pd.DataFrame()
    if hoo_col is None:
        result.errors.append("No HOO signal column (is_hoo_active) found in Active Control file.")
    else:
        hoo_rows = ac_win[ac_win[hoo_col] == 1.0]
        if not hoo_rows.empty:
            result.hoo_active = True
            result.hoo_active_timestamps = hoo_rows["trelms"].tolist()
            result.hoo_start_trelms = hoo_rows["trelms"].min()
            result.hoo_end_trelms   = hoo_rows["trelms"].max()
            result.hoo_start_min    = _trelms_to_minutes(result.hoo_start_trelms, session_start)
            result.hoo_end_min      = _trelms_to_minutes(result.hoo_end_trelms, session_start)

    acns_col = _find_column(ac_win, ["activecontrolnominalstate_val_lsadlt", "activecontrolnominalstate"])
    if acns_col:
        vals = ac_win[acns_col].dropna()
        if not vals.empty:
            v = vals.iloc[-1]
            try:
                vi = int(v)
                result.acns_value = vi
                result.acns_name  = ACNS_NAMES.get(vi, f"Unknown({vi})")
            except (ValueError, TypeError):
                pass

    ws_col = _find_column(ac_win, ["warningstate_val_lsadlt", "warningstate"])
    if ws_col:
        vals = ac_win[ws_col].dropna()
        if not vals.empty:
            v = vals.iloc[-1]
            try:
                vi = int(v)
                result.warning_state_value = vi
                result.warning_state_name  = WARNING_STATE_NAMES.get(vi, f"Unknown({vi})")
            except (ValueError, TypeError):
                pass

    # ALC validation
    swa_col = _find_column(sw_win, [
        "qualifierfunctionswa_val_lateralfunctionsstatusandforesight",
        "qualifierfunctionswa",
    ])
    if swa_col is None:
        result.errors.append("SWA qualifier column not found in SWA file.")
    else:
        for v in sw_win[swa_col].dropna().unique():
            rows = sw_win[sw_win[swa_col] == v]
            result.swa_all_states_found.append(int(v))
            result.swa_all_state_timestamps[int(v)] = rows["trelms"].tolist()
        for state in ALC_STATES:
            rows = sw_win[sw_win[swa_col] == state]
            if not rows.empty:
                result.alc_states_found.append(int(state))
                result.alc_state_timestamps[int(state)] = rows["trelms"].tolist()
        result.alc_active = len(result.alc_states_found) > 0

    # Relevance — HOO active OR ALC active
    if result.hoo_active or result.alc_active:
        result.is_relevant = True
    else:
        result.not_relevant_reason = (
            "HOO function and ALC/SWA lane change function were both inactive "
            "in the 30-second pre-crash window"
        )

    # SWA / eSWA / ALC classification
    ind_col = _find_column(sw_win, [
        "requestindicatordirection_val_requestindicatordirection",
        "requestindicatordirection",
    ])
    if swa_col and 145 in result.alc_state_timestamps:
        ts_145_all = sorted(result.alc_state_timestamps[145])
        if ind_col:
            first_145 = ts_145_all[0]
            ind_rows = sw_win[sw_win["trelms"] <= first_145][ind_col].dropna()
            if not ind_rows.empty:
                result.indicator_at_145 = ind_rows.iloc[-1]
                result.indicator_active = (result.indicator_at_145 != 0.0)

                # Capture surrounding indicator readings as evidence (5 rows either side)
                if ind_col:
                    ctx = sw_win[
                        (sw_win["trelms"] >= first_145 - 2500) &
                        (sw_win["trelms"] <= first_145 + 2500)
                    ][["trelms", swa_col, ind_col]].copy()
                    ctx.columns = ["trelms", "qualifier_state", "indicator"]
                    ctx["qualifier_state"] = ctx["qualifier_state"].fillna(0)
                    ctx["indicator"]       = ctx["indicator"].fillna(0)
                    result.indicator_context = ctx.to_dict("records")
        if 146 in result.alc_state_timestamps:
            first_146 = sorted(result.alc_state_timestamps[146])[0]
            ts_145_before = [t for t in ts_145_all if t < first_146]
            if ts_145_before:
                cluster = _find_last_cluster(ts_145_before)
                result.state_145_trelms = cluster[0]
                result.state_146_trelms = first_146
                result.state_145_min = _trelms_to_minutes(result.state_145_trelms, session_start)
                result.state_146_min = _trelms_to_minutes(result.state_146_trelms, session_start)
                dur_ms = first_146 - result.state_145_trelms
                result.duration_ms = round(dur_ms, 1)
                result.duration_s  = round(dur_ms / 1000, 3)
                if result.indicator_active == False:  # noqa: E712 — must use == not is (numpy bool)
                    result.classification = "ALC"
                elif dur_ms >= SWA_DURATION_THRESHOLD_MS:
                    result.classification = "SWA"
                else:
                    result.classification = "eSWA"
            else:
                result.classification = "Initiated Only"
                result.warnings.append("State 145 found but all after State 146.")
        else:
            result.classification = "Initiated Only"
            result.warnings.append("Lane change initiated (145) but not executed (146).")
    elif swa_col and result.alc_active:
        result.classification = "Aborted/Completed (no 145->146 pair)"

    result.justification = _build_justification(result)
    return result


def _json_default(o):
    if isinstance(o, datetime):
        return o.isoformat()
    if hasattr(o, "item"):     # numpy scalar (int64/float64/bool_)
        return o.item()
    if hasattr(o, "tolist"):   # numpy array
        return o.tolist()
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")


def result_to_json(r: ValidationResult) -> str:
    """Serialize the full validation result (the complete system result, matching
    everything shown in the generated report) for persisting to the database."""
    return json.dumps(asdict(r), default=_json_default)


def _build_justification(r: ValidationResult) -> str:
    lines = []
    if r.is_relevant:
        lines.append("This event meets the reporting criteria for L2 crash event documentation.")
        if r.hoo_active and r.hoo_start_min is not None:
            lines.append(f"HOO function was ACTIVE within the 30-second pre-crash window "
                         f"(minute {r.hoo_start_min:.2f} to {r.hoo_end_min:.2f}).")
        elif r.hoo_active:
            lines.append("HOO function was ACTIVE within the 30-second pre-crash window.")
        else:
            lines.append("HOO function was NOT active in the 30-second window.")
        if r.alc_active:
            states_str = ", ".join(f"State {s}" for s in sorted(r.alc_states_found))
            lines.append(f"ALC/SWA function was ACTIVE - states observed: {states_str}.")
        else:
            lines.append("ALC/SWA lane change function was NOT active in the 30-second window.")
        if r.duration_s is not None:
            cmp = "below" if r.duration_s < 1.0 else "above"
            lines.append(f"Transition duration (State 145->146) is {r.duration_s:.3f}s ({r.duration_ms:.0f}ms), "
                         f"{cmp} the 1.0-second threshold -> classified as {r.classification}.")
        if r.hoo_active and r.alc_active:
            lines.append("Both HOO and ALC/SWA were active - event is REPORTING RELEVANT.")
        elif r.hoo_active:
            lines.append("HOO was active in the 30-second window - event is REPORTING RELEVANT.")
        else:
            lines.append("ALC/SWA was active in the 30-second window - event is REPORTING RELEVANT.")
    else:
        lines.append("This event does NOT meet the reporting criteria for L2 crash event documentation.")
        lines.append(f"Reason: {r.not_relevant_reason}.")
        airbag_str = "visible" if r.airbag_deployed else "not visible" if r.airbag_deployed is False else "not provided"
        crash_str  = "visible" if r.is_crash_visible else "not visible" if r.is_crash_visible is False else "not provided"
        lines.append(f"Airbag signal is {airbag_str} in the data. Crash signal is {crash_str} in the data.")
        lines.append("This event is marked NOT REPORTING RELEVANT and does not require regulatory reporting.")
    return " ".join(lines)
