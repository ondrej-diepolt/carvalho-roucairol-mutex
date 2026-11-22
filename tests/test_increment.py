import asyncio

A, B = "10.0.0.1:8001", "10.0.0.2:8001"


async def api(c, node_id, method, path):
    return await asyncio.wait_for(c.api(node_id, method, path), timeout=30)


async def test_increment_adds_one_on_every_replica(cluster):
    c = await cluster(2)
    await api(c, A, "POST", "write/41")

    response = await api(c, B, "POST", "increment")

    assert response.status_code == 200
    assert response.json() == {"value": 42, "version": 2}
    assert c[A].read() == c[B].read() == {"value": 42, "version": 2}


async def test_no_increment_is_lost_with_5_nodes_and_message_delay(cluster):
    """Requirement S3: N nodes x K concurrent increments end at N*K on every replica."""
    k = 10
    c = await cluster(5)
    for i, node_id in enumerate(c.nodes):
        await api(c, node_id, "POST", f"delay/{i * 3}")  # different speeds, so orders mix

    async def increment_k_times(node_id):
        for _ in range(k):
            assert (await api(c, node_id, "POST", "increment")).status_code == 200

    await asyncio.gather(*(increment_k_times(n) for n in c.nodes))

    for node_id in c.nodes:
        assert c[node_id].read() == {"value": 5 * k, "version": 5 * k}


async def test_concurrent_increments_called_on_one_node(cluster):
    c = await cluster(2)
    await api(c, A, "POST", "delay/5")

    results = await asyncio.gather(*(api(c, A, "POST", "increment") for _ in range(5)))

    assert sorted(r.json()["value"] for r in results) == [1, 2, 3, 4, 5]
    assert c[B].read() == {"value": 5, "version": 5}


async def test_concurrent_increments_in_a_manually_held_cs(cluster):
    c = await cluster(2)
    await api(c, A, "POST", "enter_cs")
    await api(c, A, "POST", "delay/5")

    results = await asyncio.gather(*(api(c, A, "POST", "increment") for _ in range(5)))

    assert sorted(r.json()["value"] for r in results) == [1, 2, 3, 4, 5]
    assert c[A].mutex.state.name == "HELD"
    assert c[B].read() == {"value": 5, "version": 5}
