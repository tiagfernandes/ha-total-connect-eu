"""Constantes pour l'intégration Total Connect 2.0E (Resideo / Honeywell, Europe)."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "total_connect_eu"

BASE_URL = "https://tc20e.total-connect.eu"
API_PATH = "/applicationservice/domoweb/panel/commands"

# Format de l'en-tête Basic observé : identifiant:motdepasse:<a>:<b>
# <a> semble être l'index de langue du portail (2 = fr), <b> est inconnu.
LOGIN_LANG_INDEX = "2"
LOGIN_EXTRA = "0"

REQUEST_TIMEOUT = 20
KEEPALIVE_INTERVAL = timedelta(seconds=30)
AUTH_RETRY_ATTEMPTS = 3
AUTH_RETRY_INTERVAL = timedelta(minutes=5)
SCAN_INTERVAL = timedelta(seconds=60)
# Délai laissé à la centrale pour exécuter un ordre avant de relire son état
SETTLE_DELAY = 5
COMMAND_POLL_INTERVAL = 0.5
COMMAND_TIMEOUT = 240

COMMAND_STATUS_WAITING = 0
COMMAND_STATUS_PROCESSING = 1
COMMAND_STATUS_COMPLETED = 2
COMMAND_STATUS_DISCONNECTED = 3
COMMAND_STATUS_IN_PROGRESS = 4
COMMAND_STATUS_WAITING_FOR_IMAGE = 5
COMMAND_STATUS_TOO_LONG = 6

# errorCode renvoyé par /commands/status (déduit des captures)
STATUS_DISARMED = 100
STATUS_ARMED_TOTAL = 101
STATUS_ARMED_PARTIAL = 102

# Les températures proviennent d'un PUT qui interroge probablement les détecteurs radio :
# on les relit rarement pour ne pas vider leurs piles.
TEMPERATURE_INTERVAL = 900  # secondes

LOG_LINES = 20
PANEL_PATH = "/applicationservice/domoweb/panel"
