"""Mesh-comparison plan: row settings, reuse, and gauge metrics.

The calculations here are the ones the Run Plan tab displays. A review test
recomputes representative values from the probe file directly and checks
them against these functions.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from validation.history_quality import assess_history
from validation.probes import merged_probe_history, xyz_from_location

STATUS_PENDING = "pending"
STATUS_RUNNING = "running"
STATUS_COMPLETED = "completed"
STATUS_INTERRUPTED = "interrupted"
STATUS_FAILED = "failed"
STATUS_REUSED = "reused"
STATUS_STALE = "stale"
RESULT_STATUSES = (STATUS_COMPLETED, STATUS_REUSED)
MESH_FIXED = "fixed"
MESH_AMR = "amr"
STAGES = ("1D", "2D", "3D")
METRIC_PRESSURE = "pressure"
METRIC_IMPULSE_HISTORY = "impulse_history"
METRIC_PEAK = "peak_overpressure"
METRIC_IMPULSE = "positive_impulse"
METRIC_ARRIVAL = "arrival_time"
HISTORY_METRICS = (METRIC_PRESSURE, METRIC_IMPULSE_HISTORY)
SCALAR_METRICS = (METRIC_PEAK, METRIC_IMPULSE, METRIC_ARRIVAL)


def achieved_solver_time_s(case_dir: Optional[str]) -> Optional[float]:
    """Latest solver time a run actually reached.

    Prefers the recorded stop time (Terminate, Interrupt, or End Time) and
    also looks at written time directories. Time 0 alone is not a run.
    """
    if not case_dir or not os.path.isdir(case_dir):
        return None
    found: List[float] = []
    try:
        from completion_1d import read_2d_wave_stop, read_completion_record
    except Exception:
        read_2d_wave_stop = None
        read_completion_record = None
    for reader in (read_2d_wave_stop, read_completion_record):
        if reader is None:
            continue
        try:
            record = reader(case_dir)
        except Exception:
            record = None
        value = getattr(record, "final_solver_time_s", None) if record is not None else None
        if isinstance(value, (int, float)) and math.isfinite(float(value)) and float(value) > 0.0:
            found.append(float(value))
    latest = _latest_positive_time_s(case_dir)
    if latest is not None:
        found.append(latest)
    if not found:
        return None
    return max(found)


def reference_end_time_s(case_dir: Optional[str], configured: float) -> float:
    """End time for a Run Plan capture: the time the reference run reached."""
    reached = achieved_solver_time_s(case_dir)
    if reached is None:
        return float(configured)
    return float(reached)


def _latest_positive_time_s(case_dir: str) -> Optional[float]:
    best = None
    roots = [case_dir]
    try:
        for name in os.listdir(case_dir):
            path = os.path.join(case_dir, name)
            if name.startswith("processor") and os.path.isdir(path):
                roots.append(path)
    except OSError:
        return None
    for root in roots:
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for name in names:
            if name in ("constant", "system", "postProcessing") or name.startswith("processor"):
                continue
            path = os.path.join(root, name)
            if not os.path.isdir(path):
                continue
            try:
                value = float(name)
            except ValueError:
                continue
            if math.isfinite(value) and value > 0.0 and (best is None or value > best):
                best = value
    return best


@dataclass
class PlanGauge:
    name: str
    x: float
    y: float
    z: float
    line: str = ""

    @property
    def distance_m(self) -> float:
        return math.sqrt(self.x * self.x + self.y * self.y + self.z * self.z)


@dataclass
class PlanRow:
    row_id: str
    name: str
    mesh_mode: str = MESH_AMR
    cell_size: float = 0.05
    max_level: int = 1
    buffer_layers: int = 2
    refine_interval: int = 3
    lower_threshold: float = 0.1
    unrefine_threshold: float = 0.1
    max_cells: int = 200_000_000
    case_dir: str = ""
    status: str = STATUS_PENDING
    runtime_s: Optional[float] = None
    result_fingerprint: str = ""
    min_cell_reached_m: Optional[float] = None
    kept_case_dir: str = ""
    kept_fingerprint: str = ""
    kept_status: str = ""
    kept_runtime_s: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PlanRow":
        known = {item.name for item in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        return cls(**{key: value for key, value in data.items() if key in known})


@dataclass
class RunPlan:
    stage: str = "2D"
    base_label: str = ""
    base_inputs: Dict[str, Any] = field(default_factory=dict)
    gauges: List[PlanGauge] = field(default_factory=list)
    p_atm: float = 101325.0
    end_time_s: Optional[float] = None
    source_case: str = ""
    source_time: str = ""
    mapped: bool = False
    source_center: Optional[Tuple[float, float, float]] = None
    selected_row_ids: List[str] = field(default_factory=list)
    reference_a: str = ""
    reference_b: str = ""
    metric_key: str = ""
    tolerance_enabled: bool = False
    tolerance_percent: float = 5.0
    selected_gauge_indexes: List[int] = field(default_factory=list)
    rows: List[PlanRow] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "stage": self.stage,
            "base_label": self.base_label,
            "base_inputs": self.base_inputs,
            "gauges": [asdict(gauge) for gauge in self.gauges],
            "p_atm": self.p_atm,
            "end_time_s": self.end_time_s,
            "source_case": self.source_case,
            "source_time": self.source_time,
            "mapped": self.mapped,
            "source_center": None if self.source_center is None else list(self.source_center),
            "selected_row_ids": list(self.selected_row_ids),
            "reference_a": self.reference_a,
            "reference_b": self.reference_b,
            "metric_key": self.metric_key,
            "tolerance_enabled": self.tolerance_enabled,
            "tolerance_percent": self.tolerance_percent,
            "selected_gauge_indexes": list(self.selected_gauge_indexes),
            "rows": [row.to_dict() for row in self.rows],
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "RunPlan":
        if not isinstance(data, dict):
            return cls()
        gauges = []
        for item in data.get("gauges") or []:
            if isinstance(item, dict) and "x" in item:
                gauges.append(
                    PlanGauge(
                        str(item.get("name") or ""),
                        float(item["x"]),
                        float(item.get("y") or 0.0),
                        float(item.get("z") or 0.0),
                        str(item.get("line") or ""),
                    )
                )
        rows = []
        for item in data.get("rows") or []:
            if isinstance(item, dict) and item.get("row_id"):
                rows.append(PlanRow.from_dict(item))
        stage = str(data.get("stage") or "2D")
        if stage not in STAGES:
            stage = "2D"
        center = None
        raw_center = data.get("source_center")
        if isinstance(raw_center, (list, tuple)) and len(raw_center) >= 3:
            center = (float(raw_center[0]), float(raw_center[1]), float(raw_center[2]))
        indexes = []
        for item in data.get("selected_gauge_indexes") or []:
            try:
                indexes.append(int(item))
            except (TypeError, ValueError):
                continue
        return cls(
            stage=stage,
            base_label=str(data.get("base_label") or ""),
            base_inputs=dict(data.get("base_inputs") or {}),
            gauges=gauges,
            p_atm=float(data.get("p_atm") or 101325.0),
            end_time_s=data.get("end_time_s"),
            source_case=str(data.get("source_case") or ""),
            source_time=str(data.get("source_time") or ""),
            mapped=bool(data.get("mapped")),
            source_center=center,
            selected_row_ids=[str(item) for item in (data.get("selected_row_ids") or []) if item],
            reference_a=str(data.get("reference_a") or ""),
            reference_b=str(data.get("reference_b") or ""),
            metric_key=str(data.get("metric_key") or ""),
            tolerance_enabled=bool(data.get("tolerance_enabled")),
            tolerance_percent=float(data.get("tolerance_percent") or 5.0),
            selected_gauge_indexes=indexes,
            rows=rows,
        )


def new_row_id() -> str:
    return uuid.uuid4().hex[:12]


def planned_min_cell_m(row: PlanRow) -> Optional[float]:
    try:
        cell = float(row.cell_size)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(cell) or cell <= 0.0:
        return None
    if row.mesh_mode != MESH_AMR:
        return cell
    level = max(0, int(row.max_level))
    return cell / (2 ** level)


def mesh_fingerprint(plan: RunPlan, row: PlanRow) -> str:
    payload = {
        "stage": plan.stage,
        "base": _mesh_neutral_base(plan.base_inputs, plan.stage),
        "source_case": plan.source_case,
        "source_time": plan.source_time,
        "end_time_s": plan.end_time_s,
        "mesh_mode": row.mesh_mode,
        "cell_size": row.cell_size,
        "max_level": int(row.max_level) if row.mesh_mode == MESH_AMR else 0,
        "buffer_layers": int(row.buffer_layers) if row.mesh_mode == MESH_AMR else None,
        "refine_interval": int(row.refine_interval) if row.mesh_mode == MESH_AMR else None,
        "lower_threshold": float(row.lower_threshold) if row.mesh_mode == MESH_AMR else None,
        "unrefine_threshold": float(row.unrefine_threshold) if row.mesh_mode == MESH_AMR else None,
        "max_cells": int(row.max_cells) if row.mesh_mode == MESH_AMR else None,
        "gauges": [(g.name, g.x, g.y, g.z) for g in plan.gauges],
    }
    raw = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _mesh_neutral_base(base: Dict[str, Any], stage: str) -> Dict[str, Any]:
    """Physics inherited by every row. Mesh keys are applied per row."""
    skip = {
        "cell_size",
        "mesh_mode",
        "dyn_refine_max",
        "refine_interval",
        "unrefine_interval",
        "n_buffer_layers_dynamic",
        "buffer_layers",
        "lower_refine_threshold",
        "unrefine_threshold",
        "dynamic_max_cells",
        "enable_dyn_refine",
        "charge_refinement_level",
    }
    out = {}
    for key in sorted(base):
        if key in skip:
            continue
        value = base[key]
        if isinstance(value, (str, int, float, bool)) or value is None:
            out[key] = value
        else:
            out[key] = json.dumps(value, sort_keys=True, default=str)
    out["stage"] = stage
    return out


def apply_row_inputs(plan: RunPlan, row: PlanRow) -> Dict[str, Any]:
    """Copy the base and override only this row's mesh. The base dict is not changed."""
    data = json.loads(json.dumps(plan.base_inputs, default=str))
    data["cell_size"] = float(row.cell_size)
    if plan.end_time_s is not None:
        data["end_time_s"] = float(plan.end_time_s)
    if plan.stage == "2D":
        data["mesh_mode"] = "Fixed Mesh" if row.mesh_mode == MESH_FIXED else "Dynamic Mesh (AMR)"
        if row.mesh_mode == MESH_AMR:
            data["dyn_refine_max"] = int(row.max_level)
            data["n_buffer_layers_dynamic"] = int(row.buffer_layers)
            data["refine_interval"] = int(row.refine_interval)
            data["unrefine_interval"] = int(row.refine_interval)
            data["lower_refine_threshold"] = float(row.lower_threshold)
            data["unrefine_threshold"] = float(row.unrefine_threshold)
            data["dynamic_max_cells"] = int(row.max_cells)
        data["probes"] = [
            {"name": gauge.name, "radius": float(gauge.x), "height": float(gauge.y)}
            for gauge in plan.gauges
        ]
        if plan.mapped:
            mapping = dict(data.get("mapping") or {})
            mapping["case_path"] = plan.source_case
            mapping["specific_time"] = plan.source_time
            mapping["time_mode"] = "specific" if plan.source_time else mapping.get("time_mode", "latest")
            data["mapping"] = mapping
    elif plan.stage == "3D":
        data["enable_dyn_refine"] = row.mesh_mode == MESH_AMR
        if row.mesh_mode == MESH_AMR:
            data["dyn_refine_max"] = int(row.max_level)
            data["n_buffer_layers_dynamic"] = int(row.buffer_layers)
            data["refine_interval"] = int(row.refine_interval)
            data["lower_refine_threshold"] = float(row.lower_threshold)
            data["unrefine_threshold"] = float(row.unrefine_threshold)
            data["dynamic_max_cells"] = int(row.max_cells)
        if plan.mapped:
            data["remap_enabled"] = True
            data["remap_case_path"] = plan.source_case
            data["remap_specific_time"] = plan.source_time
            data["remap_time_mode"] = "specific" if plan.source_time else "latest"
    return data


