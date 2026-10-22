# MusicPower B1 implementation plan

Goal: implement only the user's B1 configuration contract against release
27e576db735df75f1ad7451704e0784cb7192562; execute inline in Agent B.
The user supplied the design, controlled implementation authority, and stop conditions.
No commit, dependency installation, runtime integration, or B2 work is authorized.

## Architecture and decisions

- Frozen typed dataclasses; reuse InstrumentId, PitchMode, HandMode, HandRoles,
  GestureLabel, GestureStabilizerConfig and MusicControllerConfig through an adapter.
- A bundled Draft 2020-12 JSON Schema is the structural authority. No jsonschema
  dependency exists in the release environment. Implement a small local evaluator
  for only the keywords used by this trusted schema; never accept external schemas.
  Uniqueness, mode constraints and capability checks are explicit semantic passes.
- parse_profile_json / validate_profile build schema-valid immutable ProfileConfig.
  validate_runtime_profile separately gates compatibility with the unmodified v1.0
  controller. No profile is connected to a runtime by B1.
- BEATS range (0,64], tempo [20,300] BPM. Repeat defaults off; enabled repeat
  requires a non-GATE interval and cannot accompany a GATE note. These are proposed
  v1 schema limits, independent of application version and future scheduling.
- Future SET_EXPRESSION, SET_PAN, SET_REVERB_SEND and hand-position sources have
  typed contracts but are rejected by the current runtime capability gate.

## Tasks and checks

- [x] Write behavioral tests for legacy default, schema-valid Pad, normalization,
  strict parsing, numeric/type boundaries, semantic conflicts and capability gates.
- [x] Run the new tests RED before configuration implementation.
- [x] Implement config/models.py (immutable types + legacy adapter),
  config/profile.schema.json (closed tagged variants), config/validation.py
  (parsing, explicit normalization, validation and runtime gate), config/__init__.py.
- [x] Run focused tests GREEN; inspect requirements and boundary cases.
- [x] Run complete existing + new test suite using the existing release venv with
  this worktree's src first; no camera/audio/device tests.
- [x] Freeze examples, signatures, hashes, logs, baseline and postflight evidence.

## Scope / additional files

Only four new configuration files and tests/test_profile_contracts.py are product
changes. This report folder is justified by the required plan, reproducible test
logs, byte-integrity manifests, examples and Agent C handoff. No existing tracked
file may change. Release tracked/untracked files and model/SoundFont hashes must
match preflight. No staged/unmerged paths, pushes, merges, or release tag changes.

## Review focus

Test direct dataclass construction (including mutable nested payloads); reject bool
as number and non-finite values; ensure default normalization does not mutate input;
deny capability self-declaration and custom Air bindings that v1.0 cannot consume;
verify optional controls/repeat cannot sneak into a runtime-supported profile.

## Baseline

main and v1.0 target match expected SHA; 134 tracked paths unchanged; 10 untracked
documents; package 1.0.0; CPython 3.11.16 in existing .venv.
`C:/Users/isari/Cursor/MusicPower/.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider`
at release root: exit 0, 2009 passed in 34.02s.

## Execution ledger

- User's controlled implementation prompt supplied design/execution authority;
  no additional approval cycle, commit, cleanup or publication was performed.
- RED 125 missing-feature failures; initial implementation 124/125 PASS; fixed
  causal GATE/repeat diagnostic; GREEN 125/125.
- Boundary review RED 140/144 PASS; fixed explicit omitted pitch default per
  existing instrument and parser-limit error wrapping; GREEN 144/144.
- Full regression 2153/2153 PASS. Agent E independent source review PASS,
  focused rerun 144/144 PASS; no findings and no source changes after freeze.
- Checkout EOL ruling: existing core.autocrlf=true makes 28 original tracked
  candidate byte images differ from release only by LF/CRLF. Keep both byte
  manifests, verify normalized equality/Git cleanliness, do not rewrite protected
  files. Cost if misclassified: obscured source drift; all 28 were compared exactly.
- B1 timing limits: (0,64] beats and [20,300] BPM are explicit schema-v1 design
  choices, not existing runtime limits. Cost if later requirements differ: explicit
  contract revision/compatibility review; no runtime scheduling was activated.
