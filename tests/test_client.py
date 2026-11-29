"""LightBtClient connection handling with a fake bleak client."""
import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bleak.backends.device import BLEDevice
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.ilink_light import light_bt_client as mod
from custom_components.ilink_light.light_bt_client import (
    IDLE_DISCONNECT_SECONDS,
    LightBtClient,
)

MAC = "aa:bb:cc:dd:ee:ff"


class FakeBleak:
    def __init__(self):
        self.is_connected = True
        self.writes: list[bytes] = []
        self.write_gatt_char = AsyncMock(side_effect=self._write)
        self.start_notify = AsyncMock()
        self.disconnect = AsyncMock(side_effect=self._disconnect)

    async def _write(self, char, data, response=True):
        self.writes.append(bytes(data))

    async def _disconnect(self):
        self.is_connected = False


@pytest.fixture
def fake(hass: HomeAssistant):
    clients: list[FakeBleak] = []

    async def establish(*args, **kwargs):
        c = FakeBleak()
        clients.append(c)
        return c

    device = BLEDevice(MAC.upper(), "light", {})
    with (
        patch.object(mod, "establish_connection", side_effect=establish) as est,
        patch.object(mod.bluetooth, "async_ble_device_from_address", return_value=device),
        patch.object(mod.bluetooth, "async_last_service_info", return_value=None),
    ):
        yield clients, est


@pytest.fixture
async def make_client(hass: HomeAssistant, fake):
    created: list[LightBtClient] = []

    def _make(**kwargs) -> LightBtClient:
        c = LightBtClient(hass, MAC, **kwargs)
        created.append(c)
        return c

    yield _make
    for c in created:  # cancels the idle timer like unloading the entry does
        await c.disconnect(force=True)


async def test_connection_is_reused_between_commands(hass, fake, make_client):
    clients, est = fake
    client = make_client()
    await client.turn_on()
    await client.set_brightness(100)
    await client.turn_off()
    assert est.await_count == 1
    assert len(clients[0].writes) == 3


async def test_idle_timeout_disconnects_then_reconnects(hass, fake, make_client):
    clients, est = fake
    client = make_client(keep_alive=False)
    await client.turn_on()
    async_fire_time_changed(
        hass, dt_util.utcnow() + timedelta(seconds=IDLE_DISCONNECT_SECONDS + 1)
    )
    await hass.async_block_till_done()
    clients[0].disconnect.assert_awaited_once()
    assert not client.is_connected()

    await client.turn_on()
    assert est.await_count == 2


async def test_commands_are_serialized_in_order(hass, fake, make_client):
    clients, _ = fake
    client = make_client()
    await asyncio.gather(client.set_brightness(10), client.set_brightness(20), client.set_brightness(30))
    sent = [w[5] for w in clients[0].writes]  # brightness byte
    assert sent == [10, 20, 30]


async def test_write_error_reconnects_and_resends(hass, fake, make_client):
    clients, est = fake
    client = make_client()
    await client.turn_on()
    clients[0].write_gatt_char.side_effect = OSError("stale connection")
    await client.turn_off()  # no error: sent again on a new connection
    assert est.await_count == 2
    assert not clients[0].is_connected
    assert len(clients[1].writes) == 1


async def test_write_error_twice_raises_and_drops_connection(hass, fake, make_client):
    clients, est = fake
    client = make_client()
    await client.turn_on()
    clients[0].write_gatt_char.side_effect = OSError("boom")

    async def broken(*args, **kwargs):
        c = FakeBleak()
        c.write_gatt_char.side_effect = OSError("still broken")
        clients.append(c)
        return c

    est.side_effect = broken
    with pytest.raises(OSError):
        await client.turn_on()
    assert not client.is_connected()


async def test_first_write_without_answer_is_sent_again(hass, fake, make_client):
    clients, est = fake
    calls = 0

    async def slow_then_fast(char, data, response=True):
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.sleep(10)

    client = make_client()
    with patch.object(mod, "FIRST_WRITE_TIMEOUT_SECONDS", 0.05):
        # connect first so we can install the failing write on the new connection
        original = est.side_effect

        async def establish(*args, **kwargs):
            c = await original(*args, **kwargs)
            c.write_gatt_char.side_effect = slow_then_fast
            return c

        est.side_effect = establish
        await client.turn_on()
    assert calls == 2  # same connection, command sent twice
    assert est.await_count == 1


async def test_slow_ack_on_warm_connection_is_not_resent(hass, fake, make_client):
    clients, est = fake
    client = make_client()
    await client.turn_on()  # opens the connection
    calls = 0

    async def never_acks(char, data, response=True):
        nonlocal calls
        calls += 1
        await asyncio.sleep(10)

    clients[0].write_gatt_char.side_effect = never_acks
    with patch.object(mod, "WRITE_TIMEOUT_SECONDS", 0.05):
        await client.turn_off()  # treated as sent, no error
    assert calls == 1
    assert est.await_count == 1


