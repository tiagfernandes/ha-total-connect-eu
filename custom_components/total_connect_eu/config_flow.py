"""Configuration par l'interface (identifiants du portail + code de désarmement HA)."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import TC20EAuthError, TC20EClient, TC20EError
from .const import CONF_ALARM_CODE, DOMAIN

_LOGGER = logging.getLogger(__name__)
_PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class TC20EConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _check(self, username: str, password: str) -> str | None:
        client = TC20EClient(async_create_clientsession(self.hass), username, password)
        error: str | None = None
        try:
            await client.async_login()
        except TC20EAuthError as err:
            _LOGGER.warning("Authentification Total Connect refusée : %s", err)
            error = "invalid_auth"
        except TC20EError as err:
            _LOGGER.warning("Impossible de joindre Total Connect : %s", err)
            error = "cannot_connect"
        finally:
            try:
                await client.async_logout()
            except TC20EError as err:
                _LOGGER.warning("Déconnexion Total Connect impossible : %s", err)
                if error is None:
                    error = "cannot_connect"
        return error

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_USERNAME].strip().lower())
            self._abort_if_unique_id_configured()
            error = await self._check(
                user_input[CONF_USERNAME].strip(), user_input[CONF_PASSWORD]
            )
            if error is None:
                return self.async_create_entry(
                    title="Total Connect 2.0E", data=user_input
                )
            errors["base"] = error

        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): _PASSWORD,
                vol.Optional(CONF_ALARM_CODE, default=""): _PASSWORD,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            error = await self._check(
                entry.data[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if error is None:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): _PASSWORD}),
            errors=errors,
        )
