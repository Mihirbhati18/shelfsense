import pytest

from shelfsense.recognition.decision import Level, Signals, Thresholds, decide
from shelfsense.recognition.index import RefStatus

TRUSTED = RefStatus.TRUSTED
PENDING = RefStatus.PENDING


def test_barcode_alone_is_green():
    verdict = decide(Signals(barcode_key="maggi-70"))
    assert verdict.level is Level.GREEN
    assert verdict.product_key == "maggi-70"


def test_barcode_and_strong_disagreeing_picture_asks_to_look_again():
    verdict = decide(Signals(barcode_key="maggi-70", image_key="yippee", image_similarity=0.9))
    assert verdict.level is Level.YELLOW
    assert verdict.product_key == "maggi-70"
    assert verdict.options == ["maggi-70", "yippee"]
    assert "look again" in verdict.reasons[0]


def test_barcode_with_weak_other_picture_stays_green():
    verdict = decide(Signals(barcode_key="maggi-70", image_key="yippee", image_similarity=0.7))
    assert verdict.level is Level.GREEN


@pytest.mark.parametrize(
    "extra",
    [{"keypoint_key": "surf"}, {"text_key": "surf", "text_score": 90}],
)
def test_two_agreeing_signals_on_trusted_reference_is_green(extra):
    verdict = decide(
        Signals(image_key="surf", image_similarity=0.9, reference_status=TRUSTED, **extra)
    )
    assert verdict.level is Level.GREEN
    assert verdict.product_key == "surf"
    assert "picture" in verdict.reasons


def test_picture_alone_is_never_green():
    verdict = decide(Signals(image_key="surf", image_similarity=0.99, reference_status=TRUSTED))
    assert verdict.level is Level.YELLOW


def test_pending_reference_is_never_green():
    verdict = decide(
        Signals(
            image_key="surf",
            image_similarity=0.95,
            reference_status=PENDING,
            keypoint_key="surf",
            text_key="surf",
            text_score=95,
        )
    )
    assert verdict.level is Level.YELLOW
    assert "reference on probation" in verdict.reasons


def test_keypoints_overrule_picture_on_variant_conflict():
    verdict = decide(
        Signals(
            image_key="maggi-140",
            image_similarity=0.95,
            reference_status=TRUSTED,
            keypoint_key="maggi-70",
        )
    )
    assert verdict.level is Level.YELLOW
    assert verdict.product_key == "maggi-70"
    assert verdict.options == ["maggi-70", "maggi-140"]


def test_text_conflict_asks_to_look_again():
    verdict = decide(
        Signals(
            image_key="maggi-masala",
            image_similarity=0.92,
            reference_status=TRUSTED,
            keypoint_key="maggi-masala",
            text_key="maggi-atta",
            text_score=92,
        )
    )
    assert verdict.level is Level.YELLOW
    # Variants can share one design, so the words are offered first.
    assert verdict.options == ["maggi-atta", "maggi-masala"]


def test_text_turns_a_weak_picture_into_a_question():
    verdict = decide(
        Signals(image_key="surf", image_similarity=0.7, text_key="surf", text_score=90)
    )
    assert verdict.level is Level.YELLOW
    assert verdict.reasons == ["text"]


def test_weak_text_is_ignored():
    verdict = decide(
        Signals(
            image_key="surf",
            image_similarity=0.9,
            reference_status=TRUSTED,
            keypoint_key="surf",
            text_key="dettol",
            text_score=60,
        )
    )
    assert verdict.level is Level.GREEN


def test_no_picture_match_but_readable_text_is_a_suggestion():
    verdict = decide(Signals(image_similarity=0.3, text_key="amul", text_score=88))
    assert verdict.level is Level.YELLOW
    assert verdict.product_key == "amul"


def test_nothing_recognised_is_red():
    verdict = decide(Signals(image_key="surf", image_similarity=0.4))
    assert verdict.level is Level.RED
    assert verdict.product_key is None


def test_medium_picture_alone_is_not_taught_yet():
    # Real shelves: untaught products land here, so it is red, not a guess.
    verdict = decide(Signals(image_key="surf", image_similarity=0.7, reference_status=TRUSTED))
    assert verdict.level is Level.RED
    assert verdict.product_key is None
    assert verdict.options == ["surf"]  # kept for the teach screen
    assert verdict.reasons == ["not taught yet: weak picture match only"]


def test_strong_picture_alone_still_asks():
    verdict = decide(Signals(image_key="surf", image_similarity=0.9, reference_status=TRUSTED))
    assert verdict.level is Level.YELLOW
    assert verdict.reasons == ["picture"]


def test_medium_picture_with_matching_print_still_asks():
    verdict = decide(Signals(image_key="surf", image_similarity=0.7, keypoint_key="surf"))
    assert verdict.level is Level.YELLOW
    assert verdict.reasons == ["keypoints"]


def test_custom_thresholds():
    strict = Thresholds(image_high=0.99, image_low=0.95)
    verdict = decide(Signals(image_key="surf", image_similarity=0.9), strict)
    assert verdict.level is Level.RED


def test_weak_picture_with_clear_keypoints_is_a_suggestion():
    verdict = decide(Signals(image_key="surf", image_similarity=0.2, keypoint_key="dettol"))
    assert verdict.level is Level.YELLOW
    assert verdict.product_key == "dettol"
    assert verdict.reasons == ["matched by exact print"]


def test_shared_print_without_a_clear_variant_still_asks():
    # Maggi 70 g and 140 g share one design: known product, size unclear.
    verdict = decide(Signals(image_key="maggi-70", image_similarity=0.7, print_seen=True))
    assert verdict.level is Level.YELLOW
    assert verdict.product_key == "maggi-70"
    assert verdict.reasons == ["print matches; size or variant unclear"]
