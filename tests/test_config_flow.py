"""Config flow, options flow and migration tests."""
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_IMPORT, SOURCE_USER
from homeassistant.const import CONF_DEVICES
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ilink_light.const import DOMAIN

SETUP = "custom_components.ilink_light.async_setup_entry"
MAC = "aa:bb:cc:dd:ee:ff"


def _info() -> BluetoothServiceInfoBleak:
    from bleak.backends.device import BLEDevice
    from habluetooth import BluetoothServiceInfoBleak as Info

    device = BLEDevice(MAC.upper(), " app", {})
    return Info(
        name=" app",
        address=MAC.upper(),
        rssi=-60,
        manufacturer_data={},
        service_data={},
        service_uuids=["0000a032-0000-1000-8000-00805f9b34fb"],
        source="local",
        device=device,
        advertisement=None,
        connectable=True,
        time=0,
        tx_power=None,
    )


async def test_bluetooth_discovery(hass: HomeAssistant, enable_bluetooth) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=_info()
    )
    assert result["step_id"] == "bluetooth_confirm"
    with patch(SETUP, return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"name": "Desk"}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"mac": MAC, "name": "Desk"}
    assert result["result"].unique_id == MAC


async def test_user_invalid_mac(hass: HomeAssistant, enable_bluetooth) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "x", "mac": "nope"}
    )
    assert result["errors"] == {"mac": "invalid_mac"}


async def test_user_device_not_found(hass: HomeAssistant, enable_bluetooth) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "x", "mac": MAC}
    )
    assert result["errors"] == {"base": "device_not_found"}


async def test_import_and_duplicate(hass: HomeAssistant, enable_bluetooth) -> None:
    data = {"mac": MAC, "name": "Lamp", "scan_interval": 60, "scan_interval_fast": 7}
    with patch(SETUP, return_value=True):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_IMPORT}, data=data
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["options"] == {"scan_interval": 60, "scan_interval_fast": 7}
        again = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_IMPORT}, data=data
        )
    assert again["type"] is FlowResultType.ABORT


async def test_options_flow(hass: HomeAssistant, enable_bluetooth) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, version=3, unique_id=MAC, data={"mac": MAC, "name": "Lamp"}
    )
    entry.add_to_hass(hass)
    with patch(SETUP, return_value=True):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"scan_interval": 120, "scan_interval_fast": 6}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        "scan_interval": 120,
        "scan_interval_fast": 6,
        "keep_alive": True,
    }


async def test_migrate_v2_splits_devices(hass: HomeAssistant, enable_bluetooth) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title="iLink Light",
        unique_id="iLink Light",
        data={
            CONF_DEVICES: {
                "AA:BB:CC:DD:EE:01": {
                    "mac": "AA:BB:CC:DD:EE:01",
                    "name": "One",
                    "scan_interval": 90,
                    "scan_interval_fast": 5,
                },
                "AA:BB:CC:DD:EE:02": {
                    "mac": "AA:BB:CC:DD:EE:02",
                    "name": "Two",
                    "scan_interval": 300,
                    "scan_interval_fast": 5,
                },
            }
        },
    )
    entry.add_to_hass(hass)
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)
    for mac, name in (("AA:BB:CC:DD:EE:01", "One"), ("AA:BB:CC:DD:EE:02", "Two")):
        dev_reg.async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={(DOMAIN, mac)}, name=name
        )
        ent_reg.async_get_or_create(
            "light", DOMAIN, f"{mac}-{name} Light", config_entry=entry
        )

    with patch(SETUP, return_value=True):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.version == 3
    assert entry.unique_id == "aa:bb:cc:dd:ee:01"
    assert entry.data == {"mac": "aa:bb:cc:dd:ee:01", "name": "One"}
    assert entry.options["scan_interval"] == 90
    assert ent_reg.async_get_entity_id("light", DOMAIN, "aa:bb:cc:dd:ee:01")
    assert dev_reg.async_get_device_by_identifier(
        (DOMAIN, "aa:bb:cc:dd:ee:01"), entry.entry_id
    )

    entries = hass.config_entries.async_entries(DOMAIN)
    assert {e.unique_id for e in entries} == {
        "aa:bb:cc:dd:ee:01",
        "aa:bb:cc:dd:ee:02",
    }
