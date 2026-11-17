"""Conservative restart-field checks for the supported native BlastFoam models.

This verifies saved inputs, not solver convergence or physical handoff validity.
ASCII native fields are supported; other formats require explicit support.
"""
from pathlib import Path
import re
from remap_snapshot_1d import _parse_internal_field


class RestartStateError(ValueError):
    pass


def _text(path):
    try:
        value=Path(path).read_text(encoding='utf-8')
    except (OSError, UnicodeError) as exc:
        raise RestartStateError(f'Restart file is missing or unreadable: {path}') from exc
    return re.sub(r'/\*.*?\*/|//[^\n]*','',value,flags=re.S)


def _balanced(text):
    stack=[]
    for token in re.sub(r'"(?:\\.|[^"\\])*"','',text):
        if token in '{(':stack.append(token)
        elif token in '})':
            if not stack or stack.pop()!=('{' if token=='}' else '('):return False
    return not stack


def required_restart_fields(case_dir):
    text=_text(Path(case_dir)/'constant/phaseProperties')
    phases=re.search(r'\bphases\s*\(([^)]*)\)\s*;',text)
    if phases:
        if phases.group(1).split()!=['c4','air'] or not re.search(r'\bequationOfState\s+JWL\s*;',text):
            raise RestartStateError('Restart verification does not support this multiphase model.')
        return ('p','T','U','rho.air','rho.c4','alpha.c4'), True
    if re.search(r'\bequationOfState\s+idealGas\s*;',text):
        return ('p','T','U','rho'), False
    raise RestartStateError('Cannot establish a supported restart field contract from phaseProperties.')


def verify_restart_fields(case_dir, time_dir, *, initial=False):
    required,reactive=required_restart_fields(case_dir)
    if reactive and not initial:required+=('lambda.c4',)
    counts=set()
    for name in required:
        path=Path(time_dir)/name
        text=_text(path)
        if not re.search(r'\bformat\s+ascii\s*;',text):
            raise RestartStateError(f'Restart field {name} is not supported ASCII OpenFOAM data.')
        if not re.search(r'\bobject\s+'+re.escape(name)+r'\s*;',text):
            raise RestartStateError(f'Restart field header does not identify {name}.')
        if not _balanced(text) or not re.search(r'\bboundaryField\s*\{',text):
            raise RestartStateError(f'Restart field {name} is truncated or lacks boundary data.')
        values,uniform=_parse_internal_field(str(path),is_vector=name=='U')
        if values is None and uniform is None:
            raise RestartStateError(f'Restart field {name} has invalid or incomplete internal values.')
        if values is not None:counts.add(len(values))
    if len(counts)>1:
        raise RestartStateError('Restart fields have inconsistent cell counts.')
    if reactive and not initial:
        path=Path(time_dir)/'uniform/detonationPoints.c4'
        text=_text(path)
        if not _balanced(text) or not re.search(r'\bobject\s+detonationPoints\.c4\s*;',text):
            raise RestartStateError('Saved detonation-point state is incomplete.')
        # Native activationModel writes a counted list, including a valid empty list.
        body=text[text.find('}')+1:].strip()
        match=re.fullmatch(r'(\d+)\s*\((.*)\)\s*',body,flags=re.S)
        if not match or len(re.findall(r'\([^()]*\)',match.group(2)))!=int(match.group(1)):
            raise RestartStateError('Saved detonation-point list is incomplete.')
    return required


def verify_selected_restart(case_dir, cores, latest_time):
    """Check exactly the source the execution planner will use; never choose older data."""
    root=Path(case_dir)
    def matching(directory):
        matches=[]
        for path in directory.iterdir():
            try:time=float(path.name)
            except ValueError:continue
            if path.is_dir() and time==latest_time:matches.append(path)
        if len(matches)>1:raise RestartStateError(f'Ambiguous saved-time labels in {directory}.')
        return matches[0] if matches else None
    serial=matching(root)
    processors=sorted(p for p in root.glob('processor[0-9]*') if p.is_dir())
    parallel=[matching(path) for path in processors]
    if cores>1 and parallel and all(parallel):
        selected=parallel
    elif serial is not None:
        selected=[serial]
    elif parallel and all(parallel):
        selected=parallel
    else:
        raise RestartStateError('The selected restart time is incomplete; no older state was selected.')
    for time_dir in selected:
        verify_restart_fields(root,time_dir,initial=latest_time==0)
    return tuple(str(path) for path in selected)
