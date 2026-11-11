# Independent read-only review and verified corrections

Reviewer: separate clean-context magc_r2b_review, GPT-6.1 Sol/high, required by
requesting-code-review workflow. Read all new source/tests, R1 contracts and R0
§7; ran in-memory probes only. No candidate writes, camera/audio or Git mutations.

Two Important findings:

1. Engine.observe accepted non-observation kinds through generic decode_input,
   then raised AttributeError on dict.r while leaving an active virtual note.
   Explicit observation-kind check now routes malformed inputs through recorded
   error, terminal revoke and cleanup. Related invalid tick/stop clocks also use
   the fail-closed path. Tests cover tick-kind, None/list, and invalid clocks.
2. Runner post-stop drain silently discarded worker ERROR/DONE. Late close
   failures could be reported as complete/exit-success. Every post-stop message is
   now retained in DIAGNOSTIC, ERROR classified, exitcode/DONE checked, and failed
   producer completeness marks the manifest incomplete. DONE is processed even
   after a prior late ERROR; abort happens after draining.

Observed RED reproductions are saved. Author verified GREEN: 44 targeted tests,
fresh full suite 2476 passed (97.48 s), exit 0. No second reviewer pass; this is
author verification of fixes, not an independent re-acceptance claim. No other
confirmed Critical/Important/Minor issues were reported.

Additional implementation tests cover asynchronous recorder IO/backpressure,
actual accepted-ledger semantics through fake backend, cleanup attempts after
failed NOTE_OFF, terminal revoke/backend close, auxiliary quality hash, exact
minimal-palm codec and replay round-trip.

Reviewer declined hardware/physical latency, actual camera/MediaPipe throughput,
blocking native audio backend, OS scheduling guarantees and participant acceptance.
Ruling: these remain NOT_RUN/UNMEASURED; CLI audio is deliberately blocked because
the synchronous backend path has no independent bounded dispatch guarantee and
separate owner approval has not been supplied. This preserves the task's gate.
No participant study/public launch, deferred minors or Git integration.
