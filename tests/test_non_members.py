import asyncio

import pytest

A, B, C = (f"10.0.0.{k}:8001" for k in range(1, 4))
NEW = "10.0.0.9:8001"
STRANGER = "10.0.0.77:8001"


async def until(condition):
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.005)


@pytest.mark.parametrize(
    "message",
    [
        {"type": "REQUEST", "ts": 1},
        {"type": "REPLY"},
        {"type": "UPDATE", "value": 99, "version": 99},
        {"type": "ADD_PEER", "peer": NEW},
        {"type": "LEAVE"},
        {"type": "WELCOME", "attempt": 1, "peers": [STRANGER], "value": 99, "version": 99},
    ],
    ids=lambda m: m["type"],
)
async def test_a_message_from_a_non_member_is_rejected_and_changes_nothing(cluster, message):
    c = await cluster(2)

    response = await c.client.post(
        f"http://{A}/internal/message", json={"sender": STRANGER, "clock": 1, **message}
    )

    assert response.status_code == 403
    c.assert_group(A, B)
    assert c[A].read() == {"value": 0, "version": 0}


async def test_the_sender_drops_the_peer_that_rejected_it(cluster):
    c = await cluster(3)
    c.add(B)  # B restarts as a lone node, A and C still list the old one

    assert (await c.api(A, "POST", "increment")).status_code == 200

    assert c[A].mutex.peers == [C]
    assert c[B].mutex.peers == []
    assert c[B].read()["value"] == 0


async def test_the_sender_drops_a_peer_whose_permission_it_waits_for(cluster):
    c = await cluster(2)
    await c.api(B, "POST", "increment")  # B takes the permission of the pair
    c.add(B)

    assert (await c.api(A, "POST", "increment")).status_code == 200

    assert c[A].mutex.peers == []
    assert c[B].mutex.peers == []


async def test_a_restarted_node_that_held_the_permissions_can_rejoin(cluster):
    c = await cluster(3)
    await c.api(B, "POST", "increment")  # B takes the permissions of its pairs
    c.add(B)

    assert (await c.join(B, A)).status_code == 200

    c.assert_group(A, B, C)
    await asyncio.gather(*(c.api(n, "POST", "increment") for n in (A, B, C)))
    c.assert_group(A, B, C)
    assert c[A].read()["value"] == 4


async def test_a_request_on_its_way_to_a_leaver_brings_nobody_back(cluster):
    c = await cluster(3)
    await c.api(B, "POST", "increment")  # B takes the permissions of its pairs
    await c.api(C, "POST", "delay/200")
    increment = asyncio.create_task(c.api(C, "POST", "increment"))
    await until(lambda: f"send REQUEST to {B}" in c.log_of(C))

    assert (await c.api(B, "POST", "leave")).status_code == 200

    assert (await increment).status_code == 200
    assert c[B].mutex.peers == []
    c.assert_group(A, C)


async def test_members_drop_a_newcomer_that_never_accepted_the_welcome(cluster, monkeypatch):
    c = await cluster(3)
    c.add(NEW).join_timeout = 0.2
    send = c[A].transport.send

    async def newcomer_gives_up_before_the_welcome(peer, message):
        if message["type"] == "WELCOME":
            await asyncio.sleep(0.4)
        return await send(peer, message)

    monkeypatch.setattr(c[A].transport, "send", newcomer_gives_up_before_the_welcome)

    assert (await c.join(NEW, A)).status_code == 409
    await until(lambda: c[A].mutex.state.name == "IDLE")
    assert c[A].mutex.peers == [B, C]
    assert c[NEW].mutex.peers == []

    for node_id in (B, C):
        assert (await c.api(node_id, "POST", "increment")).status_code == 200
    c.assert_group(A, B, C)


async def test_a_message_from_an_earlier_membership_does_not_reach_the_new_one(cluster):
    c = await cluster(3)
    await c.api(B, "POST", "increment")  # B takes the permissions of its pairs
    c.add(B)
    await c.api(C, "POST", "delay/300")
    increment = asyncio.create_task(c.api(C, "POST", "increment"))
    await until(lambda: f"send REQUEST to {B}" in c.log_of(C))

    assert (await c.join(B, A)).status_code == 200
    c.assert_group(A, B, C)

    assert (await increment).status_code == 200
    assert f"recv REQUEST from {C}" not in c.log_of(B).split("joined the group")[-1]
    c.assert_group(A, B, C)


async def test_a_rejection_is_logged(cluster):
    c = await cluster(1)
    body = {"type": "REPLY", "sender": STRANGER, "clock": 1}
    await c.client.post(f"http://{A}/internal/message", json=body)
    assert f"rejected REPLY from {STRANGER}" in c.log_of(A)
