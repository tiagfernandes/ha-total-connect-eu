"""Entité alarm_control_panel pour la centrale Resideo / Honeywell (Total Connect 2.0E)."""
from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.components.alarm_control_panel import (
    AlarmControlPanelEntity,
    AlarmControlPanelEntityFeature,
    AlarmControlPanelState,
    CodeFormat,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import TC20EError
from .const import (
    CONF_ALARM_CODE,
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
        self._code: str = entry.data.get(CONF_ALARM_CODE) or ""
        self._attr_unique_id = f"{entry.entry_id}_alarm"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer="Resideo / Honeywell",
            name="Centrale Total Connect 2.0E",
        )

    @property
    def code_format(self) -> CodeFormat | None:
        if not self._code:
            return None
        return CodeFormat.NUMBER if self._code.isdigit() else CodeFormat.TEXT

    @property
    def alarm_state(self) -> AlarmControlPanelState | None:
        return _STATE_MAP.get(self.coordinator.data.status)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"portal_status_code": self.coordinator.data.status}

    def _check_code(self, code: str | None) -> None:
        # Le portail n'exige aucun code : c'est Home Assistant qui protège le désarmement.
        if self._code and code != self._code:
            raise ServiceValidationError("Code invalide")

    async def _run(self, coro) -> None:
        try:
            await coro
        except TC20EError as err:
            raise HomeAssistantError(str(err)) from err
        # Laisse le temps à la centrale d'exécuter l'ordre avant de relire son état
        await asyncio.sleep(SETTLE_DELAY)
        await self.coordinator.async_refresh()

    async def async_alarm_disarm(self, code: str | None = None) -> None:
        self._check_code(code)
        await self._run(self.coordinator.client.async_disarm())

    async def async_alarm_arm_away(self, code: str | None = None) -> None:
        await self._run(self.coordinator.client.async_arm_total())

    async def async_alarm_arm_home(self, code: str | None = None) -> None:
        await self._run(self.coordinator.client.async_arm_partial())
