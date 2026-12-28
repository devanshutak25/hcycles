# S108 #6 cooperative work queue

Opt in by creating a WorkQueue from cycles_work_queue on the owning thread.
Nothing starts on import or submission. No host callbacks or existing execution
paths are changed.

- Call submit(kind, step) with interactive, maintenance, indexing or prefetching.
  Keep the returned ticket for cancel(ticket).
- Call run_one() once per scheduling opportunity. It returns False when idle.
  Each zero-argument callback must bound its own work. Return True to go to
  the back of the same class, or return None or False to finish.
- A waiting background class gets a turn after at most four interactive steps
  by default. Set interactive_burst to a positive integer to tune this.
  Background turns rotate across nonempty classes. With all three continuously
  waiting, each gets at least one turn per 15 dispatches at the default.
  FIFO within each class keeps newly submitted work behind existing tickets.
- Cancellation returns True once for a pending or running ticket. Running
  callbacks finish their current step. Cancellation suppresses any next step.
  Completed and already cancelled tickets return False.
- A step may submit or cancel work. Recursive dispatch raises RuntimeError.
  Exceptions propagate and discard that step. Remaining work stays queued.

Fairness counts turns, not elapsed time. There is no preemption, worker thread,
automatic timer, queue size limit or cross-thread synchronization.

## Strict pause verification

From the worktree root run `python -B test/s108/queue/test_work_queue.py`. Five
single-thread fake tests passed on Python 3.14. No host or renderer was used.
