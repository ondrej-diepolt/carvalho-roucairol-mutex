"""The FAQ topology test: the group shrinks to one node and grows back, working at every step."""

import asyncio

A, B, C, D, E = (f"10.0.0.{k}:8001" for k in range(1, 6))


async def five_nodes_that_increment(cluster):
    """A group of 5 with mixed message delays and a check "all members increment at once"."""
    c = await cluster(5)
    for i, node_id in enumerate(c.nodes):
        await c.api(node_id, "POST", f"delay/{i * 3}")  # different speeds mix up the messages
    group = [A, B, C, D, E]
    expected = 0

    async def everybody_increments():
        nonlocal expected
        answers = await asyncio.gather(*(c.api(n, "POST", "increment") for n in group))
        assert [a.status_code for a in answers] == [200] * len(group)
        expected += len(group)
        c.assert_group(*group)
        assert c[group[0]].read()["value"] == expected

    return c, group, everybody_increments


async def test_shrink_to_one_node_by_leaves_and_grow_back(cluster):
    c, group, everybody_increments = await five_nodes_that_increment(cluster)
    await everybody_increments()

    # Not in join order, so the first member (which held most permissions) also leaves.
    for leaver in (C, A, E, B):
        assert (await c.api(leaver, "POST", "leave")).status_code == 200
        group.remove(leaver)
        await everybody_increments()
    assert group == [D]

    # Each node joins through the one that joined before it, not always through the same one.
    for newcomer, member in ((A, D), (B, A), (C, B), (E, C)):
        assert (await c.join(newcomer, member)).status_code == 200
        group.append(newcomer)
        await everybody_increments()
    assert sorted(group) == [A, B, C, D, E]


async def test_shrink_to_one_node_by_kills_and_grow_back(cluster):
    c, group, everybody_increments = await five_nodes_that_increment(cluster)
    await everybody_increments()

    # One failure at a time (FAQ). The survivors notice the dead node when they increment:
    # a REQUEST, probe or UPDATE to it fails. C is killed while it holds the CS.
    for victim in (C, A, E, B):
        if victim == C:
            await c.api(C, "POST", "enter_cs")
        assert (await c.api(victim, "POST", "kill")).status_code == 200
        group.remove(victim)
        await everybody_increments()
    assert group == [D]

    for newcomer, member in ((A, D), (B, A), (C, B), (E, C)):
        assert (await c.api(newcomer, "POST", "revive")).status_code == 200
        assert (await c.join(newcomer, member)).status_code == 200
        group.append(newcomer)
        await everybody_increments()
    assert sorted(group) == [A, B, C, D, E]
