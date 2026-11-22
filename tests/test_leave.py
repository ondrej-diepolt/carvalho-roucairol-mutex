import asyncio

A, B, C = (f"10.0.0.{k}:8001" for k in range(1, 4))


async def until(condition):
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.005)


async def test_the_others_forget_the_leaver_and_keep_working(cluster):
    c = await cluster(3)

    response = await c.api(B, "POST", "leave")

    assert response.status_code == 200
    assert response.json()["peers"] == {}
    c.assert_group(A, C)
    for node_id in (A, C):
        assert (await c.api(node_id, "POST", "increment")).status_code == 200
    c.assert_group(A, C)
    assert c[A].read()["value"] == 2


async def test_the_leaver_is_alone_and_keeps_its_own_copy(cluster):
    c = await cluster(3)
    await c.api(A, "POST", "write/5")
    await c.api(B, "POST", "leave")

    assert (await c.api(B, "POST", "increment")).json()["value"] == 6

    assert c[B].mutex.state.name == "IDLE"
    assert c[A].read()["value"] == c[C].read()["value"] == 5


async def test_leave_waits_until_another_node_leaves_the_cs(cluster):
    c = await cluster(3)
    await c.api(A, "POST", "enter_cs")

    leave = asyncio.create_task(c.api(B, "POST", "leave"))
    await until(lambda: c[A].mutex.deferred == {B})
    assert c[A].mutex.peers == [B, C]

    await c.api(A, "POST", "leave_cs")
    assert (await leave).status_code == 200
    c.assert_group(A, C)


async def test_a_node_waiting_for_the_leaver_continues(cluster):
    c = await cluster(3)
    await c.api(A, "POST", "enter_cs")
    increments = [asyncio.create_task(c.api(n, "POST", "increment")) for n in (B, C)]
    await until(lambda: c[A].mutex.deferred == {B, C})

    assert (await c.api(A, "POST", "leave")).status_code == 200

    assert [(await i).status_code for i in increments] == [200, 200]
    c.assert_group(B, C)
    assert c[B].read()["value"] == 2


async def test_leave_in_a_manually_held_cs_leaves_the_node_in_its_own_cs(cluster):
    c = await cluster(2)
    await c.api(A, "POST", "enter_cs")
    waiting = asyncio.create_task(c.api(B, "POST", "enter_cs"))
    await until(lambda: c[A].mutex.deferred == {B})

    await c.api(A, "POST", "leave")

    assert (await waiting).status_code == 200
    assert c[A].status()["state"] == "HELD"
    assert c[A].status()["deferred"] == []
    sent = c.log_of(A).count("send ")
    assert (await c.api(A, "POST", "leave_cs")).status_code == 200
    assert c.log_of(A).count("send ") == sent  # nobody is waiting for it any more


async def test_leave_answers_after_every_peer_has_processed_it(cluster):
    c = await cluster(3)
    await c.api(B, "POST", "delay/50")

    await c.api(B, "POST", "leave")

    c.assert_group(A, C)


async def test_leave_while_everybody_increments_loses_nothing(cluster):
    c = await cluster(4)
    ids = list(c.nodes)
    for i, node_id in enumerate(ids):
        await c.api(node_id, "POST", f"delay/{i * 4}")

    async def increment(node_id):
        for _ in range(5):
            assert (await c.api(node_id, "POST", "increment")).status_code == 200

    async def increment_and_leave(node_id):
        await increment(node_id)
        assert (await c.api(node_id, "POST", "leave")).status_code == 200

    await asyncio.gather(increment_and_leave(ids[3]), *(increment(n) for n in ids[:3]))

    c.assert_group(*ids[:3])
    assert c[A].read()["value"] == 20


async def test_two_nodes_leave_at_once(cluster):
    c = await cluster(4)
    ids = list(c.nodes)
    for node_id in ids:
        await c.api(node_id, "POST", "delay/10")

    answers = await asyncio.gather(*(c.api(n, "POST", "leave") for n in ids[:2]))

    assert [a.status_code for a in answers] == [200, 200]
    c.assert_group(*ids[2:])
    assert c[ids[0]].mutex.peers == c[ids[1]].mutex.peers == []


async def test_the_leaver_can_join_again(cluster):
    c = await cluster(3)
    await c.api(B, "POST", "leave")
    await c.api(A, "POST", "write/9")

    assert (await c.join(B, C)).status_code == 200

    c.assert_group(A, B, C)
    assert c[B].read()["value"] == 9


async def test_leave_of_a_lone_node_is_refused(cluster):
    c = await cluster(1)
    assert (await c.api(A, "POST", "leave")).status_code == 409
    assert c[A].mutex.state.name == "IDLE"


async def test_leave_is_logged_on_both_sides(cluster):
    c = await cluster(2)
    await c.api(B, "POST", "leave")

    assert f"send LEAVE to {A}" in c.log_of(B)
    assert "left the group" in c.log_of(B)
    assert f"recv LEAVE from {B}" in c.log_of(A)
    assert f"peer {B} removed" in c.log_of(A)
