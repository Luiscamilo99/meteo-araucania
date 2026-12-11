"""Presentación: portada del proyecto, condiciones actuales, accesos a cada vista, fuentes y autoría."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import comun as C
import fuentes as F
from comun import BANDA, DIAS, EJE_T, NEGRO, ROJO, barra, fmt, linea_ahora, nombre_modelo


FOTO_PORTADA = "app/static/portada.jpg"  # mosaico Esri World Imagery de la región (servida desde static/)
VIP = [s for s in F.SITIOS if s["fuente"] == "vipnet"]
N_VIP = {v: sum(v in s["vars"] for s in VIP) for v in ("precipitacion", "temperatura", "humedad", "viento")}
TARJETAS = [
    ("Comparar modelos", "comparar", ":material/stacked_line_chart:",
     "Una variable a la vez: los 7 modelos, la banda del super-ensamble y lo observado. Debajo, qué modelo "
     "anduvo mejor en los últimos días (sesgo, error medio, correlación)."),
    ("¿Qué modelo acierta?", "zona", ":material/travel_explore:",
     "La habilidad de los 7 modelos contra lo observado, estación por estación: mapa por polígonos (sin "
     "inventar valores entre estaciones) o campo interpolado, y MAE por zona con intervalo de confianza."),
    ("Lluvia", "lluvia", ":material/water_drop:",
     "Acumulado por estación sobre imagen satelital, histograma hora a hora, acumulado del evento y lluvia "
     "esperada cada 6 horas con ráfagas."),
    ("Meteograma", "meteograma", ":material/monitoring:",
     "Temperatura, humedad, viento, dirección, presión y lluvia apiladas en un mismo eje de tiempo, para un "
     "modelo o la mediana de todos."),
    ("Mapa de estaciones", "mapa", ":material/map:",
     "La última medición de cada estación sobre imagen satelital y los límites comunales: busca tu comuna y "
     "mira qué estaciones tiene."),
    ("Mapas de superficie", "superficie", ":material/air:",
     "El viento de los modelos animado sobre la región, hora a hora, con temperatura, presión o lluvia de "
     "fondo, y rosas de viento de cada modelo contra lo observado."),
]

c = C.controles(por_comuna=True)  # comuna y sitio, en la barra lateral
sitio, ahora, metar, pron, avisos = c.sitio, c.ahora, c.metar, c.pron, c.avisos
origen_pron, observado, det_var = c.origen_pron, c.observado, c.det_var

# portada en dos columnas: la presentación a la izquierda y el «ahora» a la derecha
col_portada, col_ahora = st.columns([1.8, 1], gap="large", vertical_alignment="top")
with col_portada:
    st.markdown(f"""
    <div style="position:relative;border-radius:18px;padding:2.4rem 2.1rem 2rem;margin:.2rem 0 1rem;color:white;
            background:linear-gradient(115deg,rgba(14,16,19,.93) 28%,rgba(255,122,26,.40) 76%,rgba(255,90,54,.22)),
                       url('{FOTO_PORTADA}') center 60%/cover;">
      <div style="font-size:.8rem;letter-spacing:.12em;text-transform:uppercase;opacity:.85">
        Monitor meteorológico de La Araucanía</div>
      <div style="font-size:2.35rem;font-weight:800;line-height:1.1;margin:.3rem 0 .7rem">Meteo Araucanía</div>
      <div style="font-size:1.05rem;max-width:40rem;opacity:.95;line-height:1.5">
    Estaciones locales, modelos globales y verificación de pronósticos en un solo lugar.</div>
      <div style="display:flex;flex-wrap:wrap;gap:.5rem;margin-top:1.2rem">
    {"".join(f'<span style="background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.3);'
             f'border-radius:999px;padding:.3rem .8rem;font-size:.85rem"><b>{a}</b> {b}</span>'
             for a, b in [(str(len(F.SITIOS)), "sitios de observación"), ("7", "variables"), ("7", "modelos globales"),
                          ("143", "miembros de ensamble"), ("cada hora", "se actualiza")])}
      </div>
      <div style="position:absolute;right:1rem;bottom:.5rem;font-size:.7rem;opacity:.7">Imagen: Esri World Imagery, La Araucanía</div>
    </div>""", unsafe_allow_html=True)
with col_ahora:
    st.subheader("Ahora mismo", icon=":material/schedule:", anchor=False)
    C.metricas_ahora(c, compacto=True)
ahora_h = pd.Timestamp(ahora).floor("h")
prox = lambda df: df[(df.index > ahora_h) & (df.index <= ahora_h + pd.Timedelta(hours=24))]  # noqa: E731
temp = det_var("temperatura")
raf = det_var("rafaga")
if not temp.empty:
    st.markdown(f"**Próximas 24 horas en {sitio['nombre']}** (mediana de los 7 modelos; la lluvia, del "
                "super-ensamble)")
    fila = st.container(horizontal=True, gap="small")
    tm = prox(temp).median(axis=1)
    fila.metric("Temperatura mínima", fmt(tm.min(), 0, "°C"), border=True)
    fila.metric("Temperatura máxima", fmt(tm.max(), 0, "°C"), border=True)
    fila.metric("Ráfaga máxima", fmt(prox(raf).median(axis=1).max(), 0, "km/h") if not raf.empty else "—", border=True)
    if pron["pp"] is not None:
        ll = prox(pron["pp"]).sum().values
        q10, q50, q90 = np.percentile(ll, [10, 50, 90])
        fila.metric("Lluvia esperada", fmt(q50, 0, "mm"), f"rango {q10:.0f}–{q90:.0f} mm", delta_color="off", border=True)

    # adelanto: 24 h hacia atrás y 72 h hacia adelante
    ventana = lambda df: df[(df.index > ahora_h - pd.Timedelta(hours=24)) &  # noqa: E731
                            (df.index <= ahora_h + pd.Timedelta(hours=72))]
    fp = make_subplots(specs=[[{"secondary_y": True}]])
    if pron["pp"] is not None:
        q = F.percentiles(ventana(pron["pp"]))
        fp.add_trace(go.Bar(x=q.index - pd.Timedelta(minutes=30), y=q.p50, width=3.6e6 * 0.85,
                            marker_color="#5AA9E6", name="lluvia esperada (mm/h)", opacity=.45),
                     secondary_y=True)
    # lluvia observada encima, más angosta y opaca, para contrastarla con la esperada
    ll_obs = observado(sitio, "precipitacion")
    if ll_obs is not None:
        ll_obs = ll_obs[ll_obs.index > ahora_h - pd.Timedelta(hours=24)]
        fp.add_trace(go.Bar(x=ll_obs.index - pd.Timedelta(minutes=30), y=ll_obs.values, width=3.6e6 * 0.5,
                            marker_color="#2E77B8", name="lluvia observada (mm/h)", opacity=.9),
                     secondary_y=True)
    tv = ventana(temp).median(axis=1)
    fp.add_trace(go.Scatter(x=tv.index, y=tv.values, line=dict(color="#FF7A5C", width=3),
                            name="temperatura pronosticada (°C)"), secondary_y=False)
    o = observado(sitio, "temperatura")
    if o is not None:
        o = o[o.index > ahora_h - pd.Timedelta(hours=24)]
        fp.add_trace(go.Scatter(x=o.index, y=o.values, line=dict(color=NEGRO, width=2.4),
                                name="temperatura observada (°C)"), secondary_y=False)
    linea_ahora(fp, pd.Timestamp(ahora))
    fp.update_yaxes(title_text="°C", secondary_y=False)
    tope = float(q.p50.max()) if pron["pp"] is not None and len(q) else 1.0
    if ll_obs is not None and len(ll_obs):
        tope = max(tope, float(ll_obs.max()))
    fp.update_yaxes(title_text="mm/h", secondary_y=True, showgrid=False, tickmode="auto",
                    range=[0, max(tope, 1.0) * 2.2])  # la lluvia queda en la mitad de abajo
    fp.update_layout(title=f"Ayer, hoy y los próximos 3 días · {sitio['nombre']}", height=330,
                     margin=dict(l=10, r=10, t=45, b=10), hovermode="x unified", bargap=0, barmode="overlay",
                     legend=dict(orientation="h", y=-0.25, yanchor="top"))
    fp.update_xaxes(**EJE_T)
    C.grafico(fp, "ayer_hoy_3dias", key="adelanto")
    st.caption("El sitio se cambia arriba, en «Sitio». La línea punteada roja marca la hora actual.")

# --- qué se puede hacer: rejilla de tres columnas y dos filas, numerada
st.subheader("Qué puedes hacer aquí", icon=":material/explore:", anchor=False)
for inicio in range(0, len(TARJETAS), 3):
    trozo = TARJETAS[inicio:inicio + 3]
    for columna, (numero, (nombre, archivo, icono, texto)) in zip(
            st.columns(3, gap="medium"), enumerate(trozo, start=inicio + 1)):
        with columna.container(border=True, height=255):
            st.markdown(
                f'<div style="font-family:Barlow Condensed,sans-serif;font-size:.8rem;letter-spacing:.18em;'
                f'color:#FF7A1A">{numero:02d}</div>'
                f'<div style="font-family:Barlow Condensed,sans-serif;font-size:1.22rem;font-weight:700;'
                f'letter-spacing:.05em;text-transform:uppercase;margin:.05rem 0 .35rem">{nombre}</div>',
                unsafe_allow_html=True)
            st.caption(texto)
            st.page_link(f"app_pages/{archivo}.py", label="Abrir", icon=icono, width="stretch")

# --- cómo funciona
st.subheader("Cómo funciona", icon=":material/settings_suggest:", anchor=False)
col_red, col_pasos = st.columns([5, 6], gap="large")
with col_red:
    fred = go.Figure()
    # dos fuentes: las estaciones VIPNet (DGA) y el METAR del aeropuerto, más grande
    for fuente, nombre, color, tam in [("vipnet", "VIPNet (DGA)", "#4FC3F7", 9),
                                       ("metar", "Aeropuerto (METAR)", "#FF7043", 14)]:
        ss = [x for x in F.SITIOS if x["fuente"] == fuente]
        fred.add_trace(go.Scattermap(lat=[x["lat"] for x in ss], lon=[x["lon"] for x in ss], mode="markers",
                                     marker=dict(size=tam, color=color), name=nombre,
                                     text=[f"{x['nombre']} ({x['comuna']})" for x in ss],
                                     hovertemplate="%{text}<extra></extra>"))
    fred.update_layout(map=C.mapa(zoom=6.6), margin=dict(l=0, r=0, t=0, b=0), height=420,
                       legend=dict(orientation="h", x=.01, y=.01, xanchor="left", yanchor="bottom",
                                   bgcolor="rgba(0,0,0,.55)", font=dict(color="white", size=11),
                                   itemclick=False, itemdoubleclick=False))
    C.grafico(fred, "red_estaciones", key="mapa_red", boton="resetViewMap")
    st.caption(f"La red: {len(VIP)} estaciones VIPNet y el aeropuerto La Araucanía. "
               f"Mapa base: {C.credito_mapa()}.")
with col_pasos:
    for n, titulo, texto in [
        ("1", "Observa", f"Cada hora se leen las {len(VIP)} estaciones de la red VIPNet (DGA/MOP) de la región, "
                         f"que miden cada 30 minutos lluvia ({N_VIP['precipitacion']}), temperatura "
                         f"({N_VIP['temperatura']}), humedad ({N_VIP['humedad']}) y viento ({N_VIP['viento']}), "
                         "y el reporte METAR del aeropuerto La Araucanía, la única fuente pública de ráfagas, "
                         "dirección del viento y presión."),
        ("2", "Pronostica", "Una GitHub Action baja cada hora, para cada sitio, el pronóstico de 7 modelos "
                            "globales (GFS, IFS, ICON, GEM, GSM, UM y ARPEGE) y, por celdas de 0,5°, el de "
                            "143 miembros de ensamble de cuatro centros, que dan la banda de incertidumbre."),
        ("3", "Compara", "Lo ya ocurrido se contrasta con lo que cada modelo pronosticó para esas mismas "
                         "horas: sesgo, error medio y correlación, para saber en quién confiar esta semana."),
    ]:
        st.markdown(
            f'<div style="display:flex;gap:1rem;align-items:flex-start;margin-bottom:1.1rem">'
            f'<div style="flex:0 0 2.4rem;height:2.4rem;border-radius:50%;background:linear-gradient(135deg,#FF7A1A,#FF3D2E);color:#14110E;'
            f'font-weight:800;display:flex;align-items:center;justify-content:center">{n}</div>'
            f'<div><div style="font-weight:700;font-size:1.05rem">{titulo}</div>'
            f'<div style="color:#B9C0C9;line-height:1.5">{texto}</div></div></div>', unsafe_allow_html=True)

# --- fuentes y advertencias
st.subheader("Fuentes y advertencias", icon=":material/fact_check:", anchor=False)
col_f, col_c = st.columns([7, 5], gap="large")
col_f.markdown(f"""
| Fuente | Qué aporta | Frecuencia |
|---|---|---|
| [VIPNet](https://vipnet.mop.gob.cl) (DGA/MOP) | lluvia ({N_VIP['precipitacion']} estaciones), temperatura ({N_VIP['temperatura']}), humedad ({N_VIP['humedad']}) y viento ({N_VIP['viento']}) | 30 min |
| [METAR SCQP](https://aviationweather.gov) (aeropuerto La Araucanía, NOAA AWC) | temperatura, humedad, viento, ráfaga, dirección, presión QNH | 1 h |
| [Open-Meteo](https://open-meteo.com) | GFS (NOAA), IFS (ECMWF), ICON (DWD), GEM (Canadá), GSM (JMA), UM (UK Met Office), ARPEGE (Météo-France) | 1 h |
| [Open-Meteo Ensemble](https://open-meteo.com/en/docs/ensemble-api) | GEFS (31) + IFS-ENS (51) + ICON-EPS (40) + GEPS (21) = 143 miembros | 1 h |
| Esri World Imagery · [OpenStreetMap](https://www.openstreetmap.org/copyright) | mapa base: satélite o calles | — |
| [BCN](https://www.bcn.cl/siit/mapas_vectoriales) (división político-administrativa) | límites comunales | — |
""")
col_c.markdown("""
- Datos observados **preliminares**, sin control de calidad.
- Se descartan los valores físicamente imposibles y los sensores que informan datos fijos o nulos.
- El viento de VIPNet es la media de lecturas instantáneas cada 30 min; el del METAR, la media de 10 min.
- Los METAR informan ráfaga solo cuando es significativa.
- El super-ensamble se calcula por celdas de 0,5°: las estaciones cercanas comparten la misma banda.
- La presión del METAR es QNH, equivalente en la práctica a la presión al nivel del mar.
- Los días pasados de Open-Meteo son pronósticos de corto plazo, no reanálisis; parte del error medido es de
  representatividad (punto de grilla contra estación).
- Es una herramienta de divulgación: **no reemplaza los avisos de SENAPRED ni de la DMC**.
""")

# --- procedencia de los datos mostrados
st.space("medium")
st.caption(f"Consultado el {ahora:%d/%m/%Y %H:%M} (hora de Chile) · pronóstico: "
           f"{origen_pron or 'no disponible'}.")
for v in C.VARS_VIPNET:
    avisos.extend(C.vipnet_seguro(v)[1])
if metar.empty:
    avisos.append("METAR SCQP: sin datos")
if avisos:
    with st.expander("Avisos de descarga"):
        st.write("\n".join(f"- {a}" for a in sorted(set(avisos))))
