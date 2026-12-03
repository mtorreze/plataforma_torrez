"""Tablero de cartera de entretenimiento y capital de atención."""

import sqlite3
from datetime import timedelta

import altair as alt
import pandas as pd
import streamlit as st

from analitica import (
    DIAS,
    cargar,
    cartera_mensual,
    clasificar_nota,
    comparar_semanas,
    control_lectura,
    pronosticar,
    relacion_nocturna,
    totales_diarios,
)
from datos import (
    DB_PATH,
    FECHA_PRECIOS_CR,
    FUENTES_PRECIOS_CR,
    PLANES_CR_USD,
    SERVICIOS,
    TIPO_CAMBIO_BCCR_CRC,
    UMBRAL_COSTO_HORA_CRC,
    ahora_local,
    cuotas_costa_rica,
)

LAVANDA = "#B8A5FF"
MENTA = "#63E6BF"
AMBAR = "#FFCD80"
CORAL = "#FF929E"
AZUL = "#82C8FF"
GRIS = "#9196B2"
ALTO_GRAFICO = 440
DIAS_COMPLETOS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
COLORES_SERVICIOS = [AMBAR, CORAL, AZUL, "#F297DC", MENTA, LAVANDA]

st.set_page_config(page_title="Cartera de entretenimiento", page_icon="◔", layout="wide")
st.markdown("""
    <style>
    .stMainBlockContainer {
        max-width: none; width: 100%;
        padding-top: 3.2rem; padding-inline: clamp(1rem, 2.5vw, 3rem);
    }
    [data-testid="stMetric"] {
        background: #101017; border: 1px solid #2A2837; border-radius: 14px;
        padding: 1rem clamp(.85rem, 1.45vw, 1.5rem);
    }
    [data-testid="stMetricLabel"] p {font-weight: 600; font-size: 1rem;}
    [data-testid="stMetricValue"] {font-variant-numeric: tabular-nums;}
    [data-testid="stCaptionContainer"] p {font-size: .94rem; color: #C4C0D3;}
    [data-testid="stWidgetLabel"] p {font-size: 1rem; font-weight: 600;}
    [data-testid="stMultiSelect"] [data-baseweb="select"] > div {min-height: 3rem;}
    [data-testid="stMultiSelect"] [data-baseweb="tag"] {
        background: #2C234A; border: 1px solid #50416F;
        min-height: 2rem; padding-inline: .45rem;
    }
    [data-testid="stMultiSelect"] [data-baseweb="tag"] span {font-size: .95rem;}
    [data-testid="stRadio"] [role="radiogroup"] {gap: .45rem; flex-wrap: wrap;}
    [data-testid="stRadio"] [role="radiogroup"] > label {
        margin: 0; padding: .5rem .7rem; min-height: 2.65rem;
        border: 1px solid #39354C; border-radius: 10px; background: #12121A;
    }
    [data-testid="stRadio"] [role="radiogroup"] > label:has(input:checked) {
        background: #2C234A; border-color: #B8A5FF;
    }
    [data-testid="stTabs"] [role="tablist"] {gap: .45rem;}
    [data-testid="stTabs"] [role="tab"] {
        min-height: 3rem; padding: .45rem .9rem;
        border: 1px solid #39354C; border-radius: 10px; background: #12121A;
    }
    [data-testid="stTabs"] [role="tab"] p {font-size: 1rem; font-weight: 600;}
    [data-testid="stTabs"] [role="tab"][aria-selected="true"] {
        color: #E4D9FF; background: #2C234A; border-color: #B8A5FF;
    }
    #vg-tooltip-element {font-size: 16px;}
    </style>
""", unsafe_allow_html=True)
st.title("Cartera de entretenimiento")
st.markdown("Gasto digital, hábitos de lectura y uso del tiempo en un mismo tablero.")
filtro_servicios, filtro_periodo = st.columns([2, 1], gap="medium")
seleccion = filtro_servicios.multiselect("Servicios", list(SERVICIOS), default=list(SERVICIOS))
periodo = filtro_periodo.radio(
    "Ventana de análisis", [7, 14, 30], index=2, horizontal=True, format_func=lambda dias: f"{dias} días"
)


