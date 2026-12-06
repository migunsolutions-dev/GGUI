"""Open each selected blastFoam tutorial in the visible GGUI window and run it.

Launched only by ``python main_new.py`` with GGUI_GUI_DRIVER pointing here.
Buttons are the real controls. The native file dialog is given the Work copy
so the Open action's slot still runs.
"""
from __future__ import annotations

import json
import os
import re
import time
import traceback

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QAction, QApplication, QDialog, QDialogButtonBox, QFileDialog, QMessageBox

BATCH = os.environ.get(
    "GGUI_TUTORIAL_BATCH",
    r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\ggui_tutorial_batch_20261205",
)
DIRECT_ROOT = os.environ.get("GGUI_TUTORIAL_DIRECT", "")
TUTORIALS = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\blastfoam\tutorials"
OUT = os.environ.get(
    "GGUI_TUTORIAL_OUT",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "tutorial_batch_results.json"),
)

# Ordinary blastFoam cases, small meshes before snappy and mapped dependents.
RUN_ORDER = [
    r"blastFoam\freeField",
    r"blastFoam\delayedDetonation",
    r"blastFoam\twoChargeDetonation",
    r"blastFoam\shockTube_tabulated",
    r"blastFoam\axisymmetricCharge",
    r"blastFoam\internalDetonation\internalDetonation",
    r"blastFoam\internalDetonation\internalDetonation_withObstacle",
    r"blastFoam\internalDetonation\internalDetonation_withObstacleAndGlass",
    r"blastFoam\movingCone",
    r"blastFoam\mappedBuilding3D\sector",
    r"blastFoam\mappedBuilding3D\wedge",
    r"blastFoam\reacting",
    r"blastFoam\triplePointShockInteration",
    r"blastFoam\building3D",
    r"blastFoam\building3DWorkshop",
    r"blastFoam\burstingWindow_workshop",
    r"blastFoam\mappedBuilding3D\building3D",
]

EXCLUSIONS = {
    r"blastFoam\mappedBuilding3D": "Parent script only. It launches sector, wedge, or building3D, which are opened separately.",
    r"preCICE\flap": "Parent coupling script. It starts Fluid and a preCICE solid solver together, which is outside GGUI's blastFoam open and run path.",
    r"preCICE\flap\Fluid": "preCICE participant. GGUI does not launch or couple the solid solver this case requires.",
    r"preCICE\flap\Solid": "No OpenFOAM controlDict. The participant is CalculiX through preCICE.",
    r"blastParcelFoam\forwardStep": "Solver is blastParcelFoam, not the blastFoam workflow GGUI runs.",
    r"initializeAtmosphere": "Solver is initializeAtmosphere, a mesh and atmosphere utility tutorial.",
    r"blastXiFoam\deflagrationToDetonationTransition": "Solver is blastXiFoam.",
    r"solids4Foam\flap": "Solver is solids4Foam.",
    r"blastFSIFoam\building3D": "Solver is blastFSIFoam.",
    r"blastFSIFoam\flap": "Solver is blastFSIFoam and the case has no classifiable fluid mesh.",
    r"blastEquation\equation": "Parent of equation cases, no solver case of its own.",
    r"blastEquation\planarWall": "Solver is blastEquation.",
    r"blastEquation\univariateEquation": "Parent of univariate equation cases, no solver case of its own.",
    r"blastReactingFoam\reacting": "Solver is blastReactingFoam.",
    r"blastReactingFoam\obliqueShock": "Solver is blastReactingFoam.",
    r"blastEulerFoam\reactingParticles": "Solver is blastEulerFoam.",
    r"blastEulerFoam\shockTube_polydisperse": "Solver is blastEulerFoam.",
    r"setRefinedFields\setRefinedFields": "Solver is the setRefinedFields utility, not blastFoam.",
}

DIALOGS = []
PENDING = {"path": ""}
RESULTS = []


def _record_dialogs() -> None:
    def record(kind):
        def inner(*args, **kwargs):
            text = str(args[2]) if len(args) >= 3 else ""
            DIALOGS.append(f"{kind}: {text[:800]}")
            print(f"DIALOG {kind}: {text[:400]}", flush=True)
            return QMessageBox.Ok

        return inner

    QMessageBox.critical = record("critical")
    QMessageBox.warning = record("warning")
    QMessageBox.information = record("information")


