"""Safely diagnose the portal login and read-only alarm status request."""

from __future__ import annotations

import asyncio
import base64
import getpass
import json
import os
import re
import stat
import time
from pathlib import Path

import aiohttp
from yarl import URL

BASE_URL = "https://tc20e.total-connect.eu"
ROOT = Path(__file__).resolve().parents[1]
CREDENTIALS_FILE = ROOT / "config" / "portal_credentials.json"
COMMON_HEADERS = {
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Accept-Language": "fr-FR",
    "X-Requested-With": "XMLHttpRequest",
}
HOME_SESSION_ID = re.compile(r"\bhomeSessionId\s*=\s*['\"]([^'\"]+)['\"]")
ALARM_STATES = {
    100: "désarmée",
    101: "armée totale",
    102: "armée partielle",
}
COMMAND_POLL_INTERVAL = 0.5
COMMAND_TIMEOUT = 240
COMMAND_STATUS_NAMES = {
    0: "waiting",
    1: "processing",
    2: "completed",
    3: "disconnected",
    4: "processing_in_progress",
    5: "waiting_for_image",
    6: "too_long",
}


def cookie_names(session: aiohttp.ClientSession) -> str:
    names = sorted(session.cookie_jar.filter_cookies(URL(BASE_URL)))
    return ", ".join(names) if names else "(none)"


def set_browser_cookies(
    session: aiohttp.ClientSession, username: str, *, logged_out: bool
) -> None:
    session.cookie_jar.update_cookies(
        {
            "dw_c_contextpath": "",
            "dw_c_defaultLocale": "fr",
            "dw_c_defaultLocaleIndex": "2",
            "showcookiesBanner": "true",
            "domo-username": base64.b64encode(username.encode()).decode(),
            "binstallationscreen": "false",
            "clickedLogoutBtn": "true" if logged_out else "false",
            "dw_c_clientName": "",
        },
        response_url=URL(BASE_URL),
    )


