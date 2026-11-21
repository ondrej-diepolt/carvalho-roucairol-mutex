from cr_mutex.clock import LamportClock


def test_starts_at_zero():
    assert LamportClock().value == 0


def test_tick_increases_by_one_and_returns_new_value():
    clock = LamportClock()
    assert clock.tick() == 1
    assert clock.tick() == 2
    assert clock.value == 2


def test_update_with_larger_received_value_takes_max_plus_one():
    clock = LamportClock()
    clock.tick()  # 1
    assert clock.update(10) == 11
    assert clock.value == 11


def test_update_with_smaller_received_value_still_increases():
    clock = LamportClock()
    for _ in range(5):
        clock.tick()  # 5
    assert clock.update(2) == 6
