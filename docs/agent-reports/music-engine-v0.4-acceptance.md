# Music Engine v0.4 Acceptance

STATUS:
ACCEPTED

ACCEPTED CODE HEAD:
c7713675c72733715b0712c8a49e416702888d00

Acceptance date: 2026-10-06 (Asia/Bishkek).

The project owner confirmed H1/H2 hardware acceptance for this code head.
The accepted lineage contains Agent A, Agent B, Agent C, Foundation and Agent D.

## Automated Code Gate

- Current Python: 3.11.16.
- Clean Python: 3.11.16.
- Current full suite: 1599 PASS.
- Clean full suite: 1599 PASS.
- Pip check: PASS current / clean.
- Compileall: PASS current / clean.
- Import smoke: PASS current / clean.
- Source-integrity: PASS.
- v0.3 separation: PASS.

The current and clean code gates are recorded in the
[Final Agent I report](music-engine-v0.4-agent-i-final.md).
This acceptance publication changes README, roadmap and this report only;
accepted product source, tests and dependency configuration are preserved.

## H1 Native Audio Acceptance

PASS.

- pyFluidSynth: 1.4.0.
- Native FluidSynth: 2.6.1 x64.
- SoundFont: GeneralUser GS 2.0.3.

User-confirmed:

- Piano audible — PASS.
- Violin audible — PASS.
- Acoustic Guitar audible — PASS.
- Flute audible — PASS.
- Cello audible — PASS.
- Pitch Bend audible — PASS.
- Expression CC11 audible — PASS.
- Backend restart — PASS.
- No stuck old note — PASS.

The external .sf2 binary remains outside Git.

## H2 Real Camera Acceptance

PASS.

Manual acceptance: 18/18 PASS.

1. Runtime starts with .task + .sf2 — PASS.
2. Piano/SCALE default — PASS.
3. TWO_HAND roles correct — PASS.
4. SCALE vertical control — PASS.
5. Expression controls loudness — PASS.
6. OPEN_PALM starts sound — PASS.
7. FIST stops sound — PASS.
8. VICTORY cycles five instruments/default modes — PASS.
9. INDEX_UP toggles SCALE/CONTINUOUS — PASS.
10. SCALE stable/no bad chatter — PASS.
11. CONTINUOUS smooth pitch — PASS.
12. Brief Play loss tolerated / sustained loss stops — PASS.
13. Expression hold/fade/recovery — PASS.
14. ONE_HAND works — PASS.
15. SWAPPED works — PASS.
16. Q/Esc clean shutdown — PASS.
17. Restart works/no stuck resources — PASS.
18. HUD correct/readable — PASS.

Additional user confirmations:

- Roles stable.
- No stuck notes.
- No traceback.
- Pitch/expression independent.
- Continuous mode has no repeated attacks.

## Non-blocking observations

FluidSynth may emit a warning about missing external MIDI input "default".
This was non-blocking: MusicPower sends MIDI events internally, and real
audible playback passed H1/H2.

MediaPipe may emit clearcut FAILED_PRECONDITION diagnostic messages.
They were non-blocking during the accepted real-camera sessions.
No broader root-cause conclusion is made from those observations.

## Deferred Work

v0.3: empirical ML validation deferred.
Its separate code-complete integration branch remains outside main and is not
an acceptance blocker for v0.5 or the v1.0 Coursework Release.

v0.5: Final UI / Demo next. Implementation has not started.

No release or version tag is created by this acceptance publication.
