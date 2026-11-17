"""Validation & Verification workspace. Calculation engines live in validation/."""
from __future__ import annotations

from dataclasses import replace as dc_replace
import json
import math
import os
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from matplotlib.ticker import FuncFormatter, NullFormatter
from PyQt5.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tab_1d import MplCanvas
from tab_time_history import GaugeRow, catalog_rows
from ui_metrics import (
    COMPUTATIONAL_LEFT_PANEL_MIN,
    COMPUTATIONAL_LEFT_PANEL_WIDTH,
    ERROR_STATUS_STYLE,
    INFO_STATUS_STYLE,
    SECONDARY_INFO_STYLE,
    WARNING_STYLE,
)
from validation.auto_points import (
    DEFAULT_LOGICAL_DPI_X,
    DEFAULT_PLOT_WIDTH_PX,
    SamplingPlan,
    ValidationPoint,
    cache_key,
    live_fingerprint,
    marker_stride,
    plan_1d,
    plan_2d,
    sampling_burst_1d,
    sampling_burst_2d,
    stamp_plan,
)
from validation import conwep as conwep_engine
from validation import hob as hob_engine
from validation import kb_overlay
from validation import kingery_bulmash as kb
from validation import numerical as numerical_engine
from validation import rankine_hugoniot as rh
from validation import remap as remap_engine
from validation import ufc_airblast as ufc_ab
from validation import ufc_ground
from validation import ufc_hob
from validation import ufc_waveform
from validation.history_quality import (
    DisplayedHistory,
    assess_history,
    displayed_history,
)
from validation.kb_propagation import (
    copied_1d2d_radius_m,
    copied_2d3d_radius_m,
    kb_propagation_eligible,
    physical_standoff_m,
    scaled_z_from_r,
    series_label,
)
from validation.current_run import (
    MISSING_CURRENT_RUN,
    SOURCE_CURRENT,
    SOURCE_MANUAL,
    ContextProvider,
    RunSnapshot,
    case_dir_for_dim,
    charge_center_for_dim,
    default_display_dims,
    histories_available,
    primary_case_dir,
)
from validation.session_runs import (
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_INTERRUPTED,
    STATUS_RUNNING,
    SessionRun,
    read_run_metadata,
)
from validation.map_1d import KIND_EXACT, mapped_peak_impulse, map_radius
from validation.metrics import is_finite_number, relative_error_percent
from validation.probes import (
    EXISTING_1D_GRAPH_FO,
    PROBE_FO,
    VALIDATION_FO,
    latest_probe_field_file,
    match_probe_to_point,
    merged_probe_history,
    parse_probe_history,
    peak_and_impulse,
    radial_distance,
    radii_from_locations,
    series_for_index,
    standoff_m,
)
from validation.sampling_io import (
    LEGACY_NO_VALIDATION_HISTORIES,
    PLANNED_NOT_RUN,
    THREE_D_HEMI_NA,
    load_matching_plan,
    read_sampling_plan,
)
from matplotlib.collections import PolyCollection

from validation.spatial import (
    cell_polygons_rz,
    list_saved_times,
    load_pressure_rz,
    remap_time_offset_s,
    structured_cell_edges,
)
from validation.units import fmt, pa_s_to_kpa_ms, pa_to_kpa, s_to_ms

MODE_KB = "Kingery-Bulmash"
MODE_CONWEP = "CONWEP"
MODE_HOB = "HOB / Single Reflection"
MODE_REMAP = "Remap Validation"
# Plot band can be dragged or window-shrunk down to this floor.
VALIDATION_PLOT_MIN_HEIGHT = 48
# Results table keeps the lower band (red-line split) while the plot shrinks.
VALIDATION_TABLE_MIN_HEIGHT = 96
VALIDATION_TABLE_BAND_HEIGHT = 180
VALIDATION_SUMMARY_MIN_HEIGHT = 120
VALIDATION_SUMMARY_MAX_HEIGHT = 190
MODE_NUMERICAL = "Numerical"


def _case_dimension(path: str) -> str:
    """1d, 2d, or 3d when the folder identifies itself. Empty when it does not."""
    if not path or not os.path.isdir(path):
        return ""
    meta = read_run_metadata(path)
    recorded = str(meta.get("dimension") or "").strip().lower()
    if recorded in ("1d", "2d", "3d"):
        return recorded
    if os.path.isfile(os.path.join(path, "case_2d.json")):
        return "2d"
    try:
        from result_storage import is_generated_1d_case

        if is_generated_1d_case(path):
            return "1d"
    except Exception:
        pass
    try:
        from case_topology import CaseDimension, classify_case_topology

        kind = classify_case_topology(path).dimension
        if kind == CaseDimension.GENERAL_3D:
            return "3d"
        if kind in (CaseDimension.AXISYMMETRIC_WEDGE, CaseDimension.PLANAR_2D_EMPTY):
            return "2d"
    except Exception:
        return ""
    return ""