def note_settings_edit(plan: RunPlan, row: PlanRow) -> None:
    """Hide a result whose own case evidence no longer matches this row."""
    if row.status not in RESULT_STATUSES and row.status != STATUS_STALE and not row.result_fingerprint:
        return
    own = case_identity(row.case_dir) if row.case_dir else ""
    current = bool(own) and own == row.result_fingerprint and case_supports_row(row.case_dir, plan, row)
    if current:
        if row.status == STATUS_STALE:
            row.case_dir = row.kept_case_dir or row.case_dir
            row.result_fingerprint = own
            row.status = row.kept_status or STATUS_REUSED
            row.runtime_s = row.kept_runtime_s
        return
    if row.status in RESULT_STATUSES:
        row.kept_case_dir = row.case_dir
        row.kept_fingerprint = row.result_fingerprint
        row.kept_status = row.status
        row.kept_runtime_s = row.runtime_s
    row.status = STATUS_STALE


def result_is_current(plan: RunPlan, row: PlanRow) -> bool:
    """True only when the case's own identity matches the stored fingerprint and this row."""
    if row.status not in RESULT_STATUSES:
        return False
    if not row.case_dir or not os.path.isdir(row.case_dir):
        return False
    own = case_identity(row.case_dir)
    if not own or own != row.result_fingerprint:
        return False
    return case_supports_row(row.case_dir, plan, row)


def comparison_kind(plan: RunPlan, rows: Sequence[PlanRow]) -> str:
    current = [row for row in rows if result_is_current(plan, row)]
    if len(current) >= 3:
        label = "Trend"
    elif len(current) == 2:
        label = "Difference"
    else:
        label = ""
    if len(current) >= 2:
        keys = set()
        for row in current:
            keys.add(_varied_key(row))
        if len(keys) > 1 and _settings_that_differ(current) > 1:
            label = "Sensitivity study"
    return label


def _varied_key(row: PlanRow) -> Tuple[Any, ...]:
    if row.mesh_mode != MESH_AMR:
        return (row.mesh_mode, row.cell_size)
    return (
        row.mesh_mode,
        row.cell_size,
        row.max_level,
        row.buffer_layers,
        row.refine_interval,
        row.lower_threshold,
        row.unrefine_threshold,
        row.max_cells,
    )


