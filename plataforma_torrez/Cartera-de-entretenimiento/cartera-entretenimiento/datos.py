"""Catálogo, reloj local y acceso a la fuente SQLite."""

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("CARTERA_DB", ROOT / "datos" / "cartera.sqlite3"))
NOTES_PATH = ROOT / "datos" / "notas.txt"
TIMEZONE = ZoneInfo("America/Mexico_City")

# Cuotas del escenario reproducible del informe, en colones costarricenses.
UMBRAL_COSTO_HORA_CRC = 400
SERVICIOS = {
    "Kindle": ("Lectura", 3500),
    "Netflix": ("Video largo", 6500),
    "YouTube": ("Video largo", 0),
    "TikTok": ("Video corto", 0),
    "Spotify": ("Audio", 3700),
    "Twitch": ("Directos de videojuegos", 0),
}

# Precios de lista consultados el 29/11/2026, antes de impuestos aplicables.
FECHA_PRECIOS_CR = "29/11/2026"
TIPO_CAMBIO_BCCR_CRC = 447.41
PLANES_CR_USD = {
    "Netflix": {"Básico": "9.99", "Estándar": "14.99", "Premium": "17.99"},
    "Spotify": {
        "Gratis": "0", "Premium Individual": "6.99", "Estudiantes": "3.99",
        "Duo": "8.99", "Familiar 4": "10.99", "Familiar 6": "11.99",
    },
}
FUENTES_PRECIOS_CR = {
    "Netflix": "https://www.netflix.com/cr/title/60034929",
    "Spotify": "https://www.spotify.com/cr/premium/",
    "BCCR": "https://sdd.bccr.fi.cr/es/IndicadoresEconomicos/Inicio/Contenedor/125?Cuadro=491",
}


def cuotas_costa_rica(planes, tipo_cambio, cobros_crc):
    cuotas = {servicio: 0.0 for servicio in SERVICIOS}
    cambio = Decimal(str(tipo_cambio))
    for servicio, plan in planes.items():
        equivalente = Decimal(PLANES_CR_USD[servicio][plan]) * cambio
        cuotas[servicio] = float(equivalente.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    for servicio in ("Kindle", "Netflix", "YouTube", "Spotify"):
        cobro = cobros_crc.get(servicio)
        if cobro is not None:
            cuotas[servicio] = cobro
    return cuotas


def ahora_local():
    return datetime.now(TIMEZONE)


@contextmanager
def conectar(*, lectura=False):
    destino = DB_PATH.resolve().as_uri() + "?mode=ro" if lectura else DB_PATH
    conexion = sqlite3.connect(destino, timeout=5, uri=lectura)
    try:
        with conexion:
            yield conexion
    finally:
        conexion.close()
