"""Config flow for the iLink Light integration."""
from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_ble_device_from_address,
    async_discovered_service_info,
)
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr, selector

from .commands import SERVICE_UUID
from .const import (
    CONF_MAC,
    CONF_NAME,
    CONF_SCAN_INTERVAL,
    CONF_KEEP_ALIVE,
    CONF_SCAN_INTERVAL_FAST,
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_KEEP_ALIVE,
    DEFAULT_SCAN_INTERVAL_FAST,
    DOMAIN,
)

MAC_RE = re.compile(r"([0-9a-f]{2}:){5}[0-9a-f]{2}")

INTERVAL = vol.All(vol.Coerce(int), vol.Range(min=5, max=999))
OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): INTERVAL,
        vol.Optional(
            CONF_SCAN_INTERVAL_FAST, default=DEFAULT_SCAN_INTERVAL_FAST
        ): INTERVAL,
        vol.Optional(CONF_KEEP_ALIVE, default=DEFAULT_KEEP_ALIVE): bool,
    }
)


class ILinkLightConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow: one config entry per light."""

    VERSION = 3

    def __init__(self) -> None:
        self._discovery_info: BluetoothServiceInfoBleak | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> ILinkLightOptionsFlow:
        """Get the options flow for this handler."""
        return ILinkLightOptionsFlow()

    def _create_entry(
        self, name: str, address: str, options: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_create_entry(
            title=name,
            data={CONF_MAC: address, CONF_NAME: name},
            options=options or {},
        )

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a flow initialized by bluetooth discovery."""
        address = dr.format_mac(discovery_info.address)
        await self.async_set_unique_id(address)
        self._abort_if_unique_id_configured()
        self._discovery_info = discovery_info
        self.context["title_placeholders"] = {"name": DEFAULT_NAME, "address": address}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm a discovered light and give it a name."""
        assert self._discovery_info is not None
        address = dr.format_mac(self._discovery_info.address)
        if user_input is not None:
            return self._create_entry(user_input[CONF_NAME], address)

        return self.async_show_form(
            step_id="bluetooth_confirm",
            data_schema=vol.Schema(
                {vol.Required(CONF_NAME, default=DEFAULT_NAME): str}
            ),
            description_placeholders={"address": address},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick a discovered light, or type a MAC address."""
        errors: dict[str, str] = {}

        if user_input is not None:
            address = dr.format_mac(user_input[CONF_MAC])
            if not MAC_RE.fullmatch(address):
                errors[CONF_MAC] = "invalid_mac"
            else:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                if async_ble_device_from_address(
                    self.hass, address.upper(), connectable=True
                ):
                    return self._create_entry(user_input[CONF_NAME], address)
                errors["base"] = "device_not_found"

        current = self._async_current_ids()
        options = [
            selector.SelectOptionDict(
                value=dr.format_mac(info.address),
                label=f"{info.name} ({dr.format_mac(info.address)})",
            )
            for info in async_discovered_service_info(self.hass, connectable=True)
            if SERVICE_UUID in info.service_uuids
            and dr.format_mac(info.address) not in current
        ]

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
                vol.Required(CONF_MAC): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=options,
                        custom_value=True,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Import a light from a legacy (version 2) multi-device entry."""
        address = dr.format_mac(import_data[CONF_MAC])
        await self.async_set_unique_id(address)
        self._abort_if_unique_id_configured()
        return self._create_entry(
            import_data[CONF_NAME],
            address,
            {
                CONF_SCAN_INTERVAL: import_data.get(
                    CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                ),
                CONF_SCAN_INTERVAL_FAST: import_data.get(
                    CONF_SCAN_INTERVAL_FAST, DEFAULT_SCAN_INTERVAL_FAST
                ),
            },
        )


class ILinkLightOptionsFlow(OptionsFlowWithReload):
    """Polling options for one light (reloads the entry when saved)."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