def credentials() -> tuple[str, str]:
    try:
        with CREDENTIALS_FILE.open(encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        print("Aucun fichier d'identifiants local; saisie interactive requise.")
        username = input("Portal username: ").strip()
        password = getpass.getpass("Portal password (input hidden): ")
        if not username or not password:
            raise ValueError("Both portal username and password are required.")

        CREDENTIALS_FILE.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(
            CREDENTIALS_FILE,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump({"username": username, "password": password}, file)
        print("Identifiants enregistrés localement (valeurs masquées).")
        return username, password

    if not isinstance(data, dict):
        raise TypeError(f"{CREDENTIALS_FILE} must contain a JSON object.")
    username = data.get("username")
    password = data.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        raise TypeError(
            f"{CREDENTIALS_FILE} must contain string username and password fields."
        )

    print("Identifiants lus depuis le fichier local (valeurs masquées).")
    if os.name == "posix" and stat.S_IMODE(CREDENTIALS_FILE.stat().st_mode) & 0o077:
        os.chmod(CREDENTIALS_FILE, 0o600)
        print("Restricted credentials file permissions to 0600.")
    return username, password


def safe_validate_preview(body: bytes, username: str, password: str) -> str:
    preview = body.decode("iso-8859-1", errors="replace").strip()
    secrets = {
        username,
        password,
        base64.b64encode(username.encode()).decode(),
        base64.b64encode(f"{username}:{password}:2:0".encode()).decode(),
    }
    for secret in sorted((value for value in secrets if value), key=len, reverse=True):
        preview = preview.replace(secret, "[redacted]")
    preview = re.sub(r"\b[A-Za-z0-9+/=_-]{16,}\b", "[opaque]", preview)
    preview = re.sub(r"\b\d{5,}\b", "[number]", preview)
    return repr(preview[:120])


async def poll_command_status(
    session: aiohttp.ClientSession, command_id: int, session_token: str
) -> dict[str, object] | None:
    deadline = time.monotonic() + COMMAND_TIMEOUT
    attempt = 0
    while time.monotonic() < deadline:
        attempt += 1
        async with session.get(
            f"{BASE_URL}/applicationservice/domoweb/panel/commands/status/{command_id}/status",
            headers={
                **COMMON_HEADERS,
                "Content-Type": "application/json; charset=UTF-8",
                "Referer": f"{BASE_URL}/go/home",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
                "x-session-token": session_token,
            },
        ) as response:
            if response.status >= 400:
                print(f"  Suivi #{attempt}: HTTP {response.status}; arrêt du suivi.")
                await response.read()
                return None
            try:
                data = await response.json(content_type=None)
            except (ValueError, aiohttp.ContentTypeError):
                print(f"  Suivi #{attempt}: réponse non JSON; arrêt du suivi.")
                return None
            if not isinstance(data, dict):
                print(f"  Suivi #{attempt}: réponse de type inattendu.")
                return None
            raw_status_code = data.get("statusCode")
            try:
                status_code = int(raw_status_code)
            except (TypeError, ValueError):
                print(f"  Suivi #{attempt}: statusCode absent ou invalide.")
                return None

            state_name = COMMAND_STATUS_NAMES.get(status_code, "unknown")
            print(
                f"  Suivi #{attempt}: HTTP {response.status}; "
                f"statusCode={status_code} ({state_name})."
            )
            if status_code == 2:
                return data
            if status_code in (3, 6) or status_code not in (0, 1, 4, 5):
                return None
        await asyncio.sleep(COMMAND_POLL_INTERVAL)

    print("  Suivi expiré: délai maximal atteint.")
    return None


async def diagnose_portal(
    session: aiohttp.ClientSession, username: str, password: str
) -> None:
    print("[1/5] Initialisation du portail et du cookie de session...")
    async with session.get(
        BASE_URL,
        headers={
            **COMMON_HEADERS,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    ) as response:
        await response.read()
        print(
            f"  Réponse portail: HTTP {response.status}; "
            f"Content-Type={response.headers.get('Content-Type', 'absent')}; "
            f"cookies={cookie_names(session)}"
        )

    print("[2/5] Initialisation de la langue et des cookies du navigateur...")
    set_browser_cookies(session, username, logged_out=True)
    async with session.get(
        f"{BASE_URL}/applicationservice/domoweb/i18n/fr/prefixes/login",
        headers={**COMMON_HEADERS, "Referer": f"{BASE_URL}/"},
    ) as response:
        await response.read()
        print(
            f"  Préfixes de connexion: HTTP {response.status}; "
            f"Content-Type={response.headers.get('Content-Type', 'absent')}; "
            f"cookies={cookie_names(session)}"
        )

    print("[3/5] Authentification HTTP Basic (secret masqué)...")
    raw_credentials = f"{username}:{password}:2:0"
    login_headers = {
        **COMMON_HEADERS,
        "Accept": "*/*",
        "Referer": f"{BASE_URL}/",
        "Authorization": "Basic " + base64.b64encode(raw_credentials.encode()).decode(),
        "x-remember-me": "true",
        "x-captcha": "",
    }
    async with session.get(
        f"{BASE_URL}/validate",
        headers=login_headers,
        params={"_": int(time.time() * 1000)},
    ) as response:
        validate_body = await response.read()
        login_status = response.status
        validate_summary = f"body_bytes={len(validate_body)}"
        try:
            validate_data = json.loads(validate_body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            validate_summary += f"; sanitized_text={safe_validate_preview(validate_body, username, password)}"
        else:
            if isinstance(validate_data, dict):
                safe_fields = {
                    key: validate_data[key]
                    for key in ("errorCode", "code", "messageKey")
                    if isinstance(validate_data.get(key), (str, int, float, bool))
                }
                validate_summary += (
                    f"; JSON keys={tuple(validate_data)}; fields={safe_fields}"
                )
        print(
            f"  Validation: HTTP {login_status}; "
            f"Content-Type={response.headers.get('Content-Type', 'absent')}; "
            f"{validate_summary}; "
            f"cookies={cookie_names(session)}"
        )
    if login_status >= 400:
        print("  Échec: le portail a refusé la validation.")
        return

    print("[4/5] Chargement de /go/home et extraction du jeton (valeur masquée)...")
    set_browser_cookies(session, username, logged_out=False)
    async with session.get(
        f"{BASE_URL}/go/home",
        headers={
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "fr-FR",
            "Referer": f"{BASE_URL}/",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    ) as response:
        page = await response.text()
        match = HOME_SESSION_ID.search(page)
        session_token = match.group(1) if match else ""
        print(
            f"  Page d'accueil: HTTP {response.status}; path={response.url.path}; "
            f"Content-Type={response.headers.get('Content-Type', 'absent')}; "
            f"session_token_present={bool(session_token)}; "
            f"session_token_length={len(session_token)}; "
            f"cookies={cookie_names(session)}"
        )
    if response.status >= 400 or not session_token:
        print("  Échec: impossible d'obtenir le jeton de session.")
        return

    print("[5/5] Lecture de l'état de l'alarme (requête PUT status)...")
    status_headers = {
        **COMMON_HEADERS,
        "Content-Type": "application/json; charset=UTF-8",
        "Origin": BASE_URL,
        "Referer": f"{BASE_URL}/go/home",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "x-session-token": session_token,
    }
    status_payload = json.dumps({"key": "", "value": ""}, separators=(",", ":"))
    async with session.put(
        f"{BASE_URL}/applicationservice/domoweb/panel/commands/status",
        params={"isBusy": "true", "checkCompletion": "true"},
        data=status_payload,
        headers=status_headers,
    ) as response:
        print(
            f"  Réponse status: HTTP {response.status}; "
            f"Content-Type={response.headers.get('Content-Type', 'absent')}; "
            f"request_body_bytes={len(status_payload.encode())}; "
            f"cookies={cookie_names(session)}"
        )
        response_status = response.status
        try:
            data = await response.json(content_type=None)
        except (ValueError, aiohttp.ContentTypeError):
            print("  Résultat: réponse non JSON; état de l'alarme indisponible.")
            data = None

    if isinstance(data, dict) and "errorCode" not in data:
        command_id = data.get("id")
        try:
            numeric_command_id = int(command_id)
        except (TypeError, ValueError):
            numeric_command_id = 0
        if (
            response_status == 200
            and data.get("status") == "success"
            and not isinstance(command_id, bool)
            and numeric_command_id > 0
        ):
            print(
                "  Accusé de réception reçu (HTTP 200); "
                "attente de la fin de commande via le point de suivi."
            )
            data = await poll_command_status(session, numeric_command_id, session_token)

    if isinstance(data, dict):
        status_value = data.get("status")
        if isinstance(status_value, (bool, int, float)):
            status_summary = str(status_value)
        elif isinstance(status_value, str) and re.fullmatch(
            r"[a-z_-]{1,24}", status_value
        ):
            status_summary = status_value
        else:
            status_summary = type(status_value).__name__
        error_code = data.get("errorCode")
        try:
            numeric_error_code = int(error_code)
        except (TypeError, ValueError):
            numeric_error_code = None
        if numeric_error_code in ALARM_STATES:
            print(
                f"  État de l'alarme: {ALARM_STATES[numeric_error_code]} "
                f"(errorCode={numeric_error_code})."
            )
        else:
            print(
                "  État de l'alarme: NON RÉCUPÉRÉ "
                f"(errorCode={error_code if error_code is not None else 'absent'})."
            )
        message_key = data.get("messageKey")
        if not isinstance(message_key, str) or not re.fullmatch(
            r"[a-zA-Z0-9._-]{1,80}", message_key
        ):
            message_key = "absent/non standard"
        print(
            f"  Réponse API: clés={tuple(data)}; "
            f"status={status_summary}; "
            f"messageKey={message_key}"
        )
    elif data is not None:
        print(
            f"  État de l'alarme indisponible: "
            f"réponse JSON de type {type(data).__name__}."
        )
    elif response_status < 400:
        print("  État de l'alarme indisponible après le suivi.")


async def logout_portal(session: aiohttp.ClientSession) -> None:
    if "JSESSIONID" not in session.cookie_jar.filter_cookies(URL(BASE_URL)):
        print("[6/6] Aucune session portail à fermer.")
        return

    print("[6/6] Déconnexion explicite pour libérer la session...")
    try:
        async with session.get(
            f"{BASE_URL}/logout",
            headers={
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "fr-FR",
                "Referer": f"{BASE_URL}/go/home",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
            },
            allow_redirects=True,
        ) as response:
            await response.read()
            redirect_statuses = tuple(item.status for item in response.history)
            if response.status >= 400:
                print(f"  Déconnexion échouée: HTTP {response.status}.")
                return
            print(
                f"  Déconnexion: redirections={redirect_statuses}; "
                f"réponse finale HTTP {response.status}; chemin={response.url.path}."
            )
    except (aiohttp.ClientError, TimeoutError) as err:
        print(f"  Déconnexion impossible: {type(err).__name__}.")


async def main() -> None:
    username, password = credentials()
    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            await diagnose_portal(session, username, password)
        finally:
            await logout_portal(session)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (aiohttp.ClientError, TimeoutError) as err:
        print(f"Portal request failed: {type(err).__name__}: {err}")
