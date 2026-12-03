"""Genera un historial demostrativo y emite sesiones nuevas en SQLite."""

import argparse
import random
import time
from datetime import date, datetime, time as hora_del_dia, timedelta

from datos import DB_PATH, NOTES_PATH, SERVICIOS, TIMEZONE, ahora_local, conectar

INSERTAR = """
    INSERT INTO sesiones (fecha_hora, servicio, minutos, nota)
    VALUES (?, ?, ?, ?)
"""
FILAS_HISTORICAS = 90
PERFILES_EN_VIVO = {
    "Kindle": (3, 7, 32),
    "Netflix": (2, 20, 55),
    "YouTube": (3, 5, 28),
    "TikTok": (3, 2, 16),
    "Spotify": (3, 9, 41),
    "Twitch": (2, 15, 80),
}
NOTAS_TWITCH = (
    "Vi un directo de videojuegos para descansar al final del día.",
    "Seguí una partida en vivo y perdí la noción del tiempo.",
    "Dejé el directo de fondo mientras hacía otras cosas.",
)


def leer_notas():
    notas = NOTES_PATH.read_text(encoding="utf-8").splitlines()
    return [nota.strip() for nota in notas if nota.strip()]


def sesion(momento, servicio, minutos, notas, rng, probabilidad_nota):
    nota = rng.choice(notas) if notas and rng.random() < probabilidad_nota else None
    return momento.isoformat(timespec="seconds"), servicio, minutos, nota


def historial(ahora, notas):
    rng = random.Random(1729)
    pico_anterior = False
    for dias_atras in range(FILAS_HISTORICAS, 0, -1):
        dia = ahora.date() - timedelta(days=dias_atras)
        fin_semana = dia.weekday() >= 5
        video_nocturno = rng.random() < (0.70 if fin_semana else 0.48)
        lectura = rng.gauss(49 if fin_semana else 40, 7) - (18 if pico_anterior else 0)
        sesiones = [
            ("Kindle", rng.choice([7, 18, 19, 20]), round(lectura)),
            ("YouTube", rng.choice([12, 15, 17]), rng.randint(13, 37)),
            ("Spotify", rng.choice([8, 10, 16]), rng.randint(20, 57)),
            ("TikTok", rng.choice([12, 16, 18]), rng.randint(7, 25)),
        ]
        if video_nocturno:
            sesiones.append(("TikTok", rng.choice([21, 22, 23]), rng.randint(17, 52)))
        if rng.random() < (0.55 if fin_semana else 0.26):
            sesiones.append(("Netflix", rng.choice([19, 20, 21]), rng.randint(38, 95)))
        for servicio, hora, minutos in sesiones:
            momento = datetime.combine(dia, hora_del_dia(hora, rng.randrange(60)), TIMEZONE)
            yield sesion(momento, servicio, max(1, minutos), notas, rng, 0.43)
        pico_anterior = video_nocturno


def historial_twitch(db, hoy):
    rng = random.Random(3301)
    dias = db.execute(
        """
        SELECT DISTINCT substr(fecha_hora, 1, 10) AS dia
        FROM sesiones
        WHERE fecha_hora >= ? AND fecha_hora < ?
        ORDER BY dia
        """,
        ((hoy - timedelta(days=FILAS_HISTORICAS)).isoformat(), hoy.isoformat()),
    ).fetchall()
    for (fecha,) in dias:
        dia = date.fromisoformat(fecha)
        fin_semana = dia.weekday() >= 5
        if rng.random() < (.90 if fin_semana else .52):
            hora = hora_del_dia(rng.choice([17, 18, 19, 20, 21]), rng.randrange(60))
            momento = datetime.combine(dia, hora, TIMEZONE)
            minutos = rng.randint(40, 125 if fin_semana else 95)
            yield sesion(momento, "Twitch", minutos, NOTAS_TWITCH, rng, .55)


def preparar(notas):
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with conectar() as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.execute("BEGIN IMMEDIATE")
        db.execute("""
            CREATE TABLE IF NOT EXISTS sesiones (
                id INTEGER PRIMARY KEY,
                fecha_hora TEXT NOT NULL,
                servicio TEXT NOT NULL,
                minutos INTEGER NOT NULL CHECK (minutos > 0),
                nota TEXT
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS sesiones_fecha ON sesiones(fecha_hora)")
        ahora = ahora_local()
        if db.execute("SELECT id FROM sesiones LIMIT 1").fetchone() is None:
            db.executemany(INSERTAR, historial(ahora, notas))
        if db.execute("SELECT 1 FROM sesiones WHERE servicio = 'Twitch' LIMIT 1").fetchone() is None:
            db.executemany(INSERTAR, list(historial_twitch(db, ahora.date())))


def emitir(notas, rng):
    servicios = list(SERVICIOS)
    pesos = [PERFILES_EN_VIVO[nombre][0] for nombre in servicios]
    servicio = rng.choices(servicios, weights=pesos)[0]
    _, minimo, maximo = PERFILES_EN_VIVO[servicio]
    notas_servicio = NOTAS_TWITCH if servicio == "Twitch" else notas
    fila = sesion(ahora_local(), servicio, rng.randint(minimo, maximo), notas_servicio, rng, 1)
    with conectar() as db:
        db.execute(INSERTAR, fila)
    print(f"{fila[0]} | {fila[1]} | {fila[2]} min", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--intervalo", type=float, default=5, help="Segundos entre sesiones")
    args = parser.parse_args()
    if not 0 < args.intervalo < float("inf"):
        parser.error("--intervalo debe ser un número positivo y finito")
    notas = leer_notas()
    preparar(notas)
    rng = random.Random()
    print(f"Simulación activa en {DB_PATH}. Pulsa Ctrl+C para detenerla.", flush=True)
    try:
        while True:
            emitir(notas, rng)
            time.sleep(args.intervalo)
    except KeyboardInterrupt:
        print("\nSimulación detenida.")


if __name__ == "__main__":
    main()