async def test_warm_writes_skip_the_acknowledgement_when_supported(
    hass, fake, make_client
):
    clients, est = fake
    original = est.side_effect

    async def establish(*args, **kwargs):
        c = await original(*args, **kwargs)
        char = MagicMock()
        char.properties = ["write", "write-without-response"]
        c.services = MagicMock()
        c.services.get_characteristic.return_value = char
        return c

    est.side_effect = establish
    client = make_client()
    await client.turn_on()
    await client.turn_off()
    responses = [c.kwargs["response"] for c in clients[0].write_gatt_char.call_args_list]
    assert responses == [True, False]  # first write confirmed, the rest not


async def test_writes_always_confirmed_when_not_supported(hass, fake, make_client):
    clients, _ = fake
    client = make_client()
    await client.turn_on()
    await client.turn_off()
    responses = [c.kwargs["response"] for c in clients[0].write_gatt_char.call_args_list]
    assert responses == [True, True]


async def test_connection_retries_look_up_the_device_again(hass, fake, make_client):
    _, est = fake
    client = make_client()
    await client.turn_on()
    callback = est.call_args.kwargs["ble_device_callback"]
    better = BLEDevice(MAC.upper(), "other-proxy", {})
    with patch.object(mod.bluetooth, "async_ble_device_from_address", return_value=better):
        assert callback() is better


async def test_connect_failure_raises_connection_error(hass, fake, make_client):
    _, est = fake
    est.side_effect = OSError("no adapter")
    client = make_client()
    with pytest.raises(ConnectionError):
        await client.turn_on()
    assert not client.busy


# -- keep-alive ---------------------------------------------------------------


async def _advance(hass, seconds):
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done()


async def test_keep_alive_never_closes_an_idle_connection(hass, fake, make_client):
    clients, est = fake
    client = make_client(keep_alive=True)
    await client.turn_on()
    await _advance(hass, IDLE_DISCONNECT_SECONDS * 20)
    assert client.is_connected()
    clients[0].disconnect.assert_not_awaited()
    await client.turn_off()
    assert est.await_count == 1


async def test_keep_alive_reconnects_after_the_link_drops(hass, fake, make_client):
    clients, est = fake
    client = make_client(keep_alive=True)
    await client.turn_on()
    # the light / adapter drops the link
    clients[0].is_connected = False
    client._on_disconnected(clients[0])
    assert not client.is_connected()
    await _advance(hass, mod.RECONNECT_BASE_SECONDS + 1)
    assert est.await_count == 2
    assert client.is_connected()


async def test_reconnect_backs_off_while_the_light_is_unreachable(hass, fake, make_client):
    clients, est = fake
    client = make_client(keep_alive=True)
    await client.turn_on()
    est.side_effect = OSError("out of range")
    delays: list[float] = []
    real = mod.async_call_later

    def spy(hass_, delay, action):
        delays.append(delay)
        return real(hass_, delay, action)

    with patch.object(mod, "async_call_later", side_effect=spy):
        clients[0].is_connected = False
        client._on_disconnected(clients[0])
        for _ in range(8):
            await _advance(hass, mod.RECONNECT_MAX_SECONDS + 1)

    # first retry quickly, then doubling, capped
    assert delays[0] == mod.RECONNECT_BASE_SECONDS
    assert delays[1:4] == [4, 8, 16]
    assert max(delays) == mod.RECONNECT_MAX_SECONDS

    est.side_effect = _establisher(clients)  # light is back
    await _advance(hass, mod.RECONNECT_MAX_SECONDS + 1)
    assert client.is_connected()
    assert client._reconnect_attempts == 0


def _establisher(clients):
    async def establish(*args, **kwargs):
        c = FakeBleak()
        clients.append(c)
        return c

    return establish


async def test_deliberate_disconnect_does_not_reconnect(hass, fake, make_client):
    clients, est = fake
    client = make_client(keep_alive=True)
    await client.turn_on()
    await client.disconnect(force=True)
    client._on_disconnected(clients[0])
    await _advance(hass, mod.RECONNECT_MAX_SECONDS * 2)
    assert est.await_count == 1
    assert not client.is_connected()


async def test_failed_first_connect_keeps_retrying_in_background(hass, fake, make_client):
    clients, est = fake
    est.side_effect = OSError("not ready")
    client = make_client(keep_alive=True)
    with pytest.raises(ConnectionError):
        await client.turn_on()
    est.side_effect = _establisher(clients)
    await _advance(hass, mod.RECONNECT_MAX_SECONDS + 1)
    assert client.is_connected()