def _settings_that_differ(rows: Sequence[PlanRow]) -> int:
    fields = (
        "mesh_mode",
        "cell_size",
        "max_level",
        "buffer_layers",
        "refine_interval",
        "lower_threshold",
        "unrefine_threshold",
        "max_cells",
    )
    count = 0
    for name in fields:
        values = {getattr(row, name) for row in rows}
        if len(values) > 1:
            count += 1
    return count


def signed_percent(reference: Optional[float], other: Optional[float]) -> Optional[float]:
    if reference is None or other is None:
        return None
    if reference == 0.0:
        return None
    return 100.0 * (other - reference) / reference


def absolute_difference(reference: Optional[float], other: Optional[float]) -> Optional[float]:
    if reference is None or other is None:
        return None
    return abs(other - reference)


def tolerance_outcome(
    reference: Optional[float],
    other: Optional[float],
    tolerance_percent: Optional[float],
) -> str:
    if tolerance_percent is None:
        return ""
    percent = signed_percent(reference, other)
    if percent is None:
        return "insufficient"
    if abs(percent) <= float(tolerance_percent):
        return "within tolerance"
    return "outside tolerance"


def _probe_names(stage: str) -> Tuple[str, str]:
    if stage == "1D":
        return ("validationGauges1d", "gauges1d")
    if stage == "3D":
        return ("probes3d", "validationGauges3d")
    return ("validationGauges2d", "probes2d")


def load_case_histories(case_dir: str, stage: str) -> Dict[str, Any]:
    """Read pressure and impulse columns. Empty when the case has no probes."""
    pressure = _first_history(case_dir, _probe_names(stage), "p")
    impulse = _first_history(case_dir, _probe_names(stage), "impulse")
    return {"pressure": pressure, "impulse": impulse}


def _first_history(case_dir: str, names: Sequence[str], field: str):
    for name in names:
        locations, times, columns = merged_probe_history(case_dir, name, field)
        if times and columns:
            return locations, times, columns
    return [], [], []


def gauge_metric(
    plan: RunPlan,
    row: PlanRow,
    gauge_index: int,
    metric: str,
    probe_name: Optional[str] = None,
) -> Dict[str, Any]:
    """One displayed scalar or series for a gauge. Incomplete impulse is not a number."""
    if not result_is_current(plan, row):
        return {"state": "missing", "value": None, "series": None, "reason": "No current result"}
    if probe_name:
        loaded = {
            "pressure": merged_probe_history(row.case_dir, probe_name, "p"),
            "impulse": merged_probe_history(row.case_dir, probe_name, "impulse"),
        }
    else:
        loaded = load_case_histories(row.case_dir, plan.stage)
    locations, times, columns = loaded["pressure"]
    if gauge_index >= len(columns) or not times:
        return {"state": "missing", "value": None, "series": None, "reason": "Probe is missing"}
    impulse_columns = loaded["impulse"][2]
    impulse = impulse_columns[gauge_index] if gauge_index < len(impulse_columns) else None
    validity = assess_history(
        times,
        columns[gauge_index],
        impulse,
        p_atm=plan.p_atm,
        end_time_s=plan.end_time_s,
    )
    over = [float(value) - float(plan.p_atm) for value in columns[gauge_index]]
    if metric == METRIC_PRESSURE:
        return {"state": "series", "value": None, "series": (list(times), over), "reason": validity.reason}
    if metric == METRIC_IMPULSE_HISTORY:
        if not impulse:
            return {"state": "missing", "value": None, "series": None, "reason": "Impulse was not written"}
        return {
            "state": "series",
            "value": None,
            "series": (list(times), list(impulse)),
            "reason": "" if validity.comparable else validity.reason or "incomplete",
            "complete": validity.comparable,
        }
    if metric == METRIC_PEAK:
        if validity.peak_overpressure_pa is None:
            return {"state": validity.status or "missing", "value": None, "series": None, "reason": validity.reason}
        return {
            "state": "ok",
            "value": validity.peak_overpressure_pa,
            "series": None,
            "reason": validity.reason,
        }
    if metric == METRIC_IMPULSE:
        # Convergence still needs the configured end time. A finished positive
        # phase on an interrupted run is comparable for Validation, but it is
        # not a completed impulse for resolution comparison.
        short_of_end = validity.run_reached_end_time is False
        if not validity.comparable or validity.impulse_pa_s is None or short_of_end:
            truncated = bool(
                validity.truncated or short_of_end or validity.status == "truncated"
            )
            return {
                "state": "truncated" if truncated else (validity.status or "incomplete"),
                "value": None,
                "series": None,
                "reason": validity.reason or "Positive phase is incomplete",
            }
        return {"state": "ok", "value": validity.impulse_pa_s, "series": None, "reason": ""}
    if metric == METRIC_ARRIVAL:
        if validity.arrival_time_s is None:
            return {"state": "missing", "value": None, "series": None, "reason": validity.reason or "Arrival was not detected"}
        return {"state": "ok", "value": validity.arrival_time_s, "series": None, "reason": ""}
    return {"state": "missing", "value": None, "series": None, "reason": "Unknown metric"}


def metric_for_gauge(plan: RunPlan, row: PlanRow, gauge: PlanGauge, metric: str) -> Dict[str, Any]:
    if not result_is_current(plan, row):
        return {"state": "missing", "value": None, "series": None, "reason": "No current result"}
    for name in _probe_names(plan.stage):
        locations, times, columns = merged_probe_history(row.case_dir, name, "p")
        if not times or not columns:
            continue
        index = match_gauge_index(locations, gauge, radial=plan.stage == "1D")
        if index is None:
            continue
        return gauge_metric(plan, row, index, metric, probe_name=name)
    return {"state": "missing", "value": None, "series": None, "reason": "Probe is missing"}


def display_number(metric_result: Dict[str, Any]) -> str:
    state = metric_result.get("state")
    value = metric_result.get("value")
    if state == "series":
        return "—"
    if state == "truncated":
        return "truncated"
    if state in ("missing", "invalid", "unknown", "incomplete") or value is None:
        if state == "ok":
            return "—"
        if state in ("truncated",):
            return "truncated"
        if value is None:
            return "missing" if state == "missing" else (state or "missing")
    return f"{float(value):.6g}"


def percent_text(reference: Optional[float], other: Optional[float]) -> str:
    if reference is None or other is None:
        return "—"
    if reference == 0.0:
        return "—"
    return f"{signed_percent(reference, other):.4g}"


def clock_time_s(case_dir: str) -> Optional[float]:
    path = os.path.join(case_dir, "log.blastFoam")
    if not os.path.isfile(path):
        return None
    last = None
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if "ClockTime" not in line:
                continue
            parts = line.split("ClockTime")
            try:
                last = float(parts[-1].split("=")[-1].split()[0])
            except (ValueError, IndexError):
                continue
    return last


def min_cell_reached(case_dir: str, base_cell: float, mesh_mode: str) -> Optional[float]:
    """Smallest cell the saved mesh actually contains, when a level field exists."""
    if not os.path.isdir(case_dir) or not math.isfinite(base_cell) or base_cell <= 0:
        return None
    level = _max_saved_level(case_dir)
    if level is None:
        return float(base_cell) if mesh_mode == MESH_FIXED else None
    return float(base_cell) / (2 ** max(0, level))


