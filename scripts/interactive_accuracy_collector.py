"""Interactive accuracy data collection CLI for MusicPower experiment protocol 4.6.2.

Protocol:
- 2 sessions: S01 and S02
- 25 trials per class for 5 classes: OPEN_PALM, FIST, VICTORY, INDEX_UP, UNKNOWN
- Total trials: 250 (125 in S01, 125 in S02)
- Output CSV columns: trial_id, session_id, true_label, predicted_label, latency_ms, status

Controls in camera window:
  SPACE / ENTER: Record current trial
  A:             Toggle auto-capture mode (captures stable gesture every 2s)
  S:             Skip current trial
  R:             Redo last trial in current session
  Q / ESC:       Quit and save progress
"""

from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path
import sys
import time

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import cv2
import numpy as np

# Setup import paths
REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from musicpower.gesture.models import GestureLabel
from musicpower.gesture.recognizer import recognize_gesture, unknown_prediction
from musicpower.vision.features import extract_features
from musicpower.vision.models import InvalidLandmarksError
from musicpower.vision.motion import MotionEstimator
from musicpower.vision.tracker import HandTracker, LatestFrameCamera

CLASSES = [
    GestureLabel.OPEN_PALM.value,
    GestureLabel.FIST.value,
    GestureLabel.VICTORY.value,
    GestureLabel.INDEX_UP.value,
    GestureLabel.UNKNOWN.value,
]

DESCRIPTIONS = {
    "OPEN_PALM": "Раскрытая ладонь (все 4 пальца выпрямлены)",
    "FIST": "Кулак (все 4 пальца согнуты)",
    "VICTORY": "Знак 'V' (указательный и средний выпрямлены, безымянный и мизинец согнуты)",
    "INDEX_UP": "Указательный вверх (только указательный выпрямлен)",
    "UNKNOWN": "Неподдерживаемая поза (3 пальца, знак 'OK', 'рок/коза', ребро ладони, или нет руки)",
}

CSV_HEADER = ["trial_id", "session_id", "true_label", "predicted_label", "latency_ms", "status"]


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="MusicPower 250-trial accuracy collection tool.")
    parser.add_argument("--camera", type=int, default=0, help="Camera device index")
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "experiments_output/accuracy_trials.csv",
        help="Path to CSV file where trials will be appended/saved",
    )
    parser.add_argument("--session", choices=["S01", "S02", "ALL"], default="ALL", help="Target session(s)")
    parser.add_argument("--trials-per-class", type=int, default=25, help="Number of trials per gesture class")
    parser.add_argument("--model", type=Path, default=REPO_ROOT / "models/hand_landmarker.task")
    return parser.parse_args(argv)


def load_existing_trials(csv_path: Path) -> list[dict]:
    if not csv_path.is_file():
        return []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader)


def save_trials(csv_path: Path, rows: list[dict]) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADER)
        writer.writeheader()
        writer.writerows(rows)


def build_plan(sessions: list[str], trials_per_class: int) -> list[tuple[str, str, int]]:
    plan = []
    for sid in sessions:
        for label in CLASSES:
            for trial_idx in range(1, trials_per_class + 1):
                plan.append((sid, label, trial_idx))
    return plan


