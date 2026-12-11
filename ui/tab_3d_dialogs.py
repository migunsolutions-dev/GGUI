"""Modal dialogs opened from the 3D general tab.

Functions take the tab instance and write the same tab attributes the
original TabGeneral3D methods wrote.
"""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from charge_seed_plan import SEED_MODE_AUTO, SEED_MODE_MANUAL, SEED_MODE_OFF

try:
    from bf_option_discovery import (
        get_activation_options,
        get_decomposition_method_options,
        get_thermo_options,
    )
except ImportError:
    def get_activation_options(loaded_tokens=None):
        return list(loaded_tokens or []) + ["pressureBased", "none"]

    def get_thermo_options(loaded_tokens=None):
        return list(loaded_tokens or []) + ["eConst", "ePolynomial"]

    def get_decomposition_method_options(loaded_tokens=None):
        return list(loaded_tokens or []) + ["scotch", "simple", "hierarchical", "manual"]


def _open_custom_material_dialog(tab):
    d = QDialog(tab)
    d.setWindowTitle("Custom Material — JWL Parameters")
    layout = QVBoxLayout(d)
    form = QFormLayout()
    custom = tab.materials_db["Custom"]
    spin_rho = QDoubleSpinBox(); spin_rho.setRange(100, 1e4); spin_rho.setValue(custom["rho"]); spin_rho.setDecimals(0)
    spin_E0 = QDoubleSpinBox(); spin_E0.setRange(1e5, 1e8); spin_E0.setValue(custom["energy"]); spin_E0.setDecimals(2); spin_E0.setSingleStep(1e5)
    spin_A = QDoubleSpinBox(); spin_A.setRange(1e8, 1e12); spin_A.setValue(custom["A"]); spin_A.setDecimals(2); spin_A.setSingleStep(1e9)
    spin_B = QDoubleSpinBox(); spin_B.setRange(1e6, 1e12); spin_B.setValue(custom["B"]); spin_B.setDecimals(2); spin_B.setSingleStep(1e8)
    spin_R1 = QDoubleSpinBox(); spin_R1.setRange(1, 10); spin_R1.setValue(custom["R1"]); spin_R1.setDecimals(2)
    spin_R2 = QDoubleSpinBox(); spin_R2.setRange(0.1, 5); spin_R2.setValue(custom["R2"]); spin_R2.setDecimals(2)
    spin_omega = QDoubleSpinBox(); spin_omega.setRange(0.1, 1); spin_omega.setValue(custom["omega"]); spin_omega.setDecimals(2)
    form.addRow("Density ρ [kg/m³]", spin_rho)
    form.addRow("Energy E0 [J/kg]", spin_E0)
    form.addRow("JWL A [Pa]", spin_A)
    form.addRow("JWL B [Pa]", spin_B)
    form.addRow("JWL R1", spin_R1)
    form.addRow("JWL R2", spin_R2)
    form.addRow("JWL ω", spin_omega)
    layout.addLayout(form)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
    layout.addWidget(bb)
    if d.exec_() == QDialog.Accepted:
        tab.materials_db["Custom"] = {
            "rho": spin_rho.value(), "energy": spin_E0.value(),
            "A": spin_A.value(), "B": spin_B.value(),
            "R1": spin_R1.value(), "R2": spin_R2.value(), "omega": spin_omega.value(),
        }
        tab._on_material_changed("Custom")
        tab._update_preview()


