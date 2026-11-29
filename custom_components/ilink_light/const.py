"""Constants for the iLink Light integration."""
import logging

from homeassistant.const import Platform

DOMAIN: str = "ilink_light"
PLATFORMS = [Platform.LIGHT]

# Config entry data (kept as "mac"/"name" for compatibility with older versions)
CONF_NAME: str = "name"
CONF_MAC: str = "mac"

# Options
CONF_SCAN_INTERVAL: str = "scan_interval"
CONF_SCAN_INTERVAL_FAST: str = "scan_interval_fast"
CONF_KEEP_ALIVE: str = "keep_alive"

DEFAULT_NAME: str = "iLink Light"
DEFAULT_SCAN_INTERVAL: int = 300  # Seconds
DEFAULT_SCAN_INTERVAL_FAST: int = 5  # Seconds
DEFAULT_KEEP_ALIVE: bool = True

LOGGER = logging.getLogger(__package__)
