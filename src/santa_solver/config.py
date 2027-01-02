"""Minimal config loading for config/default.yaml + config/search.yaml.

The project intentionally depends only on the standard library, so this
loader parses the subset of YAML those files use: top-level sections,
indented `key: value` pairs, scalars (int/float/bool/str), comments.
If PyYAML happens to be installed it is used instead.
"""
import ast
import re

_SECTION = re.compile(r"^([A-Za-z_][\w-]*):\s*$")
_KV = re.compile(r"^\s+([\w.\-]+):\s*(.*?)\s*$")
_TOPKV = re.compile(r"^([\w.\-]+):\s+(.*?)\s*$")


def _scalar(text):
    if text in ("true", "True"):
        return True
    if text in ("false", "False"):
        return False
    try:
        return ast.literal_eval(text)
    except Exception:
        return text.strip().strip('"').strip("'")


def _minimal_yaml(text):
    out = {}
    section = out
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = _SECTION.match(line)
        if m:
            section = out.setdefault(m.group(1), {})
            continue
        m = _KV.match(line) or _TOPKV.match(line)
        if m:
            section[m.group(1)] = _scalar(m.group(2))
    return out


def load_config(path):
    """Load a YAML config file -> nested dict (see module docstring)."""
    text = open(path, encoding="utf-8").read()
    try:
        import yaml  # optional dependency
        data = yaml.safe_load(text)
        return data or {}
    except ImportError:
        return _minimal_yaml(text)


def deep_merge(base, override):
    """Return base updated with override (nested dicts merged recursively)."""
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def apply_search_config(solver_config, data):
    """Apply a loaded config dict's [search] section onto a SolverConfig."""
    search = (data or {}).get("search", {})
    for key in ("workers", "dp_timeout", "rewrite_timeout", "lns_seconds",
                "lns_deep", "lns_eq", "lns_seed"):
        if key in search:
            setattr(solver_config, key, search[key])
    if "use_dp" in search:
        solver_config.use_dp = bool(search["use_dp"])
    return solver_config
