"""Command queueing in the coordinator."""
import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ilink_light.const import DOMAIN
from custom_components.ilink_light.coordinator import LightCoordinator, LightState

MAC = "aa:bb:cc:dd:ee:ff"


@pytest.fixture
def coordinator(hass: HomeAssistant) -> LightCoordinator:
    entry = MockConfigEntry(
        domain=DOMAIN, version=3, unique_id=MAC, data={"mac": MAC, "name": "Lamp"}
    )
    entry.add_to_hass(hass)
    coord = LightCoordinator(hass, entry)
    coord._client = AsyncMock()
    coord._client.busy = False
    return coord


async def test_waiting_command_is_replaced_by_newest_value(coordinator):
    gate = asyncio.Event()

    async def slow_brightness(value):
        await gate.wait()

    coordinator._client.set_brightness.side_effect = slow_brightness

    first = asyncio.create_task(coordinator.async_update_state(LightState.BRIGHTNESS, 10))
    await asyncio.sleep(0)  # 10 is being sent
    second = asyncio.create_task(coordinator.async_update_state(LightState.BRIGHTNESS, 20))
    third = asyncio.create_task(coordinator.async_update_state(LightState.BRIGHTNESS, 30))
    await asyncio.sleep(0)
    gate.set()
    await asyncio.gather(first, second, third)

    sent = [c.args[0] for c in coordinator._client.set_brightness.await_args_list]
    assert sent == [10, 30]  # 20 never reached the light
    assert coordinator.state[LightState.BRIGHTNESS] == 30


async def test_different_settings_are_all_sent_in_order(coordinator):
    await asyncio.gather(
        coordinator.async_update_state(LightState.POWER, True),
        coordinator.async_update_state(LightState.BRIGHTNESS, 50),
        coordinator.async_update_state(LightState.RGB, (1, 2, 3)),
    )
    coordinator._client.turn_on.assert_awaited_once()
    coordinator._client.set_rgb.assert_awaited_once_with(1, 2, 3)
    # brightness: once for the setting, once re-applied after the colour
    assert coordinator._client.set_brightness.await_count == 2


async def test_state_is_shown_before_the_command_is_sent(coordinator):
    gate = asyncio.Event()

    async def slow_off():
        await gate.wait()

    coordinator._client.turn_off.side_effect = slow_off
    task = asyncio.create_task(coordinator.async_update_state(LightState.POWER, False))
    await asyncio.sleep(0)
    assert coordinator.state[LightState.POWER] is False
    gate.set()
    await task


async def test_failed_command_raises_and_does_not_wedge_the_queue(coordinator):
    coordinator._client.turn_on.side_effect = ConnectionError("no")
    with pytest.raises(ConnectionError):
        await coordinator.async_update_state(LightState.POWER, True)
    coordinator._client.turn_on.side_effect = None
    assert await coordinator.async_update_state(LightState.POWER, True)
    assert not coordinator._pending


async def test_unknown_key_is_ignored(coordinator):
    assert await coordinator.async_update_state("nope", 1) is False
    assert not coordinator._pending


async def test_poll_jitter_differs_per_light_and_is_bounded(hass):
    jitters = set()
    for mac in ("aa:bb:cc:dd:ee:01", "aa:bb:cc:dd:ee:02", "aa:bb:cc:dd:ee:03"):
        entry = MockConfigEntry(domain=DOMAIN, version=3, unique_id=mac, data={"mac": mac, "name": mac})
        entry.add_to_hass(hass)
        c = LightCoordinator(hass, entry)
        assert 0 <= c._poll_jitter < 20
        jitters.add(c._poll_jitter)
    assert len(jitters) > 1
