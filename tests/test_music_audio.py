"""Audio adapter contracts proved without native FluidSynth or real SoundFonts."""

import importlib
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from musicpower.music import audio
from musicpower.music.audio import (
    AudioBackendError, AudioEngine, FluidSynthAudioEngine, execute_music_commands,
)
from musicpower.music.models import MusicCommand, MusicCommandType


class FakeSynth:
    """Only the external Synth boundary is replaced; record exact native calls."""

    def __init__(self, calls, failures=None):
        self.calls = calls
        self.failures = {} if failures is None else failures
        self.settings = object()
        self.synth = object()
        self.audio_driver = None
        self.next_audio_driver = object()
        self.sfid = 17
        self.default_result = 0

    def record(self, name, *args):
        call = (name, *args)
        self.calls.append(call)
        result = self.failures.get(call, self.default_result)
        if isinstance(result, BaseException):
            raise result
        return result

    def start(self):
        result = self.record("start")
        self.audio_driver = self.next_audio_driver
        return result

    def sfload(self, path):
        self.record("sfload", path)
        return self.sfid

    def program_select(self, channel, sfid, bank, preset):
        return self.record("program_select", channel, sfid, bank, preset)

    def noteon(self, channel, note, velocity):
        return self.record("noteon", channel, note, velocity)

    def noteoff(self, channel, note):
        return self.record("noteoff", channel, note)

    def pitch_bend(self, channel, value):
        return self.record("pitch_bend", channel, value)

    def cc(self, channel, controller, value):
        return self.record("cc", channel, controller, value)

    def delete(self):
        return self.record("delete")


@pytest.fixture
def backend(monkeypatch, tmp_path):
    path = tmp_path / "placeholder.sf2"
    path.write_bytes(b"fake-only placeholder, not a SoundFont")
    calls = []
    synth = FakeSynth(calls)

    def construct():
        calls.append(("Synth",))
        return synth

    def load():
        calls.append(("load_fluidsynth",))
        return SimpleNamespace(Synth=construct)

    monkeypatch.setattr(audio, "_load_fluidsynth_module", load)
    return FluidSynthAudioEngine(), synth, calls, path


def assert_not_started(engine):
    with pytest.raises(RuntimeError, match="not started"):
        engine.note_on(60, 100)


