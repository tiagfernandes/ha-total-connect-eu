"""Capteurs : températures des détecteurs et dernier événement du journal."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import TC20ECoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    del hass
    coordinator: TC20ECoordinator = entry.runtime_data
    entities: list[SensorEntity] = [TC20ELastEventSensor(coordinator, entry)]
    # Les détecteurs découverts au démarrage uniquement (rechargez l'intégration pour en ajouter)
    for serial in coordinator.data.temperatures:
        entities.append(TC20ETemperatureSensor(coordinator, entry, serial))
    async_add_entities(entities)


class TC20ELastEventSensor(CoordinatorEntity[TC20ECoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "last_event"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: TC20ECoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_last_event"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    @property
    def native_value(self) -> str | None:
        event = self.coordinator.data.last_event
        return event["message"] if event else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        event = self.coordinator.data.last_event
        return {"event_time": event["time"]} if event else {}


class TC20ETemperatureSensor(CoordinatorEntity[TC20ECoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(
        self, coordinator: TC20ECoordinator, entry: ConfigEntry, serial: str
    ) -> None:
        super().__init__(coordinator)
        self._serial = serial
        label = coordinator.data.temperatures[serial]["label"] or serial
        self._attr_name = "Température"
        self._attr_unique_id = f"{entry.entry_id}_temp_{serial}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_{serial}")},
            name=f"Détecteur {label}",
            manufacturer="Resideo / Honeywell",
            via_device=(DOMAIN, entry.entry_id),
        )

    @property
    def native_value(self) -> float | None:
        item = self.coordinator.data.temperatures.get(self._serial)
        return item["temperature"] if item else None
