"""Konstanten."""

DOMAIN = "blp_heatpump_cloud"
CONF_VERIFY_WS = "verify_ws"
CONF_SOURCE = "source"
SOURCE_CLOUD = "cloud"
SOURCE_LOCAL = "local"
SOURCE_LOCAL_APP = "local_app"
CONF_POLL_MINUTES = "poll_minutes"
DEFAULT_POLL_MINUTES = 5  # 0 = dauerhaft verbunden

HTTP_BASE = "https://m2m.sprsun.com"
# Die App nutzt die IP 8.209.110.180; der Hostname zeigt auf dieselbe Adresse
# und erlaubt die Prüfung des Zertifikats.
WS_URL = "wss://m2m.sprsun.com:447"

# Allgemeine Kennung der App "BLP Heat Pump", kein persönlicher Zugang.
APP_KEY = "e465568ce89e4f8c186d6e7454508492"
APP_SECRET = "471649e5d7eecf4f11f99734a8a5d64b"
