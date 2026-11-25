import asyncio

A, B, C = "10.0.0.1:8001", "10.0.0.2:8001", "10.0.0.3:8001"


async def api(c, node_id, method, path):
    """Call the control API; a request that hangs fails the test instead of blocking it."""
    return await asyncio.wait_for(c.api(node_id, method, path), timeout=5)


async def read(c, node_id):
    return (await api(c, node_id, "GET", "read")).json()


async def until(condition):
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.005)


async def test_variable_starts_at_zero(cluster):
    c = await cluster(1)
    assert await read(c, A) == {"value": 0, "version": 0}


async def test_write_is_on_every_replica_when_it_answers(cluster):
    c = await cluster(3)
    await api(c, A, "POST", "delay/50")

    assert (await api(c, A, "POST", "write/42")).status_code == 200

    for node_id in (A, B, C):
        assert await read(c, node_id) == {"value": 42, "version": 1}
        assert c[node_id].mutex.state.name == "IDLE"


async def test_writes_from_different_nodes_build_on_each_other(cluster):
    c = await cluster(3)
    for node_id, value in ((A, 1), (C, 2), (B, -3)):
        await api(c, node_id, "POST", f"write/{value}")

    for node_id in (A, B, C):
        assert await read(c, node_id) == {"value": -3, "version": 3}


async def test_concurrent_writes_leave_all_replicas_equal(cluster):
    c = await cluster(3)
    for node_id in (A, B, C):
        await api(c, node_id, "POST", "delay/20")

    await asyncio.gather(
        *(api(c, n, "POST", f"write/{i}") for n in (A, B, C) for i in (10, 20)),
    )

    results = [await read(c, n) for n in (A, B, C)]
    assert results[0] == results[1] == results[2]
    assert results[0]["version"] == 6


async def test_update_is_adopted_only_if_newer(cluster):
    c = await cluster(2)
    await api(c, A, "POST", "write/5")
    await api(c, A, "POST", "write/6")  # version 2

    async def update(value, version):
        body = {"type": "UPDATE", "sender": A, "clock": 50, "value": value, "version": version}
        response = await c.client.post(f"http://{B}/internal/message", json=body)
        assert response.status_code == 200

    await update(99, version=1)
    assert await read(c, B) == {"value": 6, "version": 2}
    await update(98, version=2)
    assert await read(c, B) == {"value": 6, "version": 2}
    await update(97, version=3)
    assert await read(c, B) == {"value": 97, "version": 3}


async def test_write_waits_for_the_cs_held_by_another_node(cluster):
    c = await cluster(2)
    await api(c, A, "POST", "enter_cs")

    write = asyncio.create_task(api(c, B, "POST", "write/7"))
    await until(lambda: c[A].mutex.deferred == {B})
    assert await read(c, B) == {"value": 0, "version": 0}

    await api(c, A, "POST", "leave_cs")
    assert (await write).status_code == 200
    assert (await read(c, A))["value"] == 7


async def test_write_in_a_manually_held_cs_does_not_acquire_again(cluster):
    c = await cluster(2)
    await api(c, A, "POST", "enter_cs")

    assert (await api(c, A, "POST", "write/7")).status_code == 200

    assert c[A].mutex.state.name == "HELD"
    assert (await read(c, B))["value"] == 7
    assert (await api(c, A, "POST", "leave_cs")).status_code == 200
    assert c[A].mutex.state.name == "IDLE"


async def test_write_called_while_enter_cs_waits_runs_inside_it(cluster):
    c = await cluster(2)
    await api(c, A, "POST", "enter_cs")
    enter = asyncio.create_task(api(c, B, "POST", "enter_cs"))
    await until(lambda: c[A].mutex.deferred == {B})
    write = asyncio.create_task(api(c, B, "POST", "write/7"))
    await asyncio.sleep(0.02)

    await api(c, A, "POST", "leave_cs")

    assert (await enter).status_code == 200
    assert (await write).status_code == 200
    assert c[B].mutex.state.name == "HELD"


async def test_enter_cs_waits_for_a_running_write(cluster):
    c = await cluster(2)
    await api(c, A, "POST", "delay/100")
    write = asyncio.create_task(api(c, A, "POST", "write/7"))
    await until(lambda: c[A].value == 7)

    assert (await api(c, A, "POST", "enter_cs")).status_code == 200

    assert (await write).status_code == 200
    assert c[A].mutex.state.name == "HELD"


async def test_leave_cs_waits_for_a_running_write(cluster):
    c = await cluster(2)
    await api(c, A, "POST", "enter_cs")
    await api(c, A, "POST", "delay/100")
    write = asyncio.create_task(api(c, A, "POST", "write/7"))
    await until(lambda: c[A].value == 7)

    assert (await api(c, A, "POST", "leave_cs")).status_code == 200

    assert (await read(c, B))["value"] == 7
    assert (await write).status_code == 200
    assert c[A].mutex.state.name == "IDLE"


async def test_leave_cs_twice_while_a_write_runs_is_refused(cluster):
    c = await cluster(2)
    await api(c, A, "POST", "enter_cs")
    await api(c, A, "POST", "delay/100")
    write = asyncio.create_task(api(c, A, "POST", "write/7"))
    await until(lambda: c[A].value == 7)

    answers = await asyncio.gather(*(api(c, A, "POST", "leave_cs") for _ in range(2)))

    assert sorted(a.status_code for a in answers) == [200, 409]
    assert (await write).status_code == 200


async def test_leave_cs_does_not_interrupt_a_write_that_took_the_cs_itself(cluster):
    c = await cluster(2)
    await api(c, A, "POST", "delay/100")
    write = asyncio.create_task(api(c, A, "POST", "write/7"))
    await until(lambda: c[A].value == 7)

    assert (await api(c, A, "POST", "leave_cs")).status_code == 409

    assert (await write).status_code == 200
    assert (await read(c, B))["value"] == 7


async def test_status_and_internal_state_show_the_variable(cluster):
    c = await cluster(1)
    await api(c, A, "POST", "write/8")

    status = (await api(c, A, "GET", "status")).json()
    assert (status["value"], status["version"]) == (8, 1)
    state = await c.client.get(f"http://{A}/internal/state")
    assert state.json() == {"value": 8, "version": 1, "joining": None, "peers": []}


async def test_write_refuses_a_value_that_is_not_an_integer(cluster):
    c = await cluster(1)
    assert (await api(c, A, "POST", "write/abc")).status_code == 422
    assert await read(c, A) == {"value": 0, "version": 0}


async def test_variable_changes_are_logged_on_the_writer_and_the_replicas(cluster, tmp_path):
    c = await cluster(2)
    await api(c, A, "POST", "write/42")

    log_a = (tmp_path / "10.0.0.1_8001.log").read_text(encoding="utf-8")
    log_b = (tmp_path / "10.0.0.2_8001.log").read_text(encoding="utf-8")
    assert f"[{A}] value = 42 (version 1)" in log_a
    assert f"[{B}] value = 42 (version 1)" in log_b
