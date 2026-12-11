"""Main-window info panel and segmented status bar."""
from PyQt5.QtCore import QSize, Qt, QTimer
from PyQt5.QtGui import QFont, QFontMetrics
from PyQt5.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class InfoPanel(QFrame):
    """Lower-left info panel showing read-only derived information"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#eef2f6; border:1px solid #c7d0da; border-radius: 4px;")
        self.setMinimumHeight(120)
        self.setMaximumHeight(180)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Title
        title = QLabel("Model Info")
        title.setStyleSheet("font-weight: bold; font-size: 12pt; color: #2c3e50;")
        layout.addWidget(title)
        
        # Info fields
        form = QFormLayout()
        form.setSpacing(5)
        
        self.lbl_total_cells = QLabel("—")
        self.lbl_cells_per_dir = QLabel("—")
        self.lbl_remap_status = QLabel("—")
        self.lbl_license_status = QLabel("—")
        
        for lbl in [self.lbl_total_cells, self.lbl_cells_per_dir, self.lbl_remap_status, self.lbl_license_status]:
            lbl.setStyleSheet("font-weight: bold; color: #34495e;")
        
        form.addRow("Total Cells:", self.lbl_total_cells)
        form.addRow("Cells/Dir:", self.lbl_cells_per_dir)
        form.addRow("Remap:", self.lbl_remap_status)
        form.addRow("License:", self.lbl_license_status)
        
        layout.addLayout(form)
        layout.addStretch()
    
    def update_info(self, total_cells=None, cells_per_dir=None, remap_status=None, license_status=None):
        """Update info fields"""
        if total_cells is not None:
            self.lbl_total_cells.setText(f"{total_cells:,}")
        if cells_per_dir is not None:
            self.lbl_cells_per_dir.setText(cells_per_dir)
        if remap_status is not None:
            self.lbl_remap_status.setText(remap_status)
        if license_status is not None:
            self.lbl_license_status.setText(license_status)


class SegmentedStatusBar(QFrame):
    """Bottom full-width status bar: one row of 1D | 2D | 3D | ET + Ready.

    Each mode group is a single non-wrapping QLabel with width reserved for the
    representative populated string. ET is wall-clock elapsed run time.
    """

    _DASH = "—"
    _LABEL_STYLE = "color: white; background: transparent;"
    _STATUS_STYLE_TMPL = "color: {color}; font-weight: bold; background: transparent;"
    _REP_MODE = "3D: Step=9999999 Tt=9.999e-99 Δt=9.999e-99"
    _REP_ET = "ET=9.999e-99 s"

    def _metrics_font(self, point_size: int = None) -> QFont:
        from ui_metrics import STATUS_METRICS_POINT_SIZE, STATUS_FONT_MIN_POINT_SIZE
        pt = STATUS_METRICS_POINT_SIZE if point_size is None else int(point_size)
        pt = max(STATUS_FONT_MIN_POINT_SIZE, pt)
        font = QFont("Consolas")
        font.setStyleHint(QFont.TypeWriter)
        font.setPointSize(pt)
        font.setWeight(QFont.Bold)
        font.setLetterSpacing(QFont.PercentageSpacing, 100.0)
        return font

    def _ready_font(self) -> QFont:
        from ui_metrics import STATUS_READY_POINT_SIZE, STATUS_FONT_MIN_POINT_SIZE
        font = QFont("Segoe UI")
        font.setStyleHint(QFont.SansSerif)
        font.setPointSize(max(STATUS_FONT_MIN_POINT_SIZE, STATUS_READY_POINT_SIZE))
        font.setWeight(QFont.DemiBold)
        return font

    def _make_group_label(self, text: str, font: QFont, rep: str, object_name: str) -> QLabel:
        fm = QFontMetrics(font)
        width = fm.horizontalAdvance(rep)
        lbl = QLabel(text)
        lbl.setObjectName(object_name)
        lbl.setFont(font)
        lbl.setStyleSheet(self._LABEL_STYLE)
        lbl.setWordWrap(False)
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        lbl.setMinimumWidth(width)
        lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        return lbl

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(36)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setStyleSheet(
            "SegmentedStatusBar { background-color: #34495e; border-top: 2px solid #2c3e50; }"
        )

        outer = QHBoxLayout(self)
        outer.setContentsMargins(4, 2, 4, 2)
        outer.setSpacing(4)

        metrics_font = self._metrics_font()
        self._metrics_point_size = metrics_font.pointSize()

        from ui_metrics import STATUS_REP_MODE_GROUP, STATUS_REP_ET
        self._REP_MODE = STATUS_REP_MODE_GROUP
        self._REP_ET = STATUS_REP_ET

        self._1d = {"step": None, "tt": None, "dt": None}
        self._2d = {"step": None, "tt": None, "dt": None}
        self._3d = {"step": None, "tt": None, "dt": None}
        self._et_seconds = None
        self._et_monotonic_start = None

        self.lbl_status = QLabel("Ready")
        self.lbl_status.setFont(self._ready_font())
        self.lbl_status.setStyleSheet(self._STATUS_STYLE_TMPL.format(color="#2ecc71"))
        self.lbl_status.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self.lbl_status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_status.setWordWrap(False)

        self.lbl_1d_group = self._make_group_label(
            self._format_mode_group("1D", self._1d), metrics_font, self._REP_MODE, "status1dGroup"
        )
        self.lbl_2d_group = self._make_group_label(
            self._format_mode_group("2D", self._2d), metrics_font, self._REP_MODE, "status2dGroup"
        )
        self.lbl_3d_group = self._make_group_label(
            self._format_mode_group("3D", self._3d), metrics_font, self._REP_MODE, "status3dGroup"
        )
        self.lbl_et = self._make_group_label(
            self._format_et(), metrics_font, self._REP_ET, "statusEt"
        )

        # Compatibility aliases (same group labels — no separate Step/Tt/Δt widgets).
        self.lbl_1d_mode = self.lbl_1d_group
        self.lbl_2d_mode = self.lbl_2d_group
        self.lbl_3d_mode = self.lbl_3d_group
        self.lbl_1d_step = self.lbl_1d_group
        self.lbl_1d_tt = self.lbl_1d_group
        self.lbl_1d_dt = self.lbl_1d_group
        self.lbl_2d_step = self.lbl_2d_group
        self.lbl_2d_tt = self.lbl_2d_group
        self.lbl_2d_dt = self.lbl_2d_group
        self.lbl_3d_step = self.lbl_3d_group
        self.lbl_3d_tt = self.lbl_3d_group
        self.lbl_3d_dt = self.lbl_3d_group
        self.lbl_3d_et = self.lbl_et
        self.lbl_meta = self.lbl_et
        self.lbl_3d_initial_dt = self.lbl_et  # Initial Δt moved to 3D Simulation Control
        self.lbl_metrics_line = QLabel(self._format_metrics_line())
        self.lbl_metrics_line.setObjectName("statusMetricsLine")
        self.lbl_metrics_line.hide()
        self.lbl_metrics_modes = self.lbl_metrics_line
        self.lbl_metrics_meta = self.lbl_et

        sep_font = metrics_font
        self._sep_1d_2d = QLabel("|")
        self._sep_2d_3d = QLabel("|")
        self._sep_3d_et = QLabel("|")
        for sep in (self._sep_1d_2d, self._sep_2d_3d, self._sep_3d_et):
            sep.setFont(sep_font)
            sep.setStyleSheet(self._LABEL_STYLE)
            sep.setWordWrap(False)

        self._metrics_widget = QWidget()
        self._metrics_widget.setObjectName("statusMetricsInner")
        self._metrics_widget.setStyleSheet(
            "QWidget#statusMetricsInner { background-color: #34495e; }"
        )
        metrics_layout = QHBoxLayout(self._metrics_widget)
        metrics_layout.setContentsMargins(0, 0, 0, 0)
        metrics_layout.setSpacing(0)
        metrics_layout.addWidget(self.lbl_1d_group, 1)
        metrics_layout.addWidget(self._sep_1d_2d, 0)
        metrics_layout.addWidget(self.lbl_2d_group, 1)
        metrics_layout.addWidget(self._sep_2d_3d, 0)
        metrics_layout.addWidget(self.lbl_3d_group, 1)
        metrics_layout.addWidget(self._sep_3d_et, 0)
        metrics_layout.addWidget(self.lbl_et, 1)

        self._metrics_scroll = QScrollArea()
        self._metrics_scroll.setObjectName("statusMetricsScroll")
        self._metrics_scroll.setFrameShape(QFrame.NoFrame)
        self._metrics_scroll.setWidgetResizable(True)
        self._metrics_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._metrics_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._metrics_scroll.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._metrics_scroll.setMinimumWidth(0)
        self._metrics_scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._metrics_scroll.setStyleSheet(
            "QScrollArea#statusMetricsScroll { background-color: #34495e; border: none; }"
            "QScrollArea#statusMetricsScroll > QWidget > QWidget { background-color: #34495e; }"
        )
        self._metrics_scroll.setWidget(self._metrics_widget)
        live_tip = (
            "Live solver progress for the active run. "
            "These values are not the Validation-page case time."
        )
        self._metrics_widget.setToolTip(live_tip)
        self._metrics_scroll.setToolTip(live_tip)
        for lbl in (self.lbl_1d_group, self.lbl_2d_group, self.lbl_3d_group, self.lbl_et):
            lbl.setToolTip(live_tip)
        self._refresh_metrics_width()

        outer.addWidget(self._metrics_scroll, stretch=1)
        outer.addWidget(self.lbl_status, stretch=0)

        self._et_timer = QTimer(self)
        self._et_timer.setInterval(100)
        self._et_timer.timeout.connect(self._on_et_tick)

        # Keep the reviewed 36px bar, and grow only when the Ready font would
        # otherwise be clipped (Windows DPI). 26px is the floor for the label.
        ready_h = QFontMetrics(self.lbl_status.font()).height()
        metrics_h = QFontMetrics(self.lbl_1d_group.font()).height()
        bar_h = max(36, max(ready_h, metrics_h) + 10)
        self.setMinimumHeight(bar_h)
        self.setFixedHeight(bar_h)
        self.lbl_status.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.lbl_status.setMinimumHeight(min(26, max(1, bar_h - 8)))

    def restore_metrics_in_bar(self) -> None:
        """Keep 1D/2D/3D/ET in the window-bottom bar (without Ready)."""
        outer = self.layout()
        outer.addWidget(self._metrics_scroll, stretch=1)
        self._metrics_scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.show()

    def restore_status_contents(self) -> None:
        """Return metrics + Ready to the window-bottom status bar."""
        outer = self.layout()
        outer.addWidget(self._metrics_scroll, stretch=1)
        outer.addWidget(self.lbl_status, stretch=0)
        self._metrics_scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.show()

    def metrics_point_size(self) -> int:
        return int(self.lbl_1d_group.font().pointSize())

    def metrics_value_labels(self):
        return [self.lbl_1d_group, self.lbl_2d_group, self.lbl_3d_group, self.lbl_et]

    def _fmt_step(self, step):
        from ui_metrics import STATUS_STEP_WIDTH
        n = 0 if step is None else int(step)
        return f"{n:{STATUS_STEP_WIDTH}d}"

    def _fmt_sci(self, value):
        from ui_metrics import STATUS_SCI_DIGITS
        n = 0.0 if value is None else float(value)
        return f"{n:.{STATUS_SCI_DIGITS}e}"

    def _fmt_tt(self, tt):
        return self._fmt_sci(tt)

    def _fmt_dt(self, dt):
        return self._fmt_sci(dt)

    def _fmt_et_number(self, seconds):
        from ui_metrics import STATUS_ET_SCI_THRESHOLD, STATUS_ET_WIDTH, STATUS_SCI_DIGITS
        n = 0.0 if seconds is None else float(seconds)
        if abs(n) >= STATUS_ET_SCI_THRESHOLD:
            return f"{n:.{STATUS_SCI_DIGITS}e}"
        return f"{int(round(n)):{STATUS_ET_WIDTH}d}"

    def _format_mode_group(self, mode: str, values: dict) -> str:
        return (
            f"{mode}: Step={self._fmt_step(values.get('step'))} "
            f"Tt={self._fmt_tt(values.get('tt'))} "
            f"Δt={self._fmt_dt(values.get('dt'))}"
        )

    def _format_et(self) -> str:
        seconds = 0.0 if self._et_seconds is None else self._et_seconds
        return f"ET={self._fmt_et_number(seconds)} s"

    def _format_metrics_line(self) -> str:
        return (
            f"{self._format_mode_group('1D', self._1d)}|"
            f"{self._format_mode_group('2D', self._2d)}|"
            f"{self._format_mode_group('3D', self._3d)}|"
            f"{self._format_et()}"
        )

    def _sync_visible_metrics_line(self) -> None:
        self.lbl_1d_group.setText(self._format_mode_group("1D", self._1d))
        self.lbl_2d_group.setText(self._format_mode_group("2D", self._2d))
        self.lbl_3d_group.setText(self._format_mode_group("3D", self._3d))
        self.lbl_et.setText(self._format_et())
        self.lbl_metrics_line.setText(self._format_metrics_line())
        self._refresh_metrics_width()

    def minimumSizeHint(self):
        sh = super().minimumSizeHint()
        return QSize(0, sh.height())

    def _refresh_metrics_width(self):
        self._metrics_widget.updateGeometry()
        self._metrics_scroll.updateGeometry()

    def update_1d(self, step=None, tt=None, dt=None):
        if step is not None:
            self._1d["step"] = step
        if tt is not None:
            self._1d["tt"] = tt
        if dt is not None:
            self._1d["dt"] = dt
        self._sync_visible_metrics_line()

    def update_2d(self, step=None, tt=None, dt=None):
        if step is not None:
            self._2d["step"] = step
        if tt is not None:
            self._2d["tt"] = tt
        if dt is not None:
            self._2d["dt"] = dt
        self._sync_visible_metrics_line()

    def update_3d(self, step=None, tt=None, dt=None, et=None):
        """Update 3D Step/Tt/Δt. Wall-clock ET is managed by start/stop_et_timing."""
        if step is not None:
            self._3d["step"] = step
        if tt is not None:
            self._3d["tt"] = tt
        if dt is not None:
            self._3d["dt"] = dt
        # Ignore legacy et= solver-time argument; ET is real elapsed run time.
        self._sync_visible_metrics_line()

    def set_3d_initial_dt(self, dt_val):
        """Compatibility no-op for status bar — Initial Δt lives in 3D Simulation Control."""
        pass

    def start_et_timing(self) -> None:
        """Begin wall-clock ET at the start of a solver run."""
        import time
        self._et_monotonic_start = time.monotonic()
        self._et_seconds = 0.0
        self._sync_visible_metrics_line()
        self._et_timer.start()

    def stop_et_timing(self) -> None:
        """Freeze ET at the final elapsed value when the run ends or is interrupted."""
        import time
        if self._et_monotonic_start is not None:
            self._et_seconds = time.monotonic() - self._et_monotonic_start
        self._et_monotonic_start = None
        self._et_timer.stop()
        self._sync_visible_metrics_line()

    def _on_et_tick(self) -> None:
        import time
        if self._et_monotonic_start is None:
            return
        self._et_seconds = time.monotonic() - self._et_monotonic_start
        self.lbl_et.setText(self._format_et())

    def set_status(self, text, color="white"):
        self.lbl_status.setText(text)
        self.lbl_status.setStyleSheet(self._STATUS_STYLE_TMPL.format(color=color))

    def set_progress(self, value):
        pass  # Progress bar removed