def _accept_modal() -> None:
    for widget in QApplication.topLevelWidgets():
        if not isinstance(widget, QDialog) or not widget.isVisible():
            continue
        box = widget.findChild(QDialogButtonBox)
        if box is None:
            continue
        ok = box.button(QDialogButtonBox.Ok)
        if ok is not None and ok.isEnabled():
            ok.click()


def _status(window) -> str:
    return window.status_bar.lbl_status.text()


def _pump_until(app, predicate, timeout_s: float) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        app.processEvents()
        _accept_modal()
        if predicate():
            return True
        time.sleep(0.05)
    return False


def _foam(path: str, key: str) -> str:
    control = os.path.join(path, "system", "controlDict")
    if not os.path.isfile(control):
        return ""
    with open(control, encoding="utf-8", errors="ignore") as handle:
        text = handle.read()
    match = re.search(r"(?m)^\s*" + key + r"\s+([^;]+);", text)
    return match.group(1).strip() if match else ""


def _latest_time(case_dir: str):
    best = None
    if not case_dir or not os.path.isdir(case_dir):
        return None
    for name in os.listdir(case_dir):
        try:
            value = float(name)
        except ValueError:
            continue
        if value > 0 and os.path.isdir(os.path.join(case_dir, name)):
            best = value if best is None else max(best, value)
    return best


def _log_tail(case_dir: str, name: str = "log.blastFoam") -> str:
    path = os.path.join(case_dir or "", name)
    if not os.path.isfile(path):
        return ""
    with open(path, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        handle.seek(max(0, size - 8000))
        return handle.read().decode("utf-8", errors="ignore")


def _last_solver_time(text: str):
    matches = re.findall(r"(?m)^Time = ([0-9.eE+-]+)", text)
    if not matches:
        return None
    try:
        return float(matches[-1])
    except ValueError:
        return None


def _capture_view(window, app, relative: str, tab, case_dir: str) -> dict:
    viewer = window.tab_2d.viewer if tab is window.tab_2d else window.tab_3d.viewer
    plotter_ready = _pump_until(app, lambda: getattr(viewer, "_plotter", None) is not None, 20)
    if not plotter_ready:
        activate = getattr(viewer, "set_viewport_active", None)
        if callable(activate):
            activate(True)
            app.processEvents()
        plotter_ready = _pump_until(app, lambda: getattr(viewer, "_plotter", None) is not None, 15)
    shot = ""
    current = getattr(viewer, "current_case_dir", None) or ""
    if case_dir and os.path.normcase(os.path.normpath(current)) != os.path.normcase(os.path.normpath(case_dir)):
        load = getattr(viewer, "load_case", None)
        if callable(load):
            try:
                load(case_dir)
                app.processEvents()
            except Exception as exc:
                shot = f"load failed: {exc}"
    refresh = getattr(viewer, "refresh_view", None)
    if callable(refresh):
        try:
            refresh()
            app.processEvents()
        except Exception as exc:
            shot = f"{shot} refresh failed: {exc}".strip()
    plotter = getattr(viewer, "_plotter", None)
    if plotter is not None and hasattr(plotter, "screenshot"):
        shot_dir = os.path.join(os.path.dirname(OUT), "tutorial_views")
        os.makedirs(shot_dir, exist_ok=True)
        shot = os.path.join(shot_dir, relative.replace("\\", "_") + ".png")
        try:
            plotter.screenshot(shot)
        except Exception as exc:
            shot = f"screenshot failed: {exc}"
    return {
        "plotter": plotter_ready or getattr(viewer, "_plotter", None) is not None,
        "case": getattr(viewer, "current_case_dir", None),
        "screenshot": shot,
    }


def _to_linux(path: str) -> str:
    norm = path.replace("/", "\\")
    key = "Ubuntu-20.04\\"
    idx = norm.lower().find(key.lower())
    if idx < 0:
        raise RuntimeError(f"Not a WSL path: {path}")
    return "/" + norm[idx + len(key):].replace("\\", "/")


def _wait_for_direct(app, relative: str) -> str:
    """The GUI case starts after the direct Allrun of the same tutorial has recorded a result."""
    if not DIRECT_ROOT:
        return ""
    flag = os.path.join(DIRECT_ROOT, relative, "DIRECT_DONE")
    found = _pump_until(app, lambda: os.path.isfile(flag), 8 * 3600)
    if not found:
        return "direct-timeout"
    with open(flag, encoding="utf-8", errors="ignore") as handle:
        return handle.read().strip()


def _already_complete(case_dir: str, end_time: str) -> bool:
    tail = _log_tail(case_dir)
    if "FOAM FATAL" in tail or not re.search(r"(?m)^End\s*$", tail):
        return False
    observed = _last_solver_time(tail)
    try:
        end_value = float(end_time)
    except (TypeError, ValueError):
        return False
    return observed is not None and end_value > 0 and observed + 1.0e-12 >= end_value * 0.98


def _link_mapped_source() -> str:
    """Point the working mapped building at a completed axisymmetric child."""
    import subprocess

    base = _to_linux(os.path.join(BATCH, "blastFoam", "mappedBuilding3D"))
    wedge = os.path.join(BATCH, "blastFoam", "mappedBuilding3D", "wedge")
    sector = os.path.join(BATCH, "blastFoam", "mappedBuilding3D", "sector")
    target = "wedge" if _latest_time(wedge) is not None else ""
    if not target and _latest_time(sector) is not None:
        target = "sector"
    if not target:
        return "no completed axisymmetric child"
    subprocess.check_call(
        [
            "wsl", "-d", "Ubuntu-20.04", "-e", "bash", "-lc",
            f"ln -sfn {target} {base}/axisymmetricCharge && readlink {base}/axisymmetricCharge",
        ]
    )
    return target


def _attach_similarity(row: dict) -> None:
    text = str(row.get("direct") or "")
    time_match = re.search(r"time=([0-9.eE+-]+)", text)
    peak_match = re.search(r"maxp=([0-9.eE+-]+)", text)
    direct_time = float(time_match.group(1)) if time_match else None
    direct_peak = float(peak_match.group(1)) if peak_match else None
    gui_time = row.get("observed_time", row.get("solver_time"))
    peaks = re.findall(r"max\(p\):\s*([0-9.eE+-]+)", str(row.get("log_tail") or ""))
    gui_peak = float(peaks[-1]) if peaks else None
    row["direct_time"] = direct_time
    row["direct_maxp"] = direct_peak
    row["gui_maxp"] = gui_peak
    similar = False
    if row.get("outcome") == "completed" and direct_time and gui_time:
        time_close = abs(float(gui_time) - direct_time) <= 0.02 * max(abs(direct_time), 1e-12)
        peak_close = True
        if direct_peak is not None and gui_peak is not None and abs(direct_peak) > 0:
            peak_close = abs(gui_peak - direct_peak) <= 0.05 * abs(direct_peak)
        similar = time_close and peak_close
    row["similar"] = similar


def _save() -> None:
    payload = {
        "batch": BATCH,
        "selected": RUN_ORDER,
        "excluded": EXCLUSIONS,
        "results": RESULTS,
        "dialogs": DIALOGS,
    }
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)


