"""M1 measurement contracts: synthetic clocks/resources, never physical IO."""

import ast
import csv
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/measure_runtime.py"


@pytest.fixture
def m():
    assert SCRIPT.is_file(), "measurement launcher is not implemented"
    spec = importlib.util.spec_from_file_location("measure_runtime_contract", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class Clock:
    def __init__(self, value=0, step=1_000_000):
        self.value, self.step = value, step

    def __call__(self):
        result = self.value
        self.value += self.step
        return result


def run_window(m, *, warmup=0, measure=2, limits=None):
    clock = Clock()
    collector = m.Collector(warmup, measure, clock=clock, limits=limits)
    sid = collector.begin_session()
    collector.mark("SESSION_START_RETURN", sid, at=0)
    collector.mark("GUI_RUNNING", sid, at=0)
    return collector, sid, clock


def finish(collector, sid, at=2_000_000_000):
    collector.mark("STOP_REQUESTED", sid, at=at)
    collector.mark("SESSION_STOP_RETURN", sid, at=at + 10)
    collector.mark("THREAD_FINISHED", sid, at=at + 20)
    collector.mark("GUI_READY", sid, at=at + 30)


def test_nearest_rank_p95_and_empty_distribution(m):
    assert m.distribution(list(range(1, 21))) == {
        "n": 20, "mean": 10.5, "median": 10.5, "p95": 19,
        "min": 1, "max": 20,
    }
    assert m.distribution([]) == {
        "n": 0, "mean": None, "median": None, "p95": None,
        "min": None, "max": None,
    }


def test_cpu_actual_interval_and_unknown_denominator(m):
    first = {"perf_counter_ns": 100, "process_time_ns": 20}
    last = {"perf_counter_ns": 2_000_000_100, "process_time_ns": 4_000_000_020}
    assert m.resource_delta(None, first, 8)["cpu_one_core_percent"] is None
    delta = m.resource_delta(first, last, 8)
    assert delta["interval_seconds"] == 2
    assert delta["cpu_one_core_percent"] == 200
    assert delta["cpu_machine_percent"] == 25
    assert m.resource_delta(first, last, None)["cpu_machine_percent"] is None
    assert m.resource_delta(first, first, 8)["cpu_one_core_percent"] is None


@pytest.mark.parametrize("args", [
    ["--warmup-seconds", "-1"], ["--warmup-seconds", "nan"],
    ["--measure-seconds", "0"], ["--measure-seconds", "inf"],
    ["--sample-interval-seconds", "0"], ["--camera", "-1"],
    ["--camera", "100"],
])
def test_invalid_cli_rejected_before_output_creation(m, tmp_path, args):
    root = tmp_path / "fresh"
    with pytest.raises(SystemExit):
        m.parse_arguments(["--output-dir", str(root), *args])
    assert not root.exists()


def test_cli_defaults_and_required_output(m, tmp_path):
    with pytest.raises(SystemExit):
        m.parse_arguments([])
    opts = m.parse_arguments(["--output-dir", str(tmp_path / "out")])
    assert (opts.warmup_seconds, opts.measure_seconds, opts.sample_interval_seconds) == (30, 180, 1)
    assert (opts.camera, opts.hand_mode, opts.hand_roles, opts.initial_instrument) == (0, "two", "normal", "piano")
    assert opts.soundfont == Path("soundfonts/default.sf2")


@pytest.mark.parametrize("kind", ["directory", "file"])
def test_output_refuses_existing_paths(m, tmp_path, kind):
    path = tmp_path / "existing"
    path.mkdir() if kind == "directory" else path.write_text("untouched")
    with pytest.raises((ValueError, FileExistsError)):
        m.create_output_root(path, repo_root=SCRIPT.parents[1])
    if kind == "file":
        assert path.read_text() == "untouched"


def test_output_fresh_external_and_internal_refusal(m, tmp_path):
    path = tmp_path / "fresh"
    assert m.create_output_root(path, repo_root=SCRIPT.parents[1]) == path.resolve()
    assert path.is_dir()
    with pytest.raises(ValueError, match="repository"):
        m.create_output_root(SCRIPT.parents[1] / "forbidden-telemetry", repo_root=SCRIPT.parents[1])
    assert not (SCRIPT.parents[1] / "forbidden-telemetry").exists()


def test_preflight_asset_failure_leaves_no_output(m, tmp_path):
    root = tmp_path / "out"
    with pytest.raises((ValueError, SystemExit)):
        m.main(["--output-dir", str(root), "--soundfont", str(tmp_path / "missing.sf2")])
    assert not root.exists()


def test_help_and_import_have_no_gui_hardware_settings_or_disk_side_effects(tmp_path):
    assert SCRIPT.is_file(), "measurement launcher is not implemented"
    code = r'''
import importlib.abc, importlib.util, pathlib, sys
class Guard(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in ('PySide6', 'musicpower', 'cv2', 'numpy', 'mediapipe', 'fluidsynth'):
            raise AssertionError('resource import during import/help: ' + fullname)
sys.meta_path.insert(0, Guard())
spec = importlib.util.spec_from_file_location('measurement_smoke', sys.argv[1])
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
try:
    module.main(['--help'])
except SystemExit as exc:
    assert exc.code == 0
assert list(pathlib.Path.cwd().iterdir()) == []
'''
    result = subprocess.run([sys.executable, "-B", "-c", code, str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "--output-dir" in result.stdout
    assert list(tmp_path.iterdir()) == []


def test_phase_boundaries_segments_and_no_automatic_stop(m):
    c, sid, _ = run_window(m, warmup=30, measure=180)
    assert c.phase_at(29_999_999_999, sid) == "WARMUP"
    assert c.phase_at(30_000_000_000, sid) == "MEASURE"
    assert c.segment_at(30_000_000_000, sid) == "OPEN_PALM_STILL"
    assert c.segment_at(60_000_000_000, sid) == "PLAY_VERTICAL_SWEEP"
    assert c.segment_at(209_999_999_999, sid) == "PLAY_LOSS_RECOVERY"
    assert c.phase_at(210_000_000_000, sid) == "POST_WINDOW"
    assert c.sessions[sid]["stop_perf_ns"] is None


def test_early_stop_is_incomplete_and_duration_is_actual(m):
    c, sid, _ = run_window(m, warmup=1, measure=10)
    finish(c, sid, at=3_000_000_000)
    s = c.summarize()
    assert s["status"] == "INCOMPLETE"
    assert s["actual_warmup_duration_seconds"] == 1
    assert s["actual_measure_duration_seconds"] == 2


def test_frame_gaps_counts_errors_and_completion_based_fps(m):
    c, sid, _ = run_window(m)
    for seq, end, status in [(0, 100_000_000, "success"), (3, 1_100_000_000, "success"), (4, 1_500_000_000, "error"), (5, 2_000_000_000, "success")]:
        c.accept_sequence(sid, seq)
        c.finish_frame({"session_id": sid, "sequence": seq, "status": status, "t_process_return_perf_ns": end})
    finish(c, sid)
    s = c.summarize()
    assert s["successful_frames"] == 2
    assert s["processing_fps"] == 1
    assert s["consumer_skipped_publication_ids"] == 2
    assert s["status"] == "FAILED"
    assert s["historical_target_verdicts"] == "NOT_EVALUATED"


def test_restart_sequence_and_windows_do_not_cross_sessions(m):
    c, sid, _ = run_window(m)
    c.accept_sequence(sid, 50)
    finish(c, sid)
    other = c.begin_session()
    c.mark("SESSION_START_RETURN", other, at=10_000_000_000)
    c.mark("GUI_RUNNING", other, at=10_000_000_000)
    c.accept_sequence(other, 0)
    c.accept_sequence(other, 2)
    finish(c, other, at=12_000_000_000)
    assert c.summarize()["consumer_skipped_publication_ids"] == 1
    assert c.summarize()["actual_measure_duration_seconds"] == 4


def test_bounded_telemetry_invalidates_exact_completion(m):
    c, sid, _ = run_window(m, limits={"frames": 1, "commands": 1, "resources": 1, "lifecycle": 1, "errors": 1, "sessions": 1})
    for seq in range(10):
        c.finish_frame({"session_id": sid, "sequence": seq, "status": "success", "t_process_return_perf_ns": seq + 1})
    finish(c, sid)
    assert len(c.frames) == 1
    assert c.telemetry_overflow
    assert c.summarize()["status"] == "INCOMPLETE"
    assert c.summarize()["exact_frame_detail_status"] == "INVALID_TELEMETRY_OVERFLOW"


def test_resource_sampler_fake_providers_actual_intervals_and_camera_lock(m):
    c, sid, clock = run_window(m, measure=5)
    calls = []
    class Camera:
        _sequence = 20
        _slot_lock = threading.Lock()
        def get_latest(self, *args, **kwargs):
            pytest.fail("sampler must not copy pixels")
    c.active_target = SimpleNamespace(_camera=Camera())
    wall = iter([100_000_000, 2_100_000_000])
    cpu = iter([50_000_000, 1_050_000_000])
    sampler = m.ResourceSampler(c, 1, perf_clock=lambda: next(wall), cpu_clock=lambda: next(cpu), memory_provider=lambda: {"working_set_bytes": 123, "peak_working_set_bytes": 456, "availability": "AVAILABLE"}, cpu_count=4)
    a, b = sampler.sample(), sampler.sample()
    assert a["cpu_one_core_percent"] is None
    assert b["interval_seconds"] == 2
    assert b["cpu_one_core_percent"] == 50
    assert b["cpu_machine_percent"] == 12.5
    assert b["camera_sequence_snapshot"] == 20
    assert b["working_set_bytes"] == 123
    assert b["phase"] == "MEASURE"
    assert b["expected_workload_segment"] is None  # only default 180s protocol
    assert b["processed_success_count"] == 0


def test_sampler_start_stop_joins_without_one_second_sleep(m):
    c, _, _ = run_window(m)
    sampler = m.ResourceSampler(c, 1000, memory_provider=lambda: {"working_set_bytes": None, "peak_working_set_bytes": None, "availability": "FAKE_UNAVAILABLE"})
    sampler.start()
    sampler.stop()
    assert not sampler.thread.is_alive()
    assert c.resources[0]["memory_availability"] == "FAKE_UNAVAILABLE"


def test_memory_failure_and_private_camera_unavailability_do_not_crash(m):
    c, _, _ = run_window(m)
    def failed():
        raise OSError("memory api unavailable")
    r = m.ResourceSampler(c, 1, memory_provider=failed).sample()
    assert r["working_set_bytes"] is None
    assert "memory api unavailable" in r["memory_availability"]
    assert r["camera_sequence_snapshot"] is None
    assert r["camera_sequence_availability"] != "AVAILABLE"


def test_windows_memory_helper_success_and_failure(m):
    assert m.windows_memory(platform_name="other")["working_set_bytes"] is None
    def api():
        return (1000, 2000)
    assert m.windows_memory(api=api)["working_set_bytes"] == 1000
    def failed():
        raise OSError("query failed")
    r = m.windows_memory(api=failed)
    assert r["peak_working_set_bytes"] is None
    assert "query failed" in r["availability"]


def test_timed_wrapper_preserves_argument_return_and_exception_identity(m):
    c, sid, clock = run_window(m)
    arg, result = object(), object()
    calls = []
    def real(value, *, keyword):
        calls.append((value, keyword))
        return result
    wrapped = m.timed_function(real, c, "tracking")
    c.local.frame = {"session_id": sid}
    assert wrapped(arg, keyword=arg) is result
    assert calls == [(arg, arg)]
    error = ValueError("unchanged failure")
    def failing(value):
        raise error
    with pytest.raises(ValueError) as caught:
        m.timed_function(failing, c, "tracking")(arg)
    assert caught.value is error
    assert c.local.frame["tracking_status"] == "error"


def test_original_dispatcher_orders_proxy_calls_and_stops_at_first_error(m):
    from musicpower.music.audio import execute_music_commands
    from musicpower.music.models import MusicCommand, MusicCommandType as T
    c, sid, _ = run_window(m)
    calls = []
    error = RuntimeError("native failure")
    class Engine:
        def program_change(self, v):
            calls.append(("program_change", v))
        def note_on(self, n, velocity):
            calls.append(("note_on", n, velocity))
            raise error
        def expression(self, v):
            calls.append(("expression", v))
    proxy = m.AudioProxy(Engine(), c)
    c.local.session_id = sid
    c.local.operation = "FRAME"
    commands = (MusicCommand(T.PROGRAM_CHANGE, 40), MusicCommand(T.NOTE_ON, 60, 99), MusicCommand(T.EXPRESSION, 45))
    with pytest.raises(RuntimeError) as caught:
        m.timed_dispatch(execute_music_commands, c)(proxy, commands)
    assert caught.value is error
    assert calls == [("program_change", 40), ("note_on", 60, 99)]
    assert [r["ordinal"] for r in c.commands] == [0, 1]
    assert [r["status"] for r in c.commands] == ["success", "error"]


def test_session_proxy_none_duplicate_success_error_and_metadata(m):
    c, sid, _ = run_window(m)
    result = SimpleNamespace(routed_hands=SimpleNamespace(play=object(), expression=None), state=object())
    error = LookupError("pipeline failure")
    class Session:
        _last_sequence = -1
        def process_latest(self):
            count = len(calls)
            calls.append(count)
            if count < 2:
                return None
            self._last_sequence = 7 if count == 2 else 8
            if count == 3:
                raise error
            return result
    calls = []
    p = m.MeasuredSession(Session(), c, sid)
    assert p.process_latest() is None
    assert p.process_latest() is None
    assert p.process_latest() is result
    with pytest.raises(LookupError) as caught:
        p.process_latest()
    assert caught.value is error
    assert calls == [0, 1, 2, 3]
    assert c.counters["process_latest_calls"] == 4
    assert c.counters["no_frame_polls"] == 2
    assert c.counters["successful_process_returns"] == 1
    assert c.counters["processing_errors"] == 1
    assert [r["sequence"] for r in c.frames] == [7, 8]


def test_runtime_context_restores_symbols_on_error(m):
    from musicpower.music import session as core
    c, _, _ = run_window(m)
    names = ("LatestFrameCamera", "TwoHandTracker", "GestureStabilizer", "AirInstrumentController", "FluidSynthAudioEngine", "recognize_gesture", "unknown_prediction", "execute_music_commands")
    before = {n: getattr(core, n) for n in names}
    with pytest.raises(RuntimeError, match="interrupt"):
        with m.RuntimeInstrumentation(core, c):
            assert core.execute_music_commands is not before["execute_music_commands"]
            raise RuntimeError("interrupt")
    assert {n: getattr(core, n) for n in names} == before


def test_synthetic_run_exports_known_metrics_and_honest_boundaries(m, tmp_path):
    c, sid, _ = run_window(m)
    for seq, end in [(0, 400_000_000), (1, 1_400_000_000)]:
        c.accept_sequence(sid, seq)
        c.finish_frame({"session_id": sid, "sequence": seq, "status": "success", "observation_timestamp_s": 9e12,
            "t_process_entry_perf_ns": end - 10_000_000, "t_process_return_perf_ns": end,
            "t_tracking_begin_perf_ns": end - 8_000_000, "t_tracking_end_perf_ns": end - 3_000_000,
            "command_count": 0})
    wall, cpu = iter([0, 1_000_000_000, 2_000_000_000]), iter([0, 500_000_000, 1_000_000_000])
    sampler = m.ResourceSampler(c, 1, perf_clock=lambda: next(wall), cpu_clock=lambda: next(cpu), cpu_count=4,
        memory_provider=lambda: {"working_set_bytes": 1000, "peak_working_set_bytes": 2000, "availability": "AVAILABLE"})
    for _ in range(3):
        sampler.sample()
    finish(c, sid)
    root = m.create_output_root(tmp_path / "run", repo_root=SCRIPT.parents[1])
    m.write_outputs(root, c, {"run_kind": "SYNTHETIC_TEST"}, {"git_head": "fake"})
    summary = json.loads((root / "summary.json").read_text())
    assert summary["status"] == "COMPLETE"
    assert summary["successful_frames"] == 2
    assert summary["processing_fps"] == 1
    assert summary["cpu_one_core_percent"]["mean"] == 50
    assert summary["rss_working_set_bytes"]["mean"] == 1000
    assert summary["software_stage_latency_ms"]["tracking"]["mean"] == 5
    assert summary["software_stage_latency_ms"]["process_latest"]["mean"] == 10
    assert summary["physical_end_to_end_latency"] == "NOT_MEASURED_REQUIRES_EXTERNAL_SYNC"
    assert summary["high_resolution_camera_acquisition_timing"] == "UNAVAILABLE_SCRIPT_ONLY_SCOPE"
    assert summary["historical_target_verdicts"] == "NOT_EVALUATED"
    assert {p.name for p in root.iterdir()} == {"metadata.json", "summary.json", "resource_samples.csv", "frame_samples.csv", "lifecycle_samples.csv", "command_samples.csv", "quality.json", "source-manifest.json", "README.txt"}
    assert len(list(csv.DictReader((root / "frame_samples.csv").open()))) == 2
    with pytest.raises(FileExistsError):
        m.write_outputs(root, c, {}, {})


def test_duration_derivations_never_use_observation_domain(m):
    trace = {"observation_timestamp_s": 1e15, "t_process_entry_perf_ns": 10, "t_process_return_perf_ns": 1_000_010}
    assert m.stage_durations(trace)["process_latest"] == 1
    trace["observation_timestamp_s"] = -1e15
    assert m.stage_durations(trace)["process_latest"] == 1
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Sub):
            assert "observation_timestamp" not in ast.unparse(node)


def test_injected_settings_persist_only_measurement_ini(m, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings
    from musicpower.music.models import HandMode, HandRoles, InstrumentId
    sf = tmp_path / "fake.sf2"
    sf.write_bytes(b"not loaded")
    opts = m.parse_arguments(["--output-dir", str(tmp_path / "out"), "--soundfont", str(sf), "--camera", "3", "--hand-mode", "one", "--hand-roles", "swapped", "--initial-instrument", "cello"])
    root = m.create_output_root(opts.output_dir, repo_root=SCRIPT.parents[1])
    store = m.measurement_settings(root, opts)
    p = store.load_preferences()
    assert (p.camera_index, p.hand_mode, p.hand_roles, p.initial_instrument) == (3, HandMode.ONE_HAND, HandRoles.SWAPPED, InstrumentId.CELLO)
    assert Path(store._settings.fileName()).resolve() == root / "measurement-settings.ini"
    assert store._settings.format() == QSettings.Format.IniFormat
    assert not store._settings.fallbacksEnabled()
    assert (root / "measurement-settings.ini").exists()


def test_telemetry_clock_failure_never_skips_original_or_replaces_exception(m):
    c, _, _ = run_window(m)
    def clock_failure():
        raise OSError("measurement clock failed")
    c.clock = clock_failure
    c.local.frame = {}
    calls, result = [], object()
    def real():
        calls.append("original")
        return result
    assert m.timed_function(real, c, "tracking")() is result
    error = ValueError("product failure")
    def fail():
        raise error
    with pytest.raises(ValueError) as caught:
        m.timed_function(fail, c, "tracking")()
    assert caught.value is error
    assert calls == ["original"]
    assert c.tooling_failed


def test_audio_proxy_allows_accepted_numpy_integer_payload(m):
    import numpy as np
    c, _, _ = run_window(m)
    value, calls, result = np.int64(60), [], object()
    class Engine:
        def program_change(self, arg):
            calls.append(arg)
            return result
    assert m.AudioProxy(Engine(), c).program_change(value) is result
    assert calls[0] is value


@pytest.mark.parametrize("tracking_error", [False, True])
def test_real_session_stage_trace_preserves_commands_states_and_cleanup(m, monkeypatch, tmp_path, tracking_error):
    from musicpower.music import session as core
    from musicpower.music.session import MusicSession, MusicSessionConfig
    from musicpower.vision.models import InvalidLandmarksError
    from test_music_runtime import frame, observed_hand, runtime
    def execute(instrumented):
        with monkeypatch.context() as patch:
            timestamps = [100, 100.2, 100.4]
            fs = [frame(i * 2, ts) for i, ts in enumerate(timestamps)]
            observations = [(), (observed_hand(100.2),), (observed_hand(100.4),)]
            if tracking_error:
                observations[1] = InvalidLandmarksError("synthetic fallback")
            probe = runtime(patch, tmp_path, fs + [None], observations)
            c, sid, _ = run_window(m, measure=5)
            target = MusicSession(MusicSessionConfig(probe.model, probe.soundfont))
            if instrumented:
                manager = m.RuntimeInstrumentation(core, c)
                manager.__enter__()
                target = m.MeasuredSession(target, c, sid)
            try:
                initial = target.start()
                updates = [target.process_latest() for _ in range(4)]
                target.stop()
            finally:
                if instrumented:
                    manager.__exit__(None, None, None)
            return probe, c, initial, updates
    plain, _, initial_plain, plain_updates = execute(False)
    measured, c, initial_measured, measured_updates = execute(True)
    assert initial_plain == initial_measured
    assert [u.state if u else None for u in plain_updates] == [u.state if u else None for u in measured_updates]
    assert measured.midi == plain.midi
    assert measured.counts == plain.counts
    assert measured.after_sequences == plain.after_sequences == [-1, 0, 2, 4]
    assert [r["observation_timestamp_s"] for r in c.frames] == [100, 100.2, 100.4]
    assert c.counters["new_frame_attempts"] == 3
    assert c.counters["successful_process_returns"] == 3
    assert c.counters["no_frame_polls"] == 1
    assert c.counters["consumer_skipped_publication_ids"] == 2
    assert all(r["t_get_latest_return_perf_ns"] <= r["t_tracking_begin_perf_ns"] for r in c.frames)
    assert all(r["t_rules_end_perf_ns"] <= r["t_stabilizer_begin_perf_ns"] for r in c.frames)
    assert all(r["t_controller_end_perf_ns"] <= r["t_dispatch_begin_perf_ns"] for r in c.frames)
    assert all(r["t_dispatch_end_perf_ns"] <= r["t_process_return_perf_ns"] for r in c.frames)
    assert all(r.get("t_frame_acquired_perf_ns") is None for r in c.frames)
    assert {r["batch_phase"] for r in c.commands} >= {"BOOTSTRAP", "SHUTDOWN"}
    if tracking_error:
        assert c.frames[1]["tracking_status"] == "error"
        assert c.frames[1]["status"] == "success"
        assert c.counters["processing_errors"] == 0


def test_empty_dispatch_not_claimed_as_command_latency(m):
    c, sid, _ = run_window(m)
    row = {"session_id": sid, "command_count": 0, "t_get_latest_return_perf_ns": 10,
           "t_dispatch_begin_perf_ns": 20, "t_dispatch_end_perf_ns": 30}
    assert "dispatch_batch" not in m.stage_durations(row)
    assert "consumed_return_to_dispatch" not in m.stage_durations(row)


def test_offscreen_actual_worker_gui_lifecycle_and_preferences(m, tmp_path, monkeypatch):
    import time
    from PySide6.QtCore import QSettings, QThread
    from PySide6.QtWidgets import QApplication
    from musicpower.gui import settings as settings_module
    from musicpower.gui.main_window import SessionUiState
    from musicpower.music.controller import AirInstrumentController
    from musicpower.music.models import MusicControllerConfig
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    if fonts.is_dir():
        monkeypatch.setenv("QT_QPA_FONTDIR", str(fonts))
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    def forbidden(*args):
        pytest.fail("production QSettings were constructed")
    monkeypatch.setattr(settings_module, "QSettings", forbidden)
    sf = tmp_path / "fake.sf2"
    sf.write_bytes(b"never loaded")
    root = m.create_output_root(tmp_path / "gui", repo_root=SCRIPT.parents[1])
    opts = m.parse_arguments(["--output-dir", str(root), "--soundfont", str(sf)])
    c = m.Collector(0, 1)
    events = []
    state = AirInstrumentController(MusicControllerConfig()).bootstrap().state
    class Session:
        def __init__(self, cfg):
            self.cfg = cfg
        def start(self):
            events.append(("start", QThread.currentThread()))
            return state
        def process_latest(self):
            return None
        def stop(self):
            events.append(("stop", QThread.currentThread()))
    window = m.make_measurement_window(c, m.measurement_settings(root, opts), session_factory=Session)
    def pump(predicate):
        deadline = time.perf_counter() + 3
        while not predicate() and time.perf_counter() < deadline:
            app.processEvents()
        assert predicate()
    try:
        window.show()
        assert window.ui_state is SessionUiState.READY
        window._start_button.click()
        assert window.ui_state is SessionUiState.STARTING
        pump(lambda: window.ui_state is SessionUiState.RUNNING)
        assert window._worker._timer.interval() == 10
        assert events[0][1] == window._thread
        window._stop_button.click()
        assert window.ui_state is SessionUiState.STOPPING
        pump(lambda: window.ui_state is SessionUiState.READY and window._thread is None)
        assert events[1][1] == events[0][1]
        assert c.sessions["1"]["clean_stop"] and c.sessions["1"]["thread_finished"]
        assert {r["event"] for r in c.lifecycle} >= {"START_ACCEPTED", "SESSION_FACTORY_ENTRY", "SESSION_START_ENTRY", "SESSION_START_RETURN", "SESSION_STARTED_DIRECT", "GUI_RUNNING", "STOP_REQUESTED", "SESSION_STOP_ENTRY", "SESSION_STOP_RETURN", "THREAD_FINISHED", "GUI_READY"}
    finally:
        window.close()
        pump(lambda: window._thread is None)
        window.deleteLater()
        app.processEvents()
    assert (root / "measurement-settings.ini").exists()
    assert "WINDOW_CLOSE" in {r["event"] for r in c.lifecycle}


def test_rss_held_samples_are_time_weighted_and_startup_markers_are_derived(m):
    c, sid, _ = run_window(m, measure=3)
    c.mark("SESSION_START_ENTRY", sid, at=1)
    for at, rss in [(0, 100), (1_000_000_000, 400), (3_000_000_000, 999)]:
        c.resources.append({"session_id": sid, "perf_counter_ns": at, "working_set_bytes": rss,
            "peak_working_set_bytes": 999, "previous_session_id": sid,
            "interval_start_perf_ns": None, "cpu_one_core_percent": None, "cpu_machine_percent": None})
    finish(c, sid, at=3_000_000_000)
    c.mark("SCRIPT_START", at=0)
    c.mark("QAPPLICATION_CREATED", at=10_000_000)
    c.mark("MAINWINDOW_CONSTRUCTED", at=30_000_000)
    c.mark("WINDOW_SHOWN", at=40_000_000)
    s = c.summarize()
    assert s["rss_working_set_bytes"]["time_weighted_mean"] == 300
    assert s["launcher_startup_timing_ms"]["script_start_to_window_shown"] == 40
    assert s["process_spawn_timing"] == "UNAVAILABLE_NO_PARENT_SPAWN_MARKER"


def test_stop_error_cannot_produce_clean_complete(m):
    c, sid, _ = run_window(m)
    error = RuntimeError("cleanup failure")
    class Session:
        def stop(self):
            raise error
    with pytest.raises(RuntimeError) as caught:
        m.MeasuredSession(Session(), c, sid).stop()
    assert caught.value is error
    c.mark("THREAD_FINISHED", sid, at=2_000_000_000)
    assert not c.sessions[sid]["clean_stop"]
    assert c.summarize()["status"] == "FAILED"


def test_publication_rate_uses_actual_counter_delta_and_respects_lock(m):
    c, _, _ = run_window(m, measure=5)
    class Lock:
        locked = False
        def __enter__(self):
            self.locked = True
        def __exit__(self, *args):
            self.locked = False
    lock = Lock()
    class Camera:
        _slot_lock = lock
        value = 10
        @property
        def _sequence(self):
            assert lock.locked
            return self.value
    camera = Camera()
    c.active_target = SimpleNamespace(_camera=camera)
    wall, cpu = iter([0, 2_000_000_000]), iter([0, 0])
    sampler = m.ResourceSampler(c, 1, perf_clock=lambda: next(wall), cpu_clock=lambda: next(cpu))
    sampler.sample()
    camera.value = 40
    assert sampler.sample()["sampled_camera_publication_rate"] == 15
    assert not lock.locked


def test_sampler_and_failed_frame_write_no_disk_in_hot_path(m, monkeypatch):
    import builtins
    c, sid, _ = run_window(m)
    calls = []
    result = SimpleNamespace(routed_hands=SimpleNamespace(play=None, expression=None))
    class Session:
        _last_sequence = 4
        def process_latest(self):
            calls.append("process")
            return result
    def forbidden(*args, **kwargs):
        pytest.fail("disk IO during telemetry collection")
    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    assert m.MeasuredSession(Session(), c, sid).process_latest() is result
    m.ResourceSampler(c, 1, memory_provider=lambda: {"working_set_bytes": None, "peak_working_set_bytes": None, "availability": "FAKE"}).sample()
    assert calls == ["process"]


def test_real_session_duplicate_sequence_never_inflates_attempts_or_fps(m, monkeypatch, tmp_path):
    from musicpower.music import session as core
    from musicpower.music.session import MusicSession, MusicSessionConfig
    from test_music_runtime import frame, runtime
    probe = runtime(monkeypatch, tmp_path, [frame(0, 100), frame(0, 100), frame(4, 100.2), None], [(), ()])
    c, sid, _ = run_window(m)
    with m.RuntimeInstrumentation(core, c):
        target = m.MeasuredSession(MusicSession(MusicSessionConfig(probe.model, probe.soundfont)), c, sid)
        target.start()
        updates = [target.process_latest() for _ in range(4)]
        target.stop()
    assert [u is None for u in updates] == [False, True, False, True]
    assert c.counters["process_latest_calls"] == 4
    assert c.counters["successful_process_returns"] == 2
    assert c.counters["new_frame_attempts"] == 2
    assert c.counters["no_frame_polls"] == 2
    assert c.counters["consumer_skipped_publication_ids"] == 3
    assert [r["sequence"] for r in c.frames] == [0, 4]


def test_real_pipeline_failure_retains_consumed_sequence_and_exception(m, monkeypatch, tmp_path):
    from musicpower.music import session as core
    from musicpower.music.session import MusicSession, MusicSessionConfig
    from test_music_runtime import frame, runtime
    error = ValueError("controller rejected observation")
    probe = runtime(monkeypatch, tmp_path, [frame(7, 1234)], [()], failures={"controller.update": error})
    c, sid, _ = run_window(m)
    with m.RuntimeInstrumentation(core, c):
        target = m.MeasuredSession(MusicSession(MusicSessionConfig(probe.model, probe.soundfont)), c, sid)
        target.start()
        with pytest.raises(ValueError) as caught:
            target.process_latest()
        target.stop()
    assert caught.value is error
    assert c.counters["new_frame_attempts"] == 1
    assert c.counters["successful_process_returns"] == 0
    assert c.counters["processing_errors"] == 1
    assert c.frames[0]["sequence"] == 7
    assert c.frames[0]["observation_timestamp_s"] == 1234
    assert c.frames[0].get("t_controller_end_perf_ns") is None
    assert c.frames[0].get("t_dispatch_begin_perf_ns") is None


def test_all_record_collections_and_restarts_are_bounded(m):
    c, sid, _ = run_window(m, limits={k: 2 for k in ("frames", "commands", "resources", "lifecycle", "errors", "sessions")})
    for _ in range(20):
        for kind in ("commands", "resources", "errors"):
            c.put(kind, {"kind": "TELEMETRY_ERROR"})
        other = c.begin_session()
        c.mark("SESSION_START_RETURN", other)
    assert len(c.sessions) == 2
    assert all(len(getattr(c, kind)) == 2 for kind in ("commands", "resources", "errors", "lifecycle"))
    assert c.telemetry_overflow


def test_output_inside_canonical_repository_is_rejected_from_linked_worktree(m):
    common = subprocess.check_output(["git", "-C", str(SCRIPT.parents[1]), "rev-parse", "--path-format=absolute", "--git-common-dir"], text=True).strip()
    canonical = Path(common).parent
    with pytest.raises(ValueError, match="repository"):
        m.validate_output_root(canonical / "m1-must-not-create")
    assert not (canonical / "m1-must-not-create").exists()
