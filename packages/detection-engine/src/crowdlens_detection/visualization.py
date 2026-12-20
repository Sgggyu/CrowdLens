"""独立检测框可视化绘制。"""

from __future__ import annotations

import cv2
import numpy as np

from crowdlens_detection.models import DetectionResult


# 在图像副本上绘制人体检测框、置信度与人数
def draw_detection_boxes(image: np.ndarray, result: DetectionResult) -> np.ndarray:
    output = image.copy()
    for box in result.boxes:
        first_point = (int(round(box.x1)), int(round(box.y1)))
        second_point = (int(round(box.x2)), int(round(box.y2)))
        cv2.rectangle(output, first_point, second_point, (0, 255, 0), 2)
        label = f"person {box.confidence:.2f}"
        label_position = (first_point[0], max(15, first_point[1] - 6))
        cv2.putText(
            output,
            label,
            label_position,
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 255, 0),
            1,
            cv2.LINE_AA,
        )

    cv2.putText(
        output,
        f"count={result.person_count}",
        (10, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.9,
        (0, 255, 0),
        2,
        cv2.LINE_AA,
    )
    return output
