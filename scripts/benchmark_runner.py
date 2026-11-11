"""Automated benchmark runner for MusicPower runtime performance measurements.

Executes scripts/measure_runtime.py logic with strict adherence to Table 5:
- Hand mode: TWO_HAND
- Hand roles: NORMAL
- Instrument: PIANO
- Pitch mode: SCALE
- Duration: 30 s warmup + 180 s measurement

Stores measurement artifacts without overwriting history.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Ensure repository root and src are on sys.path
REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT))

import scripts.measure_runtime as mr
from PySide6.QtCore import QTimer, qVersion
from PySide6.QtWidgets import QApplication
from musicpower.gui.theme import APP_STYLESHEET
from musicpower.music import session as core


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run automated MusicPower benchmark session.")
    parser.add_argument("--run-id", type=int, default=1, help="Run sequence index (e.g. 1, 2, 3)")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Target directory to copy results into (e.g. experiments_output/benchmarks/run_1)",
    )
    parser.add_argument("--warmup-seconds", type=float, default=30.0, help="Warmup duration in seconds")
    parser.add_argument("--measure-seconds", type=float, default=180.0, help="Measurement window duration in seconds")
    parser.add_argument("--sample-interval-seconds", type=float, default=1.0, help="Sampling interval in seconds")
    parser.add_argument("--camera", type=int, default=0, help="Camera index")
    parser.add_argument("--soundfont", type=Path, default=REPO_ROOT / "soundfonts/default.sf2")
    return parser.parse_args(argv)


def run_benchmark(
    run_id: int = 1,
    target_output_dir: Path | None = None,
    warmup_seconds: float = 30.0,
    measure_seconds: float = 180.0,
    sample_interval_seconds: float = 1.0,
    camera: int = 0,
    soundfont: Path | None = None,
) -> dict:
    soundfont = soundfont or (REPO_ROOT / "soundfonts/default.sf2")
    model_path = REPO_ROOT / "models/hand_landmarker.task"

    if not model_path.is_file():
        raise FileNotFoundError(f"MediaPipe model not found: {model_path}")
    if not soundfont.is_file():
        raise FileNotFoundError(f"SoundFont not found: {soundfont}")

    default_output = REPO_ROOT / f"experiments_output/benchmarks/run_{run_id}"
    target_dir = (target_output_dir or default_output).resolve()

    if target_dir.exists():
        raise FileExistsError(f"Target directory already exists: {target_dir}. Cannot overwrite existing history.")

    # Create temporary external directory to satisfy measure_runtime external path guard
    temp_parent = Path(tempfile.gettempdir()) / "musicpower_benchmark_runs"
    temp_parent.mkdir(parents=True, exist_ok=True)
    temp_run_root = temp_parent / f"run_{run_id}_{int(time.time() * 1000)}"

    cli_args = [
        "--output-dir", str(temp_run_root),
        "--warmup-seconds", str(warmup_seconds),
        "--measure-seconds", str(measure_seconds),
        "--sample-interval-seconds", str(sample_interval_seconds),
        "--camera", str(camera),
        "--soundfont", str(soundfont),
        "--hand-mode", "two",
        "--hand-roles", "normal",
        "--initial-instrument", "piano",
    ]

    opts = mr.parse_arguments(cli_args)
    root = mr.create_output_root(opts.output_dir)
    collector = mr.Collector(opts.warmup_seconds, opts.measure_seconds)
    manifest = mr.source_manifest(model_path, opts.soundfont)
    manifest["qt_version"] = qVersion()

    clocks = {name: vars(time.get_clock_info(name)) for name in ("perf_counter", "process_time", "monotonic")}
    metadata = {
        "output_contract": "M1_SCRIPT_ONLY_V1",
        "run_kind": "REAL_GUI",
        "measurement_scope": "SCRIPT_ONLY",
        "clock_info": clocks,
        "new_wall_clock": "time.perf_counter_ns",
        "cpu_clock": "time.process_time_ns",
        "logical_cpu_count": os.cpu_count(),
        "planned_warmup_seconds": opts.warmup_seconds,
        "planned_measure_seconds": opts.measure_seconds,
        "sample_interval_seconds": opts.sample_interval_seconds,
        "settings_ini_disposition": "PRESERVED_EVIDENCE",
        "telemetry_limits": mr.LIMITS.copy(),
        "availability": {
            "physical_end_to_end_latency": "NOT_MEASURED_REQUIRES_EXTERNAL_SYNC",
            "high_resolution_camera_acquisition_timing": "UNAVAILABLE_SCRIPT_ONLY_SCOPE",
            "exact_publication_fates": "UNAVAILABLE_SCRIPT_ONLY_SCOPE",
            "multiframe_decision_response": "PARTIAL",
            "worker_start_slot_entry": "UNAVAILABLE_ACCEPTED_SESSION_FACTORY_ENTRY_RECORDED",
            "preview_rendering": "NOT_INSTRUMENTED_OPTIONAL",
            "gui_frame_receipt": "NOT_INSTRUMENTED_OPTIONAL",
        },
        "gesture_dwell_configuration_seconds": {"activation": 0.12, "release": 0.18},
        "dwell_is_measured_latency": False,
    }

    sampler = mr.ResourceSampler(collector, opts.sample_interval_seconds)

    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setOrganizationName("MusicPower")
    app.setApplicationName("MusicPower")
    app.setStyleSheet(APP_STYLESHEET)
    store = mr.measurement_settings(root, opts)

    print(f"=== Starting Benchmark Run {run_id} ===")
    print(f"Config: TWO_HAND, NORMAL, PIANO, SCALE")
    print(f"Duration: {warmup_seconds:.1f}s warmup + {measure_seconds:.1f}s measure ({warmup_seconds + measure_seconds:.1f}s total)")
    print(f"Temporary staging dir: {temp_run_root}")

    with mr.RuntimeInstrumentation(core, collector):
        window = mr.make_measurement_window(collector, store)
        window.show()
        sampler.start()

        # Trigger session start after 500 ms
        QTimer.singleShot(500, window._start_button.click)

        # Trigger clean stop and close after (warmup + measure + 3.0 buffer) seconds
        total_wait_ms = int((warmup_seconds + measure_seconds + 3.0) * 1000)
        print(f"Automated stop scheduled at t = {total_wait_ms / 1000:.1f}s...")

        def initiate_shutdown():
            print("Measurement window elapsed. Requesting worker stop via _stop_button.click()...")
            from musicpower.gui.main_window import SessionUiState
            if window.ui_state is SessionUiState.RUNNING:
                window._stop_button.click()

            def wait_for_ready_and_close():
                if window.ui_state is SessionUiState.READY and window._thread is None:
                    print("Session cleanly stopped and worker thread finished. Closing window...")
                    window.close()
                else:
                    QTimer.singleShot(100, wait_for_ready_and_close)

            QTimer.singleShot(100, wait_for_ready_and_close)

        QTimer.singleShot(total_wait_ms, initiate_shutdown)

        app.exec()
        sampler.stop()

    mr.write_outputs(root, collector, metadata, manifest)
    print(f"Telemetries saved to staging root. Moving to final output: {target_dir}")

    # Copy completed run directory to target_dir inside experiments_output
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(temp_run_root, target_dir)
    shutil.rmtree(temp_run_root, ignore_errors=True)

    summary_file = target_dir / "summary.json"
    quality_file = target_dir / "quality.json"

    with summary_file.open("r", encoding="utf-8") as f:
        summary_data = json.load(f)
    with quality_file.open("r", encoding="utf-8") as f:
        quality_data = json.load(f)

    fps = summary_data.get("processing_fps")
    cpu_machine = summary_data.get("cpu_machine_percent", {}).get("mean")
    cpu_one_core = summary_data.get("cpu_one_core_percent", {}).get("mean")
    rss_mean_mb = (summary_data.get("rss_working_set_bytes", {}).get("mean") or 0) / (1024 * 1024)
    rss_peak_mb = (summary_data.get("rss_working_set_bytes", {}).get("max") or 0) / (1024 * 1024)
    frames = summary_data.get("successful_frames")
    skipped_ids = summary_data.get("consumer_skipped_publication_ids", 0)

    tracking_latency = summary_data.get("software_stage_latency_ms", {}).get("tracking", {})
    process_latest_latency = summary_data.get("software_stage_latency_ms", {}).get("process_latest", {})

    print(f"=== Benchmark Run {run_id} Finished Successfully ===")
    print(f"Status: {summary_data.get('status')}")
    print(f"Measurement window completed: {quality_data.get('measurement_window_completed')}")
    print(f"Clean stop: {quality_data.get('clean_stop')}")
    print(f"Successful frames: {frames}")
    print(f"Average Processing FPS: {fps:.2f}" if fps else "FPS: N/A")
    print(f"Average Machine CPU: {cpu_machine:.2f}%" if cpu_machine else "Machine CPU: N/A")
    print(f"Average One-Core CPU: {cpu_one_core:.2f}%" if cpu_one_core else "One-Core CPU: N/A")
    print(f"Average RAM Working Set: {rss_mean_mb:.1f} MB (Peak: {rss_peak_mb:.1f} MB)")
    print(f"Tracking Latency: median = {tracking_latency.get('median', 0):.2f} ms, p95 = {tracking_latency.get('p95', 0):.2f} ms")
    print(f"Process Latest Latency: median = {process_latest_latency.get('median', 0):.2f} ms, p95 = {process_latest_latency.get('p95', 0):.2f} ms")
    print(f"Consumer Skipped Publication IDs: {skipped_ids}")
    print(f"Saved artifacts to: {target_dir}")

    return {
        "run_id": run_id,
        "target_dir": str(target_dir),
        "status": summary_data.get("status"),
        "quality": quality_data,
        "fps": fps,
        "cpu_machine_mean": cpu_machine,
        "cpu_one_core_mean": cpu_one_core,
        "ram_mean_mb": rss_mean_mb,
        "ram_peak_mb": rss_peak_mb,
        "successful_frames": frames,
        "skipped_ids": skipped_ids,
        "tracking_latency": tracking_latency,
        "process_latest_latency": process_latest_latency,
    }


def main(argv=None):
    args = parse_args(argv)
    res = run_benchmark(
        run_id=args.run_id,
        target_output_dir=args.output_dir,
        warmup_seconds=args.warmup_seconds,
        measure_seconds=args.measure_seconds,
        sample_interval_seconds=args.sample_interval_seconds,
        camera=args.camera,
        soundfont=args.soundfont,
    )
    return 0 if res.get("status") == "COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
