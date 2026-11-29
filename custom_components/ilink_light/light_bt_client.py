import asyncio
import time
from collections.abc import Awaitable, Callable

from bleak import BleakClient, BleakGATTCharacteristic
from bleak.backends.device import BLEDevice
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.helpers.event import async_call_later

from .commands import (
    CHARACTERISTIC_REQUEST_STATUS,
    CHARACTERISTIC_SEND_CMD,
    Commands,
    Response,
    ResponseStatus,
)
from .const import LOGGER


# Keep the BLE connection open for a while after the last command. Connecting
# takes seconds, a write on an open connection takes milliseconds, so keeping the
# link warm is what makes the light feel responsive. The light only accepts one
# connection at a time, so it is released again after this idle period (e.g. so the
# phone app can connect).
IDLE_DISCONNECT_SECONDS = 30
WRITE_TIMEOUT_SECONDS = 1
# The first write on a fresh connection is the one most likely to get lost, so it
# is confirmed (longer timeout) and sent again once if the light does not answer.
FIRST_WRITE_TIMEOUT_SECONDS = 3


class LightBtClient:
    """BLE client for one iLink light with a lazily opened, idle-closed connection."""

    def __init__(
        self,
        hass,
        address: str,
        callback: Callable[[ResponseStatus], Awaitable[None]] | None = None,
    ) -> None:
        self._hass = hass
        self._address = address
        self._callback = callback
        self._bt_client: BleakClient | None = None
        self._ble_device: BLEDevice | None = None
        self._status: ResponseStatus | None = None
        self._lock = asyncio.Lock()
        self._idle_unsub = None
        self._write_without_response = False
        self._fresh = False  # True until the first write on a new connection
        self.service_info: BluetoothServiceInfoBleak | None = None
        self.device_manifacturer: str | None = None
        self.device_version: str | None = None

    @property
    def busy(self) -> bool:
        """True while a connection attempt or a write is in progress."""
        return self._lock.locked()

    @property
    def status(self) -> ResponseStatus | None:
        return self._status

    def is_connected(self) -> bool:
        return self._bt_client is not None and self._bt_client.is_connected

    # -- connection management -------------------------------------------------

    def _on_disconnected(self, _client: BleakClient) -> None:
        LOGGER.debug("Disconnected from %s", self._address)
        self._bt_client = None
        self._cancel_idle()

    def _cancel_idle(self) -> None:
        if self._idle_unsub is not None:
            self._idle_unsub()
            self._idle_unsub = None

    def _reset_idle(self) -> None:
        self._cancel_idle()
        self._idle_unsub = async_call_later(
            self._hass, IDLE_DISCONNECT_SECONDS, self._async_idle_disconnect
        )

    async def _async_idle_disconnect(self, _now) -> None:
        self._idle_unsub = None
        if self._lock.locked():
            self._reset_idle()
            return
        LOGGER.debug("Idle, closing connection to %s", self._address)
        await self.disconnect()

    async def _ensure_connected(self, retries: int = 3) -> bool:
        """Open the connection if needed. Must be called with the lock held."""
        if self.is_connected():
            return True

        started = time.monotonic()
        ble_device = bluetooth.async_ble_device_from_address(
            self._hass, self._address.upper(), connectable=True
        )
        if ble_device:
            self._ble_device = ble_device
        if not self._ble_device:
            LOGGER.info("Light %s is not visible to Home Assistant", self._address)
            return False

        client: BleakClient | None = None
        try:
            client = await establish_connection(
                BleakClientWithServiceCache,
                self._ble_device,
                self._ble_device.name or self._address,
                disconnected_callback=self._on_disconnected,
                max_attempts=retries,
                # look the device up again on every attempt so a retry can use a
                # better adapter / Bluetooth proxy than the one that just failed
                ble_device_callback=self._latest_ble_device,
            )
            await client.start_notify(
                CHARACTERISTIC_REQUEST_STATUS, self._notification_handler
            )
        except Exception as err:
            LOGGER.info("Not able to connect to %s! %s", self._address, err)
            if client is not None:
                try:
                    await client.disconnect()
                except Exception:  # noqa: BLE001
                    pass
            return False

        self._bt_client = client
        self._write_without_response = self._supports_write_without_response(client)
        self._fresh = True
        self._read_advertisement_info()
        LOGGER.debug(
            "Connected to %s in %.2fs", self._address, time.monotonic() - started
        )
        return True

    def _latest_ble_device(self) -> BLEDevice:
        device = bluetooth.async_ble_device_from_address(
            self._hass, self._address.upper(), connectable=True
        )
        if device:
            self._ble_device = device
        return self._ble_device

    @staticmethod
    def _supports_write_without_response(client: BleakClient) -> bool:
        try:
            char = client.services.get_characteristic(CHARACTERISTIC_SEND_CMD)
            return "write-without-response" in char.properties
        except Exception:  # noqa: BLE001
            return False

    async def connect(self, retries: int = 3) -> bool:
        """Open the connection (used e.g. to warm it up before commands)."""
        async with self._lock:
            ok = await self._ensure_connected(retries)
            if ok:
                self._reset_idle()
            return ok

    async def disconnect(self, force: bool = False) -> None:
        """Close the connection."""
        self._cancel_idle()
        client, self._bt_client = self._bt_client, None
        if client is not None:
            try:
                LOGGER.debug("disconnecting %s", self._address)
                await client.disconnect()
            except Exception as err:  # noqa: BLE001
                LOGGER.warning("Error disconnecting %s! %s", self._address, err)

    def _read_advertisement_info(self) -> None:
        self.service_info = bluetooth.async_last_service_info(
            self._hass, self._address, connectable=True
        )
        if self.service_info and self.service_info.manufacturer_data:
            md = self.service_info.manufacturer_data
            if value := md.get(5101, None):
                self.device_version = f"{value[0]}.{value[1]}.{value[2]}.{value[3]}"
            if value := md.get(1494, None):
                self.device_manifacturer = value.decode("ascii") or None

    # -- notifications and commands ------------------------------------------

    async def _notification_handler(
        self, characteristic: BleakGATTCharacteristic, data: bytearray
    ) -> None:
        LOGGER.debug(
            "notification from %s: %s - %s",
            self._address,
            characteristic.description,
            data.hex(),
        )
        if Response.is_status(data):
            status = Response.parse_status(data)
            LOGGER.debug("status received %s: %s", self._address, vars(status))
            self._status = status
            if self._callback:
                await self._callback(status)

    async def _send_command(self, command: str) -> None:
        """Send a command, opening the connection first if necessary.

        Commands set absolute values, so sending one twice is harmless. That is
        used to recover the first command after (re)connecting, which is the one
        that tends to get lost.
        """
        async with self._lock:
            for attempt in (1, 2):
                if not await self._ensure_connected():
                    raise ConnectionError(f"Not able to connect to {self._address}")
                # A warm connection can take the command without waiting for the
                # light's (slow) acknowledgement, which would block the next write.
                fresh = self._fresh
                self._fresh = False
                confirm = fresh or not self._write_without_response
                timeout = FIRST_WRITE_TIMEOUT_SECONDS if fresh else WRITE_TIMEOUT_SECONDS
                started = time.monotonic()
                try:
                    async with asyncio.timeout(timeout):
                        await self._bt_client.write_gatt_char(
                            CHARACTERISTIC_SEND_CMD,
                            bytes.fromhex(command),
                            response=confirm,
                        )
                except TimeoutError:
                    if fresh and attempt == 1:
                        LOGGER.debug(
                            "no answer to first write to %s, sending again", self._address
                        )
                        continue
                    # The light executes the command immediately but its write
                    # acknowledgement can take seconds; there is nothing to wait for.
                    LOGGER.debug("write ack timed out for %s", self._address)
                except Exception as err:
                    # Connection is likely stale: drop it and try once more on a new one
                    await self.disconnect()
                    if attempt == 2:
                        raise
                    LOGGER.debug(
                        "write to %s failed (%s), reconnecting", self._address, err
                    )
                    continue
                LOGGER.debug(
                    "sent %s to %s in %.3fs",
                    command,
                    self._address,
                    time.monotonic() - started,
                )
                self._reset_idle()
                return

    async def request_status_update(self) -> None:
        LOGGER.debug("request_status_update %s", self._address)
        await self._send_command(Commands.status())

    async def set_brightness(self, value: int) -> None:
        if value < 0 or value > 0xFF:
            raise ValueError("Brightness must be between 0 and 255")

        LOGGER.debug("set_brightness: %s", value)
        await self._send_command(Commands.brightness(value))

    async def set_white_temp(self, value: int) -> None:
        if value < 1 or value > 5:
            raise ValueError("White temperature must be between 1 and 5")

        LOGGER.debug("set_white_temp: %s", value)
        await self._send_command(Commands.white_temp(value))

    async def set_rgb(self, r: int, g: int, b: int) -> None:
        if r < 0 or r > 0xFF or g < 0 or g > 0xFF or b < 0 or b > 0xFF:
            raise ValueError("RGB values must be between 0 and 255")

        LOGGER.debug("set_rgb: %s %s %s", r, g, b)
        await self._send_command(Commands.rgb(r, g, b))

    async def set_scene(self, value: int) -> None:
        if value < 1 or value > 93:
            raise ValueError("Scene must be between 1 and 93")

        LOGGER.debug("set_scene: %s", value)
        await self._send_command(Commands.scene(value))

    async def turn_on(self) -> None:
        LOGGER.debug("turn_on")
        await self._send_command(Commands.on())

    async def turn_off(self) -> None:
        LOGGER.debug("turn_off")
        await self._send_command(Commands.off())