def colones(monto):
    decimales = 0 if monto % 1 == 0 else 2
    return f"₡{monto:,.{decimales}f}".translate(str.maketrans({",": "\u202f", ".": ","}))


def configurar_cuotas():
    with st.expander("Planes y cuotas en Costa Rica"):
        modo = st.radio("Fuente de las cuotas", ["Precios públicos de Costa Rica", "Escenario del informe"],
                        horizontal=True, key="modo_cuotas")
        usar_informe = modo == "Escenario del informe"
        st.caption(
            f"Referencias del {FECHA_PRECIOS_CR}. Los precios publicados en USD se convierten a colones "
            "antes de impuestos y recargos. Escribe un cobro real si ya lo conoces."
        )
        netflix, spotify, cambio = st.columns(3)
        planes = {}
        for panel, servicio, indice in ((netflix, "Netflix", 1), (spotify, "Spotify", 1)):
            catalogo = PLANES_CR_USD[servicio]
            planes[servicio] = panel.selectbox(
                f"Plan de {servicio}",
                list(catalogo),
                index=indice,
                format_func=lambda nombre, precios=catalogo: (
                    f"{nombre} · USD {precios[nombre].replace('.', ',')}" if precios[nombre] != "0" else nombre
                ),
                disabled=usar_informe,
                key=f"plan_{servicio}",
            )
        tipo_cambio = cambio.number_input(
            "Colones por dólar (USD)", min_value=0.01, max_value=100000.0,
            value=TIPO_CAMBIO_BCCR_CRC, step=0.01, format="%.2f",
            disabled=usar_informe, key="tipo_cambio_crc",
        )
        st.caption("Cobros mensuales en CRC. Un campo vacío conserva el precio de referencia o el uso sin cuota.")
        cobros = {}
        opciones = ["Netflix", "Spotify", "YouTube", "Kindle"]
        for panel, servicio in zip(st.columns(len(opciones)), opciones):
            cobros[servicio] = panel.number_input(
                f"Cobro de {servicio} (₡)", min_value=0.0, value=None,
                max_value=10000000.0, step=0.01, format="%.2f", placeholder="Opcional",
                disabled=usar_informe, key=f"cobro_{servicio}",
            )
        st.caption(
            "Twitch y TikTok se consideran de uso gratuito. YouTube y Kindle parten sin cuota mensual. "
            + " · ".join(f"[{nombre}]({url})" for nombre, url in FUENTES_PRECIOS_CR.items())
        )
    if usar_informe:
        return None, "Cuotas ilustrativas del informe técnico."
    mensaje = f"Precios públicos de Costa Rica del {FECHA_PRECIOS_CR} y cobros en CRC ingresados en el tablero."
    return cuotas_costa_rica(planes, tipo_cambio, cobros), mensaje


def horas_legibles(minutos):
    horas = f"{minutos / 60:,.2f}".translate(str.maketrans({",": "\u202f", ".": ","}))
    return f"{horas} h"


def mostrar_grafico(grafico):
    grafico = grafico.configure_axis(
        labelFontSize=16, titleFontSize=17, labelPadding=8, titlePadding=12
    ).configure_legend(
        labelFontSize=16, titleFontSize=17, labelLimit=260, symbolSize=140, padding=8
    )
    st.altair_chart(grafico, width="stretch")


def mapa_horario(filas):
    orden = DIAS
    por_hora = filas.assign(Día=filas["día"].dt.dayofweek.map(dict(enumerate(orden))))
    matriz = (
        por_hora.groupby(["Día", "hora"])["minutos"].sum()
        .reindex(pd.MultiIndex.from_product([orden, range(24)], names=["Día", "hora"]), fill_value=0)
        .rename("Minutos").reset_index()
    )
    return alt.Chart(matriz).mark_rect(cornerRadius=3, stroke="#000000", strokeWidth=1).encode(
        x=alt.X("hora:O", title="Hora de inicio", axis=alt.Axis(labelAngle=0, values=list(range(0, 24, 2)))),
        y=alt.Y("Día:O", sort=orden, title=None),
        color=alt.Color("Minutos:Q", scale=alt.Scale(range=["#171329", "#4B3294", "#9478FF", "#E7DBFF"])),
        tooltip=[alt.Tooltip("Día:O"), alt.Tooltip("hora:O", title="Hora"), "Minutos:Q"],
    ).properties(height=420)


