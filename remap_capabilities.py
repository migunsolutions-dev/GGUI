"""Explicit remap support gates, independent of Qt and solver execution.

Discovery is not support. Only JWL spherical 1D downstream is implemented.
This module does not establish that a supported source has valid handoff data.
"""
import json
import re
from pathlib import Path
from models import SOURCE_MODEL_JWL, SOURCE_MODEL_IG, normalize_source_model
from completion_1d import COMPLETION_FILENAME

REMAP_2D_TO_3D_SUPPORTED = False


def require_supported_remap(source_dimension, source_model, target_dimension='3D'):
    if str(source_dimension).upper() != '1D':
        raise ValueError(f'{source_dimension} -> {target_dimension} remap is not supported or validated. Only spherical 1D is supported.')
    model=normalize_source_model(source_model)
    if model != SOURCE_MODEL_JWL:
        raise ValueError(f'IG -> {target_dimension} remap is not supported or validated.')


def source_model_for_remap(case_dir):
    """Require model evidence; preserve errors and reject conflicting provenance."""
    root=Path(case_dir)
    evidence=[]
    for name in ('ggui_remap_snapshot_1d.json',COMPLETION_FILENAME):
        path=root/name
        if path.exists():
            try:
                data=json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError) as exc:
                raise ValueError(f'Cannot verify remap source: corrupt {name}.') from exc
            if not isinstance(data,dict):
                raise ValueError(f'Cannot verify remap source: invalid {name}.')
            if data.get('source_model'):
                evidence.append(normalize_source_model(data['source_model']))
    phase=root/'constant/phaseProperties'
    if phase.exists():
        text=phase.read_text(encoding='utf-8')
        text=re.sub(r'/\*.*?\*/|//[^\n]*','',text,flags=re.S)
        if re.search(r'\bequationOfState\s+JWL\s*;',text):
            evidence.append(SOURCE_MODEL_JWL)
        elif re.search(r'\bequationOfState\s+idealGas\s*;',text) and not re.search(r'\bphases\s*\(',text):
            evidence.append(SOURCE_MODEL_IG)
    if not evidence:
        raise ValueError('Cannot verify remap source model; supported JWL source evidence is required.')
    if len(set(evidence)) != 1:
        raise ValueError('Conflicting remap source model evidence; regeneration is blocked.')
    return evidence[0]
