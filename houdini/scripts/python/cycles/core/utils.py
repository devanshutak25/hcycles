"""USD and node helpers shared by the cycles.core modules."""

import functools

import hou
from pxr import Sdf, UsdGeom


def node_errors(func):
    """Re-raise ValueErrors from a *_from_node function as hou.NodeError, so they show on the node."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except ValueError as e:
            raise hou.NodeError(str(e)) from e
    return wrapper


def prim_path(value, label):
    """Return value as an absolute Sdf.Path, or raise ValueError naming label."""
    value = str(value).strip()
    if not Sdf.Path.IsValidPathString(value) or not Sdf.Path(value).IsAbsolutePath():
        raise ValueError(f"{label}: '{value}' is not a valid absolute primitive path.")
    return Sdf.Path(value)


def define_parent(stage, path):
    """Make sure path exists, as a Scope if it has to be created."""
    if path != Sdf.Path.absoluteRootPath and not stage.GetPrimAtPath(path).IsValid():
        UsdGeom.Scope.Define(stage, path)


def set_attr(prim, name, type_name, value):
    """Create (if needed) and set a non-custom attribute, returning it."""
    attr = prim.CreateAttribute(name, type_name, custom=False)
    attr.Set(value)
    return attr


def expand_prims(node, stage, pattern, schema):
    """Prims matching a prim pattern that are of the given schema type."""
    paths = hou.LopSelectionRule(pattern).expandedPaths(lopnode=node, stage=stage)
    return [prim for prim in map(stage.GetPrimAtPath, paths) if prim.IsA(schema)]


def add_targets(rel, paths):
    """Append paths to a relationship's targets, skipping ones already there."""
    targets = rel.GetTargets()
    rel.SetTargets(targets + [p for p in paths if p not in targets])
