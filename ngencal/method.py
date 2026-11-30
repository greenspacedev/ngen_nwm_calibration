"""Method files: the default (method_default.toml) or --method, plus command-line overrides."""

import copy
import hashlib
import json
import tomllib
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent / "method_default.toml"


def load(path: Path | None) -> tuple[dict, str]:
    """(method, source text). A --method file is merged over the default, so it only needs the
    sections and keys it changes; a [*.params.*] table replaces the default's table whole."""
    base = tomllib.loads(DEFAULT.read_text())
    if not path:
        return base, DEFAULT.read_text()
    text = Path(path).read_text()
    return merge(base, tomllib.loads(text)), text


def merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k != "params":
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def fingerprint(m: dict) -> str:
    return hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()[:12]


def to_toml(d: dict, prefix: str = "") -> str:
    """Minimal TOML writer for method/config dicts (scalars, lists, inline tables)."""
    def val(v):
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, (int, float)):
            return repr(v)
        if isinstance(v, str):
            return json.dumps(v)
        if isinstance(v, list):
            return "[" + ", ".join(val(x) for x in v) + "]"
        if isinstance(v, dict):
            return "{ " + ", ".join(f"{k} = {val(x)}" for k, x in v.items()) + " }"
        raise TypeError(type(v))
    lines, tables = [], []
    for k, v in d.items():
        if isinstance(v, dict) and _is_table(v):
            tables.append((k, v))
        else:
            lines.append(f"{k} = {val(v)}")
    out = ""
    if lines:
        out += (f"[{prefix}]\n" if prefix else "") + "\n".join(lines) + "\n\n"
    for k, v in tables:
        out += to_toml(v, f"{prefix}.{k}" if prefix else k)
    return out


def _is_table(v: dict) -> bool:
    """A dict is written as a [table] unless it's a parameter spec (inline table)."""
    return not ("range" in v and all(not isinstance(x, dict) for x in v.values()))