def _plain_axis_number(value, _pos=None) -> str:
    """Tick text as a plain number, never 10^n or 1eN."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(number):
        return ""
    text = f"{number:.8g}"
    if "e" in text.lower():
        text = f"{number:.8f}".rstrip("0").rstrip(".")
    return text or "0"

ERROR_TOOLTIP = (
    "Error % = (BF - Reference) / Reference * 100. "
    "Near-zero references are reported as N/A."
)


class HobExtractWorker(QThread):
    finished_ok = pyqtSignal(object)
    finished_error = pyqtSignal(str)
    progress = pyqtSignal(int, str)

    def __init__(
        self,
        case_dir: str,
        times: Sequence[Tuple[float, str]],
        field: str,
        z_ground: float,
        *,
        plane: str = "axisymmetric",
        origin: Tuple[float, float, float] = (0.0, 0.0, 0.0),
        charge_z: Optional[float] = None,
        p_atm: float = 101325.0,
    ):
        super().__init__()
        self._case_dir = case_dir
        self._times = list(times)
        self._field = field
        self._z_ground = z_ground
        self._plane = plane
        self._origin = origin
        self._charge_z = charge_z
        self._p_atm = p_atm
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        samples = []
        total = max(len(self._times), 1)
        for index, (tval, label) in enumerate(self._times):
            if self._cancel:
                self.finished_error.emit("Cancelled.")
                return
            self.progress.emit(int(100 * index / total), f"Time {label}")
            r, z, p, err = load_pressure_rz(
                self._case_dir,
                label,
                self._field,
                plane=self._plane,
                origin=self._origin,
                p_atm=self._p_atm,
            )
            if err or r is None:
                samples.append(
                    hob_engine.TriplePointSample(time_s=float(tval), x_tp=None, z_tp=None, hm=None, reason=err)
                )
                continue
            try:
                fronts = hob_engine.extract_fronts(
                    r,
                    z,
                    p,
                    z_ground=self._z_ground,
                    charge_z=self._charge_z,
                    p_atm=self._p_atm,
                )
            except Exception as exc:
                samples.append(
                    hob_engine.TriplePointSample(
                        time_s=float(tval),
                        x_tp=None,
                        z_tp=None,
                        hm=None,
                        reason=str(exc) or hob_engine.INSUFFICIENT_HOB_SAMPLES,
                    )
                )
                continue
            tp = fronts.triple_point
            samples.append(
                hob_engine.TriplePointSample(
                    time_s=float(tval),
                    x_tp=None if tp is None else tp[0],
                    z_tp=None if tp is None else tp[1],
                    hm=fronts.mach_stem_height,
                    reason=fronts.reason,
                )
            )
        self.finished_ok.emit(samples)


def impulse_cell_text(
    comparable: bool,
    reason: str,
    formatted: str,
    *,
    truncated: Optional[bool] = None,
) -> str:
    """Show unfinished positive-phase impulse as truncated, not as a completed value."""
    if truncated is True:
        return "truncated"
    if truncated is False:
        return formatted
    text = (reason or "").lower()
    unfinished = (
        "truncated" in text
        or "positive phase is incomplete" in text
        or "still in progress" in text
        or text.startswith("interrupted")
    )
    if not comparable and unfinished:
        return "truncated"
    return formatted


def peak_cell_text(
    *,
    comparable: bool,
    observed_max: bool,
    formatted: str,
) -> str:
    """Distinguish a captured peak from the observed maximum on a truncated history."""
    if not formatted or formatted == "N/A":
        return "N/A"
    if comparable or not observed_max:
        return formatted
    return f"{formatted} (observed max)"


class TabValidation(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._context_fn: Optional[ContextProvider] = None
        self._gauges_1d: Callable = lambda: ()
        self._probes_2d: Callable = lambda: ()
        self._probes_3d: Callable = lambda: ()
        self._snapshot = RunSnapshot()
        self._run_checks: Dict[str, bool] = {}
        self._added: List[Tuple[str, int]] = []
        self._conwep_key: Optional[Tuple[str, int]] = None
        self._hob_worker: Optional[HobExtractWorker] = None
        self._hob_cache: Dict[str, object] = {}
        self._auto_key: Optional[tuple] = None
        self._auto_plans: List[SamplingPlan] = []
        self._auto_defaults_key: Optional[tuple] = None
        self._display_sync_key: Optional[tuple] = None
        self._sampling_notes: List[str] = []
        self._probe_cache: Dict[tuple, object] = {}
        self._probe_file_cache: Dict[tuple, object] = {}
        self._probe_path_cache: Dict[tuple, str] = {}
        self._case_end_cache: Dict[tuple, object] = {}
        self._remap_cache: Dict[object, object] = {}
        self._numerical_cache: Dict[str, object] = {}
        self._redraw_timer = QTimer(self)
        self._redraw_timer.setSingleShot(True)
        self._redraw_timer.setInterval(50)
        self._redraw_timer.timeout.connect(self._redraw)
        self._build_ui()

    def set_source_provider(
        self,
        *,
        context: ContextProvider,
        gauges_1d=None,
        probes_2d=None,
        probes_3d=None,
    ) -> None:
        self._context_fn = context
        if gauges_1d is not None:
            self._gauges_1d = gauges_1d
        if probes_2d is not None:
            self._probes_2d = probes_2d
        if probes_3d is not None:
            self._probes_3d = probes_3d
        self.refresh_current_run()

    def refresh_current_run(self, *, reset_manual: bool = False) -> None:
        if self._snapshot.source == SOURCE_MANUAL and not reset_manual:
            self._refresh_banner()
            self.refresh_catalog()
            return
        previous_key = self._auto_key
        if self._context_fn is None:
            self._snapshot = RunSnapshot()
        else:
            try:
                self._snapshot = self._context_fn()
            except Exception:
                self._snapshot = RunSnapshot()
        new_key = self._snapshot_cache_key()
        if new_key != previous_key:
            self._auto_key = new_key
            self._auto_plans = []
            self._auto_defaults_key = None
            self._display_sync_key = None
            self._clear_validation_caches()
        self._refresh_banner()
        self._sync_run_list()
        self._prefill_from_snapshot()
        self.refresh_catalog()
        self._schedule_redraw()

    def _build_ui(self) -> None:
        self.setMinimumSize(0, 0)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(QLabel("Mode"))
        self.combo_mode = QComboBox()
        self.combo_mode.addItems([MODE_KB, MODE_CONWEP, MODE_HOB, MODE_REMAP, MODE_NUMERICAL])
        self.combo_mode.currentTextChanged.connect(self._on_mode_changed)
        top.addWidget(self.combo_mode)
        self.lbl_source = QLabel("Current Run")
        self.lbl_source.setStyleSheet("font-weight: bold;")
        top.addWidget(self.lbl_source)
        self.btn_manual = QPushButton("Browse result…")
        self.btn_manual.clicked.connect(self._browse_manual)
        top.addWidget(self.btn_manual)
        self.btn_use_current = QPushButton("Session results")
        self.btn_use_current.clicked.connect(self._use_current)
        top.addWidget(self.btn_use_current)
        top.addStretch(1)
        root.addLayout(top)
        self.lbl_status = QLabel("")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet(INFO_STATUS_STYLE)
        root.addWidget(self.lbl_status)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_left())
        splitter.addWidget(self._build_right())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([COMPUTATIONAL_LEFT_PANEL_WIDTH, 1100])
        splitter.splitterMoved.connect(lambda *_: self._schedule_redraw())
        self._splitter = splitter
        root.addWidget(splitter, 1)
        self._on_mode_changed(MODE_KB)

    def _build_left(self) -> QWidget:
        page = QWidget()
        page.setMinimumWidth(COMPUTATIONAL_LEFT_PANEL_MIN)
        page.setMinimumHeight(0)
        page.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        controls = QWidget()
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        self.grp_sampling = QGroupBox("Sampling")
        samp = QVBoxLayout(self.grp_sampling)
        self.radio_auto_points = QRadioButton("Automatic Validation Points")
        self.radio_user_gauges = QRadioButton("User Gauges")
        self.radio_auto_points.setChecked(True)
        samp_bg = QButtonGroup(self.grp_sampling)
        samp_bg.addButton(self.radio_auto_points)
        samp_bg.addButton(self.radio_user_gauges)
        self.radio_auto_points.toggled.connect(self._on_sampling_changed)
        samp.addWidget(self.radio_auto_points)
        samp.addWidget(self.radio_user_gauges)
        samp.addWidget(QLabel("Results to display:"))
        dim_row = QHBoxLayout()
        self.chk_show_1d = QCheckBox("1D")
        self.chk_show_2d = QCheckBox("2D")
        self.chk_show_3d = QCheckBox("3D")
        self.chk_auto_1d = self.chk_show_1d
        self.chk_auto_2d = self.chk_show_2d
        for chk in (self.chk_show_1d, self.chk_show_2d, self.chk_show_3d):
            chk.toggled.connect(self._on_auto_dim_changed)
            dim_row.addWidget(chk)
        dim_row.addStretch(1)
        samp.addLayout(dim_row)
        self.list_runs = QListWidget()
        self.list_runs.setMaximumHeight(110)
        self.list_runs.itemChanged.connect(self._on_run_check)
        samp.addWidget(self.list_runs)
        self.lbl_folder_source = QLabel("")
        self.lbl_folder_source.setWordWrap(True)
        self.lbl_folder_source.hide()
        samp.addWidget(self.lbl_folder_source)
        controls_layout.addWidget(self.grp_sampling)
        self.grp_gauges = self._build_gauges()
        controls_layout.addWidget(self.grp_gauges)
        self.stack_mode = QStackedWidget()
        self.page_kb = self._build_kb_controls()
        self.page_conwep = self._build_conwep_controls()
        self.page_hob = self._build_hob_controls()
        self.page_remap = self._build_remap_controls()
        self.page_num = self._build_numerical_controls()
        for page_w in (self.page_kb, self.page_conwep, self.page_hob, self.page_remap, self.page_num):
            self.stack_mode.addWidget(page_w)
        controls_layout.addWidget(self.stack_mode, 1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setMinimumHeight(0)
        scroll.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        scroll.setWidget(controls)
        self._left_scroll = scroll
        layout.addWidget(scroll, 1)
        self.lbl_kb_info = QLabel("")
        self.lbl_kb_info.setWordWrap(True)
        self.lbl_kb_info.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.lbl_kb_info.setStyleSheet(SECONDARY_INFO_STYLE)
        self.lbl_kb_info.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        summary = QScrollArea()
        summary.setWidgetResizable(True)
        summary.setFrameShape(QScrollArea.NoFrame)
        summary.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        summary.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        summary.setMinimumHeight(VALIDATION_SUMMARY_MIN_HEIGHT)
        summary.setMaximumHeight(VALIDATION_SUMMARY_MAX_HEIGHT)
        summary.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        summary.setWidget(self.lbl_kb_info)
        self._summary_host = summary
        layout.addWidget(summary, 0)
        return page

    def _build_gauges(self) -> QGroupBox:
        box = QGroupBox("User Gauges")
        layout = QVBoxLayout(box)
        layout.addWidget(QLabel("Filter"))
        filt = QHBoxLayout()
        self.chk_3d = QCheckBox("3D")
        self.chk_2d = QCheckBox("2D")
        self.chk_1d = QCheckBox("1D")
        for chk in (self.chk_3d, self.chk_2d, self.chk_1d):
            chk.setChecked(True)
            chk.toggled.connect(self.refresh_catalog)
            filt.addWidget(chk)
        self.btn_add = QPushButton("Add")
        self.btn_clear = QPushButton("Clear")
        self.btn_add.clicked.connect(self._on_add)
        self.btn_clear.clicked.connect(self._on_clear)
        filt.addWidget(self.btn_add)
        filt.addWidget(self.btn_clear)
        layout.addLayout(filt)
        self.tbl_gauges = QTableWidget(0, 5)
        self.tbl_gauges.setHorizontalHeaderLabels(["ID", "X", "Y", "Z", "Label"])
        self.tbl_gauges.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_gauges.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_gauges.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.tbl_gauges, 1)
        return box

    def _build_kb_controls(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        grp = QGroupBox("Configuration")
        form = QVBoxLayout(grp)
        self.radio_kb_sph = QRadioButton("Free-air spherical")
        self.radio_kb_hemi = QRadioButton("Hemispherical surface burst")
        self.radio_kb_hemi.setChecked(True)
        bg = QButtonGroup(grp)
        bg.addButton(self.radio_kb_sph)
        bg.addButton(self.radio_kb_hemi)
        self.radio_kb_sph.toggled.connect(self._schedule_redraw)
        self.radio_kb_hemi.toggled.connect(self._schedule_redraw)
        form.addWidget(self.radio_kb_sph)
        form.addWidget(self.radio_kb_hemi)
        self.combo_kb_source = QComboBox()
        self.combo_kb_source.addItems(["Kingery-Bulmash / Swisdak 1994", "UFC 3-340-02"])
        self.combo_kb_source.currentTextChanged.connect(self._schedule_redraw)
        form.addWidget(QLabel("Reference"))
        form.addWidget(self.combo_kb_source)
        self.spin_kb_mass = QDoubleSpinBox()
        self.spin_kb_mass.setRange(1e-6, 1e9)
        self.spin_kb_mass.setDecimals(4)
        self.spin_kb_mass.setValue(1.0)
        self.spin_kb_mass.valueChanged.connect(self._on_kb_mass)
        mass_row = QHBoxLayout()
        mass_row.addWidget(QLabel("Charge mass W"))
        mass_row.addWidget(self.spin_kb_mass)
        form.addLayout(mass_row)
        self.lbl_kb_mass_conv = QLabel(kb.MASS_CONVENTION)
        self.lbl_kb_mass_conv.setWordWrap(True)
        form.addWidget(self.lbl_kb_mass_conv)
        layout.addWidget(grp)
        self.combo_kb_qty = QComboBox()
        self.combo_kb_qty.addItems(["Peak Pressure", "Positive Impulse"])
        self.combo_kb_qty.currentTextChanged.connect(self._schedule_redraw)
        layout.addWidget(QLabel("Quantity"))
        layout.addWidget(self.combo_kb_qty)
        x_box = QGroupBox("X Axis")
        x_l = QVBoxLayout(x_box)
        self.radio_kb_range = QRadioButton("Range [m]")
        self.radio_kb_z = QRadioButton("Scaled Distance Z")
        self.radio_kb_range.setChecked(True)
        x_bg = QButtonGroup(x_box)
        x_bg.addButton(self.radio_kb_range)
        x_bg.addButton(self.radio_kb_z)
        self.radio_kb_range.toggled.connect(self._schedule_redraw)
        self.radio_kb_z.toggled.connect(self._schedule_redraw)
        x_l.addWidget(self.radio_kb_range)
        x_l.addWidget(self.radio_kb_z)
        layout.addWidget(x_box)
        self.chk_kb_z = self.radio_kb_z
        sc_box = QGroupBox("Scale")
        sc_l = QVBoxLayout(sc_box)
        self.radio_kb_log = QRadioButton("Logarithmic")
        self.radio_kb_lin = QRadioButton("Linear")
        self.radio_kb_log.setChecked(True)
        sc_bg = QButtonGroup(sc_box)
        sc_bg.addButton(self.radio_kb_log)
        sc_bg.addButton(self.radio_kb_lin)
        self.radio_kb_log.toggled.connect(self._schedule_redraw)
        self.radio_kb_lin.toggled.connect(self._schedule_redraw)
        sc_l.addWidget(self.radio_kb_log)
        sc_l.addWidget(self.radio_kb_lin)
        layout.addWidget(sc_box)
        layout.addStretch(1)
        return w

    def _build_conwep_controls(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self.spin_cw_mass = QDoubleSpinBox()
        self.spin_cw_mass.setRange(1e-6, 1e9)
        self.spin_cw_mass.setDecimals(4)
        self.spin_cw_mass.setValue(1.0)
        self.spin_cw_mass.valueChanged.connect(self._schedule_redraw)
        self.edit_cw_type = QLineEdit("TNT")
        self.spin_cw_standoff = QDoubleSpinBox()
        self.spin_cw_standoff.setRange(1e-6, 1e6)
        self.spin_cw_standoff.setDecimals(4)
        self.spin_cw_standoff.setValue(1.0)
        self.spin_cw_standoff.valueChanged.connect(self._schedule_redraw)
        self.combo_cw_ptype = QComboBox()
        self.combo_cw_ptype.addItems(["Incident", "Reflected"])
        self.combo_cw_ptype.currentTextChanged.connect(self._schedule_redraw)
        form.addRow("Explosive Weight", self.spin_cw_mass)
        form.addRow("Explosive Type", self.edit_cw_type)
        form.addRow("Standoff Distance", self.spin_cw_standoff)
        self.lbl_cw_standoff_src = QLabel("")
        self.lbl_cw_standoff_src.setWordWrap(True)
        self.lbl_cw_standoff_src.setStyleSheet(SECONDARY_INFO_STYLE)
        form.addRow(self.lbl_cw_standoff_src)
        form.addRow("Pressure Type", self.combo_cw_ptype)
        hint = QLabel(
            "CONWEP scalars reuse Swisdak 1994 Kingery-Bulmash parameters. "
            "CONWEP waveform is N/A. An overlay labeled UFC Calc is the workbook "
            "modified Friedlander (not CONWEP)."
        )
        hint.setWordWrap(True)
        form.addRow(hint)
        return w

    def _build_hob_controls(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.addWidget(QLabel("Result Source"))
        self.radio_hob_2d = QRadioButton("2D Axisymmetric")
        self.radio_hob_3d = QRadioButton("3D Section")
        self.radio_hob_2d.setChecked(True)
        g = QButtonGroup(w)
        g.addButton(self.radio_hob_2d)
        g.addButton(self.radio_hob_3d)
        self.radio_hob_2d.toggled.connect(self._on_hob_source)
        self.radio_hob_3d.toggled.connect(self._on_hob_source)
        layout.addWidget(self.radio_hob_2d)
        layout.addWidget(self.radio_hob_3d)
        self.combo_hob_plane = QComboBox()
        self.combo_hob_plane.addItems(["X-Z", "Y-Z"])
        self.combo_hob_plane.currentTextChanged.connect(self._schedule_redraw)
        layout.addWidget(QLabel("Plane"))
        layout.addWidget(self.combo_hob_plane)
        self.combo_hob_plane.setEnabled(False)
        self.combo_hob_field = QComboBox()
        self.combo_hob_field.addItems(["Pressure", "Peak Overpressure", "Density", "Velocity", "Temperature"])
        self.combo_hob_field.currentTextChanged.connect(self._schedule_redraw)
        layout.addWidget(QLabel("Field"))
        layout.addWidget(self.combo_hob_field)
        time_row = QHBoxLayout()
        self.btn_hob_prev = QPushButton("<")
        self.btn_hob_next = QPushButton(">")
        self.combo_hob_time = QComboBox()
        self.slider_hob = QSlider(Qt.Horizontal)
        self.btn_hob_prev.clicked.connect(lambda: self._step_hob_time(-1))
        self.btn_hob_next.clicked.connect(lambda: self._step_hob_time(1))
        self.combo_hob_time.currentIndexChanged.connect(self._on_hob_time)
        self.slider_hob.valueChanged.connect(self._on_hob_slider)
        time_row.addWidget(self.btn_hob_prev)
        time_row.addWidget(self.combo_hob_time, 1)
        time_row.addWidget(self.btn_hob_next)
        layout.addWidget(QLabel("Time"))
        layout.addLayout(time_row)
        layout.addWidget(self.slider_hob)
        self.combo_hob_kind = QComboBox()
        self.combo_hob_kind.addItems(
            [
                "Triple-Point Height vs Ground Range",
                "Shock Front Position vs Time",
                "Incident-wave (UFC Fig 2-7 spherical)",
                "Ground reflected pressure (UFC Fig 2-9)",
                "Ground reflected impulse (UFC Fig 2-10)",
                "UFC pressure-time (workbook Friedlander)",
            ]
        )
        self.combo_hob_kind.currentTextChanged.connect(self._schedule_redraw)
        layout.addWidget(QLabel("Validation type"))
        layout.addWidget(self.combo_hob_kind)
        self.btn_hob_extract = QPushButton("Detect fronts / trajectory")
        self.btn_hob_extract.clicked.connect(self._run_hob_extract)
        layout.addWidget(self.btn_hob_extract)
        self.lbl_hob_progress = QLabel("")
        layout.addWidget(self.lbl_hob_progress)
        rh_box = QGroupBox("Local Rankine–Hugoniot")
        rh_form = QFormLayout(rh_box)
        self.spin_rh_p1 = QDoubleSpinBox()
        self.spin_rh_p1.setRange(1.0, 1e9)
        self.spin_rh_p1.setDecimals(1)
        self.spin_rh_p1.setValue(101325.0)
        self.spin_rh_rho = QDoubleSpinBox()
        self.spin_rh_rho.setRange(1e-6, 1e3)
        self.spin_rh_rho.setDecimals(4)
        self.spin_rh_rho.setValue(1.225)
        self.spin_rh_gamma = QDoubleSpinBox()
        self.spin_rh_gamma.setRange(1.01, 2.0)
        self.spin_rh_gamma.setDecimals(3)
        self.spin_rh_gamma.setValue(1.4)
        self.spin_rh_us = QDoubleSpinBox()
        self.spin_rh_us.setRange(1.0, 1e6)
        self.spin_rh_us.setDecimals(1)
        self.spin_rh_us.setValue(400.0)
        self.spin_rh_theta = QDoubleSpinBox()
        self.spin_rh_theta.setRange(0.0, 45.0)
        self.spin_rh_theta.setDecimals(2)
        self.spin_rh_theta.setValue(10.0)
        for spin in (self.spin_rh_p1, self.spin_rh_rho, self.spin_rh_gamma, self.spin_rh_us, self.spin_rh_theta):
            spin.valueChanged.connect(self._schedule_redraw)
        rh_form.addRow("Pre-shock p", self.spin_rh_p1)
        rh_form.addRow("Pre-shock ρ", self.spin_rh_rho)
        rh_form.addRow("γ", self.spin_rh_gamma)
        rh_form.addRow("Shock speed", self.spin_rh_us)
        rh_form.addRow("Deflection θ (regular)", self.spin_rh_theta)
        hint = QLabel("Oblique relations are disabled when a Mach stem / triple point is detected. Velocity uses the shock-normal component only.")
        hint.setWordWrap(True)
        rh_form.addRow(hint)
        layout.addWidget(rh_box)
        layout.addStretch(1)
        return w

    def _build_remap_controls(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        self.combo_remap_mode = QComboBox()
        self.combo_remap_mode.addItems(["1D → 2D", "2D → 3D"])
        self.combo_remap_mode.currentTextChanged.connect(self._schedule_redraw)
        layout.addWidget(QLabel("Remap"))
        layout.addWidget(self.combo_remap_mode)
        self.combo_remap_field = QComboBox()
        self.combo_remap_field.addItems(["Pressure", "Density", "Radial Velocity", "Temperature", "alpha.c4"])
        self.combo_remap_field.currentTextChanged.connect(self._schedule_redraw)
        layout.addWidget(QLabel("Field"))
        layout.addWidget(self.combo_remap_field)
        self.combo_remap_diff = QComboBox()
        self.combo_remap_diff.addItems(["Absolute Difference", "Relative Difference"])
        self.combo_remap_diff.currentTextChanged.connect(self._schedule_redraw)
        layout.addWidget(self.combo_remap_diff)
        self.lbl_remap_times = QLabel("Source Time: N/A\nTarget Initialization Time: N/A\nDelta t: N/A")
        self.lbl_remap_times.setWordWrap(True)
        layout.addWidget(self.lbl_remap_times)
        layout.addStretch(1)
        return w

    def _build_numerical_controls(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        num_hint = QLabel(
            "Numerical diagnostics use the current-run solver log, checkMesh log, "
            "and Output File Options. Missing items are N/A, never PASS."
        )
        num_hint.setWordWrap(True)
        layout.addWidget(num_hint)
        self.combo_num_plot = QComboBox()
        self.combo_num_plot.addItems(["Courant Number vs Time", "deltaT vs Time", "Total Cells vs Time"])
        self.combo_num_plot.currentTextChanged.connect(self._schedule_redraw)
        layout.addWidget(self.combo_num_plot)
        layout.addStretch(1)
        return w

    def _build_right(self) -> QWidget:
        page = QWidget()
        page.setMinimumHeight(0)
        page.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        plots = QWidget()
        plots.setMinimumHeight(VALIDATION_PLOT_MIN_HEIGHT)
        plots.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        plots_layout = QVBoxLayout(plots)
        plots_layout.setContentsMargins(0, 0, 0, 0)
        plots_layout.setSpacing(4)
        self.spatial_canvas = MplCanvas(
            self, width=6, height=3, dpi=100, min_height=VALIDATION_PLOT_MIN_HEIGHT
        )
        self.spatial_canvas.tight_layout_rect = (0.0, 0.0, 1.0, 1.0)
        self.plot_canvas = MplCanvas(
            self, width=6, height=4, dpi=100, min_height=VALIDATION_PLOT_MIN_HEIGHT
        )
        self.plot_canvas.tight_layout_rect = (0.08, 0.12, 0.98, 0.92)
        self.spatial_canvas.hide()
        plots_layout.addWidget(self.spatial_canvas, 1)
        plots_layout.addWidget(self.plot_canvas, 1)
        self.table = QTableWidget(0, 1)
        self.table.setToolTip(ERROR_TOOLTIP)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(VALIDATION_TABLE_MIN_HEIGHT)
        self.table.setMinimumWidth(0)
        self.table.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        splitter = QSplitter(Qt.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(6)
        splitter.addWidget(plots)
        splitter.addWidget(self.table)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([800, VALIDATION_TABLE_BAND_HEIGHT])
        self._plot_host = plots
        self._right_splitter = splitter
        layout.addWidget(splitter, 1)
        return page

    def _mode(self) -> str:
        return self.combo_mode.currentText()

    def _on_mode_changed(self, text: str) -> None:
        mapping = {
            MODE_KB: 0,
            MODE_CONWEP: 1,
            MODE_HOB: 2,
            MODE_REMAP: 3,
            MODE_NUMERICAL: 4,
        }
        self.stack_mode.setCurrentIndex(mapping.get(text, 0))
        show_sampling = text in (MODE_KB, MODE_CONWEP)
        self.grp_sampling.setVisible(show_sampling)
        gauges = show_sampling and self.radio_user_gauges.isChecked()
        self.grp_gauges.setVisible(gauges)
        self.spatial_canvas.setVisible(text == MODE_HOB)
        if text == MODE_HOB:
            self._reload_hob_times()
        self._schedule_redraw()

    def _auto_sampling(self) -> bool:
        return self.radio_auto_points.isChecked()

    def _on_auto_dim_changed(self, *_args) -> None:
        self._schedule_redraw()

    def _on_sampling_changed(self, *_args) -> None:
        show = self._mode() in (MODE_KB, MODE_CONWEP) and self.radio_user_gauges.isChecked()
        self.grp_gauges.setVisible(show)
        self._schedule_redraw()

    def _display_dims(self) -> set:
        self._sync_display_dims()
        dims = set()
        if self.chk_show_1d.isChecked():
            dims.add("1d")
        if self.chk_show_2d.isChecked():
            dims.add("2d")
        if self.chk_show_3d.isChecked():
            dims.add("3d")
        return dims

    def _sync_display_dims(self) -> None:
        key = self._snapshot_cache_key()
        if self._display_sync_key == key:
            return
        wanted = default_display_dims(self._snapshot)
        self._display_sync_key = key
        mapping = (("1d", self.chk_show_1d), ("2d", self.chk_show_2d), ("3d", self.chk_show_3d))
        for dim, chk in mapping:
            chk.blockSignals(True)
            chk.setChecked(dim in wanted)
            chk.blockSignals(False)

    def _catalog(self) -> List[GaugeRow]:
        try:
            g1 = self._gauges_1d() if callable(self._gauges_1d) else ()
            g2 = self._probes_2d() if callable(self._probes_2d) else ()
            g3 = self._probes_3d() if callable(self._probes_3d) else ()
        except Exception:
            g1, g2, g3 = (), (), ()
        return catalog_rows(g1, g2, g3)

    def _enabled_dims(self) -> set:
        dims = set()
        if self.chk_1d.isChecked():
            dims.add("1d")
        if self.chk_2d.isChecked():
            dims.add("2d")
        if self.chk_3d.isChecked():
            dims.add("3d")
        return dims

    def refresh_catalog(self) -> None:
        rows = [row for row in self._catalog() if row.dim in self._enabled_dims()]
        self.tbl_gauges.setRowCount(len(rows))
        for r, row in enumerate(rows):
            values = (row.gauge_id, f"{row.x:.6g}", f"{row.y:.6g}", f"{row.z:.6g}", row.label)
            for c, text in enumerate(values):
                item = QTableWidgetItem(text)
                if c == 0:
                    item.setData(Qt.UserRole, row.key)
                self.tbl_gauges.setItem(r, c, item)

    def _on_add(self) -> None:
        rows = self.tbl_gauges.selectionModel().selectedRows() if self.tbl_gauges.selectionModel() else []
        for model_index in rows:
            item = self.tbl_gauges.item(model_index.row(), 0)
            if item is None:
                continue
            key = item.data(Qt.UserRole)
            if key and key not in self._added:
                self._added.append(tuple(key))
            if key:
                self._conwep_key = tuple(key)
                self._prefill_conwep_standoff()
        self._schedule_redraw()

    def _on_clear(self) -> None:
        self._added.clear()
        self._conwep_key = None
        self._schedule_redraw()

    def _row_by_key(self, key: Tuple[str, int]) -> Optional[GaugeRow]:
        for row in self._catalog():
            if row.key == key:
                return row
        return None

    def _on_kb_mass(self, *_args) -> None:
        if not (is_finite_number(self._snapshot.mass_kg) and float(self._snapshot.mass_kg) > 0.0):
            self._auto_plans = []
        self._schedule_redraw()

    def _kb_use_ufc(self) -> bool:
        return str(self.combo_kb_source.currentText()).startswith("UFC")

    def _kb_burst(self) -> str:
        spherical = self.radio_kb_sph.isChecked()
        if self._kb_use_ufc():
            return ufc_ab.BURST_SPHERICAL if spherical else ufc_ab.BURST_HEMISPHERICAL
        if spherical:
            return kb.BURST_SPHERICAL
        return kb.BURST_HEMISPHERICAL

    def _prefill_from_snapshot(self) -> None:
        if self._snapshot.source == SOURCE_CURRENT and self._snapshot.session_runs:
            masses = {
                float(run.mass_kg)
                for run in self._snapshot.session_runs
                if is_finite_number(run.mass_kg) and float(run.mass_kg) > 0.0
            }
            materials = {run.material_name for run in self._snapshot.session_runs if run.material_name}
            if len(masses) == 1:
                mass = next(iter(masses))
                self.spin_kb_mass.blockSignals(True)
                self.spin_cw_mass.blockSignals(True)
                self.spin_kb_mass.setValue(mass)
                self.spin_cw_mass.setValue(mass)
                self.spin_kb_mass.blockSignals(False)
                self.spin_cw_mass.blockSignals(False)
                self.spin_kb_mass.setEnabled(False)
                self.spin_cw_mass.setEnabled(False)
            else:
                self.spin_kb_mass.setEnabled(True)
                self.spin_cw_mass.setEnabled(True)
            if len(materials) == 1:
                self.edit_cw_type.setText(next(iter(materials)))
                self.edit_cw_type.setReadOnly(True)
            else:
                self.edit_cw_type.setReadOnly(False)
            return
        mass = self._snapshot.mass_kg
        has_mass = is_finite_number(mass) and float(mass) > 0.0
        self.spin_kb_mass.setEnabled(not has_mass)
        self.spin_cw_mass.setEnabled(not has_mass)
        if has_mass:
            self.spin_kb_mass.blockSignals(True)
            self.spin_cw_mass.blockSignals(True)
            self.spin_kb_mass.setValue(float(mass))
            self.spin_cw_mass.setValue(float(mass))
            self.spin_kb_mass.blockSignals(False)
            self.spin_cw_mass.blockSignals(False)
        if self._snapshot.material_name:
            self.edit_cw_type.setText(str(self._snapshot.material_name))
            self.edit_cw_type.setReadOnly(True)
        else:
            self.edit_cw_type.setReadOnly(False)
        if is_finite_number(self._snapshot.p_atm) and float(self._snapshot.p_atm) > 0.0:
            self.spin_rh_p1.blockSignals(True)
            self.spin_rh_p1.setValue(float(self._snapshot.p_atm))
            self.spin_rh_p1.blockSignals(False)

    def _snapshot_cache_key(self) -> tuple:
        snap = self._snapshot
        return cache_key(
            case_1d=case_dir_for_dim(snap, "1d"),
            case_2d=case_dir_for_dim(snap, "2d"),
            mass_kg=snap.mass_kg,
            domain_1d=snap.domain_radius_1d,
            domain_2d=snap.domain_radius_2d,
            height_2d=snap.domain_height_2d,
            hob_m=snap.hob_m,
        ) + (
            str(case_dir_for_dim(snap, "3d") or ""),
            str(snap.live_mode or ""),
            tuple((run.run_id, run.status, run.case_dir, run.mass_kg, run.material_name) for run in snap.session_runs),
            tuple(sorted(self._run_checks.items())),
            str(snap.extra.get("manual_path") or ""),
        )

    def _logical_dpi(self) -> float:
        try:
            dpi = float(self.logicalDpiX())
        except Exception:
            dpi = DEFAULT_LOGICAL_DPI_X
        return dpi if dpi > 0.0 else DEFAULT_LOGICAL_DPI_X

    def _plot_width_px(self) -> float:
        try:
            w = float(self.plot_canvas.width())
        except Exception:
            w = 0.0
        return w if w >= 80.0 else DEFAULT_PLOT_WIDTH_PX

    def _recorded_2d_initialization(self, snap) -> str:
        """initialization_source written into the 2D case, if the case says so."""
        case = case_dir_for_dim(snap, "2d")
        if not case:
            return ""
        path = os.path.join(case, "case_2d.json")
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError, TypeError):
            return ""
        if not isinstance(data, dict):
            return ""
        return str(data.get("initialization_source") or "").strip()

    def _2d_direct_charge(self, snap) -> bool:
        """True when this 2D result is a direct charge, not a 1D remap.

        The case file wins over the current combo. A direct-charge case still
        stores the last 1D path, and that path must not exclude its gauges.
        """
        recorded = self._recorded_2d_initialization(snap)
        if recorded:
            return recorded == "Direct Charge"
        return str(getattr(snap, "initialization_source_2d", "") or "") == "Direct Charge"

    def _remap_receive_2d(self) -> Optional[float]:
        snap = self._snapshot
        if self._2d_direct_charge(snap):
            return None
        return copied_1d2d_radius_m(
            target_2d_case=case_dir_for_dim(snap, "2d"),
            source_1d_case=snap.mapping_source_2d or case_dir_for_dim(snap, "1d"),
            widget_mapped_radius=snap.mapped_radius,
        )

    def _remap_receive_3d(self) -> Optional[float]:
        snap = self._snapshot
        return copied_2d3d_radius_m(
            prepare_path=snap.prepare_3d_transfer,
            source_2d_case=case_dir_for_dim(snap, "2d") or snap.remap_3d_source,
        )

    def _live_fingerprint(self, dim: str) -> dict:
        snap = self._snapshot
        mass = snap.mass_kg if is_finite_number(snap.mass_kg) and float(snap.mass_kg) > 0.0 else float(self.spin_kb_mass.value())
        if dim == "1d":
            burst = sampling_burst_1d()
            return live_fingerprint(
                dim="1d",
                case_path=case_dir_for_dim(snap, "1d"),
                mass_kg=mass,
                domain_radius_m=snap.domain_radius_1d,
                hob_m=0.0,
                charge_center=(0.0, 0.0, 0.0),
                cell_size=snap.domain_cell_1d,
                burst_mode=burst,
                figure=ufc_ab.figure_id(burst),
            )
        burst = sampling_burst_2d(snap.hob_m)
        hob = float(snap.hob_m) if is_finite_number(snap.hob_m) else 0.0
        receive = self._remap_receive_2d()
        return live_fingerprint(
            dim="2d",
            case_path=case_dir_for_dim(snap, "2d"),
            mass_kg=mass,
            domain_radius_m=snap.domain_radius_2d,
            domain_height_m=snap.domain_height_2d,
            hob_m=hob,
            charge_center=(0.0, hob, 0.0),
            cell_size=snap.domain_cell_2d,
            burst_mode=burst,
            figure=ufc_ab.figure_id(burst),
            remap_receive_r_max=receive,
        )

    def _stored_plan_for_case(self, case: Optional[str], dim: str, expected: dict) -> Tuple[Optional[SamplingPlan], str]:
        """Reuse the on-disk plan for this completed case even if remap policy drifted.

        Probe locations are facts of the run. A newer receive-radius fingerprint must
        not invent new sample stations that the existing histories do not contain.
        """
        if not case:
            return None, ""
        loaded, mismatch = load_matching_plan(case, expected)
        if loaded is not None and loaded.dim == dim and (loaded.points or loaded.notes):
            return loaded, ""
        stored = read_sampling_plan(case)
        if stored is None or stored.dim != dim or not stored.points:
            return None, mismatch
        stored_id = str((stored.fingerprint or {}).get("case_id") or "")
        live_id = str((expected or {}).get("case_id") or "")
        if stored_id and live_id and stored_id == live_id:
            return stored, ""
        return None, mismatch

    def _tag_plan(self, plan: SamplingPlan, run: SessionRun) -> SamplingPlan:
        extra = dict(plan.extra or {})
        extra.update(
            run_id=run.run_id,
            run_label=run.label(),
            case_dir=run.case_dir,
            status=run.status,
            p_atm=run.p_atm,
            material_name=run.material_name,
            initialization_source=run.initialization_source,
            cell_size=run.cell_size,
        )
        mass = run.mass_kg if is_finite_number(run.mass_kg) and float(run.mass_kg) > 0.0 else plan.mass_kg
        return dc_replace(plan, extra=extra, mass_kg=float(mass or 0.0))

    def _plans_from_runs(self, runs: Sequence[SessionRun]) -> List[SamplingPlan]:
        plans: List[SamplingPlan] = []
        notes: List[str] = []
        dpi = self._logical_dpi()
        width = DEFAULT_PLOT_WIDTH_PX
        for run in runs:
            if run.dimension == "3d":
                notes.append(
                    f"{run.label()} is in the session. Automatic Kingery-Bulmash points "
                    "cover 1D and 2D, so this 3D result is not drawn on that curve."
                )
                continue
            if run.status == STATUS_FAILED:
                notes.append(f"{run.label()} failed. It is not shown as a completed comparison.")
            radius = run.domain_radius
            if not is_finite_number(radius) or float(radius) <= 0.0:
                notes.append(f"{run.label()} has no recorded domain radius, so it is not plotted.")
                continue
            mass = (
                float(run.mass_kg)
                if is_finite_number(run.mass_kg) and float(run.mass_kg) > 0.0
                else float(self.spin_kb_mass.value())
            )
            if run.dimension == "1d":
                expected = live_fingerprint(
                    dim="1d",
                    case_path=run.case_dir,
                    mass_kg=mass,
                    domain_radius_m=float(radius),
                    hob_m=0.0,
                    charge_center=(0.0, 0.0, 0.0),
                    cell_size=run.cell_size,
                    burst_mode=sampling_burst_1d(),
                    figure=ufc_ab.figure_id(sampling_burst_1d()),
                )
                loaded, mismatch = self._stored_plan_for_case(run.case_dir, "1d", expected)
                if loaded is not None and loaded.points:
                    plan = loaded
                else:
                    if mismatch:
                        notes.append(f"{run.label()}: {mismatch}")
                    plan = stamp_plan(
                        plan_1d(
                            mass_kg=mass,
                            domain_radius_m=float(radius),
                            cell_size=run.cell_size,
                            usable_width_px=width,
                            logical_dpi_x=dpi,
                        ),
                        case_path=run.case_dir,
                        cell_size=run.cell_size,
                        hob_m=0.0,
                    )
            else:
                hob = float(run.hob_m) if is_finite_number(run.hob_m) else 0.0
                height = float(run.domain_height) if is_finite_number(run.domain_height) else hob
                burst = sampling_burst_2d(hob)
                expected = live_fingerprint(
                    dim="2d",
                    case_path=run.case_dir,
                    mass_kg=mass,
                    domain_radius_m=float(radius),
                    domain_height_m=height,
                    hob_m=hob,
                    charge_center=run.charge_center,
                    cell_size=run.cell_size,
                    burst_mode=burst,
                    figure=ufc_ab.figure_id(burst),
                )
                loaded, mismatch = self._stored_plan_for_case(run.case_dir, "2d", expected)
                if loaded is not None and (loaded.points or loaded.notes):
                    plan = loaded
                else:
                    if mismatch:
                        notes.append(f"{run.label()}: {mismatch}")
                    plan = stamp_plan(
                        plan_2d(
                            mass_kg=mass,
                            domain_radius_m=float(radius),
                            domain_height_m=height,
                            hob_m=hob,
                            cell_size=run.cell_size,
                            usable_width_px=width,
                            logical_dpi_x=dpi,
                        ),
                        case_path=run.case_dir,
                        cell_size=run.cell_size,
                        hob_m=hob,
                        domain_height_m=height,
                    )
            plans.append(self._tag_plan(plan, run))
        self._sampling_notes = notes
        return plans

    def _collect_auto_plans(self) -> List[SamplingPlan]:
        if self._auto_plans:
            return list(self._auto_plans)
        runs = self._plot_runs()
        if runs:
            plans = self._plans_from_runs(runs)
            self._auto_plans = list(plans)
            return list(self._auto_plans)
        snap = self._snapshot
        mass = snap.mass_kg if is_finite_number(snap.mass_kg) and float(snap.mass_kg) > 0.0 else float(self.spin_kb_mass.value())
        dpi = self._logical_dpi()
        width = DEFAULT_PLOT_WIDTH_PX
        plans: List[SamplingPlan] = []
        notes: List[str] = []
        if is_finite_number(snap.domain_radius_1d) and float(snap.domain_radius_1d) > 0.0:
            case = case_dir_for_dim(snap, "1d")
            loaded, mismatch = self._stored_plan_for_case(case, "1d", self._live_fingerprint("1d")) if case else (None, "")
            if loaded is not None and loaded.dim == "1d" and loaded.points:
                plans.append(loaded)
            else:
                if mismatch:
                    notes.append(mismatch)
                generated = plan_1d(
                    mass_kg=mass,
                    domain_radius_m=float(snap.domain_radius_1d),
                    cell_size=snap.domain_cell_1d,
                    usable_width_px=width,
                    logical_dpi_x=dpi,
                )
                plans.append(
                    stamp_plan(
                        generated,
                        case_path=case,
                        cell_size=snap.domain_cell_1d,
                        hob_m=0.0,
                    )
                )
        if is_finite_number(snap.domain_radius_2d) and float(snap.domain_radius_2d) > 0.0:
            case = case_dir_for_dim(snap, "2d")
            hob = float(snap.hob_m) if is_finite_number(snap.hob_m) else 0.0
            height = float(snap.domain_height_2d) if is_finite_number(snap.domain_height_2d) else hob
            receive = self._remap_receive_2d()
            loaded, mismatch = self._stored_plan_for_case(case, "2d", self._live_fingerprint("2d")) if case else (None, "")
            if loaded is not None and loaded.dim == "2d" and (loaded.points or loaded.notes):
                plans.append(loaded)
            else:
                if mismatch:
                    notes.append(mismatch)
                generated = plan_2d(
                    mass_kg=mass,
                    domain_radius_m=float(snap.domain_radius_2d),
                    domain_height_m=height,
                    hob_m=hob,
                    cell_size=snap.domain_cell_2d,
                    usable_width_px=width,
                    logical_dpi_x=dpi,
                    remap_receive_r_max=receive,
                )
                plans.append(
                    stamp_plan(
                        generated,
                        case_path=case,
                        cell_size=snap.domain_cell_2d,
                        hob_m=hob,
                        domain_height_m=height,
                        remap_receive_r_max=receive,
                    )
                )
        self._sampling_notes = notes
        self._auto_plans = list(plans)
        return list(self._auto_plans)

    def _maybe_apply_auto_config_defaults(self, plans: Sequence[SamplingPlan]) -> None:
        """Match Configuration/Reference to the sampling-master burst once per current run.

        Elevated 2D and 1D sample the free-air spherical UFC table. Surface-burst
        2D samples Figure 2-15. Kingery-Bulmash spherical remains N/A, so UFC is
        selected when the automatic line is spherical. The user may still switch
        the overlay afterwards; that does not regenerate gauges.
        """
        if not self._auto_sampling() or not plans:
            return
        if self._auto_defaults_key == self._auto_key and self._auto_key is not None:
            return
        self._auto_defaults_key = self._auto_key
        spherical = any(
            p.dim == "1d" or p.burst_master == ufc_ab.BURST_SPHERICAL for p in plans
        )
        hemi = any(p.burst_master == ufc_ab.BURST_HEMISPHERICAL for p in plans)
        if spherical and hemi:
            return
        self.radio_kb_sph.blockSignals(True)
        self.radio_kb_hemi.blockSignals(True)
        self.combo_kb_source.blockSignals(True)
        try:
            if spherical:
                self.radio_kb_sph.setChecked(True)
                self.combo_kb_source.setCurrentText("UFC 3-340-02")
            else:
                self.radio_kb_hemi.setChecked(True)
        finally:
            self.radio_kb_sph.blockSignals(False)
            self.radio_kb_hemi.blockSignals(False)
            self.combo_kb_source.blockSignals(False)

    def _case_end_state(self, case: Optional[str], last_time: Optional[float]) -> Tuple[Optional[float], Optional[bool]]:
        if not case:
            return None, None
        stamps = []
        for name in (
            os.path.join("system", "controlDict"),
            "log.blastFoam",
            "ggui_1d_run_completion.json",
            "ggui_2d_wave_stop.json",
        ):
            path = os.path.join(case, name)
            try:
                stamps.append(os.path.getmtime(path) if os.path.isfile(path) else None)
            except OSError:
                stamps.append(None)
        key = (case, tuple(stamps))
        cached = self._case_end_cache.get(key)
        if cached is not None:
            end_time, reached = cached
        else:
            end_time = None
            reached = None
            try:
                from result_storage import control_dict_root_end_time, run_reached_configured_end

                end_time = control_dict_root_end_time(case)
                reached = run_reached_configured_end(case)
            except Exception:
                end_time = None
                reached = None
            self._case_end_cache[key] = (end_time, reached)
        # Terminate-at-radius is a successful 1D finish. Probe histories from that
        # stop are eligible for Kingery-Bulmash even though endTime was only an upper bound.
        # The probe file's last sample is not a second end-time clock.
        if reached is not True and self._radius_termination_complete(case):
            reached = True
        return end_time, reached

    def _radius_termination_complete(self, case: str) -> bool:
        try:
            from completion_1d import (
                read_2d_wave_stop,
                read_completion_record,
                wave_radius_stop_is_success,
            )
        except Exception:
            return False
        record = read_completion_record(case) or read_2d_wave_stop(case)
        return record is not None and wave_radius_stop_is_success(record)

    def _displayed_probe_series(
        self,
        times: Sequence[float],
        pvals: Sequence[float],
        impulse_vals: Optional[Sequence[float]],
        case: Optional[str],
        p_atm: Optional[float] = None,
        run_status: str = "",
    ) -> DisplayedHistory:
        last_t = times[-1] if times else None
        end_time, reached = self._case_end_state(case, last_t)
        if run_status in (STATUS_RUNNING, STATUS_INTERRUPTED, STATUS_FAILED):
            reached = False
        validity = assess_history(
            times,
            pvals,
            impulse_vals,
            p_atm=self._snapshot.p_atm if p_atm is None else p_atm,
            end_time_s=end_time,
            reached_end=reached,
        )
        vis = displayed_history(validity)
        if run_status == STATUS_RUNNING:
            return DisplayedHistory(
                observed_max_pa=vis.observed_max_pa,
                captured_peak_pa=None,
                impulse_pa_s=None,
                comparable=False,
                impulse_truncated=True,
                reason="Run is still in progress. Shown samples are partial. Impulse is truncated.",
            )
        if run_status == STATUS_FAILED:
            return DisplayedHistory(
                observed_max_pa=None,
                captured_peak_pa=None,
                impulse_pa_s=None,
                comparable=False,
                impulse_truncated=True,
                reason="Run failed. This is not a completed comparison.",
            )
        if run_status == STATUS_INTERRUPTED:
            return DisplayedHistory(
                observed_max_pa=vis.observed_max_pa,
                captured_peak_pa=vis.captured_peak_pa,
                impulse_pa_s=None,
                comparable=False,
                impulse_truncated=True,
                reason="Interrupted. Impulse is truncated.",
            )
        reason = vis.reason or validity.reason
        if validity.truncated and reason and "truncated" not in reason.lower():
            reason = f"{reason} Impulse is truncated."
        return DisplayedHistory(
            observed_max_pa=vis.observed_max_pa,
            captured_peak_pa=vis.captured_peak_pa,
            impulse_pa_s=vis.impulse_pa_s,
            comparable=vis.comparable,
            impulse_truncated=vis.impulse_truncated or bool(validity.truncated),
            reason=reason,
        )

    def _assess_probe_series(
        self,
        times: Sequence[float],
        pvals: Sequence[float],
        impulse_vals: Optional[Sequence[float]],
        case: Optional[str],
        p_atm: Optional[float] = None,
        run_status: str = "",
    ) -> Tuple[Optional[float], Optional[float], str, bool]:
        vis = self._displayed_probe_series(
            times, pvals, impulse_vals, case, p_atm=p_atm, run_status=run_status
        )
        peak = vis.captured_peak_pa if vis.comparable else None
        impulse = vis.impulse_pa_s if vis.comparable else None
        return peak, impulse, vis.reason, vis.comparable

    def _as_displayed(self, result: object) -> DisplayedHistory:
        if isinstance(result, DisplayedHistory):
            return result
        if isinstance(result, tuple) and len(result) >= 4:
            peak, impulse, reason, comparable = result[:4]
            return DisplayedHistory(
                observed_max_pa=peak,
                captured_peak_pa=peak if comparable else None,
                impulse_pa_s=impulse,
                comparable=bool(comparable),
                impulse_truncated="truncated" in str(reason or "").lower()
                or "incomplete" in str(reason or "").lower(),
                reason=str(reason or ""),
            )
        return DisplayedHistory(None, None, None, False, False, "")

    def _overlay_from_displayed(
        self,
        vis: DisplayedHistory,
        *,
        kind: str,
        probe_ok: bool,
    ) -> dict:
        captured = vis.captured_peak_pa
        observed = vis.observed_max_pa
        return {
            "bf_peak": captured if captured is not None else observed,
            "bf_impulse": vis.impulse_pa_s,
            "comparable": vis.comparable,
            "validity_reason": vis.reason,
            "kind": kind,
            "probe_ok": probe_ok,
            "observed_peak": observed,
            "peak_is_observed_max": captured is None and observed is not None,
            "impulse_truncated": vis.impulse_truncated,
        }

    def _bf_auto_peak_impulse(
        self,
        point: ValidationPoint,
        case_dir: Optional[str] = None,
        p_atm: Optional[float] = None,
        run_status: str = "",
    ) -> Tuple[Optional[float], Optional[float], str, bool]:
        case = case_dir or case_dir_for_dim(self._snapshot, point.dim)
        fo = EXISTING_1D_GRAPH_FO if point.dim == "1d" else VALIDATION_FO.get(point.dim, "")
        p_path = self._latest_probe_path(case, fo, "p") if case and fo else ""
        try:
            stamp = os.path.getmtime(p_path) if p_path and os.path.isfile(p_path) else None
        except OSError:
            stamp = None
        key = (
            self._auto_key,
            point.dim,
            getattr(point, "point_id", ""),
            float(point.range_m or 0.0),
            p_path,
            stamp,
            case,
            run_status,
        )
        hit = self._probe_cache.get(key)
        if hit is not None:
            return hit  # type: ignore[return-value]
        result = self._bf_auto_peak_impulse_compute(
            point, case_dir=case, p_atm=p_atm, run_status=run_status
        )
        self._probe_cache[key] = result
        return result

    def _bf_auto_peak_impulse_compute(
        self,
        point: ValidationPoint,
        case_dir: Optional[str] = None,
        p_atm: Optional[float] = None,
        run_status: str = "",
    ) -> DisplayedHistory:
        case = case_dir or case_dir_for_dim(self._snapshot, point.dim)
        if not case:
            return DisplayedHistory(None, None, None, False, False, PLANNED_NOT_RUN)
        if point.dim == "1d":
            fo = EXISTING_1D_GRAPH_FO
            p_path = self._latest_probe_path(case, fo, "p")
            i_path = self._latest_probe_path(case, fo, "impulse")
            if not p_path:
                return DisplayedHistory(None, None, None, False, False, LEGACY_NO_VALIDATION_HISTORIES)
            locs, times, cols = self._parse_probe_cached(p_path)
            radii = radii_from_locations(locs, dim="1d")
            mapping = map_radius(radii, point.range_m)
            if not mapping.ok:
                return DisplayedHistory(
                    None, None, None, False, False, mapping.reason or LEGACY_NO_VALIDATION_HISTORIES
                )
            impulse_cols = None
            if i_path:
                _li, _itimes, impulse_cols = self._parse_probe_cached(i_path)
            peak_raw, impl_raw, t_use, p_use = mapped_peak_impulse(
                mapping,
                times,
                cols,
                impulse_cols,
                p_atm=self._snapshot.p_atm if p_atm is None else p_atm,
            )
            impulse_series = None
            if impulse_cols is not None and mapping.index_lo is not None:
                _it0, i_lo = series_for_index(times, impulse_cols, mapping.index_lo)
                if mapping.kind == KIND_EXACT:
                    impulse_series = i_lo
                elif mapping.index_hi is not None and mapping.weight is not None:
                    _it1, i_hi = series_for_index(times, impulse_cols, int(mapping.index_hi))
                    n = min(len(i_lo), len(i_hi), len(t_use))
                    w = float(mapping.weight)
                    impulse_series = [
                        float(i_lo[i]) + w * (float(i_hi[i]) - float(i_lo[i])) for i in range(n)
                    ]
            return self._displayed_probe_series(
                t_use, p_use, impulse_series, case, p_atm=p_atm, run_status=run_status
            )
        fo = VALIDATION_FO.get(point.dim, "")
        p_path = self._latest_probe_path(case, fo, "p") if fo else ""
        i_path = self._latest_probe_path(case, fo, "impulse") if fo else ""
        if not p_path:
            return DisplayedHistory(None, None, None, False, False, LEGACY_NO_VALIDATION_HISTORIES)
        locs, times, cols = self._parse_probe_cached(p_path)
        idx, match_reason = match_probe_to_point(locs, (point.x, point.y, point.z))
        if idx is None:
            return DisplayedHistory(None, None, None, False, False, match_reason)
        _t, pvals = series_for_index(times, cols, idx)
        impulse_vals = None
        if i_path:
            _li, itimes, icols = self._parse_probe_cached(i_path)
            _it, ivals = series_for_index(itimes, icols, idx)
            impulse_vals = ivals or None
        return self._displayed_probe_series(
            _t, pvals, impulse_vals, case, p_atm=p_atm, run_status=run_status
        )

    def _prefill_conwep_standoff(self) -> None:
        if self._conwep_key is None:
            return
        row = self._row_by_key(self._conwep_key)
        if row is None:
            return
        dist = standoff_m((row.x, row.y, row.z), self._snapshot.charge_center)
        if dist > 0.0:
            self.spin_cw_standoff.blockSignals(True)
            self.spin_cw_standoff.setValue(dist)
            self.spin_cw_standoff.blockSignals(False)

    def _refresh_banner(self) -> None:
        if self._snapshot.source == SOURCE_MANUAL:
            path = str(self._snapshot.extra.get("manual_path") or primary_case_dir(self._snapshot) or "")
            name = os.path.basename(os.path.normpath(path)) or path or "folder"
            self.lbl_source.setText(f"Folder: {name}")
        else:
            count = len(self._snapshot.session_runs)
            self.lbl_source.setText("Session" if count == 0 else f"Session ({count} runs)")

    def _sync_run_list(self) -> None:
        manual = self._snapshot.source == SOURCE_MANUAL
        self.list_runs.setVisible(not manual)
        self.lbl_folder_source.setVisible(manual)
        if manual:
            self.list_runs.blockSignals(True)
            self.list_runs.clear()
            self.list_runs.blockSignals(False)
            path = str(self._snapshot.extra.get("manual_path") or primary_case_dir(self._snapshot) or "")
            self.lbl_folder_source.setText(
                "Folder source. Session runs are not mixed into this view. "
                f"Use Session results to return.\n{path}"
            )
            return
        self.list_runs.blockSignals(True)
        self.list_runs.clear()
        for run in self._snapshot.session_runs:
            item = QListWidgetItem(run.list_label())
            item.setData(Qt.UserRole, run.run_id)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            checked = self._run_checks.get(run.run_id, True)
            item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
            self.list_runs.addItem(item)
        self.list_runs.blockSignals(False)
        if not self._snapshot.session_runs:
            self.list_runs.addItem(QListWidgetItem("No session runs yet"))

    def _on_run_check(self, *_args) -> None:
        for index in range(self.list_runs.count()):
            item = self.list_runs.item(index)
            run_id = item.data(Qt.UserRole)
            if not run_id:
                continue
            self._run_checks[str(run_id)] = item.checkState() == Qt.Checked
        self._auto_plans = []
        self._display_sync_key = None
        self._schedule_redraw()

    def _plot_runs(self) -> Tuple[SessionRun, ...]:
        snap = self._snapshot
        if snap.source == SOURCE_MANUAL:
            manual = self._manual_run()
            return (manual,) if manual is not None else ()
        return tuple(
            run for run in snap.session_runs if self._run_checks.get(run.run_id, True)
        )

    def _manual_run(self) -> Optional[SessionRun]:
        snap = self._snapshot
        if snap.source != SOURCE_MANUAL:
            return None
        path = str(snap.extra.get("manual_path") or primary_case_dir(snap) or "")
        if not path or not snap.extra.get("manual_dim"):
            return None
        dim = str(snap.extra.get("manual_dim") or "")
        meta = read_run_metadata(path)
        if not dim:
            dim = str(meta.get("dimension") or "")
        if dim not in ("1d", "2d", "3d"):
            dim = "2d" if snap.case_2d else "1d" if snap.case_1d else "3d"
        mass = meta.get("mass_kg", snap.mass_kg)
        try:
            mass_val = float(mass) if mass is not None else None
        except (TypeError, ValueError):
            mass_val = None
        center = meta.get("charge_center") or snap.charge_center
        try:
            center_t = tuple(float(v) for v in center[:3])
        except (TypeError, ValueError):
            center_t = (0.0, 0.0, 0.0)
        return SessionRun(
            run_id="folder",
            sequence=int(meta.get("sequence") or 1),
            dimension=dim,
            case_dir=path,
            status=str(meta.get("status") or STATUS_COMPLETED),
            mass_kg=mass_val,
            material_name=str(meta.get("material_name") or ""),
            p_atm=float(meta.get("p_atm") or snap.p_atm or 101325.0),
            hob_m=meta.get("hob_m", snap.hob_m),
            charge_center=center_t,  # type: ignore[arg-type]
            domain_radius=meta.get("domain_radius", snap.domain_radius_2d or snap.domain_radius_1d),
            domain_height=meta.get("domain_height", snap.domain_height_2d),
            cell_size=meta.get("cell_size", snap.domain_cell_2d or snap.domain_cell_1d),
            initialization_source=str(meta.get("initialization_source") or ""),
            source_model=str(meta.get("source_model") or ""),
        )

    def _use_current(self) -> None:
        self._snapshot = RunSnapshot(source=SOURCE_CURRENT)
        if self._context_fn:
            try:
                self._snapshot = self._context_fn()
            except Exception:
                pass
        self._auto_plans = []
        self._auto_key = self._snapshot_cache_key()
        self._auto_defaults_key = None
        self._display_sync_key = None
        self._clear_validation_caches()
        self._refresh_banner()
        self._sync_run_list()
        self._prefill_from_snapshot()
        self.refresh_catalog()
        self._schedule_redraw()

    def _browse_manual(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select OpenFOAM case")
        if path:
            self.load_result_folder(path)

    def load_result_folder(self, path: str) -> None:
        if not path:
            return
        dim = _case_dimension(path)
        meta = read_run_metadata(path)
        fields = {
            "source": SOURCE_MANUAL,
            "p_atm": float(meta.get("p_atm") or self._snapshot.p_atm or 101325.0),
            "extra": {"manual_dim": dim or "", "manual_path": path},
        }
        if dim == "1d":
            fields["case_1d"] = path
            fields["last_run_1d"] = path
            fields["domain_radius_1d"] = meta.get("domain_radius")
            fields["domain_cell_1d"] = meta.get("cell_size")
        elif dim == "3d":
            fields["case_3d"] = path
            fields["last_run_3d"] = path
            fields["hob_m"] = meta.get("hob_m")
        elif dim == "2d":
            fields["case_2d"] = path
            fields["last_run_2d"] = path
            fields["domain_radius_2d"] = meta.get("domain_radius")
            fields["domain_height_2d"] = meta.get("domain_height")
            fields["domain_cell_2d"] = meta.get("cell_size")
            fields["hob_m"] = meta.get("hob_m")
        center = meta.get("charge_center")
        if center:
            try:
                fields["charge_center"] = tuple(float(v) for v in center[:3])
            except (TypeError, ValueError):
                pass
        mass = meta.get("mass_kg")
        if mass is not None:
            try:
                fields["mass_kg"] = float(mass)
            except (TypeError, ValueError):
                pass
        material = str(meta.get("material_name") or "")
        if material:
            fields["material_name"] = material
        self._snapshot = RunSnapshot(**fields)
        self._auto_plans = []
        self._auto_key = self._snapshot_cache_key()
        self._auto_defaults_key = None
        self._display_sync_key = None
        self._clear_validation_caches()
        self._refresh_banner()
        self._sync_run_list()
        self._reload_hob_times()
        if not dim:
            self._set_status(
                "This folder is not a recognized 1D, 2D, or 3D case, so it is not plotted."
            )
        self._schedule_redraw()

    def _clear_validation_caches(self) -> None:
        self._probe_cache = {}
        self._probe_file_cache = {}
        self._probe_path_cache = {}
        self._case_end_cache = {}
        self._remap_cache = {}
        self._numerical_cache = {}
        self._hob_cache = {}

    def _latest_probe_path(self, case: str, fo: str, field: str) -> str:
        """Resolve the newest probe file. A miss is not cached.

        Run refreshes Validation before postProcessing exists. Caching that
        empty path kept the tab on "histories were not generated" after the
        solver had written the files.
        """
        root = os.path.join(case or "", "postProcessing", fo or "")
        try:
            root_stamp = os.path.getmtime(root) if case and fo and os.path.isdir(root) else None
        except OSError:
            root_stamp = None
        if root_stamp is None:
            return ""
        key = (case, fo, field, root_stamp)
        hit = self._probe_path_cache.get(key)
        if hit is not None:
            return hit
        path = latest_probe_field_file(case, fo, field)
        self._probe_path_cache[key] = path
        return path

    def _parse_probe_cached(self, path: str):
        if not path:
            return [], [], []
        try:
            stamp = os.path.getmtime(path) if os.path.isfile(path) else None
        except OSError:
            stamp = None
        key = (path, stamp)
        hit = self._probe_file_cache.get(key)
        if hit is not None:
            return hit
        parent = os.path.basename(os.path.dirname(path))
        fo_name = os.path.basename(os.path.dirname(os.path.dirname(path)))
        case_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(path))))
        try:
            float(parent)
            parsed = merged_probe_history(case_dir, fo_name, os.path.basename(path))
        except ValueError:
            parsed = parse_probe_history(path)
        self._probe_file_cache[key] = parsed
        return parsed

    def _schedule_redraw(self) -> None:
        self._redraw_timer.start()

    def _set_status(self, text: str, level: str = "info") -> None:
        self.lbl_status.setText(text)
        if not text:
            self.lbl_status.setStyleSheet(INFO_STATUS_STYLE)
            return
        if level == "error":
            self.lbl_status.setStyleSheet(ERROR_STATUS_STYLE)
        elif level == "warning":
            self.lbl_status.setStyleSheet(WARNING_STYLE)
        else:
            self.lbl_status.setStyleSheet(INFO_STATUS_STYLE)

    def _reset_plot_canvas(self) -> None:
        """Drop twin axes and previous series before a mode draws its own figure."""
        fig = self.plot_canvas.figure
        for ax in list(fig.axes):
            ax.set_xscale("linear")
            ax.set_yscale("linear")
        fig.clear()
        self.plot_canvas.axes = fig.add_subplot(111)

    def _redraw(self) -> None:
        mode = self._mode()
        self._set_status("")
        self._reset_plot_canvas()
        if mode == MODE_KB:
            self._draw_kb()
        elif mode == MODE_CONWEP:
            self._draw_conwep()
        elif mode == MODE_HOB:
            self._draw_hob()
        elif mode == MODE_REMAP:
            self._draw_remap()
        else:
            self._draw_numerical()
        if mode != MODE_KB:
            self._update_persistent_summary()

    def _bf_peak_impulse(self, row: GaugeRow) -> DisplayedHistory:
        case = case_dir_for_dim(self._snapshot, row.dim)
        if not case:
            return DisplayedHistory(None, None, None, False, False, "")
        fo = PROBE_FO[row.dim]
        p_path = self._latest_probe_path(case, fo, "p")
        i_path = self._latest_probe_path(case, fo, "impulse")
        if not p_path:
            return DisplayedHistory(None, None, None, False, False, "")
        locs, times, cols = self._parse_probe_cached(p_path)
        idx = row.index
        if row.dim in ("2d", "3d"):
            matched, reason = match_probe_to_point(locs, (row.x, row.y, row.z))
            if matched is None:
                return DisplayedHistory(None, None, None, False, False, reason)
            idx = matched
        _t, pvals = series_for_index(times, cols, idx)
        impulse_vals = None
        if i_path:
            _li, itimes, icols = self._parse_probe_cached(i_path)
            _it, ivals = series_for_index(itimes, icols, idx)
            impulse_vals = ivals or None
        return self._displayed_probe_series(_t, pvals, impulse_vals, case)

    def _gui_reference_identity(self) -> Tuple[str, str, str]:
        burst = self._kb_burst()
        source = kb_overlay.SOURCE_UFC if self._kb_use_ufc() else kb_overlay.SOURCE_SWISDAK
        figure = ufc_ab.figure_id(burst) if self._kb_use_ufc() else ""
        return source, burst, figure

    def _draw_kb(self) -> None:
        ax = self.plot_canvas.axes
        ax.clear()
        if self._auto_sampling():
            self._maybe_apply_auto_config_defaults(self._collect_auto_plans())
        gui_source, gui_burst, gui_figure = self._gui_reference_identity()
        pressure_mode = self.combo_kb_qty.currentIndex() == 0
        vs_z = self.chk_kb_z.isChecked()
        overlay_samples: List[kb_overlay.OverlaySample] = []
        hist_note = ""
        display = self._display_dims()
        receive_2d = self._remap_receive_2d()
        receive_3d = self._remap_receive_3d()
        dx_2d = self._snapshot.domain_cell_2d
        mass_ref = float(self.spin_kb_mass.value())
        if self._auto_sampling():
            for plan in self._collect_auto_plans():
                if plan.dim not in display:
                    continue
                if plan.notes and not plan.points and not hist_note:
                    hist_note = plan.notes[-1]
                extra = plan.extra or {}
                run_case = str(extra.get("case_dir") or "") or case_dir_for_dim(self._snapshot, plan.dim)
                run_status = str(extra.get("status") or "")
                run_atm = extra.get("p_atm")
                point_dx = extra.get("cell_size", dx_2d)
                point_receive = receive_2d
                if plan.dim == "2d" and str(extra.get("initialization_source") or "Direct Charge") == "Direct Charge":
                    point_receive = None
                elif plan.dim == "2d" and run_case:
                    point_receive = copied_1d2d_radius_m(target_2d_case=run_case)
                mass_s = float(plan.mass_kg) if is_finite_number(plan.mass_kg) and float(plan.mass_kg) > 0.0 else mass_ref
                for point in plan.points:
                    rng = physical_standoff_m(
                        plan.dim,
                        (point.x, point.y, point.z),
                        plan.charge_center,
                    )
                    if plan.dim == "2d" and not kb_propagation_eligible(rng, point_receive, point_dx):
                        continue
                    vis = self._as_displayed(
                        self._bf_auto_peak_impulse(
                            point, case_dir=run_case or None, p_atm=run_atm, run_status=run_status
                        )
                    )
                    reason = vis.reason
                    comparable = vis.comparable
                    has_bf = bool(run_case) and histories_available(
                        dc_replace(self._snapshot, case_1d=run_case if plan.dim == "1d" else None, case_2d=run_case if plan.dim == "2d" else None, case_3d=run_case if plan.dim == "3d" else None, live_mode=plan.dim, live_case_dir=run_case),
                        plan.dim,
                    )
                    probe_ok = "match" not in (reason or "").lower() and "missing" not in (reason or "").lower()
                    if reason and ("match" in reason.lower() or "missing" in reason.lower()):
                        probe_ok = False
                    if comparable:
                        kind = "bf"
                    elif reason and not probe_ok:
                        kind = "invalid"
                    elif has_bf or case_dir_for_dim(self._snapshot, plan.dim):
                        kind = "invalid" if reason else "missing"
                    else:
                        kind = "planned"
                    if reason and not hist_note:
                        hist_note = reason
                    sample = kb_overlay.sample_from_plan_point(
                        plan,
                        point,
                        **self._overlay_from_displayed(vis, kind=kind, probe_ok=probe_ok),
                    )
                    overlay_samples.append(
                        dc_replace(
                            sample,
                            range_m=rng,
                            scaled_z=scaled_z_from_r(rng, mass_s),
                            mass_kg=mass_s,
                            run_label=str(extra.get("run_label") or ""),
                        )
                    )
            if "3d" in display:
                kept_3d = 0
                skipped_remap = 0
                for row in self._catalog():
                    if row.dim != "3d":
                        continue
                    rng = physical_standoff_m(
                        "3d",
                        (row.x, row.y, row.z),
                        charge_center_for_dim(self._snapshot, "3d"),
                    )
                    if not kb_propagation_eligible(rng, receive_3d, None):
                        skipped_remap += 1
                        continue
                    kept_3d += 1
                    vis = self._as_displayed(self._bf_peak_impulse(row))
                    has_bf = histories_available(self._snapshot, "3d")
                    kind = "bf" if vis.comparable else ("planned" if not has_bf else "invalid")
                    overlay_samples.append(
                        kb_overlay.OverlaySample(
                            point_id=row.label or row.gauge_id,
                            dim="3d",
                            mass_kg=mass_ref,
                            burst=gui_burst,
                            figure=gui_figure,
                            reference_source=gui_source,
                            range_m=rng,
                            scaled_z=scaled_z_from_r(rng, mass_ref),
                            **self._overlay_from_displayed(
                                vis,
                                kind=kind,
                                probe_ok=not vis.reason or "match" not in vis.reason.lower(),
                            ),
                        )
                    )
                if kept_3d == 0 and skipped_remap:
                    hist_note = hist_note or (
                        "Validation cannot be generated reliably: not enough physical domain "
                        "outside the remap receiving region."
                    )
        else:
            for key in self._added:
                row = self._row_by_key(key)
                if row is None or row.dim not in display:
                    continue
                rng = physical_standoff_m(
                    row.dim,
                    (row.x, row.y, row.z),
                    charge_center_for_dim(self._snapshot, row.dim),
                )
                if row.dim == "2d" and not kb_propagation_eligible(rng, receive_2d, dx_2d):
                    continue
                if row.dim == "3d" and not kb_propagation_eligible(rng, receive_3d, None):
                    continue
                vis = self._as_displayed(self._bf_peak_impulse(row))
                overlay_samples.append(
                    kb_overlay.OverlaySample(
                        point_id=row.label or row.gauge_id,
                        dim=row.dim,
                        mass_kg=mass_ref,
                        burst=gui_burst,
                        figure=gui_figure,
                        reference_source=gui_source,
                        range_m=rng,
                        scaled_z=scaled_z_from_r(rng, mass_ref),
                        **self._overlay_from_displayed(
                            vis,
                            kind="user",
                            probe_ok=not vis.reason or "match" not in vis.reason.lower(),
                        ),
                    )
                )
        groups = kb_overlay.group_samples(overlay_samples)
        ref_colors = ("#444444", "#666666", "#888888", "#555555")
        use_ufc_fallback = self._kb_use_ufc()
        engine = ufc_ab if use_ufc_fallback else kb
        qty = engine.QUANTITY_PEAK_PRESSURE if pressure_mode else engine.QUANTITY_INCIDENT_IMPULSE
        xr = []
        if groups:
            for g_i, group in enumerate(groups):
                g_engine = kb_overlay.engine_for(group.source)
                g_qty = g_engine.QUANTITY_PEAK_PRESSURE if pressure_mode else g_engine.QUANTITY_INCIDENT_IMPULSE
                xs, ys = kb_overlay.curve_for_group(group, quantity=g_qty, vs_z=vs_z)
                if xs:
                    xr = xs
                    color = ref_colors[g_i % len(ref_colors)]
                    if pressure_mode:
                        ax.plot(xs, [pa_to_kpa(v) for v in ys], color=color, label=group.label)
                    else:
                        ax.plot(xs, [pa_s_to_kpa_ms(v) for v in ys], color=color, label=group.label)
                elif not kb_overlay.is_ufc_source(group.source) and group.burst == kb.BURST_SPHERICAL:
                    self._set_status(kb.SPHERICAL_UNAVAILABLE)
        else:
            mass = float(self.spin_kb_mass.value())
            ref_label = kb_overlay.reference_label(gui_source, gui_burst, gui_figure)
            xs, ys = (engine.curve_vs_z if vs_z else engine.curve)(qty, mass_kg=mass, burst_type=gui_burst)
            if xs:
                xr = xs
                if pressure_mode:
                    ax.plot(xs, [pa_to_kpa(v) for v in ys], color="#444444", label=ref_label)
                else:
                    ax.plot(xs, [pa_s_to_kpa_ms(v) for v in ys], color="#444444", label=ref_label)
            elif not use_ufc_fallback and gui_burst == kb.BURST_SPHERICAL:
                self._set_status(kb.SPHERICAL_UNAVAILABLE)
        col_p = "UFC Peak Pressure" if (groups and all(kb_overlay.is_ufc_source(g.source) for g in groups)) or (not groups and use_ufc_fallback) else "KB Peak Pressure"
        col_i = "UFC Positive Impulse" if col_p.startswith("UFC") else "KB Positive Impulse"
        self._init_table(
            [
                "Gauge",
                "Dimension",
                "Source",
                "Range",
                "BF Peak Pressure",
                col_p,
                "Error %",
                "BF Positive Impulse",
                col_i,
                "Error %",
            ]
        )
        series = {}
        hemi_3d_note = False
        evals = [kb_overlay.evaluate_sample(sample) for sample in overlay_samples]
        samples_for_info = []
        for ev in evals:
            sample = ev.sample
            if sample.dim == "3d" and not ev.applicable:
                hemi_3d_note = True
            rng = sample.range_m
            mass_s = sample.mass_kg
            xval = sample.scaled_z if vs_z else rng
            if vs_z and sample.scaled_z is None and is_finite_number(mass_s) and mass_s > 0:
                xval = rng / (mass_s ** (1.0 / 3.0))
            plot_p = sample.bf_peak
            plot_i = sample.bf_impulse if sample.comparable else None
            y_bf = pa_to_kpa(plot_p) if pressure_mode and plot_p is not None else (
                pa_s_to_kpa_ms(plot_i) if (not pressure_mode and plot_i is not None) else None
            )
            y_ref = None
            if pressure_mode and ev.ref_peak is not None:
                y_ref = pa_to_kpa(ev.ref_peak)
            elif (not pressure_mode) and ev.ref_impulse is not None:
                y_ref = pa_s_to_kpa_ms(ev.ref_impulse)
            kind = sample.kind
            source_label = kb_overlay.reference_label(
                sample.reference_source, sample.burst, sample.figure
            )
            gauge_txt = (
                f"{sample.run_label}: {sample.point_id}" if sample.run_label else sample.point_id
            )
            samples_for_info.append((sample.point_id, sample.dim, rng, plot_p, plot_i, kind))
            if kind == "bf" and is_finite_number(xval) and y_bf is not None:
                key = sample.run_label or self._series_key(sample.dim, sample.point_id, samples_for_info)
                series.setdefault(key, ([], []))
                series[key][0].append(xval)
                series[key][1].append(y_bf)
            elif kind == "planned" and is_finite_number(xval) and y_ref is not None:
                series.setdefault(PLANNED_NOT_RUN, ([], []))
                series[PLANNED_NOT_RUN][0].append(xval)
                series[PLANNED_NOT_RUN][1].append(y_ref)
            elif kind == "user" and is_finite_number(xval) and y_bf is not None:
                series.setdefault("User Gauges", ([], []))
                series["User Gauges"][0].append(xval)
                series["User Gauges"][1].append(y_bf)
            impulse_reason = sample.validity_reason or ""
            if sample.impulse_truncated and "truncated" not in impulse_reason.lower():
                impulse_reason = f"{impulse_reason} Impulse is truncated.".strip()
            impulse_txt = impulse_cell_text(
                bool(sample.comparable),
                impulse_reason,
                fmt(None if sample.bf_impulse is None else pa_s_to_kpa_ms(sample.bf_impulse), suffix="kPa·ms"),
                truncated=sample.impulse_truncated,
            )
            peak_txt = peak_cell_text(
                comparable=bool(sample.comparable),
                observed_max=bool(sample.peak_is_observed_max),
                formatted=fmt(
                    None if sample.bf_peak is None else pa_to_kpa(sample.bf_peak),
                    suffix="kPa",
                ),
            )
            self._append_table_row(
                [
                    gauge_txt,
                    sample.dim.upper(),
                    source_label,
                    fmt(rng, suffix="m"),
                    peak_txt,
                    fmt(None if ev.ref_peak is None else pa_to_kpa(ev.ref_peak), suffix="kPa"),
                    fmt(ev.error_peak_pct),
                    impulse_txt,
                    fmt(None if ev.ref_impulse is None else pa_s_to_kpa_ms(ev.ref_impulse), suffix="kPa·ms"),
                    fmt(ev.error_impulse_pct),
                ]
            )
        colors = {
            "BF 1D": "#1f77b4",
            "BF 2D": "#d62728",
            "BF 3D": "#2ca02c",
            PLANNED_NOT_RUN: "#7f7f7f",
            "User Gauges": "#9467bd",
        }
        palette = ("#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#17becf")
        for index, (label, (xs_mark, ys_mark)) in enumerate(series.items()):
            if not xs_mark:
                continue
            stride = marker_stride(len(xs_mark), self._plot_width_px(), self._logical_dpi())
            color = colors.get(label, palette[index % len(palette)])
            face = "none" if label == PLANNED_NOT_RUN else color
            ax.scatter(
                xs_mark[::stride],
                ys_mark[::stride],
                s=18,
                zorder=3,
                facecolors=face,
                edgecolors=color,
                label=label,
            )
        self._apply_kb_axes(ax, vs_z=vs_z, log_scale=self.radio_kb_log.isChecked(), pressure_mode=pressure_mode)
        if ax.get_legend_handles_labels()[0]:
            ax.legend(loc="best")
        self.plot_canvas.draw_idle()
        ref_label = ", ".join(dict.fromkeys(g.label for g in groups)) if groups else kb_overlay.reference_label(gui_source, gui_burst, gui_figure)
        self._update_kb_info(ref_label, samples_for_info)
        mismatch_note = next((n for n in self._sampling_notes if n), "")
        if hemi_3d_note and not self.lbl_status.text():
            self._set_status(THREE_D_HEMI_NA)
        elif mismatch_note and not self.lbl_status.text():
            self._set_status(mismatch_note)
        elif hist_note and self._auto_sampling() and not self.lbl_status.text():
            self._set_status(hist_note)
        elif kb_overlay.mixed_references(groups) and not self.lbl_status.text():
            self._set_status("Multiple references shown; each series uses its own mass, burst, and figure.")
        elif not overlay_samples and not xr and not self.lbl_status.text():
            if not primary_case_dir(self._snapshot):
                self._set_status(MISSING_CURRENT_RUN)

    def _series_key(self, dim: str, name: str, samples: list) -> str:
        return series_label(dim)

    def _reference_applicable(self, dim: str, burst: str) -> bool:
        if dim != "3d":
            return True
        if burst in (kb.BURST_HEMISPHERICAL, ufc_ab.BURST_HEMISPHERICAL):
            return False
        return True

    def _apply_kb_axes(self, ax, *, vs_z: bool, log_scale: bool, pressure_mode: bool) -> None:
        ax.set_xlabel("Scaled Distance Z" if vs_z else "Range [m]")
        ax.set_ylabel("Peak Pressure [kPa]" if pressure_mode else "Positive Impulse [kPa·ms]")
        if log_scale:
            ax.set_xscale("log")
            ax.set_yscale("log")
            # Distance ticks are plain numbers (1, 10), not powers of ten.
            ax.xaxis.set_major_formatter(FuncFormatter(_plain_axis_number))
            ax.xaxis.set_minor_formatter(NullFormatter())
        else:
            ax.set_xscale("linear")
            ax.set_yscale("linear")

    def _summary_charge_mass(self, mass: Optional[float] = None) -> str:
        charge = self._snapshot.material_name or "—"
        if mass is None:
            raw = self._snapshot.mass_kg
            mass_txt = (
                f"{float(raw):.4g} kg"
                if is_finite_number(raw) and float(raw) > 0.0
                else "—"
            )
        else:
            mass_txt = f"{float(mass):.4g} kg"
        return f"Charge: {charge}\nMass: {mass_txt}"

    def _update_persistent_summary(self) -> None:
        """Bottom-left run summary, kept outside the mode stack so every mode shows it."""
        mode = self._mode()
        if mode == MODE_CONWEP:
            src = self.lbl_cw_standoff_src.text().strip()
            extra = f"\n{src}" if src else ""
            self.lbl_kb_info.setText(
                f"{self._summary_charge_mass(float(self.spin_cw_mass.value()))}\n"
                f"Standoff: {float(self.spin_cw_standoff.value()):.4g} m\n"
                f"Pressure type: {self.combo_cw_ptype.currentText()}\n"
                "Reference: CONWEP scalars (Swisdak 1994). Waveform: N/A"
                f"{extra}"
            )
            return
        if mode == MODE_HOB:
            source = "2D Axisymmetric" if self.radio_hob_2d.isChecked() else "3D Section"
            self.lbl_kb_info.setText(
                f"{self._summary_charge_mass()}\n"
                f"Source: {source}\n"
                f"Validation: {self.combo_hob_kind.currentText()}"
            )
            return
        if mode == MODE_REMAP:
            self.lbl_kb_info.setText(
                f"{self._summary_charge_mass()}\n"
                f"Remap: {self.combo_remap_mode.currentText()}\n"
                f"Field: {self.combo_remap_field.currentText()}\n"
                f"{self.lbl_remap_times.text()}"
            )
            return
        self.lbl_kb_info.setText(
            f"{self._summary_charge_mass()}\n"
            "Diagnostics: solver log, checkMesh, Output File Options\n"
            f"Plot: {self.combo_num_plot.currentText()}"
        )

    def _update_kb_info(self, ref_label: str, samples: list) -> None:
        charge = self._snapshot.material_name or "—"
        mass = float(self.spin_kb_mass.value())
        if self._auto_sampling():
            run_lines = [run.label() for run in self._plot_runs()]
            shown = self._display_dims()
            plans = [plan for plan in self._collect_auto_plans() if plan.dim in shown]
            rmin = min((p.r_min for p in plans), default=None)
            rmax = max((p.r_max for p in plans), default=None)
            n_auto = sum(len(p.points) for p in plans)
            n_3d = sum(1 for item in samples if len(item) > 1 and item[1] == "3d")
            npts = n_auto + n_3d
            range_txt = "N/A" if rmin is None or rmax is None else f"{rmin:.3g} – {rmax:.3g} m"
            n_bf = sum(1 for item in samples if item[-1] == "bf")
            n_plan = sum(1 for item in samples if item[-1] == "planned")
            identity = "\n".join(run_lines) if run_lines else f"Charge: {charge}\nMass: {mass:.4g} kg"
            self.lbl_kb_info.setText(
                f"{identity}\n"
                f"Validation range: {range_txt}\n"
                f"Reference: {ref_label}\n"
                f"Automatic points: {npts}"
                + (f"\nBF results: {n_bf}" if n_bf else "")
                + (f"\n{PLANNED_NOT_RUN}" if n_plan and not n_bf else "")
                + "".join(
                    f"\n{p.dim.upper()}: W={p.mass_kg:.4g} kg, {p.burst_master}, Fig {p.figure}"
                    for p in plans
                    if p.points or p.notes
                )
            )
        else:
            self.lbl_kb_info.setText(
                f"Charge: {charge}\nMass: {mass:.4g} kg\nUser gauges: {len(samples)}"
            )

    def _kb_legend(self, row: GaugeRow, peak: Optional[float], impulse: Optional[float]) -> str:
        ptxt = "N/A" if peak is None else f"{pa_to_kpa(peak):.3g} kPa"
        itxt = "N/A" if impulse is None else f"{pa_s_to_kpa_ms(impulse):.3g} kPa·ms"
        return f"{row.dim.upper()} - {row.label or row.gauge_id} | Pmax = {ptxt} | I = {itxt}"

    def _draw_conwep(self) -> None:
        ax = self.plot_canvas.axes
        ax.clear()
        key = self._conwep_key or (self._added[-1] if self._added else None)
        auto_point = None
        if hasattr(self, "lbl_cw_standoff_src"):
            self.lbl_cw_standoff_src.setText("")
        if self._auto_sampling() and key is None:
            for plan in self._collect_auto_plans():
                if plan.points:
                    auto_point = plan.points[0]
                    break
            if auto_point is not None:
                self.spin_cw_standoff.blockSignals(True)
                self.spin_cw_standoff.setValue(float(auto_point.range_m))
                self.spin_cw_standoff.blockSignals(False)
                self.lbl_cw_standoff_src.setText(
                    f"Standoff = automatic point {auto_point.point_id} (R_min = {auto_point.range_m:.4g} m)"
                )
        if key is None and auto_point is None:
            self._set_status("Select a gauge and click Add.")
            self._init_table(["Metric", "BF", "CONWEP", "Difference", "Error %"])
            self.plot_canvas.draw_idle()
            return
        row = self._row_by_key(key) if key is not None else None
        case = case_dir_for_dim(self._snapshot, row.dim) if row is not None else case_dir_for_dim(
            self._snapshot, auto_point.dim if auto_point else "2d"
        )
        fo = PROBE_FO[row.dim] if row is not None else VALIDATION_FO.get(auto_point.dim if auto_point else "2d", "")
        if auto_point is not None and auto_point.dim == "1d":
            fo = EXISTING_1D_GRAPH_FO
        p_path = self._latest_probe_path(case, fo, "p") if case else ""
        i_path = self._latest_probe_path(case, fo, "impulse") if case else ""
        times, pvals, ivals = [], [], []
        series_index = row.index if row is not None else (auto_point.index if auto_point else 0)
        if auto_point is not None and auto_point.dim == "1d" and p_path:
            locs, times0, cols = self._parse_probe_cached(p_path)
            radii = radii_from_locations(locs, dim="1d")
            mapping = map_radius(radii, auto_point.range_m)
            if mapping.ok:
                peak, impl, t_use, p_abs = mapped_peak_impulse(
                    mapping,
                    times0,
                    cols,
                    None,
                    p_atm=self._snapshot.p_atm,
                )
                times = t_use
                pvals = [p - self._snapshot.p_atm for p in p_abs]
                if i_path:
                    _l, it, ic = self._parse_probe_cached(i_path)
                    _peak, _impl, _tt, _ = mapped_peak_impulse(
                        mapping, it or times0, ic, ic, p_atm=self._snapshot.p_atm
                    )
                    if mapping.kind == KIND_EXACT and mapping.index_lo is not None:
                        _it, ivals = series_for_index(it, ic, mapping.index_lo)
                    elif mapping.index_lo is not None and mapping.index_hi is not None:
                        _it0, i_lo = series_for_index(it, ic, mapping.index_lo)
                        _it1, i_hi = series_for_index(it, ic, mapping.index_hi)
                        n = min(len(i_lo), len(i_hi))
                        w = float(mapping.weight or 0.0)
                        ivals = [i_lo[i] + w * (i_hi[i] - i_lo[i]) for i in range(n)]
        elif p_path:
            _l, times, cols = self._parse_probe_cached(p_path)
            times, pvals = series_for_index(times, cols, series_index)
            pvals = [p - self._snapshot.p_atm for p in pvals]
            if i_path:
                _l, it, ic = self._parse_probe_cached(i_path)
                _it, ivals = series_for_index(it, ic, series_index)
        if times and pvals:
            ax.plot([s_to_ms(t) for t in times], [pa_to_kpa(p) for p in pvals], "-", label="BF Pressure")
        right = None
        if ivals:
            right = ax.twinx()
            right.plot([s_to_ms(t) for t in times[: len(ivals)]], [pa_s_to_kpa_ms(v) for v in ivals], "-", color="#d62728", label="BF Impulse")
        ptype = conwep_engine.PRESSURE_INCIDENT if self.combo_cw_ptype.currentIndex() == 0 else conwep_engine.PRESSURE_REFLECTED
        result = conwep_engine.evaluate(
            range_m=float(self.spin_cw_standoff.value()),
            mass_kg=float(self.spin_cw_mass.value()),
            pressure_type=ptype,
            explosive_type=self.edit_cw_type.text(),
        )
        if result.pressure_history is None:
            wave = ufc_waveform.evaluate(
                range_m=float(self.spin_cw_standoff.value()),
                mass_kg=float(self.spin_cw_mass.value()),
                burst_type=ufc_ab.BURST_HEMISPHERICAL,
                family=(
                    ufc_waveform.FAMILY_INCIDENT
                    if ptype == conwep_engine.PRESSURE_INCIDENT
                    else ufc_waveform.FAMILY_REFLECTED
                ),
            )
            if wave.ok:
                ax.plot(
                    [s_to_ms(t) for t in wave.times_s],
                    [pa_to_kpa(p) for p in wave.overpressure_pa],
                    "--",
                    color="#444444",
                    label="UFC Calc P(t) (not CONWEP)",
                )
                self._set_status(
                    "CONWEP waveform: N/A. Overlay is UFC Calc modified Friedlander "
                    "from Figures 2-15 / DataHemiSpherical; decay b is derived, not CONWEP."
                )
            else:
                self._set_status(conwep_engine.WAVEFORM_UNAVAILABLE)
        ax.set_xlabel("Time [ms]")
        ax.set_ylabel("Pressure [kPa]")
        if right is not None:
            right.set_ylabel("Impulse [kPa·ms]")
        if ax.get_legend_handles_labels()[0]:
            ax.legend(loc="upper right")
        self.plot_canvas.draw_idle()
        vis = DisplayedHistory(None, None, None, False, False, "")
        if times and pvals:
            run_status = ""
            for run in getattr(self._snapshot, "session_runs", ()) or ():
                if run.case_dir == case:
                    run_status = run.status
            # pvals are already overpressure, so the atmosphere offset must not be applied again.
            vis = self._displayed_probe_series(
                times,
                pvals,
                ivals,
                case,
                p_atm=0.0,
                run_status=run_status,
            )
        bf_p = vis.captured_peak_pa if vis.captured_peak_pa is not None else vis.observed_max_pa
        bf_i = vis.impulse_pa_s
        impulse_reason = vis.reason
        impulse_comparable = vis.comparable
        self._init_table(["Metric", "BF", "CONWEP", "Difference", "Error %"])
        rows = [
            ("Peak Pressure", bf_p, result.peak_pressure.value_si, "kPa", pa_to_kpa),
            ("Positive Impulse", bf_i, result.positive_impulse.value_si, "kPa·ms", pa_s_to_kpa_ms),
            ("Arrival Time", None, result.arrival_time.value_si, "ms", s_to_ms),
            ("Positive Phase Duration", None, result.positive_duration.value_si, "ms", s_to_ms),
        ]
        for name, bf, ref, unit, conv in rows:
            bf_d = None if bf is None else conv(bf)
            ref_d = None if ref is None else conv(ref)
            comparable_metric = impulse_comparable and bf is not None
            diff = None if (not comparable_metric) or ref is None else bf_d - ref_d
            bf_txt = fmt(bf_d, suffix=unit)
            err_txt = fmt(relative_error_percent(bf, ref) if comparable_metric else None)
            if name == "Peak Pressure":
                bf_txt = peak_cell_text(
                    comparable=impulse_comparable,
                    observed_max=vis.captured_peak_pa is None and vis.observed_max_pa is not None,
                    formatted=bf_txt,
                )
                if vis.captured_peak_pa is None:
                    diff = None
                    err_txt = fmt(None)
            if name == "Positive Impulse":
                bf_txt = impulse_cell_text(
                    impulse_comparable,
                    impulse_reason,
                    bf_txt,
                    truncated=vis.impulse_truncated,
                )
                if bf_txt == "truncated":
                    diff = None
                    err_txt = fmt(None)
            self._append_table_row(
                [
                    name,
                    bf_txt,
                    fmt(ref_d, suffix=unit),
                    fmt(diff, suffix=unit),
                    err_txt,
                ]
            )

    def _focus_run(self, dimension: str) -> Optional[SessionRun]:
        matches = [run for run in self._plot_runs() if run.dimension == dimension]
        return matches[-1] if matches else None

    def _hob_case(self) -> Optional[str]:
        dimension = "2d" if self.radio_hob_2d.isChecked() else "3d"
        run = self._focus_run(dimension)
        if run is not None:
            others = [item.label() for item in self._plot_runs() if item.run_id != run.run_id]
            if others and not self.lbl_status.text():
                self._set_status(
                    f"HOB shows {run.label()}. Not on this plot: {'; '.join(others)}."
                )
            return run.case_dir
        if self.radio_hob_2d.isChecked():
            return case_dir_for_dim(self._snapshot, "2d")
        return case_dir_for_dim(self._snapshot, "3d")

    def _on_hob_source(self, *_args) -> None:
        self.combo_hob_plane.setEnabled(self.radio_hob_3d.isChecked())
        self._reload_hob_times()
        self._schedule_redraw()

    def _hob_load_kwargs(self) -> dict:
        if self.radio_hob_3d.isChecked():
            return {
                "plane": self.combo_hob_plane.currentText(),
                "origin": self._snapshot.charge_center,
            }
        return {"plane": "axisymmetric", "origin": (0.0, 0.0, 0.0)}

    def _hob_field_name(self) -> str:
        return {
            "Pressure": "p",
            "Peak Overpressure": "overpressure",
            "Density": "rho",
            "Velocity": "U",
            "Temperature": "T",
        }.get(self.combo_hob_field.currentText(), "p")

    def _hob_cache_key(self, case: str, times: Sequence) -> str:
        kwargs = self._hob_load_kwargs()
        return "|".join(
            (
                os.path.normpath(case or ""),
                self._hob_field_name(),
                str(kwargs.get("plane") or ""),
                str(kwargs.get("origin") or ""),
                hob_engine.DETECTION_VERSION,
                str(tuple(times)),
            )
        )

    def _reload_hob_times(self) -> None:
        case = self._hob_case()
        prev = str(self._hob_cache.get("case") or "")
        now = os.path.normpath(case or "")
        if prev and now and prev != now:
            self._hob_cache.pop("trajectory", None)
            self._hob_cache.pop("key", None)
            self.lbl_hob_progress.setText("")
        self._hob_cache["case"] = now
        self.combo_hob_time.blockSignals(True)
        self.slider_hob.blockSignals(True)
        self.combo_hob_time.clear()
        times = list_saved_times(case or "") if case else []
        for tval, label in times:
            self.combo_hob_time.addItem(f"{s_to_ms(tval):.4g} ms", (tval, label))
        self.slider_hob.setRange(0, max(len(times) - 1, 0))
        self.combo_hob_time.blockSignals(False)
        self.slider_hob.blockSignals(False)
        if not times and self._mode() == MODE_HOB:
            self._set_status(MISSING_CURRENT_RUN)

    def _step_hob_time(self, delta: int) -> None:
        idx = self.combo_hob_time.currentIndex() + delta
        if 0 <= idx < self.combo_hob_time.count():
            self.combo_hob_time.setCurrentIndex(idx)

    def _on_hob_time(self, index: int) -> None:
        if index >= 0:
            self.slider_hob.blockSignals(True)
            self.slider_hob.setValue(index)
            self.slider_hob.blockSignals(False)
        self._schedule_redraw()

    def _on_hob_slider(self, value: int) -> None:
        if 0 <= value < self.combo_hob_time.count():
            self.combo_hob_time.blockSignals(True)
            self.combo_hob_time.setCurrentIndex(value)
            self.combo_hob_time.blockSignals(False)
            self._schedule_redraw()

    def _run_hob_extract(self) -> None:
        case = self._hob_case()
        if not case:
            self._set_status(MISSING_CURRENT_RUN)
            return
        times = []
        for i in range(self.combo_hob_time.count()):
            times.append(self.combo_hob_time.itemData(i))
        if not times:
            self._set_status(MISSING_CURRENT_RUN)
            return
        cache_key = self._hob_cache_key(case, times)
        cached = self._hob_cache.get(cache_key)
        if cached is not None:
            self._hob_cache["key"] = cache_key
            self.lbl_hob_progress.setText("Using cached trajectory for this run and settings.")
            self._schedule_redraw()
            return
        self._hob_cache.pop("trajectory", None)
        self.lbl_hob_progress.setText("Detecting fronts…")
        if self._hob_worker is not None:
            self._hob_worker.cancel()
        z_g = 0.0
        kwargs = self._hob_load_kwargs()
        worker = HobExtractWorker(
            case,
            times,
            "p",
            z_g,
            plane=kwargs["plane"],
            origin=kwargs["origin"],
            charge_z=self._hob_height_m(),
            p_atm=float(self._snapshot.p_atm or 101325.0),
        )
        worker.progress.connect(lambda pct, msg: self.lbl_hob_progress.setText(f"{pct}% {msg}"))
        worker.finished_ok.connect(lambda samples, key=cache_key: self._hob_done(samples, key))
        worker.finished_error.connect(lambda m: self.lbl_hob_progress.setText(m))
        self._hob_worker = worker
        worker.start()

    def _hob_done(self, samples, key: str = "") -> None:
        if key:
            self._hob_cache[key] = samples
            self._hob_cache["key"] = key
        self.lbl_hob_progress.setText("Detection finished.")
        self._schedule_redraw()

    def _hob_mass_kg(self) -> Optional[float]:
        mass = float(self.spin_kb_mass.value())
        if mass > 0.0:
            return mass
        snap = self._snapshot.mass_kg
        if is_finite_number(snap) and float(snap) > 0.0:
            return float(snap)
        return None

    def _hob_height_m(self) -> Optional[float]:
        hob = self._snapshot.hob_m
        if is_finite_number(hob) and float(hob) > 0.0:
            return float(hob)
        run = self._focus_run("2d" if self.radio_hob_2d.isChecked() else "3d")
        if run is not None and is_finite_number(run.hob_m) and float(run.hob_m) > 0.0:
            return float(run.hob_m)
        cc = self._snapshot.charge_center
        if cc and is_finite_number(cc[1]) and float(cc[1]) > 0.0:
            return float(cc[1])
        return None

    def _hob_extract(self, r, z, p):
        return hob_engine.extract_fronts(
            r,
            z,
            p,
            z_ground=0.0,
            charge_z=self._hob_height_m(),
            p_atm=float(self._snapshot.p_atm or 101325.0),
        )

    def _draw_hob(self) -> None:
        sax = self.spatial_canvas.axes
        sax.clear()
        ax = self.plot_canvas.axes
        ax.clear()
        case = self._hob_case()
        data = self.combo_hob_time.currentData()
        if not case or not data:
            self._set_status(MISSING_CURRENT_RUN)
            self._init_table(["Item", "Value"])
            self.spatial_canvas.draw_idle()
            self.plot_canvas.draw_idle()
            return
        tval, label = data
        field = self._hob_field_name()
        ground_ok, ground_reason = hob_engine.ground_reflection_compatible(case)
        r, z, p, err = load_pressure_rz(
            case, label, field, p_atm=float(self._snapshot.p_atm or 101325.0), **self._hob_load_kwargs()
        )
        spatial_ok = bool(r is not None and p is not None and not err)
        offset_s = remap_time_offset_s(case)
        time_title = f"{field} @ {s_to_ms(tval):.4g} ms solver"
        if offset_s > 0.0:
            time_title += f" · physical {s_to_ms(float(tval) + offset_s):.4g} ms"
        if err:
            self._set_status(err)
        elif r is not None:
            try:
                fronts = self._hob_extract(r, z, p)
            except Exception as exc:
                fronts = hob_engine._empty_fronts(str(exc) or hob_engine.INSUFFICIENT_HOB_SAMPLES)
            if fronts.r.size == 0:
                self._set_status(fronts.reason or hob_engine.INSUFFICIENT_HOB_SAMPLES)
            else:
                plotted = False
                if fronts.structured and fronts.pressure.ndim == 2:
                    r_e, z_e = structured_cell_edges(fronts.r, fronts.z)
                    sax.pcolormesh(r_e, z_e, fronts.pressure, shading="flat")
                    plotted = True
                if not plotted:
                    p_arr = np.asarray(p, dtype=float).ravel()
                    polys = cell_polygons_rz(case, label, n_cells=int(p_arr.size))
                    verts = []
                    vals = []
                    if len(polys) == int(p_arr.size):
                        for poly, val in zip(polys, p_arr):
                            if getattr(poly, "ndim", 0) == 2 and poly.shape[0] >= 3:
                                verts.append(poly)
                                vals.append(val)
                    if verts:
                        coll = PolyCollection(
                            verts,
                            array=np.asarray(vals, dtype=float),
                            cmap="viridis",
                            edgecolors="none",
                        )
                        sax.add_collection(coll)
                        sax.set_xlim(float(np.min(r)), float(np.max(r)))
                        sax.set_ylim(float(np.min(z)), float(np.max(z)))
                        plotted = True
                if not plotted:
                    sax.tripcolor(
                        np.asarray(r).ravel(),
                        np.asarray(z).ravel(),
                        np.asarray(p).ravel(),
                        shading="flat",
                    )
                if np.isfinite(fronts.r_shock).any():
                    sax.plot(fronts.r_shock, fronts.z_shock, "w-", lw=1.2, label="Shock front")
                if fronts.triple_point and ground_ok:
                    sax.plot([fronts.triple_point[0]], [fronts.triple_point[1]], "rx", label="Triple Point")
                sax.set_xlabel("r [m]")
                sax.set_ylabel("z [m]")
                sax.set_title(time_title)
                if sax.get_legend_handles_labels()[0]:
                    sax.legend(loc="best")
            if not ground_ok:
                self._set_status(ground_reason)
            elif fronts.reason and fronts.r.size > 0:
                self._set_status(fronts.reason)
        times_now = [self.combo_hob_time.itemData(i) for i in range(self.combo_hob_time.count())]
        cache_now = self._hob_cache_key(case, times_now) if times_now else ""
        samples = self._hob_cache.get(cache_now) or []
        if self._hob_cache.get("key") != cache_now:
            samples = []
        kind = self.combo_hob_kind.currentText()
        hob_m = self._hob_height_m()
        mass_kg = self._hob_mass_kg()
        ufc_xs, ufc_ys = ufc_hob.reference_curve(hob_m=hob_m, mass_kg=mass_kg)
        if kind.startswith("Triple"):
            if not ground_ok:
                self._set_status(ground_reason)
            elif samples:
                _t, xs, hs = hob_engine.trajectory(samples)
                n_valid = len(xs)
                traj_label = "BF extracted trajectory" if n_valid > 1 else "BF extracted point"
                if not spatial_ok:
                    traj_label += " (cached; spatial field unavailable)"
                    self.lbl_hob_progress.setText(
                        "Cached trajectory is historical and is not a verified result for this time."
                    )
                if n_valid:
                    ax.plot(xs, hs, "o-" if n_valid > 1 else "o", label=traj_label)
                if ufc_xs:
                    ax.plot(ufc_xs, ufc_ys, "--", label="UFC 3-340-02 Figure 2-13")
                else:
                    ev0 = ufc_hob.lookup_mach_stem_height(1.0, hob_m=hob_m, mass_kg=mass_kg)
                    self._set_status(ev0.unavailable_reason or ufc_hob.REQUIRED_CHART)
                ax.set_xlabel("Ground Range [m]")
                ax.set_ylabel("Triple-Point Height [m]")
                if ax.get_legend_handles_labels()[0]:
                    ax.legend(loc="best")
        elif kind.startswith("Shock") and samples:
            times = [s.time_s for s in samples if s.x_tp is not None]
            xs = [s.x_tp for s in samples if s.x_tp is not None]
            ax.plot([s_to_ms(t) for t in times], xs, "o-", label="BF front position")
            ax.set_xlabel("Time [ms]")
            ax.set_ylabel("Shock Front Position [m]")
        elif kind.startswith("Incident"):
            if mass_kg:
                xr, yr = ufc_ab.curve(
                    ufc_ab.QUANTITY_PEAK_PRESSURE,
                    mass_kg=mass_kg,
                    burst_type=ufc_ab.BURST_SPHERICAL,
                )
                if xr:
                    ax.plot(xr, [pa_to_kpa(v) for v in yr], "--", label="UFC 3-340-02 Figure 2-7")
                    ax.set_xlabel("Range [m]")
                    ax.set_ylabel("Peak incident overpressure [kPa]")
                    ax.legend(loc="best")
                else:
                    self._set_status("UFC Figure 2-7: N/A for the current mass/range.")
            else:
                self._set_status("UFC Figure 2-7: N/A — charge mass is required.")
        elif "Fig 2-9" in kind or "Fig 2-10" in kind:
            figure = ufc_ground.FIGURE_PRESSURE if "2-9" in kind else ufc_ground.FIGURE_IMPULSE
            if not ground_ok:
                self._set_status(ground_reason)
            elif hob_m and mass_kg:
                gx, gy = ufc_ground.reference_curve_vs_range(figure, hob_m=hob_m, mass_kg=mass_kg)
                if gx:
                    if figure == ufc_ground.FIGURE_PRESSURE:
                        ax.plot(gx, [pa_to_kpa(v) for v in gy], "--", label="UFC 3-340-02 Figure 2-9")
                        ax.set_ylabel("Reflected pressure [kPa]")
                    else:
                        ax.plot(gx, [pa_s_to_kpa_ms(v) for v in gy], "--", label="UFC 3-340-02 Figure 2-10")
                        ax.set_ylabel("Reflected impulse [kPa·ms]")
                    ax.set_xlabel("Ground Range [m]")
                    if r is not None and p is not None:
                        try:
                            ground_fronts = self._hob_extract(r, z, p)
                        except Exception:
                            ground_fronts = hob_engine._empty_fronts(hob_engine.INSUFFICIENT_HOB_SAMPLES)
                        if ground_fronts.structured and ground_fronts.pressure.ndim == 2:
                            j = int(np.argmin(np.abs(ground_fronts.z[:, 0] - ground_fronts.z_ground)))
                            ax.plot(
                                ground_fronts.r[j, :],
                                [pa_to_kpa(v - self._snapshot.p_atm) for v in ground_fronts.pressure[j, :]],
                                "o",
                                ms=3,
                                label="BF at ground (current time)",
                            )
                    ax.legend(loc="best")
                else:
                    evg = ufc_ground.lookup(
                        figure, ground_range_m=1.0, hob_m=hob_m, mass_kg=mass_kg, observer_z_m=0.0
                    )
                    self._set_status(evg.unavailable_reason)
            else:
                self._set_status("UFC Figures 2-9/2-10: N/A — HOB and charge mass are required.")
        elif kind.startswith("UFC pressure-time"):
            samples_tp = hob_engine.trajectory(samples) if samples else ((), (), ())
            r_tp = samples_tp[1][-1] if samples_tp[1] else None
            if r_tp is None and r is not None and p is not None:
                fronts = self._hob_extract(r, z, p)
                if fronts.triple_point:
                    r_tp = fronts.triple_point[0]
            if r_tp is None or hob_m is None or mass_kg is None:
                self._set_status("UFC Calc P(t): N/A — need HOB, mass, and a ground range / triple-point range.")
            else:
                slant = float(math.hypot(float(r_tp), float(hob_m)))
                wave = ufc_waveform.evaluate(
                    range_m=slant,
                    mass_kg=mass_kg,
                    burst_type=ufc_ab.BURST_SPHERICAL,
                    family=ufc_waveform.FAMILY_INCIDENT,
                )
                if wave.ok:
                    ax.plot(
                        [s_to_ms(t) for t in wave.times_s],
                        [pa_to_kpa(p) for p in wave.overpressure_pa],
                        "--",
                        label="UFC Calc P(t) (not CONWEP)",
                    )
                    ax.set_xlabel("Time [ms]")
                    ax.set_ylabel("Incident overpressure [kPa]")
                    ax.legend(loc="best")
                else:
                    self._set_status(wave.unavailable_reason)
        self._init_table(["Item", "BF", "UFC", "Difference", "Error %"])
        tp = None
        fronts = None
        if not ground_ok:
            self._append_table_row(["Reflection setup", ground_reason, "", "", ""])
        elif err:
            self._append_table_row(["Spatial field", err, "", "", ""])
        elif r is not None and p is not None:
            try:
                fronts = self._hob_extract(r, z, p)
            except Exception as exc:
                fronts = hob_engine._empty_fronts(str(exc) or hob_engine.INSUFFICIENT_HOB_SAMPLES)
            tp = None if fronts.r.size == 0 else fronts.triple_point
            self._append_table_row(["Triple Point", "N/A" if tp is None else f"{tp[0]:.4g}, {tp[1]:.4g} m", "", "", ""])
            self._append_table_row(["Mach stem height", fmt(None if fronts.r.size == 0 else fronts.mach_stem_height, suffix="m"), "", "", ""])
            self._append_table_row(["Detection", fronts.reason or ("ok" if tp else hob_engine.NO_TRIPLE_POINT_YET), "", "", ""])
            if offset_s > 0.0:
                self._append_table_row(["Physical time", f"{s_to_ms(float(tval) + offset_s):.4g} ms", "", "", ""])
        if tp is None:
            ufc_ev = ufc_hob.UfcHobEval(
                ground_range_m=None,
                hm_m=None,
                band=None,
                provenance=ufc_hob.UFC_HOB_PROVENANCE,
                unavailable_reason="UFC 3-340-02 Figure 2-13: N/A — no identified triple-point ground range.",
            )
        else:
            ufc_ev = ufc_hob.lookup_mach_stem_height(float(tp[0]), hob_m=hob_m, mass_kg=mass_kg)
        bf_hm = None if (not ground_ok or tp is None) else (None if fronts is None else fronts.mach_stem_height)
        ht_err = None if (not ground_ok or tp is None) else relative_error_percent(bf_hm, ufc_ev.hm_m)
        self._append_table_row(
            [
                "UFC 3-340-02 Figure 2-13 HT",
                fmt(bf_hm, suffix="m"),
                fmt(ufc_ev.hm_m, suffix="m") if ufc_ev.hm_m is not None else (ufc_ev.unavailable_reason or "N/A"),
                fmt(None if bf_hm is None or ufc_ev.hm_m is None else bf_hm - ufc_ev.hm_m, suffix="m"),
                fmt(ht_err),
            ]
        )
        mach_region = tp is not None
        self.spin_rh_theta.setEnabled(not mach_region)
        shock = rh.normal_shock(
            shock_speed=float(self.spin_rh_us.value()),
            p1=float(self.spin_rh_p1.value()),
            rho1=float(self.spin_rh_rho.value()),
            gamma=float(self.spin_rh_gamma.value()),
        )
        self._append_table_row(["RH Mach (user Us)", fmt(shock.mach) if shock.mach is not None else (shock.unavailable_reason or "N/A")])
        self._append_table_row(["RH p2 (user inputs)", fmt(shock.p2, suffix="Pa")])
        self._append_table_row(["RH ρ2 (user inputs)", fmt(shock.rho2, suffix="kg/m³")])
        self._append_table_row(["RH u2n (user inputs)", fmt(shock.u2_normal, suffix="m/s")])
        if mach_region:
            self._append_table_row(["Oblique shock", "N/A — Mach-reflection region (triple point detected)"])
        else:
            obl = rh.regular_oblique_shock(
                mach1=float(shock.mach or 0.0),
                theta_deg=float(self.spin_rh_theta.value()),
                gamma=float(self.spin_rh_gamma.value()),
            )
            self._append_table_row(["Oblique β", fmt(obl.beta_deg, suffix="deg") if obl.beta_deg is not None else (obl.unavailable_reason or "N/A")])
            self._append_table_row(["Oblique p2/p1", fmt(obl.p2_over_p1)])
        self.spatial_canvas.draw_idle()
        self.plot_canvas.draw_idle()

    def _remap_field_mtime(self, case_dir: Optional[str], time_label: Optional[str], field: str) -> Optional[float]:
        if not case_dir or not time_label:
            return None
        stored = remap_engine.resolve_stored_field_name(case_dir, time_label, field)
        path = os.path.join(case_dir, time_label, stored)
        try:
            return os.path.getmtime(path) if os.path.isfile(path) else None
        except OSError:
            return None

    def _remap_field_key(self) -> str:
        return {
            "Pressure": "p",
            "Density": "rho",
            "Radial Velocity": "U",
            "Temperature": "T",
            "alpha.c4": "alpha.c4",
        }.get(self.combo_remap_field.currentText(), "p")

    def _draw_remap(self) -> None:
        ax = self.plot_canvas.axes
        ax.clear()
        if self.combo_remap_mode.currentIndex() == 0:
            if self._2d_direct_charge(self._snapshot):
                self._set_status(
                    "This 2D case is Direct Charge. There is no 1D remap to compare."
                )
                self.lbl_remap_times.setText(
                    "Source Time: N/A\nTarget Initialization Time: N/A\nDelta t: N/A"
                )
                self._init_table(["Metric", "Value"])
                self.plot_canvas.draw_idle()
                return
            target = case_dir_for_dim(self._snapshot, "2d")
            src, st, tt, msg = remap_engine.resolve_1d_to_2d(
                target_case=target or "",
                mapping_source=self._snapshot.mapping_source_2d,
                mapping_time=self._snapshot.mapping_time_2d,
            )
        else:
            target = case_dir_for_dim(self._snapshot, "3d")
            src, st, tt, msg = remap_engine.resolve_2d_to_3d(
                target_case=target or "",
                remap_source_type=self._snapshot.remap_3d_source_type,
                prepare_3d_transfer=self._snapshot.prepare_3d_transfer,
            )
        if msg:
            self._set_status(msg)
            self.lbl_remap_times.setText("Source Time: N/A\nTarget Initialization Time: N/A\nDelta t: N/A")
            self._init_table(["Metric", "Value"])
            self.plot_canvas.draw_idle()
            return
        field = self._remap_field_key()
        src_dim = "1d" if self.combo_remap_mode.currentIndex() == 0 else "2d"
        tgt_dim = "2d" if self.combo_remap_mode.currentIndex() == 0 else "3d"
        receive = self._remap_receive_2d() if self.combo_remap_mode.currentIndex() == 0 else self._remap_receive_3d()
        hob = float(self._snapshot.hob_m) if is_finite_number(self._snapshot.hob_m) else 0.0
        centre = (0.0, hob, 0.0) if src_dim == "1d" else charge_center_for_dim(self._snapshot, tgt_dim)
        dx = self._snapshot.domain_cell_2d if tgt_dim == "2d" else None
        ray = float(dx) if is_finite_number(dx) and float(dx) > 0.0 else None
        src_stamp = self._remap_field_mtime(src, st, field)
        tgt_stamp = self._remap_field_mtime(target, tt, field)
        cache_key = (src, target, st, tt, field, src_dim, tgt_dim, centre, ray, receive, src_stamp, tgt_stamp)
        cached = self._remap_cache.get(cache_key)
        if cached is not None:
            cmp, r_max, status_text, status_level = cached
        else:
            r_s, v_s, src_err = remap_engine.load_physical_radial_profile(
                src, st or "0", field, dim=src_dim, charge_centre=centre, ray_half_width=None
            )
            r_t, v_t, tgt_err = remap_engine.load_physical_radial_profile(
                target, tt or "0", field, dim=tgt_dim, charge_centre=centre, ray_half_width=ray
            )
            r_max = float(receive or self._snapshot.mapped_radius or 0.0 or (float(r_s.max()) if r_s.size else 0.0))
            if r_max <= 0 and r_s.size:
                r_max = float(r_s.max())
            st_f = None
            tt_f = None
            try:
                st_f = float(st) if st is not None else None
            except (TypeError, ValueError):
                st_f = None
            try:
                tt_f = float(tt) if tt is not None else None
            except (TypeError, ValueError):
                tt_f = None
            offset = None
            plan = read_sampling_plan(target) if target else None
            if plan and plan.remap_timing:
                raw = plan.remap_timing.get("physical_time_offset")
                if is_finite_number(raw):
                    offset = float(raw)
            if offset is None and self.combo_remap_mode.currentIndex() == 0:
                recorded = remap_engine.recorded_1d2d_source_time(target or "")
                if recorded:
                    offset = remap_engine.build_remap_timing(
                        source_time_label=recorded, target_time_label=tt
                    ).physical_time_offset
            if offset is None:
                offset = remap_engine.build_remap_timing(
                    source_time_label=st, target_time_label=tt
                ).physical_time_offset
            corr = (
                "1D spherical profile vs 2D charge-height ray; "
                "source interpolated onto target physical R from the charge centre."
                if src_dim == "1d"
                else "Source and target paired at the same physical R from the charge centre."
            )
            cmp = remap_engine.compare_profiles(
                field=field,
                source_r=r_s,
                source_v=v_s,
                target_r=r_t,
                target_v=v_t,
                r_max=r_max,
                source_time=st_f,
                target_time=tt_f,
                physical_time_offset=offset,
                correspondence=corr,
            )
            if src_err:
                status_text, status_level = src_err, "warning"
            elif tgt_err:
                status_text, status_level = tgt_err, "warning"
            elif cmp.message:
                status_text, status_level = cmp.message, "warning"
            else:
                status_text, status_level = "", "info"
            self._remap_cache[cache_key] = (cmp, r_max, status_text, status_level)
        if status_text:
            self._set_status(status_text, status_level)
        dt_txt = fmt(cmp.delta_t, suffix="s")
        warn = "" if cmp.synchronized else "  (NOT SYNCHRONIZED)"
        unit = cmp.field_unit
        unit_txt = f" {unit}" if unit else ""
        self.lbl_remap_times.setText(
            f"Source physical time: {fmt(cmp.source_physical_time, suffix='s')}\n"
            f"Target physical time: {fmt(cmp.target_physical_time, suffix='s')}\n"
            f"Physical time offset: {fmt(cmp.physical_time_offset, suffix='s')}\n"
            f"OpenFOAM source/target: {fmt(cmp.source_time, suffix='s')} / {fmt(cmp.target_time, suffix='s')}\n"
            f"Delta t: {dt_txt}{warn}\n"
            f"Physical remap radius: {fmt(r_max, suffix='m')}"
        )
        ax.plot(cmp.r, cmp.source, label="Source Remap")
        ax.plot(cmp.r, cmp.target, label="Target After Initialize")
        if self.combo_remap_diff.currentIndex() == 0:
            ax.plot(cmp.r, cmp.abs_diff, "--", label="|Target − Source|")
        else:
            rel = [v if v is not None else math.nan for v in cmp.rel_diff]
            ax.plot(cmp.r, rel, "--", label="(Target − Source) / Source")
        if r_max > 0:
            ax.axvline(r_max, color="#888888", linestyle=":", label="R_remap")
        ax.set_xlabel("Physical R from charge centre [m]")
        if self.combo_remap_diff.currentIndex() == 0:
            ax.set_ylabel(f"{field}{unit_txt}")
        else:
            ax.set_ylabel("Relative difference")
        ax.legend(loc="best")
        self.plot_canvas.draw_idle()
        self._init_table(["Metric", "Value"])
        self._append_table_row(["Physical remap radius", fmt(r_max, suffix="m")])
        self._append_table_row(["Comparison interval", f"{cmp.interval[0]:.4g} … {cmp.interval[1]:.4g} m"])
        self._append_table_row(["Paired samples", str(cmp.n_pairs)])
        self._append_table_row(["Correspondence", cmp.correspondence or "N/A"])
        self._append_table_row(["RMS |Target − Source|", fmt(cmp.rms, suffix=unit)])
        self._append_table_row(["Mean |Target − Source|", fmt(cmp.mae, suffix=unit)])
        self._append_table_row(["Maximum |Target − Source|", fmt(cmp.max_abs, suffix=unit)])
        self._append_table_row(["Maximum meaningful relative error", fmt(cmp.max_rel)])
        self._append_table_row(["Source shock-front position", fmt(cmp.shock_source, suffix="m")])
        self._append_table_row(["Target shock-front position", fmt(cmp.shock_target, suffix="m")])
        self._append_table_row(
            ["Shock-front difference", fmt(None if cmp.shock_source is None or cmp.shock_target is None else cmp.shock_target - cmp.shock_source, suffix="m")]
        )
        self._append_table_row(["Source peak on interval", fmt(cmp.peak_source, suffix=unit)])
        self._append_table_row(["Target peak on interval", fmt(cmp.peak_target, suffix=unit)])
        self._append_table_row(["Source peak R", fmt(cmp.peak_r_source, suffix="m")])
        self._append_table_row(["Target peak R", fmt(cmp.peak_r_target, suffix="m")])

    def _draw_numerical(self) -> None:
        ax = self.plot_canvas.axes
        ax.clear()
        runs = self._plot_runs()
        if runs:
            targets = [(run.label(), run.case_dir, run.dimension) for run in runs]
        else:
            case = primary_case_dir(self._snapshot)
            dim = ""
            if case:
                dim = "2d"
                if case_dir_for_dim(self._snapshot, "3d") == case:
                    dim = "3d"
                elif case_dir_for_dim(self._snapshot, "1d") == case:
                    dim = "1d"
                live = str(self._snapshot.live_mode or "").strip().lower()
                if live in ("1d", "2d", "3d"):
                    dim = live
                elif self._snapshot.live_mode:
                    dim = {"1D": "1d", "2D": "2d", "3D": "3d"}.get(self._snapshot.live_mode, dim)
            targets = [("", case or "", dim)]
        reports = []
        missing = []
        for label, case, dim in targets:
            keep = self._snapshot.keep_openfoam_2d if dim == "2d" else self._snapshot.keep_openfoam_3d
            log_path = os.path.join(case, "log.blastFoam") if case else ""
            try:
                log_mtime = os.path.getmtime(log_path) if log_path and os.path.isfile(log_path) else None
            except OSError:
                log_mtime = None
            num_key = (case, dim, keep, log_mtime, id(self._snapshot.output_options), label)
            cached = self._numerical_cache.get(num_key)
            if cached is None:
                cached = numerical_engine.build_report(
                    case or "",
                    dim=dim,
                    options=self._snapshot.output_options,
                    keep_openfoam_time_folders=keep,
                )
                self._numerical_cache[num_key] = cached
            reports.append((label, cached))
            if not case:
                missing.append(f"{label or 'Current run'} has no case.")
        report = reports[-1][1] if reports else numerical_engine.build_report("", dim="")
        if report.foam_fatal or report.fpe:
            self._set_status(
                "; ".join([n for n in report.notes if n] + [
                    "FOAM FATAL" if report.foam_fatal else "",
                    "Floating-point exception" if report.fpe else "",
                ]).strip("; "),
                "error",
            )
        elif report.notes:
            note = "; ".join(report.notes)
            level = "info" if "constant" in note.lower() and "amr" in note.lower() else "warning"
            if "cell count is constant" in note.lower():
                level = "info"
            self._set_status(note, level)
        choice = self.combo_num_plot.currentText()
        for label, item in reports:
            prefix = f"{label} " if label else ""
            if "Courant" in choice:
                if item.courant.time and item.courant.values:
                    ax.plot(
                        [s_to_ms(t) for t in item.courant.time],
                        item.courant.values,
                        label=f"{prefix}max Co".strip(),
                    )
                elif label:
                    missing.append(f"{label} has no Courant series.")
            elif "deltaT" in choice:
                if item.delta_t.time and item.delta_t.values:
                    ax.plot(
                        [s_to_ms(t) for t in item.delta_t.time],
                        item.delta_t.values,
                        label=f"{prefix}deltaT".strip(),
                    )
                elif label:
                    missing.append(f"{label} has no deltaT series.")
            elif item.cells.time and item.cells.values:
                ax.plot(
                    [s_to_ms(t) for t in item.cells.time],
                    item.cells.values,
                    label=f"{prefix}cells".strip(),
                )
            elif label:
                missing.append(f"{label} has no cell-count series.")
        if "Courant" in choice:
            if report.max_co_configured is not None:
                ax.axhline(report.max_co_configured, color="#888888", linestyle="--", label="maxCo")
            ax.set_ylabel("Courant Number")
        elif "deltaT" in choice:
            ax.set_ylabel("deltaT [s]")
        else:
            ax.set_ylabel("Total Cells")
        if missing and not self.lbl_status.text():
            self._set_status(" ".join(missing))
        ax.set_xlabel("Time [ms]")
        if ax.get_legend_handles_labels()[0]:
            ax.legend(loc="best")
        self.plot_canvas.draw_idle()
        self._init_table(["Item", "Value"])
        def yn(v):
            if v is None:
                return "N/A"
            return "yes" if v else "no"
        rows = [
            ("Dimension", report.dimension or "N/A"),
            ("Solver", report.solver),
            ("Run status", report.run_status),
            ("Simulated start", fmt(report.start_time, suffix="s")),
            ("Simulated end", fmt(report.end_time, suffix="s")),
            ("Time steps", fmt(None if report.n_steps is None else float(report.n_steps))),
            ("CPU time", fmt(report.cpu_time_s, suffix="s")),
            ("Wall time", fmt(report.wall_time_s, suffix="s")),
            ("Cores", fmt(None if report.n_cores is None else float(report.n_cores))),
            ("Configured maxCo", fmt(report.max_co_configured)),
            ("Refine events", str(report.refine_events)),
            ("Unrefine events", str(report.unrefine_events)),
            ("checkMesh OK", "N/A" if report.checkmesh_ok is None else ("yes" if report.checkmesh_ok else "no")),
            ("Cell count", fmt(None if report.n_cells is None else float(report.n_cells))),
            ("Max non-orthogonality", fmt(report.max_nonortho)),
            ("Max skewness", fmt(report.max_skewness)),
            ("FOAM FATAL", yn(report.foam_fatal)),
            ("FOAM ERROR", yn(report.foam_error)),
            ("Floating point exception", yn(report.fpe)),
            ("Solver completion", "N/A" if report.completed is None else ("yes" if report.completed else "no")),
            ("Reconstruction", "N/A" if report.reconstruct_ok is None else ("yes" if report.reconstruct_ok else "no")),
        ]
        for a, b in rows:
            self._append_table_row([a, b])
        for name, status in report.completeness:
            self._append_table_row([name, status])

    def _init_table(self, headers: Sequence[str]) -> None:
        self.table.clear()
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(list(headers))
        self.table.setRowCount(0)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setStretchLastSection(True)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)

    def _append_table_row(self, values: Sequence[str]) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        for c, text in enumerate(values):
            self.table.setItem(r, c, QTableWidgetItem(str(text)))
