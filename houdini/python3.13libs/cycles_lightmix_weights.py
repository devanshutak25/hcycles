"""Host-independent Light Mixer wire format and panel weight rules."""

from collections.abc import Mapping
import json
import math

MAX_WEIGHT = 1000


def _entries(text):
    # Keep the original token for bake warnings. A missing '=' gives an empty name.
    for token in text.replace(",", " ").split():
        name, _, raw = token.rpartition("=")
        yield token, name, raw


def parse_weights(text):
    """Renderer syntax accepts finite signed values and splits at the last '='."""
    weights, bad = {}, []
    for token, name, raw in _entries(text):
        try:
            weight = float(raw)
        except ValueError:
            weight = None
        if not name or weight is None or not math.isfinite(weight):
            bad.append(token)
        else:
            weights[name] = weight
    return weights, bad


def valid_group(name):
    return isinstance(name, str) and bool(name) and not any(
        c.isspace() or c in ",=" for c in name)


def _check_weight(name, weight):
    if not valid_group(name) or type(weight) not in (int, float) or not 0 <= weight <= MAX_WEIGHT:
        raise ValueError(f"Expected a valid group and finite Light Mixer weight in [0, {MAX_WEIGHT}]")


def preview_weights(value):
    """Reject the whole edit on any invalid entry, even before a valid duplicate."""
    if isinstance(value, str):
        entries = ((name, raw) for _, name, raw in _entries(value))
    elif isinstance(value, Mapping):
        entries = value.items()
    else:
        raise TypeError("Expected a weight mapping or Light Mixer string")
    result = {}
    for name, raw in entries:
        if isinstance(raw, bool):
            raise ValueError("Invalid Light Mixer entry")
        weight = float(raw)
        _check_weight(name, weight)
        result[name] = weight
    return result


def effective_weights(rows):
    """{group: weight} from (group, weight, mute, solo) rows: a muted group is 0, and with any
    group soloed every group that is not soloed is 0 (a muted solo too)."""
    rows = tuple(rows)  # Solo detection and mixing must see the same rows.
    solo = any(row[3] for row in rows)
    return {group: 0.0 if mute or (solo and not soloed) else float(weight)
            for group, weight, mute, soloed in rows}


def weights_string(weights):
    """The delegate's weights string (render_delegate.cpp ParseLightMixWeights); weight 1 is the
    default, left out."""
    return " ".join("%s=%s" % (group, "%g" % weight)
                    for group, weight in sorted(weights.items()) if weight != 1.0)


def read_looks(raw):
    looks = json.loads(raw if raw is not None else "{}")
    if not isinstance(looks, dict):
        raise ValueError
    for name, look in looks.items():
        if not name.strip() or not isinstance(look, dict) or not isinstance(
                look.get("members"), str) or not isinstance(look.get("weights"), dict):
            raise ValueError
        for group, weight in look["weights"].items():
            _check_weight(group, weight)
    return looks