def run_collection(args: argparse.Namespace) -> int:
    csv_path = args.output.resolve()
    existing_trials = load_existing_trials(csv_path)
    completed_keys = {(r["session_id"], r["true_label"]) for r in existing_trials}
    counts = {}
    for r in existing_trials:
        key = (r["session_id"], r["true_label"])
        counts[key] = counts.get(key, 0) + 1

    target_sessions = ["S01", "S02"] if args.session == "ALL" else [args.session]
    full_plan = build_plan(target_sessions, args.trials_per_class)

    # Determine remaining trials
    remaining_plan = []
    current_counts = dict(counts)
    for sid, label, _ in full_plan:
        done = current_counts.get((sid, label), 0)
        if done < args.trials_per_class:
            current_counts[(sid, label)] = done + 1
            remaining_plan.append((sid, label, done + 1))

    print(f"=== MusicPower Gesture Accuracy Protocol (250 Trials) ===")
    print(f"Total planned trials: {len(full_plan)}")
    print(f"Already completed in {csv_path.name}: {len(existing_trials)}")
    print(f"Remaining trials to collect: {len(remaining_plan)}")

    if not remaining_plan:
        print("All requested trials are already recorded! You can run scripts/calculate_accuracy_metrics.py")
        return 0

    if not args.model.is_file():
        print(f"Error: MediaPipe model not found at {args.model}", file=sys.stderr)
        return 1

    camera = LatestFrameCamera(args.camera)
    try:
        camera.start()
    except Exception as e:
        print(f"Cannot start camera {args.camera}: {e}", file=sys.stderr)
        return 1

    try:
        tracker = HandTracker(args.model)
    except Exception as e:
        camera.close()
        print(f"Cannot initialize HandTracker: {e}", file=sys.stderr)
        return 1

    motion_estimator = MotionEstimator()
    trials = list(existing_trials)
    next_trial_id = len(trials) + 1

    plan_idx = 0
    last_sequence = -1
    auto_mode = False
    last_auto_capture_time = 0.0
    auto_interval = 2.0  # seconds between auto-captures

    window_name = "MusicPower - Accuracy Protocol Collection (250 Trials)"
    cv2.namedWindow(window_name, cv2.WINDOW_AUTOSIZE)

    feedback_msg = "Нажмите ПРОБЕЛ для записи жеста"
    feedback_color = (255, 255, 255)

    try:
        while plan_idx < len(remaining_plan):
            sid, true_label, attempt_num = remaining_plan[plan_idx]

            frame = camera.get_latest(after_sequence=last_sequence)
            if frame is None or frame.sequence <= last_sequence:
                time.sleep(0.01)
                key = cv2.waitKey(1) & 0xFF
                if key in (27, ord("q"), ord("Q")):
                    break
                continue

            last_sequence = frame.sequence
            bgr = frame.bgr.copy()
            timestamp_s = frame.timestamp_s

            # Process frame and measure latency
            t0 = time.perf_counter_ns()
            try:
                hand_frame = tracker.process_bgr(bgr, timestamp_s)
            except InvalidLandmarksError:
                hand_frame = None

            if hand_frame is None:
                motion_estimator.reset()
                prediction = unknown_prediction()
                features = None
            else:
                motion = motion_estimator.update(hand_frame)
                features = extract_features(hand_frame, motion)
                prediction = recognize_gesture(features)
            t1 = time.perf_counter_ns()
            latency_ms = (t1 - t0) / 1e6

            pred_label = prediction.label.value

            # Draw UI overlay on display image
            h, w, _ = bgr.shape
            overlay = bgr.copy()

            # Top header bar
            cv2.rectangle(overlay, (0, 0), (w, 130), (20, 20, 20), -1)
            cv2.addWeighted(overlay, 0.85, bgr, 0.15, 0, bgr)

            # Draw texts
            # Session & trial counter
            progress_str = f"Сеанс: {sid} | Попытка: {attempt_num}/{args.trials_per_class} (Всего: {len(trials) + 1}/{len(full_plan)})"
            cv2.putText(bgr, progress_str, (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 255, 255), 2)

            # Target gesture
            target_str = f"ТРЕБУЕМЫЙ ЖЕСТ: {true_label}"
            cv2.putText(bgr, target_str, (15, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 255, 0), 2)

            # Gesture description
            desc_str = DESCRIPTIONS.get(true_label, "")
            cv2.putText(bgr, desc_str[:70], (15, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1)

            # Current live prediction and latency
            match_color = (0, 255, 0) if pred_label == true_label else (0, 165, 255)
            status_text = f"Сейчас в кадре: {pred_label} (задержка: {latency_ms:.1f} ms) | Score: {prediction.score:.2f}"
            cv2.putText(bgr, status_text, (15, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.55, match_color, 2)

            # Bottom status bar
            cv2.rectangle(bgr, (0, h - 50), (w, h), (30, 30, 30), -1)
            mode_str = "[АВТО-РЕЖИМ ВКЛ]" if auto_mode else "[ПРОБЕЛ: Запись | A: Авто | S: Пропуск | Q: Выход]"
            cv2.putText(bgr, mode_str, (15, h - 28), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 0), 1)
            cv2.putText(bgr, feedback_msg, (15, h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, feedback_color, 1)

            # If hand landmarks exist, draw key landmarks
            if hand_frame is not None:
                for pt in hand_frame.landmarks.image_landmarks:
                    px, py = int(pt[0] * w), int(pt[1] * h)
                    cv2.circle(bgr, (px, py), 4, (0, 255, 255), -1)

            cv2.imshow(window_name, bgr)

            key = cv2.waitKey(1) & 0xFF
            capture_triggered = False

            now = time.monotonic()
            if auto_mode and (now - last_auto_capture_time >= auto_interval):
                capture_triggered = True
                last_auto_capture_time = now

            if key in (32, 13):  # Space or Enter
                capture_triggered = True
            elif key in (ord("a"), ord("A")):
                auto_mode = not auto_mode
                feedback_msg = "Авто-режим включен" if auto_mode else "Авто-режим выключен"
                feedback_color = (0, 255, 255)
            elif key in (ord("s"), ord("S")):  # Skip
                plan_idx += 1
                feedback_msg = "Попытка пропущена"
                feedback_color = (0, 165, 255)
            elif key in (27, ord("q"), ord("Q")):  # Esc or Q
                print("Exiting on user request...")
                break

            if capture_triggered:
                status = "SUCCESS" if (hand_frame is not None or true_label == "UNKNOWN") else "NO_HAND"
                record = {
                    "trial_id": str(next_trial_id),
                    "session_id": sid,
                    "true_label": true_label,
                    "predicted_label": pred_label,
                    "latency_ms": f"{latency_ms:.2f}",
                    "status": status,
                }
                trials.append(record)
                save_trials(csv_path, trials)

                matched = (pred_label == true_label)
                feedback_msg = f"Записано: #{next_trial_id} {true_label} -> {pred_label} ({'ВЕРНО' if matched else 'ОШИБКА'})"
                feedback_color = (0, 255, 0) if matched else (0, 0, 255)
                print(f"Recorded Trial #{next_trial_id}: [{sid}] True={true_label:<10} Pred={pred_label:<10} Latency={latency_ms:.2f}ms Status={status}")

                next_trial_id += 1
                plan_idx += 1

    finally:
        camera.close()
        tracker.close()
        cv2.destroyAllWindows()

    print(f"\nCollection session finished. Total records in {csv_path}: {len(trials)}")
    return 0


def main(argv=None):
    args = parse_args(argv)
    return run_collection(args)


if __name__ == "__main__":
    raise SystemExit(main())
