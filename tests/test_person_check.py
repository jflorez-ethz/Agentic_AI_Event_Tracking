"""Person check on R2's cells (r2_person_plan.json): crop geometry, keep rules, posture rule. No model loaded."""
from security_augmented.person_check import (PERSON, PERSON_OR_BAG, centre_in, crop_rect, iou, keep, piece_rect,
                                             posture)

SIZE = (1920, 1080)


def test_piece_and_crop_geometry():
    assert piece_rect([5], SIZE) == (480, 270, 960, 540)
    assert piece_rect([5, 6, 9, 10], SIZE) == (480, 270, 1440, 810)
    assert crop_rect([5], SIZE) == (240, 135, 1200, 675)  # half a cell on each side
    assert crop_rect([0], SIZE) == (0, 0, 720, 405)  # clipped at the frame's corner
    assert crop_rect([15], SIZE) == (1200, 675, 1920, 1080)


def test_centre_in_piece_not_margin():
    rect = piece_rect([5], SIZE)
    assert centre_in((500, 300, 540, 420), rect)
    assert not centre_in((300, 300, 340, 420), rect)  # in the crop's margin only


def box(x, y, w=30, h=80, conf=0.8, cls="person"):
    return (x, y, x + w, y + h, conf, cls)


def test_keep_single_frame_needs_a_confident_person_in_the_piece():
    rect = piece_rect([5], SIZE)
    assert keep([box(600, 300)], rect)
    assert not keep([box(600, 300, conf=0.2)], rect, thr=0.3)
    assert not keep([box(300, 300)], rect)  # centre outside the piece
    assert not keep([box(600, 300, cls="backpack")], rect, classes=PERSON)
    assert keep([box(600, 300, cls="backpack")], rect, classes=PERSON_OR_BAG)
    assert not keep([], rect)


def test_keep_two_frames_needs_the_same_place():
    rect = piece_rect([5], SIZE)
    assert keep([box(600, 300)], rect, boxes_before=[box(604, 302)])
    assert not keep([box(600, 300)], rect, boxes_before=[box(800, 300)])  # someone else, elsewhere in the cell
    assert not keep([box(600, 300)], rect, boxes_before=[])
    assert iou((0, 0, 10, 10), (5, 0, 15, 10)) == 1 / 3


def kp(points):
    """17 keypoints, all unseen except the given {index: (x, y)}."""
    k, s = [(0.0, 0.0)] * 17, [0.0] * 17
    for i, xy in points.items():
        k[i], s[i] = xy, 0.9
    return k, s


def test_posture_standing_sitting_lying_unknown():
    standing = kp({5: (100, 100), 6: (120, 100), 11: (102, 160), 12: (118, 160), 13: (103, 210), 14: (117, 210)})
    sitting = kp({5: (100, 100), 6: (120, 100), 11: (102, 160), 12: (118, 160), 13: (150, 165), 14: (165, 168)})
    lying = kp({5: (100, 100), 6: (100, 115), 11: (160, 102), 12: (160, 117), 13: (210, 103), 14: (210, 118)})
    assert posture(*standing, (90, 90, 130, 260)) == "standing"
    assert posture(*sitting, (90, 90, 170, 200)) == "sitting"
    assert posture(*lying, (90, 90, 260, 130)) == "lying"
    no_torso = kp({13: (100, 100)})
    assert posture(*no_torso, (0, 0, 130, 60)) == "lying"  # wide box, no torso
    assert posture(*no_torso, (0, 0, 40, 100)) == "unknown"
    upright_no_knees = kp({5: (100, 100), 6: (120, 100), 11: (102, 160), 12: (118, 160)})
    assert posture(*upright_no_knees, (90, 90, 130, 200)) == "unknown"
