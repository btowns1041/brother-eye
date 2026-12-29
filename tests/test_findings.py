from datetime import UTC, datetime, timedelta

from detector.findings import group_close

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def group(spans, gap=30):
    """Group (start, end) pairs given in seconds."""
    return group_close(
        spans,
        timedelta(seconds=gap),
        lambda span: (T0 + timedelta(seconds=span[0]), T0 + timedelta(seconds=span[1])),
    )


def test_nothing_gives_no_groups():
    assert group([]) == []


def test_a_gap_equal_to_the_limit_still_joins_and_a_longer_one_splits():
    assert group([(0, 1), (31, 32)]) == [[(0, 1), (31, 32)]]
    assert group([(0, 1), (32, 33)]) == [[(0, 1)], [(32, 33)]]


def test_the_gap_is_measured_from_the_latest_end_not_the_last_item():
    # The second item sits inside the first, which goes on for much longer.
    assert group([(0, 100), (10, 20), (125, 130)]) == [[(0, 100), (10, 20), (125, 130)]]
