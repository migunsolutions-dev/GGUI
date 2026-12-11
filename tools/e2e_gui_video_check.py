"""Open-GUI check of 1D, 2D, and 3D blastFoam runs, Validation, and Run Plan.

Drives the real BlastFoam window through Qt widgets only. Frames come from
``window.grab()`` — the script does not move the mouse or send keystrokes.
Solver stretches are stored at 2 fps. Every Validation and Run Plan result
view is held for 2.8 s of video time.

Writes ``artifacts/e2e_1d_2d_3d_validation_runplan.mp4``.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.pop("QT_QPA_PLATFORM", None)
os.environ["PYVISTA_OFF_SCREEN"] = "false"

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QApplication, QComboBox, QMessageBox, QPushButton

ARTIFACTS = ROOT / "artifacts"
VIDEO = ARTIFACTS / "e2e_1d_2d_3d_validation_runplan.mp4"
REPORT = ARTIFACTS / "e2e_report.txt"
FPS = 2
HOLD_S = 2.8
SAMPLE_S = 0.5

DIALOGS: list[tuple[str, str, str]] = []
STDERR_PARTS: list[str] = []
CHECKLIST: list[str] = []


class CheckFailure(RuntimeError):
    pass


class _Tee:
    def __init__(self, stream, sink: list[str]):
        self._stream = stream
        self._sink = sink

    def write(self, data):
        text = str(data)
        self._sink.append(text)
        self._stream.write(text)
        return len(text)

    def flush(self):
        self._stream.flush()

    def isatty(self):
        return False


def _dialog(kind):
    def inner(*args, **kwargs):
        title = args[1] if len(args) > 1 else str(kwargs.get("title", ""))
        text = args[2] if len(args) > 2 else str(kwargs.get("text", ""))
        DIALOGS.append((kind, title, text))
        print(f"[dialog {kind}] {title}: {text}", flush=True)
        if kind == "question":
            return QMessageBox.Yes
        return QMessageBox.Ok

    return inner


def _install_dialog_guards():
    QMessageBox.information = _dialog("information")
    QMessageBox.warning = _dialog("warning")
    QMessageBox.critical = _dialog("critical")
    QMessageBox.question = _dialog("question")
    QMessageBox.about = _dialog("about")


def _close_message_boxes():
    app = QApplication.instance()
    if app is None:
        return
    for widget in app.topLevelWidgets():
        if isinstance(widget, QMessageBox) and widget.isVisible():
            DIALOGS.append(("exec", widget.windowTitle(), widget.text()))
            print(f"[dialog exec] {widget.windowTitle()}: {widget.text()}", flush=True)
            widget.done(int(QMessageBox.Yes))


def _stderr_problem() -> str:
    text = "".join(STDERR_PARTS)
    if "Traceback (most recent call last)" in text:
        return "unhandled Python exception on stderr"
    lowered = text.lower()
    if "cannot open directory" in lowered and "constant" in lowered:
        return "red VTK constant/ directory error"
    if "vtkpopenfoamreader" in lowered and "error" in lowered and "constant" in lowered:
        return "red VTK constant/ directory error"
    return ""


class Recorder:
    def __init__(self, window, path: Path):
        self.window = window
        self.path = path
        self.proc = None
        self.width = 0
        self.height = 0
        self.frames = 0
        self._closed = False

    def start(self):
        import imageio_ffmpeg

        frame = self._grab()
        self.width = frame[0]
        self.height = frame[1]
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            exe,
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{self.width}x{self.height}",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(self.path),
        ]
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        self._write(frame[2])

    def _grab(self):
        image = self.window.grab().toImage().convertToFormat(QImage.Format_RGB888)
        width = image.width() - (image.width() % 2)
        height = image.height() - (image.height() % 2)
        if width < 2 or height < 2:
            raise CheckFailure("main window grab is empty; the window is not painted")
        if self.width and (width != self.width or height != self.height):
            image = image.scaled(self.width, self.height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            width, height = self.width, self.height
        elif not self.width:
            image = image.copy(0, 0, width, height)
        stride = image.bytesPerLine()
        pointer = image.bits()
        pointer.setsize(image.byteCount())
        raw = bytes(pointer)
        row = width * 3
        packed = bytearray(height * row)
        for y in range(height):
            start = y * stride
            packed[y * row:(y + 1) * row] = raw[start:start + row]
        return width, height, bytes(packed)

    def _write(self, payload: bytes):
        if self.proc is None or self.proc.stdin is None:
            raise CheckFailure("video encoder is not running")
        self.proc.stdin.write(payload)
        self.frames += 1

    def sample(self):
        _w, _h, payload = self._grab()
        self._write(payload)

    def hold(self, seconds: float = HOLD_S):
        _w, _h, payload = self._grab()
        count = max(1, int(round(seconds * FPS)))
        for _ in range(count):
            self._write(payload)
            QApplication.processEvents()

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self.proc is None:
            return
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except Exception:
            pass
        err = b""
        try:
            _out, err = self.proc.communicate(timeout=120)
        except Exception as exc:
            self.proc.kill()
            raise CheckFailure(f"ffmpeg did not finish: {exc}") from exc
        if self.proc.returncode != 0:
            raise CheckFailure(err.decode("utf-8", "replace")[-2000:] or "ffmpeg failed")

    @property
    def duration_s(self) -> float:
        return self.frames / float(FPS)


class Session:
    def __init__(self, app, window, recorder: Recorder):
        self.app = app
        self.window = window
        self.recorder = recorder
        self.last_success = False
        self.run_done = False
        self._next_sample = 0.0

    def note(self, text: str):
        CHECKLIST.append(text)
        print(f"[check] {text}", flush=True)

    def fail(self, text: str):
        print(f"[FAIL] {text}", flush=True)
        raise CheckFailure(text)

    def pump(self, seconds: float, record: bool = True):
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            self._tick(record)

    def _tick(self, record: bool):
        QApplication.processEvents()
        _close_message_boxes()
        problem = _stderr_problem()
        if problem:
            self.fail(problem)
        for kind, title, text in DIALOGS[-3:]:
            blob = f"{title} {text}".lower()
            if kind == "critical" or "traceback" in blob or "foam fatal" in blob:
                self.fail(f"dialog: {title}: {text}")
        now = time.perf_counter()
        if record and self.recorder.proc is not None and now >= self._next_sample:
            self.recorder.sample()
            self._next_sample = now + SAMPLE_S
        time.sleep(0.02)

    def hold_view(self, label: str):
        self.pump(0.45, record=False)
        self.recorder.hold(HOLD_S)
        self.note(label)

    def wait_until(self, predicate, timeout: float, label: str):
        start = time.perf_counter()
        last_log = start
        while time.perf_counter() - start < timeout:
            self._tick(True)
            if predicate():
                print(f"[wait] {label} ready in {time.perf_counter() - start:.1f}s", flush=True)
                return
            if time.perf_counter() - last_log > 15:
                print(f"[wait] {label} still running ({time.perf_counter() - start:.0f}s)", flush=True)
                last_log = time.perf_counter()
        self.fail(f"timed out after {timeout:.0f}s waiting for {label}. Dialogs: {DIALOGS[-4:]}")

    def click(self, button: QPushButton):
        if button is None or not button.isEnabled():
            name = button.text() if button is not None else "missing button"
            self.fail(f"button is disabled: {name}")
        button.click()
        self.pump(0.25)

    def show_tab(self, widget):
        self.app.tabs.setCurrentWidget(widget)
        self.pump(0.4)

    def button(self, parent, text: str) -> QPushButton:
        for child in parent.findChildren(QPushButton):
            if child.text() == text:
                return child
        self.fail(f"no button named {text}")
        raise AssertionError

    def set_combo(self, combo: QComboBox, text: str):
        index = combo.findText(text)
        if index < 0:
            for i in range(combo.count()):
                if text in combo.itemText(i):
                    index = i
                    break
        if index < 0:
            choices = [combo.itemText(i) for i in range(combo.count())]
            self.fail(f"{text!r} is not in {choices}")
        combo.setCurrentIndex(index)
        self.pump(0.15, record=False)

    def busy(self) -> bool:
        if self.app._prep_is_active():
            return True
        runner = getattr(self.app, "runner", None)
        try:
            if runner is not None and runner.isRunning():
                return True
        except Exception:
            return True
        return False

    def arm_run(self):
        self.run_done = False
        self.last_success = False

    def hook_finish(self):
        original = self.app.on_simulation_finished

        def wrapped(success):
            self.last_success = bool(success)
            self.run_done = True
            print(f"[solver] finished success={bool(success)}", flush=True)
            return original(success)

        self.app.on_simulation_finished = wrapped


def _table_headers(table):
    headers = []
    for column in range(table.columnCount()):
        item = table.horizontalHeaderItem(column)
        headers.append(item.text() if item is not None else "")
    return headers


def _column(table, header: str) -> int:
    for index, name in enumerate(_table_headers(table)):
        if header in name:
            return index
    return -1


def _cell(table, row: int, column: int) -> str:
    item = table.item(row, column)
    return item.text().strip() if item is not None else ""


def _numeric(text: str) -> bool:
    if not text or re.search(r"n\s*/\s*a", text, re.IGNORECASE):
        return False
    return bool(re.search(r"\d", text))


def _require_column_number(session: Session, table, header: str):
    column = _column(table, header)
    if column < 0:
        session.fail(f"table has no {header!r} column ({_table_headers(table)})")
    values = [_cell(table, row, column) for row in range(table.rowCount())]
    if not any(_numeric(value) for value in values):
        session.fail(f"{header} has no numeric value: {values}")


def _row_value(table, label: str, column: int = 1) -> str:
    for row in range(table.rowCount()):
        if label in _cell(table, row, 0):
            return _cell(table, row, column)
    return ""


def _require_curve(session: Session, canvas, label: str):
    axes = canvas.figure.axes if hasattr(canvas, "figure") else [canvas.axes]
    for axis in axes:
        for line in axis.get_lines():
            if len(line.get_xdata()) > 1:
                return
    session.fail(f"{label} plot has no curve")


def _tail(path: Path, limit: int = 12000) -> str:
    if not path.is_file():
        return ""
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        handle.seek(max(0, handle.tell() - limit))
        return handle.read().decode("utf-8", "replace")


def _assert_log_clean(session: Session, case_dir: str):
    tail = _tail(Path(case_dir) / "log.blastFoam")
    if not tail:
        session.fail(f"missing log.blastFoam in {case_dir}")
    if "FOAM FATAL" in tail or "Floating point exception" in tail:
        session.fail(f"solver log failed in {case_dir}: {tail[-500:]}")


def _assert_wave_stop(session: Session, case_dir: str, filename: str):
    path = Path(case_dir) / filename
    if not path.is_file():
        session.fail(f"missing {filename} in {case_dir}")
    data = json.loads(path.read_text(encoding="utf-8"))
    reason = str(data.get("stop_reason") or "")
    reached = bool(data.get("wave_radius_reached"))
    if reason != "wave_radius_reached" and not reached:
        session.fail(f"{filename} did not record a boundary stop: {reason or data}")
    session.note(f"Terminate stopped at the boundary ({filename}, {reason or 'wave_radius_reached'})")


def _focus_dimension(tab, dim: str):
    tab._display_sync_key = tab._snapshot_cache_key()
    tab.chk_show_1d.setChecked(dim == "1d")
    tab.chk_show_2d.setChecked(dim == "2d")
    tab.chk_show_3d.setChecked(dim == "3d")


def _use_current(session: Session, dim: str):
    session.show_tab(session.app.tab_validation)
    session.click(session.app.tab_validation.btn_use_current)
    session.pump(0.6)
    _focus_dimension(session.app.tab_validation, dim)


def _show_kb(session: Session, burst_radio, quantity: str, label: str):
    tab = session.app.tab_validation
    session.set_combo(tab.combo_mode, "Kingery-Bulmash")
    burst_radio.setChecked(True)
    session.set_combo(tab.combo_kb_source, "UFC 3-340-02")
    session.set_combo(tab.combo_kb_qty, quantity)
    session.pump(0.5)
    _require_column_number(session, tab.table, "BF Peak Pressure")
    _require_column_number(session, tab.table, "BF Positive Impulse")
    _require_column_number(session, tab.table, "Error %")
    _require_curve(session, tab.plot_canvas, label)
    session.recorder.hold(HOLD_S)
    session.note(label)


def _require_metric_row(session: Session, table, metric: str):
    for row in range(table.rowCount()):
        if _cell(table, row, 0) != metric:
            continue
        bf = _cell(table, row, 1)
        ref = _cell(table, row, 2)
        if not _numeric(bf) or not _numeric(ref):
            session.fail(f"{metric} row is {bf!r} vs {ref!r}")
        return
    session.fail(f"table has no {metric} row")


def _show_conwep(session: Session, kind: str, label: str):
    tab = session.app.tab_validation
    session.set_combo(tab.combo_mode, "CONWEP")
    session.set_combo(tab.combo_cw_ptype, kind)
    session.pump(0.5)
    _require_metric_row(session, tab.table, "Peak Pressure")
    _require_metric_row(session, tab.table, "Positive Impulse")
    _require_curve(session, tab.plot_canvas, label)
    session.recorder.hold(HOLD_S)
    session.note(label)


def _show_numerical(session: Session, label_prefix: str):
    tab = session.app.tab_validation
    session.set_combo(tab.combo_mode, "Numerical")
    for choice in ("Courant Number vs Time", "deltaT vs Time", "Total Cells vs Time"):
        session.set_combo(tab.combo_num_plot, choice)
        session.pump(0.45)
        status = tab.lbl_status.text()
        if "FOAM FATAL" in status or "Floating-point" in status:
            session.fail(f"numerical status: {status}")
        _require_curve(session, tab.plot_canvas, f"{label_prefix} {choice}")
        session.recorder.hold(HOLD_S)
        session.note(f"{label_prefix} {choice}")


def _place_gauges(session: Session):
    """Add one gauge per dimension through the Time History Locations dialog."""

    def fill():
        for widget in QApplication.topLevelWidgets():
            if widget.__class__.__name__ != "TimeHistoryLocationsDialog" or not widget.isVisible():
                continue
            widget._add_1d()
            widget.tbl_1d.item(0, 0).setText("0.20")
            widget.tbl_1d.item(0, 1).setText("G1")
            widget._add_2d()
            widget.tbl_2d.item(0, 0).setText("0.25")
            widget.tbl_2d.item(0, 1).setText("0.02")
            widget.tbl_2d.item(0, 2).setText("P1")
            widget._add_3d()
            for column, text in enumerate(("0.12", "0", "0")):
                widget.tbl_3d.item(0, column).setText(text)
            widget.accept()

    QTimer.singleShot(0, fill)
    session.app._on_time_history_locations()
    if not session.app.tab_1d._gauge_locations:
        session.fail("1D gauge was not saved from Time History Locations")
    if not session.app.tab_2d._probes():
        session.fail("2D probe was not saved from Time History Locations")
    if not session.app.probes_model.probes():
        session.fail("3D probe was not saved from Time History Locations")
    session.note("Time History Locations: 1D r=0.20 m, 2D (0.25, 0.02), 3D (0.12, 0, 0)")


def _keep_time_folders(session: Session):
    def accept_dialog():
        for widget in QApplication.topLevelWidgets():
            if widget.__class__.__name__ == "OutputFileOptionsDialog" and widget.isVisible():
                widget.chk_keep_times_2d.setChecked(True)
                widget.chk_keep_times_3d.setChecked(True)
                widget.spin_cycle_write_2d.setValue(0)
                widget.spin_cycle_write_3d.setValue(0)
                widget.accept()

    QTimer.singleShot(0, accept_dialog)
    session.app._on_output_options()
    if not session.app.tab_2d._keep_openfoam_time_folders:
        session.fail("2D time-folder option did not stay on")
    if not session.app.tab_3d._keep_openfoam_time_folders:
        session.fail("3D time-folder option did not stay on")
    session.note("Output options keep 2D and 3D OpenFOAM time folders")


def _wait_initialized(session: Session, flag: str, timeout: float):
    def ready():
        return (not session.busy()) and bool(getattr(session.app, flag, False))

    session.wait_until(ready, timeout, flag)


def _wait_single_run(session: Session, timeout: float, label: str):
    def ready():
        if not session.run_done or session.busy():
            return False
        if not session.last_success:
            session.fail(f"{label} solver returned failure")
        return True

    session.wait_until(ready, timeout, label)


def _run_1d(session: Session):
    from completion_1d import COMPLETION_FILENAME

    tab = session.app.tab_1d
    session.show_tab(tab)
    tab.spin_radius.setValue(0.35)
    tab.spin_cellsize.setValue(0.012)
    tab.spin_mass.setValue(0.5)
    session.set_combo(tab.cmb_right, "Terminate")
    session.note("1D free-air spherical charge configured (Terminate)")
    session.click(tab.btn_initialize)
    _wait_initialized(session, "active_case_initialized_1d", 300)
    session.note(f"1D initialized at {session.app.active_case_dir_1d}")
    session.arm_run()
    session.click(tab.btn_run)
    _wait_single_run(session, 600, "1D Terminate")
    case = session.app.active_case_dir_1d
    _assert_log_clean(session, case)
    _assert_wave_stop(session, case, COMPLETION_FILENAME)
    _use_current(session, "1d")
    _show_kb(session, session.app.tab_validation.radio_kb_sph, "Peak Pressure", "1D UFC free-air spherical Peak Pressure")
    _show_kb(session, session.app.tab_validation.radio_kb_sph, "Positive Impulse", "1D UFC free-air spherical Positive Impulse")
    _show_conwep(session, "Incident", "1D CONWEP Incident")
    _show_numerical(session, "1D Numerical")
    _run_plan(session, "1D", "1d", (0.02, 0.03), fixed_only=True)


def _remember_zoom(session: Session, state: dict):
    viewer = session.app.tab_2d.viewer
    plotter = getattr(viewer, "_plotter", None)
    if plotter is None or getattr(viewer, "_first_load", True):
        return
    if state.get("checked"):
        scale = float(plotter.camera.parallel_scale)
        if abs(scale - state["scale"]) / max(state["scale"], 1e-9) > 0.02:
            session.fail(
                f"2D zoom changed across refresh: {state['scale']} -> {scale}"
            )
        return
    camera = plotter.camera
    state["scale"] = float(camera.parallel_scale) * 0.62
    camera.parallel_scale = state["scale"]
    eye, focal, _up = plotter.camera_position
    state["eye"] = tuple(float(v) for v in eye)
    state["focal"] = tuple(float(v) for v in focal)
    state["checked"] = False
    state["armed"] = True
    try:
        viewer._refresh_axisymmetric_result()
    except Exception as exc:
        session.fail(f"2D viewer refresh failed: {exc}")
    scale_after = float(plotter.camera.parallel_scale)
    eye_after, focal_after, _up_after = plotter.camera_position
    if abs(scale_after - state["scale"]) / max(state["scale"], 1e-9) > 0.02:
        session.fail(f"2D refresh reset parallel_scale to {scale_after}")
    if abs(float(eye_after[0]) - state["eye"][0]) > 1e-4 or abs(float(focal_after[0]) - state["focal"][0]) > 1e-4:
        session.fail("2D refresh moved the camera")
    state["checked"] = True
    session.note("2D user zoom (parallel_scale) survived a time-step refresh")


def _assert_flat(session: Session):
    session.show_tab(session.app.tab_validation)
    session.pump(0.3)
    session.show_tab(session.app.tab_2d)
    session.pump(0.8)
    viewer = session.app.tab_2d.viewer
    if not viewer._camera_is_flat():
        position = viewer._plotter.camera_position
        session.fail(f"2D viewer is tilted after returning to the tab: {position}")
    if not bool(viewer._plotter.camera.parallel_projection):
        session.fail("2D viewer lost orthographic projection")
    session.note("2D viewer stayed flat orthographic after leaving and returning")


def _configure_2d(session: Session, radius, height, cell, hob, mass, write_dt):
    from axisymmetric_2d import BOUNDARY_SLIP

    tab = session.app.tab_2d
    session.show_tab(tab)
    tab.spin_radius.setValue(radius)
    tab.spin_height.setValue(height)
    tab.spin_cell.setValue(cell)
    tab.spin_hob.setValue(hob)
    tab.spin_det_height.setValue(hob)
    tab.spin_mass.setValue(mass)
    tab.spin_cores.setValue(6)
    tab.spin_write_time.setValue(write_dt)
    tab.rad_fixed_mesh.setChecked(True)
    tab.radio_stop_radius.setChecked(True)
    index = tab.cmb_bottom.findData(BOUNDARY_SLIP)
    if index < 0:
        session.fail("reflecting ground boundary is missing")
    tab.cmb_bottom.setCurrentIndex(index)
    session.pump(0.2)


def _run_2d_surface(session: Session):
    from completion_1d import COMPLETION_FILENAME_2D

    _configure_2d(session, 0.55, 0.40, 0.012, 0.0, 0.5, 0.0002)
    session.note("2D hemispherical surface burst configured (HOB 0, 6 cores, Terminate)")
    session.click(session.app.tab_2d.btn_initialize)
    _wait_initialized(session, "active_case_initialized_2d", 400)
    zoom = {"armed": False, "checked": False}
    session.arm_run()
    session.click(session.app.tab_2d.btn_exact_end)

    def ready():
        _remember_zoom(session, zoom)
        if not session.run_done or session.busy():
            return False
        if not session.last_success:
            session.fail("2D surface-burst solver returned failure")
        return True

    session.wait_until(ready, 900, "2D surface burst")
    if not zoom.get("checked"):
        session.fail("2D viewer never refreshed a time step, so zoom preservation was not observed")
    case = session.app.active_case_dir_2d
    _assert_log_clean(session, case)
    _assert_wave_stop(session, case, COMPLETION_FILENAME_2D)
    _use_current(session, "2d")
    _show_kb(
        session,
        session.app.tab_validation.radio_kb_hemi,
        "Peak Pressure",
        "2D UFC hemispherical surface burst Peak Pressure",
    )
    _show_kb(
        session,
        session.app.tab_validation.radio_kb_hemi,
        "Positive Impulse",
        "2D UFC hemispherical surface burst Positive Impulse",
    )
    _show_conwep(session, "Incident", "2D surface CONWEP Incident")
    _show_numerical(session, "2D surface Numerical")
    _assert_flat(session)
    _run_plan(session, "2D", "2d", (0.011, 0.013), fixed_only=False)


def _mach_height(table) -> str:
    return _row_value(table, "Mach stem height", 1)


def _run_2d_elevated(session: Session):
    from completion_1d import COMPLETION_FILENAME_2D

    _configure_2d(session, 2.40, 1.20, 0.010, 0.62, 0.25, 0.0002)
    session.note("2D elevated airburst configured (HOB 0.62 m, 6 cores, Terminate)")
    session.click(session.app.tab_2d.btn_initialize)
    _wait_initialized(session, "active_case_initialized_2d", 500)
    session.arm_run()
    session.click(session.app.tab_2d.btn_exact_end)
    _wait_single_run(session, 1800, "2D elevated burst")
    case = session.app.active_case_dir_2d
    _assert_log_clean(session, case)
    _assert_wave_stop(session, case, COMPLETION_FILENAME_2D)
    _use_current(session, "2d")
    tab = session.app.tab_validation
    session.set_combo(tab.combo_mode, "HOB / Single Reflection")
    tab.radio_hob_2d.setChecked(True)
    session.pump(0.4)
    session.click(tab.btn_hob_extract)

    def extracted():
        worker = tab._hob_worker
        if worker is not None and worker.isRunning():
            return False
        return bool(tab.lbl_hob_progress.text())

    session.wait_until(extracted, 900, "HOB front detection")
    if "error" in tab.lbl_hob_progress.text().lower() and "100%" not in tab.lbl_hob_progress.text():
        session.fail(f"HOB detection failed: {tab.lbl_hob_progress.text()}")
    mach_indexes = []
    for index in range(tab.combo_hob_time.count()):
        tab.combo_hob_time.setCurrentIndex(index)
        session.pump(0.25, record=False)
        height = _mach_height(tab.table)
        ufc = _row_value(tab.table, "Figure 2-13", 2)
        if _numeric(height) and _numeric(ufc):
            mach_indexes.append(index)
    if len(mach_indexes) < 3:
        session.fail(
            f"Mach stem versus UFC is numeric at {len(mach_indexes)} time steps "
            f"({tab.combo_hob_time.count()} saved). Need at least 3."
        )
    shown = mach_indexes[:4]
    ufc_hits = 0
    for index in shown:
        tab.combo_hob_time.setCurrentIndex(index)
        session.pump(0.35, record=False)
        height = _mach_height(tab.table)
        if not _numeric(height):
            session.fail(f"Mach stem height disappeared at time index {index}")
        ufc = _row_value(tab.table, "Figure 2-13", 2)
        if _numeric(ufc):
            ufc_hits += 1
        rh = _row_value(tab.table, "RH Mach", 1)
        oblique = _row_value(tab.table, "Oblique", 1)
        if not _numeric(rh):
            session.fail(f"RH Mach is empty at time index {index}: {rh!r}")
        if not oblique:
            session.fail(f"oblique-shock row is missing at time index {index}")
        session.recorder.hold(HOLD_S)
        label = tab.combo_hob_time.currentText()
        session.note(f"2D HOB Mach stem at {label}: height {height}, UFC {ufc or 'n/a'}, RH Mach {rh}")
    if ufc_hits < 2:
        session.fail("Mach stem height vs UFC was numeric at fewer than 2 of the held time steps")
    for kind, label in (
        ("Ground reflected pressure (UFC Fig 2-9)", "2D HOB ground reflected pressure Fig 2-9"),
        ("Ground reflected impulse (UFC Fig 2-10)", "2D HOB ground reflected impulse Fig 2-10"),
    ):
        session.set_combo(tab.combo_hob_kind, kind)
        session.pump(0.45)
        _require_curve(session, tab.plot_canvas, label)
        session.recorder.hold(HOLD_S)
        session.note(label)
    _show_numerical(session, "2D elevated Numerical")


def _run_3d(session: Session):
    tab = session.app.tab_3d
    session.show_tab(tab)
    tab.sx1.setValue(-0.20)
    tab.sx2.setValue(0.20)
    tab.sy1.setValue(-0.20)
    tab.sy2.setValue(0.20)
    tab.sz1.setValue(-0.20)
    tab.sz2.setValue(0.20)
    tab.scell.setValue(0.008)
    tab.c_mass.setValue(0.12)
    tab.cx.setValue(0.0)
    tab.cy.setValue(0.0)
    tab.cz.setValue(0.0)
    tab.spin_end.setValue(0.001)
    tab.spin_cores.setValue(4)
    tab.rad_fixed_mesh.setChecked(True)
    session.set_combo(tab.combo_write_control, "adjustableRunTime")
    tab.spin_write_time.setValue(5e-5)
    session.note("3D compact case configured (0.4 m domain, 0.008 m cells, 4 cores)")
    session.click(tab.btn_init)
    _wait_initialized(session, "active_case_initialized_3d", 500)
    session.arm_run()
    session.click(tab.btn_exact_end)
    _wait_single_run(session, 900, "3D compact run")
    case = session.app.active_case_dir_3d
    _assert_log_clean(session, case)
    session.note(f"3D run finished at {case}")
    _use_current(session, "3d")
    _show_kb(session, session.app.tab_validation.radio_kb_sph, "Peak Pressure", "3D UFC free-air spherical Peak Pressure")
    _show_kb(session, session.app.tab_validation.radio_kb_sph, "Positive Impulse", "3D UFC free-air spherical Positive Impulse")
    _show_conwep(session, "Incident", "3D CONWEP Incident")
    _show_conwep(session, "Reflected", "3D CONWEP Reflected")
    tab_v = session.app.tab_validation
    session.set_combo(tab_v.combo_mode, "HOB / Single Reflection")
    tab_v.radio_hob_3d.setChecked(True)
    session.pump(0.3)
    for plane in ("X-Z", "Y-Z"):
        session.set_combo(tab_v.combo_hob_plane, plane)
        session.pump(0.3)
        if tab_v.btn_hob_extract.isEnabled():
            session.click(tab_v.btn_hob_extract)

            def extracted(button=tab_v):
                worker = button._hob_worker
                if worker is not None and worker.isRunning():
                    return False
                return bool(button.lbl_hob_progress.text()) or button.combo_hob_time.count() == 0

            session.wait_until(extracted, 600, f"3D HOB {plane}")
        session.pump(0.4)
        session.recorder.hold(HOLD_S)
        session.note(f"3D HOB section {plane}")
    _show_numerical(session, "3D Numerical")
    _run_plan(session, "3D", "3d", (0.01, 0.016), fixed_only=False)


def _clear_plan_rows(session: Session):
    plan = session.app.tab_run_plan
    if not plan.plan.rows:
        return
    plan.table.selectAll()
    session.click(session.button(plan, "Remove"))


def _run_plan(session: Session, stage: str, case_attr: str, cells: tuple, fixed_only: bool):
    from run_plan import MESH_AMR, MESH_FIXED, achieved_solver_time_s

    plan = session.app.tab_run_plan
    session.show_tab(plan)
    _clear_plan_rows(session)
    session.set_combo(plan.stage, stage)
    session.click(session.button(plan, "Use current stage setup"))
    session.pump(0.4)
    if not plan.plan.base_inputs:
        session.fail(f"Run Plan did not capture the {stage} setup")
    case = getattr(session.app, f"active_case_dir_{case_attr}")
    achieved = achieved_solver_time_s(case)
    shown = float(plan.end_time.value())
    if achieved is None or achieved <= 0 or achieved > 10:
        session.fail(f"{stage} reference end time is {achieved}, not the time the run reached")
    if abs(shown - float(achieved)) > max(1e-6, abs(float(achieved)) * 0.02):
        session.fail(f"{stage} End Time spin is {shown}, achieved solver time is {achieved}")
    edited = shown * 1.05 if shown else 0.001
    plan.end_time.setValue(edited)
    session.pump(0.2, record=False)
    if abs(float(plan.plan.end_time_s) - edited) > 1e-8:
        session.fail("editing End Time did not update the plan")
    plan.end_time.setValue(shown)
    session.pump(0.2, record=False)
    session.note(f"{stage} Run Plan End Time is the achieved {shown:.6g} s and is editable")
    session.click(session.button(plan, "Add resolution"))
    session.click(session.button(plan, "Add resolution"))
    if len(plan.plan.rows) < 2:
        session.fail("Run Plan did not add two rows")
    for index, cell in enumerate(cells):
        item = plan.table.item(index, 3)
        item.setText(f"{cell}")
        session.pump(0.15, record=False)
    if not fixed_only:
        box = plan.table.cellWidget(0, 2)
        if not isinstance(box, QComboBox):
            session.fail("Run Plan mesh column has no Fixed/AMR dropdown")
        box.setCurrentText("AMR")
        session.pump(0.2, record=False)
        if plan.plan.rows[0].mesh_mode != MESH_AMR:
            session.fail("AMR dropdown did not select AMR")
        for index in range(2):
            box = plan.table.cellWidget(index, 2)
            box.setCurrentText("Fixed")
            session.pump(0.15, record=False)
        if any(row.mesh_mode != MESH_FIXED for row in plan.plan.rows[:2]):
            session.fail("Fixed dropdown did not select Fixed")
        session.note(f"{stage} Run Plan Fixed/AMR dropdown updates the row")
    for index in range(2):
        plan.table.item(index, 0).setCheckState(Qt.Checked)
    session.pump(0.2)
    row_ids = [row.row_id for row in plan.plan.rows[:2]]
    seen_running = []
    session.arm_run()
    session.click(session.button(plan, "Run selected"))

    def ready():
        statuses = tuple(plan.row_by_id(row_id).status for row_id in row_ids)
        if not seen_running or seen_running[-1] != statuses:
            seen_running.append(statuses)
            print(f"[plan {stage}] {statuses}", flush=True)
        rows = [plan.row_by_id(row_id) for row_id in row_ids]
        if any(row.status == "failed" for row in rows):
            session.fail(f"{stage} Run Plan row failed: {statuses}")
        if session.busy() or session.app._plan_queue or session.app._plan_active_row:
            return False
        return all(row.status in ("completed", "reused") for row in rows)

    session.wait_until(ready, 1800, f"{stage} Run Plan")
    rows = [plan.row_by_id(row_id) for row_id in row_ids]
    if len({row.case_dir for row in rows}) < 2:
        session.fail(f"{stage} Run Plan rows did not produce two cases")
    running_marks = [status for status in seen_running if "running" in status]
    if any(item.count("running") > 1 for item in running_marks):
        session.fail(f"{stage} Run Plan ran rows at the same time: {seen_running}")
    if not any(item[0] == "running" for item in seen_running) or not any(
        len(item) > 1 and item[1] == "running" for item in seen_running
    ):
        session.fail(f"{stage} Run Plan did not run the two rows in sequence: {seen_running}")
    for row in rows:
        _assert_log_clean(session, row.case_dir)
    if plan.gauges.rowCount() < 1:
        session.fail(f"{stage} Run Plan has no gauges to compare")
    plan.gauges.selectRow(0)
    session.set_combo(plan.metric, "Pressure history")
    plan._analysis_tabs.setCurrentIndex(0)
    session.pump(0.5)
    if plan.canvas is None:
        session.fail("Run Plan plot canvas is missing")
    _require_curve(session, plan.canvas, f"{stage} Run Plan plot")
    session.recorder.hold(HOLD_S)
    session.note(f"{stage} Run Plan comparison plot")
    session.set_combo(plan.metric, "Peak overpressure")
    plan._analysis_tabs.setCurrentIndex(1)
    session.pump(0.4)
    digits = " ".join(
        _cell(plan.results, row, column)
        for row in range(plan.results.rowCount())
        for column in range(plan.results.columnCount())
    )
    if not re.search(r"\d", digits):
        session.fail(f"{stage} Run Plan results table has no numbers")
    session.recorder.hold(HOLD_S)
    session.note(f"{stage} Run Plan results table")


def _write_report(duration: float, error: str = ""):
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    lines = [
        f"video: {VIDEO}",
        f"duration_s: {duration:.2f}",
        f"error: {error}",
        "checklist:",
        *[f"- {item}" for item in CHECKLIST],
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    _install_dialog_guards()
    stderr = sys.stderr
    sys.stderr = _Tee(stderr, STDERR_PARTS)
    app = QApplication.instance() or QApplication(sys.argv)
    from main_new import BlastFoamApp

    window = BlastFoamApp()
    window.setGeometry(40, 40, 1600, 980)
    window.show()
    recorder = Recorder(window, VIDEO)
    session = Session(window, window, recorder)
    session.hook_finish()
    error = ""
    try:
        session.pump(0.8)
        recorder.start()
        _keep_time_folders(session)
        _place_gauges(session)
        _run_1d(session)
        _run_2d_surface(session)
        _run_2d_elevated(session)
        _run_3d(session)
        problem = _stderr_problem()
        if problem:
            session.fail(problem)
        session.note("all four scenarios passed")
    except CheckFailure as exc:
        error = str(exc)
    except Exception:
        error = traceback.format_exc()
        print(error, flush=True)
    finally:
        try:
            recorder.close()
        except Exception as exc:
            error = error or f"video close failed: {exc}"
        window.close()
        app.processEvents()
    duration = recorder.duration_s
    _write_report(duration, error)
    print(f"[video] {VIDEO} duration {duration:.1f}s frames {recorder.frames}", flush=True)
    if error:
        print(f"[FAIL] {error}", flush=True)
        return 1
    print("[PASS] e2e gui video check", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
