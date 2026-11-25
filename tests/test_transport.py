import httpx

from cr_mutex import transport as transport_module
from cr_mutex.transport import Transport

PEER = "10.0.0.2:8001"
MESSAGE = {"type": "REPLY", "sender": "10.0.0.1:8001", "clock": 7}


def make_transport(handler) -> Transport:
    return Transport(httpx.AsyncClient(transport=httpx.MockTransport(handler)))


async def test_send_posts_the_message_and_returns_true_on_200():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, str(request.url), request.read()))
        return httpx.Response(200)

    assert await make_transport(handler).send(PEER, MESSAGE) is True
    method, url, body = seen[0]
    assert (method, url) == ("POST", f"http://{PEER}/internal/message")
    assert httpx.Response(200, content=body).json() == MESSAGE


async def test_send_returns_false_on_connection_error():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    assert await make_transport(handler).send(PEER, MESSAGE) is False


async def test_send_returns_false_on_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    assert await make_transport(handler).send(PEER, MESSAGE) is False


async def test_send_returns_false_on_error_status():
    for status in (403, 500, 503):
        transport = make_transport(lambda request, s=status: httpx.Response(s))
        assert await transport.send(PEER, MESSAGE) is False


async def test_disabled_transport_sends_nothing():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200)

    transport = make_transport(handler)
    transport.enabled = False

    assert await transport.send(PEER, MESSAGE) is False
    assert await transport.get_state(PEER) is None
    assert seen == []


async def test_delay_is_slept_before_the_message_is_sent(monkeypatch):
    events = []

    async def fake_sleep(seconds):
        events.append(("sleep", seconds))

    def handler(request):
        events.append(("post", request.url.path))
        return httpx.Response(200)

    monkeypatch.setattr(transport_module.asyncio, "sleep", fake_sleep)
    transport = make_transport(handler)
    transport.delay_ms = 1500

    await transport.send(PEER, MESSAGE)

    assert events == [("sleep", 1.5), ("post", "/internal/message")]


async def test_no_delay_means_no_sleep(monkeypatch):
    slept = []

    async def fake_sleep(seconds):
        slept.append(seconds)

    monkeypatch.setattr(transport_module.asyncio, "sleep", fake_sleep)
    await make_transport(lambda request: httpx.Response(200)).send(PEER, MESSAGE)

    assert slept == []


async def test_get_state_returns_the_peer_state():
    def handler(request):
        assert (request.method, request.url.path) == ("GET", "/internal/state")
        return httpx.Response(200, json={"value": 5, "version": 3})

    assert await make_transport(handler).get_state(PEER) == {"value": 5, "version": 3}


async def test_get_state_returns_none_when_the_peer_is_dead():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    assert await make_transport(handler).get_state(PEER) is None
    assert await make_transport(lambda request: httpx.Response(503)).get_state(PEER) is None


async def test_kill_during_the_delay_stops_the_message(monkeypatch):
    seen = []
    transport = make_transport(lambda request: seen.append(request) or httpx.Response(200))
    transport.delay_ms = 1000

    async def killed_while_sleeping(seconds):
        transport.enabled = False

    monkeypatch.setattr(transport_module.asyncio, "sleep", killed_while_sleeping)

    assert await transport.send(PEER, MESSAGE) is False
    assert seen == []


async def test_kill_and_revive_during_the_delay_still_stop_the_message(monkeypatch):
    seen = []
    transport = make_transport(lambda request: seen.append(request) or httpx.Response(200))
    transport.delay_ms = 1000

    async def killed_and_revived_while_sleeping(seconds):
        transport.kill()
        transport.revive()

    monkeypatch.setattr(transport_module.asyncio, "sleep", killed_and_revived_while_sleeping)

    assert await transport.send(PEER, MESSAGE) is False
    assert seen == []
    assert transport.enabled is True


async def test_kill_disables_and_revive_enables():
    transport = make_transport(lambda request: httpx.Response(200))
    transport.kill()
    assert await transport.send(PEER, MESSAGE) is False
    transport.revive()
    assert await transport.send(PEER, MESSAGE) is True
