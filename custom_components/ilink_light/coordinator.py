from __future__ import annotations

import asyncio
import datetime as dt
import zlib
from enum import StrEnum
from typing import TYPE_CHECKING

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_RGB_COLOR,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .commands import ColorTempLevelUtil, ResponseStatus
from .const import (
    CONF_KEEP_ALIVE,
    CONF_MAC,
    CONF_NAME,
    CONF_SCAN_INTERVAL,
    CONF_SCAN_INTERVAL_FAST,
    DEFAULT_KEEP_ALIVE,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL_FAST,
    DOMAIN,
    LOGGER,
)
from .light_bt_client import LightBtClient

if TYPE_CHECKING:
    from . import ILinkConfigEntry


class LightState(StrEnum):
    """color temp 1-5"""

    COLORTEMP = ATTR_COLOR_TEMP_KELVIN
    """rgb color rrggbb in hex"""
    RGB = ATTR_RGB_COLOR
    """dim of the light 0-100%"""
    BRIGHTNESS = ATTR_BRIGHTNESS
    """power true or false"""
    POWER = "power"


class LightCoordinator(DataUpdateCoordinator):
    _fast_poll_count = 0
    _normal_poll_interval = 60
    _fast_poll_interval = 10
    _initialized = False

    def __init__(self, hass: HomeAssistant, entry: ILinkConfigEntry) -> None:
        self.device_name = entry.data[CONF_NAME]
        self.address = entry.data[CONF_MAC]
        # Spread the polls of several lights so they do not all connect at once
        self._poll_jitter = zlib.crc32(self.address.encode()) % 20
        self._normal_poll_interval = int(
            entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )
        self._fast_poll_interval = int(
            entry.options.get(CONF_SCAN_INTERVAL_FAST, DEFAULT_SCAN_INTERVAL_FAST)
        )

        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name="iLink Light: " + self.device_name,
            # let's give at least 30 seconds for initial connect to device
            update_interval=dt.timedelta(seconds=30 + self._poll_jitter),
        )

        self._client = LightBtClient(
            hass,
            self.address,
            self._client_status_updated,
            keep_alive=entry.options.get(CONF_KEEP_ALIVE, DEFAULT_KEEP_ALIVE),
        )
        # Commands (which can be several writes) must not interleave
        self._command_lock = asyncio.Lock()
        # Newest value per setting for commands still waiting for their turn
        self._pending: dict[LightState | str, list] = {}

        # Initialize state in case of new integration
        self.data = {}
        self.data[LightState.COLORTEMP] = 4000
        self.data[LightState.BRIGHTNESS] = 255
        self.data[LightState.POWER] = True
        self.data[LightState.RGB] = (0xFF, 0xFF, 0xFF)

    async def _client_status_updated(self, status: ResponseStatus) -> None:
        self.data[LightState.COLORTEMP] = ColorTempLevelUtil.level_to_color_temp(
            status.temp_level
        )
        self.data[LightState.BRIGHTNESS] = status.brightness
        self.data[LightState.POWER] = status.on
        self.data[LightState.RGB] = status.rgb

        self.async_set_updated_data(self.data)

    def _set_poll_mode(self, fast: bool):
        self._fast_poll_count = 0 if fast else -1
        interval = (
            self._fast_poll_interval
            if fast
            else self._normal_poll_interval + self._poll_jitter
        )
        self.update_interval = dt.timedelta(seconds=interval)
        self._schedule_refresh()

    def _update_poll(self):
        if self._fast_poll_count > -1:
            self._fast_poll_count += 1
            if self._fast_poll_count > 1:
                self._set_poll_mode(fast=False)

    async def _async_update_data(self):
        # skip the poll while a command is being sent
        if self._client.busy:
            self._set_poll_mode(fast=True)
            return self.data

        self._update_poll()

        try:
            # the answer arrives as a notification (see _client_status_updated)
            await self._client.request_status_update()
        except Exception as err:  # noqa: BLE001
            # the light may be off the grid; keep the last known state
            LOGGER.debug("Status poll of %s failed: %s", self.address, err)
        else:
            if not self._initialized:
                await self._initialize()

        return self.data

    async def _initialize(self):
        try:
            if self._client.service_info is not None:
                self._initialized = True
                reg = device_registry.async_get(self.hass)
                if device := reg.async_get_device_by_identifier(
                    (DOMAIN, self.address), self.config_entry.entry_id
                ):
                    reg.async_update_device(
                        device.id,
                        manufacturer=self._client.device_manifacturer,
                        hw_version=self._client.device_version,
                    )
        except Exception as e:
            LOGGER.warning("Failed to initialize %s: %s", self.address, str(e))

    @property
    def state(self) -> dict:
        return self.data

    async def async_update_state(self, key: LightState | str, value) -> bool:
        """Send one command to the light.

        The new value is shown right away. Commands are sent one at a time; when
        a command for the same setting is still waiting (e.g. a slider being
        dragged), it is replaced by the newest value instead of queueing a stale one.
        """
        if key == LightState.COLORTEMP:
            level = ColorTempLevelUtil.color_temp_to_level(int(value))
            value = ColorTempLevelUtil.level_to_color_temp(level)
        elif key not in (
            LightState.BRIGHTNESS,
            LightState.RGB,
            LightState.POWER,
            "scene",
        ):
            return False

        # The real status confirms (or corrects) it on the next poll
        self.state[key] = value
        self.async_set_updated_data(self.state)

        if waiting := self._pending.get(key):
            waiting[0] = value  # the command already waiting sends the newest value
            return True

        entry = [value]
        self._pending[key] = entry
        try:
            async with self._command_lock:
                # from here on new commands for this setting queue up behind us
                if self._pending.get(key) is entry:
                    del self._pending[key]
                await self._async_send(key, entry[0])
        finally:
            if self._pending.get(key) is entry:  # cancelled while waiting
                del self._pending[key]
            # poll soon: confirms the command, or restores the real state if it failed
            self._set_poll_mode(fast=True)
        return True

    async def _async_send(self, key: LightState | str, value) -> None:
        match key:
            case LightState.BRIGHTNESS:
                await self._client.set_brightness(int(value))
            case LightState.COLORTEMP:
                level = ColorTempLevelUtil.color_temp_to_level(int(value))
                await self._client.set_white_temp(level)
                await asyncio.sleep(0.03)
                await self._client.set_brightness(
                    int(self.state[LightState.BRIGHTNESS])
                )
            case LightState.RGB:
                await self._client.set_rgb(value[0], value[1], value[2])
                await asyncio.sleep(0.03)
                # set brightness again as it's lost when color is set
                await self._client.set_brightness(
                    int(self.state[LightState.BRIGHTNESS])
                )
            case LightState.POWER:
                if value:
                    await self._client.turn_on()
                else:
                    await self._client.turn_off()
            case "scene":
                await self._client.set_scene(int(value))
        LOGGER.debug("async_update_state: %s - %s", key, value)

    async def async_shutdown(self) -> None:
        await self._client.disconnect(force=True)
        await super().async_shutdown()
