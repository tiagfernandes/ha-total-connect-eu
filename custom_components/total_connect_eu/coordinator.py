"""Coordinateur de mise à jour : statut (souvent), journal (souvent), températures (rarement)."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import TC20EAuthError, TC20EClient, TC20EError
from .const import DOMAIN, SCAN_INTERVAL, TEMPERATURE_INTERVAL

_LOGGER = logging.getLogger(__name__)


@dataclass
class TC20EData:
    status: int
    last_event: dict[str, Any] | None = None
    temperatures: dict[str, dict[str, Any]] = field(default_factory=dict)


class TC20ECoordinator(DataUpdateCoordinator[TC20EData]):
    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: TC20EClient
    ) -> None:
        super().__init__(
            hass, _LOGGER, name=DOMAIN, update_interval=SCAN_INTERVAL, config_entry=entry
        )
        self.client = client
        self._temperatures: dict[str, dict[str, Any]] = {}
        self._last_temp_fetch: float | None = None

    async def _async_update_data(self) -> TC20EData:
        try:
            status = await self.client.async_get_status()
        except TC20EAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except TC20EError as err:
            raise UpdateFailed(str(err)) from err

        # Les éléments suivants sont facultatifs : leur échec ne rend pas l'alarme indisponible.
        last_event = None
        try:
            last_event = await self.client.async_get_last_event()
        except TC20EAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except TC20EError as err:
            _LOGGER.debug("Journal indisponible : %s", err)

        now = time.monotonic()
        if (
            self._last_temp_fetch is None
            or now - self._last_temp_fetch >= TEMPERATURE_INTERVAL
        ):
            try:
                for item in await self.client.async_get_temperatures():
                    if item["serial"]:
                        self._temperatures[item["serial"]] = item
                self._last_temp_fetch = now
            except TC20EAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except TC20EError as err:
                _LOGGER.debug("Températures indisponibles : %s", err)
                self._last_temp_fetch = now  # ne pas réessayer à chaque cycle

        return TC20EData(
            status=status,
            last_event=last_event,
            temperatures=dict(self._temperatures),
        )