def grafico_diario(serie, futuro=None, ultimo_parcial=None):
    observado = serie.rename("Minutos").rename_axis("Fecha").reset_index()
    observado["Serie"] = "Observado"
    partes = [observado]
    colores = {"Observado": LAVANDA}
    if futuro is not None:
        previsto = futuro.rename("Minutos").rename_axis("Fecha").reset_index()
        previsto["Serie"] = "Pronóstico"
        partes.append(previsto)
        colores["Pronóstico"] = MENTA
    if ultimo_parcial is not None:
        partes.append(pd.DataFrame({"Fecha": [serie.index[-1]], "Minutos": [ultimo_parcial], "Serie": ["Hoy en curso"]}))
        partes[0] = observado.iloc[:-1]
        colores["Hoy en curso"] = AMBAR
    datos = pd.concat(partes, ignore_index=True)
    escala = alt.Scale(domain=list(colores), range=list(colores.values()))
    base = alt.Chart(datos).encode(
        x=alt.X("Fecha:T", axis=alt.Axis(format="%d/%m", tickCount=7, labelOverlap="greedy"), title=None),
        y=alt.Y("Minutos:Q", title="Minutos"),
        color=alt.Color("Serie:N", scale=escala, legend=alt.Legend(title=None, orient="top")),
        tooltip=[alt.Tooltip("Fecha:T", format="%d/%m/%Y"), "Serie:N", alt.Tooltip("Minutos:Q", format=".0f")],
    )
    return (
        base.transform_filter(alt.datum.Serie != "Hoy en curso").mark_line(
            strokeWidth=3, point=alt.OverlayMarkDef(filled=True, size=48)
        )
        + base.transform_filter(alt.datum.Serie == "Hoy en curso").mark_point(filled=True, size=120)
    ).properties(height=ALTO_GRAFICO)


def mostrar_actividad(ventana, cartera, inicio, hoy, fuente_cuotas):
    st.subheader("Minutos por día")
    serie = totales_diarios(ventana, inicio, hoy)
    mostrar_grafico(grafico_diario(serie, ultimo_parcial=serie.iloc[-1]))

    st.subheader("Patrones por día y hora")
    mostrar_grafico(mapa_horario(ventana))

    cartera = cartera[cartera["Servicio"] != "Twitch"]
    if cartera.empty:
        st.caption("Twitch es gratuito. Consulta sus horas en Tiempo por plataforma.")
        return
    st.subheader("Costo por servicio · mes en curso")
    st.caption(fuente_cuotas)
    st.caption("Costo por hora = cuota mensual ÷ horas registradas en el mes. La cifra cambia conforme se acumulan sesiones.")
    st.dataframe(
        cartera,
        hide_index=True,
        width="stretch",
        row_height=40,
        column_config={
            "Cuota mensual": st.column_config.NumberColumn("Cuota mensual (CRC)", format="₡ %.2f"),
            "Horas": st.column_config.NumberColumn("Horas registradas", format="%.1f h"),
            "Costo por hora": st.column_config.NumberColumn("Costo por hora (CRC)", format="₡ %.2f"),
        },
    )
    pagadas = cartera[(cartera["Cuota mensual"] > 0) & (cartera["Servicio"] != "Kindle")]
    candidatas = pagadas.loc[pagadas["Costo por hora"].gt(UMBRAL_COSTO_HORA_CRC), "Servicio"].tolist()
    if hoy.day >= 7 and candidatas:
        st.info(f"Para el próximo ciclo, revisa si conviene pausar {', '.join(candidatas)}. "
                f"Su costo acumulado supera el umbral de demostración de {colones(UMBRAL_COSTO_HORA_CRC)} por hora.")


