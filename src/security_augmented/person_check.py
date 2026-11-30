"""Person check on R2's reported cells (experiments/cv_filter/r2_person_plan.json). Pure functions: crop geometry, the
keep rules applied to a detector's boxes, and the posture rule applied to COCO keypoints. No model is loaded here.

Boxes are (x0, y0, x1, y1, confidence, class name) in source pixels. Cells are row-major on a grid x grid partition
of the source frame.
"""
from __future__ import annotations

import math

PERSON = ("person",)
PERSON_OR_BAG = ("person", "backpack", "handbag", "suitcase")

# COCO keypoint indices
L_SHOULDER, R_SHOULDER, L_HIP, R_HIP, L_KNEE, R_KNEE = 5, 6, 11, 12, 13, 14


def piece_rect(cells, size, grid: int = 4) -> tuple[float, float, float, float]:
    """Bounding rectangle of the cells, in source pixels."""
    W, H = size
    rows, cols = [c // grid for c in cells], [c % grid for c in cells]
    return (min(cols) * W / grid, min(rows) * H / grid, (max(cols) + 1) * W / grid, (max(rows) + 1) * H / grid)


def crop_rect(cells, size, grid: int = 4, margin: float = 0.5) -> tuple[int, int, int, int]:
    """The cells' rectangle expanded by `margin` cells on each side, clipped to the frame; integer pixels."""
    W, H = size
    x0, y0, x1, y1 = piece_rect(cells, size, grid)
    mx, my = margin * W / grid, margin * H / grid
    return (max(0, int(x0 - mx)), max(0, int(y0 - my)), min(W, math.ceil(x1 + mx)), min(H, math.ceil(y1 + my)))


def centre_in(box, rect) -> bool:
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return rect[0] <= cx < rect[2] and rect[1] <= cy < rect[3]


def iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def in_piece(boxes, rect, classes, thr):
    return [b for b in boxes if b[5] in classes and b[4] >= thr and centre_in(b, rect)]


def keep(boxes_now, rect, *, classes=PERSON, thr: float = 0.3, boxes_before=None, min_iou: float = 0.3) -> bool:
    """Single frame (boxes_before is None): a box of a kept class with confidence >= thr whose centre lies in the
    piece. Two frames: such a box now and one earlier with IoU >= min_iou (something stayed)."""
    now = in_piece(boxes_now, rect, classes, thr)
    if boxes_before is None:
        return bool(now)
    before = in_piece(boxes_before, rect, classes, thr)
    return any(iou(a, b) >= min_iou for a in now for b in before)


def _angle_from_vertical(dx: float, dy: float) -> float:
    return math.degrees(math.atan2(abs(dx), abs(dy)))


def posture(keypoints, scores, box, min_score: float = 0.3) -> str:
    """'lying', 'sitting', 'standing' or 'unknown' from COCO-17 keypoints (x, y in pixels) and their scores.
    Torso = mid-hip to mid-shoulder; thigh = mean hip-to-knee vector of the sides seen. lying: torso >= 60 degrees
    from vertical, or no torso and a box at least 1.3 times wider than tall. sitting: torso < 60 and thigh >= 45.
    standing: torso < 60 and thigh < 45. unknown otherwise."""
    ok = [s >= min_score for s in scores]

    def mid(a, b):
        if ok[a] and ok[b]:
            return ((keypoints[a][0] + keypoints[b][0]) / 2, (keypoints[a][1] + keypoints[b][1]) / 2)
        if ok[a] or ok[b]:
            k = a if ok[a] else b
            return (keypoints[k][0], keypoints[k][1])
        return None

    sh, hp = mid(L_SHOULDER, R_SHOULDER), mid(L_HIP, R_HIP)
    if sh is None or hp is None:
        w, h = box[2] - box[0], box[3] - box[1]
        return "lying" if h > 0 and w >= 1.3 * h else "unknown"
    if _angle_from_vertical(sh[0] - hp[0], sh[1] - hp[1]) >= 60:
        return "lying"
    thighs = [(keypoints[k][0] - keypoints[hip][0], keypoints[k][1] - keypoints[hip][1])
              for hip, k in ((L_HIP, L_KNEE), (R_HIP, R_KNEE)) if ok[hip] and ok[k]]
    if not thighs:
        return "unknown"
    dx, dy = sum(t[0] for t in thighs) / len(thighs), sum(t[1] for t in thighs) / len(thighs)
    return "sitting" if _angle_from_vertical(dx, dy) >= 45 else "standing"
