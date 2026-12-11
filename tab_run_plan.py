"""Run Plan tab: one physical problem, several meshes, one comparison."""
from __future__ import annotations

import os
from typing import Callable, List, Optional

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from run_plan import (
    HISTORY_METRICS,
    MESH_AMR,
    MESH_FIXED,
    METRIC_ARRIVAL,
    METRIC_IMPULSE,
    METRIC_IMPULSE_HISTORY,
    METRIC_PEAK,
    METRIC_PRESSURE,
    RESULT_STATUSES,
    STATUS_PENDING,
    STATUS_REUSED,
    STATUS_STALE,
    PlanGauge,
    PlanRow,
    RunPlan,
    absolute_difference,
    case_identity,
    comparison_kind,
    display_number,
    gauge_distance,
    line_key,
    metric_for_gauge,
    new_row_id,
    note_settings_edit,
    percent_text,
    planned_min_cell_m,
    result_column_headers,
    result_is_current,
    sampling_line,
    tolerance_outcome,
    write_case_identity,
)

try:
    from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
    from matplotlib.figure import Figure
except Exception:  # pragma: no cover - the plot is optional only if matplotlib is missing
    FigureCanvasQTAgg = None
    Figure = None

METRIC_LABELS = (
    ("Pressure history", METRIC_PRESSURE),
    ("Cumulative impulse history", METRIC_IMPULSE_HISTORY),
    ("Peak overpressure", METRIC_PEAK),
    ("Positive-phase impulse", METRIC_IMPULSE),
    ("Arrival time", METRIC_ARRIVAL),
)
_COLUMNS = (
    "Use",
    "Name",
    "Mesh",
    "Base cell [m]",
    "Max level",
    "Buffer layers",
    "Update interval",
    "Planned min cell [m]",
    "Min cell reached [m]",
    "Status",
    "Runtime [s]",
    "Case",
)


