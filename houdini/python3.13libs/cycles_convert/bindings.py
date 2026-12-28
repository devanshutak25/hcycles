# SPDX-License-Identifier: Apache-2.0
"""Opt-in material assignments. All edits use the caller's undo group or USD edit target."""

from contextlib import contextmanager
import posixpath
import re


def _paths(mapping):
    for source, dest in mapping.items():
        for path in (source, dest):
            if (not isinstance(path, str) or not path.startswith("/") or
                    path.startswith("//") or path == "/" or posixpath.normpath(path) != path):
                raise ValueError(f"Expected absolute material path, got {path!r}")
        if source != dest:
            yield source, dest


def reassign(mapping):
    """Replace exact, static Houdini node references in one pass. Return skipped-edit warnings.

    Solaris assignment prim paths refer to USD materials, not Houdini nodes.
    Only the Material Library's node selector is eligible there.
    """
    import hou

    warnings = []
    replacements = {}
    for source, dest in _paths(mapping):
        if hou.node(source) is None or hou.node(dest) is None:
            warnings.append(f"Missing Houdini node in {source} -> {dest}")
        else:
            replacements[source] = dest
    if not replacements:
        return warnings

    for node in hou.node("/").allSubChildren(recurse_in_locked_nodes=False):
        library = node.type().nameComponents()[2] == "materiallibrary"
        for parm in node.parms():
            if not (re.fullmatch(r"shop_materialpath[0-9]*", parm.name()) or
                    library and re.fullmatch(r"matnode[0-9]+", parm.name())):
                continue
            try:
                if parm.keyframes():
                    warnings.append(f"{parm.path()}: skipped animated or referenced assignment")
                    continue
                raw = parm.unexpandedString()
                if not raw:
                    continue
                if any(c in raw for c in "$`*?[] "):
                    warnings.append(f"{parm.path()}: skipped variable, expression or pattern")
                    continue
                source = posixpath.normpath(posixpath.join(node.path(), raw))
                dest = replacements.get(source)
                if not dest:
                    continue
                if parm.isLocked() or not node.isEditableInsideLockedHDA():
                    warnings.append(f"{parm.path()}: assignment is locked")
                    continue
                value = dest if raw.startswith("/") else posixpath.relpath(dest, node.path())
                parm.set(value, follow_parm_reference=False)
            except hou.Error as exc:
                warnings.append(f"{parm.path()}: {exc}")
    return warnings


def rebind_usd(stage, mapping):
    """Replace direct and collection binding targets on active prims in the current edit target.

    Preserve purpose, strength, collection paths and relationship order. Do not
    expand inherited bindings into per-child assignments or save the stage.
    """
    from pxr import Sdf, UsdShade

    warnings = []
    replacements = {}
    for source, dest in _paths(mapping):
        if not all(Sdf.Path.IsValidPathString(p) and Sdf.Path(p).IsPrimPath()
                   and UsdShade.Material.Get(stage, p) for p in (source, dest)):
            warnings.append(f"Missing USD material in {source} -> {dest}")
        else:
            replacements[Sdf.Path(source)] = Sdf.Path(dest)
    if not replacements:
        return warnings

    for prim in stage.Traverse():
        for rel in prim.GetRelationships():
            name = rel.GetName()
            if name != "material:binding" and not name.startswith("material:binding:"):
                continue
            targets = rel.GetTargets()
            if not any(t in replacements for t in targets):
                continue
            collection = name.startswith("material:binding:collection:")
            if len(targets) != (2 if collection else 1) or (
                    collection and sum(t.IsPropertyPath() for t in targets) != 1):
                warnings.append(f"{rel.GetPath()}: malformed material binding")
                continue
            try:
                if not rel.SetTargets([replacements.get(t, t) for t in targets]):
                    warnings.append(f"{rel.GetPath()}: failed to rebind")
            except RuntimeError as exc:
                warnings.append(f"{rel.GetPath()}: {exc}")
    return warnings


@contextmanager
def usd_target(stage, path, contexts, variant=None):
    """Guard writer calls against replacing authored surface, volume or displacement outputs.

    Optional new cyclesConversion variant stays unselected after writing. A
    variant cannot override stronger local terminal opinions. Use a separate
    material with rebind_usd for conflicting render contexts.
    """
    from pxr import Sdf, UsdShade

    prim = stage.GetPrimAtPath(path)
    if prim:
        if not prim.IsA(UsdShade.Material):
            raise ValueError(f"{path} is not a material")
        for context in contexts:
            for terminal in ("surface", "volume", "displacement"):
                attr = prim.GetAttribute(f"outputs:{context}:{terminal}")
                if attr and (attr.HasAuthoredConnections() or attr.HasAuthoredValueOpinion()):
                    raise ValueError(f"Preserving existing terminal {attr.GetPath()}")
    if variant is None:
        yield
        return
    if not Sdf.Path.IsValidIdentifier(variant):
        raise ValueError(f"Invalid variant name {variant!r}")
    if not prim:
        prim = UsdShade.Material.Define(stage, path).GetPrim()
    name = "cyclesConversion"
    variants = prim.GetVariantSet(name)
    if variant in variants.GetVariantNames():
        raise ValueError(f"Existing variant {path} {name}={variant}")
    spec = stage.GetEditTarget().GetPrimSpecForScenePath(prim.GetPath())
    old = dict(spec.variantSelections).get(name) if spec else None
    variants = prim.GetVariantSets().AddVariantSet(name)
    if not variants.AddVariant(variant):
        raise ValueError(f"Could not add variant {variant}")
    try:
        if not variants.SetVariantSelection(variant) or variants.GetVariantSelection() != variant:
            raise ValueError(f"Could not select variant {variant}")
        with variants.GetVariantEditContext():
            yield
    finally:
        if old is None:
            variants.ClearVariantSelection()
        elif old == "":
            variants.BlockVariantSelection()
        else:
            variants.SetVariantSelection(old)