def mostrar_tiempo(filas, servicios, ahora):
    inicio, totales, diario = comparar_semanas(filas, servicios, ahora)
    corte_anterior = ahora - timedelta(days=7)
    st.subheader("Tiempo por plataforma")
    st.caption(
        f"Esta semana: {inicio:%d/%m} a {ahora:%d/%m %H:%M}. "
        f"Semana anterior: {(inicio - timedelta(days=7)):%d/%m} a {corte_anterior:%d/%m %H:%M}. "
        "Ambas se comparan hasta el mismo día y hora."
    )

    ranking = totales[totales["Esta semana"] > 0].copy()
    if ranking.empty:
        st.info("Todavía no hay tiempo registrado esta semana para las plataformas seleccionadas.")
    else:
        maximo = ranking["Esta semana"].max()
        lideres = ranking.loc[ranking["Esta semana"].eq(maximo), "Plataforma"].tolist()
        nombres = ", ".join(lideres)
        st.success(f"Más tiempo esta semana: **{nombres}**, con **{horas_legibles(maximo)}** por plataforma."
                   if len(lideres) > 1 else f"La plataforma que más usaste fue **{nombres}**, con **{horas_legibles(maximo)}**.")
        for plataforma in lideres:
            dias_plataforma = diario[diario["servicio"].eq(plataforma)]
            pico = dias_plataforma["Minutos"].max()
            fechas = dias_plataforma.loc[dias_plataforma["Minutos"].eq(pico), "día"]
            etiquetas = " y ".join(f"{DIAS_COMPLETOS[fecha.weekday()]} {fecha:%d/%m}" for fecha in fechas)
            st.markdown(f"**Mayor uso de {plataforma}** · {etiquetas} · **{horas_legibles(pico)}**")

    diferencia = totales["Diferencia"]
    if diferencia.ne(0).any():
        mas = diferencia.max() > 0
        cambio = totales.loc[diferencia.idxmax() if mas else diferencia.idxmin()]
        direccion = "más" if mas else "menos"
        st.info(
            f"Esta semana usaste **{cambio['Plataforma']}** **{horas_legibles(abs(cambio['Diferencia']))} {direccion}** "
            "que en la semana anterior al mismo corte."
        )
    elif not ranking.empty:
        st.info("Las plataformas seleccionadas acumulan el mismo tiempo que en la semana anterior al mismo corte.")

    if not ranking.empty:
        st.subheader("Ranking de esta semana")
        ranking.insert(0, "Posición", range(1, len(ranking) + 1))
        columnas_horas = ["Esta semana", "Semana anterior", "Diferencia"]
        ranking[columnas_horas] = ranking[columnas_horas] / 60
        st.dataframe(
            ranking,
            hide_index=True,
            width="stretch",
            row_height=42,
            column_config={
                "Esta semana": st.column_config.NumberColumn("Esta semana", format="%.2f h"),
                "Semana anterior": st.column_config.NumberColumn("Semana anterior", format="%.2f h"),
                "Diferencia": st.column_config.NumberColumn("Cambio", format="%+.2f h"),
            },
        )

    periodos = ["Esta semana", "Semana anterior"]
    comparacion = totales.melt(
        id_vars="Plataforma", value_vars=periodos, var_name="Periodo", value_name="Minutos"
    )
    comparacion["Horas"] = comparacion["Minutos"] / 60
    st.subheader("Horas por plataforma · comparación semanal")
    mostrar_grafico(alt.Chart(comparacion).mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X("Horas:Q", title="Horas de uso"),
        y=alt.Y("Plataforma:N", sort=totales["Plataforma"].tolist(), title=None),
        yOffset=alt.YOffset("Periodo:N", sort=periodos),
        color=alt.Color("Periodo:N", scale=alt.Scale(domain=periodos, range=[LAVANDA, AZUL]),
                        legend=alt.Legend(title=None, orient="top")),
        tooltip=["Plataforma:N", "Periodo:N", alt.Tooltip("Horas:Q", format=".2f")],
    ).properties(height=max(320, 86 * len(servicios))))

    diario["Día"] = diario["día"].dt.dayofweek.map(dict(enumerate(DIAS))) + " " + diario["día"].dt.strftime("%d/%m")
    diario["Horas"] = diario["Minutos"] / 60
    st.subheader("Horas por día · esta semana")
    mostrar_grafico(alt.Chart(diario).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        x=alt.X("Día:O", title=None, sort=diario["Día"].drop_duplicates().tolist(),
                axis=alt.Axis(labelAngle=0, labelOverlap="greedy")),
        y=alt.Y("Horas:Q", title="Horas de uso"),
        color=alt.Color("servicio:N", scale=alt.Scale(domain=list(SERVICIOS), range=COLORES_SERVICIOS),
                        legend=alt.Legend(title=None, orient="top", columns=3)),
        tooltip=["Día:O", alt.Tooltip("servicio:N", title="Plataforma"), alt.Tooltip("Horas:Q", format=".2f")],
    ).properties(height=ALTO_GRAFICO))


