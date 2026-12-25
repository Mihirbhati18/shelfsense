"""When tapped answers become trusted lessons."""

import numpy as np
import pytest

from shelfsense.recognition.index import ReferenceIndex, RefStatus
from shelfsense.recognition.trust import Lesson, settle

PENDING, TRUSTED, QUARANTINED = RefStatus.PENDING, RefStatus.TRUSTED, RefStatus.QUARANTINED


def at(degrees):
    """A unit vector; the cosine of the angle between two is their similarity."""
    return np.array([np.cos(np.radians(degrees)), np.sin(np.radians(degrees))])


def statuses(*lessons, others=None):
    return list(settle(list(lessons), others).values())


def test_three_alike_packets_from_two_photos_are_trusted():
    a, b, c = Lesson(1, at(0), "mon"), Lesson(2, at(5), "mon"), Lesson(3, at(10), "tue")
    assert statuses(a, b) == [PENDING, PENDING]
    assert statuses(a, b, c) == [TRUSTED] * 3


def test_one_shelf_photo_alone_never_earns_trust():
    assert statuses(*(Lesson(i, at(i), "mon") for i in range(1, 9))) == [PENDING] * 8


def test_a_barcode_proves_its_own_reference_only():
    barcode, tap = Lesson(1, at(0), "mon", proven=True), Lesson(2, at(5), "tue")
    assert statuses(barcode, tap) == [TRUSTED, PENDING]


def test_a_packet_unlike_the_rest_is_set_aside_and_does_not_count():
    good = [Lesson(1, at(0), "mon"), Lesson(2, at(5), "tue")]
    odd = Lesson(3, at(80), "wed")
    assert statuses(*good, odd) == [PENDING, PENDING, QUARANTINED]
    assert statuses(*good, odd, Lesson(4, at(8), "wed")) == [TRUSTED, TRUSTED, QUARANTINED, TRUSTED]


def test_a_changed_pack_comes_back_once_a_second_one_is_seen():
    old = [Lesson(1, at(0), "mon"), Lesson(2, at(5), "tue")]
    new = [Lesson(3, at(80), "wed"), Lesson(4, at(82), "thu")]
    assert statuses(*old, *new)[2:] == [PENDING, PENDING]


def test_not_trusted_when_closer_to_another_trusted_product():
    lessons = [Lesson(1, at(0), "mon"), Lesson(2, at(10), "tue"), Lesson(3, at(20), "wed")]
    others = np.stack([at(-5)])
    assert statuses(*lessons, others=others) == [PENDING, TRUSTED, TRUSTED]


def test_nothing_to_settle():
    assert settle([]) == {}


def test_a_hit_reports_the_closest_trusted_reference_too():
    index = ReferenceIndex(2)
    index.add("maggi", at(10), TRUSTED)
    index.add("maggi", at(1), PENDING)
    index.add("surf", at(60), PENDING)
    maggi, surf = index.search(at(0))
    assert maggi.status is PENDING
    assert maggi.trusted_similarity == pytest.approx(np.cos(np.radians(10)))
    assert surf.trusted_similarity == -1.0
