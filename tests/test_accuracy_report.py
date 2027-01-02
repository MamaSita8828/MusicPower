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
    def test_tracked_known_frr_distinguishes_fallbacks_from_tracked_rejections(self):
        def sample(missed_status):
            rows = []
            for sid in ("S01", "S02"):
                for label in LABELS:
                    for i in range(25):
                        missed = label != "UNKNOWN" and i < 5
                        rows.append(dict(trial(label, "UNKNOWN" if missed else label, "10"),
                                         trial_id=str(len(rows) + 1), session_id=sid,
                                         status=missed_status if missed else "TRACKED"))
            return compute_metrics(rows)

        fallback, tracked = sample("NOT_DETECTED"), sample("TRACKED")
        for data in (fallback, tracked):
            self.assertEqual(data["total_trials"], 250)
            self.assertEqual(data["known_trials"], 200)
            self.assertEqual(data["known_false_rejections"], 40)
            self.assertEqual(data["known_false_rejection_rate"], 0.2)
            self.assertEqual(data["known_accuracy"], 0.8)
            self.assertEqual(data["tracking_evidence"]["tracked_unknown_support"], 50)
        self.assertEqual(fallback["confusion_matrix_5x5"], tracked["confusion_matrix_5x5"])
        for data, support, rejected, coverage, rate in (
            (fallback, 160, 0, 0.8, 0.0), (tracked, 200, 40, 1.0, 0.2),
        ):
            with self.subTest(support=support):
                evidence = data["tracking_evidence"]
                self.assertIn("tracked_known_support", evidence)
                self.assertEqual(evidence["tracked_known_support"], support)
                self.assertEqual(evidence["tracked_known_false_rejections"], rejected)
                self.assertEqual(evidence["tracked_known_coverage"], coverage)
                self.assertEqual(evidence["tracked_known_false_rejection_rate"], rate)

    def test_cli_tracked_known_frr_uses_scored_rows_regardless_of_latency(self):
        result, data, md = self.run_cli(
            "trial_id,session_id,true_label,predicted_label,latency_ms,status\n"
            "1,S01,FIST,FIST,7,TRACKED\n"
            "2,S01,FIST,UNKNOWN,,TRACKED\n"
            "3,S01,FIST,VICTORY,bad,TRACKED\n"
            "4,S01,FIST,UNKNOWN,2,NOT_DETECTED\n"
            "5,S01,FIST,UNKNOWN,2,INVALID_LANDMARKS\n"
            "6,S01,FIST,UNKNOWN,4,SUCCESS\n"
            "7,S02,FIST,FIST,2,NOT_DETECTED\n"
            "8,S02,UNKNOWN,UNKNOWN,8,TRACKED\n"
            "9,S02,TYPO,UNKNOWN,8,TRACKED\n"
            "10,S02,FIST,UNKNOWN,8,TRACKED\n"
            "010,S02,FIST,UNKNOWN,8,TRACKED\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(data["total_trials"], 8)
        self.assertEqual(data["known_trials"], 7)
        self.assertEqual(data["known_false_rejections"], 4)
        self.assertAlmostEqual(data["known_false_rejection_rate"], 4 / 7)
        self.assertEqual(data["tracked_processing_stats"]["n"], 2)
        evidence = data["tracking_evidence"]
        self.assertIn("tracked_known_support", evidence)
        self.assertEqual(evidence["tracked_known_support"], 3)
        self.assertEqual(evidence["tracked_known_false_rejections"], 1)
        self.assertAlmostEqual(evidence["tracked_known_coverage"], 3 / 7)
        self.assertAlmostEqual(evidence["tracked_known_false_rejection_rate"], 1 / 3)
        self.assertIn("3 / 7 (42.86%)", md)
        self.assertIn("FRR среди явно TRACKED известных жестов", md)
        self.assertIn("1 / 3 (33.33%)", md)

    def test_tracked_known_frr_unavailable_without_explicit_tracking(self):
        rows = [dict(trial("FIST", "UNKNOWN"), status="SUCCESS"),
                dict(trial("FIST", "UNKNOWN"), status="NO_HAND"),
                dict(trial("FIST", "UNKNOWN"), status="NOT_DETECTED"),
                trial("FIST", "UNKNOWN"),
                dict(trial("UNKNOWN", "UNKNOWN"), status="TRACKED")]
        data = compute_metrics(rows)
        self.assertEqual(data["known_false_rejection_rate"], 1.0)
        evidence = data["tracking_evidence"]
        self.assertIn("tracked_known_support", evidence)
        self.assertEqual(evidence["tracked_known_support"], 0)
        self.assertEqual(evidence["tracked_known_false_rejections"], 0)
        self.assertEqual(evidence["tracked_known_coverage"], 0.0)
        self.assertIsNone(evidence["tracked_known_false_rejection_rate"])
        self.assertIn("0 / 0 (НЕТ ДАННЫХ)", format_markdown_report(data))

        data = compute_metrics([dict(trial("UNKNOWN", "UNKNOWN"), status="TRACKED")])
        evidence = data["tracking_evidence"]
        self.assertIsNone(evidence["tracked_known_coverage"])
        self.assertIsNone(evidence["tracked_known_false_rejection_rate"])


    def test_tracked_processing_does_not_pool_fallbacks(self):
        rows = []
        for sid in ("S01", "S02"):
            for label in LABELS:
                for i in range(25):
                    tracked = i == 0
                    rows.append(dict(trial(label, label if tracked else "UNKNOWN",
                                           "40" if tracked else "2"),
                                     trial_id=str(len(rows) + 1), session_id=sid,
                                     status="TRACKED" if tracked else "NOT_DETECTED"))
        data = compute_metrics(rows)
        self.assertEqual(data["latency_stats"], {
            "n": 250, "mean_ms": 3.52, "median_ms": 2, "p95_ms": 2,
        })
        self.assertIn("tracked_processing_stats", data)
        tracked = data["tracked_processing_stats"]
        self.assertEqual(tracked["n"], 10)
        self.assertEqual(tracked["tracked_rows"], 10)
        self.assertEqual(tracked["coverage"], 1.0)
        self.assertEqual(tracked["median_ms"], 40)
        self.assertEqual(tracked["p95_ms"], 40)
        # TRACKED includes true UNKNOWN and is not a correctness filter.
        self.assertEqual(data["tracking_evidence"]["tracked_unknown_support"], 2)
        md = format_markdown_report(data)
        self.assertIn("Все записанные интервалы обработки", md)
        self.assertIn("TRACKED", md)
        self.assertIn("40.00 мс", md)
        self.assertNotIn("< 28 мс", md)
        self.assertNotIn("Задержка этапа классификации", md)

    def test_tracked_processing_preserves_historical_percentile_convention(self):
        rows = [dict(trial("FIST", "UNKNOWN", "10"), status="TRACKED") for _ in range(19)]
        rows.append(dict(trial("UNKNOWN", "FIST", "100"), status="TRACKED"))
        data = compute_metrics(rows)
        self.assertIn("tracked_processing_stats", data)
        self.assertEqual(data["tracked_processing_stats"]["median_ms"], 10)
        self.assertEqual(data["tracked_processing_stats"]["p95_ms"], 100)
        self.assertEqual(data["latency_stats"]["p95_ms"], 100)

    def test_tracked_timing_coverage_counts_only_scored_rows(self):
        rows = [dict(trial("UNKNOWN", "FIST", "0"), trial_id="1", status="TRACKED"),
                dict(trial("FIST", "UNKNOWN", ""), trial_id="2", status="TRACKED"),
                dict(trial("FIST", "FIST", "NaN"), trial_id="3", status="TRACKED"),
                dict(trial("FIST", "FIST", "-1"), trial_id="4", status="TRACKED"),
                dict(trial("FIST", "UNKNOWN", "2"), trial_id="5", status="INVALID_LANDMARKS"),
                dict(trial("TYPO", "FIST", "999"), trial_id="6", status="TRACKED"),
                dict(trial("FIST", "FIST", "999"), trial_id="7", status="TRACKED"),
                dict(trial("FIST", "FIST", "999"), trial_id="07", status="TRACKED")]
        data = compute_metrics(rows)
        self.assertIn("tracked_processing_stats", data)
        tracked = data["tracked_processing_stats"]
        self.assertEqual(tracked["tracked_rows"], 4)
        self.assertEqual(tracked["n"], 1)
        self.assertEqual(tracked["coverage"], 0.25)
        self.assertEqual(tracked["missing"], 1)
        self.assertEqual(tracked["invalid"], 2)
        self.assertEqual(tracked["median_ms"], 0)
        self.assertEqual(tracked["p95_ms"], 0)
        self.assertEqual(data["input_quality"]["latency_missing"], 1)
        self.assertEqual(data["input_quality"]["latency_invalid"], 2)

    def test_no_explicit_tracked_processing_evidence_is_unavailable(self):
        for rows in (
            [trial("FIST", "FIST", "3")],
            [dict(trial("FIST", "FIST", "3"), status="SUCCESS"),
             dict(trial("FIST", "UNKNOWN", "1"), status="NO_HAND"),
             dict(trial("UNKNOWN", "UNKNOWN", "2"), status="NOT_DETECTED")],
        ):
            with self.subTest(rows=rows):
                data = compute_metrics(rows)
                self.assertIn("tracked_processing_stats", data)
                tracked = data["tracked_processing_stats"]
                self.assertEqual(tracked["tracked_rows"], 0)
                self.assertEqual(tracked["n"], 0)
                self.assertIsNone(tracked["coverage"])
                self.assertIsNone(tracked["median_ms"])
                self.assertIsNone(tracked["p95_ms"])
                self.assertGreater(data["latency_stats"]["n"], 0)
        data = compute_metrics([dict(trial("FIST", "FIST"), status="TRACKED")])
        self.assertIn("tracked_processing_stats", data)
        tracked = data["tracked_processing_stats"]
        self.assertEqual(tracked["coverage"], 0)
        self.assertEqual(tracked["missing"], 1)
        self.assertIsNone(tracked["median_ms"])

    def test_cli_reports_tracked_processing_and_legacy_interval_boundaries(self):
        result, data, md = self.run_cli(
            "trial_id,session_id,true_label,predicted_label,latency_ms,status\n"
            "1,S01,UNKNOWN,UNKNOWN,40,TRACKED\n"
            "2,S01,FIST,UNKNOWN,2,NOT_DETECTED\n"
            "3,S02,FIST,FIST,3,SUCCESS\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("tracked_processing_stats", data)
        self.assertEqual(data["tracked_processing_stats"]["p95_ms"], 40)
        self.assertEqual(data["tracked_processing_stats"]["n"], 1)
        self.assertEqual(data["latency_stats"]["n"], 3)
        self.assertEqual(data["latency_scope"]["pooled"], "all_recorded_processing_intervals")
        self.assertEqual(data["latency_scope"]["legacy_boundaries"], "unknown")
        self.assertIn("границы старых замеров неизвестны", md)
        self.assertIn("отдельного таймера классификатора", md)
        self.assertNotIn("< 28 мс", md)

    def test_tracked_unknown_rejection_is_separate_from_label_only_metrics(self):
        def sample(status):
            rows = []
            for sid in ("S01", "S02"):
                for label in LABELS:
                    for _ in range(25):
                        rows.append(dict(trial(label, label, "10"), trial_id=str(len(rows)+1),
                                         session_id=sid, status=status if label == "UNKNOWN" else "TRACKED"))
            return compute_metrics(rows)

        tracked, absent = sample("TRACKED"), sample("NOT_DETECTED")
        legacy = sample("SUCCESS")
        for report in (tracked, absent, legacy):
            self.assertEqual(report["total_trials"], 250)
            self.assertEqual(report["rejection_recall"], 1.0)
            self.assertEqual(report["scored_row_coverage"]["status"], "matches")
        for report, support, recall in ((tracked, 50, 1.0), (absent, 0, None), (legacy, 0, None)):
            section = report["tracking_evidence"]
            self.assertEqual(section["tracked_unknown_support"], support)
            self.assertEqual(section["tracked_unknown_rejection_recall"], recall)
        self.assertEqual(absent["tracking_evidence"]["status_counts"]["not_detected"], 50)
        self.assertEqual(legacy["tracking_evidence"]["status_counts"]["legacy_success"], 50)
        self.assertIn("N=0", format_markdown_report(absent))

    def test_tracking_evidence_filters_scored_rows_and_counts_false_accepts(self):
        rows = [dict(trial("UNKNOWN", "UNKNOWN"), trial_id="1", status="TRACKED"),
                dict(trial("UNKNOWN", "FIST"), trial_id="2", status="TRACKED"),
                dict(trial("UNKNOWN", "UNKNOWN"), trial_id="3", status="INVALID_LANDMARKS"),
                dict(trial("UNKNOWN", "UNKNOWN"), trial_id="4", status="NO_HAND"),
                dict(trial("FIST", "UNKNOWN"), trial_id="5"),
                dict(trial("TYPO", "UNKNOWN"), trial_id="6", status="TRACKED"),
                dict(trial("UNKNOWN", "UNKNOWN"), trial_id="7", status="TRACKED"),
                dict(trial("UNKNOWN", "UNKNOWN"), trial_id="07", status="TRACKED")]
        data = compute_metrics(rows)
        section = data["tracking_evidence"]
        self.assertEqual(section["tracked_unknown_support"], 2)
        self.assertEqual(section["tracked_unknown_rejection_recall"], 0.5)
        self.assertEqual(section["tracked_unknown_false_acceptance_rate"], 0.5)
        self.assertEqual(section["status_counts"], {"tracked": 2, "not_detected": 0,
                         "invalid_landmarks": 1, "legacy_success": 0,
                         "legacy_no_hand": 1, "unspecified": 1, "unrecognized": 0})

    def test_low_scores_do_not_claim_historical_targets_met(self):
        rows = [
            trial(label, "FIST" if label != "FIST" else "VICTORY", "40")
            for label in LABELS
            for _ in range(50)
        ]
        report = format_markdown_report(compute_metrics(rows))
        metric_rows = [line for line in report.splitlines() if "НЕ ДОСТИГНУТ" in line]
        self.assertEqual(len(metric_rows), 4)
        self.assertNotIn("| СООТВЕТСТВУЕТ |", report)
        self.assertNotIn("ДОСТИГНУТ (< 5 мс)", report)
        self.assertIn("40.00 мс", report)

    def test_perfect_scores_compare_without_claiming_scientific_acceptance(self):
        rows = [trial(label, label, "10") for label in LABELS for _ in range(50)]
        report = format_markdown_report(compute_metrics(rows))
        self.assertEqual(
            sum(line.endswith("| ДОСТИГНУТ |") for line in report.splitlines()),
            4,
        )
        self.assertIn("исторические ориентиры", report.lower())
        self.assertIn("не являются критериями научной приёмки", report.lower())

    def test_strict_targets_reject_exact_boundary(self):
        rows = [trial(label, label, "28") for label in LABELS[:4] for _ in range(50)]
        rows += [trial("UNKNOWN", "UNKNOWN", "28")] * 45
        rows += [trial("UNKNOWN", "FIST", "28")] * 5
        report = format_markdown_report(compute_metrics(rows))
        self.assertIn("| Rejection Recall (UNKNOWN) | > 90,0 % | 90.00% | НЕ ДОСТИГНУТ |", report)
        self.assertIn("28.00 мс", report)
        self.assertNotIn("< 28 мс", report)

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
        self.assertNotIn("< 28 мс", report)
        self.assertIn("10.00 мс", report)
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
            self.assertEqual(data["input_quality"]["trial_id_check"], "unavailable")
            self.assertIsNone(data["input_quality"]["duplicate_trial_ids"])
            self.assertNotIn("< 28 мс", md)
            self.assertIn("Все записанные интервалы обработки", md)
            self.assertIn("НЕТ ДАННЫХ", md)

    def run_cli(self, csv_text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            csv_file = path / "trials.csv"
            csv_file.write_text(csv_text, encoding="utf-8")
            output = path / "report"
            root = Path(__file__).resolve().parents[1]
            result = subprocess.run(
                [sys.executable, "-B", str(root / "scripts/calculate_accuracy_metrics.py"),
                 "--csv", str(csv_file), "--output-dir", str(output)],
                capture_output=True, text=True, encoding="utf-8", check=False,
            )
            json_path = output / "accuracy_metrics.json"
            md_path = output / "accuracy_report.md"
            data = json.loads(json_path.read_text(encoding="utf-8")) if json_path.exists() else None
            md = md_path.read_text(encoding="utf-8") if md_path.exists() else None
            return result, data, md

    def test_invalid_labels_are_excluded_not_counted_as_unknown(self):
        data = compute_metrics([
            trial("UNKNOWN", "UNKNOWN", "8"),
            trial("UNKNOWN", "UNKNWON", "730"),
            trial("FIST", None, "830"),
            trial("FISST", "FIST", "930"),
            trial(None, "FIST", "940"),
            trial("FIST", "UNKNOWN", "12"),
        ])
        self.assertEqual(data["total_trials"], 2)
        self.assertEqual(data["overall_accuracy"], 0.5)
        self.assertEqual(data["known_false_rejections"], 1)
        self.assertEqual(data["per_class"]["UNKNOWN"]["correct"], 1)
        self.assertEqual(data["latency_stats"]["n"], 2)
        self.assertEqual(data["latency_stats"]["mean_ms"], 10)
        self.assertEqual(data["input_quality"]["rows_read"], 6)
        self.assertEqual(data["input_quality"]["rows_excluded"], 4)
        self.assertEqual(data["input_quality"]["excluded_by_reason"], {
            "invalid_true_label": 2, "invalid_predicted_label": 2,
        })
        self.assertEqual(data["input_quality"]["trial_id_check"], "unavailable")

    def test_collector_duplicate_ids_across_sessions_exclude_every_copy(self):
        result, data, markdown = self.run_cli(
            "trial_id,session_id,true_label,predicted_label,latency_ms,status\n"
            "1,S01,UNKNOWN,UNKNOWN,10,SUCCESS\n"
            "01,S02,FIST,FIST,10,SUCCESS\n"
            "2,S01,FIST,UNKNOWN,6,NO_HAND\n"
            "3,S02,FIST,VICTORY,not-a-number,SUCCESS\n"
            ",S02,FIST,FIST,10,SUCCESS\n"
            "0,S02,FIST,FIST,10,SUCCESS\n"
            "6,S02,FIST,FIST,,SUCCESS\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(data["total_trials"], 3)
        self.assertAlmostEqual(data["overall_accuracy"], 1 / 3)
        self.assertEqual(data["known_false_rejections"], 1)
        self.assertEqual(data["latency_stats"]["n"], 1)
        self.assertEqual(data["input_quality"], {
            "rows_read": 7, "rows_scored": 3, "rows_excluded": 4,
            "excluded_by_reason": {"duplicate_trial_id": 2,
                                  "missing_trial_id": 1, "invalid_trial_id": 1},
            "trial_id_check": "incomplete", "duplicate_trial_ids": 1,
            "latency_missing": 1, "latency_invalid": 1,
        })
        self.assertIn("duplicate_trial_id", markdown)

    def test_ragged_rows_do_not_turn_into_scored_legacy_trials(self):
        result, data, _ = self.run_cli(
            "true_label,predicted_label,latency_ms\n"
            "FIST,FIST\n"
            "FIST,FIST,8,SUCCESS\n"
            "FIST,FIST,\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(data["total_trials"], 1)
        self.assertEqual(data["input_quality"]["excluded_by_reason"], {"malformed_row": 2})
        self.assertEqual(data["latency_stats"]["n"], 0)

    def test_malformed_header_or_csv_fails_with_no_report(self):
        for payload in (
            "true_label,true_label,latency_ms\nFIST,FIST,3\n",
            "wrong,predicted_label,latency_ms\nFIST,FIST,3\n",
            'true_label,predicted_label,latency_ms\nFIST,"FIST,3\n',
        ):
            with self.subTest(payload=payload):
                result, data, markdown = self.run_cli(payload)
                self.assertEqual(result.returncode, 1)
                self.assertIn("Invalid trial CSV", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertIsNone(data)
                self.assertIsNone(markdown)

    def test_balanced_scored_rows_with_exclusions_do_not_claim_targets(self):
        rows = [trial(label, label, "10") for label in LABELS for _ in range(50)]
        rows.append(trial("TYPO", "FIST", "10"))
        data = compute_metrics(rows)
        self.assertEqual(data["total_trials"], 250)
        self.assertEqual(data["overall_accuracy"], 1)
        self.assertEqual(data["input_quality"]["rows_excluded"], 1)
        markdown = format_markdown_report(data)
        self.assertIn("invalid_true_label", markdown)
        self.assertNotIn("| ДОСТИГНУТ |", markdown)
        self.assertEqual(sum(line.endswith("| НЕ ОЦЕНЕНО |") for line in markdown.splitlines()), 4)


    def test_session_coverage_balanced_and_crossed_with_same_aggregate_metrics(self):
        def sample(first_session_counts):
            rows = []
            for label, first_count in zip(LABELS, first_session_counts):
                for i in range(50):
                    row = trial(label, label if i % 5 else "FIST", str(i))
                    row.update(trial_id=str(len(rows) + 1), session_id="S01" if i < first_count else "S02")
                    rows.append(row)
            return compute_metrics(rows)

        balanced = sample([25] * 5)
        crossed = sample([50, 50, 25, 0, 0])
        self.assertIn("scored_row_coverage", balanced)
        complete = balanced.pop("scored_row_coverage")
        incomplete = crossed.pop("scored_row_coverage")
        self.assertEqual(balanced, crossed)
        self.assertEqual(complete["status"], "matches")
        self.assertEqual(incomplete["status"], "mismatch")
        self.assertEqual(complete["cells"]["S01"]["FIST"], {
            "expected": 25, "scored": 25, "missing": 0, "excess": 0,
        })
        self.assertEqual(incomplete["cells"]["S02"]["FIST"], {
            "expected": 25, "scored": 0, "missing": 25, "excess": 0,
        })
        self.assertEqual(incomplete["cells"]["S02"]["UNKNOWN"], {
            "expected": 25, "scored": 50, "missing": 0, "excess": 25,
        })
        self.assertEqual(incomplete["cells"]["S01"]["VICTORY"]["scored"], 25)
        self.assertEqual(incomplete["attributed_scored_rows"], 250)

    def test_session_coverage_24_26_and_single_session_mismatch(self):
        for count in (24, 50):
            with self.subTest(count=count):
                rows = []
                for label in LABELS:
                    for i in range(50):
                        row = trial(label, label, "5")
                        row.update(trial_id=str(len(rows) + 1), session_id="S01" if i < count else "S02")
                        rows.append(row)
                data = compute_metrics(rows)
                self.assertIn("scored_row_coverage", data)
                coverage = data["scored_row_coverage"]
                self.assertEqual(coverage["status"], "mismatch")
                self.assertEqual(coverage["cells"]["S01"]["OPEN_PALM"], {
                    "expected": 25, "scored": count,
                    "missing": max(25 - count, 0), "excess": max(count - 25, 0),
                })
                self.assertEqual(coverage["cells"]["S02"]["UNKNOWN"]["scored"], 50 - count)

    def test_session_coverage_legacy_unavailable_no_invented_counts(self):
        rows = [trial(label, label, "5") for label in LABELS for _ in range(50)]
        data = compute_metrics(rows)
        self.assertIn("scored_row_coverage", data)
        coverage = data["scored_row_coverage"]
        self.assertEqual(coverage["status"], "unavailable")
        self.assertEqual(coverage["cells"]["S01"]["UNKNOWN"], {
            "expected": 25, "scored": None, "missing": None, "excess": None,
        })
        self.assertEqual(data["total_trials"], 250)
        self.assertEqual(data["input_quality"]["trial_id_check"], "unavailable")
        self.assertEqual(coverage["missing_session_rows"], 250)

    def test_session_coverage_only_scored_rows_includes_invalid_latency_and_no_hand(self):
        result, data, md = self.run_cli(
            "trial_id,session_id,true_label,predicted_label,latency_ms,status\n"
            "1,S01,FIST,FIST,5,SUCCESS\n"
            "01,S02,OPEN_PALM,OPEN_PALM,5,SUCCESS\n"
            "2,S01,FIST,UNKNOWN,not-a-number,NO_HAND\n"
            "3,S02,UNKNOWN,UNKNOWN,,SUCCESS\n"
            "4,S03,INDEX_UP,INDEX_UP,5,SUCCESS\n"
            "5,,VICTORY,VICTORY,5,SUCCESS\n"
            "6,S01,TYPO,FIST,5,SUCCESS\n"
            "7,S02,UNKNOWN,TYPO,5,SUCCESS\n"
            "8,S01,FIST,FIST,5\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("scored_row_coverage", data)
        coverage = data["scored_row_coverage"]
        self.assertEqual(coverage["status"], "mismatch")
        self.assertEqual(coverage["attributed_scored_rows"], 2)
        self.assertEqual(coverage["missing_session_rows"], 1)
        self.assertEqual(coverage["unknown_session_rows"], 1)
        self.assertEqual(data["total_trials"], 4)
        self.assertEqual(data["known_false_rejections"], 1)
        self.assertEqual(data["latency_stats"]["n"], 2)
        self.assertEqual(coverage["cells"]["S01"]["FIST"]["scored"], 1)
        self.assertEqual(coverage["cells"]["S02"]["UNKNOWN"]["scored"], 1)
        self.assertEqual(coverage["cells"]["S02"]["OPEN_PALM"]["scored"], 0)
        self.assertIn("scored-row coverage", md)
        self.assertIn("`mismatch`", md)
        self.assertIn("| S01 | FIST | 25 | 1 | 24 | 0 |", md)

    def test_missing_and_unknown_session_ids_do_not_hide_coverage_mismatch(self):
        rows = [trial(label, label, "5") for label in LABELS for _ in range(50)]
        # Construct the exact reference assignment without relying on ID identity.
        for i, row in enumerate(rows):
            row["session_id"] = "S01" if i % 50 < 25 else "S02"
        rows.append(dict(trial("FIST", "FIST"), session_id="S99"))
        rows.append(dict(trial("FIST", "FIST"), session_id=" "))
        data = compute_metrics(rows)
        self.assertIn("scored_row_coverage", data)
        coverage = data["scored_row_coverage"]
        self.assertEqual(coverage["status"], "mismatch")
        self.assertEqual(coverage["attributed_scored_rows"], 250)
        self.assertEqual(coverage["unknown_session_rows"], 1)
        self.assertEqual(coverage["missing_session_rows"], 1)