def mostrar_pronostico(filas, hoy):
    ayer = hoy - timedelta(days=1)
    serie = totales_diarios(filas, hoy - timedelta(days=60), ayer)
    resultado = pronosticar(serie, hoy + timedelta(days=1))
    st.subheader("Consumo esperado en los próximos 30 días")
    if resultado is None:
        st.info("Se requieren al menos 28 días completos para estimar el consumo.")
        return
    futuro, mae, referencia = resultado
    a, b, c = st.columns(3)
    a.metric("Horas pronosticadas · 30 días", f"{futuro.sum() / 60:,.1f} h")
    b.metric("Error absoluto medio", f"{mae:,.1f} min/día")
    c.metric("Error si se usa el promedio", f"{referencia:,.1f} min/día")
    mostrar_grafico(grafico_diario(serie.tail(30), futuro))
    st.caption("Regresión lineal con tendencia y día de la semana. Los errores se calculan sobre los "
               "14 días completos más recientes, reservados antes del ajuste final. Se excluye el día en curso.")


def mostrar_lectura(filas, hoy):
    fin = hoy - timedelta(days=1)
    inicio = hoy - timedelta(days=60)
    lectura = totales_diarios(filas[filas["servicio"] == "Kindle"], inicio, fin)
    media, inferior, superior = control_lectura(lectura)
    st.subheader("Control del hábito de lectura")
    st.caption("Serie fija de Kindle. Los primeros 28 días completos son la referencia para los límites de ±3 desviaciones estándar.")
    ultimo = lectura.iloc[-1]
    if ultimo < inferior:
        st.warning(f"Ayer se registraron {ultimo:.0f} min, por debajo del límite de {inferior:.1f} min. "
                   "Reserva un bloque de lectura en la agenda de hoy.")
    elif ultimo > superior:
        st.info(f"Ayer se registraron {ultimo:.0f} min, por encima del límite de {superior:.1f} min.")
    else:
        st.success(f"Ayer se registraron {ultimo:.0f} min, dentro de los límites de control.")
    puntos = lectura.iloc[28:].rename("Minutos").rename_axis("Fecha").reset_index()
    puntos["Señal"] = puntos["Minutos"].between(inferior, superior).map({True: "En control", False: "Fuera de límite"})
    base = alt.Chart(puntos).encode(
        x=alt.X("Fecha:T", axis=alt.Axis(format="%d/%m", tickCount=7, labelOverlap="greedy"), title=None),
        y=alt.Y("Minutos:Q", title="Minutos"),
        tooltip=[alt.Tooltip("Fecha:T", format="%d/%m/%Y"), "Minutos:Q", "Señal:N"],
    )
    limites = pd.DataFrame({"Minutos": [inferior, media, superior], "Referencia": ["Inferior", "Media", "Superior"]})
    lineas = alt.Chart(limites).mark_rule(strokeDash=[5, 4], color=GRIS).encode(
        y="Minutos:Q", tooltip=["Referencia:N", alt.Tooltip("Minutos:Q", format=".1f")]
    )
    colores = alt.Scale(domain=["En control", "Fuera de límite"], range=[MENTA, CORAL])
    mostrar_grafico(
        (lineas + base.mark_line(color=LAVANDA, strokeWidth=3) + base.mark_point(filled=True, size=76).encode(
            color=alt.Color("Señal:N", scale=colores, legend=alt.Legend(title=None, orient="top"))
        )).properties(height=ALTO_GRAFICO)
    )
    pares = relacion_nocturna(filas, inicio, fin)
    x, y = pares.columns
    r = pares[x].corr(pares[y]) if pares[x].nunique() > 1 and pares[y].nunique() > 1 else None
    st.subheader("TikTok nocturno y lectura al día siguiente")
    if r is not None:
        st.caption(f"Correlación de Pearson: {r:.2f} · {len(pares)} pares de días completos · Asociación exploratoria en datos simulados.")
        mostrar_grafico(alt.Chart(pares).mark_circle(color=AZUL, opacity=.78, size=90).encode(
            x=alt.X(field=x, type="quantitative"),
            y=alt.Y(field=y, type="quantitative"),
            tooltip=[alt.Tooltip(field=campo, type="quantitative") for campo in (x, y)],
        ).properties(height=ALTO_GRAFICO))
    else:
        st.info("Hace falta variación en TikTok y Kindle para calcular la correlación.")


