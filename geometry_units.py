"""STL coordinate conversion shared by preview and solver geometry.

Old projects default to m and retain their saved total scale unchanged.
New imports explicitly choose source units; scale is an additional multiplier.
Offsets always use metres.
"""
import math

LENGTH_UNITS = {"m":1.0, "cm":0.01, "mm":0.001, "in":0.0254}


def stl_scale_to_metres(scale=1.0, units="m"):
    if units not in LENGTH_UNITS:
        raise ValueError("Unknown STL source units: %r" % units)
    value = float(scale) * LENGTH_UNITS[units]
    if not math.isfinite(value) or value <= 0:
        raise ValueError("STL scale must be positive and finite.")
    return value
