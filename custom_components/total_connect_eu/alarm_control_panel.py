"""Entité alarm_control_panel pour la centrale Resideo / Honeywell (Total Connect 2.0E)."""
from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.components.alarm_control_panel import (
    AlarmControlPanelEntity,
    AlarmControlPanelEntityFeature,
    AlarmControlPanelState,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import TC20EError
from .const import (
    DOMAIN,
    SETTLE_DELAY,
    STATUS_ARMED_PARTIAL,
    STATUS_ARMED_TOTAL,
    STATUS_DISARMED,
)
from .coordinator import TC20ECoordinator

_STATE_MAP = {
    STATUS_DISARMED: AlarmControlPanelState.DISARMED,
    STATUS_ARMED_TOTAL: AlarmControlPanelState.ARMED_AWAY,
    STATUS_ARMED_PARTIAL: AlarmControlPanelState.ARMED_HOME,
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    del hass
    async_add_entities([TC20EAlarm(entry.runtime_data, entry)])


class TC20EAlarm(CoordinatorEntity[TC20ECoordinator], AlarmControlPanelEntity):
    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = (
        AlarmControlPanelEntityFeature.ARM_AWAY | AlarmControlPanelEntityFeature.ARM_HOME
    )
    _attr_code_arm_required = False

    def __init__(self, coordinator: TC20ECoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_alarm"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer="Resideo / Honeywell",
            name="Centrale Total Connect 2.0E",
        )

    @property
    def alarm_state(self) -> AlarmControlPanelState | None:
        return _STATE_MAP.get(self.coordinator.data.status)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"portal_status_code": self.coordinator.data.status}

    async def _run(self, coro) -> None:
        try:
            await coro
        except TC20EError as err:
            raise HomeAssistantError(str(err)) from err
        # Laisse le temps à la centrale d'exécuter l'ordre avant de relire son état
        await asyncio.sleep(SETTLE_DELAY)
        await self.coordinator.async_refresh()

    async def async_alarm_disarm(self, code: str | None = None) -> None:
        del code
        await self._run(self.coordinator.client.async_disarm())

    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        del code
        await self._run(self.coordinator.client.async_arm_total())

    async def async_alarm_arm_home(self, code: str | None = None) -> None:
        del code
        await self._run(self.coordinator.client.async_arm_partial())
