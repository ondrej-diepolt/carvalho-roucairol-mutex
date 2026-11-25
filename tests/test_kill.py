import asyncio

A, B, C = (f"10.0.0.{k}:8001" for k in range(1, 4))
NEW = "10.0.0.9:8001"


async def until(condition):
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.005)


async def test_a_killed_node_refuses_node_traffic_but_answers_the_api(cluster):
    c = await cluster(2)

    await c.api(B, "POST", "kill")

    message = {"type": "REPLY", "sender": A, "clock": 1}
    assert (await c.client.post(f"http://{B}/internal/message", json=message)).status_code == 503
    assert (await c.client.get(f"http://{B}/internal/state")).status_code == 503
    status = await c.api(B, "GET", "status")
    assert status.status_code == 200
    assert status.json()["killed"] is True


async def test_a_killed_node_is_alone_and_keeps_its_copy(cluster):
    c = await cluster(3)
    await c.api(A, "POST", "write/7")

    status = (await c.api(B, "POST", "kill")).json()

    assert status["peers"] == {}
    assert status["state"] == "IDLE"
    assert c[B].read()["value"] == 7
    assert c[A].mutex.peers == [B, C]  # the others notice only when they talk to it
    assert (await c.api(B, "POST", "increment")).json()["value"] == 8
    assert c[A].read()["value"] == c[C].read()["value"] == 7


async def test_a_message_on_its_way_is_lost_and_the_operation_fails(cluster):
    c = await cluster(3)
    await c.api(A, "POST", "delay/200")
    increment = asyncio.create_task(c.api(A, "POST", "increment"))
    await until(lambda: "send UPDATE" in c.log_of(A))

    await c.api(A, "POST", "kill")

    response = await increment
    assert response.status_code == 409
    assert "killed" in response.json()["detail"]
    assert c[B].read()["value"] == c[C].read()["value"] == 0


async def test_a_message_delayed_across_kill_and_revive_is_never_sent(cluster):
    c = await cluster(3)
    await c.api(A, "POST", "delay/200")
    increment = asyncio.create_task(c.api(A, "POST", "increment"))
    await until(lambda: "send UPDATE" in c.log_of(A))

    await c.api(A, "POST", "kill")
    await c.api(A, "POST", "revive")

    assert (await increment).status_code == 409
    assert "recv UPDATE" not in c.log_of(B)
    assert c[B].read()["value"] == 0


async def test_operations_waiting_for_the_cs_fail_when_the_node_is_killed(cluster):
    c = await cluster(2)
    await c.api(A, "POST", "enter_cs")
    waiting = [asyncio.create_task(c.api(B, "POST", "increment")) for _ in range(2)]
    await until(lambda: c[A].mutex.deferred == {B})

    await c.api(B, "POST", "kill")

    assert [(await w).status_code for w in waiting] == [409, 409]
    assert c[B].mutex.state.name == "IDLE"
    assert (await c.api(B, "POST", "increment")).status_code == 200  # alone, enters at once


async def test_kill_inside_a_manually_held_cs_leaves_it(cluster):
    c = await cluster(2)
    await c.api(A, "POST", "enter_cs")

    status = (await c.api(A, "POST", "kill")).json()

    assert status["state"] == "IDLE"
    assert (await c.api(A, "POST", "leave_cs")).status_code == 409
    assert (await c.api(A, "POST", "enter_cs")).status_code == 200


async def test_kill_ends_a_join_waiting_for_the_welcome(cluster):
    c = await cluster(2)
    c.add(NEW)
    await c.api(A, "POST", "enter_cs")  # A admits only after it leaves its CS
    join = asyncio.create_task(c.join(NEW, A))
    await until(lambda: f"recv JOIN from {NEW}" in c.log_of(A))

    await c.api(NEW, "POST", "kill")

    assert (await join).status_code == 409
    await c.api(A, "POST", "leave_cs")
    await until(lambda: f"{NEW} no longer waits for this join" in c.log_of(A))
    c.assert_group(A, B)
    assert c[NEW].mutex.peers == []


async def test_kill_stops_an_admission_in_progress(cluster):
    c = await cluster(2)
    c.add(NEW).join_timeout = 0.5
    await c.api(A, "POST", "delay/200")
    join = asyncio.create_task(c.join(NEW, A))
    await until(lambda: "send ADD_PEER" in c.log_of(A))

    await c.api(A, "POST", "kill")

    assert (await join).status_code == 409
    assert c[A].mutex.peers == []  # A does not finish admitting NEW
    assert c[A].mutex.state.name == "IDLE"
    assert c[B].mutex.peers == [A]  # the ADD_PEER on its way was lost
    assert (await c.api(A, "POST", "increment")).status_code == 200


async def test_after_revive_and_join_the_node_is_a_full_member(cluster):
    c = await cluster(3)
    await c.api(B, "POST", "increment")  # B takes the permissions of its pairs
    await c.api(B, "POST", "kill")
    assert (await c.api(A, "POST", "write/5")).status_code == 200  # A drops B on the way

    status = (await c.api(B, "POST", "revive")).json()
    assert status["killed"] is False
    assert status["peers"] == {}

    assert (await c.join(B, C)).status_code == 200
    c.assert_group(A, B, C)
    assert c[B].read()["value"] == 5
    await asyncio.gather(*(c.api(n, "POST", "increment") for n in (A, B, C)))
    c.assert_group(A, B, C)
    assert c[A].read()["value"] == 8


async def test_kill_and_revive_are_logged(cluster):
    c = await cluster(1)
    await c.api(A, "POST", "kill")
    await c.api(A, "POST", "revive")
    assert "killed" in c.log_of(A)
    assert "revived" in c.log_of(A)
