import numpy as np
import pytest

from shelfsense.recognition.detection import (
    Box,
    clean,
    crop,
    filter_boxes,
    iou,
    nms,
    overlap_of,
    resolve_nesting,
)

SHAPE = (1000, 1000, 3)


def test_box_geometry_and_iou():
    a = Box(0, 0, 10, 10)
    b = Box(5, 0, 15, 10)
    assert a.area == 100
    assert iou(a, b) == pytest.approx(50 / 150)
    assert iou(a, Box(20, 20, 30, 30)) == 0
    assert Box(5, 5, 4, 4).area == 0
    assert iou(Box(0, 0, 0, 0), Box(0, 0, 0, 0)) == 0


def test_overlap_of():
    inner = Box(2, 2, 4, 4)
    assert overlap_of(inner, Box(0, 0, 10, 10)) == 1.0
    assert overlap_of(Box(0, 0, 0, 0), inner) == 0.0


def test_nms_keeps_best_of_duplicates():
    boxes = [Box(0, 0, 100, 100, 0.6), Box(5, 5, 105, 105, 0.9), Box(300, 0, 400, 100, 0.5)]
    kept = nms(boxes)
    assert [b.score for b in kept] == [0.9, 0.5]


def test_filter_drops_specks_giants_and_slivers():
    boxes = [
        Box(0, 0, 10, 10),  # speck: 0.01% of image
        Box(0, 0, 900, 900),  # giant: 81%
        Box(0, 0, 20, 400),  # sliver: aspect 20
        Box(100, 100, 250, 400),  # a packet
        Box(0, 0, 1, 50),  # degenerate
    ]
    assert filter_boxes(boxes, SHAPE) == [Box(100, 100, 250, 400)]


def test_row_box_is_dropped_when_packets_score_as_high():
    packets = [Box(0, 0, 100, 200, 0.6), Box(110, 0, 210, 200, 0.6), Box(220, 0, 320, 200, 0.7)]
    row = Box(0, 0, 330, 210, 0.5)
    assert resolve_nesting([*packets, row]) == packets


def test_parts_are_dropped_and_packet_kept():
    packet = Box(0, 0, 300, 400, 0.6)
    logo = Box(20, 20, 120, 80, 0.3)
    picture = Box(50, 150, 250, 350, 0.4)
    assert resolve_nesting([packet, logo, picture]) == [packet]


def test_confident_part_inside_weak_box_is_kept():
    # The inner box is the real packet; the outer weak box is background.
    outer = Box(0, 0, 300, 400, 0.2)
    packet = Box(50, 50, 250, 350, 0.7)
    assert resolve_nesting([outer, packet]) == [outer, packet]


def test_clean_sorts_in_reading_order():
    boxes = [
        Box(400, 500, 550, 800, 0.8),
        Box(100, 520, 250, 800, 0.8),
        Box(100, 100, 250, 400, 0.9),
        Box(102, 102, 252, 402, 0.7),  # duplicate
    ]
    out = clean(boxes, SHAPE)
    assert [(b.x1, b.y1) for b in out] == [(100, 100), (100, 520), (400, 500)]


def test_crop_with_padding_is_clamped():
    image = np.arange(100 * 100 * 3, dtype=np.uint8).reshape(100, 100, 3)
    assert crop(image, Box(10, 10, 60, 60), pad=0.1).shape == (60, 60, 3)
    assert crop(image, Box(0, 0, 100, 100), pad=0.1).shape == (100, 100, 3)
