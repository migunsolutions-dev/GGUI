"""Disposable review renderer. It does not change production UI source.

It opens the real GGUI window, adds the proposed controls only in this process,
and writes the approval images.
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
os.chdir(ROOT)
sys.path.insert(0, ROOT)

import numpy as np
from matplotlib.ticker import FuncFormatter
from PIL import Image, ImageDraw, ImageFont
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtGui import QImage, QPainter
from PyQt5.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QPushButton,
    QSizePolicy,
)

from main_new import BlastFoamApp
from ui_preview import disable_cfd_actions

OUT = os.path.dirname(os.path.abspath(__file__))
FONT = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 22)


def _pump(app, n=8):
    for _ in range(n):
        app.processEvents()


def _grab(window):
    window.repaint()
    QApplication.processEvents()
    return window.grab()


def _save_pix(pix, name):
    path = os.path.join(OUT, name)
    pix.save(path, "PNG")
    return path


def _widget_rect(widget, window):
    origin = widget.mapTo(window, QPoint(0, 0))
    ratio = float(window.devicePixelRatioF() or 1.0)
    return (
        int(round(origin.x() * ratio)),
        int(round(origin.y() * ratio)),
        int(round(widget.width() * ratio)),
        int(round(widget.height() * ratio)),
        ratio,
    )


def _qimage_array(pix):
    image = pix.toImage().convertToFormat(QImage.Format_RGB888)
    width, height = image.width(), image.height()
    bits = image.bits()
    bits.setsize(image.byteCount())
    raw = np.frombuffer(bits, np.uint8).reshape(height, image.bytesPerLine())
    return np.ascontiguousarray(raw[:, : width * 3].reshape(height, width, 3))


def _paste(pix, image, rect):
    x, y, w, h, _ratio = rect
    if w < 2 or h < 2:
        return
    qimage = QImage(image.data, image.shape[1], image.shape[0], image.shape[1] * 3, QImage.Format_RGB888)
    scaled = qimage.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    painter = QPainter(pix)
    painter.drawImage(x, y, scaled)
    painter.end()


def _plain(value, _pos=None):
    number = float(value)
    text = f"{number:.6g}"
    if "e" in text.lower():
        text = f"{number:.4f}".rstrip("0").rstrip(".")
    return text or "0"


def _combo(items, current, width):
    box = QComboBox()
    box.addItems(items)
    box.setCurrentText(current)
    box.setMinimumWidth(width)
    box.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return box


def _labeled(layout, text, widget):
    layout.addWidget(QLabel(text))
    layout.addWidget(widget)


def _draw_remap(tab):
    tab._redraw = lambda: None
    tab._redraw_timer.stop()
    page = tab.page_remap.layout()
    for index in range(page.count()):
        widget = page.itemAt(index).widget()
        if widget is not None and widget is not tab.lbl_remap_times:
            widget.hide()
    tab.lbl_remap_times.setText(
        "Source physical time: 40.0 µs\n"
        "Target initialization: 0\n"
        "Physical remap radius: 0.25 m"
    )
    tab.lbl_status.setText("")
    right = tab._right_splitter.parentWidget()
    row = QWidget(right)
    row.setObjectName("remapSelectionRow")
    layout = QHBoxLayout(row)
    layout.setContentsMargins(4, 2, 4, 2)
    layout.setSpacing(8)
    _labeled(layout, "Handoff", _combo(["1D → 2D", "2D → 3D"], "1D → 2D", 110))
    _labeled(layout, "Graph", _combo(["Ray profile", "Cumulative mass or energy"], "Ray profile", 150))
    _labeled(layout, "Quantity", _combo(
        ["Pressure", "Density", "Radial velocity", "Temperature", "Product fraction"],
        "Pressure",
        120,
    ))
    _labeled(layout, "Direction", _combo(["+X", "+Y", "+Z"], "+X", 70))
    layout.addStretch(1)
    right.layout().insertWidget(0, row)
    radius = np.linspace(0.0, 0.25, 160)
    source = 101.3 + 900.0 / (1.0 + (radius / 0.045) ** 2) + 1400.0 * np.exp(-((radius - 0.145) / 0.012) ** 2)
    destination = 101.3 + 860.0 / (1.0 + (radius / 0.048) ** 2) + 1280.0 * np.exp(-((radius - 0.149) / 0.014) ** 2)
    canvas = tab.plot_canvas
    figure = canvas.figure
    figure.clear()
    axis = figure.add_subplot(111)
    canvas.axes = axis
    axis.plot(radius, source, color="#1a5276", linewidth=2.2, linestyle="-", label="Source · 1D")
    axis.plot(radius, destination, color="#c0392b", linewidth=2.0, linestyle="--", label="Destination · 2D")
    axis.set_xlabel("Radial distance from source centre [m]")
    axis.set_ylabel("Pressure [kPa]")
    axis.set_xlim(0.0, 0.25)
    axis.set_ylim(0.0, 2600.0)
    axis.yaxis.set_major_formatter(FuncFormatter(_plain))
    axis.xaxis.set_major_formatter(FuncFormatter(_plain))
    axis.legend(loc="upper right", frameon=True)
    canvas.tight_layout_rect = (0.0, 0.02, 1.0, 0.98)
    tab._init_table(["Quantity", "Source", "Destination", "Signed difference", "Relative"])
    rows = (
        ("Represented volume", "0.06545 m³", "0.06488 m³", "−0.00057 m³", "−0.87%"),
        ("Total mass", "0.1126 kg", "0.1114 kg", "−0.0012 kg", "−1.07%"),
        ("Total energy", "4.291 MJ", "4.247 MJ", "−0.044 MJ", "−1.03%"),
        ("Product mass", "0.9981 kg", "0.9912 kg", "−0.0069 kg", "−0.69%"),
    )
    for row_values in rows:
        tab._append_table_row(row_values)
    tab.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    tab.table.verticalHeader().setDefaultSectionSize(28)
    tab._right_splitter.setSizes([760, 210])
    tab.lbl_kb_info.setText(
        "Handoff: 1D → 2D\nGraph: Ray profile\nQuantity: Pressure\nDirection: +X from the source centre"
    )


def _draw_opening(tab):
    tab.refresh_plot = lambda *args, **kwargs: None
    time = np.linspace(0.0, 40.0, 200)
    pressure = np.where(
        time < 18.4,
        101.3 + 260.0 * (1.0 - np.exp(-np.maximum(time - 8.0, 0.0) / 3.0)),
        101.3 + 40.0 + 180.0 * np.exp(-(time - 18.4) / 6.0),
    )
    canvas = tab.canvas
    figure = canvas.figure
    figure.clear()
    axis = figure.add_subplot(111)
    canvas.axes = axis
    axis.plot(time, pressure, color="#1a5276", linewidth=2.0, label="Panel gauge")
    axis.axvline(18.4, color="#c0392b", linewidth=1.6)
    axis.annotate(
        "Opens 18.4 µs",
        xy=(18.4, 340),
        xytext=(20.2, 330),
        color="#c0392b",
        fontsize=11,
        arrowprops=None,
    )
    axis.set_xlabel("Time [µs]")
    axis.set_ylabel("Pressure [kPa]")
    axis.set_xlim(0.0, 40.0)
    axis.set_ylim(0.0, 420.0)
    axis.legend(loc="upper right")
    canvas.tight_layout_rect = (0.0, 0.02, 1.0, 0.98)


def _relief_panel(tab):
    boundaries = None
    for box in tab._tab_model.findChildren(QGroupBox):
        if box.title() == "Boundaries" and box.parent() is tab._tab_model:
            boundaries = box
            break
    panel = QGroupBox("Relief panel", tab._tab_model)
    panel.setCheckable(True)
    panel.setChecked(True)
    form = QFormLayout(panel)
    form.setContentsMargins(8, 12, 8, 8)
    form.setHorizontalSpacing(8)
    form.setVerticalSpacing(6)
    zone = _combo(["relief"], "relief", 140)
    higher = QRadioButton("Higher pressure on either side")
    higher.setChecked(True)
    delta = QRadioButton("Pressure difference across panel")
    group = QButtonGroup(panel)
    group.addButton(higher)
    group.addButton(delta)
    threshold = QDoubleSpinBox()
    threshold.setRange(1.0, 1.0e12)
    threshold.setDecimals(0)
    threshold.setValue(500000)
    threshold.setSuffix(" Pa")
    threshold.setButtonSymbols(QDoubleSpinBox.NoButtons)
    threshold.setMaximumWidth(130)
    choice = QWidget()
    choice_col = QVBoxLayout(choice)
    choice_col.setContentsMargins(0, 0, 0, 0)
    choice_col.setSpacing(4)
    choice_col.addWidget(higher)
    choice_col.addWidget(delta)
    burst_row = QHBoxLayout()
    burst_row.addWidget(QLabel("pBurst"))
    burst_row.addWidget(threshold)
    burst_row.addStretch(1)
    choice_col.addLayout(burst_row)
    partial = QCheckBox("Partial opening")
    partial.setChecked(True)
    form.addRow("Zone", zone)
    form.addRow(choice)
    form.addRow(partial)
    view_width = tab._left_setup_scroll.viewport().width()
    if view_width > 80:
        panel.setMaximumWidth(view_width - 8)
    layout = tab._tab_model.layout()
    layout.insertWidget(layout.indexOf(boundaries) + 1, panel)
    tab.bound_combos["maxX"].setCurrentText("Reflecting")
    return panel


def _surface_bar(tab):
    viewport = tab.findChild(QWidget, "general3dViewport")
    controls = viewport.layout().itemAt(0).layout()
    surface = _combo(["maxX wall"], "maxX wall", 150)
    quantity = _combo(
        ["Peak reflected overpressure", "Positive-phase impulse", "Resultant-force history"],
        "Peak reflected overpressure",
        230,
    )
    export = QPushButton("Export to LS-DYNA…")
    export.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    controls.insertWidget(1, QLabel("Surface"))
    controls.insertWidget(2, surface)
    controls.insertWidget(3, QLabel("Quantity"))
    controls.insertWidget(4, quantity)
    controls.insertWidget(5, export)
    return viewport, export


def _wall_image(width, height):
    import pyvista as pv

    plotter = pv.Plotter(off_screen=True, window_size=(max(width, 20), max(height, 20)))
    plotter.set_background("#F0F2F5")
    box = pv.Box(bounds=(-2, 2, -2, 2, -2, 2))
    plotter.add_mesh(box, style="wireframe", color="black", line_width=2)
    wall = pv.Plane(
        center=(2.0, 0.0, 0.0),
        direction=(1.0, 0.0, 0.0),
        i_size=4.0,
        j_size=4.0,
        i_resolution=80,
        j_resolution=80,
    )
    points = wall.points
    radius_sq = (points[:, 1] / 1.15) ** 2 + ((points[:, 2] + 0.25) / 1.35) ** 2
    wall["kPa"] = 45.0 + 520.0 * np.exp(-radius_sq)
    plotter.add_mesh(
        wall,
        scalars="kPa",
        cmap="turbo",
        clim=[40, 560],
        lighting=False,
        show_scalar_bar=False,
    )
    charge = pv.Sphere(radius=0.18, center=(0.0, 0.0, 0.0))
    plotter.add_mesh(charge, color="#e74c3c", lighting=False)
    plotter.add_text("maxX wall", position="upper_left", font_size=12, color="black")
    plotter.camera_position = [(3.5, -1.8, 1.3), (1.4, 0.0, 0.0), (0.0, 0.0, 1.0)]
    plotter.add_axes()
    image = plotter.screenshot(return_img=True)
    plotter.close()
    return np.ascontiguousarray(image[:, :, :3])


def _preview_image(width, height):
    import pyvista as pv

    plotter = pv.Plotter(off_screen=True, window_size=(max(width, 20), max(height, 20)))
    plotter.set_background("#F0F2F5")
    plotter.add_mesh(pv.Box(bounds=(-2, 2, -2, 2, -2, 2)), style="wireframe", color="black", line_width=2)
    plotter.add_mesh(pv.Sphere(radius=0.18, center=(0.0, 0.0, 0.0)), color="#e74c3c")
    plotter.add_axes()
    plotter.reset_camera()
    image = plotter.screenshot(return_img=True)
    plotter.close()
    return np.ascontiguousarray(image[:, :, :3])


def _colorbar_strip(height):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib import cm
    from matplotlib.colors import Normalize

    figure = Figure(figsize=(2.4, max(height, 200) / 100), dpi=100, facecolor="#F0F2F5")
    canvas = FigureCanvasAgg(figure)
    axis = figure.add_axes((0.38, 0.12, 0.18, 0.68))
    figure.colorbar(cm.ScalarMappable(norm=Normalize(40, 560), cmap="turbo"), cax=axis)
    axis.set_ylabel("Peak reflected overpressure [kPa]", fontsize=9)
    figure.subplots_adjust(left=0.05, right=0.95, top=0.96, bottom=0.08)
    canvas.draw()
    buffer = np.asarray(canvas.get_renderer().buffer_rgba())
    return np.ascontiguousarray(buffer[:, :, :3])


def _with_scale(scene, height):
    strip = _colorbar_strip(height)
    strip = np.array(Image.fromarray(strip).resize((strip.shape[1], scene.shape[0])))
    return np.ascontiguousarray(np.concatenate([scene[:, : scene.shape[1] - strip.shape[1], :], strip], axis=1))


def _export_panel(viewport):
    panel = QGroupBox("LS-DYNA export", viewport)
    panel.setStyleSheet(
        "QGroupBox { background:#eef2f6; border:1px solid #c7d0da; border-radius: 4px; margin-top: 8px; }"
        "QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }"
    )
    layout = QVBoxLayout(panel)
    file_row = QHBoxLayout()
    file_row.addWidget(QLabel("Target mesh"))
    file_row.addWidget(_combo(["facade_quads.k"], "facade_quads.k", 180))
    file_row.addWidget(QPushButton("Write loads.k"))
    file_row.addStretch(1)
    layout.addLayout(file_row)
    table = QTableWidget(2, 4)
    table.setHorizontalHeaderLabels(["Time [s]", "Source [N]", "Exported [N]", "Difference [N]"])
    table.verticalHeader().setVisible(False)
    table.setTextElideMode(Qt.ElideNone)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
    table.verticalHeader().setDefaultSectionSize(28)
    for index, width in enumerate((90, 210, 210, 160)):
        table.setColumnWidth(index, width)
    values = (
        ("0.001", "1240, -80, 18600", "1240, -80, 18600", "0, 0, 0"),
        ("0.002", "980, -40, 14200", "980, -40, 14150", "0, 0, -50"),
    )
    for row, items in enumerate(values):
        for column, text in enumerate(items):
            table.setItem(row, column, QTableWidgetItem(text))
    table.setFixedHeight(118)
    layout.addWidget(table)
    panel.setGeometry(16, viewport.height() - 220, min(720, viewport.width() - 40), 206)
    panel.show()
    panel.raise_()
    return panel


def _caption_page(path, caption):
    image = Image.open(path).convert("RGB")
    margin = 28
    lines = []
    words = caption.split()
    line = ""
    for word in words:
        trial = word if not line else line + " " + word
        if FONT.getlength(trial) < image.width - 2 * margin:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    bar = 24 + 30 * len(lines)
    page = Image.new("RGB", (image.width, image.height + bar), "white")
    page.paste(image, (0, 0))
    draw = ImageDraw.Draw(page)
    y = image.height + 12
    for text in lines:
        draw.text((margin, y), text, fill="#1c1c1c", font=FONT)
        y += 30
    return page


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    window = BlastFoamApp()
    disable_cfd_actions(window)
    window.show()
    _pump(app, 12)

    validation = window.tab_validation
    window.tabs.setCurrentWidget(validation)
    validation.combo_mode.setCurrentText("Remap Validation")
    _pump(app, 6)
    _draw_remap(validation)
    _pump(app, 8)
    validation.plot_canvas.draw()
    remap_path = _save_pix(_grab(window), "remap_validation.png")

    history = window.tab_time_history
    window.tabs.setCurrentWidget(history)
    _pump(app, 6)
    _draw_opening(history)
    _pump(app, 4)
    history.canvas.draw()
    _pump(app, 4)
    history_pix = _grab(window)
    hx, hy, hw, hh, _ratio = _widget_rect(history.canvas, window)
    history_crop = history_pix.copy(hx, hy, hw, hh)
    opening_path = _save_pix(history_crop, "relief_opening_history.png")

    general = window.tab_3d
    window.tabs.setCurrentWidget(general)
    _pump(app, 10)
    boundaries = next(
        box for box in general._tab_model.findChildren(QGroupBox)
        if box.title() == "Boundaries" and box.parent() is general._tab_model
    )
    panel = _relief_panel(general)
    _pump(app, 4)
    scroll = general._left_setup_scroll
    top = boundaries.mapTo(scroll.widget(), QPoint(0, 0))
    scroll.verticalScrollBar().setValue(max(0, top.y() - 6))
    scroll.horizontalScrollBar().setValue(0)
    _pump(app, 6)
    frame = general.viewer.plotter_frame
    _x, _y, width, height, ratio = _widget_rect(frame, window)
    preview = _preview_image(max(int(width / ratio), 400), max(int(height / ratio), 300))
    relief_pix = _grab(window)
    _paste(relief_pix, preview, _widget_rect(frame, window))
    relief_path = _save_pix(relief_pix, "relief_panel.png")

    scroll.verticalScrollBar().setValue(0)
    scroll.horizontalScrollBar().setValue(0)
    viewport, _export = _surface_bar(general)
    _pump(app, 6)
    wall = _with_scale(
        _wall_image(max(int(width / ratio), 400), max(int(height / ratio), 300)),
        max(int(height / ratio), 300),
    )
    surface_pix = _grab(window)
    _paste(surface_pix, wall, _widget_rect(frame, window))
    surface_path = _save_pix(surface_pix, "surface_loads.png")

    export_panel = _export_panel(viewport)
    _pump(app, 4)
    export_pix = _grab(window)
    _paste(export_pix, wall, _widget_rect(frame, window))
    panel_pix = export_panel.grab()
    panel_image = _qimage_array(panel_pix)
    _paste(export_pix, panel_image, _widget_rect(export_panel, window))
    ex, ey, ew, eh, _ratio = _widget_rect(export_panel, window)
    pad = int(24 * ratio)
    export_crop = export_pix.copy(
        max(0, ex - pad),
        max(0, ey - pad),
        min(export_pix.width() - max(0, ex - pad), ew + 2 * pad),
        min(export_pix.height() - max(0, ey - pad), eh + 2 * pad),
    )
    export_path = _save_pix(export_crop, "surface_loads_export.png")

    captions = {
        remap_path: (
            "Validation & Verification, Remap Validation. The graph is the main element. "
            "The row selects the handoff, the graph, and the quantity. Direction is shown "
            "for a ray profile and hidden for a cumulative integral over the common mapped "
            "volume. Source · 1D is solid and Destination · 2D is dashed. The curves, times, "
            "and conservation numbers are illustrative review data, not a solver result."
        ),
        surface_path: (
            "General 3D, the existing results view. The viewport keeps most of the window. "
            "The selected surface is the maxX wall, and the map is peak reflected overpressure "
            "in kPa. The same quantity selector switches to positive-phase impulse or to the "
            "resultant-force history, which replaces this view. Export to LS-DYNA is the entry "
            "to the transfer check. The map is illustrative."
        ),
        relief_path: (
            "General 3D, Model Setup. Relief panel is expanded under Boundaries and can collapse. "
            "The choice is the quantity the installed solver compares with pBurst, in Pa: the "
            "higher pressure on either side, or the pressure difference across the panel. "
            "Partial opening is the supported partial-burst option. The opening mark is on the "
            "Time History Viewer crop."
        ),
        export_path: (
            "The LS-DYNA export state opened from the button on the General 3D results view. "
            "It selects the target structural mesh, writes loads.k, and shows the transfer check "
            "in the same force components. These rows are illustrative. The deck was not run in LS-DYNA."
        ),
        opening_path: (
            "Time History Viewer, the existing pressure-history plot. The vertical line is the "
            "recorded opening time. This history is illustrative review data, not a solved panel."
        ),
    }
    pages = [_caption_page(path, captions[path]) for path in (
        remap_path, surface_path, relief_path, export_path, opening_path
    )]
    pdf_path = os.path.join(OUT, "ggui_appearance_review.pdf")
    pages[0].save(pdf_path, "PDF", resolution=110.0, save_all=True, append_images=pages[1:])
    print("WROTE", remap_path)
    print("WROTE", surface_path)
    print("WROTE", relief_path)
    print("WROTE", export_path)
    print("WROTE", opening_path)
    print("WROTE", pdf_path)
    window.close()


if __name__ == "__main__":
    main()