def _open_mesh_properties_dialog(tab):
    """Mesh Properties…: AMR + Obstacle tab and Geometry & Mesh Quality tab."""
    d = QDialog(tab)
    d.setWindowTitle("Mesh Properties…")
    layout = QVBoxLayout(d)
    tabs = QTabWidget()

    # Tab 0: AMR & Obstacle refine
    tab0 = QWidget()
    v0 = QVBoxLayout(tab0)
    scroll0 = QScrollArea()
    scroll0.setWidgetResizable(True)
    inner0 = QWidget()
    v = QVBoxLayout(inner0)

    # Buffer layers (setFieldsDict) – advanced
    grp_buf = QGroupBox("Advanced (setFieldsDict)")
    f_buf = QFormLayout(grp_buf)
    spin_buf_setfields = QSpinBox()
    spin_buf_setfields.setRange(0, 20)
    spin_buf_setfields.setValue(getattr(tab, "_buffer_layers", 5))
    spin_buf_setfields.setToolTip("nBufferLayers in setFieldsDict. Default 5.")
    f_buf.addRow("Buffer layers (setFields)", spin_buf_setfields)
    f_buf.addRow("", QLabel("nBufferLayers for charge/refinement regions (default: 5)."))
    cap_hint = QLabel(
        "Charge capture radius is used only to seed the explosive on a coarse base mesh "
        "(setRefinedFields backup region). It is not the physical charge radius and must not "
        "be treated as a large initial refinement bubble unless you also enlarge outer transition "
        "or AMR settings explicitly."
    )
    cap_hint.setWordWrap(True)
    f_buf.addRow(cap_hint)
    rad_cap_auto = QRadioButton("Auto charge capture radius")
    rad_cap_manual = QRadioButton("Manual charge capture radius [m]")
    cap_mode = str(getattr(tab, "_charge_capture_mode", "auto") or "auto").lower()
    if cap_mode == "manual":
        rad_cap_manual.setChecked(True)
    else:
        rad_cap_auto.setChecked(True)
    bg_cap = QButtonGroup(d)
    bg_cap.addButton(rad_cap_auto)
    bg_cap.addButton(rad_cap_manual)
    cap_mode_row = QWidget()
    cap_mode_h = QHBoxLayout(cap_mode_row)
    cap_mode_h.setContentsMargins(0, 0, 0, 0)
    cap_mode_h.addWidget(rad_cap_auto)
    cap_mode_h.addWidget(rad_cap_manual)
    cap_mode_h.addStretch()
    f_buf.addRow("Capture mode", cap_mode_row)
    spin_cap_factor = QDoubleSpinBox()
    spin_cap_factor.setRange(0.01, 20.0)
    spin_cap_factor.setDecimals(4)
    spin_cap_factor.setSingleStep(0.05)
    _ccf_dlg = getattr(tab, "_charge_capture_factor", None)
    spin_cap_factor.setValue(float(1.0 if _ccf_dlg is None else _ccf_dlg))
    spin_cap_factor.setToolTip(
        "Auto mode: R_capture = max(1.05·R_charge, 0.5·√(dx²+dy²+dz²)·factor). "
        "Uniform base mesh uses dx = dy = dz = Cell Size."
    )
    f_buf.addRow("Charge capture factor (auto)", spin_cap_factor)
    spin_cap_radius = QDoubleSpinBox()
    spin_cap_radius.setRange(1e-6, 1000.0)
    spin_cap_radius.setDecimals(8)
    spin_cap_radius.setSingleStep(0.01)
    _mrad_dlg = getattr(tab, "_charge_capture_radius_manual", None)
    spin_cap_radius.setValue(float(0.2 if _mrad_dlg is None else _mrad_dlg))
    spin_cap_radius.setToolTip("Manual mode: exact radius written to setFieldsDict backup { radius ... } — no hidden minimum.")
    f_buf.addRow("Capture radius (manual)", spin_cap_radius)

    def _refresh_cap_ctrls() -> None:
        manual_on = rad_cap_manual.isChecked()
        spin_cap_radius.setEnabled(manual_on)
        spin_cap_factor.setEnabled(not manual_on)

    _refresh_cap_ctrls()
    rad_cap_auto.toggled.connect(lambda _v: _refresh_cap_ctrls())
    rad_cap_manual.toggled.connect(lambda _v: _refresh_cap_ctrls())
    v.addWidget(grp_buf)

    grp_transition = QGroupBox("Initial dense / transition (charge outer shell)")
    f_tr = QFormLayout(grp_transition)
    spin_out_extent = QDoubleSpinBox()
    spin_out_extent.setRange(0.0, 1e6)
    spin_out_extent.setDecimals(6)
    spin_out_extent.setSingleStep(0.01)
    _oe = getattr(tab, "_outside_extent", None)
    spin_out_extent.setValue(0.0 if _oe is None else float(_oe))
    spin_out_extent.setToolTip("Physical thickness [m] added to the charge surface for chargeRefineOuter / outsideShell. "
                               "0 = Auto (legacy bubble_radius_factor + transition band; see case_init_mode.json).")
    f_tr.addRow("Outside extent (0 = Auto) [m]", spin_out_extent)
    f_tr.addRow("", QLabel("Does not set charge capture radius. Transition shape follows charge geometry (sphere / cylinder / box)."))
    v.addWidget(grp_transition)

    # Charge seed / outer band (relocated from main Charge Properties)
    grp_charge_seed = QGroupBox("Charge seed / outer band (Advanced)")
    f_seed_adv = QFormLayout(grp_charge_seed)
    combo_seed_mode = QComboBox()
    combo_seed_mode.addItems([SEED_MODE_AUTO, SEED_MODE_MANUAL, SEED_MODE_OFF])
    combo_seed_mode.setCurrentText(tab.combo_charge_seed_mode.currentText())
    combo_seed_mode.setToolTip(tab.combo_charge_seed_mode.toolTip())
    combo_seed_mode.setEnabled(tab.combo_charge_seed_mode.isEnabled())
    f_seed_adv.addRow("Seed mode", combo_seed_mode)
    spin_seed_target = QSpinBox()
    spin_seed_target.setRange(tab.spin_charge_seed_target.minimum(), tab.spin_charge_seed_target.maximum())
    spin_seed_target.setValue(tab.spin_charge_seed_target.value())
    spin_seed_target.setToolTip(tab.spin_charge_seed_target.toolTip())
    spin_seed_target.setEnabled(tab.spin_charge_seed_target.isEnabled())
    f_seed_adv.addRow("Target cells", spin_seed_target)
    spin_seed_inside = QSpinBox()
    spin_seed_inside.setRange(tab.spin_charge_refine.minimum(), tab.spin_charge_refine.maximum())
    spin_seed_inside.setValue(tab.spin_charge_refine.value())
    spin_seed_inside.setToolTip(tab.spin_charge_refine.toolTip())
    f_seed_adv.addRow("Manual seed level", spin_seed_inside)
    chk_outer_enable = QCheckBox("Startup outer region")
    chk_outer_enable.setChecked(tab.chk_charge_outer_enable.isChecked())
    chk_outer_enable.setToolTip(tab.chk_charge_outer_enable.toolTip())
    chk_outer_enable.setEnabled(tab.chk_charge_outer_enable.isEnabled())
    f_seed_adv.addRow(chk_outer_enable)
    spin_out_level = QSpinBox()
    spin_out_level.setRange(tab.spin_charge_outer_level.minimum(), tab.spin_charge_outer_level.maximum())
    spin_out_level.setValue(tab.spin_charge_outer_level.value())
    spin_out_level.setToolTip(tab.spin_charge_outer_level.toolTip())
    f_seed_adv.addRow("Outer level", spin_out_level)
    spin_trans = QSpinBox()
    spin_trans.setRange(tab.spin_transition_cells.minimum(), tab.spin_transition_cells.maximum())
    spin_trans.setValue(tab.spin_transition_cells.value())
    spin_trans.setToolTip(
        "Global nCellsBetweenLevels used by snappyHexMesh. Controls grading "
        "between refinement levels; it does not change outer-region physical extent."
    )
    spin_trans.setEnabled(tab.spin_transition_cells.isEnabled())
    f_seed_adv.addRow("Snappy cells between levels", spin_trans)
    tip_trans = QLabel(
        "Snappy cells between levels sets global nCellsBetweenLevels for grading "
        "between refinement levels; it does not change outer-region size in metres."
    )
    tip_trans.setWordWrap(True)
    f_seed_adv.addRow(tip_trans)
    hint_seed = QLabel(
        "Fixed Mesh disables seed application at initialize (mode is left unchanged). "
        "Manual seed level is used only when Seed mode = Manual."
    )
    hint_seed.setWordWrap(True)
    f_seed_adv.addRow(hint_seed)

    def _refresh_seed_adv_enabled() -> None:
        dyn = tab.rad_dyn_mesh.isChecked() and tab.rad_dyn_mesh.isEnabled()
        mode = combo_seed_mode.currentText()
        combo_seed_mode.setEnabled(dyn)
        spin_seed_target.setEnabled(dyn and mode == SEED_MODE_AUTO)
        spin_seed_inside.setEnabled(dyn and mode == SEED_MODE_MANUAL)
        chk_outer_enable.setEnabled(dyn)
        spin_out_level.setEnabled(dyn and chk_outer_enable.isChecked())
        spin_trans.setEnabled(dyn)

    _refresh_seed_adv_enabled()
    combo_seed_mode.currentTextChanged.connect(lambda _t: _refresh_seed_adv_enabled())
    chk_outer_enable.toggled.connect(lambda _v: _refresh_seed_adv_enabled())
    v.addWidget(grp_charge_seed)

    # Group: Dyn Refine (AMR) – only core controls
    grp_amr = QGroupBox("Dyn Refine (AMR)")
    f_amr = QFormLayout(grp_amr)
    spin_ref_int = QSpinBox()
    spin_ref_int.setRange(1, 100)
    spin_ref_int.setValue(tab._refine_interval)
    f_amr.addRow("Refine Interval", spin_ref_int)
    f_amr.addRow("", QLabel("How often to refine (building3D: 3)."))
    spin_lower = QDoubleSpinBox()
    spin_lower.setRange(0.01, 1.0)
    spin_lower.setValue(tab._lower_refine_threshold)
    spin_lower.setDecimals(3)
    f_amr.addRow("Refine Threshold", spin_lower)
    f_amr.addRow("", QLabel("lowerRefineLevel: refine field in range (building3D: 0.1)."))
    spin_unref = QDoubleSpinBox()
    spin_unref.setRange(0.01, 20.0)
    spin_unref.setValue(tab._unrefine_threshold)
    spin_unref.setDecimals(3)
    f_amr.addRow("Unrefine Threshold", spin_unref)
    f_amr.addRow("", QLabel("unrefineLevel: if value &lt; this, unrefine (building3D: 0.1)."))
    spin_amr_max = QSpinBox()
    spin_amr_max.setRange(0, 10)
    spin_amr_max.setValue(int(getattr(tab, "_dyn_refine_max", tab.spin_refine_max.value())))
    f_amr.addRow("Max Refinement (AMR)", spin_amr_max)
    f_amr.addRow("", QLabel("maxRefinement in dynamicMeshDict (building3D: 1)."))
    spin_dyn_max_cells = QSpinBox()
    spin_dyn_max_cells.setRange(1_000, 2_000_000_000)
    spin_dyn_max_cells.setSingleStep(100_000)
    spin_dyn_max_cells.setValue(int(getattr(tab, "_dynamic_max_cells", 200000000)))
    f_amr.addRow("Max cells (maxCells)", spin_dyn_max_cells)
    spin_begin_unref = QDoubleSpinBox()
    spin_begin_unref.setRange(-1.0, 1.0e12)
    spin_begin_unref.setDecimals(8)
    spin_begin_unref.setSpecialValueText("(omit)")
    _bu = getattr(tab, "_begin_unrefine", None)
    spin_begin_unref.setValue(-1.0 if _bu is None else float(_bu))
    f_amr.addRow("beginUnrefine (time)", spin_begin_unref)
    spin_upper_ref = QDoubleSpinBox()
    spin_upper_ref.setRange(-1.0, 1.0e6)
    spin_upper_ref.setDecimals(6)
    spin_upper_ref.setSpecialValueText("(omit)")
    _ur = getattr(tab, "_upper_refine_level", None)
    spin_upper_ref.setValue(-1.0 if _ur is None else float(_ur))
    f_amr.addRow("upperRefineLevel", spin_upper_ref)
    spin_upper_ur = QDoubleSpinBox()
    spin_upper_ur.setRange(-1.0, 1.0e6)
    spin_upper_ur.setDecimals(6)
    spin_upper_ur.setSpecialValueText("(omit)")
    _uur = getattr(tab, "_upper_unrefine_level", None)
    spin_upper_ur.setValue(-1.0 if _uur is None else float(_uur))
    f_amr.addRow("upperUnrefineLevel", spin_upper_ur)
    chk_bal = QCheckBox()
    chk_bal.setChecked(bool(getattr(tab, "_enable_balancing", False)))
    f_amr.addRow("Enable load balancing", chk_bal)
    spin_bal_int = QSpinBox()
    spin_bal_int.setRange(0, 1_000_000)
    _bi = getattr(tab, "_balance_interval", None)
    spin_bal_int.setValue(0 if _bi is None else int(_bi))
    spin_bal_int.setToolTip("Written inside loadBalance { balanceInterval ... } when load balancing is on. 0 = omit.")
    f_amr.addRow("balanceInterval (0 = omit)", spin_bal_int)
    combo_refine_indicator = QComboBox()
    combo_refine_indicator.addItem("densityGradient", "densityGradient")
    combo_refine_indicator.addItem("scaledDelta (pressure p)", "scaledDelta_p")
    cur_ri = str(getattr(tab, "_refine_indicator_field", "densityGradient") or "densityGradient")
    if cur_ri.strip().lower() in ("pressuregradient", "pressure", "scaleddelta_p", "scaleddelta"):
        combo_refine_indicator.setCurrentIndex(1)
    else:
        combo_refine_indicator.setCurrentIndex(0)
    f_amr.addRow("AMR error estimator", combo_refine_indicator)
    f_amr.addRow("", QLabel("densityGradient = default blast AMR. Pressure mode uses OpenFOAM scaledDelta on field p (not bare pressureGradient)."))
    v.addWidget(grp_amr)

    # Seeding and Initiation
    grp_seed = QGroupBox("Seeding and Initiation")
    f_seed = QFormLayout(grp_seed)
    ign_row = QWidget()
    ign_h = QHBoxLayout(ign_row)
    ign_h.setContentsMargins(0, 0, 0, 0)
    chk_ign_manual = QCheckBox()
    chk_ign_manual.setChecked(bool(getattr(tab, "_ignition_radius_manual", False)))
    lbl_ign_radius = QLabel("Ignition radius")
    spin_ign_radius = QDoubleSpinBox()
    spin_ign_radius.setRange(1e-4, 1.0)
    spin_ign_radius.setDecimals(6)
    spin_ign_radius.setSingleStep(0.001)
    auto_ign = 0.05
    if getattr(tab, "_ignition_radius", None) is not None:
        auto_ign = float(tab._ignition_radius)
    spin_ign_radius.setValue(auto_ign)
    def _update_ign_row_style() -> None:
        manual = chk_ign_manual.isChecked()
        lbl_ign_radius.setStyleSheet("color: black;" if manual else "color: gray;")
        spin_ign_radius.setEnabled(manual)
    _update_ign_row_style()
    chk_ign_manual.toggled.connect(lambda _v: _update_ign_row_style())
    ign_h.addWidget(chk_ign_manual)
    ign_h.addWidget(lbl_ign_radius)
    ign_h.addWidget(spin_ign_radius)
    ign_h.addStretch()
    f_seed.addRow(ign_row)
    v.addWidget(grp_seed)

    # Group: Obstacle refine – Advanced
    grp_obs = QGroupBox("Obstacle refine – Advanced")
    f_obs = QFormLayout(grp_obs)
    spin_fa = QSpinBox()
    spin_fa.setRange(30, 180)
    spin_fa.setValue(getattr(tab, "_obstacle_feature_angle", 120))
    f_obs.addRow("Feature angle", spin_fa)
    f_obs.addRow("", QLabel("surfaceFeaturesDict includedAngle (building3D: 120)."))
    spin_cbl = QSpinBox()
    spin_cbl.setRange(1, 10)
    spin_cbl.setValue(getattr(tab, "_obstacle_cells_between_levels", 2))
    f_obs.addRow("Cells between levels", spin_cbl)
    f_obs.addRow("", QLabel("snappy nCellsBetweenLevels (building3D: 2)."))
    spin_snap = QSpinBox()
    spin_snap.setRange(1, 500)
    spin_snap.setValue(getattr(tab, "_obstacle_snap_iter", 100))
    f_obs.addRow("Snap iterations", spin_snap)
    f_obs.addRow("", QLabel("snappy nSolveIter (building3D: 100)."))
    spin_fsnap = QSpinBox()
    spin_fsnap.setRange(1, 100)
    spin_fsnap.setValue(getattr(tab, "_obstacle_feature_snap_iter", 15))
    f_obs.addRow("Feature snap iterations", spin_fsnap)
    f_obs.addRow("", QLabel("snappy nFeatureSnapIter (building3D: 15)."))
    v.addWidget(grp_obs)

    # Metrics (Estimated; no runtime updates)
    grp_metrics = QGroupBox("Metrics")
    f_met = QFormLayout(grp_metrics)
    nx = max(1, int((tab.sx2.value() - tab.sx1.value()) / max(1e-9, tab.scell.value())))
    ny = max(1, int((tab.sy2.value() - tab.sy1.value()) / max(1e-9, tab.scell.value())))
    nz = max(1, int((tab.sz2.value() - tab.sz1.value()) / max(1e-9, tab.scell.value())))
    domain_cells = nx * ny * nz
    f_met.addRow("Domain (no refinement): total cells", QLabel(f"{domain_cells:,} (Estimated)"))
    v.addWidget(grp_metrics)

    scroll0.setWidget(inner0)
    v0.addWidget(scroll0)
    tabs.addTab(tab0, "AMR & Obstacle")

    # Tab 1: Geometry & Mesh Quality (snap + castellated + meshQualityControls)
    tab1 = QWidget()
    scroll1 = QScrollArea()
    scroll1.setWidgetResizable(True)
    inner1 = QWidget()
    v1 = QVBoxLayout(inner1)

    def _mesh_row(lbl_bold: str, desc: str, ctrl):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        left = QVBoxLayout()
        lbl = QLabel(lbl_bold)
        lbl.setStyleSheet("font-weight: bold;")
        left.addWidget(lbl)
        left.addWidget(QLabel(desc))
        h.addLayout(left)
        h.addWidget(ctrl, 0, Qt.AlignRight)
        return w

    f_geom = QFormLayout()
    spin_inc = QSpinBox()
    spin_inc.setRange(10, 180)
    spin_inc.setValue(getattr(tab, "_mesh_included_angle", None) or getattr(tab, "_obstacle_feature_angle", 120))
    f_geom.addRow(_mesh_row("Included angle (deg)", "Edges with angle below this count as features (surfaceFeaturesDict).", spin_inc))
    spin_nsmooth = QSpinBox()
    spin_nsmooth.setRange(0, 20)
    spin_nsmooth.setValue(3 if getattr(tab, "_mesh_n_smooth_patch", None) is None else tab._mesh_n_smooth_patch)
    f_geom.addRow(_mesh_row("Patch smoothing iterations", "nSmoothPatch in snapControls.", spin_nsmooth))
    spin_tol = QDoubleSpinBox()
    spin_tol.setRange(0.01, 10.0)
    spin_tol.setValue(1.0 if getattr(tab, "_mesh_snap_tolerance", None) is None else tab._mesh_snap_tolerance)
    f_geom.addRow(_mesh_row("Snap tolerance", "tolerance in snapControls.", spin_tol))
    spin_nsolve = QSpinBox()
    spin_nsolve.setRange(1, 500)
    spin_nsolve.setValue(getattr(tab, "_mesh_n_solve_iter", None) or getattr(tab, "_obstacle_snap_iter", 100))
    f_geom.addRow(_mesh_row("Solve iterations", "nSolveIter in snapControls.", spin_nsolve))
    spin_nrelax = QSpinBox()
    spin_nrelax.setRange(1, 100)
    spin_nrelax.setValue(10 if getattr(tab, "_mesh_n_relax_iter", None) is None else tab._mesh_n_relax_iter)
    f_geom.addRow(_mesh_row("Relax iterations", "nRelaxIter in snapControls.", spin_nrelax))
    spin_nfeat = QSpinBox()
    spin_nfeat.setRange(1, 100)
    spin_nfeat.setValue(getattr(tab, "_mesh_n_feature_snap_iter", None) or getattr(tab, "_obstacle_feature_snap_iter", 15))
    f_geom.addRow(_mesh_row("Feature snap iterations", "nFeatureSnapIter in snapControls.", spin_nfeat))
    chk_explicit = QCheckBox()
    chk_explicit.setChecked(False if getattr(tab, "_mesh_explicit_feature_snap", None) is None else tab._mesh_explicit_feature_snap)
    f_geom.addRow(_mesh_row("Explicit feature snapping", "explicitFeatureSnap in snapControls.", chk_explicit))
    chk_implicit = QCheckBox()
    chk_implicit.setChecked(True if getattr(tab, "_mesh_implicit_feature_snap", None) is None else tab._mesh_implicit_feature_snap)
    f_geom.addRow(_mesh_row("Implicit feature snapping", "implicitFeatureSnap in snapControls.", chk_implicit))
    chk_multi = QCheckBox()
    chk_multi.setChecked(False if getattr(tab, "_mesh_multi_region_feature_snap", None) is None else tab._mesh_multi_region_feature_snap)
    f_geom.addRow(_mesh_row("Multi-region feature snapping", "multiRegionFeatureSnap in snapControls.", chk_multi))
    spin_cbl_m = QSpinBox()
    spin_cbl_m.setRange(1, 10)
    spin_cbl_m.setValue(getattr(tab, "_mesh_n_cells_between_levels", None) or getattr(tab, "_obstacle_cells_between_levels", 2))
    f_geom.addRow(_mesh_row("Cells between refinement levels", "nCellsBetweenLevels in castellatedMeshControls.", spin_cbl_m))
    spin_resolve = QSpinBox()
    spin_resolve.setRange(5, 180)
    spin_resolve.setValue(getattr(tab, "_mesh_resolve_feature_angle", None) or getattr(tab, "_obstacle_feature_angle", 30))
    f_geom.addRow(_mesh_row("Feature resolve angle (deg)", "resolveFeatureAngle in castellatedMeshControls.", spin_resolve))
    spin_nonortho = QDoubleSpinBox()
    spin_nonortho.setRange(0, 180)
    spin_nonortho.setValue(65 if getattr(tab, "_mesh_max_non_ortho", None) is None else tab._mesh_max_non_ortho)
    f_geom.addRow(_mesh_row("Max non-orthogonality", "meshQualityControls maxNonOrtho.", spin_nonortho))
    spin_bskew = QDoubleSpinBox()
    spin_bskew.setValue(20 if getattr(tab, "_mesh_max_boundary_skewness", None) is None else tab._mesh_max_boundary_skewness)
    f_geom.addRow(_mesh_row("Max boundary skewness", "meshQualityControls maxBoundarySkewness.", spin_bskew))
    spin_iskew = QDoubleSpinBox()
    spin_iskew.setValue(4 if getattr(tab, "_mesh_max_internal_skewness", None) is None else tab._mesh_max_internal_skewness)
    f_geom.addRow(_mesh_row("Max internal skewness", "meshQualityControls maxInternalSkewness.", spin_iskew))
    spin_concave = QDoubleSpinBox()
    spin_concave.setValue(80 if getattr(tab, "_mesh_max_concave", None) is None else tab._mesh_max_concave)
    f_geom.addRow(_mesh_row("Max concave angle", "meshQualityControls maxConcave.", spin_concave))
    spin_minvol = QDoubleSpinBox()
    spin_minvol.setDecimals(20)
    spin_minvol.setRange(1e-20, 1.0)
    spin_minvol.setSingleStep(1e-13)
    spin_minvol.setValue(1e-13 if getattr(tab, "_mesh_min_vol", None) is None else tab._mesh_min_vol)
    spin_minvol.setToolTip("meshQualityControls minVol. Resolution down to 1e-20 — small values like 1e-13 are preserved.")
    f_geom.addRow(_mesh_row("Minimum cell volume", "meshQualityControls minVol.", spin_minvol))
    spin_mintet = QDoubleSpinBox()
    spin_mintet.setDecimals(20)
    spin_mintet.setRange(1e-20, 1.0)
    spin_mintet.setSingleStep(1e-15)
    spin_mintet.setValue(1e-15 if getattr(tab, "_mesh_min_tet_quality", None) is None else tab._mesh_min_tet_quality)
    spin_mintet.setToolTip("meshQualityControls minTetQuality. Resolution down to 1e-20 — small values like 1e-15 are preserved.")
    f_geom.addRow(_mesh_row("Minimum tet quality", "meshQualityControls minTetQuality.", spin_mintet))
    spin_twist = QDoubleSpinBox()
    spin_twist.setValue(0.02 if getattr(tab, "_mesh_min_twist", None) is None else tab._mesh_min_twist)
    f_geom.addRow(_mesh_row("Minimum twist", "meshQualityControls minTwist.", spin_twist))
    spin_det = QDoubleSpinBox()
    spin_det.setDecimals(4)
    spin_det.setValue(0.001 if getattr(tab, "_mesh_min_determinant", None) is None else tab._mesh_min_determinant)
    f_geom.addRow(_mesh_row("Minimum determinant", "meshQualityControls minDeterminant.", spin_det))
    spin_fw = QDoubleSpinBox()
    spin_fw.setValue(0.05 if getattr(tab, "_mesh_min_face_weight", None) is None else tab._mesh_min_face_weight)
    f_geom.addRow(_mesh_row("Minimum face weight", "meshQualityControls minFaceWeight.", spin_fw))
    spin_vr = QDoubleSpinBox()
    spin_vr.setValue(0.01 if getattr(tab, "_mesh_min_vol_ratio", None) is None else tab._mesh_min_vol_ratio)
    f_geom.addRow(_mesh_row("Minimum volume ratio", "meshQualityControls minVolRatio.", spin_vr))
    spin_nscale = QSpinBox()
    spin_nscale.setRange(0, 20)
    spin_nscale.setValue(4 if getattr(tab, "_mesh_n_smooth_scale", None) is None else tab._mesh_n_smooth_scale)
    f_geom.addRow(_mesh_row("Smoothing scale", "meshQualityControls nSmoothScale.", spin_nscale))
    spin_err = QDoubleSpinBox()
    spin_err.setValue(0.75 if getattr(tab, "_mesh_error_reduction", None) is None else tab._mesh_error_reduction)
    f_geom.addRow(_mesh_row("Error reduction", "meshQualityControls errorReduction.", spin_err))
    spin_relaxed = QDoubleSpinBox()
    spin_relaxed.setRange(0, 180)
    spin_relaxed.setValue(75 if getattr(tab, "_mesh_relaxed_max_non_ortho", None) is None else tab._mesh_relaxed_max_non_ortho)
    f_geom.addRow(_mesh_row("Relaxed max non-orthogonality", "relaxed { maxNonOrtho } in meshQualityControls.", spin_relaxed))
    v1.addLayout(f_geom)
    scroll1.setWidget(inner1)
    v1_outer = QVBoxLayout(tab1)
    v1_outer.addWidget(scroll1)
    tabs.addTab(tab1, "Geometry & Mesh Quality")

    layout.addWidget(tabs)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    layout.addWidget(bb)
    if d.exec_() == QDialog.Accepted:
        tab._buffer_layers = spin_buf_setfields.value()
        tab._charge_capture_mode = "manual" if rad_cap_manual.isChecked() else "auto"
        tab._charge_capture_factor = float(spin_cap_factor.value())
        tab._charge_capture_radius_manual = float(spin_cap_radius.value())
        if tab._charge_capture_mode == "manual":
            tab._charge_backup_radius_override = tab._charge_capture_radius_manual
        else:
            tab._charge_backup_radius_override = None
        tab.combo_charge_seed_mode.setCurrentText(combo_seed_mode.currentText())
        tab.spin_charge_seed_target.setValue(int(spin_seed_target.value()))
        tab.spin_charge_refine.setValue(int(spin_seed_inside.value()))
        tab.chk_charge_outer_enable.setChecked(chk_outer_enable.isChecked())
        tab.spin_charge_outer_level.setValue(int(spin_out_level.value()))
        tab._sync_charge_outer_level_mirrors()
        tab.spin_transition_cells.setValue(int(spin_trans.value()))
        tab._set_provenance_user("transition_cells")
        tab._update_charge_seed_controls_enabled()
        tab._refine_interval = spin_ref_int.value()
        tab._lower_refine_threshold = spin_lower.value()
        tab._unrefine_threshold = spin_unref.value()
        tab._dyn_refine_max = spin_amr_max.value()
        tab.spin_refine_max.setValue(tab._dyn_refine_max)
        tab._dynamic_max_cells = int(spin_dyn_max_cells.value())
        tab._begin_unrefine = None if spin_begin_unref.value() < -0.5 else float(spin_begin_unref.value())
        tab._upper_refine_level = None if spin_upper_ref.value() < -0.5 else float(spin_upper_ref.value())
        tab._upper_unrefine_level = None if spin_upper_ur.value() < -0.5 else float(spin_upper_ur.value())
        tab._enable_balancing = chk_bal.isChecked()
        tab._balance_interval = None if spin_bal_int.value() <= 0 else int(spin_bal_int.value())
        v_oe = float(spin_out_extent.value())
        prev_oe = getattr(tab, "_outside_extent", None)
        tab._outside_extent = None if v_oe <= 0.0 else v_oe
        # Deliberate Outside extent edit invalidates imported outer geometry.
        if prev_oe != tab._outside_extent:
            tab._invalidate_imported_outer_state()
        tab._refine_indicator_field = str(combo_refine_indicator.currentData() or "densityGradient")
        for k in (
            "outside_extent",
            "dynamic_max_cells",
            "begin_unrefine",
            "upper_refine_level",
            "upper_unrefine_level",
            "balance_interval",
            "enable_balancing",
        ):
            tab._set_provenance_user(k)
        tab._ignition_radius_manual = chk_ign_manual.isChecked()
        if tab._ignition_radius_manual:
            tab._ignition_radius = spin_ign_radius.value()
        else:
            tab._ignition_radius = None
        tab._obstacle_feature_angle = spin_fa.value()
        tab._obstacle_cells_between_levels = spin_cbl.value()
        tab._obstacle_snap_iter = spin_snap.value()
        tab._obstacle_feature_snap_iter = spin_fsnap.value()
        tab._mesh_included_angle = spin_inc.value()
        tab._mesh_n_smooth_patch = spin_nsmooth.value()
        tab._mesh_snap_tolerance = spin_tol.value()
        tab._mesh_n_solve_iter = spin_nsolve.value()
        tab._mesh_n_relax_iter = spin_nrelax.value()
        tab._mesh_n_feature_snap_iter = spin_nfeat.value()
        tab._mesh_explicit_feature_snap = chk_explicit.isChecked()
        tab._mesh_implicit_feature_snap = chk_implicit.isChecked()
        tab._mesh_multi_region_feature_snap = chk_multi.isChecked()
        tab._mesh_n_cells_between_levels = spin_cbl_m.value()
        tab._mesh_resolve_feature_angle = spin_resolve.value()
        tab._mesh_max_non_ortho = spin_nonortho.value()
        tab._mesh_max_boundary_skewness = spin_bskew.value()
        tab._mesh_max_internal_skewness = spin_iskew.value()
        tab._mesh_max_concave = spin_concave.value()
        tab._mesh_min_vol = spin_minvol.value()
        tab._mesh_min_tet_quality = spin_mintet.value()
        tab._mesh_min_twist = spin_twist.value()
        tab._mesh_min_determinant = spin_det.value()
        tab._mesh_min_face_weight = spin_fw.value()
        tab._mesh_min_vol_ratio = spin_vr.value()
        tab._mesh_n_smooth_scale = spin_nscale.value()
        tab._mesh_error_reduction = spin_err.value()
        tab._mesh_relaxed_max_non_ortho = spin_relaxed.value()
        for k in ("refine_interval", "lower_refine_threshold", "unrefine_threshold", "refine_indicator_field"):
            tab._set_provenance_user(k)
        for k in ("mesh_included_angle", "mesh_n_smooth_patch", "mesh_snap_tolerance", "mesh_n_solve_iter", "mesh_n_relax_iter", "mesh_n_feature_snap_iter", "mesh_explicit_feature_snap", "mesh_implicit_feature_snap", "mesh_multi_region_feature_snap", "mesh_n_cells_between_levels", "mesh_resolve_feature_angle", "mesh_max_non_ortho", "mesh_max_boundary_skewness", "mesh_max_internal_skewness", "mesh_max_concave", "mesh_min_vol", "mesh_min_tet_quality", "mesh_min_twist", "mesh_min_determinant", "mesh_min_face_weight", "mesh_min_vol_ratio", "mesh_n_smooth_scale", "mesh_error_reduction", "mesh_relaxed_max_non_ortho"):
            tab._set_provenance_user(k)
        tab._update_mesh_plan_display()


