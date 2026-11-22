import asyncio

from cr_mutex.mutex import State

A, B, C = "10.0.0.1:8001", "10.0.0.2:8001", "10.0.0.3:8001"


async def test_concurrent_enter_cs_over_http_with_delay(cluster):
    c = await cluster(3)
    inside = []
    entries = []

    async def use_cs(node_id: str, rounds: int) -> None:
        for _ in range(rounds):
            assert (await c.api(node_id, "POST", "enter_cs")).status_code == 200
            inside.append(node_id)
            entries.append(node_id)
            assert len(inside) == 1, f"two nodes in the CS: {inside}"
            assert [n for n in c.nodes if c[n].mutex.state is State.HELD] == [node_id]
            await asyncio.sleep(0.3)  # much longer than the delay: requests arrive while inside
            inside.remove(node_id)
            assert (await c.api(node_id, "POST", "leave_cs")).status_code == 200

    for node_id in (A, B, C):
        assert (await c.api(node_id, "POST", "delay/30")).status_code == 200

    await asyncio.wait_for(asyncio.gather(*(use_cs(n, 3) for n in (A, B, C))), timeout=20)

    assert sorted(entries) == sorted([A, B, C] * 3)


async def test_status_shows_state_and_permissions(cluster):
    c = await cluster(2)  # A holds {A,B}
    status = (await c.api(B, "GET", "status")).json()
    assert status["id"] == B
    assert status["state"] == "IDLE"
    assert status["peers"] == {A: False}

    await c.api(B, "POST", "enter_cs")

    status = (await c.api(B, "GET", "status")).json()
    assert status["state"] == "HELD"
    assert status["peers"] == {A: True}
    assert (await c.api(A, "GET", "status")).json()["peers"] == {B: False}


async def test_enter_twice_or_leave_without_entering_is_refused(cluster):
    c = await cluster(1)
    assert (await c.api(A, "POST", "leave_cs")).status_code == 409
    assert (await c.api(A, "POST", "enter_cs")).status_code == 200
    assert (await c.api(A, "POST", "enter_cs")).status_code == 409


async def test_delay_is_set_through_the_api(cluster):
    c = await cluster(1)
    assert (await c.api(A, "POST", "delay/1000")).status_code == 200
    assert c[A].transport.delay_ms == 1000
    assert (await c.api(A, "GET", "status")).json()["delay_ms"] == 1000


async def test_messages_are_logged_with_lamport_time(cluster, tmp_path):
    c = await cluster(2)
    await c.api(B, "POST", "enter_cs")

    log_b = (tmp_path / "10.0.0.2_8001.log").read_text(encoding="utf-8")
    log_a = (tmp_path / "10.0.0.1_8001.log").read_text(encoding="utf-8")
    assert f"[{B}] send REQUEST to {A}" in log_b
    assert f"[{A}] recv REQUEST from {B}" in log_a
    assert f"[{B}] recv REPLY from {A}" in log_b
    assert "HELD" in log_b
