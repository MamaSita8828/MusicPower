import cv2
import time
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

print('Инициализация аналога (однопоточный конвейер MediaPipe Tasks)...')
base_options = python.BaseOptions(model_asset_path='models/hand_landmarker.task')
options = vision.HandLandmarkerOptions(base_options=base_options, num_hands=2)
detector = vision.HandLandmarker.create_from_options(options)

cap = cv2.VideoCapture(0)
if not cap.isOpened():
    print('Ошибка: веб-камера не найдена.')
    exit()

print('Прогрев (3 секунды)...')
start = time.time()
while time.time() - start < 3:
    ret, frame = cap.read()

print('\n>>> СТАРТ ЗАМЕРА (15 секунд). Двигайте руками перед камерой! <<<')
latencies = []
start_time = time.time()
frames = 0

while time.time() - start_time < 15:
    ret, frame = cap.read()
    if not ret: continue

    # Точка старта обработки (в главном потоке)
    t0 = time.perf_counter()

    # 1. Распознавание (блокирует считывание новых кадров)
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    result = detector.detect(mp_image)

    # 2. Отрисовка
    if result.hand_landmarks:
        for hand_marks in result.hand_landmarks:
            for mark in hand_marks:
                x = int(mark.x * frame.shape[1])
                y = int(mark.y * frame.shape[0])
                cv2.circle(frame, (x, y), 2, (0, 255, 0), -1)

    cv2.imshow("Analog Baseline", frame)
    cv2.waitKey(1)

    # Конец обработки
    t1 = time.perf_counter()
    latencies.append((t1 - t0) * 1000)
    frames += 1

cap.release()
cv2.destroyAllWindows()

if latencies:
    fps = frames / 15.0
    p95 = np.percentile(latencies, 95)
    print('\n=== РЕЗУЛЬТАТЫ ЗАМЕРА АНАЛОГА (ОДНОПОТОЧНЫЙ) ===')
    print(f'Средний FPS: {fps:.2f} кадр/с')
    print(f'Задержка обработки кадра (p95): {p95:.2f} мс')
