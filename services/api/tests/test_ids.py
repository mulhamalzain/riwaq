import time

from app.core.ids import uuid7


def test_uuid7_version_and_variant() -> None:
    u = uuid7()
    assert u.version == 7
    assert u.variant == "specified in RFC 4122"


def test_uuid7_is_time_ordered_and_unique() -> None:
    ids = []
    for _ in range(2000):
        ids.append(uuid7())
    time.sleep(0.002)
    ids.append(uuid7())
    assert len(set(ids)) == len(ids)
    assert ids == sorted(ids)