def _open_execution_advanced_dialog(tab):
    """Execution / Diagnostics Advanced: run-mode vs verification tradeoffs."""
    d = QDialog(tab)
    d.setWindowTitle("Execution / Diagnostics Advanced")
    layout = QVBoxLayout(d)
    grp_run = QGroupBox("Run mode (speed vs verification)")
    f_run = QFormLayout(grp_run)
    chk_post_proc = QCheckBox()
    chk_post_proc.setChecked(bool(getattr(tab, "_enable_post_processing", False)))
    chk_post_proc.setToolTip(
        "Add controlDict 'functions { impulse; overpressure; fieldMinMax; }'.\n"
        "Useful for downstream analysis (max overpressure, impulse fields), but\n"
        "adds work at every writeTime. Default OFF for faster runs."
    )
    f_run.addRow("Write impulse / overpressure / fieldMinMax", chk_post_proc)
    f_run.addRow(
        "",
        QLabel(
            "OFF = building3D-style fast solver (no postProcess at writeTime).\n"
            "ON = adds 'functions {...}' block; useful for analysis but slower."
        ),
    )
    chk_fast = QCheckBox()
    chk_fast.setChecked(bool(getattr(tab, "_fast_run_mode", True)))
    chk_fast.setToolTip(
        "Fast Allrun: skip optional verification (stage_check / log.stageVerification\n"
        "/ checkMesh / check_internal_patch). check_alpha_c4.sh still gates the\n"
        "solver against 'no mass in domain'. Default ON.\n"
        "Turn OFF only when debugging mesh / charge initialization."
    )
    f_run.addRow("Fast Allrun (skip optional verification)", chk_fast)
    f_run.addRow(
        "",
        QLabel(
            "ON = ~5-8 s saved per run (no stage_check tee, no checkMesh).\n"
            "OFF = full stage logs in log.stageVerification (debugging mode)."
        ),
    )
    layout.addWidget(grp_run)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    layout.addWidget(bb)
    if d.exec_() == QDialog.Accepted:
        tab._enable_post_processing = chk_post_proc.isChecked()
        tab._fast_run_mode = chk_fast.isChecked()


