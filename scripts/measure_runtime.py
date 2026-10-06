"""Script-only telemetry for the accepted MusicPower GUI.

Import/help are stdlib-only. No resources open until the normal GUI Start.
Software dispatch return is not physical hand-to-speaker latency.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import csv
import ctypes
from functools import wraps
import hashlib
import importlib.metadata
import json
import math
from numbers import Integral
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import threading
import time


REPO_ROOT = Path(__file__).resolve().parents[1]
LIMITS = {"frames": 100_000, "commands": 250_000, "resources": 20_000,
          "lifecycle": 10_000, "errors": 1_000, "sessions": 1_000}
SEGMENTS = ("OPEN_PALM_STILL", "PLAY_VERTICAL_SWEEP", "OPEN_FIST_ALTERNATE",
            "CONTINUOUS_SWEEP", "EXPRESSION_LOSS_RECOVERY", "PLAY_LOSS_RECOVERY")
HISTORICAL_TARGETS = {"processing_fps": 30, "cpu_machine_percent": 35,
                      "ram_mb": 700, "physical_latency_ms": 50}
STAGES = {
    "get_latest_call": ("t_get_latest_begin_perf_ns", "t_get_latest_return_perf_ns"),
    "tracking": ("t_tracking_begin_perf_ns", "t_tracking_end_perf_ns"),
    "stabilizer": ("t_stabilizer_begin_perf_ns", "t_stabilizer_end_perf_ns"),
    "controller": ("t_controller_begin_perf_ns", "t_controller_end_perf_ns"),
    "dispatch_batch": ("t_dispatch_begin_perf_ns", "t_dispatch_end_perf_ns"),
    "process_latest": ("t_process_entry_perf_ns", "t_process_return_perf_ns"),
    "consumed_return_to_dispatch": ("t_get_latest_return_perf_ns", "t_dispatch_end_perf_ns"),
}
FRAME_FIELDS = ["session_id", "sequence", "observation_timestamp_s", "phase",
    "completion_phase", "expected_workload_segment", "status", "error",
    "t_frame_acquired_perf_ns", "t_frame_published_perf_ns",
    "t_process_entry_perf_ns", "t_get_latest_begin_perf_ns", "t_get_latest_return_perf_ns",
    "t_tracking_begin_perf_ns", "t_tracking_end_perf_ns", "t_tracking_error_perf_ns",
    "t_rules_begin_perf_ns", "t_rules_end_perf_ns", "t_rules_error_perf_ns",
    "t_stabilizer_begin_perf_ns", "t_stabilizer_end_perf_ns", "t_stabilizer_error_perf_ns",
    "t_controller_begin_perf_ns", "t_controller_end_perf_ns", "t_controller_error_perf_ns",
    "t_dispatch_begin_perf_ns", "t_dispatch_end_perf_ns", "t_dispatch_error_perf_ns",
    "t_process_return_perf_ns", "t_process_error_perf_ns", "hands_count", "play_detected",
    "expression_detected", "stable_gesture", "command_count", "tracking_status",
    "rules_status", "stabilizer_status", "controller_status", "dispatch_status"]


def distribution(values):
    values = sorted(values)
    if not all(math.isfinite(v) for v in values):
        raise ValueError("distribution values must be finite")
    return {"n": len(values), "mean": statistics.mean(values) if values else None,
        "median": statistics.median(values) if values else None,
        "p95": values[math.ceil(.95 * len(values)) - 1] if values else None,
        "min": values[0] if values else None, "max": values[-1] if values else None}


def resource_delta(previous, current, cpu_count):
    result = {"interval_seconds": None, "delta_process_cpu_ns": None,
              "cpu_one_core_percent": None, "cpu_machine_percent": None}
    if previous is None:
        return result
    wall = current["perf_counter_ns"] - previous["perf_counter_ns"]
    if wall <= 0:
        return result
    result["interval_seconds"] = wall / 1e9
    if current.get("process_time_ns") is None or previous.get("process_time_ns") is None:
        return result
    cpu = current["process_time_ns"] - previous["process_time_ns"]
    if cpu < 0:
        return result
    result["delta_process_cpu_ns"] = cpu
    result["cpu_one_core_percent"] = 100 * cpu / wall
    if cpu_count is not None and cpu_count > 0:
        result["cpu_machine_percent"] = result["cpu_one_core_percent"] / cpu_count
    return result


def stage_durations(trace):
    result = {}
    for name, (begin, end) in STAGES.items():
        a, b = trace.get(begin), trace.get(end)
        if a is not None and b is not None and b >= a:
            if name in ("dispatch_batch", "consumed_return_to_dispatch") and not trace.get("command_count"):
                continue
            result[name] = (b - a) / 1e6
    return result


def _number(value, *, positive):
    number = float(value)
    if not math.isfinite(number) or (number <= 0 if positive else number < 0):
        raise argparse.ArgumentTypeError("must be finite and " + ("positive" if positive else "non-negative"))
    return number


def parse_arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True, help="fresh external directory; never overwritten")
    parser.add_argument("--warmup-seconds", type=lambda v: _number(v, positive=False), default=30)
    parser.add_argument("--measure-seconds", type=lambda v: _number(v, positive=True), default=180)
    parser.add_argument("--sample-interval-seconds", type=lambda v: _number(v, positive=True), default=1.0)
    parser.add_argument("--camera", type=int, choices=range(100), default=0, metavar="0..99")
    parser.add_argument("--soundfont", type=Path, default=Path("soundfonts/default.sf2"))
    parser.add_argument("--hand-mode", choices=("two", "one"), default="two")
    parser.add_argument("--hand-roles", choices=("normal", "swapped"), default="normal")
    parser.add_argument("--initial-instrument", choices=("piano", "violin", "acoustic-guitar", "flute", "cello"), default="piano")
    return parser.parse_args(argv)


def validate_output_root(path, repo_root=REPO_ROOT):
    root = Path(path).expanduser().resolve()
    repositories = [repo_root.resolve()]
    try:
        inventory = subprocess.check_output(["git", "-C", str(repo_root), "worktree", "list", "--porcelain", "-z"], encoding="utf-8", stderr=subprocess.DEVNULL)
        repositories.extend(Path(item[len("worktree "):]).resolve() for item in inventory.split("\0") if item.startswith("worktree "))
    except (OSError, subprocess.CalledProcessError):
        pass  # exported source without Git still protects its own repository root
    if any(root == repository or root.is_relative_to(repository) for repository in repositories):
        raise ValueError("measurement output must be outside the repository")
    if root.exists() or root.is_symlink():
        raise FileExistsError(f"output already exists: {root}")
    if not root.parent.is_dir():
        raise ValueError(f"output parent must already exist: {root.parent}")
    return root


def create_output_root(path, repo_root=REPO_ROOT):
    root = validate_output_root(path, repo_root)
    root.mkdir()  # atomic no-overwrite check also handles a creation race
    return root


class Collector:
    """Bounded scalar records; stage-local data never holds images/landmarks."""

    def __init__(self, warmup_seconds=30, measure_seconds=180, *, clock=time.perf_counter_ns, limits=None):
        if not math.isfinite(warmup_seconds) or warmup_seconds < 0 or not math.isfinite(measure_seconds) or measure_seconds <= 0:
            raise ValueError("invalid measurement durations")
        self.warmup_ns = round(warmup_seconds * 1e9)
        self.measure_ns = round(measure_seconds * 1e9)
        self.clock = clock
        self.limits = LIMITS | (limits or {})
        self.lock = threading.RLock()
        self.local = threading.local()
        self.frames, self.commands, self.resources, self.lifecycle, self.errors = [], [], [], [], []
        self.sessions = {}
        self.active_session_id = None
        self.active_target = None
        self.ui_state = "READY"
        self.telemetry_overflow = False
        self.tooling_failed = False
        self._session_count = 0
        self._overflow_session = None
        self.counters = {k: 0 for k in ("process_latest_calls", "no_frame_polls", "new_frame_attempts",
            "successful_process_returns", "processing_errors", "consumer_skipped_publication_ids")}

    def put(self, kind, record):
        with self.lock:
            rows = getattr(self, kind)
            if len(rows) < self.limits[kind]:
                rows.append(record)
            else:
                self.telemetry_overflow = True

    def tool_error(self, error):
        self.tooling_failed = True
        self.put("errors", {"kind": "TELEMETRY_ERROR", "error": str(error)[:2000]})

    def now(self):
        try:
            return self.clock()
        except Exception as error:
            self.tool_error(error)
            return None

    def state(self, sid):
        if sid is None:
            return None
        return self.sessions.get(sid) or (self._overflow_session if self._overflow_session and self._overflow_session["session_id"] == sid else None)

    def begin_session(self):
        with self.lock:
            self._session_count += 1
            sid = str(self._session_count)
            s = {"session_id": sid, "running_perf_ns": None, "stop_perf_ns": None,
                "session_started": False, "clean_stop": False, "thread_finished": False,
                "last_consumed_sequence": None, "successful_frames": 0, "first_frame": False,
                "first_play_frame": False, "events": {}, "configuration": None}
            if len(self.sessions) < self.limits["sessions"]:
                self.sessions[sid] = s
            else:
                self.telemetry_overflow = True
                self._overflow_session = s
            self.active_session_id = sid
            self.mark("START_ACCEPTED", sid)
            return sid

    def mark(self, event, sid=None, *, at=None, status="success", error=None):
        at = self.now() if at is None else at
        if at is None:
            return
        with self.lock:
            s = self.state(sid) if sid is not None else None
            if s is not None:
                s["events"].setdefault(event, at)
                if event == "SESSION_START_RETURN" and status == "success":
                    s["session_started"] = True
                if event == "GUI_RUNNING" and s["running_perf_ns"] is None:
                    s["running_perf_ns"] = at
                if event in ("STOP_REQUESTED", "SESSION_STOP_ENTRY") and s["stop_perf_ns"] is None:
                    s["stop_perf_ns"] = at
                if event == "SESSION_STOP_RETURN":
                    s["clean_stop"] = status == "success"
                if event == "THREAD_FINISHED":
                    s["thread_finished"] = True
            self.put("lifecycle", {"session_id": sid, "event": event, "event_perf_ns": at,
                "status": status, "error": str(error)[:2000] if error is not None else None})
            if error is not None:
                self.put("errors", {"session_id": sid, "kind": event, "error": str(error)[:2000]})

    def window(self, sid):
        s = self.state(sid)
        if not s or s["running_perf_ns"] is None:
            return None
        a = s["running_perf_ns"] + self.warmup_ns
        return a, a + self.measure_ns

    def phase_at(self, at, sid=None):
        if at is None:
            return "UNAVAILABLE_TELEMETRY_CLOCK"
        sid = self.active_session_id if sid is None else sid
        s = self.state(sid)
        if not s or s["running_perf_ns"] is None:
            return "STARTUP" if sid is not None else "READY"
        if s["stop_perf_ns"] is not None and at >= s["stop_perf_ns"]:
            return "SHUTDOWN"
        a, b = self.window(sid)
        if at < s["running_perf_ns"]:
            return "STARTUP"
        return "WARMUP" if at < a else "MEASURE" if at < b else "POST_WINDOW"

    def segment_at(self, at, sid=None):
        sid = self.active_session_id if sid is None else sid
        if self.measure_ns != 180_000_000_000 or self.phase_at(at, sid) != "MEASURE":
            return None
        return SEGMENTS[(at - self.window(sid)[0]) // 30_000_000_000]

    def in_window(self, sid, at):
        w, s = self.window(sid), self.state(sid)
        return w is not None and at is not None and w[0] <= at < min(w[1], s["stop_perf_ns"] if s["stop_perf_ns"] is not None else w[1])

    def accept_sequence(self, sid, sequence):
        with self.lock:
            s = self.state(sid)
            if s is None:
                return
            previous = s["last_consumed_sequence"]
            if previous is None or sequence > previous:
                self.counters["new_frame_attempts"] += 1
                if previous is not None:
                    self.counters["consumer_skipped_publication_ids"] += max(0, sequence - previous - 1)
                s["last_consumed_sequence"] = sequence

    def finish_frame(self, trace):
        sid = trace["session_id"]
        end = trace.get("t_process_return_perf_ns")
        if end is None:
            end = trace.get("t_process_error_perf_ns")
        with self.lock:
            s = self.state(sid)
            trace["completion_phase"] = self.phase_at(end, sid) if end is not None else None
            trace["expected_workload_segment"] = self.segment_at(end, sid) if end is not None else None
            if trace["status"] == "success":
                self.counters["successful_process_returns"] += 1
                if s and self.in_window(sid, end):
                    s["successful_frames"] += 1
                if s and not s["first_frame"]:
                    s["first_frame"] = True
                    self.mark("FIRST_PROCESSED_FRAME", sid, at=end)
                if s and trace.get("play_detected") and not s["first_play_frame"]:
                    s["first_play_frame"] = True
                    self.mark("FIRST_PLAY_FRAME", sid, at=end)
            else:
                self.counters["processing_errors"] += 1
                self.put("errors", {"session_id": sid, "kind": "PROCESSING_ERROR", "error": trace.get("error", "process_latest failed")})
            self.put("frames", trace)

    def snapshot(self, at):
        with self.lock:
            s = self.state(self.active_session_id)
            return self.counters | {"session_id": self.active_session_id,
                "last_consumed_sequence": s["last_consumed_sequence"] if s else None,
                "processed_success_count": self.counters["successful_process_returns"],
                "processed_attempt_count": self.counters["new_frame_attempts"],
                "no_frame_poll_count": self.counters["no_frame_polls"],
                "phase": self.phase_at(at), "ui_state": self.ui_state,
                "expected_workload_segment": self.segment_at(at)}

    def summarize(self):
        with self.lock:
            return self._summarize()

    def _summarize(self):
        sessions, warmup, measured = [], 0, 0
        for sid, s in self.sessions.items():
            start, stop = s["running_perf_ns"], s["stop_perf_ns"]
            elapsed = max(0, stop - start) if start is not None and stop is not None else 0
            w, d = min(elapsed, self.warmup_ns), min(max(0, elapsed - self.warmup_ns), self.measure_ns)
            warmup += w
            measured += d
            sessions.append({k: v for k, v in s.items() if k != "events"} | {
                "actual_warmup_duration_seconds": w / 1e9, "actual_measure_duration_seconds": d / 1e9,
                "measurement_window_completed": d == self.measure_ns})
        overflow = self.telemetry_overflow or self.tooling_failed
        completed = bool(sessions) and all(s["measurement_window_completed"] and s["session_started"] and s["clean_stop"] and s["thread_finished"] for s in sessions)
        product_errors = [e for e in self.errors if e["kind"] != "TELEMETRY_ERROR"]
        status = "FAILED" if product_errors else "COMPLETE" if completed and not overflow else "INCOMPLETE"
        frames = [f for f in self.frames if f["status"] == "success" and self.in_window(f["session_id"], f.get("t_process_return_perf_ns"))]
        durations = [stage_durations(f) for f in frames]
        valid_resources = []
        for r in self.resources:
            w = self.window(r.get("session_id"))
            s = self.state(r.get("session_id"))
            end = min(w[1], s["stop_perf_ns"] if s["stop_perf_ns"] is not None else w[1]) if w else None
            if w and r.get("previous_session_id") == r.get("session_id") and r.get("interval_start_perf_ns") is not None and w[0] <= r["interval_start_perf_ns"] < r["perf_counter_ns"] <= end:
                valid_resources.append(r)
        rates = []
        for r in self.resources:
            w = self.window(r.get("session_id"))
            s = self.state(r.get("session_id"))
            if not w or r.get("previous_session_id") != r.get("session_id") or r.get("interval_start_perf_ns") is None:
                continue
            a = max(w[0], r["interval_start_perf_ns"])
            b = min(w[1], r["perf_counter_ns"], s["stop_perf_ns"] if s["stop_perf_ns"] is not None else w[1])
            if b > a:
                count = sum(f["session_id"] == r["session_id"] and a <= f["t_process_return_perf_ns"] < b for f in frames)
                rates.append({"session_id": r["session_id"], "start_perf_ns": a, "end_perf_ns": b,
                    "actual_interval_seconds": (b - a) / 1e9, "frames": count, "fps": count * 1e9 / (b - a),
                    "partial_interval": a != r["interval_start_perf_ns"] or b != r["perf_counter_ns"]})
        rss = [r["working_set_bytes"] for r in self.resources if r.get("working_set_bytes") is not None and self.in_window(r.get("session_id"), r["perf_counter_ns"])]
        rss_distribution = distribution(rss)
        rss_holds = []
        for i, r in enumerate(self.resources):
            w, s = self.window(r.get("session_id")), self.state(r.get("session_id"))
            if not w or r.get("working_set_bytes") is None or s["stop_perf_ns"] is None:
                continue
            next_at = self.resources[i + 1]["perf_counter_ns"] if i + 1 < len(self.resources) else s["stop_perf_ns"]
            a, b = max(w[0], r["perf_counter_ns"]), min(w[1], next_at, s["stop_perf_ns"])
            if b > a:
                rss_holds.append((r["working_set_bytes"], b - a))
        held_ns = sum(d for _, d in rss_holds)
        rss_distribution["time_weighted_mean"] = sum(v * d for v, d in rss_holds) / held_ns if held_ns else None
        rss_distribution["weighting"] = "SAMPLED_VALUE_HELD_UNTIL_NEXT_SAMPLE_OR_STOP"
        successes = sum(s["successful_frames"] for s in sessions)
        cpu = distribution([r["cpu_one_core_percent"] for r in valid_resources if r["cpu_one_core_percent"] is not None])
        cpu_rows = [r for r in valid_resources if r["cpu_one_core_percent"] is not None]
        seconds = sum(r["interval_seconds"] for r in cpu_rows)
        cpu["time_weighted_mean"] = sum(r["cpu_one_core_percent"] * r["interval_seconds"] for r in cpu_rows) / seconds if seconds else None
        pairs = {"session_start": ("SESSION_START_ENTRY", "SESSION_START_RETURN"),
            "start_to_gui_running": ("START_ACCEPTED", "GUI_RUNNING"),
            "start_to_session_factory_entry": ("START_ACCEPTED", "SESSION_FACTORY_ENTRY"),
            "start_to_first_processed_frame": ("START_ACCEPTED", "FIRST_PROCESSED_FRAME"),
            "start_to_first_play_frame": ("START_ACCEPTED", "FIRST_PLAY_FRAME"),
            "session_stop": ("SESSION_STOP_ENTRY", "SESSION_STOP_RETURN"),
            "queued_stop_delay": ("STOP_REQUESTED", "SESSION_STOP_ENTRY"),
            "stop_to_gui_ready": ("STOP_REQUESTED", "GUI_READY")}
        lifecycle = {}
        for name, (a, b) in pairs.items():
            lifecycle[name] = distribution([(s["events"][b] - s["events"][a]) / 1e6 for s in self.sessions.values() if a in s["events"] and b in s["events"] and s["events"][b] >= s["events"][a]])
        globals_ = {r["event"]: r["event_perf_ns"] for r in self.lifecycle if r["session_id"] is None and r["status"] == "success"}
        launcher_timings = {}
        for name, a, b in (("script_start_to_qapplication", "SCRIPT_START", "QAPPLICATION_CREATED"),
                           ("window_construction", "QAPPLICATION_CREATED", "MAINWINDOW_CONSTRUCTED"),
                           ("script_start_to_window_shown", "SCRIPT_START", "WINDOW_SHOWN")):
            launcher_timings[name] = (globals_[b] - globals_[a]) / 1e6 if a in globals_ and b in globals_ and globals_[b] >= globals_[a] else None
        peaks = [r["peak_working_set_bytes"] for r in self.resources if r.get("peak_working_set_bytes") is not None]
        return {"status": status, "measurement_scope": "SCRIPT_ONLY", "sessions": sessions,
            "actual_warmup_duration_seconds": warmup / 1e9, "actual_measure_duration_seconds": measured / 1e9,
            "successful_frames": successes, "processing_fps": successes * 1e9 / measured if measured else None,
            "processing_rate_bins": rates, "processing_rate_bin_fps": distribution([r["fps"] for r in rates]),
            **self.counters, "exact_frame_detail_status": "INVALID_TELEMETRY_OVERFLOW" if overflow else "AVAILABLE",
            "sampled_camera_publication_rate": distribution([r["sampled_camera_publication_rate"] for r in valid_resources if r.get("sampled_camera_publication_rate") is not None]),
            "camera_rate_kind": "SAMPLED_PUBLICATION_RATE",
            "cpu_one_core_percent": cpu,
            "cpu_machine_percent": distribution([r["cpu_machine_percent"] for r in valid_resources if r["cpu_machine_percent"] is not None]),
            "rss_working_set_bytes": rss_distribution, "os_lifetime_peak_working_set_bytes": max(peaks) if peaks else None,
            "startup_stop_timing_ms": lifecycle,
            "launcher_startup_timing_ms": launcher_timings, "process_spawn_timing": "UNAVAILABLE_NO_PARENT_SPAWN_MARKER",
            "software_stage_latency_ms": {name: distribution([d[name] for d in durations if name in d]) for name in STAGES},
            "internal_stage_scope": "PERF_COUNTER_SOFTWARE_BOUNDARIES",
            "failed_processing_frames": self.counters["processing_errors"],
            "physical_end_to_end_latency": "NOT_MEASURED_REQUIRES_EXTERNAL_SYNC",
            "high_resolution_camera_acquisition_timing": "UNAVAILABLE_SCRIPT_ONLY_SCOPE",
            "exact_publication_cohort_fates": "UNAVAILABLE_SCRIPT_ONLY_SCOPE",
            "observed_multiframe_decision_response": "PARTIAL_NOT_DERIVED",
            "audio_timing": "PER_COMMAND_AND_BATCH_NATIVE_API_RETURN",
            "historical_targets": HISTORICAL_TARGETS.copy(), "historical_target_verdicts": "NOT_EVALUATED",
            "errors": self.errors.copy()}


def windows_memory(*, platform_name=None, api=None):
    """Working set and process-lifetime peak, or explicit nullable availability."""
    try:
        if api is not None:
            working, peak = api()
        elif (platform_name or os.name) != "nt":
            return {"working_set_bytes": None, "peak_working_set_bytes": None, "availability": "UNSUPPORTED_PLATFORM"}
        else:
            from ctypes import wintypes
            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [(name, ctypes.c_size_t) for name in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                    "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            psapi = ctypes.WinDLL("psapi", use_last_error=True)
            kernel.GetCurrentProcess.restype = wintypes.HANDLE
            kernel.GetCurrentProcess.argtypes = []
            psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
            psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
            counters = Counters()
            counters.cb = ctypes.sizeof(counters)
            if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
                raise ctypes.WinError(ctypes.get_last_error())
            working, peak = counters.WorkingSetSize, counters.PeakWorkingSetSize
        return {"working_set_bytes": working, "peak_working_set_bytes": peak, "availability": "AVAILABLE"}
    except Exception as error:
        return {"working_set_bytes": None, "peak_working_set_bytes": None, "availability": f"API_FAILURE: {error}"}


def camera_sequence_snapshot(target):
    try:
        camera = target._camera
        if isinstance(camera, StageProxy):
            camera = camera.target
        if camera is None:
            return None, "CAMERA_NOT_ACTIVE"
        with camera._slot_lock:
            return int(camera._sequence), "AVAILABLE"
    except Exception as error:
        return None, f"PRIVATE_STATE_UNAVAILABLE: {type(error).__name__}"


class ResourceSampler:
    def __init__(self, collector, interval, *, perf_clock=time.perf_counter_ns,
                 cpu_clock=time.process_time_ns, memory_provider=windows_memory, cpu_count=None):
        if not math.isfinite(interval) or interval <= 0:
            raise ValueError("sample interval must be finite and positive")
        self.collector, self.interval = collector, interval
        self.perf_clock, self.cpu_clock, self.memory_provider = perf_clock, cpu_clock, memory_provider
        self.cpu_count = os.cpu_count() if cpu_count is None else cpu_count
        self.previous = None
        self.event = threading.Event()
        self.thread = None

    def sample(self):
        at = self.perf_clock()
        try:
            cpu, cpu_availability = self.cpu_clock(), "AVAILABLE"
        except Exception as error:
            cpu, cpu_availability = None, f"API_FAILURE: {error}"
        try:
            memory = self.memory_provider()
        except Exception as error:
            memory = {"working_set_bytes": None, "peak_working_set_bytes": None, "availability": f"API_FAILURE: {error}"}
        with self.collector.lock:
            target = self.collector.active_target
            state = self.collector.snapshot(at)
        sequence, available = camera_sequence_snapshot(target)
        row = state | {"perf_counter_ns": at, "process_time_ns": cpu, "cpu_availability": cpu_availability,
            "working_set_bytes": memory["working_set_bytes"], "peak_working_set_bytes": memory["peak_working_set_bytes"],
            "memory_availability": memory["availability"], "camera_sequence_snapshot": sequence,
            "camera_sequence_availability": available, "logical_cpu_count": self.cpu_count,
            "interval_start_perf_ns": self.previous["perf_counter_ns"] if self.previous else None,
            "previous_session_id": self.previous["session_id"] if self.previous else None,
            "sampled_camera_publication_rate": None}
        row.update(resource_delta(self.previous, row, self.cpu_count))
        if self.previous and self.previous["session_id"] == row["session_id"] and row["interval_seconds"] and sequence is not None and self.previous["camera_sequence_snapshot"] is not None:
            delta = sequence - self.previous["camera_sequence_snapshot"]
            if delta >= 0:
                row["sampled_camera_publication_rate"] = delta / row["interval_seconds"]
        self.collector.put("resources", row)
        self.previous = row
        return row

    def _run(self):
        while not self.event.wait(self.interval):
            try:
                self.sample()
            except Exception as error:
                self.collector.tool_error(error)
                return

    def start(self):
        self.sample()
        self.thread = threading.Thread(target=self._run, name="MusicPowerMeasurementSampler", daemon=True)
        self.thread.start()

    def stop(self):
        self.event.set()
        if self.thread is not None:
            self.thread.join(timeout=5)
            if self.thread.is_alive():
                self.collector.tool_error("resource sampler did not finish")
                return
        self.sample()


def observe(collector, callback, *args, **kwargs):
    """Contain instrumentation errors; never intercept original runtime calls."""
    try:
        return callback(*args, **kwargs)
    except Exception as error:
        collector.tool_error(error)
        return None


def timed_function(original, collector, stage, after=None):
    @wraps(original)
    def measured(*args, **kwargs):
        trace = getattr(collector.local, "frame", None)
        if trace is not None:
            trace["t_" + stage + "_begin_perf_ns"] = collector.now()
        try:
            result = original(*args, **kwargs)
        except BaseException:
            if trace is not None:
                trace[stage + "_status"] = "error"
                trace["t_" + stage + "_error_perf_ns"] = collector.now()
            raise
        if trace is not None:
            trace["t_" + stage + ("_return_perf_ns" if stage == "get_latest" else "_end_perf_ns")] = collector.now()
            trace[stage + "_status"] = "success"
            if after is not None:
                observe(collector, after, trace, result, args, kwargs)
        return result
    return measured


class StageProxy:
    def __init__(self, target, collector, methods):
        self.target, self.collector, self.methods = target, collector, methods

    def __getattr__(self, name):
        original = getattr(self.target, name)
        if name not in self.methods:
            return original
        stage, after = self.methods[name]
        return timed_function(original, self.collector, stage, after)


class AudioProxy:
    METHODS = {"program_change", "note_on", "note_off", "pitch_bend", "set_pitch_bend_range", "expression", "all_notes_off"}

    def __init__(self, target, collector):
        self.target, self.collector = target, collector

    def __getattr__(self, name):
        original = getattr(self.target, name)
        if name not in self.METHODS:
            return original
        @wraps(original)
        def measured(*args, **kwargs):
            c = self.collector
            batch = getattr(c.local, "batch", None)
            row = {"session_id": getattr(c.local, "session_id", None),
                "sequence": (getattr(c.local, "frame", None) or {}).get("sequence"),
                "batch_phase": getattr(c.local, "operation", None), "method": name,
                "ordinal": batch["ordinal"] if batch is not None else None,
                "arguments": None, "t_command_begin_perf_ns": c.now(),
                "t_command_end_perf_ns": None, "t_command_error_perf_ns": None,
                "status": "success", "error": None}
            if batch is not None:
                batch["ordinal"] += 1
            try:
                result = original(*args, **kwargs)
            except BaseException as error:
                row.update(status="error", error=str(error)[:2000], t_command_error_perf_ns=c.now())
                row["arguments"] = observe(c, json.dumps, args, default=lambda v: int(v) if isinstance(v, Integral) else str(v))
                observe(c, c.put, "commands", row)
                raise
            row["t_command_end_perf_ns"] = c.now()
            row["arguments"] = observe(c, json.dumps, args, default=lambda v: int(v) if isinstance(v, Integral) else str(v))
            observe(c, c.put, "commands", row)
            return result
        return measured


def timed_dispatch(original, collector):
    @wraps(original)
    def measured(engine, commands):
        trace = getattr(collector.local, "frame", None)
        if trace is not None:
            trace["command_count"] = len(commands)
        previous = getattr(collector.local, "batch", None)
        collector.local.batch = {"ordinal": 0}
        try:
            return timed_function(original, collector, "dispatch")(engine, commands)
        finally:
            collector.local.batch = previous
    return measured


class RuntimeInstrumentation:
    """Temporary delegates around session-module symbols, restored on all exits."""

    def __init__(self, core, collector):
        self.core, self.collector, self.originals = core, collector, {}

    def __enter__(self):
        c = self.collector
        def consumed(trace, frame, args, kwargs):
            if frame is not None and frame.sequence > kwargs.get("after_sequence", args[0] if args else -1):
                trace.update(sequence=frame.sequence, observation_timestamp_s=frame.timestamp_s)
                c.accept_sequence(trace["session_id"], frame.sequence)
        def hands(trace, result, args, kwargs):
            trace["hands_count"] = len(result)
        def gesture(trace, result, args, kwargs):
            trace["stable_gesture"] = result.stable_label.value
        def controller(trace, result, args, kwargs):
            trace["command_count"] = len(result.commands)
        specs = {"LatestFrameCamera": {"get_latest": ("get_latest", consumed)},
            "TwoHandTracker": {"process_bgr": ("tracking", hands)},
            "GestureStabilizer": {"update": ("stabilizer", gesture)},
            "AirInstrumentController": {"update": ("controller", controller)}}
        try:
            for name, methods in specs.items():
                original = getattr(self.core, name)
                self.originals[name] = original
                def factory(*args, _original=original, _methods=methods, **kwargs):
                    return StageProxy(_original(*args, **kwargs), c, _methods)
                setattr(self.core, name, factory)
            for name in ("FluidSynthAudioEngine", "recognize_gesture", "unknown_prediction", "execute_music_commands"):
                self.originals[name] = getattr(self.core, name)
            audio_factory = self.originals["FluidSynthAudioEngine"]
            self.core.FluidSynthAudioEngine = lambda *args, **kwargs: AudioProxy(audio_factory(*args, **kwargs), c)
            self.core.recognize_gesture = timed_function(self.originals["recognize_gesture"], c, "rules")
            self.core.unknown_prediction = timed_function(self.originals["unknown_prediction"], c, "rules")
            self.core.execute_music_commands = timed_dispatch(self.originals["execute_music_commands"], c)
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *args):
        for name, original in self.originals.items():
            setattr(self.core, name, original)


class MeasuredSession:
    def __init__(self, target, collector, session_id):
        self.target, self.collector, self.session_id = target, collector, session_id

    def __getattr__(self, name):
        return getattr(self.target, name)

    @contextmanager
    def context(self, operation, frame=None):
        local = self.collector.local
        previous = {key: getattr(local, key, None) for key in ("session_id", "operation", "frame")}
        local.session_id, local.operation, local.frame = self.session_id, operation, frame
        try:
            yield
        finally:
            for key, value in previous.items():
                setattr(local, key, value)

    def start(self):
        c, sid = self.collector, self.session_id
        with c.lock:
            c.active_target = self.target
        observe(c, c.mark, "SESSION_START_ENTRY", sid)
        with self.context("BOOTSTRAP"):
            try:
                result = self.target.start()
            except BaseException as error:
                observe(c, c.mark, "SESSION_START_ERROR", sid, status="error", error=error)
                raise
        observe(c, c.mark, "SESSION_START_RETURN", sid)
        return result

    def process_latest(self):
        c, sid = self.collector, self.session_id
        trace = {"session_id": sid, "sequence": None, "observation_timestamp_s": None,
                 "t_process_entry_perf_ns": c.now(), "command_count": None}
        trace["phase"] = c.phase_at(trace["t_process_entry_perf_ns"], sid)
        before = getattr(self.target, "_last_sequence", None)
        with c.lock:
            c.counters["process_latest_calls"] += 1
        with self.context("FRAME", trace):
            try:
                result = self.target.process_latest()
            except BaseException as error:
                trace.update(status="error", error=str(error)[:2000], t_process_error_perf_ns=c.now())
                after = getattr(self.target, "_last_sequence", None)
                if trace["sequence"] is None and after is not None and after != before:
                    trace["sequence"] = after
                    observe(c, c.accept_sequence, sid, after)
                observe(c, c.finish_frame, trace)
                raise
        at = c.now()
        if result is None:
            with c.lock:
                c.counters["no_frame_polls"] += 1
            return None
        after = getattr(self.target, "_last_sequence", None)
        if trace["sequence"] is None and after is not None and after != before:
            trace["sequence"] = after
            observe(c, c.accept_sequence, sid, after)
        trace.update(status="success", t_process_return_perf_ns=at,
            play_detected=result.routed_hands.play is not None,
            expression_detected=result.routed_hands.expression is not None)
        observe(c, c.finish_frame, trace)
        return result

    def stop(self):
        c, sid = self.collector, self.session_id
        observe(c, c.mark, "SESSION_STOP_ENTRY", sid)
        with self.context("SHUTDOWN"):
            try:
                result = self.target.stop()
            except BaseException as error:
                observe(c, c.mark, "SESSION_STOP_ERROR", sid, status="error", error=error)
                raise
            finally:
                with c.lock:
                    if c.active_target is self.target:
                        c.active_target = None
        observe(c, c.mark, "SESSION_STOP_RETURN", sid)
        return result


def measurement_settings(root, options):
    from PySide6.QtCore import QSettings
    from musicpower.gui.settings import SettingsStore
    from musicpower.music.models import HandMode, HandRoles, InstrumentId
    settings = QSettings(str(root / "measurement-settings.ini"), QSettings.Format.IniFormat)
    settings.setFallbacksEnabled(False)
    store = SettingsStore(settings)
    store.save_camera_index(options.camera)
    store.save_hand_mode(HandMode.TWO_HAND if options.hand_mode == "two" else HandMode.ONE_HAND)
    store.save_hand_roles(HandRoles.NORMAL if options.hand_roles == "normal" else HandRoles.SWAPPED)
    store.save_initial_instrument(InstrumentId(options.initial_instrument.upper().replace("-", "_")))
    store.save_soundfont_path(options.soundfont)
    if settings.status() != QSettings.Status.NoError:
        raise OSError("cannot save measurement INI")
    return store


def make_measurement_window(collector, settings_store, *, session_factory=None):
    """Lazy script-only subclass; original GUI/worker own all transitions."""
    from PySide6.QtCore import Qt
    from musicpower.gui.main_window import MainWindow, SessionUiState
    from musicpower.gui.worker import MusicSessionWorker
    from musicpower.music.session import MusicSession
    factory = session_factory or MusicSession
    c = collector

    def worker_factory(config):
        sid = c.active_session_id
        c.state(sid)["configuration"] = {"camera": config.camera_index,
            "model_path": str(config.model_path), "soundfont_path": str(config.soundfont_path),
            "hand_mode": config.hand_mode.value, "hand_roles": config.hand_roles.value,
            "initial_instrument": config.initial_instrument.value}
        def measured_factory(cfg):
            observe(c, c.mark, "SESSION_FACTORY_ENTRY", sid)
            return MeasuredSession(factory(cfg), c, sid)
        worker = MusicSessionWorker(config, session_factory=measured_factory)
        worker.session_started.connect(lambda state: observe(c, c.mark, "SESSION_STARTED_DIRECT", sid), Qt.ConnectionType.DirectConnection)
        worker.session_stopped.connect(lambda: observe(c, c.mark, "WORKER_STOPPED", sid), Qt.ConnectionType.DirectConnection)
        worker.finished.connect(lambda: observe(c, c.mark, "WORKER_FINISHED", sid), Qt.ConnectionType.DirectConnection)
        return worker

    class MeasurementWindow(MainWindow):
        def _start_session(self):
            if self.ui_state is SessionUiState.READY and self._thread is None and not self._close_pending:
                c.begin_session()
            return super()._start_session()

        def _set_ui_state(self, state):
            result = super()._set_ui_state(state)
            c.ui_state = state.value
            return result

        def _on_session_started(self, state):
            observe(c, c.mark, "SESSION_STARTED_GUI_RECEIVED", c.active_session_id)
            result = super()._on_session_started(state)
            if self.ui_state is SessionUiState.RUNNING:
                observe(c, c.mark, "GUI_RUNNING", c.active_session_id)
            return result

        def _request_worker_stop(self):
            if self._worker is not None and not self._stop_sent:
                observe(c, c.mark, "STOP_REQUESTED", c.active_session_id)
            return super()._request_worker_stop()

        def _fail_session(self, message):
            observe(c, c.mark, "GUI_SESSION_ERROR", c.active_session_id, status="error", error=message)
            return super()._fail_session(message)

        def _on_thread_finished(self):
            observe(c, c.mark, "THREAD_FINISHED", c.active_session_id)
            result = super()._on_thread_finished()
            observe(c, c.mark, "GUI_READY", c.active_session_id)
            return result

        def closeEvent(self, event):
            result = super().closeEvent(event)
            if event.isAccepted():
                observe(c, c.mark, "WINDOW_CLOSE", c.active_session_id)
            return result

    return MeasurementWindow(settings_store=settings_store, worker_factory=worker_factory)


def _hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def source_manifest(model, soundfont):
    def git(*args):
        try:
            return subprocess.check_output(["git", "-C", str(REPO_ROOT), *args], text=True, stderr=subprocess.DEVNULL).strip()
        except (OSError, subprocess.CalledProcessError):
            return None
    packages = {}
    for name in ("musicpower", "mediapipe", "numpy", "opencv-contrib-python", "pyFluidSynth", "Pillow", "PySide6"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    return {"git_head": git("rev-parse", "HEAD"), "branch": git("branch", "--show-current"),
        "git_status": git("status", "--porcelain=v1"), "python": sys.version, "python_executable": sys.executable,
        "package_versions": packages, "windows_version": platform.platform(), "logical_cpu_count": os.cpu_count(),
        "model": {"path": str(model.resolve()), "sha256": _hash(model)},
        "soundfont": {"path": str(soundfont.resolve()), "sha256": _hash(soundfont)},
        "measurement_script_sha256": _hash(Path(__file__)),
        "product_source_sha256": {str(p.relative_to(REPO_ROOT)).replace("\\", "/"): _hash(p) for p in sorted((REPO_ROOT / "src/musicpower").rglob("*.py"))}}


def write_outputs(root, collector, metadata, manifest):
    summary = collector.summarize()
    sessions = summary["sessions"]
    quality = {"output_root_fresh": True, "session_started": bool(sessions) and all(s["session_started"] for s in sessions),
        "measurement_window_completed": bool(sessions) and all(s["measurement_window_completed"] for s in sessions),
        "clean_stop": bool(sessions) and all(s["clean_stop"] for s in sessions),
        "thread_finished": bool(sessions) and all(s["thread_finished"] for s in sessions),
        "errors": collector.errors.copy(), "telemetry_overflow": collector.telemetry_overflow,
        "telemetry_error": collector.tooling_failed,
        "warnings": ["Workload segments are planned protocol labels, not observed ground truth.",
            "Measurement overhead is included; no overhead correction or old-target verdict.",
            "Exact publication fates, acquisition timestamps and physical latency are unavailable."]}
    for name, value in (("metadata.json", metadata), ("summary.json", summary), ("quality.json", quality), ("source-manifest.json", manifest)):
        with (root / name).open("x", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
    tables = [("resource_samples.csv", collector.resources, None), ("frame_samples.csv", collector.frames, FRAME_FIELDS),
        ("lifecycle_samples.csv", collector.lifecycle, ["session_id", "event", "event_perf_ns", "status", "error"]),
        ("command_samples.csv", collector.commands, ["session_id", "sequence", "batch_phase", "ordinal", "method", "arguments",
            "t_command_begin_perf_ns", "t_command_end_perf_ns", "t_command_error_perf_ns", "status", "error"])]
    for name, rows, fields in tables:
        fields = fields or sorted({key for row in rows for key in row}) or ["perf_counter_ns"]
        with (root / name).open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    with (root / "README.txt").open("x", encoding="utf-8") as stream:
        stream.write("M1 SCRIPT_ONLY output contract v1. This is the explicitly reduced R4 subset; it is not a full R4 measurement.json.\n"
            "All new event timestamps use perf_counter_ns. observation_timestamp_s is metadata in another clock domain.\n"
            "CSV empty cells mean unavailable (null); timestamps are not synthesized. No images, pixels or landmark datasets are exported.\n"
            "CPU is process-wide, one-core-equivalent and machine-normalized; RSS is Windows working set in bytes.\n"
            "Physical hand-to-speaker latency: NOT_MEASURED_REQUIRES_EXTERNAL_SYNC. Native dispatch is not audible output.\n"
            "High-resolution camera acquisition/publication timing: UNAVAILABLE_SCRIPT_ONLY_SCOPE. Camera rate is SAMPLED_PUBLICATION_RATE.\n"
            "Consumer sequence gaps do not establish sensor/driver drops or exact overwritten publication fates.\n"
            "Warmup starts after GUI RUNNING; measure uses a half-open planned window; Stop/close truncates an unfinished window.\n"
            "Window expiry never stops the session. Workload labels are protocol expectations, not operator/gesture ground truth.\n"
            "Only successful frame completions in MEASURE contribute to aggregate FPS. Empty/bootstrap/shutdown command batches are excluded from frame latency.\n"
            "Overflow/collector errors invalidate exact detail. Historical targets are NOT_EVALUATED. Distributions use nearest-rank p95.\n"
            "measurement-settings.ini is preserved evidence and uses no production QSettings fallback.\n"
            "Process-cold/OS-cold timing is not inferred. Optional preview/GUI receipt and A2 decision-response timing are not instrumented.\n")


def main(argv=None):
    script_start = time.perf_counter_ns()
    options = parse_arguments(argv)  # help exits before any product/Qt import or IO
    validate_output_root(options.output_dir)
    model = Path("models/hand_landmarker.task")
    for path, suffix in ((model, ".task"), (options.soundfont, ".sf2")):
        if not path.is_file() or path.suffix.lower() != suffix:
            raise ValueError(f"required existing {suffix} file: {path}")
    # Resolve this checkout, independent of an editable install in another worktree.
    sys.path.insert(0, str(REPO_ROOT / "src"))
    from PySide6.QtCore import qVersion
    from PySide6.QtWidgets import QApplication
    from musicpower.gui.theme import APP_STYLESHEET
    from musicpower.music import session as core
    manifest = source_manifest(model, options.soundfont)
    manifest["qt_version"] = qVersion()
    clocks = {name: vars(time.get_clock_info(name)) for name in ("perf_counter", "process_time", "monotonic")}
    root = create_output_root(options.output_dir)
    c = Collector(options.warmup_seconds, options.measure_seconds)
    c.mark("SCRIPT_START", at=script_start)
    metadata = {"output_contract": "M1_SCRIPT_ONLY_V1", "run_kind": "REAL_GUI", "measurement_scope": "SCRIPT_ONLY",
        "clock_info": clocks, "new_wall_clock": "time.perf_counter_ns", "cpu_clock": "time.process_time_ns",
        "logical_cpu_count": os.cpu_count(), "planned_warmup_seconds": options.warmup_seconds,
        "planned_measure_seconds": options.measure_seconds, "sample_interval_seconds": options.sample_interval_seconds,
        "settings_ini_disposition": "PRESERVED_EVIDENCE", "telemetry_limits": LIMITS.copy(),
        "availability": {"physical_end_to_end_latency": "NOT_MEASURED_REQUIRES_EXTERNAL_SYNC",
            "high_resolution_camera_acquisition_timing": "UNAVAILABLE_SCRIPT_ONLY_SCOPE",
            "exact_publication_fates": "UNAVAILABLE_SCRIPT_ONLY_SCOPE", "multiframe_decision_response": "PARTIAL",
            "worker_start_slot_entry": "UNAVAILABLE_ACCEPTED_SESSION_FACTORY_ENTRY_RECORDED",
            "preview_rendering": "NOT_INSTRUMENTED_OPTIONAL", "gui_frame_receipt": "NOT_INSTRUMENTED_OPTIONAL"},
        "gesture_dwell_configuration_seconds": {"activation": .12, "release": .18},
        "dwell_is_measured_latency": False}
    sampler = ResourceSampler(c, options.sample_interval_seconds)
    try:
        app = QApplication([sys.argv[0]])
        c.mark("QAPPLICATION_CREATED")
        app.setOrganizationName("MusicPower")
        app.setApplicationName("MusicPower")
        app.setStyleSheet(APP_STYLESHEET)
        store = measurement_settings(root, options)
        with RuntimeInstrumentation(core, c):
            window = make_measurement_window(c, store)
            c.mark("MAINWINDOW_CONSTRUCTED")
            window.show()
            c.mark("WINDOW_SHOWN")
            sampler.start()
            result = app.exec()
            if window._thread is not None:
                raise RuntimeError("event loop exited before accepted worker cleanup; export refused")
    except BaseException as error:
        c.mark("LAUNCHER_ERROR", c.active_session_id, status="error", error=error)
        raise
    finally:
        sampler.stop()
    c.mark("APP_EXEC_RETURN")
    write_outputs(root, c, metadata, manifest)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
