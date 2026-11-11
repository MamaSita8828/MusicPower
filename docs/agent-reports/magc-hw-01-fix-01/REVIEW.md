# Internal read-only software review

Reviewer `/root/hw_fix_review`, GPT-6.1 Sol, high reasoning. No source/evidence/Git
mutations, no camera/audio/MediaPipe import/model inference by reviewer.
This is not a new independent Agent E acceptance or a hardware rerun grant.

Initial scoped verdict PASS, Critical/Important findings 0. Eight independent
in-memory checks: queued ERROR+DONE despite failed audit, idempotent finish,
delayed terminal visibility, native loader sentinel, ctypes audit denial, CFFI
load denial, optional sounddevice denial and fake preloaded module rejection.
All 371 original paths outside four allowed mutations verified raw-byte exact.

After author added a RED/repair for terminate racing natural exit, reviewer
rechecked that one case: 1 passed, 0.38 s. Natural exit+DONE+failed terminate yields
SHUTDOWN_TIMEOUT, producer_done=true, unreaped=false; finalization remains abnormal.
Final focused verdict PASS, no Critical/Important findings.

Reviewed final shutdown.py SHA256:
`98335c57f6d73e6c1912e28bff348c6dfdf767067818f8e0e9e5aa248323b9e3`.
Reviewed shutdown tests:
`e0cf3200debe18d219351e4d0e3b798b36c924a0ce145079e0b6fd26f5b487a6`.
Other reviewed source hashes are bound in integrity-after.json and postimages.

Declined universal guarantees: arbitrary _cffi_backend.FFI/compiled extension or
foreign native injection, OS scheduling/IPC failure, camera native cleanup and
physical audio silence. The owned sounddevice initialization graph is additionally
closed before execution by sounddevice/_sounddevice import deny. CFFI wrapper
explicitly covers cffi.FFI.dlopen, not a universal native-code sandbox.
Previous hardware hang root cause remains UNKNOWN.
