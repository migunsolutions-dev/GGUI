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
            {"name": gauge.name, "radius": gauge.distance_m if gauge.y == 0 and gauge.z == 0 else math.hypot(gauge.x, gauge.z), "height": gauge.y}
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
    """Hide a result whose settings no longer match, and keep its provenance."""
    current = mesh_fingerprint(plan, row)
    if row.result_fingerprint and current != row.result_fingerprint:
        if row.status in RESULT_STATUSES:
            row.kept_case_dir = row.case_dir
            row.kept_fingerprint = row.result_fingerprint
            row.kept_status = row.status
            row.kept_runtime_s = row.runtime_s
        row.status = STATUS_STALE
        return
    if row.status == STATUS_STALE and row.kept_fingerprint and current == row.kept_fingerprint:
        row.case_dir = row.kept_case_dir
        row.result_fingerprint = row.kept_fingerprint
        row.status = row.kept_status or STATUS_REUSED
        row.runtime_s = row.kept_runtime_s


def result_is_current(plan: RunPlan, row: PlanRow) -> bool:
    if row.status not in RESULT_STATUSES:
        return False
    if not row.case_dir or not os.path.isdir(row.case_dir):
        return False
    return row.result_fingerprint == mesh_fingerprint(plan, row)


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
) -> Dict[str, Any]:
    """One displayed scalar or series for a gauge. Incomplete impulse is not a number."""
    if not result_is_current(plan, row):
        return {"state": "missing", "value": None, "series": None, "reason": "No current result"}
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
        if not validity.comparable or validity.impulse_pa_s is None:
            return {
                "state": "truncated" if validity.truncated or validity.status == "truncated" else (validity.status or "incomplete"),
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
    loaded = load_case_histories(row.case_dir, plan.stage)
    locations = loaded["pressure"][0]
    index = match_gauge_index(locations, gauge)
    if index is None:
        return {"state": "missing", "value": None, "series": None, "reason": "Probe is missing"}
    return gauge_metric(plan, row, index, metric)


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


def sampling_line(gauge: PlanGauge) -> str:
    if gauge.line:
        return gauge.line
    radius = math.hypot(gauge.x, gauge.z)
    if radius < 1.0e-8 and abs(gauge.y) < 1.0e-8:
        return "origin"
    if radius < 1.0e-6:
        return "axis"
    if abs(gauge.y) < 1.0e-6:
        return "ground"
    angle = math.degrees(math.atan2(gauge.y, radius))
    return f"{angle:.0f} deg"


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
    return STATUS_INTERRUPTED


def _foam_number(text: str, key: str) -> Optional[float]:
    import re

    match = re.search(rf"(?m)^[ \t]*{re.escape(key)}[ \t]+([^;]+);", text)
    if not match:
        return None
    try:
        return float(match.group(1).split()[0])
    except ValueError:
        return None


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
    divisions = re.search(r"hex\s*\([^)]*\)\s*\(\s*(\d+)\s+(\d+)\s+(\d+)\s*\)", text)
    if len(vertices) < 2 or not divisions:
        return None
    span = math.dist(vertices[0], vertices[1])
    count = int(divisions.group(1))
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


def case_supports_row(case_dir: str, plan: RunPlan, row: PlanRow) -> bool:
    """True when this finished case is the same mesh, end time, and gauges."""
    if not case_dir or not os.path.isdir(case_dir):
        return False
    if log_status(case_dir) != STATUS_COMPLETED:
        return False
    dynamic_path = os.path.join(case_dir, "constant", "dynamicMeshDict")
    try:
        with open(dynamic_path, encoding="utf-8", errors="replace") as handle:
            dynamic = handle.read()
    except OSError:
        return False
    adaptive = "adaptiveFvMesh" in dynamic
    if (row.mesh_mode == MESH_AMR) != adaptive:
        return False
    cell = _block_cell_size(case_dir)
    if cell is None or abs(cell - float(row.cell_size)) > max(1.0e-6, abs(float(row.cell_size)) * 1.0e-4):
        return False
    control_path = os.path.join(case_dir, "system", "controlDict")
    try:
        with open(control_path, encoding="utf-8", errors="replace") as handle:
            control = handle.read()
    except OSError:
        return False
    end = _foam_number(control, "endTime")
    if plan.end_time_s is not None and (end is None or abs(end - float(plan.end_time_s)) > max(1.0e-12, abs(float(plan.end_time_s)) * 1.0e-6)):
        return False
    if row.mesh_mode == MESH_AMR:
        expected = {
            "maxRefinement": float(row.max_level),
            "nBufferLayers": float(row.buffer_layers),
            "refineInterval": float(row.refine_interval),
            "lowerRefineLevel": float(row.lower_threshold),
            "unrefineLevel": float(row.unrefine_threshold),
            "maxCells": float(row.max_cells),
        }
        for key, value in expected.items():
            found = _foam_number(dynamic, key)
            if found is None or abs(found - value) > max(1.0e-6, abs(value) * 1.0e-6):
                return False
    if plan.mapped:
        extra = ""
        report_path = os.path.join(case_dir, "mapping_report.json")
        if os.path.isfile(report_path):
            try:
                with open(report_path, encoding="utf-8", errors="replace") as handle:
                    extra = handle.read()
            except OSError:
                extra = ""
        blob = control + "\n" + extra
        source_name = os.path.basename(os.path.normpath(plan.source_case)) if plan.source_case else ""
        if plan.source_case and plan.source_case not in blob and source_name not in blob:
            return False
        if plan.source_time and plan.source_time not in blob:
            return False
    locations = _probe_locations(case_dir)
    for gauge in plan.gauges:
        if not any(math.dist(point, (gauge.x, gauge.y, gauge.z)) <= 1.0e-4 for point in locations):
            return False
    return True


def reusable_case(plan: RunPlan, row: PlanRow, candidates: Sequence[str]) -> str:
    seen = set()
    for case_dir in candidates:
        if not case_dir or case_dir in seen:
            continue
        seen.add(case_dir)
        if case_supports_row(case_dir, plan, row):
            return case_dir
    return ""


def match_gauge_index(locations: Sequence[str], gauge: PlanGauge) -> Optional[int]:
    best = None
    for index, location in enumerate(locations):
        xyz = xyz_from_location(location)
        if xyz is None:
            continue
        err = math.dist(xyz, (gauge.x, gauge.y, gauge.z))
        if best is None or err < best[0]:
            best = (err, index)
    if best is None or best[0] > 1.0e-3:
        return None
    return best[1]
