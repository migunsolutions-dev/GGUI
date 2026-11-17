"""Generation support is explicit and independent of local model discovery.

Supported means the generator has a complete dictionary contract; it does not
claim engineering validation of arbitrary models or parameter combinations.
"""
from enum import Enum


class ModelStatus(str, Enum):
    DISCOVERED = "discovered"
    SUPPORTED = "supported"
    VALIDATED = "validated"


JWL_3D_MODELS = {
    "eos_model": ("JWL",),
    "activation_model_ui": ("pressureBased",),
    "thermo_model": ("ePolynomial",),
    "thermo_model_air": ("eConst",),
}


def model_status(field, token):
    return ModelStatus.SUPPORTED if token in JWL_3D_MODELS.get(field, ()) else ModelStatus.DISCOVERED


def require_supported_3d_models(inputs):
    for field, allowed in JWL_3D_MODELS.items():
        token = getattr(inputs, field, None)
        if token is None:  # Native defaults, retained for old project loading.
            continue
        if field == "activation_model_ui" and getattr(inputs, "remap_enabled", False):
            if token in ("none", "pressureBased"):
                continue  # Remap explicitly writes none; no new activation physics.
        if token not in allowed:
            raise ValueError("Unsupported generation model %s=%r. Discovery does not establish GGUI support; preserve the source case instead of regenerating its physics." % (field, token))


def configure_model_choices(combo, field):
    """Keep unknown loaded/discovered tokens visible but unavailable for selection."""
    combo.setEditable(False)
    model = combo.model()
    for index in range(combo.count()):
        item = model.item(index)
        if item is not None:
            supported = model_status(field, combo.itemText(index)) == ModelStatus.SUPPORTED
            item.setEnabled(supported)
            item.setToolTip("Supported generation contract" if supported else "Discovered/imported only — generation unsupported")


def required_material_keys(source_model=None):
    from models import normalize_source_model, SOURCE_MODEL_IG
    if normalize_source_model(source_model) == SOURCE_MODEL_IG:
        return ("rho", "energy")
    return ("rho", "energy", "A", "B", "R1", "R2", "omega")