def _open_action(window):
    for action in window.findChildren(QAction):
        if "Open OpenFOAM Case" in action.text():
            return action
    raise RuntimeError("Open OpenFOAM Case action is missing")


def _run_case(window, app, relative: str) -> dict:
    source = os.path.join(TUTORIALS, relative)
    work = os.path.join(BATCH, relative)
    row = {
        "tutorial": relative,
        "selected": True,
        "work": work,
        "source_preserved": os.path.isdir(source),
        "application": _foam(work, "application"),
        "end_time": _foam(work, "endTime"),
        "stop_at": _foam(work, "stopAt"),
    }
    print("CASE", relative, flush=True)
    row["direct"] = _wait_for_direct(app, relative)
    if row["direct"] == "direct-timeout":
        row["outcome"] = "blocked"
        row["blocker"] = "direct Allrun did not finish"
        return row
    if _already_complete(work, row["end_time"]):
        row["prior_gui_completion"] = True
        print("ALREADY COMPLETE", relative, flush=True)
    if relative == r"blastFoam\mappedBuilding3D\building3D":
        try:
            row["mapped_source"] = _link_mapped_source()
        except Exception as exc:
            row["mapped_source"] = f"link failed: {exc}"
        if row["mapped_source"] in ("no completed axisymmetric child",) or str(row["mapped_source"]).startswith("link failed"):
            row["outcome"] = "blocked"
            row["blocker"] = f"mapped building needs a completed sector or wedge child; {row['mapped_source']}"
            return row
    before = len(DIALOGS)
    PENDING["path"] = work

    def directory(*_args, **_kwargs):
        return PENDING["path"]

    QFileDialog.getExistingDirectory = directory
    opened = {
        "dir3": getattr(window, "active_case_dir_3d", None),
        "dir2": getattr(window, "active_case_dir_2d", None),
        "status": _status(window),
    }
    _open_action(window).trigger()
    def opened_now():
        return (
            getattr(window, "active_case_dir_3d", None) != opened["dir3"]
            or getattr(window, "active_case_dir_2d", None) != opened["dir2"]
            or len(DIALOGS) > before
            or _status(window) != opened["status"]
        )
    if not _pump_until(app, opened_now, 180):
        row["outcome"] = "open-timeout"
        return row

    def _import_settled():
        if getattr(window, "_prep_is_active", lambda: False)():
            return False
        if window.runner is not None and window.runner.isRunning():
            return False
        status = _status(window)
        if any(token in status for token in ("Importing", "Preparing", "Hashing", "Inspecting")):
            return False
        if len(DIALOGS) > before:
            return True
        lowered = status.lower()
        if any(token in lowered for token in ("ready", "failed", "not supported", "invalid", "ambiguous")):
            return True
        return getattr(window, "active_case_dir_3d", None) not in (None, opened["dir3"])

    if not _pump_until(app, _import_settled, 180):
        row["outcome"] = "open-timeout"
        row["status_after_open"] = _status(window)
        row["blocker"] = "case open did not settle"
        return row

    def _active_matches():
        wanted = os.path.normcase(os.path.normpath(work))
        candidates = [
            getattr(window, "active_case_dir_3d", None),
            getattr(window, "active_case_dir_2d", None),
        ]
        imported = getattr(window.tab_2d, "_imported_case", None)
        if imported is not None:
            candidates.append(
                getattr(imported, "working_copy_dir", None) or getattr(imported, "case_dir", None)
            )
        for current in candidates:
            if current and os.path.normcase(os.path.normpath(current)) == wanted:
                return True
        return False

    if not _active_matches():
        opened["dir3"] = getattr(window, "active_case_dir_3d", None)
        opened["dir2"] = getattr(window, "active_case_dir_2d", None)
        opened["status"] = _status(window)
        before = len(DIALOGS)
        _open_action(window).trigger()
        if not _pump_until(app, _import_settled, 180):
            row["outcome"] = "open-timeout"
            row["status_after_open"] = _status(window)
            row["blocker"] = "case reopen did not settle"
            return row
    row["status_after_open"] = _status(window)
    row["opened_3d"] = getattr(window, "active_case_dir_3d", None)
    row["opened_2d"] = getattr(window, "active_case_dir_2d", None)
    new_dialogs = DIALOGS[before:]
    row["open_dialogs"] = new_dialogs
    if any("Not Supported" in item or "Ambiguous" in item or "Invalid Case" in item or "Topology" in item for item in new_dialogs):
        row["outcome"] = "blocked-at-open"
        row["blocker"] = new_dialogs[-1] if new_dialogs else _status(window)
        return row
    if not _active_matches():
        row["outcome"] = "blocked-at-open"
        row["blocker"] = f"GGUI did not open {work}; status={_status(window)}; dialogs={new_dialogs}"
        return row
    tab = window.tabs.currentWidget()
    if row.get("prior_gui_completion"):
        row["solver_started"] = True
        row["solver_case"] = work
        row["status"] = "Done"
        row["log_tail"] = _log_tail(work)
        row["final_time"] = _latest_time(work)
        row["solver_time"] = _last_solver_time(row["log_tail"])
        row["observed_time"] = row["solver_time"]
        row["log_has_end"] = True
        row["log_fatal"] = False
        row["reached_end_time"] = True
        row["result_view"] = _capture_view(window, app, relative, tab, work)
        row["outcome"] = "completed"
        row["note"] = "Reached the tutorial end time in the preceding visible GUI pass. Reopened here for the result."
        return row
    button = getattr(tab, "btn_exact_end", None)
    if button is None:
        row["outcome"] = "no-run-button"
        return row
    app.processEvents()
    row["run_button"] = {"text": button.text(), "visible": button.isVisible(), "enabled": button.isEnabled()}
    if button.isHidden() or not button.isEnabled():
        row["outcome"] = "run-disabled"
        row["blocker"] = f"{button.text()} hidden={button.isHidden()} enabled={button.isEnabled()} status={_status(window)}"
        return row
    status_before_click = _status(window)
    button.click()
    seen = {"running": False}

    def solver_observed():
        if window.runner is not None and window.runner.isRunning():
            seen["running"] = True
            return True
        return False

    started = _pump_until(app, solver_observed, 90)
    row["solver_started"] = seen["running"] or "fresh_full" in _status(window) or "Running" in _status(window)
    if not started and not row["solver_started"]:
        row["outcome"] = "solver-did-not-start"
        row["status"] = _status(window)
        row["dialogs_after_click"] = DIALOGS[before:]
        return row
    case_dir = getattr(window, "active_case_dir_2d", None) if tab is window.tab_2d else getattr(window, "active_case_dir_3d", None)
    row["solver_case"] = case_dir
    if any(name in relative for name in ("building", "bursting")):
        timeout = 5400
    elif "triplePoint" in relative:
        timeout = 10800
    elif any(name in relative for name in ("reacting", "internalDetonation", "movingCone")):
        timeout = 3600
    else:
        timeout = 1200
    finished = _pump_until(
        app,
        lambda: window.runner is None and _status(window) not in ("",) and "Running" not in _status(window) and "Preparing" not in _status(window) and "Importing" not in _status(window),
        timeout,
    )
    row["finished_wait"] = finished
    row["status"] = _status(window)
    row["log_tail"] = _log_tail(case_dir)
    row["allrun_tail"] = _log_tail(case_dir, "log.Allrun")
    row["final_time"] = _latest_time(case_dir)
    row["solver_time"] = _last_solver_time(row["log_tail"])
    row["log_has_end"] = bool(re.search(r"(?m)^End\s*$", row["log_tail"]))
    row["log_fatal"] = "FOAM FATAL" in row["log_tail"] or "FOAM FATAL" in row["allrun_tail"]
    row["result_view"] = _capture_view(window, app, relative, tab, case_dir or work)
    try:
        end_value = float(row["end_time"])
    except (TypeError, ValueError):
        end_value = None
    observed = row["solver_time"] if row["solver_time"] is not None else row["final_time"]
    row["observed_time"] = observed
    if end_value is not None and observed is not None and end_value > 0:
        row["reached_end_time"] = observed + 1.0e-12 >= end_value * 0.98
    else:
        row["reached_end_time"] = False
    stop = (row.get("stop_at") or "endTime").strip()
    time_ok = row["reached_end_time"] or stop not in ("endTime",)
    reached = row["log_has_end"] and not row["log_fatal"] and _status(window).startswith("Done") and time_ok
    row["outcome"] = "completed" if reached else "failed"
    if row["outcome"] != "completed":
        row["blocker"] = row["status"] or row["log_tail"][-200:]
    return row