def _open_charge_advanced_dialog(tab):
    """Advanced…: activation model, thermo/energy model (products + air), single dialog."""
    d = QDialog(tab)
    d.setWindowTitle("Advanced (phaseProperties)")
    layout = QVBoxLayout(d)
    f = QFormLayout()
    act_opts = get_activation_options([tab._activation_model_ui] if tab._activation_model_ui else None)
    combo_act = QComboBox()
    combo_act.setEditable(True)
    combo_act.addItems(act_opts)
    combo_act.setCurrentText(tab._activation_model_ui or "pressureBased")
    f.addRow(QLabel("Activation model"), combo_act)
    thermo_opts = get_thermo_options([tab._thermo_model] if tab._thermo_model else None)
    combo_thermo = QComboBox()
    combo_thermo.setEditable(True)
    combo_thermo.addItems(thermo_opts)
    combo_thermo.setCurrentText(tab._thermo_model or "ePolynomial")
    f.addRow(QLabel("Thermodynamics / energy model (products)"), combo_thermo)
    thermo_air_opts = get_thermo_options([tab._thermo_model_air] if tab._thermo_model_air else None)
    combo_thermo_air = QComboBox()
    combo_thermo_air.setEditable(True)
    combo_thermo_air.addItems(thermo_air_opts)
    combo_thermo_air.setCurrentText(tab._thermo_model_air or "eConst")
    f.addRow(QLabel("Thermodynamics (air)"), combo_thermo_air)
    layout.addLayout(f)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    layout.addWidget(bb)
    if d.exec_() == QDialog.Accepted:
        tab._activation_model_ui = combo_act.currentText().strip()
        tab._thermo_model = combo_thermo.currentText().strip()
        tab._thermo_model_air = combo_thermo_air.currentText().strip()
        for k in ("activation_model_ui", "thermo_model", "thermo_model_air"):
            tab._set_provenance_user(k)