def test_imports_do_not_attempt_fluidsynth_even_when_it_is_unavailable(tmp_path):
    script = """
import importlib.abc
import sys
class NoFluidSynth(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "fluidsynth" or fullname.startswith("fluidsynth."):
            raise AssertionError("native FluidSynth import attempted")
sys.meta_path.insert(0, NoFluidSynth())
import musicpower
import musicpower.app
import musicpower.music
import musicpower.music.audio
assert "fluidsynth" not in sys.modules
print("lazy imports OK")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=tmp_path, env=env,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "lazy imports OK"


@pytest.mark.parametrize("kind", ["missing", "directory", "wrong_suffix"])
def test_soundfont_path_is_rejected_before_loading_native_module(backend, tmp_path, kind):
    engine, _, calls, _ = backend
    path = tmp_path / ("invalid.txt" if kind == "wrong_suffix" else "invalid.sf2")
    if kind == "directory":
        path.mkdir()
    elif kind == "wrong_suffix":
        path.write_bytes(b"placeholder")
    with pytest.raises(AudioBackendError) as error:
        engine.start(path)
    assert str(path) in str(error.value)
    assert calls == []
    assert_not_started(engine)
    engine.close()
    assert calls == []


@pytest.mark.parametrize("primary_type", [ValueError, KeyboardInterrupt])
@pytest.mark.parametrize("failed_call", [
    ("cc", 0, 123, 0), ("pitch_bend", 0, 0), ("delete",),
])
def test_close_preserves_in_flight_runtime_error_with_cleanup_diagnostic(backend, primary_type, failed_call):
    engine, synth, calls, path = backend
    engine.start(path)
    calls.clear()
    synth.failures[failed_call] = OSError("secondary cleanup failure")
    primary = primary_type("primary runtime failure")
    with pytest.raises(primary_type) as error:
        try:
            raise primary
        finally:
            engine.close()
    assert error.value is primary
    assert calls == [("cc", 0, 123, 0), ("pitch_bend", 0, 0), ("delete",)]
    assert any("close" in note and failed_call[0] in note for note in primary.__notes__)
    assert_not_started(engine)
    engine.close()
    assert len(calls) == 3


def test_close_preserves_primary_and_records_all_cleanup_errors_in_order(backend):
    engine, synth, calls, path = backend
    engine.start(path)
    calls.clear()
    synth.failures.update({
        ("cc", 0, 123, 0): -1,
        ("pitch_bend", 0, 0): -1,
        ("delete",): OSError("deletion failed"),
    })
    primary = RuntimeError("controller failure")
    with pytest.raises(RuntimeError) as error:
        try:
            raise primary
        finally:
            engine.close()
    assert error.value is primary
    assert calls == [("cc", 0, 123, 0), ("pitch_bend", 0, 0), ("delete",)]
    assert len(primary.__notes__) == 1
    note = primary.__notes__[0]
    assert note.index("cc") < note.index("pitch_bend") < note.index("delete")
    assert_not_started(engine)
    engine.close()
    assert len(calls) == 3


@pytest.mark.parametrize("suffix", [".sf2", ".SF2", ".Sf2"])
def test_start_normalizes_string_path_and_accepts_case_insensitive_sf2(backend, tmp_path, suffix):
    engine, _, calls, _ = backend
    path = tmp_path / ("font" + suffix)
    path.write_bytes(b"fake-only")
    assert engine.start(str(path)) is None
    assert ("sfload", str(path)) in calls


@pytest.mark.parametrize("cause", [
    ImportError("Python binding is absent"),
    OSError("DLL cannot be loaded"),
    RuntimeError("library lookup failed"),
])
def test_lazy_load_failure_is_actionable_and_keeps_engine_unstarted(backend, monkeypatch, cause):
    engine, _, calls, path = backend

    def fail():
        raise cause

    monkeypatch.setattr(audio, "_load_fluidsynth_module", fail)
    with pytest.raises(AudioBackendError, match="pyFluidSynth.*native FluidSynth") as error:
        engine.start(path)
    assert error.value.__cause__ is cause
    assert calls == []
    assert_not_started(engine)


def test_private_loader_uses_importlib_only_when_start_is_called(backend, monkeypatch):
    engine, synth, calls, path = backend
    loads = []

    def load(name):
        loads.append(name)
        return SimpleNamespace(Synth=lambda: synth)

    monkeypatch.undo()
    monkeypatch.setattr(importlib, "import_module", load)
    assert loads == []
    engine.start(path)
    assert loads == ["fluidsynth"]
    assert calls[0] == ("start",)


def test_synth_constructor_failure_preserves_cause_and_is_retryable(backend, monkeypatch):
    engine, synth, calls, path = backend
    cause = OSError("cannot construct Synth")

    def construct():
        calls.append(("Synth",))
        raise cause

    monkeypatch.setattr(audio, "_load_fluidsynth_module", lambda: SimpleNamespace(Synth=construct))
    with pytest.raises(AudioBackendError, match="Synth") as error:
        engine.start(path)
    assert error.value.__cause__ is cause
    assert calls == [("Synth",)]
    assert_not_started(engine)
    engine.close()
    monkeypatch.setattr(audio, "_load_fluidsynth_module", lambda: SimpleNamespace(Synth=lambda: synth))
    engine.start(path)
    engine.note_on(60, 100)
    assert calls[-1] == ("noteon", 0, 60, 100)


@pytest.mark.parametrize("handle", ["settings", "synth"])
def test_null_native_synth_handles_are_rejected_before_start(backend, handle):
    engine, synth, calls, path = backend
    setattr(synth, handle, None)
    with pytest.raises(AudioBackendError):
        engine.start(path)
    assert calls == [("load_fluidsynth",), ("Synth",), ("delete",)]
    assert_not_started(engine)


@pytest.mark.parametrize("driver", [None, 0])
def test_success_code_without_audio_driver_does_not_mark_backend_started(backend, driver):
    engine, synth, calls, path = backend
    synth.next_audio_driver = driver
    with pytest.raises(AudioBackendError, match="audio"):
        engine.start(path)
    assert calls == [("load_fluidsynth",), ("Synth",), ("start",), ("delete",)]
    assert_not_started(engine)


@pytest.mark.parametrize("sfid", [-1, -9, None, True, False, 1.5, "17"])
def test_invalid_sfload_id_deletes_synth_and_is_not_started(backend, sfid):
    engine, synth, calls, path = backend
    synth.sfid = sfid
    with pytest.raises(AudioBackendError, match="sfload"):
        engine.start(path)
    assert calls[-2:] == [("sfload", str(path)), ("delete",)]
    assert_not_started(engine)


@pytest.mark.parametrize("sfid", [0, 17])
def test_nonnegative_soundfont_id_is_used_for_initial_program(backend, sfid):
    engine, synth, calls, path = backend
    synth.sfid = sfid
    engine.start(path)
    assert ("program_select", 0, sfid, 0, 0) in calls


START_FAILURE_CALLS = [
    ("start",),
    ("program_select", 0, 17, 0, 0),
    ("cc", 0, 7, 100),
    ("cc", 0, 101, 0),
    ("cc", 0, 100, 0),
    ("cc", 0, 6, 18),
    ("cc", 0, 38, 0),
    ("cc", 0, 101, 127),
    ("cc", 0, 100, 127),
    ("pitch_bend", 0, 0),
]


@pytest.mark.parametrize("call", START_FAILURE_CALLS)
@pytest.mark.parametrize("failure", [-1, OSError("native failure")])
def test_each_startup_operation_failure_deletes_and_allows_fresh_retry(backend, monkeypatch, call, failure):
    engine, synth, calls, path = backend
    synth.failures[call] = failure
    with pytest.raises(AudioBackendError, match=call[0]):
        engine.start(path)
    assert call in calls
    assert calls[-1] == ("delete",)
    assert_not_started(engine)
    before = calls.copy()
    engine.close()
    assert calls == before
    replacement = FakeSynth(calls)
    monkeypatch.setattr(audio, "_load_fluidsynth_module", lambda: SimpleNamespace(Synth=lambda: replacement))
    engine.start(path)
    engine.note_on(48, 100)
    assert calls[-1] == ("noteon", 0, 48, 100)


def test_sfload_exception_preserves_original_cause(backend):
    engine, synth, calls, path = backend
    cause = OSError("bad SoundFont contents")
    synth.failures[("sfload", str(path))] = cause
    with pytest.raises(AudioBackendError, match="sfload") as error:
        engine.start(path)
    assert error.value.__cause__ is cause
    assert calls[-1] == ("delete",)
    assert_not_started(engine)


def test_start_cleanup_error_does_not_replace_original_start_failure(backend):
    engine, synth, calls, path = backend
    cause = OSError("start failure")
    synth.failures[("start",)] = cause
    synth.failures[("delete",)] = OSError("delete failure")
    with pytest.raises(AudioBackendError, match="start") as error:
        engine.start(path)
    assert error.value.__cause__ is cause
    assert calls[-1] == ("delete",)
    assert_not_started(engine)


def test_startup_order_piano_base_volume_rpn_and_center(backend):
    engine, _, calls, path = backend
    assert engine.start(path) is None
    assert calls == [
        ("load_fluidsynth",),
        ("Synth",),
        ("start",),
        ("sfload", str(path)),
        ("program_select", 0, 17, 0, 0),
        ("cc", 0, 7, 100),
        ("cc", 0, 101, 0),
        ("cc", 0, 100, 0),
        ("cc", 0, 6, 18),
        ("cc", 0, 38, 0),
        ("cc", 0, 101, 127),
        ("cc", 0, 100, 127),
        ("pitch_bend", 0, 0),
    ]


def test_double_start_preserves_current_synth_without_native_calls(backend, tmp_path):
    engine, _, calls, path = backend
    engine.start(path)
    before = calls.copy()
    with pytest.raises(RuntimeError, match="already started"):
        engine.start(tmp_path / "even_missing.sf2")
    assert calls == before
    engine.note_on(60, 100)
    assert calls[-1] == ("noteon", 0, 60, 100)


PUBLIC_CALLS = [
    ("program_change", (40,), ("program_select", 0, 17, 0, 40)),
    ("note_on", (66, 100), ("noteon", 0, 66, 100)),
    ("note_off", (66,), ("noteoff", 0, 66)),
    ("expression", (78,), ("cc", 0, 11, 78)),
    ("all_notes_off", (), ("cc", 0, 123, 0)),
    ("pitch_bend", (0,), ("pitch_bend", 0, -8192)),
    ("pitch_bend", (8192,), ("pitch_bend", 0, 0)),
    ("pitch_bend", (16383,), ("pitch_bend", 0, 8191)),
]


@pytest.mark.parametrize("method,args,expected", PUBLIC_CALLS)
def test_public_commands_execute_exact_native_arguments(backend, method, args, expected):
    engine, _, calls, path = backend
    engine.start(path)
    calls.clear()
    assert getattr(engine, method)(*args) is None
    assert calls == [expected]


@pytest.mark.parametrize("method,args,expected", PUBLIC_CALLS[:5] + PUBLIC_CALLS[6:7])
@pytest.mark.parametrize("failure", [-1, OSError("native operation failed")])
def test_command_failures_are_backend_errors_with_operation_context(backend, method, args, expected, failure):
    engine, synth, calls, path = backend
    engine.start(path)
    calls.clear()
    synth.failures[expected] = failure
    with pytest.raises(AudioBackendError, match=expected[0]) as error:
        getattr(engine, method)(*args)
    assert calls == [expected]
    if isinstance(failure, Exception):
        assert error.value.__cause__ is failure


@pytest.mark.parametrize("method,args", [(m, a) for m, a, _ in PUBLIC_CALLS[:6]] + [
    ("set_pitch_bend_range", (18,)),
])
def test_command_methods_before_start_and_after_close_touch_no_native_calls(backend, method, args):
    engine, _, calls, path = backend
    with pytest.raises(RuntimeError, match="not started"):
        getattr(engine, method)(*args)
    assert calls == []
    engine.start(path)
    engine.close()
    calls.clear()
    with pytest.raises(RuntimeError, match="not started"):
        getattr(engine, method)(*args)
    assert calls == []


INVALID_ARGUMENTS = [
    ("program_change", (-1,)), ("program_change", (128,)),
    ("note_on", (-1, 100)), ("note_on", (128, 100)),
    ("note_on", (60, 0)), ("note_on", (60, 128)),
    ("note_off", (-1,)), ("note_off", (128,)),
    ("expression", (-1,)), ("expression", (128,)),
    ("pitch_bend", (-1,)), ("pitch_bend", (16384,)),
    ("set_pitch_bend_range", (-1,)), ("set_pitch_bend_range", (73,)),
]
for invalid in (True, False, 1.0, "1", None, float("nan"), float("inf")):
    INVALID_ARGUMENTS.extend([
        ("program_change", (invalid,)), ("note_on", (invalid, 100)),
        ("note_on", (60, invalid)), ("note_off", (invalid,)),
        ("expression", (invalid,)), ("pitch_bend", (invalid,)),
        ("set_pitch_bend_range", (invalid,)),
    ])


@pytest.mark.parametrize("method,args", INVALID_ARGUMENTS)
def test_invalid_values_fail_before_any_native_call(backend, method, args):
    engine, _, calls, path = backend
    engine.start(path)
    calls.clear()
    with pytest.raises(ValueError):
        getattr(engine, method)(*args)
    assert calls == []


@pytest.mark.parametrize("method,args,expected", [
    ("program_change", (0,), ("program_select", 0, 17, 0, 0)),
    ("program_change", (127,), ("program_select", 0, 17, 0, 127)),
    ("note_on", (0, 1), ("noteon", 0, 0, 1)),
    ("note_on", (127, 127), ("noteon", 0, 127, 127)),
    ("note_off", (0,), ("noteoff", 0, 0)),
    ("note_off", (127,), ("noteoff", 0, 127)),
    ("expression", (0,), ("cc", 0, 11, 0)),
    ("expression", (127,), ("cc", 0, 11, 127)),
    ("note_on", (np.int64(48), np.int64(100)), ("noteon", 0, 48, 100)),
])
def test_integer_boundaries_and_accepted_core_numpy_integers(backend, method, args, expected):
    engine, _, calls, path = backend
    engine.start(path)
    calls.clear()
    getattr(engine, method)(*args)
    assert calls == [expected]


@pytest.mark.parametrize("semitones", [0, 18, 72])
def test_pitch_bend_range_exact_order_and_deselect(backend, semitones):
    engine, _, calls, path = backend
    engine.start(path)
    calls.clear()
    engine.set_pitch_bend_range(semitones)
    assert calls == [
        ("cc", 0, 101, 0), ("cc", 0, 100, 0),
        ("cc", 0, 6, semitones), ("cc", 0, 38, 0),
        ("cc", 0, 101, 127), ("cc", 0, 100, 127),
    ]


@pytest.mark.parametrize("failed_call", START_FAILURE_CALLS[3:9])
def test_rpn_failure_still_attempts_both_deselect_calls(backend, failed_call):
    engine, synth, calls, path = backend
    engine.start(path)
    calls.clear()
    synth.failures[failed_call] = -1
    with pytest.raises(AudioBackendError, match="cc"):
        engine.set_pitch_bend_range(18)
    assert calls[-2:] == [("cc", 0, 101, 127), ("cc", 0, 100, 127)]


def test_void_results_are_compatible_while_sfload_still_requires_an_id(backend):
    engine, synth, calls, path = backend
    synth.default_result = None
    engine.start(path)
    engine.note_on(66, 100)
    engine.note_off(66)
    assert engine.close() is None
    assert calls[-1] == ("delete",)


def test_close_stops_notes_centers_pitch_deletes_and_is_idempotent(backend):
    engine, _, calls, path = backend
    engine.close()
    engine.close()
    assert calls == []
    engine.start(path)
    engine.note_on(60, 100)
    calls.clear()
    assert engine.close() is None
    assert calls == [("cc", 0, 123, 0), ("pitch_bend", 0, 0), ("delete",)]
    assert_not_started(engine)
    engine.close()
    assert calls == [("cc", 0, 123, 0), ("pitch_bend", 0, 0), ("delete",)]


@pytest.mark.parametrize("failed_call", [
    ("cc", 0, 123, 0), ("pitch_bend", 0, 0), ("delete",),
])
@pytest.mark.parametrize("failure", [-1, OSError("cleanup failed")])
def test_close_attempts_every_safety_operation_then_raises_and_clears(backend, failed_call, failure):
    engine, synth, calls, path = backend
    engine.start(path)
    calls.clear()
    synth.failures[failed_call] = failure
    with pytest.raises(AudioBackendError, match="close"):
        engine.close()
    assert calls == [("cc", 0, 123, 0), ("pitch_bend", 0, 0), ("delete",)]
    assert_not_started(engine)
    engine.close()
    assert len(calls) == 3


def test_close_collects_multiple_errors_in_order_and_can_restart(backend, monkeypatch):
    engine, synth, calls, path = backend
    engine.start(path)
    calls.clear()
    synth.failures.update({
        ("cc", 0, 123, 0): -1,
        ("pitch_bend", 0, 0): -1,
        ("delete",): OSError("deletion failed"),
    })
    with pytest.raises(AudioBackendError) as error:
        engine.close()
    assert calls == [("cc", 0, 123, 0), ("pitch_bend", 0, 0), ("delete",)]
    message = str(error.value)
    assert message.index("cc") < message.index("pitch_bend") < message.index("delete")
    replacement = FakeSynth(calls)
    monkeypatch.setattr(audio, "_load_fluidsynth_module", lambda: SimpleNamespace(Synth=lambda: replacement))
    engine.start(path)
    engine.note_on(60, 100)
    assert calls[-1] == ("noteon", 0, 60, 100)


COMMANDS = (
    MusicCommand(MusicCommandType.NOTE_OFF, 66),
    MusicCommand(MusicCommandType.PITCH_BEND, 8192),
    MusicCommand(MusicCommandType.PROGRAM_CHANGE, 40),
    MusicCommand(MusicCommandType.EXPRESSION, 78),
    MusicCommand(MusicCommandType.PITCH_BEND, 16383),
    MusicCommand(MusicCommandType.NOTE_ON, 66, 100),
    MusicCommand(MusicCommandType.ALL_NOTES_OFF),
)


def test_executor_consumes_real_core_contracts_preserves_order_and_does_not_mutate(backend):
    engine, _, calls, path = backend
    engine.start(path)
    calls.clear()
    assert execute_music_commands(engine, COMMANDS) is None
    assert calls == [
        ("noteoff", 0, 66), ("pitch_bend", 0, 0),
        ("program_select", 0, 17, 0, 40), ("cc", 0, 11, 78),
        ("pitch_bend", 0, 8191), ("noteon", 0, 66, 100),
        ("cc", 0, 123, 0),
    ]
    assert tuple((c.type.value, c.value, c.velocity) for c in COMMANDS) == (
        ("NOTE_OFF", 66, None), ("PITCH_BEND", 8192, None),
        ("PROGRAM_CHANGE", 40, None), ("EXPRESSION", 78, None),
        ("PITCH_BEND", 16383, None), ("NOTE_ON", 66, 100),
        ("ALL_NOTES_OFF", None, None),
    )


def test_executor_does_not_deduplicate_or_invent_commands(backend):
    engine, _, calls, path = backend
    engine.start(path)
    calls.clear()
    command = MusicCommand(MusicCommandType.EXPRESSION, 100)
    execute_music_commands(engine, (command, command))
    execute_music_commands(engine, ())
    assert calls == [("cc", 0, 11, 100), ("cc", 0, 11, 100)]


def test_executor_uses_protocol_without_fluidsynth_specific_attributes():
    received = []
    engine = SimpleNamespace(note_on=lambda note, velocity: received.append((note, velocity)))
    execute_music_commands(engine, (MusicCommand(MusicCommandType.NOTE_ON, 48, 100),))
    assert received == [(48, 100)]


@pytest.mark.parametrize("failure_index", range(len(COMMANDS)))
def test_executor_stops_exactly_at_failing_command_and_propagates_same_error(failure_index):
    calls = []
    cause = AudioBackendError("native command failure")

    def record(name):
        def invoke(*args):
            calls.append((name, *args))
            if len(calls) - 1 == failure_index:
                raise cause
        return invoke

    engine = SimpleNamespace(**{
        name: record(name) for name in (
            "program_change", "note_on", "note_off", "pitch_bend",
            "expression", "all_notes_off",
        )
    })
    with pytest.raises(AudioBackendError) as error:
        execute_music_commands(engine, COMMANDS)
    assert error.value is cause
    expected = [
        ("note_off", 66), ("pitch_bend", 8192), ("program_change", 40),
        ("expression", 78), ("pitch_bend", 16383), ("note_on", 66, 100),
        ("all_notes_off",),
    ]
    assert calls == expected[:failure_index + 1]


@pytest.mark.parametrize("malformed", [
    SimpleNamespace(type="NOTE_ON", value=60, velocity=100),
    SimpleNamespace(type="UNSUPPORTED", value=None, velocity=None),
    object(),
])
def test_executor_rejects_malformed_commands_without_native_side_effect(backend, malformed):
    engine, _, calls, path = backend
    engine.start(path)
    calls.clear()
    with pytest.raises(ValueError):
        execute_music_commands(engine, (malformed,))
    assert calls == []
