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

    def _make() -> LightBtClient:
        c = LightBtClient(hass, MAC)
        created.append(c)
        return c

    yield _make
    for c in created:  # cancels the idle timer like unloading the entry does
        await c.disconnect()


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
    client = make_client()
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


async def test_write_error_drops_connection(hass, fake, make_client):
    clients, est = fake
    client = make_client()
    await client.turn_on()
    clients[0].write_gatt_char.side_effect = OSError("boom")
    with pytest.raises(OSError):
        await client.turn_on()
    assert not client.is_connected()
    await client.turn_on()  # reconnects
    assert est.await_count == 2


async def test_connect_failure_raises_connection_error(hass, fake, make_client):
    _, est = fake
    est.side_effect = OSError("no adapter")
    client = make_client()
    with pytest.raises(ConnectionError):
        await client.turn_on()
    assert not client.busy
