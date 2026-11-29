"""Setup / unload smoke test with a mocked Bluetooth client."""
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ilink_light.const import DOMAIN

MAC = "aa:bb:cc:dd:ee:ff"


async def test_setup_and_unload(hass: HomeAssistant, enable_bluetooth) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, version=3, unique_id=MAC, data={"mac": MAC, "name": "Lamp"}
    )
    entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.ilink_light.light_bt_client.LightBtClient.connect",
            AsyncMock(return_value=False),
        ),
        patch(
            "custom_components.ilink_light.light_bt_client.LightBtClient.disconnect",
            AsyncMock(),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED

        ent_reg = er.async_get(hass)
        entity_id = ent_reg.async_get_entity_id("light", DOMAIN, MAC)
        assert entity_id == "light.lamp"

        assert await hass.config_entries.async_unload(entry.entry_id)
        assert entry.state is ConfigEntryState.NOT_LOADED
