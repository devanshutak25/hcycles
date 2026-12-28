# SPDX-FileCopyrightText: 2026 Cycles for Houdini authors
# SPDX-FileCopyrightText: 2026 Devanshu Tak
#
# SPDX-License-Identifier: Apache-2.0
#
# From Cycles for Houdini (convert/plan.py), changed for the nodes of this plugin.

"""A Cycles material as plain data, before any Houdini node exists.

The mappings in principled.py and materialx.py fill a Plan, host.py makes the nodes. Constant values
are folded here, so a material without textures becomes one shader node with its values set.
"""

import math
from dataclasses import dataclass, field

WHITE = (1.0, 1.0, 1.0)
BLACK = (0.0, 0.0, 0.0)


@dataclass(frozen=True)
class Socket:
    """An output of a planned node. kind: float, color, vector or closure."""

    node: str
    output: str
    kind: str = "color"


@dataclass
class PlanNode:
    type: str  # "image_texture" becomes a cycles_image_texture VOP
    name: str
    parms: dict = field(default_factory=dict)
    copy_of: str = ""  # Path of a MaterialX node that is copied instead, with its inputs


@dataclass
class Plan:
    source: str = ""
    nodes: dict = field(default_factory=dict)  # key: PlanNode, in creation order
    links: list = field(default_factory=list)  # (node key, input name, Socket)
    outputs: dict = field(default_factory=dict)  # surface, displacement, volume: Socket
    settings: dict = field(default_factory=dict)  # parameters of the material builder
    not_carried: list = field(default_factory=list)  # (label, reason)
    approximated: list = field(default_factory=list)
    kept: list = field(default_factory=list)
    _cache: dict = field(default_factory=dict, repr=False)

    def skip(self, label, reason):
        self._note(self.not_carried, label, reason)

    def approx(self, label, reason):
        self._note(self.approximated, label, reason)

    def keep(self, label, reason):
        self._note(self.kept, label, reason)

    @staticmethod
    def _note(notes, label, reason):
        if (label, reason) not in notes:
            notes.append((label, reason))

    def message(self):
        """The report of the material, empty when everything became the same in Cycles nodes."""
        lines = []
        for title, notes in (("Not carried over:", self.not_carried),
                             ("Approximated:", self.approximated),
                             ("Kept as MaterialX nodes:", self.kept)):
            if notes:
                lines += [title] + ["- %s: %s" % note for note in notes]
        return "\n".join(["Converted from %s." % self.source] + lines) if lines else ""

    def add(self, type, name, copy_of="", **parms):
        key, number = name, 2
        while key in self.nodes:
            key, number = "%s%d" % (name, number), number + 1
        self.nodes[key] = PlanNode(type, key, {}, copy_of)
        for parm, value in parms.items():
            self.set(key, parm, value)
        return key

    def set(self, key, name, value):
        """Connects a Socket or sets a constant."""
        if isinstance(value, Socket):
            self.links.append((key, name, value))
        elif value is not None:
            self.nodes[key].parms[name] = value

    # Operations, folded for constants.

    def _op(self, function, operation, a, b, name):
        if is_constant(a) and is_constant(b):
            if isinstance(a, tuple) or isinstance(b, tuple):
                return tuple(function(x, y) for x, y in zip(as_color(a), as_color(b)))
            return function(a, b)
        if kind(a) == kind(b) == "float":
            return Socket(self.add("math", name, math_type=operation, value1=a, value2=b),
                          "value", "float")
        # Not Mix Color, which has no negative or HDR safe version of every operation.
        key = self.add("vector_math", name, math_type=operation, vector1=as_color(a),
                       vector2=as_color(b))
        return Socket(key, "vector", "color")

    def multiply(self, a, b, name="multiply"):
        if close(a, 1.0) and not (isinstance(a, tuple) and kind(b) == "float"):
            return b
        if close(b, 1.0) and not (isinstance(b, tuple) and kind(a) == "float"):
            return a
        return self._op(lambda x, y: x * y, "multiply", a, b, name)

    def add_values(self, a, b, name="add"):
        return self._op(lambda x, y: x + y, "add", a, b, name)

    def subtract(self, a, b, name="subtract"):
        return self._op(lambda x, y: x - y, "subtract", a, b, name)

    def divide(self, a, b, name="divide"):
        return self._op(lambda x, y: x / y if y else 0.0, "divide", a, b, name)

    def power(self, a, b, name="power"):
        return a if close(b, 1.0) else self._op(_power, "power", a, b, name)

    def component_extreme(self, value, op, name):
        reduce_pair = self.minimum if op == "mincomponent" else self.maximum
        r, g, b = (self.channel(value, i, name + "_channels") for i in range(3))
        return reduce_pair(reduce_pair(r, g, name + "_rg"), b, name)

    def minimum(self, a, b, name="minimum"):
        return self._op(min, "minimum", a, b, name)

    def maximum(self, a, b, name="maximum"):
        return self._op(max, "maximum", a, b, name)

    def greater_than(self, a, b, name="greater_than"):
        return self._op(lambda x, y: float(x > y), "greater_than", a, b, name)

    def logarithm(self, value, name="logarithm"):
        return self._op(math.log, "logarithm", value, math.e, name)

    def combine(self, channels, name="combine"):
        """A color of three floats."""
        if all(is_constant(c) for c in channels):
            return tuple(channels)
        return Socket(self.add("combine_color", name, **dict(zip("rgb", channels))), "color")

    def saturate(self, value, name="saturate"):
        return self.minimum(self.maximum(value, 0.0, name + "_low"), 1.0, name)

    def lerp(self, a, b, fac, name="mix"):
        """a + (b - a) * fac"""
        if is_constant(fac):
            if fac == 0.0:
                return a
            if fac == 1.0:
                return b
            if is_constant(a) and is_constant(b):
                return self.add_values(a, self.multiply(self.subtract(b, a), fac))
        if close(a, b):
            return a
        node = "mix_float" if kind(a) == kind(b) == "float" else "mix_color"
        convert = as_color if node == "mix_color" else float_or_socket
        key = self.add(node, name, fac=fac, a=convert(a), b=convert(b), use_clamp=0)
        return Socket(key, "result", "color" if node == "mix_color" else "float")

    def to_float(self, value, name="luminance"):
        """The luminance of a color."""
        if kind(value) == "float":
            return value
        if is_constant(value):
            if close(value, value[0]):
                return value[0]  # Exact: no transparency from rounding.
            return sum(v * w for v, w in zip(value, (0.2722287, 0.6740818, 0.0536895)))
        return Socket(self.add("rgb_to_bw", name, color=value), "val", "float")

    def channel(self, value, index, name="channel"):
        """Component 0, 1 or 2."""
        if kind(value) == "float":
            return value
        if is_constant(value):
            return value[index]
        if ("separate", value) not in self._cache:
            self._cache["separate", value] = self.add("separate_color", name, color=value)
        return Socket(self._cache["separate", value], "rgb"[index], "float")

    def attribute(self, name, label):
        """A node reading a primvar, 1 where it is missing."""
        return self.add("attribute", label, attribute=name, missing=WHITE, missing_alpha=1.0)

    def image(self, name, **parms):
        """One Image Texture for the same file and settings."""
        cache = ("image", tuple(sorted(parms.items(), key=lambda item: item[0])))
        if cache not in self._cache:
            self._cache[cache] = self.add("image_texture", name, **parms)
        return self._cache[cache]


def _power(x, y):
    try:
        return math.pow(x, y)
    except (ValueError, OverflowError, ZeroDivisionError):
        return 0.0


def is_constant(value):
    return not isinstance(value, Socket)


def kind(value):
    return value.kind if isinstance(value, Socket) else \
        "color" if isinstance(value, tuple) else "float"


def as_color(value):
    return value if isinstance(value, (Socket, tuple)) else (float(value),) * 3


def float_or_socket(value):
    return value if isinstance(value, Socket) else float(value)


def close(a, b):
    """Whether two constants are equal. Sockets only equal themselves."""
    if isinstance(a, Socket) or isinstance(b, Socket):
        return a == b
    return all(abs(x - y) < 1e-7 for x, y in zip(as_color(a), as_color(b)))
