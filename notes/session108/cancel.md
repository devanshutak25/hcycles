# S108 adaptive preview cancellation

The UI registers a stop event per request with Handoff. Edits (including the
existing closeEvent path), replacement requests, loss of the window and
acceptance of a Cycles frame signal it. Workers poll without accessing Qt.
Existing callback signatures remain unchanged. Long-running callbacks can
poll request.cancelled() to return early. The bridge checks each sample batch
and the existing deadline checkpoints, then rechecks before presentation.
An uncooperative operation can still run until it returns. Custom state
objects without track_preview retain replacement and presentation guards,
but need that hook for immediate edit notifications.

Five tests passed with python -B test/s108/cancel/test_cancel.py, using one
thread and two synthetic pixels. Close invalidation is covered via the shared
Handoff.edit path. No live host or renderer was exercised.
