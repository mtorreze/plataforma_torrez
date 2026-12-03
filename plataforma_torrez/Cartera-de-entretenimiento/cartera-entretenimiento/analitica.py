"""Agregaciones, pronóstico, control estadístico y análisis de texto libre."""

import re
import unicodedata
from datetime import timedelta

import pandas as pd
from sklearn.linear_model import LinearRegression

from datos import SERVICIOS, TIMEZONE, conectar

DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
TEMAS = {
    "Concentración": ("sin distracciones", "concentrarme", "foco", "bloque de lectura"),
    "Distracciones": ("notificaciones", "distrajeron", "feed", "desplazandome"),
    "Falta de tiempo": ("poco tiempo", "carga de trabajo", "entregas"),
    "Cansancio": ("cansado", "sueno"),
    "Descanso": ("descansar", "caminata", "con calma"),
    "Escucha de fondo": ("trayecto", "de fondo", "cocinaba"),
}


def cargar(ahora):
    desde = (ahora - timedelta(days=90)).replace(hour=0, minute=0, second=0, microsecond=0)
    with conectar(lectura=True) as db:
        filas = pd.read_sql_query(
            """
            SELECT id, fecha_hora, servicio, minutos, nota
            FROM sesiones
            WHERE fecha_hora BETWEEN ? AND ?
            ORDER BY fecha_hora, id
            """,
            db,
            params=(desde.isoformat(timespec="seconds"), ahora.isoformat(timespec="seconds")),
        )
    filas["momento"] = pd.to_datetime(filas["fecha_hora"], utc=True).dt.tz_convert(TIMEZONE)
    filas["día"] = filas["momento"].dt.tz_localize(None).dt.normalize()
    filas["hora"] = filas["momento"].dt.hour
    return filas


def cartera_mensual(filas, servicios, cuotas=None):
    if cuotas is None:
        cuotas = {nombre: informacion[1] for nombre, informacion in SERVICIOS.items()}
    minutos = filas.groupby("servicio")["minutos"].sum()
    cartera = pd.DataFrame(
        [
            (nombre, SERVICIOS[nombre][0], cuotas[nombre], minutos.get(nombre, 0) / 60)
            for nombre in servicios
        ],
        columns=["Servicio", "Categoría", "Cuota mensual", "Horas"],
    )
    cartera["Costo por hora"] = cartera["Cuota mensual"] / cartera["Horas"].where(cartera["Horas"] > 0)
    return cartera


def totales_diarios(filas, inicio, fin):
    dias = pd.date_range(inicio, fin)
    return filas.groupby("día")["minutos"].sum().reindex(dias, fill_value=0)


def comparar_semanas(filas, servicios, ahora):
    inicio = (ahora - timedelta(days=ahora.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    semana = timedelta(days=7)
    actual = filas[filas["momento"].between(inicio, ahora)]
    anterior = filas[filas["momento"].between(inicio - semana, ahora - semana)]
    totales = pd.DataFrame({
        "Esta semana": actual.groupby("servicio")["minutos"].sum().reindex(servicios, fill_value=0),
        "Semana anterior": anterior.groupby("servicio")["minutos"].sum().reindex(servicios, fill_value=0),
    }).rename_axis("Plataforma").reset_index()
    totales["Diferencia"] = totales["Esta semana"] - totales["Semana anterior"]
    totales = totales.sort_values(["Esta semana", "Plataforma"], ascending=[False, True], ignore_index=True)
    dias = pd.date_range(inicio.date(), ahora.date())
    actividad_diaria = (
        actual.groupby(["día", "servicio"])["minutos"].sum()
        .reindex(pd.MultiIndex.from_product([dias, servicios], names=["día", "servicio"]), fill_value=0)
        .rename("Minutos").reset_index()
    )
    return inicio, totales, actividad_diaria


def variables_fechas(fechas, origen):
    return pd.DataFrame({
        "tendencia": (fechas - origen).days,
        **{dia: (fechas.dayofweek == indice).astype(int) for indice, dia in enumerate(DIAS[1:], 1)},
    })


def pronosticar(serie, primer_dia):
    """Regresión con tendencia y día de semana. Evalúa los últimos 14 días completos."""
    if len(serie) < 28:
        return None
    serie = serie.tail(60)
    variables = variables_fechas(serie.index, serie.index[0])
    prueba = 14
    modelo = LinearRegression().fit(variables.iloc[:-prueba], serie.iloc[:-prueba])
    estimado = modelo.predict(variables.iloc[-prueba:]).clip(min=0)
    error = float((serie.iloc[-prueba:] - estimado).abs().mean())
    base = serie.iloc[:-prueba].mean()
    error_base = float((serie.iloc[-prueba:] - base).abs().mean())
    modelo.fit(variables, serie)
    dias_futuros = pd.date_range(primer_dia, periods=30)
    predicciones = modelo.predict(variables_fechas(dias_futuros, serie.index[0])).clip(min=0)
    return pd.Series(predicciones, index=dias_futuros), error, error_base


def control_lectura(serie):
    referencia = serie.iloc[:28]
    media = referencia.mean()
    sigma = referencia.std()
    return media, max(0.0, media - 3 * sigma), media + 3 * sigma


def relacion_nocturna(filas, inicio, fin):
    video = filas[(filas["servicio"] == "TikTok") & (filas["hora"] >= 21)]
    lectura = filas[filas["servicio"] == "Kindle"]
    pares = pd.DataFrame({
        "TikTok desde las 21:00 (min)": totales_diarios(video, inicio, fin),
        "Kindle al día siguiente (min)": totales_diarios(lectura, inicio, fin).shift(-1),
    }).dropna()
    return pares


def normalizar(texto):
    descompuesto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(letra for letra in descompuesto if not unicodedata.combining(letra))


def clasificar_nota(nota):
    texto = normalizar(nota)
    temas = [
        tema
        for tema, frases in TEMAS.items()
        if any(re.search(rf"\b{re.escape(frase)}\b", texto) for frase in frases)
    ]
    return temas or ["Sin tema reconocido"]
