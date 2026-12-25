"""Synthetic software checks for the offline accuracy report; no hardware."""

import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.calculate_accuracy_metrics import compute_metrics, format_markdown_report

LABELS = ["OPEN_PALM", "FIST", "VICTORY", "INDEX_UP", "UNKNOWN"]


def trial(true, predicted, latency=""):
    return {"true_label": true, "predicted_label": predicted, "latency_ms": latency}


class AccuracyReportTests(unittest.TestCase):
    def test_low_scores_do_not_claim_historical_targets_met(self):
        rows = [
            trial(label, "FIST" if label != "FIST" else "VICTORY", "40")
            for label in LABELS
            for _ in range(50)
        ]
        report = format_markdown_report(compute_metrics(rows))
        metric_rows = [line for line in report.splitlines() if "НЕ ДОСТИГНУТ" in line]
        self.assertEqual(len(metric_rows), 5)
        self.assertNotIn("| СООТВЕТСТВУЕТ |", report)
        self.assertNotIn("ДОСТИГНУТ (< 5 мс)", report)
        self.assertIn("40.00 мс", report)

    def test_perfect_scores_compare_without_claiming_scientific_acceptance(self):
        rows = [trial(label, label, "10") for label in LABELS for _ in range(50)]
        report = format_markdown_report(compute_metrics(rows))
        self.assertEqual(
            sum(line.endswith("| ДОСТИГНУТ |") for line in report.splitlines()),
            5,
        )
        self.assertIn("исторические ориентиры", report.lower())
        self.assertIn("не являются критериями научной приёмки", report.lower())

    def test_strict_targets_reject_exact_boundary(self):
        rows = [trial(label, label, "28") for label in LABELS[:4] for _ in range(50)]
        rows += [trial("UNKNOWN", "UNKNOWN", "28")] * 45
        rows += [trial("UNKNOWN", "FIST", "28")] * 5
        report = format_markdown_report(compute_metrics(rows))
        self.assertIn("| Rejection Recall (UNKNOWN) | > 90,0 % | 90.00% | НЕ ДОСТИГНУТ |", report)
        self.assertIn("| Задержка распознавания (p95) | < 28 мс | 28.00 мс | НЕ ДОСТИГНУТ |", report)

    def test_partial_sample_prints_actual_denominators_and_no_target_claim(self):
        report = format_markdown_report(compute_metrics([trial("FIST", "FIST", "3")]))
        self.assertIn("Общая Accuracy (N=1)", report)
        self.assertIn("Accuracy по 4 известным жестам (N=1)", report)
        self.assertNotIn("Общая Accuracy (250 попыток)", report)
        self.assertNotIn("Accuracy по 4 известным жестам (200 попыток)", report)
        self.assertNotIn("| ДОСТИГНУТ |", report)
        self.assertIn("НЕ ОЦЕНЕНО", report)
        self.assertIn("UNKNOWN (Rejection Recall)**: **НЕТ ДАННЫХ**", report)

    def test_nonfinite_or_negative_latencies_are_not_observations(self):
        rows = [
            trial("FIST", "FIST", value)
            for value in ("NaN", "Inf", "-1", "not-a-number", "0", "4")
        ]
        data = compute_metrics(rows)["latency_stats"]
        self.assertEqual(data["n"], 2)
        self.assertEqual(data["mean_ms"], 2)
        self.assertEqual(data["p95_ms"], 4)

    def test_missing_some_latencies_is_not_a_historical_target_result(self):
        rows = [trial(label, label, "10") for label in LABELS for _ in range(50)]
        rows[0]["latency_ms"] = ""
        report = format_markdown_report(compute_metrics(rows))
        self.assertIn("| Задержка распознавания (p95) | < 28 мс | 10.00 мс | НЕ ОЦЕНЕНО |", report)
        self.assertIn("N=249", report)

    def test_cli_without_latency_generates_json_and_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            csv_file = path / "synthetic.csv"
            with csv_file.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=["true_label", "predicted_label", "latency_ms"])
                writer.writeheader()
                writer.writerows([trial(label, label) for label in LABELS for _ in range(50)])
            root = Path(__file__).resolve().parents[1]
            result = subprocess.run(
                [sys.executable, "-B", str(root / "scripts/calculate_accuracy_metrics.py"),
                 "--csv", str(csv_file), "--output-dir", str(path)],
                capture_output=True, text=True, encoding="utf-8", check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads((path / "accuracy_metrics.json").read_text(encoding="utf-8"))
            md = (path / "accuracy_report.md").read_text(encoding="utf-8")
            self.assertEqual(data["latency_stats"]["n"], 0)
            self.assertIsNone(data["latency_stats"]["p95_ms"])
            self.assertIn("| Задержка распознавания (p95) | < 28 мс | НЕТ ДАННЫХ | НЕ ОЦЕНЕНО |", md)