def run(window, app) -> None:
    _record_dialogs()
    timer = QTimer(window)
    timer.timeout.connect(_accept_modal)
    timer.start(200)
    window.raise_()
    window.activateWindow()
    app.processEvents()
    last_success = None
    try:
        start_at = os.environ.get("GGUI_TUTORIAL_FROM", "")
        order = RUN_ORDER
        if start_at:
            if start_at not in RUN_ORDER:
                raise RuntimeError(f"GGUI_TUTORIAL_FROM is not in RUN_ORDER: {start_at}")
            order = RUN_ORDER[RUN_ORDER.index(start_at):]
        for relative in order:
            try:
                row = _run_case(window, app, relative)
            except Exception as exc:
                row = {"tutorial": relative, "selected": True, "outcome": "exception", "blocker": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc()}
                print(row["traceback"], flush=True)
            _attach_similarity(row)
            RESULTS.append(row)
            _save()
            print("RESULT", relative, row.get("outcome"), row.get("final_time"), flush=True)
            if row.get("outcome") == "completed":
                last_success = row
            if window.runner is not None and window.runner.isRunning():
                print("LEAVE running", relative, flush=True)
                break
    finally:
        _save()
    if last_success and (window.runner is None or not window.runner.isRunning()):
        PENDING["path"] = last_success["work"]
        _open_action(window).trigger()
        _pump_until(app, lambda: _status(window) != "", 60)
        _accept_modal()
    print("TUTORIAL_BATCH_DONE", "last", None if last_success is None else last_success["tutorial"], flush=True)
