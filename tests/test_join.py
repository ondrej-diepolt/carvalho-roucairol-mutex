import asyncio

A, B, C = (f"10.0.0.{k}:8001" for k in range(1, 4))
NEW, NEW2 = "10.0.0.9:8001", "10.0.0.8:8001"


async def until(condition):
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.005)


async def test_join_a_lone_node(cluster):
    c = await cluster(1)
    await c.api(A, "POST", "write/5")
    c.add(NEW)

    response = await c.join(NEW, A)

    assert response.status_code == 200
    assert response.json()["peers"] == {A: False}
    c.assert_group(A, NEW)
    assert c[NEW].read() == {"value": 5, "version": 1}


async def test_join_a_group_of_three_through_any_member(cluster):
    c = await cluster(3)
    await c.api(A, "POST", "write/5")
    c.add(NEW)

    assert (await c.join(NEW, B)).status_code == 200

    c.assert_group(A, B, C, NEW)
    assert c[NEW].mutex.has_permission == {A: False, B: False, C: False}
    await until(lambda: all(c[n].mutex.state.name == "IDLE" for n in c.nodes))


async def test_the_newcomer_works_as_a_full_member(cluster):
    c = await cluster(3)
    c.add(NEW)
    await c.join(NEW, C)

    await asyncio.gather(*(c.api(n, "POST", "increment") for n in (A, B, C, NEW)))

    c.assert_group(A, B, C, NEW)
    assert c[NEW].read()["value"] == 4


async def test_the_newcomer_takes_the_group_value_even_if_its_own_version_is_higher(cluster):
    c = await cluster(1)
    await c.api(A, "POST", "write/5")
    c.add(NEW)
    for value in (70, 71, 72):
        await c.api(NEW, "POST", f"write/{value}")

    await c.join(NEW, A)

    assert c[NEW].read() == {"value": 5, "version": 1}


async def test_join_waits_until_another_node_leaves_the_cs(cluster):
    c = await cluster(2)
    c.add(NEW)
    await c.api(A, "POST", "enter_cs")

    join = asyncio.create_task(c.join(NEW, B))
    await until(lambda: c[A].mutex.deferred == {B})
    assert c[NEW].mutex.peers == []

    await c.api(A, "POST", "leave_cs")
    assert (await join).status_code == 200
    c.assert_group(A, B, NEW)


async def test_join_through_a_member_whose_cs_is_held_by_hand_runs_inside_it(cluster):
    c = await cluster(2)
    c.add(NEW)
    await c.api(A, "POST", "enter_cs")

    assert (await c.join(NEW, A)).status_code == 200

    c.assert_group(A, B, NEW)
    assert c[A].mutex.state.name == "HELD"


async def test_every_member_knows_the_newcomer_before_it_is_welcomed(cluster, monkeypatch):
    c = await cluster(3)
    c.add(NEW)
    send = c[A].transport.send

    async def send_add_peer_slowly(peer, message):
        if message["type"] == "ADD_PEER":
            await asyncio.sleep(0.1)
        return await send(peer, message)

    monkeypatch.setattr(c[A].transport, "send", send_add_peer_slowly)

    assert (await c.join(NEW, A)).status_code == 200

    c.assert_group(A, B, C, NEW)


async def test_simultaneous_joins_through_different_members(cluster):
    c = await cluster(3)
    c.add(NEW)
    c.add(NEW2)
    for node_id in c.nodes:
        await c.api(node_id, "POST", "delay/20")

    answers = await asyncio.gather(c.join(NEW, B), c.join(NEW2, C))

    assert [a.status_code for a in answers] == [200, 200]
    c.assert_group(A, B, C, NEW, NEW2)


async def test_join_while_the_members_increment_loses_nothing(cluster):
    c = await cluster(3)
    for node_id in (A, B, C):
        await c.api(node_id, "POST", "delay/5")
    c.add(NEW)

    async def increment(node_id, times):
        for _ in range(times):
            assert (await c.api(node_id, "POST", "increment")).status_code == 200

    async def join_and_increment():
        assert (await c.join(NEW, B)).status_code == 200
        await increment(NEW, 5)

    await asyncio.gather(join_and_increment(), *(increment(n, 5) for n in (A, B, C)))

    c.assert_group(A, B, C, NEW)
    assert c[A].read()["value"] == 20


async def test_an_operation_called_during_the_join_runs_after_it_in_the_group(cluster):
    c = await cluster(2)
    await c.api(A, "POST", "write/10")
    c.add(NEW)
    await c.api(A, "POST", "enter_cs")
    join = asyncio.create_task(c.join(NEW, B))
    await until(lambda: c[A].mutex.deferred == {B})

    increment = asyncio.create_task(c.api(NEW, "POST", "increment"))
    await asyncio.sleep(0.02)
    assert c[NEW].read()["value"] == 0

    await c.api(A, "POST", "leave_cs")
    assert (await join).status_code == 200
    assert (await increment).json()["value"] == 11
    c.assert_group(A, B, NEW)


