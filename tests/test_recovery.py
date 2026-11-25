"""A node killed in the middle of a write: the survivors synchronize before dropping it."""

import asyncio

A, B, C = (f"10.0.0.{k}:8001" for k in range(1, 4))


async def until(condition):
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.005)


def kill_after_updating_only_b(c, monkeypatch):
    """A's next write reaches B, then A is killed before its UPDATE reaches C."""
    send = c[A].transport.send

    async def send_and_die(peer, message):
        if message["type"] == "UPDATE" and peer == C:
            await until(lambda: c[B].read()["version"] == 1)
            await c[A].kill()
        return await send(peer, message)

    monkeypatch.setattr(c[A].transport, "send", send_and_die)


async def test_finding_the_writer_dead_on_send_takes_the_newest_copy(cluster, monkeypatch):
    c = await cluster(3)  # A holds every permission
    kill_after_updating_only_b(c, monkeypatch)

    assert (await c.api(A, "POST", "write/5")).status_code == 409
    assert (c[B].read()["value"], c[C].read()["value"]) == (5, 0)  # replicas differ for now

    assert (await c.api(C, "POST", "increment")).json()["value"] == 6  # REQUEST to A fails
    assert c[B].read() == {"value": 6, "version": 2}
    assert f"synchronized from {B}" in c.log_of(C)

    assert (await c.api(B, "POST", "increment")).json()["value"] == 7  # B drops A too
    c.assert_group(B, C)


async def test_finding_the_writer_dead_by_probing_takes_the_newest_copy(cluster, monkeypatch):
    c = await cluster(3)
    await c.api(A, "POST", "enter_cs")
    increment = asyncio.create_task(c.api(C, "POST", "increment"))
    await until(lambda: c[A].mutex.deferred == {C})
    kill_after_updating_only_b(c, monkeypatch)

    assert (await c.api(A, "POST", "write/5")).status_code == 409

    assert (await increment).json()["value"] == 6
    assert c[B].read() == {"value": 6, "version": 2}
    assert (await c.api(B, "POST", "increment")).json()["value"] == 7
    c.assert_group(B, C)


async def test_without_a_newer_copy_the_own_one_is_kept(cluster):
    c = await cluster(3)
    await c.api(B, "POST", "write/3")
    await c.api(B, "POST", "kill")

    assert (await c.api(A, "POST", "increment")).json()["value"] == 4
    assert (await c.api(C, "POST", "increment")).json()["value"] == 5

    c.assert_group(A, C)
    assert "synchronized" not in c.log_of(A) + c.log_of(C)
