"""A dead peer is noticed when a send to it fails, or by probing it while waiting for the CS."""

import asyncio

A, B, C = (f"10.0.0.{k}:8001" for k in range(1, 4))


async def until(condition):
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.005)


async def test_the_others_drop_a_killed_node_that_holds_their_permissions(cluster):
    c = await cluster(3)
    await c.api(B, "POST", "increment")  # B takes the permissions of its pairs
    await c.api(B, "POST", "kill")

    answers = await asyncio.gather(*(c.api(n, "POST", "increment") for n in (A, C)))

    assert [a.status_code for a in answers] == [200, 200]
    c.assert_group(A, C)
    assert c[A].read()["value"] == 3
    assert f"send REQUEST to {B} failed" in c.log_of(A)


async def test_nodes_waiting_for_a_killed_cs_holder_notice_it_by_probing(cluster):
    c = await cluster(3)
    await c.api(B, "POST", "enter_cs")
    waiting = [asyncio.create_task(c.api(n, "POST", "increment")) for n in (A, C)]
    await until(lambda: c[B].mutex.deferred == {A, C})

    await c.api(B, "POST", "kill")  # no send to B fails: A and C have nothing more to send it

    assert [(await w).status_code for w in waiting] == [200, 200]
    c.assert_group(A, C)
    assert c[A].read()["value"] == 2
    assert f"probe of {B} failed" in c.log_of(A)


async def test_a_cs_holder_killed_and_revived_at_once_is_still_dropped(cluster):
    """The revived node answers probes, but it forgot the pair and my deferred REQUEST."""
    c = await cluster(3)
    await c.api(B, "POST", "enter_cs")
    increment = asyncio.create_task(c.api(A, "POST", "increment"))
    await until(lambda: c[B].mutex.deferred == {A})

    await c.api(B, "POST", "kill")
    await c.api(B, "POST", "revive")

    assert (await increment).status_code == 200
    assert B not in c[A].mutex.peers
    assert (await c.join(B, A)).status_code == 200
    await asyncio.gather(*(c.api(n, "POST", "increment") for n in (A, B, C)))
    c.assert_group(A, B, C)
    assert c[A].read()["value"] == 4


async def test_a_living_cs_holder_is_not_dropped_however_long_it_stays(cluster):
    c = await cluster(2)
    await c.api(B, "POST", "enter_cs")
    increment = asyncio.create_task(c.api(A, "POST", "increment"))
    await until(lambda: c.log_of(A).count(f"probing {[B]}") >= 3)

    assert c[A].mutex.peers == [B]
    await c.api(B, "POST", "leave_cs")
    assert (await increment).status_code == 200
    c.assert_group(A, B)


async def test_only_peers_whose_permission_is_missing_are_probed(cluster):
    c = await cluster(3)
    await c.api(B, "POST", "increment")  # B holds A-B and B-C; A still holds A-C
    await c.api(B, "POST", "enter_cs")
    increment = asyncio.create_task(c.api(A, "POST", "increment"))
    await until(lambda: f"probing {[B]}" in c.log_of(A))

    assert f"probing {[B, C]}" not in c.log_of(A)
    await c.api(B, "POST", "leave_cs")
    assert (await increment).status_code == 200


async def test_no_probes_without_waiting(cluster):
    c = await cluster(2)
    await asyncio.gather(*(c.api(n, "POST", "increment") for n in (A, B)))
    probes = c.log_of(A).count("probing")

    await asyncio.sleep(10 * c[A].probe_interval)

    assert c.log_of(A).count("probing") == probes