async def test_join_is_refused_when_the_node_already_has_peers(cluster):
    c = await cluster(2)
    assert (await c.join(B, A)).status_code == 409
    c.assert_group(A, B)


async def test_join_is_refused_while_the_node_is_in_its_own_cs(cluster):
    c = await cluster(1)
    c.add(NEW)
    await c.api(NEW, "POST", "enter_cs")

    assert (await c.join(NEW, A)).status_code == 409

    assert c[A].mutex.peers == []


async def test_join_is_refused_while_another_join_is_running(cluster):
    c = await cluster(2)
    c.add(NEW)
    await c.api(A, "POST", "enter_cs")
    join = asyncio.create_task(c.join(NEW, B))
    await until(lambda: c[A].mutex.deferred == {B})

    assert (await c.join(NEW, A)).status_code == 409

    await c.api(A, "POST", "leave_cs")
    assert (await join).status_code == 200
    c.assert_group(A, B, NEW)


async def test_a_node_cannot_join_itself(cluster):
    c = await cluster(1)
    assert (await c.join(A, A)).status_code == 409
    assert c[A].mutex.peers == []


async def test_join_through_a_dead_node_fails_and_can_be_repeated(cluster):
    c = await cluster(1)
    c.add(NEW)

    assert (await c.join(NEW, "10.0.0.77:8001")).status_code == 409

    assert (await c.join(NEW, A)).status_code == 200
    c.assert_group(A, NEW)


async def test_join_times_out_and_is_not_admitted_later(cluster):
    c = await cluster(2)
    c.add(NEW).join_timeout = 0.05
    await c.api(B, "POST", "enter_cs")

    assert (await c.join(NEW, A)).status_code == 409  # A cannot enter the CS to admit it
    await c.api(B, "POST", "leave_cs")

    await until(lambda: f"{NEW} no longer waits" in c.log_of(A))
    assert c[NEW].mutex.peers == []
    c.assert_group(A, B)


async def test_the_old_join_is_ignored_after_a_repeated_one_through_another_member(cluster):
    c = await cluster(3)
    c.add(NEW).join_timeout = 0.05
    await c.api(C, "POST", "enter_cs")
    assert (await c.join(NEW, A)).status_code == 409  # A still has this JOIN waiting
    c[NEW].join_timeout = 5
    join = asyncio.create_task(c.join(NEW, B))
    await until(lambda: c[C].mutex.deferred == {A, B})

    await c.api(C, "POST", "leave_cs")

    assert (await join).status_code == 200
    await c.api(NEW, "POST", "increment")
    await c.api(A, "POST", "increment")
    c.assert_group(A, B, C, NEW)


async def test_the_old_join_is_ignored_while_a_repeated_one_is_on_its_way(cluster):
    c = await cluster(2)
    c.add(NEW).join_timeout = 0.05
    await c.api(B, "POST", "enter_cs")
    assert (await c.join(NEW, A)).status_code == 409  # A still has this JOIN waiting
    c[NEW].join_timeout = 5
    await c.api(NEW, "POST", "delay/200")
    join = asyncio.create_task(c.join(NEW, A))
    await until(lambda: c.log_of(NEW).count("send JOIN") == 2)

    await c.api(B, "POST", "leave_cs")
    await until(lambda: f"{NEW} no longer waits" in c.log_of(A))

    assert (await join).status_code == 200
    c.assert_group(A, B, NEW)


async def test_a_welcome_that_was_not_asked_for_is_refused(cluster):
    c = await cluster(1)
    body = {"type": "WELCOME", "sender": B, "clock": 1, "attempt": 1}
    body |= {"peers": [B], "value": 9, "version": 9}

    response = await c.client.post(f"http://{A}/internal/message", json=body)

    assert response.status_code != 200
    assert c[A].mutex.peers == []
    assert c[A].read() == {"value": 0, "version": 0}


async def test_rejoin_replaces_the_entry_left_from_an_earlier_membership(cluster):
    c = await cluster(2)
    c.add(B)  # B restarts as a fresh lone node, A still lists the old one

    assert (await c.join(B, A)).status_code == 200

    c.assert_group(A, B)


async def test_join_is_logged_on_both_sides(cluster):
    c = await cluster(1)
    c.add(NEW)
    await c.join(NEW, A)

    assert f"recv JOIN from {NEW}" in c.log_of(A)
    assert f"send WELCOME to {NEW}" in c.log_of(A)
    assert f"joined the group through {A}" in c.log_of(NEW)
