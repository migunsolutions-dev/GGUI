"""Dump TEST2.vip HDF5 schema without modifying the file."""
from __future__ import annotations

import json
from pathlib import Path

import h5py
import numpy as np

SRC = Path(r"C:\Users\migun\Desktop\1TEST\TEST2.vip")
OUT = Path(r"C:\VIPER_COMPARE\schema")
OUT.mkdir(parents=True, exist_ok=True)


def _to_json(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, np.ndarray):
        if value.dtype.kind in {"S", "O", "U"}:
            return [_to_json(v) for v in value.tolist()]
        return value.tolist()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    return value


def visit(name, obj, rows, gauge_rows):
    if not isinstance(obj, h5py.Dataset):
        return
    item = {
        "path": "/" + name if not name.startswith("/") else name,
        "shape": list(obj.shape),
        "dtype": str(obj.dtype),
        "size": int(obj.size),
    }
    if obj.size <= 64:
        try:
            item["value"] = _to_json(obj[()])
        except Exception as exc:
            item["value_error"] = str(exc)
    key = name.lower()
    if any(
        token in key
        for token in (
            "thloc",
            "gauge",
            "numth",
            "imp",
            "press",
            "pflag",
            "iflag",
            "thout",
            "thname",
            "thlab",
            "record",
        )
    ):
        try:
            item["value"] = _to_json(obj[()])
        except Exception as exc:
            item["value_error"] = str(exc)
        gauge_rows.append(item)
    rows.append(item)


def main() -> None:
    rows = []
    gauge_rows = []
    attrs = {}
    with h5py.File(SRC, "r") as handle:
        attrs = {k: _to_json(v) for k, v in handle.attrs.items()}
        handle.visititems(lambda n, o: visit(n, o, rows, gauge_rows))
    payload = {
        "source": str(SRC),
        "size_bytes": SRC.stat().st_size,
        "root_attrs": attrs,
        "n_datasets": len(rows),
        "gauge_related": gauge_rows,
        "all_datasets": rows,
    }
    (OUT / "test2_schema.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    lines = [
        f"source={SRC}",
        f"n_datasets={len(rows)}",
        "",
        "=== gauge-related ===",
    ]
    for item in gauge_rows:
        lines.append(
            f"{item['path']}  shape={item['shape']} dtype={item['dtype']} value={item.get('value')}"
        )
    (OUT / "test2_schema.txt").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
