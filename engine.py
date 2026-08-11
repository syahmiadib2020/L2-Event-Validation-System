"""
Automated L2 Event Validation Engine

Updated to evaluate operationColumnStalks preceding SWA trigger and 
forward-fill missing values in raw CSV.
"""

import json
import pandas as pd
from dataclasses import dataclass, field, asdict
from typing import Optional
from datetime import datetime

from time_utils import (parse_datetime_string, german_local_to_utc, gap_seconds,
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
LANE_CHANGE_ACTIVE_STATES = {146, 147}  # Executed, Completed - qualifier genuinely "active"
SWA_DURATION_THRESHOLD_MS = 1000
LARGE_UTC_GAP_WARNING_SECONDS = 600

SWA_STATE_NAMES = {
    16:  "Function_Ready",
    145: "Function_Active_Lane_Change_Initiated",
    146: "Function_Active_Lane_Change_Executed",
    147: "Function_Active_Lane_Change_Completed",
    148: "Function_Active_Lane_Change_Aborted",
    224: "Function_Not_Available",
}

STALK_CODE_NAMES = {
    0:   "No Action",
    1:   "Tap Up",
    2:   "Press-and-Hold Up",
    4:   "Tap Down",
    8:   "Press-and-Hold Down",
    16:  "Tap Forward",
    32:  "Tap Backward",
    64:  "Axial Tap 1",
    128: "Axial Tap 2",
    255: "Signal Invalid"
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
    event_id:             str = "N/A"
    analysis_date:       str = ""
    vehicle_van:         str = "N/A"
    session_id:          str = "N/A"
    safer_email_time:    str = "N/A"
    dashboard_timestamp: str = "N/A"
    cdc_utc_time:        str = "N/A"
    ecall_utc_time:       str = "N/A"
    ecall_tz:             str = ""
    ecall_local_dt:      Optional[datetime] = None
    ecall_utc_dt:        Optional[datetime] = None
    cdc_utc_dt:          Optional[datetime] = None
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
    airbag_first_min:     Optional[float] = None
    crash_first_min:      Optional[float] = None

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

    stalk_action_detected:    bool = False
    stalk_action_value:       Optional[float] = None
    stalk_action_name:        str = "No Action"
    stalk_action_trelms:      Optional[float] = None

    state_145_trelms:  Optional[float] = None
    state_145_min:     Optional[float] = None
    state_145_before_crash_s: Optional[float] = None
    state_146_trelms:  Optional[float] = None
    state_146_min:     Optional[float] = None
    duration_ms:       Optional[float] = None
    duration_s:        Optional[float] = None
    classification:    str = "N/A"
    
    indicator_at_145:      Optional[float] = None
    indicator_active:      Optional[bool] = None
    opstalk_at_145:        Optional[float] = None
    opstalk_meaning:       str = "No Operation"
    indicator_context:     list = field(default_factory=list)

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
    clusters, current = [timestamps[0]], []
    current = [timestamps[0]]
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
    event_id:            str = "N/A",
    vehicle_van:         str = "N/A",
    session_id:          str = "N/A",
    safer_email_time:    str = "N/A",
    dashboard_timestamp: str = "N/A",
    cdc_utc_time:        str = "N/A",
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

    result.ecall_local_dt = parse_datetime_string(safer_email_time)
    result.ecall_tz       = extract_tz_abbr(safer_email_time)
    result.cdc_utc_dt     = parse_datetime_string(cdc_utc_time)
    if result.ecall_local_dt is not None:
        if not result.ecall_tz:
            result.ecall_tz = "CEST" if is_german_dst(result.ecall_local_dt) else "CET"
        result.ecall_utc_dt   = german_local_to_utc(result.ecall_local_dt)
        result.ecall_utc_time = format_dt(result.ecall_utc_dt)
    result.utc_gap_seconds = gap_seconds(result.ecall_utc_dt, result.cdc_utc_dt)
    if result.utc_gap_seconds is not None and result.utc_gap_seconds >= LARGE_UTC_GAP_WARNING_SECONDS:
        gap_min = result.utc_gap_seconds / 60
        result.warnings.append(
            f"UTC Time Gap is unusually large ({gap_min:.0f} min). This commonly happens when the same clock "
            f"reading was typed into both 'E-Call (Safer Email Time)' and 'CDC Time (UTC)'."
        )

    ac = _normalise_columns(active_control_df)
    sw = _normalise_columns(swa_df)
    cr = _normalise_columns(crash_df)
    ab = _normalise_columns(airbag_df)

    # Pre-process missing signals BEFORE slicing the time window
    stalk_col = _find_column(sw, [
        "opcolstalksupdown_val_indicatorsteeringcolumn",
        "opcolstalksupdown",
        "operationcolumnstalks"
    ])
    if stalk_col:
        # Changed from .ffill() to .fillna(0) because stalk actions are momentary
        sw[stalk_col] = sw[stalk_col].fillna(0) 

    ind_col = _find_column(sw, [
        "requestindicatordirection_val_requestindicatordirection",
        "requestindicatordirection",
    ])
    if ind_col:
        # Indicators generally persist until cancelled, so ffill() stays here
        sw[ind_col] = sw[ind_col].ffill()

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
            result.airbag_first_min    = _trelms_to_minutes(result.airbag_first_trelms, session_start)

    cr_col = _find_column(cr, ["is_crash", "iscrash"])
    if cr_col:
        cr_ones = cr[cr[cr_col] == 1.0]
        result.is_crash_visible = not cr_ones.empty
        if not cr_ones.empty:
            result.crash_first_trelms = cr_ones["trelms"].min()
            result.crash_first_min    = _trelms_to_minutes(result.crash_first_trelms, session_start)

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

    # HOO validation
    hoo_col = _find_column(ac_win, ["is_hoo_active"])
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
    
    # Determine reference trigger timestamp for SWA/ALC activation (e.g., State 145 timestamp)
    first_swa_trigger_time = None
    if 145 in result.alc_state_timestamps and result.alc_state_timestamps[145]:
        first_swa_trigger_time = sorted(result.alc_state_timestamps[145])[0]
    elif result.alc_active:
        first_swa_trigger_time = min([min(ts) for ts in result.alc_state_timestamps.values() if ts])

    # Column Stalks Pre-Trigger Check (Logged for inspection, but no longer disqualifies event relevance)
    if stalk_col and first_swa_trigger_time is not None:
        stalk_pre_trigger = sw_win[sw_win["trelms"] < first_swa_trigger_time]
        active_stalks = stalk_pre_trigger[
            (stalk_pre_trigger[stalk_col] > 0) & (stalk_pre_trigger[stalk_col] != 255)
        ]
        
        if not active_stalks.empty:
            last_stalk_row = active_stalks.iloc[-1]
            stalk_val = int(last_stalk_row[stalk_col])
            result.stalk_action_detected = True
            result.stalk_action_value = stalk_val
            result.stalk_action_name = STALK_CODE_NAMES.get(stalk_val, f"Unknown Code ({stalk_val})")
            result.stalk_action_trelms = last_stalk_row["trelms"]

    # ── Final Relevance Determination ──
    # Only an executed/completed lane change (146/147) counts as the qualifier
    # genuinely going "active" for relevance purposes. A bare Initiated (145) or
    # Aborted (148) state - e.g. driver-initiated via the direction indicator stalk
    # only, never taken over by the system - does not, per client guidance.
    has_active_lane_change = any(
        state in LANE_CHANGE_ACTIVE_STATES for state in result.swa_all_states_found
    )

    if result.hoo_active or has_active_lane_change:
        result.is_relevant = True
    else:
        result.is_relevant = False
        result.not_relevant_reason = (
            "HOO function was inactive and the lane change was only initiated via the "
            "manual direction indicator without the qualifier reaching an active "
            "(executed) state in the 30-second pre-crash window"
        )

    # Classification & Indicator Context Building
    if swa_col and 145 in result.alc_state_timestamps:
        ts_145_all = sorted(result.alc_state_timestamps[145])
        first_145 = ts_145_all[0]

        if ind_col:
            ind_rows = sw_win[sw_win["trelms"] <= first_145][ind_col].dropna()
            if not ind_rows.empty:
                result.indicator_at_145 = ind_rows.iloc[-1]
                result.indicator_active = (result.indicator_at_145 != 0.0)

        if stalk_col:
            stalk_rows = sw_win[sw_win["trelms"] <= first_145][stalk_col].dropna()
            if not stalk_rows.empty:
                result.opstalk_at_145 = stalk_rows.iloc[-1]
                result.opstalk_meaning = STALK_CODE_NAMES.get(int(result.opstalk_at_145), f"Unknown ({result.opstalk_at_145})")

        # Create contextual list of SWA/Indicator/Opstalk values surrounding the 145 state
        cols_to_extract = ["trelms", swa_col]
        if ind_col: cols_to_extract.append(ind_col)
        if stalk_col: cols_to_extract.append(stalk_col)

        ctx = sw_win[
            (sw_win["trelms"] >= first_145 - 2500) &
            (sw_win["trelms"] <= first_145 + 2500)
        ][cols_to_extract].copy()

        rename_map = {"trelms": "trelms", swa_col: "qualifier_state"}
        if ind_col: rename_map[ind_col] = "indicator"
        if stalk_col: rename_map[stalk_col] = "opstalk"
        ctx.rename(columns=rename_map, inplace=True)

        ctx["qualifier_state"] = ctx["qualifier_state"].fillna(0)
        if "indicator" in ctx.columns:
            ctx["indicator"] = ctx["indicator"].fillna(0)
        if "opstalk" in ctx.columns:
            ctx["opstalk"] = ctx["opstalk"].fillna(0)

        result.indicator_context = ctx.to_dict("records")

        # Check for State 146 execution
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
                if result.indicator_active == False:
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
            result.state_145_trelms = first_145
            result.state_145_min = _trelms_to_minutes(first_145, session_start)
    elif swa_col and result.alc_active:
        result.classification = "Aborted/Completed (no 145->146 pair)"

    if result.state_145_trelms is not None:
        result.state_145_before_crash_s = round(
            (result.crash_anchor_trelms - result.state_145_trelms) / 1000, 3
        )

    result.justification = _build_justification(result)
    return result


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
        if r.stalk_action_detected:
            lines.append(f"Driver stalk interaction was logged prior to the lane change trigger.")
        airbag_str = "visible" if r.airbag_deployed else "not visible" if r.airbag_deployed is False else "not provided"
        crash_str  = "visible" if r.is_crash_visible else "not visible" if r.is_crash_visible is False else "not provided"
        lines.append(f"Airbag signal is {airbag_str} in the data. Crash signal is {crash_str} in the data.")
        lines.append("This event is marked NOT REPORTING RELEVANT and does not require regulatory reporting.")
    return " ".join(lines)


def is_manual_indicator_only_not_relevant(r: dict) -> bool:
    """True for the specific case: HOO inactive, lane change only reached
    Initiated (145) via the manual direction indicator, never Executed/Completed
    (146/147) - the scenario the client confirmed is NOT reporting relevant."""
    alc_states = r.get("alc_states_found") or []
    return (
        not r.get("is_relevant")
        and not r.get("hoo_active")
        and 145 in alc_states
        and 146 not in alc_states
        and 147 not in alc_states
    )


def build_team_style_summary_bullets(r: dict) -> list:
    """Summary bullets matching the team's manual write-up style for the
    manual-indicator-init-only / not-relevant lane change scenario."""
    bullets = ["CDC Data is available for this vehicle."]

    gap = r.get("utc_gap_seconds")
    if gap is not None:
        if gap < 60:
            bullets.append(f"There is a slight time difference of {gap:.0f} seconds "
                            f"between crash timestamp and the CDC data.")
        else:
            gap_min, gap_sec = int(gap // 60), int(gap % 60)
            bullets.append(f"There is a time difference of {gap_min} minute(s) {gap_sec} second(s) "
                            f"between crash timestamp and the CDC data.")

    state_145_min = r.get("state_145_min")
    before_crash_s = r.get("state_145_before_crash_s")
    if state_145_min is not None and before_crash_s is not None:
        bullets.append(f"Lane change function initiated was at minute {state_145_min:.3f}, "
                        f"{before_crash_s:.2f} seconds before crash.")

    bullets.append(
        "For the last 30 seconds, the driver triggers the 'init' of lane change functions via "
        "manual direction indicator by the driver and HOO functions were not active."
    )

    airbag, crash = r.get("airbag_deployed"), r.get("is_crash_visible")
    if airbag and crash:
        bullets.append("For the last 30 seconds, the Airbag signal and crash event signal is visible.")
    elif airbag:
        bullets.append("For the last 30 seconds, the Airbag signal is visible; the crash event signal is not visible.")
    elif crash:
        bullets.append("For the last 30 seconds, the crash event signal is visible; the Airbag signal is not visible.")
    else:
        bullets.append("For the last 30 seconds, the Airbag signal and crash event signal is not visible.")

    bullets.append(
        "Since HOO function were not active and lane change function was initiated by manual "
        "direction indicator within 30 seconds before crash, this event is considered not "
        "relevant for reporting."
    )
    return bullets


def _json_default(o):
    if isinstance(o, datetime):
        return o.isoformat()
    if hasattr(o, "item"):
        return o.item()
    if hasattr(o, "tolist"):
        return o.tolist()
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")


def result_to_json(r: ValidationResult) -> str:
    return json.dumps(asdict(r), default=_json_default)