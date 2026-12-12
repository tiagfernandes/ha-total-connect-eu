"""Client HTTP pour le portail Total Connect 2.0E (tc20e.total-connect.eu).

API non officielle, reconstituée à partir des appels du navigateur.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
from typing import Any

import aiohttp
from yarl import URL

from .const import (
    API_PATH,
    AUTH_RETRY_ATTEMPTS,
    AUTH_RETRY_INTERVAL,
    BASE_URL,
    COMMAND_POLL_INTERVAL,
    COMMAND_STATUS_COMPLETED,
    COMMAND_STATUS_DISCONNECTED,
    COMMAND_STATUS_IN_PROGRESS,
    COMMAND_STATUS_PROCESSING,
    COMMAND_STATUS_TOO_LONG,
    COMMAND_STATUS_WAITING,
    COMMAND_STATUS_WAITING_FOR_IMAGE,
    COMMAND_TIMEOUT,
    LOG_LINES,
    LOGIN_EXTRA,
    LOGIN_LANG_INDEX,
    PANEL_PATH,
    REQUEST_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)
_HOME_SESSION_ID = re.compile(r"\bhomeSessionId\s*=\s*['\"]([^'\"]+)['\"]")


class TC20EError(Exception):
    """Erreur générique de communication avec le portail."""


class TC20EAuthError(TC20EError):
    """Identifiants refusés ou session impossible à rétablir."""


def _now_ms() -> int:
    return int(time.time() * 1000)


class TC20EClient:
    """Client avec session persistante (cookie JSESSIONID) et reconnexion auto."""

    def __init__(
        self, session: aiohttp.ClientSession, username: str, password: str
    ) -> None:
        self._session = session
        self._username = username
        self._password = password
        self._lock = asyncio.Lock()
        self._logged_in = False
        self._session_token: str | None = None
        self._portal_session_started = False

    def _set_browser_cookies(self, *, logged_out: bool) -> None:
        self._session.cookie_jar.update_cookies(
            {
                "dw_c_contextpath": "",
                "dw_c_defaultLocale": "fr",
                "dw_c_defaultLocaleIndex": "2",
                "showcookiesBanner": "true",
                "domo-username": base64.b64encode(self._username.encode()).decode(),
                "binstallationscreen": "false",
                "clickedLogoutBtn": "true" if logged_out else "false",
                "dw_c_clientName": "",
            },
            response_url=URL(BASE_URL),
        )

    @staticmethod
    def _headers() -> dict[str, str]:
        return {
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "fr-FR",
            "X-Requested-With": "XMLHttpRequest",
        }

    async def async_login(self) -> None:
        """Authentifie le compte et récupère le jeton initialisé par /go/home."""
        if self._portal_session_started:
            await self.async_logout()
        self._logged_in = False
        self._session_token = None
        raw = f"{self._username}:{self._password}:{LOGIN_LANG_INDEX}:{LOGIN_EXTRA}"
        headers = {
            **self._headers(),
            "Accept-Language": "fr-FR",
            "Referer": f"{BASE_URL}/",
            "Authorization": "Basic " + base64.b64encode(raw.encode()).decode(),
            "x-remember-me": "true",
            "x-captcha": "",
        }
        try:
            async with self._session.get(
                BASE_URL,
                headers={
                    **self._headers(),
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "fr-FR",
                },
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as resp:
                if resp.status >= 400:
                    raise TC20EError(f"HTTP {resp.status} sur /")
                await resp.read()
                self._portal_session_started = True

            self._set_browser_cookies(logged_out=True)
            async with self._session.get(
                f"{BASE_URL}/applicationservice/domoweb/i18n/fr/prefixes/login",
                headers={**self._headers(), "Referer": f"{BASE_URL}/"},
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as resp:
                if resp.status >= 400:
                    raise TC20EError(
                        f"HTTP {resp.status} sur /applicationservice/domoweb/i18n/fr/prefixes/login"
                    )
                await resp.read()

            async with self._session.get(
                f"{BASE_URL}/validate",
                headers=headers,
                params={"_": _now_ms()},
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as resp:
                if resp.status in (401, 403, 406):
                    raise TC20EAuthError("Identifiants refusés par le portail")
                if resp.status >= 400:
                    raise TC20EError(f"HTTP {resp.status} sur /validate")
                await resp.read()

            self._set_browser_cookies(logged_out=False)
            async with self._session.get(
                f"{BASE_URL}/go/home",
                headers={
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "fr-FR",
                    "Referer": f"{BASE_URL}/",
                    "Cache-Control": "no-cache",
                    "Pragma": "no-cache",
                },
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as resp:
                if resp.status >= 400:
                    raise TC20EError(f"HTTP {resp.status} sur /go/home")
                page = await resp.text()
                match = _HOME_SESSION_ID.search(page)
                if match is None:
                    _LOGGER.debug(
                        "/go/home sans homeSessionId (HTTP %s, chemin final %s, "
                        "Content-Type %s, taille %s octets)",
                        resp.status,
                        resp.url.path,
                        resp.headers.get("Content-Type", "absent"),
                        len(page.encode()),
                    )
                    raise TC20EAuthError("Jeton de session absent de /go/home")
                self._session_token = match.group(1)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise TC20EError(f"Connexion au portail impossible : {err}") from err
        self._logged_in = True
        _LOGGER.debug("Connexion au portail Total Connect 2.0E réussie")

    async def async_logout(self) -> None:
        """Ferme explicitement la session du portail, si elle a été initialisée."""
        if not self._portal_session_started:
            return
        try:
            async with self._session.get(
                f"{BASE_URL}/logout",
                headers={
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "fr-FR",
                    "Referer": f"{BASE_URL}/go/home",
                    "Cache-Control": "no-cache",
                    "Pragma": "no-cache",
                },
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as resp:
                await resp.read()
                if resp.status >= 400:
                    raise TC20EError(f"HTTP {resp.status} sur /logout")
                redirect_statuses = tuple(item.status for item in resp.history)
                _LOGGER.debug(
                    "Déconnexion Total Connect terminée (HTTP %s, chemin final %s, redirections %s)",
                    resp.status,
                    resp.url.path,
                    redirect_statuses,
                )
                self._portal_session_started = False
        except (aiohttp.ClientError, TimeoutError) as err:
            raise TC20EError(f"Déconnexion du portail impossible : {err}") from err
        finally:
            self._logged_in = False
            self._session_token = None

    async def async_keep_alive(self) -> None:
        """Maintient la session active avec l'appel utilisé par le portail web."""
        data = await self._request(
            "POST",
            "/applicationservice/domoweb/security/keepAlive",
            expect="code",
        )
        if data.get("code") != 1:
            raise TC20EError("Le portail a refusé le keepAlive")

    async def _request(
        self,
        method: str,
        path: str,
        *,
        expect: str | None,
        params: dict[str, Any] | None = None,
        json_data: Any = None,
    ) -> dict[str, Any]:
        """Requête avec reconnexion si la session a expiré.

        `expect` est une clé qui doit figurer dans la réponse JSON ; son absence
        n'est pas considérée comme une session expirée : certaines réponses
        d'acceptation n'incluent pas les données attendues.
        """
        url = f"{BASE_URL}{path}"
        async with self._lock:
            for auth_attempt in range(AUTH_RETRY_ATTEMPTS):
                try:
                    for _ in (1, 2):
                        if not self._logged_in:
                            await self.async_login()
                        if self._session_token is None:
                            self._logged_in = False
                            raise TC20EAuthError("Jeton de session absent")
                        try:
                            payload = (
                                json.dumps(json_data, separators=(",", ":"))
                                if json_data is not None
                                else None
                            )
                            async with self._session.request(
                                method,
                                url,
                                params=params,
                                data=payload,
                                headers={
                                    **self._headers(),
                                    "Content-Type": "application/json; charset=UTF-8",
                                    "Origin": BASE_URL,
                                    "Referer": f"{BASE_URL}/go/home",
                                    "Cache-Control": "no-cache",
                                    "Pragma": "no-cache",
                                    "x-session-token": self._session_token,
                                },
                                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
                            ) as resp:
                                if resp.status in (401, 403, 406):
                                    _LOGGER.debug(
                                        "HTTP %s sur %s ; reconnexion nécessaire",
                                        resp.status,
                                        path,
                                    )
                                    self._logged_in = False
                                    continue
                                if resp.status >= 400:
                                    cookie_names = tuple(
                                        self._session.cookie_jar.filter_cookies(url)
                                    )
                                    _LOGGER.debug(
                                        "HTTP %s sur %s (Content-Type %s, cookies %s)",
                                        resp.status,
                                        path,
                                        resp.headers.get("Content-Type", "absent"),
                                        cookie_names,
                                    )
                                    raise TC20EError(f"HTTP {resp.status} sur {path}")
                                data = await resp.json(content_type=None)
                        except ValueError:
                            raise TC20EError(
                                f"Réponse non JSON reçue sur {path}"
                            ) from None
                        except (aiohttp.ClientError, TimeoutError) as err:
                            raise TC20EError(
                                f"Erreur réseau sur {path} : {err}"
                            ) from err

                        if not isinstance(data, dict) or (
                            expect is not None and expect not in data
                        ):
                            keys = (
                                tuple(data)
                                if isinstance(data, dict)
                                else type(data).__name__
                            )
                            _LOGGER.debug(
                                "Réponse inattendue sur %s (HTTP %s, Content-Type %s, contenu %s)",
                                path,
                                resp.status,
                                resp.headers.get("Content-Type", "absent"),
                                keys,
                            )
                            raise TC20EError(
                                f"Réponse inattendue sur {path} (clés {keys})"
                            )
                        return data
                    raise TC20EAuthError(
                        "Session refusée par le portail, même après reconnexion"
                    )
                except TC20EAuthError:
                    if auth_attempt + 1 == AUTH_RETRY_ATTEMPTS:
                        raise
                    _LOGGER.warning(
                        "Authentification Total Connect refusée ; nouvel essai dans %s secondes (%s/%s)",
                        int(AUTH_RETRY_INTERVAL.total_seconds()),
                        auth_attempt + 1,
                        AUTH_RETRY_ATTEMPTS,
                    )
                    await asyncio.sleep(AUTH_RETRY_INTERVAL.total_seconds())
        raise TC20EAuthError("Session refusée après plusieurs tentatives")

    async def _command(
        self, name: str, key: str = "", value: str = ""
    ) -> dict[str, Any]:
        data = await self._request(
            "PUT",
            f"{API_PATH}/{name}",
            expect=None,
            params={"isBusy": "true", "checkCompletion": "true"},
            json_data={"key": key, "value": value},
        )
        if "errorCode" in data:
            return data
        if data.get("status") != "success":
            raise TC20EError(f"Commande {name} refusée (clés {tuple(data)})")
        command_id = data.get("id")
        if isinstance(command_id, bool) or not isinstance(command_id, (int, str)):
            raise TC20EError(f"Identifiant de commande {name} invalide")
        try:
            numeric_command_id = int(command_id)
        except ValueError as err:
            raise TC20EError(f"Identifiant de commande {name} invalide") from err
        if numeric_command_id < 1:
            raise TC20EError(f"Identifiant de commande {name} invalide")
        _LOGGER.debug("Commande %s acceptée; démarrage du suivi", name)
        return await self._poll_command(name, numeric_command_id)

    async def _poll_command(self, name: str, command_id: int) -> dict[str, Any]:
        """Interroge l'état de la commande acceptée jusqu'à son achèvement."""
        started = time.monotonic()
        deadline = started + COMMAND_TIMEOUT
        last_status_code: int | None = None
        poll_count = 0
        pending_states = {
            COMMAND_STATUS_WAITING,
            COMMAND_STATUS_PROCESSING,
            COMMAND_STATUS_IN_PROGRESS,
            COMMAND_STATUS_WAITING_FOR_IMAGE,
        }
        while time.monotonic() < deadline:
            data = await self._request(
                "GET",
                f"{API_PATH}/{name}/{command_id}/status",
                expect="statusCode",
            )
            try:
                status_code = int(data["statusCode"])
            except (TypeError, ValueError) as err:
                raise TC20EError(f"Réponse de suivi invalide pour {name}") from err
            poll_count += 1
            if status_code != last_status_code or poll_count % 20 == 0:
                _LOGGER.debug(
                    "Suivi de %s: statusCode=%s, interrogation %s après %.1f s",
                    name,
                    status_code,
                    poll_count,
                    time.monotonic() - started,
                )
                last_status_code = status_code
            if status_code == COMMAND_STATUS_COMPLETED:
                if "errorCode" not in data:
                    raise TC20EError(f"Commande {name} terminée sans code de résultat")
                _LOGGER.debug(
                    "Commande %s terminée après %.1f s",
                    name,
                    time.monotonic() - started,
                )
                return data
            if status_code == COMMAND_STATUS_DISCONNECTED:
                raise TC20EError(f"Centrale déconnectée pendant la commande {name}")
            if status_code == COMMAND_STATUS_TOO_LONG:
                raise TC20EError(f"La commande {name} a dépassé le délai du portail")
            if status_code not in pending_states:
                raise TC20EError(
                    f"Code de suivi inconnu pour {name} (statusCode={status_code})"
                )
            await asyncio.sleep(COMMAND_POLL_INTERVAL)
        raise TC20EError(f"Délai dépassé en attendant la commande {name}")

    async def _order(self, name: str, key: str = "", value: str = "") -> None:
        data = await self._command(name, key, value)
        if data.get("errorCode") != 0:
            raise TC20EError(
                f"Commande {name} refusée (errorCode={data.get('errorCode')})"
            )

    # --- État et commandes -------------------------------------------------

    async def async_get_status(self) -> int:
        """Retourne l'errorCode du statut : 100 désarmé, 101 armé total, 102 partiel."""
        data = await self._command("status")
        return int(data["errorCode"])

    async def async_arm_total(self) -> None:
        await self._order("arm")

    async def async_arm_partial(self) -> None:
        await self._order("partialarm")

    async def async_disarm(self) -> None:
        # Aucun code n'était exigé par le portail lors des captures
        await self._order("disarm", "disarmCode", "")

    # --- Températures ------------------------------------------------------

    async def async_get_temperatures(self) -> list[dict[str, Any]]:
        """Retourne [{label, serial, temperature(float|None)}, ...]."""
        data = await self._request(
            "PUT", f"{PANEL_PATH}/temperature", expect="device-temperatures"
        )
        result: list[dict[str, Any]] = []
        for item in data.get("device-temperatures", []):
            try:
                value: float | None = float(item.get("temperature"))
            except (TypeError, ValueError):
                value = None
            result.append(
                {
                    "label": str(item.get("label", "")).replace("_", " "),
                    "serial": str(item.get("serial", "")),
                    "temperature": value,
                }
            )
        return result

    # --- Journal -----------------------------------------------------------

    async def async_get_last_event(self) -> dict[str, Any] | None:
        """Dernier événement du journal, hors connexions/déconnexions du portail.

        Les entrées ne sont pas ordonnées par logId : on trie par logTime.
        """
        data = await self._request(
            "GET",
            f"{PANEL_PATH}/logs",
            expect="logDataList",
            params={"startIndex": 0, "lines": LOG_LINES, "_": _now_ms()},
        )
        events = [
            e
            for e in data.get("logDataList", [])
            if not str(e.get("iconName", "")).startswith("event_logout_")
        ]
        if not events:
            return None
        last = max(events, key=lambda e: str(e.get("logTime", "")))
        return {
            "message": str(last.get("logMessage", "")).strip(),
            "time": str(last.get("logTime", "")),
        }
