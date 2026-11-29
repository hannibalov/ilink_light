"""Base entity class for the iLink Light integration."""
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import LightCoordinator


class iLinkLightBaseEntity(CoordinatorEntity[LightCoordinator]):
    """iLink Light base entity class."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: LightCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = coordinator.address
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.address)},
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
            name=coordinator.device_name,
        )
