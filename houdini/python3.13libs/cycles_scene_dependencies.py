# SPDX-License-Identifier: Apache-2.0
"""Opt-in, single-owner scene dependency index. No host objects or callbacks."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SceneKey:
    kind: str
    path: str

    def __post_init__(self):
        if self.kind not in ("geometry", "material", "light"):
            raise ValueError("Expected geometry, material or light")
        if not isinstance(self.path, str) or not self.path.strip():
            raise ValueError("Expected a nonempty scene path")


def _check(key):
    if not isinstance(key, SceneKey):
        raise TypeError("Expected a SceneKey")


class SceneDependencies:
    """Create one per scene to opt in. Edges point from consumer to input.

    Mutations return the affected keys, including the edited key. Tokens are
    opaque and local to this instance. Never reuse a result for a None token.
    """

    def __init__(self):
        self._entries = {}
        self._users = {}
        self._tokens = {}
        self._scope = object()
        self._generation = 0

    def update(self, key, revision, dependencies=()):
        """Replace all inputs. None means the source revision is unknown."""
        _check(key)
        if revision is not None and (type(revision) is not int or revision < 0):
            raise ValueError("Expected a nonnegative integer revision or None")
        inputs = frozenset(dependencies)
        for source in inputs:
            _check(source)
        old = self._entries.get(key)
        if old == (revision, inputs) and revision is not None:
            return frozenset()

        previous = old[1] if old else frozenset()
        self._unlink(key, previous - inputs)
        for source in inputs - previous:
            self._users.setdefault(source, set()).add(key)
        self._entries[key] = (revision, inputs)
        return self.invalidate(key)

    def _unlink(self, key, sources):
        for source in sources:
            users = self._users[source]
            users.remove(key)
            if not users:
                del self._users[source]

    def remove(self, key):
        """Keep incoming references so reappearance also refreshes consumers."""
        _check(key)
        old = self._entries.pop(key, None)
        if old is None:
            return frozenset()
        self._unlink(key, old[1])
        return self.invalidate(key)

    def invalidate(self, *keys):
        """Force a refresh for known edits even if source counters did not move."""
        for key in keys:
            _check(key)
        pending = list(keys)
        affected = set()
        while pending:
            key = pending.pop()
            if key in affected:
                continue
            affected.add(key)
            self._tokens.pop(key, None)
            pending.extend(self._users.get(key, ()))
        if affected:
            self._generation += 1
        return frozenset(affected)

    def clear(self):
        """Forget the scene without recycling any issued tokens."""
        affected = frozenset(self._entries)
        self._entries.clear()
        self._users.clear()
        self._tokens.clear()
        self._generation += 1
        return affected

    def token(self, key):
        """Memoize validity until an upstream edit. Cycles fail closed."""
        _check(key)
        visiting = set()
        stack = [(key, False)]
        while stack:
            current, exiting = stack.pop()
            if current in self._tokens:
                continue
            revision, inputs = self._entries.get(current, (None, ()))
            if revision is None or current in visiting and not exiting:
                # Every active ancestor depends on this unresolved input.
                for ancestor in visiting:
                    self._tokens[ancestor] = None
                return None
            if exiting:
                visiting.remove(current)
                valid = all(self._tokens[source] is not None for source in inputs)
                self._tokens[current] = (self._scope, current, self._generation) if valid else None
            else:
                visiting.add(current)
                stack.append((current, True))
                stack.extend((source, False) for source in inputs)
        return self._tokens[key]

    def geometry_revision(self, obj, frame):
        """GeometryTracker callback. Its cache already keys by frame and session."""
        return self.token(SceneKey("geometry", obj.path()))