class TabRunPlan(QWidget):
    sig_run_rows = pyqtSignal(list)
    sig_stop = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.plan = RunPlan()
        self._base_provider: Optional[Callable[[str], dict]] = None
        self._building = False
        self._build()
        self._refresh_table()

    def set_base_provider(self, provider: Callable[[str], dict]) -> None:
        self._base_provider = provider

    def export_state(self) -> dict:
        self._sync_view_state()
        return self.plan.to_dict()

    def load_state(self, data) -> None:
        self.plan = RunPlan.from_dict(data if isinstance(data, dict) else None)
        self._building = True
        index = self.stage.findText(self.plan.stage)
        if index >= 0:
            self.stage.setCurrentIndex(index)
        self._apply_saved_view()
        self._refresh_base_label()
        self._refresh_table()
        self._building = False
        self._refresh_comparison()

    def _build(self) -> None:
        # Size hints inside this tab (button row, metric names, the chart)
        # must not stop the main window from narrowing. The opening width
        # still gives every control its content width.
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        top = QHBoxLayout()
        top.addWidget(QLabel("Stage"))
        self.stage = QComboBox()
        self.stage.addItems(["1D", "2D", "3D"])
        self.stage.setCurrentText("2D")
        self.stage.setMinimumWidth(64)
        self.stage.setMinimumHeight(26)
        self.stage.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.stage.currentTextChanged.connect(self._on_stage)
        top.addWidget(self.stage)
        self.base_label = QLabel("No base case")
        self.base_label.setWordWrap(True)
        top.addWidget(self.base_label, 1)
        top.addWidget(QLabel("End Time (s)"))
        self.end_time = QDoubleSpinBox()
        self.end_time.setDecimals(8)
        self.end_time.setRange(0.0, 1.0e6)
        self.end_time.setSingleStep(1.0e-5)
        self.end_time.setMaximumWidth(130)
        self._fit_control(self.end_time)
        self.end_time.valueChanged.connect(self._on_end_time_edited)
        top.addWidget(self.end_time)
        use_base = QPushButton("Use current stage setup")
        use_base.clicked.connect(self.capture_base)
        top.addWidget(use_base)
        layout.addLayout(top)

        self._runs_split = QSplitter(Qt.Vertical)
        self._runs_split.setChildrenCollapsible(False)
        self._runs_split.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        runs = QWidget()
        runs_layout = QVBoxLayout(runs)
        runs_layout.setContentsMargins(0, 0, 0, 0)

        self.table = QTableWidget(0, len(_COLUMNS))
        self.table.setHorizontalHeaderLabels(list(_COLUMNS))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setDefaultSectionSize(22)
        self.table.setMinimumHeight(150)
        self.table.itemChanged.connect(self._on_item_changed)
        runs_layout.addWidget(self.table, 1)

        buttons = QHBoxLayout()
        for label, slot in (
            ("Add resolution", self.add_resolution),
            ("Duplicate", self.duplicate_selected),
            ("Remove", self.remove_selected),
            ("Run selected", self.run_selected),
        ):
            button = QPushButton(label)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        stop = QPushButton("Stop")
        stop.clicked.connect(self.sig_stop.emit)
        buttons.addWidget(stop)
        buttons.addStretch(1)
        self._more_toggle = QPushButton("▸ More AMR settings")
        self._more_toggle.setCheckable(True)
        self._more_toggle.setChecked(False)
        self._more_toggle.toggled.connect(self._on_more_toggled)
        buttons.addWidget(self._more_toggle)
        runs_layout.addLayout(buttons)

        self._more_box = QGroupBox("More AMR settings")
        # The AMR row's size hint is wider than the window may shrink to.
        # Ignore that hint so the top-level window can narrow; at the opening
        # width the row still receives the full content width.
        self._more_box.setMinimumWidth(0)
        self._more_box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._more_box.setVisible(False)
        grid = QGridLayout(self._more_box)
        self.refine_threshold = self._spin(0.1, 1.0)
        self.unrefine_threshold = self._spin(0.1, 1.0)
        self.max_cells = QSpinBox()
        self.max_cells.setRange(1, 2_000_000_000)
        self.max_cells.setValue(200_000_000)
        for spin in (self.refine_threshold, self.unrefine_threshold, self.max_cells):
            spin.setMinimumHeight(26)
        grid.addWidget(QLabel("Refine threshold"), 0, 0)
        grid.addWidget(self.refine_threshold, 0, 1)
        grid.addWidget(QLabel("Unrefine threshold"), 0, 2)
        grid.addWidget(self.unrefine_threshold, 0, 3)
        grid.addWidget(QLabel("Cell-count limit"), 0, 4)
        grid.addWidget(self.max_cells, 0, 5)
        self.refine_threshold.editingFinished.connect(self._apply_more)
        self.unrefine_threshold.editingFinished.connect(self._apply_more)
        self.max_cells.editingFinished.connect(self._apply_more)
        runs_layout.addWidget(self._more_box)
        self._runs_split.addWidget(runs)

        self._analysis_split = QSplitter(Qt.Horizontal)
        self._analysis_split.setChildrenCollapsible(False)
        left = QWidget()
        left.setMinimumWidth(260)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 8, 0)
        left_layout.setSpacing(4)
        left_layout.addWidget(QLabel("Metric"))
        self.metric = QComboBox()
        for label, key in METRIC_LABELS:
            self.metric.addItem(label, key)
        self.metric.currentIndexChanged.connect(self._on_metric)
        self._fit_control(self.metric)
        left_layout.addWidget(self.metric)
        left_layout.addWidget(QLabel("Reference run A"))
        self.run_a = QComboBox()
        self.run_b = QComboBox()
        self.run_a.currentIndexChanged.connect(self._on_reference_changed)
        self.run_b.currentIndexChanged.connect(self._on_reference_changed)
        self._fit_control(self.run_a)
        self._fit_control(self.run_b)
        left_layout.addWidget(self.run_a)
        left_layout.addWidget(QLabel("Comparison run B"))
        left_layout.addWidget(self.run_b)
        tol_row = QHBoxLayout()
        tol_row.setContentsMargins(0, 0, 0, 0)
        self.use_tolerance = QCheckBox("Tolerance")
        self.tolerance = self._spin(5.0, 1000.0)
        self.tolerance.setSuffix(" %")
        self._fit_control(self.tolerance)
        self.use_tolerance.toggled.connect(self._on_tolerance)
        self.tolerance.editingFinished.connect(self._on_tolerance)
        tol_row.addWidget(self.use_tolerance)
        tol_row.addWidget(self.tolerance, 1)
        left_layout.addLayout(tol_row)
        self.kind_label = QLabel("")
        self.kind_label.setWordWrap(True)
        left_layout.addWidget(self.kind_label)
        self.outcome = QLabel("")
        self.outcome.setWordWrap(True)
        left_layout.addWidget(self.outcome)
        self.gauges = QTableWidget(0, 3)
        self.gauges.setHorizontalHeaderLabels(["Gauge", "Distance [m]", "Line"])
        self.gauges.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.gauges.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.gauges.verticalHeader().setDefaultSectionSize(22)
        self.gauges.setMinimumHeight(110)
        self.gauges.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.gauges.itemSelectionChanged.connect(self._on_gauge_selection)
        left_layout.addWidget(self.gauges, 1)
        self._analysis_split.addWidget(left)

        self._analysis_tabs = QTabWidget()
        plot_host = QWidget()
        plot_layout = QVBoxLayout(plot_host)
        plot_layout.setContentsMargins(0, 0, 0, 0)
        self.plot_note = QLabel("")
        plot_layout.addWidget(self.plot_note)
        if FigureCanvasQTAgg is not None:
            self.figure = Figure(figsize=(7, 3))
            self.canvas = FigureCanvasQTAgg(self.figure)
            self.canvas.setMinimumHeight(220)
            self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            plot_layout.addWidget(self.canvas, 1)
        else:
            self.figure = None
            self.canvas = None
            plot_layout.addWidget(QLabel("Plot unavailable"))
        self._analysis_tabs.addTab(plot_host, "Plot")
        self.results = QTableWidget(0, 1)
        self.results.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._analysis_tabs.addTab(self.results, "Results Table")
        self._analysis_tabs.setCurrentIndex(0)
        self._analysis_split.addWidget(self._analysis_tabs)
        self._analysis_split.setStretchFactor(0, 28)
        self._analysis_split.setStretchFactor(1, 68)
        self._analysis_split.setSizes([280, 680])
        self._runs_split.addWidget(self._analysis_split)
        self._runs_split.setStretchFactor(0, 1)
        self._runs_split.setStretchFactor(1, 2)
        self._runs_split.setSizes([220, 440])
        layout.addWidget(self._runs_split, 1)
        self._split_sizes_applied = False
        self.table.itemSelectionChanged.connect(self._load_more_from_selection)

    def showEvent(self, event):
        super().showEvent(event)
        if self._split_sizes_applied:
            return
        self._split_sizes_applied = True
        QTimer.singleShot(0, self._apply_initial_split_sizes)

    def _apply_initial_split_sizes(self) -> None:
        self._runs_split.setSizes([220, 440])
        self._analysis_split.setSizes([280, 680])

    def _on_more_toggled(self, checked: bool) -> None:
        self._more_box.setVisible(checked)
        self._more_toggle.setText("▾ More AMR settings" if checked else "▸ More AMR settings")

    def _fit_control(self, widget) -> None:
        widget.setMinimumHeight(26)
        widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def _spin(self, value: float, upper: float) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setDecimals(6)
        spin.setRange(0.0, upper)
        spin.setValue(value)
        return spin

    def _on_stage(self, stage: str) -> None:
        if self._building:
            return
        self.plan.stage = stage
        self._refresh_base_label()

    def capture_base(self) -> None:
        if self._base_provider is None:
            self.base_label.setText("No stage setup is available")
            return
        captured = self._base_provider(self.stage.currentText())
        if not captured:
            self.base_label.setText("The stage has no setup to use")
            return
        self.plan.stage = self.stage.currentText()
        self.plan.base_label = str(captured.get("label") or self.plan.stage)
        self.plan.base_inputs = dict(captured.get("inputs") or {})
        self.plan.p_atm = float(captured.get("p_atm") or 101325.0)
        self.plan.end_time_s = captured.get("end_time_s")
        if self.plan.end_time_s is not None and isinstance(self.plan.base_inputs, dict):
            self.plan.base_inputs["end_time_s"] = float(self.plan.end_time_s)
        self.plan.source_case = str(captured.get("source_case") or "")
        self.plan.source_time = str(captured.get("source_time") or "")
        self.plan.mapped = bool(captured.get("mapped"))
        center = captured.get("source_center")
        if isinstance(center, (list, tuple)) and len(center) >= 3:
            self.plan.source_center = (float(center[0]), float(center[1]), float(center[2]))
        else:
            self.plan.source_center = None
        self.plan.gauges = list(captured.get("gauges") or [])
        for row in self.plan.rows:
            note_settings_edit(self.plan, row)
        self._refresh_base_label()
        self._refresh_table()
        self._refresh_comparison()

    def _refresh_base_label(self) -> None:
        if not self.plan.base_inputs:
            self.base_label.setText("No base case")
            return
        mapped = ""
        if self.plan.mapped:
            mapped = f"  Source {self.plan.source_case} at {self.plan.source_time or 'latest'}"
        self.base_label.setText(
            f"{self.plan.base_label}   "
            f"{len(self.plan.gauges)} gauges   p_atm {self.plan.p_atm:g} Pa{mapped}"
        )
        self.end_time.blockSignals(True)
        if self.plan.end_time_s is not None:
            self.end_time.setValue(float(self.plan.end_time_s))
        self.end_time.setEnabled(bool(self.plan.base_inputs))
        self.end_time.blockSignals(False)

    def _on_end_time_edited(self, value: float) -> None:
        if self._building:
            return
        end = float(value)
        current = self.plan.end_time_s
        if current is not None and abs(end - float(current)) <= 1.0e-15:
            return
        self.plan.end_time_s = end
        if isinstance(self.plan.base_inputs, dict):
            self.plan.base_inputs["end_time_s"] = end
        for row in self.plan.rows:
            note_settings_edit(self.plan, row)
        self._refresh_table()
        self._refresh_comparison()

    def add_resolution(self) -> None:
        cell = 0.05
        level = 1
        buffer_layers = 2
        interval = 3
        if self.plan.base_inputs:
            try:
                cell = float(self.plan.base_inputs.get("cell_size") or cell)
            except (TypeError, ValueError):
                cell = 0.05
            level = int(self.plan.base_inputs.get("dyn_refine_max") or level)
            buffer_layers = int(self.plan.base_inputs.get("n_buffer_layers_dynamic") or buffer_layers)
            interval = int(self.plan.base_inputs.get("refine_interval") or interval)
        mode = MESH_FIXED if self.plan.stage == "1D" else MESH_AMR
        row = PlanRow(
            row_id=new_row_id(),
            name=f"Run {len(self.plan.rows) + 1}",
            mesh_mode=mode,
            cell_size=cell,
            max_level=level,
            buffer_layers=buffer_layers,
            refine_interval=interval,
            lower_threshold=float(self.plan.base_inputs.get("lower_refine_threshold") or 0.1),
            unrefine_threshold=float(self.plan.base_inputs.get("unrefine_threshold") or 0.1),
            max_cells=int(self.plan.base_inputs.get("dynamic_max_cells") or 200_000_000),
        )
        self.plan.rows.append(row)
        self._refresh_table()

    def duplicate_selected(self) -> None:
        source = self._selected_rows()
        if not source:
            return
        for row in source:
            copy = PlanRow(
                row_id=new_row_id(),
                name=row.name + " copy",
                mesh_mode=row.mesh_mode,
                cell_size=row.cell_size,
                max_level=row.max_level,
                buffer_layers=row.buffer_layers,
                refine_interval=row.refine_interval,
                lower_threshold=row.lower_threshold,
                unrefine_threshold=row.unrefine_threshold,
                max_cells=row.max_cells,
            )
            self.plan.rows.append(copy)
        self._refresh_table()

    def remove_selected(self) -> None:
        selected = {row.row_id for row in self._selected_rows()}
        self.plan.rows = [row for row in self.plan.rows if row.row_id not in selected]
        self._refresh_table()

    def run_selected(self) -> None:
        rows = [row for row in self._checked_rows() if row.status != "running"]
        if rows:
            self.sig_run_rows.emit([row.row_id for row in rows])

    def _checked_rows(self) -> List[PlanRow]:
        found = []
        for index, row in enumerate(self.plan.rows):
            item = self.table.item(index, 0)
            if item is not None and item.checkState() == Qt.Checked:
                found.append(row)
        return found

    def _selected_rows(self) -> List[PlanRow]:
        indexes = sorted({item.row() for item in self.table.selectedIndexes()})
        return [self.plan.rows[index] for index in indexes if 0 <= index < len(self.plan.rows)]

    def row_by_id(self, row_id: str) -> Optional[PlanRow]:
        for row in self.plan.rows:
            if row.row_id == row_id:
                return row
        return None

    def adopt_completed_case(self, row_id: str, case_dir: str, runtime_s: Optional[float], reached_m: Optional[float]) -> None:
        row = self.row_by_id(row_id)
        if row is None:
            return
        identity = case_identity(case_dir)
        if not identity:
            return
        row.case_dir = case_dir
        row.runtime_s = runtime_s
        row.min_cell_reached_m = reached_m
        row.result_fingerprint = identity
        row.status = STATUS_REUSED
        self._refresh_table()
        self._refresh_comparison()

    def mark_running(self, row_id: str) -> None:
        row = self.row_by_id(row_id)
        if row is None:
            return
        row.status = "running"
        self._refresh_table()

    def mark_finished(self, row_id: str, status: str, case_dir: str, runtime_s: Optional[float], reached_m: Optional[float]) -> None:
        row = self.row_by_id(row_id)
        if row is None:
            return
        row.status = status
        row.case_dir = case_dir
        row.runtime_s = runtime_s
        row.min_cell_reached_m = reached_m
        if status in RESULT_STATUSES and case_dir:
            if not os.path.isfile(os.path.join(case_dir, "ggui_run_plan.json")):
                write_case_identity(case_dir, self.plan, row)
            row.result_fingerprint = case_identity(case_dir)
        self._refresh_table()
        self._refresh_comparison()

    def _refresh_table(self) -> None:
        if self._building:
            checked = set(self.plan.selected_row_ids)
        else:
            checked = {row.row_id for row in self._checked_rows()}
            self.plan.selected_row_ids = [row.row_id for row in self.plan.rows if row.row_id in checked]
        self._building = True
        self.table.setRowCount(len(self.plan.rows))
        amr_enabled = self.plan.stage != "1D"
        for index, row in enumerate(self.plan.rows):
            check = QTableWidgetItem("")
            check.setCheckState(Qt.Checked if row.row_id in checked else Qt.Unchecked)
            check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.table.setItem(index, 0, check)
            self._text(index, 1, row.name, True)
            self._set_mesh_combo(index, row)
            self._text(index, 3, f"{row.cell_size:.6g}", True)
            self._text(index, 4, str(row.max_level), amr_enabled and row.mesh_mode == MESH_AMR)
            self._text(index, 5, str(row.buffer_layers), amr_enabled and row.mesh_mode == MESH_AMR)
            self._text(index, 6, str(row.refine_interval), amr_enabled and row.mesh_mode == MESH_AMR)
            planned = planned_min_cell_m(row)
            self._text(index, 7, "" if planned is None else f"{planned:.6g}", False)
            reached = row.min_cell_reached_m
            self._text(index, 8, "" if reached is None else f"{reached:.6g}", False)
            self._text(index, 9, row.status, False)
            self._text(index, 10, "" if row.runtime_s is None else f"{row.runtime_s:.4g}", False)
            self._text(index, 11, row.case_dir, False)
        self._building = False
        self._fill_run_combos()
        self._fill_gauges()
        self._refresh_comparison()

    def _set_mesh_combo(self, index: int, row) -> None:
        label = "AMR" if row.mesh_mode == MESH_AMR else "Fixed"
        mesh = QTableWidgetItem(label)
        mesh.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        self.table.setItem(index, 2, mesh)
        combo = QComboBox()
        combo.addItems(["Fixed", "AMR"])
        combo.setCurrentIndex(1 if row.mesh_mode == MESH_AMR else 0)
        combo.currentIndexChanged.connect(
            lambda _choice, row_id=row.row_id, box=combo: self._on_mesh_combo(row_id, box.currentText())
        )
        self.table.setCellWidget(index, 2, combo)

    def _on_mesh_combo(self, row_id: str, text: str) -> None:
        if self._building:
            return
        row = self.row_by_id(row_id)
        if row is None:
            return
        mode = MESH_FIXED if str(text).lower().startswith("f") else MESH_AMR
        if row.mesh_mode == mode:
            return
        row.mesh_mode = mode
        note_settings_edit(self.plan, row)
        self._refresh_table()
        self._refresh_comparison()

    def _text(self, row: int, column: int, text: str, editable: bool) -> None:
        item = QTableWidgetItem(text)
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if editable:
            flags |= Qt.ItemIsEditable
        item.setFlags(flags)
        self.table.setItem(row, column, item)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._building or item.row() >= len(self.plan.rows):
            return
        row = self.plan.rows[item.row()]
        column = item.column()
        if column == 0:
            self.plan.selected_row_ids = [item_row.row_id for item_row in self._checked_rows()]
            self._refresh_comparison()
            return
        text = item.text().strip()
        try:
            if column == 1:
                row.name = text or row.name
            elif column == 3:
                row.cell_size = float(text)
            elif column == 4:
                row.max_level = int(float(text))
            elif column == 5:
                row.buffer_layers = int(float(text))
            elif column == 6:
                row.refine_interval = max(1, int(float(text)))
        except ValueError:
            self._refresh_table()
            return
        note_settings_edit(self.plan, row)
        self._refresh_table()
        self._refresh_comparison()

    def _load_more_from_selection(self) -> None:
        rows = self._selected_rows()
        if len(rows) != 1:
            return
        row = rows[0]
        self.refine_threshold.setValue(row.lower_threshold)
        self.unrefine_threshold.setValue(row.unrefine_threshold)
        self.max_cells.setValue(int(row.max_cells))

    def _apply_more(self) -> None:
        rows = self._selected_rows()
        if len(rows) != 1 or rows[0].mesh_mode != MESH_AMR:
            return
        row = rows[0]
        row.lower_threshold = float(self.refine_threshold.value())
        row.unrefine_threshold = float(self.unrefine_threshold.value())
        row.max_cells = int(self.max_cells.value())
        note_settings_edit(self.plan, row)
        self._refresh_table()
        self._refresh_comparison()

    def _fill_gauges(self) -> None:
        self.gauges.blockSignals(True)
        self.gauges.setRowCount(len(self.plan.gauges))
        for index, gauge in enumerate(self.plan.gauges):
            self.gauges.setItem(index, 0, QTableWidgetItem(gauge.name or f"G{index + 1}"))
            self.gauges.setItem(index, 1, QTableWidgetItem(f"{gauge_distance(self.plan, gauge):.6g}"))
            self.gauges.setItem(index, 2, QTableWidgetItem(sampling_line(self.plan, gauge, self.plan.gauges)))
        self.gauges.clearSelection()
        for index in self.plan.selected_gauge_indexes:
            item = self.gauges.item(index, 0)
            if item is not None:
                item.setSelected(True)
        self.gauges.blockSignals(False)

    def _fill_run_combos(self) -> None:
        current_a = self.plan.reference_a or self.run_a.currentData()
        current_b = self.plan.reference_b or self.run_b.currentData()
        self.run_a.blockSignals(True)
        self.run_b.blockSignals(True)
        self.run_a.clear()
        self.run_b.clear()
        usable = [row for row in self.plan.rows if result_is_current(self.plan, row)]
        for row in usable:
            self.run_a.addItem(row.name, row.row_id)
            self.run_b.addItem(row.name, row.row_id)
        self._select_combo(self.run_a, current_a, 0)
        self._select_combo(self.run_b, current_b, 1 if len(usable) > 1 else 0)
        self.run_a.blockSignals(False)
        self.run_b.blockSignals(False)
        if not self._building and self.run_a.count() and not self.plan.reference_a:
            self.plan.reference_a = str(self.run_a.currentData() or "")
        if not self._building and self.run_b.count() and not self.plan.reference_b:
            self.plan.reference_b = str(self.run_b.currentData() or "")

    def _select_combo(self, combo: QComboBox, row_id, fallback: int) -> None:
        if row_id:
            index = combo.findData(row_id)
            if index >= 0:
                combo.setCurrentIndex(index)
                return
        if combo.count():
            combo.setCurrentIndex(min(fallback, combo.count() - 1))

    def _selected_gauges(self) -> List[PlanGauge]:
        indexes = sorted({item.row() for item in self.gauges.selectedIndexes()})
        return [self.plan.gauges[index] for index in indexes if 0 <= index < len(self.plan.gauges)]

    def _run_from_combo(self, combo: QComboBox) -> Optional[PlanRow]:
        row_id = combo.currentData()
        return self.row_by_id(row_id) if row_id else None

    def _checked_result_rows(self) -> List[PlanRow]:
        return [row for row in self._checked_rows() if result_is_current(self.plan, row)]

    def _refresh_comparison(self) -> None:
        metric = self.metric.currentData()
        gauges = self._selected_gauges()
        runs = self._checked_result_rows()
        kind = comparison_kind(self.plan, runs)
        varied = ""
        if kind == "Sensitivity study":
            varied = " More than one mesh setting changes between the runs."
        self.kind_label.setText((kind + "." + varied).strip())
        self._draw(metric, gauges, runs)
        self._fill_results(metric, gauges)
        self._fill_outcome(metric, gauges)

    def _draw(self, metric: str, gauges: List[PlanGauge], runs: List[PlanRow]) -> None:
        if self.figure is None:
            return
        self.figure.clear()
        axis = self.figure.add_subplot(111)
        if metric in HISTORY_METRICS:
            if len(gauges) != 1:
                self.plot_note.setText("Select one gauge for a history.")
                self.canvas.draw_idle()
                return
            self.plot_note.setText(gauges[0].name or "Gauge")
            for row in runs:
                result = metric_for_gauge(self.plan, row, gauges[0], metric)
                series = result.get("series")
                if not series:
                    continue
                axis.plot(series[0], series[1], label=row.name)
            axis.set_xlabel("Time [s]")
            axis.set_ylabel("Overpressure [Pa]" if metric == METRIC_PRESSURE else "Impulse [Pa·s]")
        else:
            if len(gauges) < 1:
                self.plot_note.setText("Select gauges.")
                self.canvas.draw_idle()
                return
            self.plot_note.setText("Distance from the source centre")
            for row in runs:
                grouped = {}
                for gauge in gauges:
                    result = metric_for_gauge(self.plan, row, gauge, metric)
                    if result.get("value") is None:
                        continue
                    identity = line_key(self.plan, gauge)
                    grouped.setdefault(identity, []).append(
                        (gauge_distance(self.plan, gauge), result["value"], gauge.name, sampling_line(self.plan, gauge, self.plan.gauges))
                    )
                for identity, points in grouped.items():
                    points.sort()
                    if len(points) >= 2 and identity[0] != "point":
                        axis.plot(
                            [item[0] for item in points],
                            [item[1] for item in points],
                            marker="o",
                            label=f"{row.name} {points[0][3]}",
                        )
                        for distance, value, name, _label in points:
                            axis.annotate(name, (distance, value), textcoords="offset points", xytext=(3, 3), fontsize=7)
                    else:
                        for distance, value, name, _label in points:
                            axis.plot(
                                [distance],
                                [value],
                                marker="o",
                                linestyle="None",
                                label=f"{row.name} {name}",
                            )
            axis.set_xlabel("Distance from source centre [m]")
            axis.set_ylabel(self.metric.currentText())
        if axis.lines:
            axis.legend(fontsize=8)
        self.figure.subplots_adjust(left=0.12, right=0.98, top=0.95, bottom=0.22)
        self.canvas.draw_idle()

    def _fill_results(self, metric: str, gauges: List[PlanGauge]) -> None:
        run_a = self._run_from_combo(self.run_a)
        run_b = self._run_from_combo(self.run_b)
        runs = self._checked_result_rows()
        headers = result_column_headers(
            [row.name for row in runs],
            run_a.name if run_a is not None else "",
            run_b.name if run_b is not None else "",
            self.use_tolerance.isChecked(),
        )
        self.results.setColumnCount(len(headers))
        self.results.setHorizontalHeaderLabels(headers)
        self.results.setRowCount(len(gauges))
        number_a = None
        number_b = None
        for index, gauge in enumerate(gauges):
            self.results.setItem(index, 0, QTableWidgetItem(gauge.name))
            self.results.setItem(index, 1, QTableWidgetItem(f"{gauge_distance(self.plan, gauge):.6g}"))
            self.results.setItem(index, 2, QTableWidgetItem(sampling_line(self.plan, gauge, self.plan.gauges)))
            column = 3
            for row in runs:
                result = metric_for_gauge(self.plan, row, gauge, metric)
                self.results.setItem(index, column, QTableWidgetItem(display_number(result)))
                column += 1
            value_a = metric_for_gauge(self.plan, run_a, gauge, metric) if run_a else None
            value_b = metric_for_gauge(self.plan, run_b, gauge, metric) if run_b else None
            number_a = None if not value_a else value_a.get("value")
            number_b = None if not value_b else value_b.get("value")
            difference = absolute_difference(number_a, number_b)
            self.results.setItem(index, column, QTableWidgetItem("—" if difference is None else f"{difference:.6g}"))
            column += 1
            if self.use_tolerance.isChecked():
                self.results.setItem(
                    index,
                    column,
                    QTableWidgetItem(tolerance_outcome(number_a, number_b, self.tolerance.value())),
                )
                column += 1
            self.results.setItem(index, column, QTableWidgetItem(percent_text(number_a, number_b)))

    def _sync_view_state(self) -> None:
        self.plan.selected_row_ids = [row.row_id for row in self._checked_rows()]
        self.plan.reference_a = str(self.run_a.currentData() or "")
        self.plan.reference_b = str(self.run_b.currentData() or "")
        self.plan.metric_key = str(self.metric.currentData() or "")
        self.plan.tolerance_enabled = self.use_tolerance.isChecked()
        self.plan.tolerance_percent = float(self.tolerance.value())
        self.plan.selected_gauge_indexes = sorted({item.row() for item in self.gauges.selectedIndexes()})

    def _apply_saved_view(self) -> None:
        if self.plan.metric_key:
            index = self.metric.findData(self.plan.metric_key)
            if index >= 0:
                self.metric.setCurrentIndex(index)
        self.use_tolerance.setChecked(bool(self.plan.tolerance_enabled))
        self.tolerance.setValue(float(self.plan.tolerance_percent or 5.0))

    def _on_gauge_selection(self) -> None:
        if self._building:
            return
        self.plan.selected_gauge_indexes = sorted({item.row() for item in self.gauges.selectedIndexes()})
        self._refresh_comparison()

    def _on_metric(self) -> None:
        if not self._building:
            self.plan.metric_key = str(self.metric.currentData() or "")
        self._refresh_comparison()

    def _on_reference_changed(self) -> None:
        if self._building:
            return
        self.plan.reference_a = str(self.run_a.currentData() or "")
        self.plan.reference_b = str(self.run_b.currentData() or "")
        self._refresh_comparison()

    def _on_tolerance(self) -> None:
        if not self._building:
            self.plan.tolerance_enabled = self.use_tolerance.isChecked()
            self.plan.tolerance_percent = float(self.tolerance.value())
        self._refresh_comparison()

    def _fill_outcome(self, metric: str, gauges: List[PlanGauge]) -> None:
        run_a = self._run_from_combo(self.run_a)
        run_b = self._run_from_combo(self.run_b)
        if not self.use_tolerance.isChecked() or run_a is None or run_b is None or len(gauges) != 1:
            self.outcome.setText("")
            return
        result_a = metric_for_gauge(self.plan, run_a, gauges[0], metric)
        result_b = metric_for_gauge(self.plan, run_b, gauges[0], metric)
        text = tolerance_outcome(result_a.get("value"), result_b.get("value"), self.tolerance.value())
        self.outcome.setText(f"{gauges[0].name}: {text}")