def _open_decomposition_dialog(tab):
    """Edit…: decomposition method and coefficients (decomposeParDict)."""
    d = QDialog(tab)
    d.setWindowTitle("Advanced Decomposition")
    layout = QVBoxLayout(d)
    f = QFormLayout()
    method_opts = get_decomposition_method_options([tab._decomposition_method] if tab._decomposition_method else None)
    combo_method = QComboBox()
    combo_method.setEditable(True)
    combo_method.addItems(method_opts)
    combo_method.setCurrentText(tab._decomposition_method or "scotch")
    f.addRow(QLabel("Decomposition method"), combo_method)
    n = getattr(tab, "_decomposition_simple_n", (2, 2, 1)) or (2, 2, 1)
    spin_n1 = QSpinBox()
    spin_n1.setRange(1, 64)
    spin_n1.setValue(n[0])
    spin_n2 = QSpinBox()
    spin_n2.setRange(1, 64)
    spin_n2.setValue(n[1])
    spin_n3 = QSpinBox()
    spin_n3.setRange(1, 64)
    spin_n3.setValue(n[2])
    n_row = QWidget()
    n_h = QHBoxLayout(n_row)
    n_h.setContentsMargins(0, 0, 0, 0)
    n_h.addWidget(QLabel("n (n1 n2 n3)"))
    n_h.addWidget(spin_n1)
    n_h.addWidget(spin_n2)
    n_h.addWidget(spin_n3)
    f.addRow(n_row)
    spin_delta = QDoubleSpinBox()
    spin_delta.setDecimals(4)
    spin_delta.setRange(0.0001, 1.0)
    spin_delta.setValue(getattr(tab, "_decomposition_simple_delta", None) or 0.001)
    f.addRow(QLabel("simpleCoeffs delta"), spin_delta)
    layout.addLayout(f)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    layout.addWidget(bb)
    if d.exec_() == QDialog.Accepted:
        tab._decomposition_method = combo_method.currentText().strip()
        tab._decomposition_simple_n = (spin_n1.value(), spin_n2.value(), spin_n3.value())
        tab._decomposition_simple_delta = spin_delta.value()
        for k in ("decomposition_method", "decomposition_simple_n", "decomposition_simple_delta"):
            tab._set_provenance_user(k)