def _max_saved_level(case_dir: str) -> Optional[int]:
    best_time = -1.0
    best_dir = ""
    try:
        names = os.listdir(case_dir)
    except OSError:
        return None
    for name in names:
        path = os.path.join(case_dir, name, "polyMesh", "cellLevel")
        if not os.path.isfile(path):
            continue
        try:
            value = float(name)
        except ValueError:
            continue
        if value >= best_time:
            best_time = value
            best_dir = path
    if not best_dir:
        return None
    highest = None
    started = False
    with open(best_dir, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            stripped = line.strip()
            if not started:
                if stripped == "(":
                    started = True
                continue
            if stripped == ")":
                break
            try:
                level = int(stripped)
            except ValueError:
                continue
            highest = level if highest is None else max(highest, level)
    return highest


def source_center_of(plan: RunPlan) -> Tuple[float, float, float]:
    """Centre the stage actually uses. A stored centre wins over a derived one."""
    if plan.source_center is not None:
        return (
            float(plan.source_center[0]),
            float(plan.source_center[1]),
            float(plan.source_center[2]),
        )
    base = plan.base_inputs or {}
    if plan.stage == "3D":
        raw = base.get("charge_center") or (0.0, 0.0, 0.0)
        try:
            values = list(raw)
            return (float(values[0]), float(values[1]), float(values[2]))
        except (TypeError, ValueError, IndexError):
            return (0.0, 0.0, 0.0)
    if plan.stage == "2D":
        try:
            height = float(base.get("height_of_burst") or 0.0)
        except (TypeError, ValueError):
            height = 0.0
        return (0.0, height, 0.0)
    return (0.0, 0.0, 0.0)


def gauge_distance(plan: RunPlan, gauge: PlanGauge) -> float:
    """Distance from the source centre in the stage's own coordinates.

    1D keeps the radial coordinate. 2D uses radius and height. 3D uses the
    straight-line distance, so a displaced source is not measured from the origin.
    """
    sx, sy, sz = source_center_of(plan)
    if plan.stage == "1D":
        return abs(float(gauge.x) - sx)
    if plan.stage == "2D":
        return math.hypot(float(gauge.x) - sx, float(gauge.y) - sy)
    return math.dist((float(gauge.x), float(gauge.y), float(gauge.z)), (sx, sy, sz))


def line_key(plan: RunPlan, gauge: PlanGauge) -> Tuple[Any, ...]:
    """Identity of the sampling line. Equal radius is not the same line."""
    if gauge.line:
        return ("named", gauge.line)
    sx, sy, sz = source_center_of(plan)
    if plan.stage == "1D":
        return ("radial",)
    if plan.stage == "2D":
        dx = float(gauge.x) - sx
        dy = float(gauge.y) - sy
        length = math.hypot(dx, dy)
        if length < 1.0e-9:
            return ("point", gauge.name)
        return ("ray", round(dx / length, 4), round(dy / length, 4))
    dx = float(gauge.x) - sx
    dy = float(gauge.y) - sy
    dz = float(gauge.z) - sz
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length < 1.0e-9:
        return ("point", gauge.name)
    return ("ray", round(dx / length, 4), round(dy / length, 4), round(dz / length, 4))


def sampling_line(plan: RunPlan, gauge: PlanGauge, gauges: Optional[Sequence[PlanGauge]] = None) -> str:
    """Label a line only when at least two gauges share it. Otherwise use the gauge name."""
    key = line_key(plan, gauge)
    group = gauges if gauges is not None else plan.gauges
    if key[0] == "point":
        return gauge.name or "gauge"
    members = [item for item in group if line_key(plan, item) == key]
    if len(members) < 2:
        return gauge.name or "gauge"
    if key[0] == "named":
        return str(key[1])
    if plan.stage == "1D":
        return "radial"
    if plan.stage == "2D":
        angle = math.degrees(math.atan2(key[2], key[1]))
        return f"ray {angle:.0f} deg"
    azimuth = math.degrees(math.atan2(key[3], key[1]))
    elevation = math.degrees(math.asin(max(-1.0, min(1.0, key[2]))))
    return f"az {azimuth:.0f} el {elevation:.0f}"


def result_column_headers(
    run_names: Sequence[str],
    reference_a: str,
    reference_b: str,
    tolerance_enabled: bool,
) -> List[str]:
    """Gauge columns, one column per selected run, difference, optional tolerance, percent last."""
    headers = ["Gauge", "Distance [m]", "Line", *list(run_names), "|B − A|"]
    if tolerance_enabled:
        headers.append("Tolerance")
    if reference_a and reference_b:
        headers.append(f"{reference_b} vs {reference_a} (%)")
    else:
        headers.append("—")
    return headers


def log_status(case_dir: str) -> str:
    """completed, interrupted, failed, or missing from log.blastFoam."""
    path = os.path.join(case_dir or "", "log.blastFoam")
    if not os.path.isfile(path):
        return "missing"
    try:
        with open(path, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            handle.seek(max(0, handle.tell() - 8192))
            tail = handle.read().decode("utf-8", errors="replace")
    except OSError:
        return "missing"
    if "FOAM FATAL" in tail:
        return STATUS_FAILED
    if tail.strip().endswith("End"):
        return STATUS_COMPLETED
    # Terminate stops the process once the wave is at the outer boundary, so
    # the log can end mid-step. That arrival record is a completed run.
    if _terminate_arrival_completed(case_dir):
        return STATUS_COMPLETED
    return STATUS_INTERRUPTED


def _terminate_arrival_completed(case_dir: str) -> bool:
    try:
        from completion_1d import (
            is_terminate_mode,
            read_2d_wave_stop,
            read_completion_record,
        )
        from result_storage import wave_radius_stop_is_success
    except ImportError:
        return False
    record = read_2d_wave_stop(case_dir) or read_completion_record(case_dir)
    if record is None or not is_terminate_mode(record):
        return False
    return bool(wave_radius_stop_is_success(record))


def _foam_number(text: str, key: str) -> Optional[float]:
    import re

    match = re.search(rf"(?m)^[ \t]*{re.escape(key)}[ \t]+([^;]+);", text)
    if not match:
        return None
    try:
        return float(match.group(1).split()[0])
    except ValueError:
        return None


def _hex_divisions(text: str) -> Optional[Tuple[int, int, int]]:
    match = re.search(r"hex\s*\([^)]*\)\s*\(\s*(\d+)\s+(\d+)\s+(\d+)\s*\)", text)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def _block_cell_size(case_dir: str) -> Optional[float]:
    path = os.path.join(case_dir, "system", "blockMeshDict")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return None
    import re

    vertices = []
    for match in re.finditer(r"\(([0-9eE.+\-]+)[ \t]+([0-9eE.+\-]+)[ \t]+([0-9eE.+\-]+)\)", text):
        vertices.append(tuple(float(part) for part in match.groups()))
        if len(vertices) >= 8:
            break
    divisions = _hex_divisions(text)
    if len(vertices) < 2 or divisions is None:
        return None
    nx, ny, nz = divisions
    if nx == 1 and ny == 1 and nz > 1 and len(vertices) >= 8:
        radii = [math.dist(point, (0.0, 0.0, 0.0)) for point in vertices[:8]]
        span = max(radii) - min(radii)
        if span > 0:
            return span / nz
    span = math.dist(vertices[0], vertices[1])
    count = nx
    if count <= 0 or span <= 0:
        return None
    return span / count


def _probe_locations(case_dir: str) -> List[Tuple[float, float, float]]:
    path = os.path.join(case_dir, "system", "controlDict")
    if not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return []
    import re

    block = re.search(r"probeLocations\s*\((.*)\)\s*;", text, re.S)
    found = []
    if block:
        for match in re.finditer(
            r"\(\s*([0-9eE.+\-]+)\s+([0-9eE.+\-]+)\s+([0-9eE.+\-]+)\s*\)",
            block.group(1),
        ):
            found.append(tuple(float(part) for part in match.groups()))
    if found:
        return found
    from validation.probes import merged_probe_history

    for name in ("validationGauges2d", "probes2d", "validationGauges1d", "gauges1d", "probes3d"):
        locations, times, _columns = merged_probe_history(case_dir, name, "p")
        if not times:
            continue
        for location in locations:
            point = xyz_from_location(location)
            if point is not None:
                found.append(point)
        if found:
            return found
    return found


PROVENANCE_NAME = "ggui_run_plan.json"
_CHARGE_SELECTORS = (
    "hemisphericalMassToCell",
    "sphericalMassToCell",
    "cylindericalMassToCell",
    "sphereToCell",
    "cylinderToCell",
)
_SKIP_PATCHES = {"wedge0", "wedge1", "defaultfaces", "empty"}


def _close(left: Optional[float], right: Optional[float], relative: float = 1.0e-6, absolute: float = 1.0e-9) -> bool:
    if left is None or right is None:
        return False
    try:
        a = float(left)
        b = float(right)
    except (TypeError, ValueError):
        return False
    if not math.isfinite(a) or not math.isfinite(b):
        return False
    return abs(a - b) <= max(absolute, relative * max(abs(a), abs(b)))


def _concrete_time(value: Any) -> bool:
    text = str(value or "").strip().lower()
    if not text or text in ("latest", "latesttime", "none"):
        return False
    try:
        number = float(text)
    except ValueError:
        return False
    return math.isfinite(number)


def _paths_match(left: str, right: str) -> bool:
    a = str(left or "").replace("\\", "/").rstrip("/").lower()
    b = str(right or "").replace("\\", "/").rstrip("/").lower()
    if not a or not b:
        return False
    return a == b or a.endswith("/" + b) or b.endswith("/" + a)


def _read_text(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def _first_existing(case_dir: str, names: Sequence[str]) -> str:
    for name in names:
        path = os.path.join(case_dir, name)
        if os.path.isfile(path):
            return path
    return ""


def _velocity_type(preset: Any) -> str:
    text = str(preset or "").strip()
    lowered = text.lower()
    if not lowered:
        return ""
    if "terminat" in lowered:
        return "zeroGradient"
    if "transmitt" in lowered or lowered == "inletoutlet":
        return "inletOutlet"
    if lowered in ("open", "zerogradient") or "transmissive" in lowered:
        return "zeroGradient"
    if lowered == "symmetry":
        return "symmetryPlane"
    if lowered in ("slip", "wedge", "empty", "symmetryplane"):
        return "symmetryPlane" if lowered == "symmetryplane" else lowered
    return "slip"


def expected_charge_selector(plan: RunPlan, row: PlanRow) -> str:
    """Selector this generator writes for the captured setup. Empty when it is not a direct charge."""
    base = plan.base_inputs or {}
    if plan.mapped or plan.stage == "1D":
        return ""
    init = str(base.get("initialization_source") or "Direct Charge")
    if init not in ("Direct Charge", ""):
        return ""
    from models import is_ideal_gas_source

    shape = str(base.get("charge_shape") or "Sphere").lower()
    if plan.stage == "2D" and is_ideal_gas_source(base.get("source_model")):
        return "sphereToCell"
    refined = row.mesh_mode == MESH_AMR and int(row.max_level) > 0
    if plan.stage == "3D" and shape.startswith("hemi"):
        return "hemisphericalMassToCell"
    if shape.startswith("cyl"):
        return "cylindericalMassToCell" if refined else "cylinderToCell"
    if plan.stage == "3D" and shape.startswith("sph"):
        # A fixed mesh writes sphereToCell. Runtime refinement writes the mass selector.
        return "sphericalMassToCell" if refined else "sphereToCell"
    if plan.stage == "3D":
        return ""
    return "sphericalMassToCell" if refined else "sphereToCell"


def requested_record(plan: RunPlan, row: PlanRow) -> Dict[str, Any]:
    """Identity the current row is asking for. This is not evidence about an older case."""
    base = plan.base_inputs or {}
    center = source_center_of(plan)
    gauges = sorted(
        (round(float(gauge.x), 8), round(float(gauge.y), 8), round(float(gauge.z), 8))
        for gauge in plan.gauges
    )
    end = plan.end_time_s
    if end is None and base.get("end_time_s") is not None:
        end = base.get("end_time_s")
    # Outer-radius stop writes a sentinel endTime. The spin is the comparison
    # window, not the value OpenFOAM stops on.
    if plan.stage == "2D" and str(base.get("stop_mode") or "") == "terminate":
        from models_2d import written_end_time_s

        end = written_end_time_s("terminate", 0.0 if end is None else float(end))
    record: Dict[str, Any] = {
        "stage": plan.stage,
        "end_time_s": None if end is None else float(end),
        "p_atm": float(plan.p_atm),
        "t_atm": _optional_float(base.get("t_atm")),
        "mass_kg": _optional_float(base.get("mass_kg")),
        "rho_charge": _optional_float(base.get("rho_charge")),
        "energy_j_per_kg": _optional_float(base.get("energy_j_per_kg")),
        "material_name": str(base.get("material_name") or ""),
        "source_center": [round(float(value), 8) for value in center],
        "gauges": gauges,
        "mesh_mode": row.mesh_mode,
        "cell_size": float(row.cell_size),
        "boundaries": _requested_boundaries(plan),
        "charge_selector": expected_charge_selector(plan, row),
        "mapped": bool(plan.mapped),
        "source_case": plan.source_case if plan.mapped else "",
        "source_time": str(plan.source_time or "") if plan.mapped else "",
    }
    if row.mesh_mode == MESH_AMR:
        record.update(
            {
                "max_level": int(row.max_level),
                "buffer_layers": int(row.buffer_layers),
                "refine_interval": int(row.refine_interval),
                "lower_threshold": float(row.lower_threshold),
                "unrefine_threshold": float(row.unrefine_threshold),
                "max_cells": int(row.max_cells),
            }
        )
    return record


def _optional_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _requested_boundaries(plan: RunPlan) -> Dict[str, str]:
    base = plan.base_inputs or {}
    if plan.stage == "1D":
        from completion_1d import right_boundary_for_mode

        mode = str(base.get("stop_mode") or "")
        preset = right_boundary_for_mode(mode) if mode else base.get("right_boundary")
        typed = _velocity_type(preset)
        if not typed:
            return {}
        return {"outlet": typed}
    if plan.stage == "2D":
        return {
            "ground": _velocity_type(base.get("bottom_boundary")),
            "outerRadius": _velocity_type(base.get("outer_boundary")),
            "top": _velocity_type(base.get("top_boundary")),
        }
    if plan.stage == "3D":
        raw = base.get("boundaries") or {}
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                raw = {}
        if isinstance(raw, dict):
            return {str(key): _velocity_type(value) for key, value in sorted(raw.items())}
        return {}
    right = base.get("right_boundary")
    if right:
        return {"right": _velocity_type(right)}
    return {}


def _fingerprint(record: Dict[str, Any]) -> str:
    raw = json.dumps(record, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def write_case_identity(case_dir: str, plan: RunPlan, row: PlanRow) -> str:
    """Store the identity of the setup that produced this case. The hash belongs to the case."""
    record = requested_record(plan, row)
    fingerprint = _fingerprint(record)
    path = os.path.join(case_dir, PROVENANCE_NAME)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"fingerprint": fingerprint, "record": record}, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return fingerprint


def pin_resolved_source(plan: RunPlan, case_dir: str) -> None:
    """Replace an unresolved mapped time with the time this case actually used."""
    if not plan.mapped or _concrete_time(plan.source_time):
        return
    source_case, source_time = _measured_source(case_dir)
    if _concrete_time(source_time):
        plan.source_time = str(source_time)
        if source_case:
            plan.source_case = source_case


def case_identity(case_dir: str) -> str:
    """Fingerprint carried by the case itself. Empty when the case cannot prove it."""
    measured = measure_case(case_dir)
    if measured is None:
        return ""
    provenance = _read_provenance(case_dir)
    if provenance is None:
        return _fingerprint(measured)
    record = provenance.get("record")
    fingerprint = str(provenance.get("fingerprint") or "")
    if not isinstance(record, dict) or not fingerprint or _fingerprint(record) != fingerprint:
        return ""
    if not _records_agree(record, measured):
        return ""
    return fingerprint


def case_supports_row(case_dir: str, plan: RunPlan, row: PlanRow) -> bool:
    """True when the case's own evidence is the setup this row is asking for."""
    if not case_dir or not os.path.isdir(case_dir):
        return False
    if plan.mapped and not _concrete_time(plan.source_time):
        return False
    record = _case_record(case_dir)
    if record is None:
        return False
    if not _records_agree(requested_record(plan, row), record):
        return False
    expected = _expected_detonation(plan)
    found = _detonation_point(case_dir)
    if expected is not None and found is not None and not _centers_agree(expected, found):
        return False
    return True


def reusable_case(plan: RunPlan, row: PlanRow, candidates: Sequence[str]) -> str:
    seen = set()
    for case_dir in candidates:
        if not case_dir or case_dir in seen:
            continue
        seen.add(case_dir)
        if case_identity(case_dir) and case_supports_row(case_dir, plan, row):
            return case_dir
    return ""


def _case_record(case_dir: str) -> Optional[Dict[str, Any]]:
    measured = measure_case(case_dir)
    if measured is None:
        return None
    provenance = _read_provenance(case_dir)
    if provenance is None:
        return measured
    record = provenance.get("record")
    fingerprint = str(provenance.get("fingerprint") or "")
    if not isinstance(record, dict) or _fingerprint(record) != fingerprint:
        return None
    if not _records_agree(record, measured):
        return None
    return record


def _read_provenance(case_dir: str) -> Optional[Dict[str, Any]]:
    path = os.path.join(case_dir, PROVENANCE_NAME)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def measure_case(case_dir: str) -> Optional[Dict[str, Any]]:
    """Physical setup readable from the case that produced the result.

    Returns None when a field the comparison needs cannot be established.
    A missing proof is not treated as a match.
    """
    if not case_dir or not os.path.isdir(case_dir):
        return None
    if log_status(case_dir) != STATUS_COMPLETED:
        return None
    if not _has_pressure_output(case_dir):
        return None
    control = _read_text(os.path.join(case_dir, "system", "controlDict"))
    dynamic = _read_text(os.path.join(case_dir, "constant", "dynamicMeshDict"))
    if not control or not dynamic:
        return None
    end = _foam_number(control, "endTime")
    cell = _block_cell_size(case_dir)
    if end is None or cell is None:
        return None
    pressure = _internal_scalar(case_dir, "p")
    temperature = _internal_scalar(case_dir, "T")
    if pressure is None or temperature is None:
        return None
    pref = _foam_number(control, "pRef")
    if pref is not None and not _close(pref, pressure, 1.0e-6, 1.0e-6):
        return None
    charge = _charge_evidence(case_dir)
    if charge is None:
        return None
    center = charge.get("centre")
    if center is None:
        return None
    boundaries = _velocity_boundaries(case_dir)
    if not boundaries:
        return None
    gauges = _probe_locations(case_dir)
    if not gauges:
        return None
    stage = _stage_of_case(case_dir)
    if stage not in STAGES:
        return None
    adaptive = "adaptiveFvMesh" in dynamic
    mesh_text = _read_text(os.path.join(case_dir, "system", "blockMeshDict"))
    divisions = _hex_divisions(mesh_text)
    record: Dict[str, Any] = {
        "stage": stage,
        "end_time_s": float(end),
        "p_atm": float(pressure),
        "t_atm": float(temperature),
        "mass_kg": charge.get("mass_kg"),
        "rho_charge": charge.get("rho_charge"),
        "energy_j_per_kg": charge.get("energy_j_per_kg"),
        "material_name": charge.get("material_name") or "",
        "source_center": [round(float(value), 8) for value in center],
        "gauges": sorted((round(point[0], 8), round(point[1], 8), round(point[2], 8)) for point in gauges),
        "mesh_mode": MESH_AMR if adaptive else MESH_FIXED,
        "cell_size": float(cell),
        "boundaries": boundaries,
        "charge_selector": charge.get("selector") or "",
        "mapped": False,
        "source_case": "",
        "source_time": "",
    }
    if record["mass_kg"] is None or record["rho_charge"] is None or record["energy_j_per_kg"] is None:
        return None
    source_case, source_time = _measured_source(case_dir)
    if source_case or source_time:
        if not source_case or not _concrete_time(source_time):
            return None
        record["mapped"] = True
        record["source_case"] = source_case
        record["source_time"] = str(source_time)
    if adaptive:
        amr = {
            "max_level": _foam_number(dynamic, "maxRefinement"),
            "buffer_layers": _foam_number(dynamic, "nBufferLayers"),
            "refine_interval": _foam_number(dynamic, "refineInterval"),
            "lower_threshold": _foam_number(dynamic, "lowerRefineLevel"),
            "unrefine_threshold": _foam_number(dynamic, "unrefineLevel"),
            "max_cells": _foam_number(dynamic, "maxCells"),
        }
        # The generator omits maxCells when it is the 200000000 default, matching building3D.
        if amr["max_cells"] is None:
            amr["max_cells"] = 200000000
        if any(value is None for value in amr.values()):
            return None
        record["max_level"] = int(amr["max_level"])
        record["buffer_layers"] = int(amr["buffer_layers"])
        record["refine_interval"] = int(amr["refine_interval"])
        record["lower_threshold"] = float(amr["lower_threshold"])
        record["unrefine_threshold"] = float(amr["unrefine_threshold"])
        record["max_cells"] = int(amr["max_cells"])
        unrefine_interval = _foam_number(dynamic, "unrefineInterval")
        if unrefine_interval is not None and int(unrefine_interval) != int(amr["refine_interval"]):
            record["unrefine_interval"] = int(unrefine_interval)
    if divisions is not None and divisions[0] == 1 and divisions[1] == 1 and divisions[2] > 1:
        record["radial_cells"] = int(divisions[2])
        record["radial_span"] = float(record["cell_size"]) * int(divisions[2])
    return record


def _records_agree(request: Dict[str, Any], measured: Dict[str, Any]) -> bool:
    if str(request.get("stage") or "") != str(measured.get("stage") or ""):
        return False
    if str(request.get("mesh_mode") or "") != str(measured.get("mesh_mode") or ""):
        return False
    if not _close(request.get("end_time_s"), measured.get("end_time_s"), 1.0e-6, 1.0e-12):
        return False
    if not _close(request.get("p_atm"), measured.get("p_atm"), 1.0e-6, 1.0e-6):
        return False
    if not _close(request.get("t_atm"), measured.get("t_atm"), 1.0e-6, 1.0e-6):
        return False
    if not _close(request.get("mass_kg"), measured.get("mass_kg"), 1.0e-6, 1.0e-9):
        return False
    if not _close(request.get("rho_charge"), measured.get("rho_charge"), 1.0e-6, 1.0e-6):
        return False
    if not _close(request.get("energy_j_per_kg"), measured.get("energy_j_per_kg"), 1.0e-6, 1.0e-3):
        return False
    if str(request.get("material_name") or "") != str(measured.get("material_name") or ""):
        return False
    if not _centers_agree(request.get("source_center"), measured.get("source_center")):
        return False
    if str(request.get("stage") or "") == "1D":
        if not _radii_agree(request.get("gauges"), measured.get("gauges")):
            return False
        if not _one_d_cell_agrees(
            request.get("cell_size"),
            measured.get("cell_size"),
            measured.get("radial_cells"),
            measured.get("radial_span"),
        ):
            return False
    else:
        if not _gauges_agree(request.get("gauges"), measured.get("gauges")):
            return False
        if not _close(request.get("cell_size"), measured.get("cell_size"), 1.0e-4, 1.0e-6):
            return False
    if not _boundaries_agree(request.get("boundaries") or {}, measured.get("boundaries") or {}):
        return False
    left_selector = str(request.get("charge_selector") or "")
    right_selector = str(measured.get("charge_selector") or "")
    if left_selector and right_selector and left_selector != right_selector:
        return False
    if bool(request.get("mapped")) != bool(measured.get("mapped")):
        return False
    if request.get("mapped"):
        if not _paths_match(str(request.get("source_case") or ""), str(measured.get("source_case") or "")):
            return False
        if not _concrete_time(request.get("source_time")) or not _concrete_time(measured.get("source_time")):
            return False
        if not _close(float(request["source_time"]), float(measured["source_time"]), 1.0e-6, 1.0e-12):
            return False
    if request.get("mesh_mode") == MESH_AMR:
        for key, relative, absolute in (
            ("max_level", 0.0, 0.0),
            ("buffer_layers", 0.0, 0.0),
            ("refine_interval", 0.0, 0.0),
            ("lower_threshold", 1.0e-6, 1.0e-9),
            ("unrefine_threshold", 1.0e-6, 1.0e-9),
            ("max_cells", 0.0, 0.0),
        ):
            if not _close(request.get(key), measured.get(key), relative or 0.0, absolute):
                return False
        if measured.get("unrefine_interval") not in (None, request.get("refine_interval")):
            if not _close(measured.get("unrefine_interval"), request.get("refine_interval"), 0.0, 0.0):
                return False
    return True


def _centers_agree(left: Any, right: Any) -> bool:
    try:
        a = [float(value) for value in left]
        b = [float(value) for value in right]
    except (TypeError, ValueError):
        return False
    if len(a) < 3 or len(b) < 3:
        return False
    return all(_close(a[index], b[index], 1.0e-6, 1.0e-6) for index in range(3))


def _one_d_cell_agrees(requested: Any, measured: Any, n_cells: Any, span: Any) -> bool:
    """True when the wedge cell is the requested size, or the 20-cell snap of it.

    The 1D generator uses ``max(20, int(span / dx))`` radial cells, so a 0.02 m
    request on a short domain is built as a slightly smaller cell.
    """
    if _close(requested, measured, 1.0e-4, 1.0e-6):
        return True
    try:
        count = int(n_cells)
        asked = float(requested)
        built = float(measured)
        length = float(span)
    except (TypeError, ValueError):
        return False
    if count < 20 or asked <= 0.0 or length <= 0.0 or built <= 0.0:
        return False
    expected = max(20, int(length / asked))
    if count != expected:
        return False
    return _close(built, length / count, 1.0e-4, 1.0e-6)


def _radii_agree(request: Any, measured: Any) -> bool:
    """1D gauges are stored as (R, 0, 0) but written on the cone ray."""
    try:
        wanted = [math.dist(tuple(float(part) for part in point), (0.0, 0.0, 0.0)) for point in request]
        found = [math.dist(tuple(float(part) for part in point), (0.0, 0.0, 0.0)) for point in measured]
    except (TypeError, ValueError):
        return False
    if not wanted:
        return False
    used = set()
    for radius in wanted:
        match = None
        for index, other in enumerate(found):
            if index in used:
                continue
            if abs(radius - other) <= 1.0e-4:
                match = index
                break
        if match is None:
            return False
        used.add(match)
    return True


def _gauges_agree(request: Any, measured: Any) -> bool:
    try:
        wanted = [tuple(float(part) for part in point) for point in request]
        found = [tuple(float(part) for part in point) for point in measured]
    except (TypeError, ValueError):
        return False
    if not wanted:
        return False
    used = set()
    for point in wanted:
        match = None
        for index, other in enumerate(found):
            if index in used:
                continue
            if math.dist(point, other) <= 1.0e-4:
                match = index
                break
        if match is None:
            return False
        used.add(match)
    return True


def _boundaries_agree(request: Dict[str, str], measured: Dict[str, str]) -> bool:
    if not request or not measured:
        return False
    for name, expected in request.items():
        if not expected:
            return False
        found = measured.get(name)
        if found is None:
            return False
        if str(found) != str(expected):
            return False
    return True


def _stage_of_case(case_dir: str) -> str:
    path = os.path.join(case_dir, "case_2d.json")
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            data = {}
        if str(data.get("dimension") or "").startswith("2D"):
            return "2D"
    text = _read_text(os.path.join(case_dir, "system", "blockMeshDict"))
    divisions = _hex_divisions(text)
    if divisions is None:
        return ""
    nx, ny, nz = divisions
    if nx == 1 and ny == 1 and nz > 1:
        return "1D"
    if nz == 1 and ny > 1:
        return "2D"
    if nz > 1 and ny > 1:
        return "3D"
    if ny == 1 and nz == 1:
        return "1D"
    return ""


def _internal_scalar(case_dir: str, name: str) -> Optional[float]:
    path = _first_existing(case_dir, (os.path.join("0.orig", name), os.path.join("0", name)))
    if not path:
        return None
    match = re.search(r"internalField\s+uniform\s+([0-9eE.+\-]+)", _read_text(path))
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def _velocity_boundaries(case_dir: str) -> Dict[str, str]:
    path = _first_existing(case_dir, (os.path.join("0.orig", "U"), os.path.join("0", "U")))
    if not path:
        return {}
    found = {}
    for match in re.finditer(r"(?m)^\s*([A-Za-z_][A-Za-z0-9_]*)\s*\{\s*type\s+([A-Za-z0-9_]+)\s*;", _read_text(path)):
        name = match.group(1)
        if name.lower() in _SKIP_PATCHES or name == "boundaryField":
            continue
        found[name] = match.group(2)
    return found


def _charge_evidence(case_dir: str) -> Optional[Dict[str, Any]]:
    set_fields = _read_text(os.path.join(case_dir, "system", "setFieldsDict"))
    audit = _energy_audit(case_dir)
    centre = _vector_after(set_fields, "centre")
    if centre is None:
        centre = _case_charge_center(case_dir)
    selector = ""
    for name in _CHARGE_SELECTORS:
        if name in set_fields:
            selector = name
            break
    mass = _foam_number(set_fields, "mass")
    rho = _foam_number(set_fields, "rho")
    audit_mass = None if audit is None else audit.get("mass_kg")
    audit_rho = None if audit is None else audit.get("rho_charge")
    if mass is not None and audit_mass is not None and not _close(mass, audit_mass, 1.0e-6, 1.0e-6):
        return None
    if rho is not None and audit_rho is not None and not _close(rho, audit_rho, 1.0e-6, 1.0e-6):
        return None
    if mass is None:
        mass = audit_mass
    if rho is None:
        rho = audit_rho
    if rho is None:
        rho = _source_rho(set_fields)
    energy = None if audit is None else audit.get("energy_j_per_kg")
    material = "" if audit is None else str(audit.get("material_name") or "")
    if centre is None or mass is None or rho is None or energy is None:
        return None
    return {
        "centre": centre,
        "mass_kg": float(mass),
        "rho_charge": float(rho),
        "energy_j_per_kg": float(energy),
        "material_name": material,
        "selector": selector,
    }


def _energy_audit(case_dir: str) -> Optional[Dict[str, Any]]:
    path = os.path.join(case_dir, "ggui_jwl_energy.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    user = data.get("user_inputs") or {}
    return {
        "energy_j_per_kg": _optional_float(user.get("E_charge_J_kg")),
        "rho_charge": _optional_float(user.get("rho0_kg_m3")),
        "mass_kg": _optional_float(user.get("W_kg")),
        "material_name": str(data.get("material_name") or ""),
    }


def _case_charge_center(case_dir: str) -> Optional[Tuple[float, float, float]]:
    path = os.path.join(case_dir, "case_2d.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    raw = data.get("charge_center")
    if not isinstance(raw, (list, tuple)) or len(raw) < 3:
        return None
    try:
        return (float(raw[0]), float(raw[1]), float(raw[2]))
    except (TypeError, ValueError):
        return None


def _vector_after(text: str, key: str) -> Optional[Tuple[float, float, float]]:
    match = re.search(
        rf"\b{re.escape(key)}\s*\(\s*([0-9eE.+\-]+)\s+([0-9eE.+\-]+)\s+([0-9eE.+\-]+)\s*\)",
        text,
    )
    if not match:
        return None
    try:
        return tuple(float(part) for part in match.groups())
    except ValueError:
        return None


def _source_rho(text: str) -> Optional[float]:
    match = re.search(r"volScalarFieldValue\s+rho\s+([0-9eE.+\-]+)", text)
    if not match:
        return None
    values = [float(item) for item in re.findall(r"volScalarFieldValue\s+rho\s+([0-9eE.+\-]+)", text)]
    if not values:
        return None
    return max(values)


def _expected_detonation(plan: RunPlan) -> Optional[Tuple[float, float, float]]:
    """2D initiation point. Remap uses the burst height; a direct charge uses the detonation height."""
    if plan.stage != "2D":
        return None
    base = plan.base_inputs or {}
    key = "height_of_burst" if plan.mapped else "detonation_height"
    if key not in base or base.get(key) is None:
        return None
    try:
        return (0.0, float(base[key]), 0.0)
    except (TypeError, ValueError):
        return None


def _detonation_point(case_dir: str) -> Optional[Tuple[float, float, float]]:
    text = _read_text(os.path.join(case_dir, "constant", "phaseProperties"))
    match = re.search(
        r"points\s+\(\(\s*([0-9eE.+\-]+)\s+([0-9eE.+\-]+)\s+([0-9eE.+\-]+)\s*\)\)",
        text,
    )
    if not match:
        return None
    try:
        return tuple(float(part) for part in match.groups())
    except ValueError:
        return None


def _measured_source(case_dir: str) -> Tuple[str, str]:
    """Resolved mapped source. An unresolved latest time is not a source identity.

    A direct-charge case keeps the mapping widgets in case_2d.json. Those fields
    did not produce the result, so they are not a source identity.
    """
    meta_path = os.path.join(case_dir, "case_2d.json")
    if os.path.isfile(meta_path):
        try:
            with open(meta_path, encoding="utf-8") as handle:
                meta = json.load(handle)
        except (OSError, json.JSONDecodeError):
            meta = {}
        if str(meta.get("initialization_source") or "") == "Direct Charge":
            return ("", "")
    found_case = ""
    found_time = ""
    report = os.path.join(case_dir, "mapping_report.json")
    if os.path.isfile(report):
        try:
            with open(report, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            data = {}
        found_case = str(data.get("source_case") or data.get("case_path") or "")
        found_time = str(data.get("source_time") or data.get("resolved_time") or "")
    path = os.path.join(case_dir, "case_2d.json")
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            data = {}
        mapping = data.get("mapping") or {}
        timing = data.get("remap_timing") or {}
        case_path = str(mapping.get("case_path") or "")
        specific = mapping.get("specific_time")
        physical = None if not isinstance(timing, dict) else timing.get("source_physical_time")
        if case_path:
            if found_case and not _paths_match(found_case, case_path):
                return ("", "")
            found_case = found_case or case_path
        concrete = physical if _concrete_time(physical) else specific
        if _concrete_time(concrete):
            if found_time and _concrete_time(found_time) and not _close(float(found_time), float(concrete), 1.0e-6, 1.0e-12):
                return ("", "")
            found_time = str(concrete)
        elif str(specific or "").strip().lower() in ("latest", "latesttime") and not _concrete_time(found_time):
            return (found_case, "")
    if found_case and not _concrete_time(found_time):
        return (found_case, "")
    return (found_case, found_time)


def _has_pressure_output(case_dir: str) -> bool:
    root = os.path.join(case_dir, "postProcessing")
    if not os.path.isdir(root):
        return False
    for dirpath, dirnames, files in os.walk(root):
        if "p" in files:
            return True
        depth = os.path.relpath(dirpath, root).count(os.sep)
        if depth >= 3:
            dirnames.clear()
    return False


def match_gauge_index(
    locations: Sequence[str],
    gauge: PlanGauge,
    *,
    radial: bool = False,
) -> Optional[int]:
    """Index of the probe at this gauge.

    1D probes are written on the cone centre-line, so a radius stored as
    ``(R, 0, 0)`` is not the Cartesian point in the file. Match those by
    radius. 2D and 3D gauges are the Cartesian probe coordinates.
    """
    gauge_xyz = (gauge.x, gauge.y, gauge.z)
    gauge_radius = math.dist(gauge_xyz, (0.0, 0.0, 0.0))
    best = None
    for index, location in enumerate(locations):
        xyz = xyz_from_location(location)
        if xyz is None:
            continue
        if radial:
            err = abs(math.dist(xyz, (0.0, 0.0, 0.0)) - gauge_radius)
        else:
            err = math.dist(xyz, gauge_xyz)
        if best is None or err < best[0]:
            best = (err, index)
    if best is None or best[0] > 1.0e-3:
        return None
    return best[1]