def mostrar_notas(ventana):
    notas = ventana.dropna(subset=["nota"]).copy()
    st.subheader("Temas en las notas de sesión")
    if notas.empty:
        st.info("Todavía no hay notas en los servicios y días seleccionados.")
        return
    notas["Temas"] = notas["nota"].map(clasificar_nota)
    conteo = notas["Temas"].explode().value_counts().rename_axis("Tema").reset_index(name="Menciones")
    st.caption(f"{len(notas)} notas de texto libre. El análisis usa palabras y frases en español. "
               "Una nota puede aparecer en varios temas.")
    mostrar_grafico(alt.Chart(conteo).mark_bar(color=AZUL, cornerRadiusEnd=4).encode(
        x=alt.X("Menciones:Q", axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("Tema:N", sort="-x", title=None),
        tooltip=["Tema:N", "Menciones:Q"],
    ).properties(height=400))
    recientes = notas.tail(12).iloc[::-1].assign(
        Fecha=lambda df: df["momento"].dt.strftime("%d/%m %H:%M:%S"),
        Temas=lambda df: df["Temas"].str.join(", "),
    ).rename(columns={"servicio": "Servicio", "nota": "Nota"})
    st.dataframe(recientes[["Fecha", "Servicio", "Nota", "Temas"]], hide_index=True, row_height=40)


cuotas_configuradas, fuente_cuotas = configurar_cuotas()


@st.fragment(run_every="3s")
def tablero():
    if not seleccion:
        st.info("Selecciona al menos un servicio en los filtros.")
        return
    if not DB_PATH.is_file():
        st.info("Esperando la base de datos. Inicia el simulador con `python simulador.py` en otra terminal.")
        return
    ahora = ahora_local()
    try:
        todo = cargar(ahora)
    except (sqlite3.OperationalError, pd.errors.DatabaseError):
        st.warning("La base de datos no está disponible en este momento. El tablero volverá a intentar la lectura.")
        return
    hoy = ahora.date()
    inicio = hoy - timedelta(days=periodo - 1)
    filas = todo[todo["servicio"].isin(seleccion)]
    ventana = filas[filas["día"] >= pd.Timestamp(inicio)]
    mes = filas[filas["día"] >= pd.Timestamp(hoy.replace(day=1))]
    cartera = cartera_mensual(mes, seleccion, cuotas_configuradas)
    if not todo.empty:
        ultima = todo.iloc[-1]["momento"].strftime("%d/%m %H:%M:%S")
        st.caption(f"● Datos simulados · Última sesión {ultima} · {len(todo):,} sesiones en la fuente · Actualización cada 3 s")

    a, b, c, d = st.columns(4)
    a.metric(f"Horas · {periodo} días", f"{ventana['minutos'].sum() / 60:,.1f} h")
    b.metric(f"Sesiones · {periodo} días", f"{len(ventana):,}")
    lectura = ventana.loc[ventana["servicio"] == "Kindle", "minutos"].sum()
    c.metric(f"Lectura · {periodo} días", f"{lectura / 60:,.1f} h" if "Kindle" in seleccion else "—")
    d.metric("Cuotas mensuales", colones(cartera["Cuota mensual"].sum()))
    actividad, tiempo, futuro, habito, texto = st.tabs(
        ["Actividad y cartera", "Tiempo por plataforma", "Pronóstico", "Hábito de lectura", "Notas"]
    )
    with actividad:
        mostrar_actividad(ventana, cartera, inicio, hoy, fuente_cuotas)
    with tiempo:
        mostrar_tiempo(filas, seleccion, ahora)
    with futuro:
        mostrar_pronostico(filas, hoy)
    with habito:
        mostrar_lectura(todo, hoy)
    with texto:
        mostrar_notas(ventana)


tablero()
