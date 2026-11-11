"""Aggregate telemetry results from 3 benchmark runs and produce Table 9 / Table 13.

Calculates:
- Average processing FPS and dynamics
- CPU utilization (machine-normalized and one-core equivalent)
- RAM working set (mean and peak in MB)
- Frame processing stages: MediaPipe tracking, gesture recognition, stabilizer, controller, total frame
- Skipped frames / sequence gaps
- Medians across the 3 independent runs
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import statistics
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[1]


def load_run(run_dir: Path) -> dict:
    summary_path = run_dir / "summary.json"
    quality_path = run_dir / "quality.json"
    metadata_path = run_dir / "metadata.json"

    if not summary_path.is_file():
        raise FileNotFoundError(f"Missing summary.json in {run_dir}")

    with summary_path.open("r", encoding="utf-8") as f:
        summary = json.load(f)
    with quality_path.open("r", encoding="utf-8") as f:
        quality = json.load(f)
    with metadata_path.open("r", encoding="utf-8") as f:
        metadata = json.load(f)

    # Read frame_samples.csv to analyze frame dynamics
    frame_csv = run_dir / "frame_samples.csv"
    frame_intervals_ms = []
    if frame_csv.is_file():
        with frame_csv.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            prev_at = None
            for row in reader:
                if row.get("phase") == "MEASURE" and row.get("status") == "success":
                    t_entry = row.get("t_process_entry_perf_ns")
                    if t_entry:
                        val = int(t_entry)
                        if prev_at is not None:
                            diff_ms = (val - prev_at) / 1e6
                            if diff_ms > 0:
                                frame_intervals_ms.append(diff_ms)
                        prev_at = val

    return {
        "run_dir": str(run_dir),
        "run_name": run_dir.name,
        "summary": summary,
        "quality": quality,
        "metadata": metadata,
        "frame_intervals_ms": frame_intervals_ms,
    }


def aggregate_runs(benchmark_dirs: list[Path]) -> dict:
    runs = [load_run(d) for d in benchmark_dirs]
    if not runs:
        raise ValueError("No benchmark runs found to aggregate.")

    results = []
    for r in runs:
        s = r["summary"]
        q = r["quality"]
        rates = s.get("processing_rate_bins", [])
        fps_values = [b["fps"] for b in rates if b.get("fps") is not None]

        fps_avg = s.get("processing_fps")
        fps_min = min(fps_values) if fps_values else (fps_avg or 0.0)
        fps_max = max(fps_values) if fps_values else (fps_avg or 0.0)

        cpu_machine = s.get("cpu_machine_percent", {})
        cpu_one_core = s.get("cpu_one_core_percent", {})
        rss = s.get("rss_working_set_bytes", {})

        tracking = s.get("software_stage_latency_ms", {}).get("tracking", {})
        process_latest = s.get("software_stage_latency_ms", {}).get("process_latest", {})
        stabilizer = s.get("software_stage_latency_ms", {}).get("stabilizer", {})
        controller = s.get("software_stage_latency_ms", {}).get("controller", {})

        successful_frames = s.get("successful_frames", 0)
        skipped_ids = s.get("consumer_skipped_publication_ids", 0)
        process_calls = s.get("process_latest_calls", 0)
        no_frame_polls = s.get("no_frame_polls", 0)

        # In a real-time camera loop, publication frames may be overwritten if consumer takes longer
        total_published = successful_frames + skipped_ids
        skip_rate_pct = (skipped_ids / total_published * 100) if total_published > 0 else 0.0

        run_metrics = {
            "run_name": r["run_name"],
            "status": s.get("status"),
            "clean_stop": q.get("clean_stop"),
            "measurement_window_completed": q.get("measurement_window_completed"),
            "fps_avg": fps_avg,
            "fps_min": fps_min,
            "fps_max": fps_max,
            "cpu_machine_mean": cpu_machine.get("mean"),
            "cpu_machine_median": cpu_machine.get("median"),
            "cpu_machine_p95": cpu_machine.get("p95"),
            "cpu_machine_max": cpu_machine.get("max"),
            "cpu_one_core_mean": cpu_one_core.get("mean"),
            "cpu_one_core_p95": cpu_one_core.get("p95"),
            "ram_mean_mb": (rss.get("mean") or 0) / (1024 * 1024),
            "ram_median_mb": (rss.get("median") or 0) / (1024 * 1024),
            "ram_p95_mb": (rss.get("p95") or 0) / (1024 * 1024),
            "ram_peak_mb": (rss.get("max") or 0) / (1024 * 1024),
            "tracking_median_ms": tracking.get("median"),
            "tracking_p95_ms": tracking.get("p95"),
            "stabilizer_median_ms": stabilizer.get("median"),
            "stabilizer_p95_ms": stabilizer.get("p95"),
            "controller_median_ms": controller.get("median"),
            "controller_p95_ms": controller.get("p95"),
            "process_latest_median_ms": process_latest.get("median"),
            "process_latest_p95_ms": process_latest.get("p95"),
            "successful_frames": successful_frames,
            "skipped_frames": skipped_ids,
            "skip_rate_pct": skip_rate_pct,
            "process_calls": process_calls,
            "no_frame_polls": no_frame_polls,
            "measured_duration_s": s.get("actual_measure_duration_seconds"),
        }
        results.append(run_metrics)

    # Compute medians across runs
    def median_of(field: str) -> float | None:
        vals = [r[field] for r in results if r.get(field) is not None]
        return statistics.median(vals) if vals else None

    summary_median = {
        "fps_avg": median_of("fps_avg"),
        "fps_min": median_of("fps_min"),
        "fps_max": median_of("fps_max"),
        "cpu_machine_mean": median_of("cpu_machine_mean"),
        "cpu_machine_median": median_of("cpu_machine_median"),
        "cpu_machine_p95": median_of("cpu_machine_p95"),
        "cpu_machine_max": median_of("cpu_machine_max"),
        "cpu_one_core_mean": median_of("cpu_one_core_mean"),
        "ram_mean_mb": median_of("ram_mean_mb"),
        "ram_median_mb": median_of("ram_median_mb"),
        "ram_p95_mb": median_of("ram_p95_mb"),
        "ram_peak_mb": median_of("ram_peak_mb"),
        "tracking_median_ms": median_of("tracking_median_ms"),
        "tracking_p95_ms": median_of("tracking_p95_ms"),
        "stabilizer_median_ms": median_of("stabilizer_median_ms"),
        "stabilizer_p95_ms": median_of("stabilizer_p95_ms"),
        "controller_median_ms": median_of("controller_median_ms"),
        "controller_p95_ms": median_of("controller_p95_ms"),
        "process_latest_median_ms": median_of("process_latest_median_ms"),
        "process_latest_p95_ms": median_of("process_latest_p95_ms"),
        "skipped_frames": median_of("skipped_frames"),
        "skip_rate_pct": median_of("skip_rate_pct"),
        "successful_frames": median_of("successful_frames"),
    }

    report = {
        "runs": results,
        "median": summary_median,
    }
    return report


def main(benchmark_dir: Path | None = None):
    bench_dir = benchmark_dir or (REPO_ROOT / "experiments_output/benchmarks")
    run_dirs = sorted([d for d in bench_dir.iterdir() if d.is_dir() and d.name.startswith("run_")], key=lambda p: p.name)

    if not run_dirs:
        print(f"No run directories found in {bench_dir}")
        return 1

    report = aggregate_runs(run_dirs)
    out_json = bench_dir / "aggregated_results.json"
    with out_json.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print("=== Aggregated Benchmark Report ===")
    print(f"Runs analyzed: {len(report['runs'])}")
    for r in report["runs"]:
        print(f"\n--- {r['run_name']} ---")
        print(f"  FPS: avg={r['fps_avg']:.2f}, min={r['fps_min']:.2f}, max={r['fps_max']:.2f}")
        print(f"  CPU machine: mean={r['cpu_machine_mean']:.2f}%, peak={r['cpu_machine_max']:.2f}%")
        print(f"  CPU 1-core:  mean={r['cpu_one_core_mean']:.2f}%")
        print(f"  RAM: mean={r['ram_mean_mb']:.1f} MB, peak={r['ram_peak_mb']:.1f} MB")
        print(f"  Tracking: median={r['tracking_median_ms']:.2f} ms, p95={r['tracking_p95_ms']:.2f} ms")
        print(f"  Process Latest: median={r['process_latest_median_ms']:.2f} ms, p95={r['process_latest_p95_ms']:.2f} ms")
        print(f"  Successful frames: {r['successful_frames']}, skipped IDs: {r['skipped_frames']} ({r['skip_rate_pct']:.2f}%)")

    m = report["median"]
    print("\n=== MEDIAN ACROSS RUNS ===")
    print(f"  FPS (avg / min): {m['fps_avg']:.2f} / {m['fps_min']:.2f}")
    print(f"  CPU Machine % (mean / peak): {m['cpu_machine_mean']:.2f}% / {m['cpu_machine_max']:.2f}%")
    print(f"  RAM MB (mean / peak): {m['ram_mean_mb']:.1f} MB / {m['ram_peak_mb']:.1f} MB")
    print(f"  Tracking latency (median / p95): {m['tracking_median_ms']:.2f} ms / {m['tracking_p95_ms']:.2f} ms")
    print(f"  Process Latest latency (median / p95): {m['process_latest_median_ms']:.2f} ms / {m['process_latest_p95_ms']:.2f} ms")
    print(f"  Skipped frames: {m['skipped_frames']} ({m['skip_rate_pct']:.2f}%)")
    print(f"\nReport written to: {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
