"""Automatic accuracy evaluation script for 250-trial MusicPower dataset.

Performs:
- Construction of 5x5 confusion matrix
- Per-class metrics: Support, Correct, TP, FP, FN, Precision, Recall, F1
- Overall Accuracy (all 250 trials)
- Known Gestures Accuracy (200 trials of OPEN_PALM, FIST, VICTORY, INDEX_UP)
- Macro-F1 across 4 known gestures
- Rejection Recall / UNKNOWN detection accuracy on unsupported poses (50 trials)
- False Acceptance Rate (FAR) and False Rejection Rate (FRR)
- Ready-to-copy Markdown and JSON structures for Chapter 4 report tables
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
from math import isfinite
from pathlib import Path
import sys

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[1]

LABELS = ["OPEN_PALM", "FIST", "VICTORY", "INDEX_UP", "UNKNOWN"]
SHORT_LABELS = {"OPEN_PALM": "OP", "FIST": "FI", "VICTORY": "VI", "INDEX_UP": "IX", "UNKNOWN": "UN"}
KNOWN_LABELS = ["OPEN_PALM", "FIST", "VICTORY", "INDEX_UP"]
_MISSING_CSV_FIELD = object()
# Session allocation from the historical reference plan; counts are not
# proof of acquisition, valid poses, or scientific acceptance.
REFERENCE_SESSIONS = ("S01", "S02")
REFERENCE_TRIALS_PER_CELL = 25
TRACKING_STATUS_KEYS = {
    "TRACKED": "tracked", "NOT_DETECTED": "not_detected",
    "INVALID_LANDMARKS": "invalid_landmarks", "SUCCESS": "legacy_success",
    "NO_HAND": "legacy_no_hand",
}


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Calculate accuracy metrics for 250-trial dataset.")
    parser.add_argument(
        "--csv",
        type=Path,
        default=REPO_ROOT / "experiments_output/accuracy_trials.csv",
        help="Path to accuracy_trials.csv",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=REPO_ROOT / "experiments_output",
        help="Directory to save JSON and MD reports",
    )
    return parser.parse_args(argv)


def read_trial_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, restval=_MISSING_CSV_FIELD, strict=True)
        header = reader.fieldnames or []
        if (any(not name.strip() for name in header)
                or len(header) != len(set(header))
                or not {"true_label", "predicted_label"}.issubset(header)):
            raise ValueError("expected unique, non-blank headers including true_label and predicted_label")
        return list(reader)


def normalized_trial_id(raw: object) -> str | None:
    # Collector IDs are positive decimal integers, global within a CSV.
    if isinstance(raw, str):
        value = raw.strip()
        if value.isascii() and value.isdecimal():
            return value.lstrip("0") or None
    return None


def compute_metrics(trials: list[dict]) -> dict:
    if not trials:
        raise ValueError("No trial records provided.")

    label_to_idx = {name: i for i, name in enumerate(LABELS)}
    n_classes = len(LABELS)

    # 5x5 confusion matrix: matrix[true_idx][pred_idx]
    matrix = [[0] * n_classes for _ in range(n_classes)]
    latencies = []
    tracked_latencies = []
    latency_missing = latency_invalid = 0
    tracked_latency_missing = tracked_latency_invalid = 0
    excluded = Counter()
    has_sessions = any("session_id" in row for row in trials)
    coverage_counts = Counter()
    missing_session_rows = unknown_session_rows = 0
    tracking_counts = Counter({key: 0 for key in (*TRACKING_STATUS_KEYS.values(),
                                                 "unspecified", "unrecognized")})
    tracked_unknown_support = tracked_unknown_correct = 0
    tracked_known_support = tracked_known_false_rejections = 0

    has_trial_ids = any("trial_id" in row for row in trials)
    trial_ids = [normalized_trial_id(row.get("trial_id")) for row in trials]
    id_counts = Counter(trial_id for trial_id in trial_ids if trial_id is not None)
    duplicate_ids = {trial_id for trial_id, count in id_counts.items() if count > 1}

    for row, trial_id in zip(trials, trial_ids):
        if None in row or any(value is _MISSING_CSV_FIELD for value in row.values()):
            excluded["malformed_row"] += 1
            continue
        if has_trial_ids and trial_id is None:
            raw_id = row.get("trial_id")
            reason = ("missing_trial_id" if raw_id is None or
                      (isinstance(raw_id, str) and not raw_id.strip()) else "invalid_trial_id")
            excluded[reason] += 1
            continue
        if trial_id in duplicate_ids:
            excluded["duplicate_trial_id"] += 1
            continue
        true_name = row.get("true_label")
        pred_name = row.get("predicted_label")
        if not isinstance(true_name, str) or true_name not in label_to_idx:
            excluded["invalid_true_label"] += 1
            continue
        if not isinstance(pred_name, str) or pred_name not in label_to_idx:
            excluded["invalid_predicted_label"] += 1
            continue
        matrix[label_to_idx[true_name]][label_to_idx[pred_name]] += 1

        # Keep the historical label-only matrix reproducible. Only new, explicit
        # TRACKED evidence qualifies a scored row for separate conditional metrics.
        raw_status = row.get("status")
        if raw_status is None or (isinstance(raw_status, str) and not raw_status.strip()):
            tracking_key = "unspecified"
        elif isinstance(raw_status, str):
            tracking_key = TRACKING_STATUS_KEYS.get(raw_status, "unrecognized")
        else:
            tracking_key = "unrecognized"
        tracking_counts[tracking_key] += 1
        if tracking_key == "tracked":
            if true_name == "UNKNOWN":
                tracked_unknown_support += 1
                tracked_unknown_correct += int(pred_name == "UNKNOWN")
            elif true_name in KNOWN_LABELS:
                tracked_known_support += 1
                tracked_known_false_rejections += int(pred_name == "UNKNOWN")

        # Attribute exactly the same scored rows, even when latency is absent
        # or invalid. The true label, not the prediction/status, selects a cell.
        session = row.get("session_id")
        if isinstance(session, str) and session in REFERENCE_SESSIONS:
            coverage_counts[(session, true_name)] += 1
        elif session is None or (isinstance(session, str) and not session.strip()):
            missing_session_rows += 1
        else:
            unknown_session_rows += 1

        lat = row.get("latency_ms")
        is_tracked = tracking_key == "tracked"
        if lat is None or (isinstance(lat, str) and not lat.strip()):
            latency_missing += 1
            tracked_latency_missing += int(is_tracked)
            continue
        try:
            value = float(lat)
        except (TypeError, ValueError, OverflowError):
            latency_invalid += 1
            tracked_latency_invalid += int(is_tracked)
        else:
            if not isfinite(value) or value < 0:
                latency_invalid += 1
                tracked_latency_invalid += int(is_tracked)
            else:
                latencies.append(value)
                if is_tracked:
                    tracked_latencies.append(value)

    total_trials = sum(sum(row) for row in matrix)
    if not has_trial_ids:
        trial_id_check = "unavailable"
    elif None in trial_ids:
        trial_id_check = "incomplete"
    else:
        trial_id_check = "checked"

    # Per-class calculations
    per_class = {}
    f1_list_4 = []

    for idx, name in enumerate(LABELS):
        tp = matrix[idx][idx]
        fn = sum(matrix[idx][j] for j in range(n_classes)) - tp
        fp = sum(matrix[i][idx] for i in range(n_classes)) - tp
        support = tp + fn

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        per_class[name] = {
            "short": SHORT_LABELS[name],
            "support": support,
            "correct": tp,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

        if name in KNOWN_LABELS:
            f1_list_4.append(f1)

    # Aggregates
    total_correct = sum(matrix[i][i] for i in range(n_classes))
    overall_accuracy = total_correct / total_trials if total_trials > 0 else 0.0

    # Known 4 gestures
    known_trials = sum(sum(matrix[i]) for i in range(4))
    known_correct = sum(matrix[i][i] for i in range(4))
    known_accuracy = known_correct / known_trials if known_trials > 0 else 0.0
    macro_f1_4 = sum(f1_list_4) / len(f1_list_4) if f1_list_4 else 0.0

    # UNKNOWN evaluation (Rejection Recall & False Accepts)
    un_idx = label_to_idx["UNKNOWN"]
    unknown_support = sum(matrix[un_idx])
    unknown_correct = matrix[un_idx][un_idx]
    rejection_recall = unknown_correct / unknown_support if unknown_support > 0 else 0.0
    false_accepts = unknown_support - unknown_correct
    false_acceptance_rate = false_accepts / unknown_support if unknown_support > 0 else 0.0

    # False Rejections on known gestures (predicting UNKNOWN when known was shown)
    known_false_rejections = sum(matrix[i][un_idx] for i in range(4))
    known_false_rejection_rate = known_false_rejections / known_trials if known_trials > 0 else 0.0

    def processing_stats(values):
        # Preserve the historical upper-middle and p95 index conventions.
        ordered = sorted(values)
        n = len(values)
        return {
            "n": n,
            "mean_ms": sum(values) / n if n else None,
            "median_ms": ordered[n // 2] if n else None,
            "p95_ms": ordered[int(0.95 * n)] if n else None,
        }

    latency_stats = processing_stats(latencies)
    tracked_rows = tracking_counts["tracked"]
    tracked_processing_stats = {
        **processing_stats(tracked_latencies),
        "tracked_rows": tracked_rows,
        "coverage": len(tracked_latencies) / tracked_rows if tracked_rows else None,
        "missing": tracked_latency_missing,
        "invalid": tracked_latency_invalid,
    }

    coverage_cells = {}
    for session in REFERENCE_SESSIONS:
        cells = {}
        for name in LABELS:
            scored = coverage_counts[(session, name)] if has_sessions else None
            expected = REFERENCE_TRIALS_PER_CELL
            cells[name] = {
                "expected": expected,
                "scored": scored,
                "missing": max(0, expected - scored) if scored is not None else None,
                "excess": max(0, scored - expected) if scored is not None else None,
            }
        coverage_cells[session] = cells
    if not has_sessions:
        coverage_status = "unavailable"
    elif (missing_session_rows == 0 and unknown_session_rows == 0
          and all(cell["scored"] == cell["expected"]
                  for cells in coverage_cells.values() for cell in cells.values())):
        coverage_status = "matches"
    else:
        coverage_status = "mismatch"

    report = {
        "tracking_evidence": {
            "status_counts": dict(tracking_counts),
            "tracked_known_support": tracked_known_support,
            "tracked_known_false_rejections": tracked_known_false_rejections,
            "tracked_known_coverage": (tracked_known_support / known_trials if known_trials else None),
            "tracked_known_false_rejection_rate": (tracked_known_false_rejections / tracked_known_support
                                                   if tracked_known_support else None),
            "tracked_unknown_support": tracked_unknown_support,
            "tracked_unknown_correct": tracked_unknown_correct,
            "tracked_unknown_rejection_recall": (tracked_unknown_correct / tracked_unknown_support
                                                   if tracked_unknown_support else None),
            "tracked_unknown_false_acceptance_rate": ((tracked_unknown_support - tracked_unknown_correct)
                                                       / tracked_unknown_support if tracked_unknown_support else None),
        },
        "scored_row_coverage": {
            "status": coverage_status,
            "cells": coverage_cells,
            "attributed_scored_rows": sum(coverage_counts.values()),
            "missing_session_rows": missing_session_rows,
            "unknown_session_rows": unknown_session_rows,
        },
        "total_trials": total_trials,
        "overall_accuracy": overall_accuracy,
        "known_trials": known_trials,
        "known_accuracy": known_accuracy,
        "macro_f1_4": macro_f1_4,
        "rejection_recall": rejection_recall,
        "false_acceptance_rate": false_acceptance_rate,
        "known_false_rejections": known_false_rejections,
        "known_false_rejection_rate": known_false_rejection_rate,
        "confusion_matrix_5x5": matrix,
        "labels": LABELS,
        "per_class": per_class,
        "latency_stats": latency_stats,
        "tracked_processing_stats": tracked_processing_stats,
        "latency_scope": {
            "pooled": "all_recorded_processing_intervals",
            "tracked": "frame_tracking_motion_features_and_recognition",
            "fallback": "tracking_and_fallback_without_recognition",
            "legacy_boundaries": "unknown",
            "median_index": "n // 2 (zero-based, sorted)",
            "p95_index": "int(0.95 * n) (zero-based, sorted)",
        },
        "input_quality": {
            "rows_read": len(trials),
            "rows_scored": total_trials,
            "rows_excluded": sum(excluded.values()),
            "excluded_by_reason": dict(excluded),
            "trial_id_check": trial_id_check,
            "duplicate_trial_ids": len(duplicate_ids) if has_trial_ids else None,
            "latency_missing": latency_missing,
            "latency_invalid": latency_invalid,
        },
    }
    return report


def format_markdown_report(report: dict) -> str:
    m = report["confusion_matrix_5x5"]
    pc = report["per_class"]
    quality = report["input_quality"]

    # These are reference counts from the historical 250-trial collector, not
    # evidence that the study protocol, labels, or acquisition were valid.
    comparable = (
        quality["rows_excluded"] == 0
        and report["total_trials"] == 250
        and all(pc[name]["support"] == 50 for name in LABELS)
    )
    all_known_supported = all(pc[name]["support"] > 0 for name in KNOWN_LABELS)
    unknown_supported = pc["UNKNOWN"]["support"] > 0
    known_supported = report["known_trials"] > 0

    def percentage(key: str, available: bool) -> str:
        return f"{report[key] * 100:.2f}%" if available else "НЕТ ДАННЫХ"

    def status(met: bool, available: bool = True) -> str:
        if not comparable or not available:
            return "НЕ ОЦЕНЕНО"
        return "ДОСТИГНУТ" if met else "НЕ ДОСТИГНУТ"

    lines = []
    lines.append("# Протокол испытаний точности распознавания жестов MusicPower (Раздел 4.6.2)")
    lines.append("")
    lines.append(f"- **Всего попыток**: {report['total_trials']}")
    lines.append(f"- **Строки CSV: прочитано / оценено / исключено**: "
                 f"{quality['rows_read']} / {quality['rows_scored']} / {quality['rows_excluded']}")
    if quality["excluded_by_reason"]:
        reasons = ", ".join(
            f"`{reason}`: {count}" for reason, count in sorted(quality["excluded_by_reason"].items())
        )
        lines.append(f"- **Причины исключения**: {reasons}")
    if quality["trial_id_check"] == "unavailable":
        lines.append("- **Проверка ID**: недоступна (нет столбца trial_id; дубли не проверены)")
    else:
        id_check = "неполная" if quality["trial_id_check"] == "incomplete" else "выполнена"
        lines.append(f"- **Проверка ID**: {id_check}; повторяющихся ID: {quality['duplicate_trial_ids']}")
    lines.append(f"- **Латентность среди оценённых строк: пропуски / некорректные**: "
                 f"{quality['latency_missing']} / {quality['latency_invalid']}")
    lines.append(f"- **Общая Accuracy (N={report['total_trials']})**: **{percentage('overall_accuracy', report['total_trials'] > 0)}**")
    lines.append(f"- **Accuracy по 4 известным жестам (N={report['known_trials']})**: **{percentage('known_accuracy', known_supported)}**")
    lines.append(f"- **Macro-F1 (среднее 4 известных жестов)**: **{percentage('macro_f1_4', all_known_supported)}**")
    lines.append(f"- **Доля корректного распознавания UNKNOWN (Rejection Recall)**: **{percentage('rejection_recall', unknown_supported)}**")
    lines.append(f"- **Коэффициент ложного допуска (FAR на неизвестных позах)**: **{percentage('false_acceptance_rate', unknown_supported)}**")
    lines.append(f"- **Коэффициент ложного отказа (FRR на известных жестах)**: **{percentage('known_false_rejection_rate', known_supported)}**")
    latency = report["latency_stats"]
    tracked = report["tracked_processing_stats"]
    for label, stats in (("Все записанные интервалы обработки", latency),
                         ("Обработка кадров с явным TRACKED", tracked)):
        values = (f"{stats['median_ms']:.2f} мс / {stats['p95_ms']:.2f} мс"
                  if stats["n"] else "НЕТ ДАННЫХ")
        lines.append(f"- **{label} (median / p95, N={stats['n']})**: {values}")
    coverage_text = (f"{tracked['coverage'] * 100:.2f}%"
                     if tracked["coverage"] is not None else "НЕТ ДАННЫХ")
    lines.append(f"- **Явные TRACKED / оценённые строки**: {tracked['tracked_rows']} / {report['total_trials']}")
    lines.append(f"- **Покрытие замерами среди TRACKED (валидные / все TRACKED)**: "
                 f"{tracked['n']} / {tracked['tracked_rows']} ({coverage_text}); "
                 f"пропуски / некорректные: {tracked['missing']} / {tracked['invalid']}")
    lines.append("Текущий таймер охватывает трекинг, вычисление признаков и распознавание "
                 "для TRACKED (включая UNKNOWN), а для кадров без пригодных ориентиров — "
                 "трекинг и резервную обработку без распознавания. Общий показатель сохраняет "
                 "исторический пул, но границы старых замеров неизвестны. Захват и копирование "
                 "кадра, подтверждение жеста и звук не входят в текущий замер. "
                 "В этом CSV нет замеров отдельного таймера классификатора; это не задержка классификации "
                 "и не физическая задержка до звука. Медиана и p95 сохраняют исторические "
                 "индексы отсортированных значений: n // 2 и int(0.95 * n) (с нуля).")
    lines.append("")

    lines.append("## 1. Матрица ошибок 5×5 (Confusion Matrix)")
    lines.append("")
    lines.append("| True \\ Pred | OPEN_PALM | FIST | VICTORY | INDEX_UP | UNKNOWN | Total |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for idx, name in enumerate(LABELS):
        row = m[idx]
        tot = sum(row)
        lines.append(f"| **{name}** | {row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4]} | {tot} |")
    lines.append("")

    lines.append("## 2. Показатели по классам (Per-Class Metrics — Таблица 12/13)")
    lines.append("")
    lines.append("| Класс | Код | Support | Correct | Precision, % | Recall, % | F1-Score, % |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for name in LABELS:
        c = pc[name]
        lines.append(f"| {name} | {c['short']} | {c['support']} | {c['correct']} | {c['precision'] * 100:.2f} | {c['recall'] * 100:.2f} | {c['f1'] * 100:.2f} |")
    lines.append("")

    lines.append("## 3. Справочное сравнение с историческими ориентирами НИР")
    lines.append("")
    lines.append("Исторические ориентиры не являются критериями научной приёмки. "
                 "Сравнение только численное для 250 попыток (50 на класс); "
                 "оно не удостоверяет протокол, происхождение данных или применимость результатов. "
                 "Временные ориентиры не сравниваются: интервал обработки кадра "
                 "не эквивалентен отдельному замеру классификатора.")
    lines.append("")
    if not comparable:
        lines.append("Размер, распределение или качество выборки не соответствует историческому плану; сравнение не оценено.")
        lines.append("")
    lines.append("| Метрика | Исторический ориентир | Значение в CSV | Статус |")
    lines.append("|---|---|---|---|")
    lines.append(f"| Accuracy (N={report['total_trials']}) | ≥ 92,4 % | {percentage('overall_accuracy', report['total_trials'] > 0)} | {status(report['overall_accuracy'] >= 0.924)} |")
    lines.append(f"| Accuracy (4 жеста, N={report['known_trials']}) | ≥ 92,4 % | {percentage('known_accuracy', known_supported)} | {status(report['known_accuracy'] >= 0.924)} |")
    lines.append(f"| Macro-F1 (4 жеста) | ≥ 92,4 % | {percentage('macro_f1_4', all_known_supported)} | {status(report['macro_f1_4'] >= 0.924)} |")
    lines.append(f"| Rejection Recall (UNKNOWN) | > 90,0 % | {percentage('rejection_recall', unknown_supported)} | {status(report['rejection_recall'] > 0.90)} |")
    lines.append("")


    coverage = report["scored_row_coverage"]
    lines.append("## 4. Покрытие учтённых строк (scored-row coverage)")
    lines.append("")
    lines.append(f"- **Статус распределения**: `{coverage['status']}`")
    lines.append(f"- **Учтённые строки: известные / без сессии / неизвестная сессия**: "
                 f"{coverage['attributed_scored_rows']} / {coverage['missing_session_rows']} / "
                 f"{coverage['unknown_session_rows']}")
    lines.append("")
    lines.append("Отдельная проверка распределения по S01/S02 и истинным классам "
                 "(25 строк на ячейку), не критерий научной приёмки. "
                 "Численные пороги выше сравниваются отдельно; совпадение распределения "
                 "не подтверждает выполнение протокола, идентичность участников, "
                 "слепой сбор данных или реальное предъявление позы. В частности, "
                 "исторические статусы или CSV без явного статуса трекинга не различают "
                 "отсутствие пригодных ориентиров и видимую неподдерживаемую позу при UNKNOWN.")
    lines.append("")
    if coverage["status"] == "unavailable":
        lines.append("Столбец session_id отсутствует; распределение недоступно "
                     "(прочерк означает отсутствие сведений, а не ноль).")
        lines.append("")
    lines.append("| Сессия | Истинный класс | Ожидается | Учтено | Не хватает | Избыток |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for session, cells in coverage["cells"].items():
        for name, cell in cells.items():
            values = ["—" if cell[key] is None else str(cell[key])
                      for key in ("expected", "scored", "missing", "excess")]
            lines.append(f"| {session} | {name} | " + " | ".join(values) + " |")
    lines.append("")

    evidence = report["tracking_evidence"]
    lines.append("## 5. Доступность трекинга и условные показатели отклонения")
    lines.append("")
    lines.append("- **Статусы учтённых строк**: " + ", ".join(
        f"`{name}`: {count}" for name, count in evidence["status_counts"].items()))
    n = evidence["tracked_unknown_support"]
    for label, key in (("Rejection Recall", "tracked_unknown_rejection_recall"),
                       ("False Acceptance Rate", "tracked_unknown_false_acceptance_rate")):
        rate = evidence[key]
        value = f"{rate * 100:.2f}%" if rate is not None else "НЕТ ДАННЫХ"
        lines.append(f"- **{label} среди явно TRACKED целей UNKNOWN (N={n})**: {value}")
    known_n = evidence["tracked_known_support"]
    known_coverage = evidence["tracked_known_coverage"]
    known_frr = evidence["tracked_known_false_rejection_rate"]
    coverage_value = f"{known_coverage * 100:.2f}%" if known_coverage is not None else "НЕТ ДАННЫХ"
    frr_value = f"{known_frr * 100:.2f}%" if known_frr is not None else "НЕТ ДАННЫХ"
    lines.append(f"- **Покрытие явно TRACKED среди известных жестов**: "
                 f"{known_n} / {report['known_trials']} ({coverage_value})")
    lines.append(f"- **FRR среди явно TRACKED известных жестов**: "
                 f"{evidence['tracked_known_false_rejections']} / {known_n} ({frr_value})")
    lines.append("")
    lines.append("Условный FRR учитывает все оценённые строки с известной истинной меткой и явным "
                 "TRACKED, независимо от наличия замера времени. Ложный отказ — предсказание UNKNOWN; "
                 "другая известная метка означает ошибку классификации, но не ложный отказ. "
                 "Исторический FRR по всем известным меткам сохранён; условный показатель зависит "
                 "от покрытия TRACKED и не заменяет его или исторический FRR.")
    lines.append("")
    lines.append("TRACKED означает полученные пригодные ориентиры, а не независимую проверку позы. "
                 "NOT_DETECTED не доказывает физическое отсутствие руки; INVALID_LANDMARKS означает "
                 "непригодные ориентиры. Старые SUCCESS/NO_HAND и строки без статуса не восстанавливают "
                 "это различие. Общая историческая матрица и численные ориентиры выше сохранены "
                 "для воспроизводимости и не являются доказательством видимого отклонения позы.")
    lines.append("")

    return "\n".join(lines)


def main(argv=None):
    args = parse_args(argv)
    csv_file = args.csv.resolve()
    if not csv_file.is_file():
        print(f"Error: Trial CSV not found: {csv_file}", file=sys.stderr)
        print("Please run scripts/interactive_accuracy_collector.py to collect trials first.", file=sys.stderr)
        return 1

    try:
        trials = read_trial_csv(csv_file)
    except (OSError, ValueError, csv.Error) as error:
        print(f"Invalid trial CSV: {error}", file=sys.stderr)
        return 1

    if not trials:
        print(f"CSV file is empty: {csv_file}", file=sys.stderr)
        return 1

    report = compute_metrics(trials)

    out_dir = args.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / "accuracy_metrics.json"
    with json_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    md_text = format_markdown_report(report)
    md_path = out_dir / "accuracy_report.md"
    with md_path.open("w", encoding="utf-8") as f:
        f.write(md_text)

    print(md_text)
    print(f"\nSaved metrics JSON to: {json_path}")
    print(f"Saved Markdown report to: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
