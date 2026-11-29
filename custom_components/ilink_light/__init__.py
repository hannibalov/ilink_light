"""Support for iLink lights."""
from __future__ import annotations

from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.const import CONF_DEVICES
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .const import (
    CONF_MAC,
    CONF_NAME,
    CONF_SCAN_INTERVAL,
    CONF_SCAN_INTERVAL_FAST,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL_FAST,
    DOMAIN,
    LOGGER,
    PLATFORMS,
)
from .coordinator import LightCoordinator

type ILinkConfigEntry = ConfigEntry[LightCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: ILinkConfigEntry) -> bool:
    """Set up one iLink light from a config entry."""
    coordinator = LightCoordinator(hass, entry)
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Fetch the initial state without blocking setup (the light may be asleep)
    entry.async_create_background_task(
        hass, coordinator.async_refresh(), "ilink_light_initial_refresh"
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ILinkConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_shutdown()
    return unload_ok


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate old entries.

    Version 2 stored every light in a single config entry. Version 3 uses one
    config entry per light. The first light keeps this entry (and its
    entities); the others are re-created through import flows.
    """
    if entry.version == 1:
        LOGGER.error("Sorry you have an old configuration, please remove and add again!")
        return False

    if entry.version == 2:
        devices: dict[str, dict] = dict(entry.data.get(CONF_DEVICES, {}))
        if not devices:
            hass.async_create_task(hass.config_entries.async_remove(entry.entry_id))
            return False

        ent_reg = er.async_get(hass)
        dev_reg = dr.async_get(hass)
        items = list(devices.values())
        first, rest = items[0], items[1:]

        # Remove registry leftovers of the lights that move to their own entry
        for conf in rest:
            old_mac = conf[CONF_MAC]
            for ent in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
                if ent.unique_id.startswith(f"{old_mac}-"):
                    ent_reg.async_remove(ent.entity_id)
            if device := dev_reg.async_get_device_by_identifier(
                (DOMAIN, old_mac), entry.entry_id
            ):
                dev_reg.async_remove_device(device.id)

        # Convert this entry into the first light
        old_mac = first[CONF_MAC]
        new_mac = dr.format_mac(old_mac)

        def _new_unique_id(ent: er.RegistryEntry) -> dict[str, str] | None:
            if ent.unique_id.startswith(f"{old_mac}-"):
                return {"new_unique_id": new_mac}
            return None

        await er.async_migrate_entries(hass, entry.entry_id, _new_unique_id)
        if old_mac != new_mac and (
            device := dev_reg.async_get_device_by_identifier(
                (DOMAIN, old_mac), entry.entry_id
            )
        ):
            dev_reg.async_update_device(
                device.id, new_identifiers={(DOMAIN, new_mac)}
            )

        hass.config_entries.async_update_entry(
            entry,
            data={CONF_MAC: new_mac, CONF_NAME: first[CONF_NAME]},
            options={
                CONF_SCAN_INTERVAL: first.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                CONF_SCAN_INTERVAL_FAST: first.get(
                    CONF_SCAN_INTERVAL_FAST, DEFAULT_SCAN_INTERVAL_FAST
                ),
            },
            title=first[CONF_NAME],
            unique_id=new_mac,
            version=3,
        )

        for conf in rest:
            hass.async_create_task(
                hass.config_entries.flow.async_init(
                    DOMAIN, context={"source": SOURCE_IMPORT}, data=conf
                )
            )
        LOGGER.info("Migrated iLink Light entry to one entry per light")

    return True
