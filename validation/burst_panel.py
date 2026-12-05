"""Dictionary text for an internal panel using the installed blastFoam burst model.

The installed pressure model (blastFoam burstModels::pressure) bursts a coupled
patch when the value it reads exceeds ``pBurst``. With ``useDelta no`` that
value is the larger of the two side pressures. With ``useDelta yes`` it is the
magnitude of their difference. ``pRef`` is stored by the model and is not
subtracted in the comparison, so this writer does not call the criterion an
overpressure and does not emit ``pRef``.
"""
from __future__ import annotations


def criterion_description(*, use_delta: bool) -> str:
    if use_delta:
        return (
            "Pressure difference. The panel opens when the magnitude of the "
            "pressure jump across it exceeds pBurst. pRef is not subtracted."
        )
    return (
        "Pressure. The panel opens when the larger of the two side pressures "
        "exceeds pBurst. This is not a pressure difference, and pRef is not subtracted."
    )


def create_baffles_dict(
    *,
    zone_name: str,
    p_burst_pa: float,
    partial_burst: bool,
    use_delta: bool,
) -> str:
    if not zone_name or any(ch.isspace() for ch in zone_name):
        raise ValueError("The panel zone name must be one word")
    if not (p_burst_pa > 0.0):
        raise ValueError("pBurst must be a positive pressure in pascals")
    partial = "yes" if partial_burst else "no"
    delta = "yes" if use_delta else "no"
    return "\n".join(
        [
            "internalFacesOnly true;",
            "baffles",
            "{",
            f"    {zone_name}",
            "    {",
            "        type        faceZone;",
            f"        zoneName    {zone_name};",
            "        patchPairs",
            "        {",
            "            type            burstCyclicAMI;",
            "            burstModel      pressure;",
            f"            partialBurst    {partial};",
            f"            pBurst          {p_burst_pa:.8g};",
            f"            useDelta        {delta};",
            "        }",
            "    }",
            "}",
            "",
        ]
    )
