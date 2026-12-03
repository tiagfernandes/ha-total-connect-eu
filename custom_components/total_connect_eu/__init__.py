"""Intégration Total Connect 2.0E (Resideo / Honeywell, Europe) - non officielle."""

from __future__ import annotations

import logging
from datetime import datetime

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_PASSWORD,
    CONF_USERNAME,
    EVENT_HOMEASSISTANT_STOP,
    Platform,
)
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.event import async_track_time_interval

from .api import TC20EAuthError, TC20EClient, TC20EError
from .const import KEEPALIVE_INTERVAL
from .coordinator import TC20ECoordinator

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.ALARM_CONTROL_PANEL, Platform.SENSOR]

type TC20EConfigEntry = ConfigEntry[TC20ECoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: TC20EConfigEntry) -> bool:
    # Session dédiée : elle porte son propre cookie JSESSIONID
    session = async_create_clientsession(hass)
    client = TC20EClient(session, entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
    coordinator = TC20ECoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    async def async_keep_alive(_: datetime) -> None:
        try:
            await client.async_keep_alive()
        except TC20EAuthError as err:
            _LOGGER.warning("Session Total Connect refusée pendant keepAlive : %s", err)
        except TC20EError as err:
            _LOGGER.warning("KeepAlive Total Connect impossible : %s", err)

    cancel_keep_alive = async_track_time_interval(
        hass, async_keep_alive, KEEPALIVE_INTERVAL
    )
    entry.async_on_unload(cancel_keep_alive)

    async def async_logout_on_stop(_: Event) -> None:
        try:
            await client.async_logout()
        except TC20EError as err:
            _LOGGER.warning("Déconnexion Total Connect impossible : %s", err)

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, async_logout_on_stop)
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TC20EConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        try:
            await entry.runtime_data.client.async_logout()
        except TC20EError as err:
            _LOGGER.warning("Déconnexion Total Connect impossible : %s", err)
    return unloaded


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Supprime le code de désarmement stocké par les anciennes versions."""
    if entry.version != 1:
        _LOGGER.error("Version de configuration non prise en charge : %s", entry.version)
        return False

    hass.config_entries.async_update_entry(
        entry,
        data={key: value for key, value in entry.data.items() if key != "alarm_code"},
        version=2,
    )
    return True
