"""¿Qué modelo acierta en cada zona? Habilidad de los 7 modelos contra lo observado,
estación por estación, en dos vistas: por zona (costa, valle, cordillera) y como campo
interpolado sobre el mapa.

Dos decisiones que hacen la diferencia entre un mapa honesto y uno bonito:

* el bootstrap remuestrea **días**, no horas: dos horas seguidas no son dos observaciones
  independientes, y con 7 días de ventana eso cambia por completo el ancho del intervalo;
* en la vista por zona cada estación manda sólo en su polígono de Voronoi, sin inventar
  valores entre estaciones; cuando el ganador no es concluyente, la celda va en gris.

El campo interpolado (IDW) se ofrece aparte y con su advertencia: la red de estaciones
tiene un espaciado parecido al de la grilla de los modelos, así que el suavizado no
agrega información, sólo la hace más legible.
"""
import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import comun as C
import fuentes as F

LEAFLET = "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist"
NORTE, SUR = float(F.GRILLA_LAT[0]), float(F.GRILLA_LAT[-1])
OESTE, ESTE = float(F.GRILLA_LON[0]), float(F.GRILLA_LON[-1])
PASO = 0.04          # resolución del campo interpolado
RADIO_KM = 70.0       # más lejos de la estación más cercana no se pinta: sería inventar
GRIS = "#9aa4b0"      # celda sin diferencia clara entre modelos
SEGURO = 0.6          # probabilidad mínima de ser el mejor para pintarlo con su color
ZONAS = ("costa", "valle", "cordillera")
COLORES_ERROR = ["#FFF1D6", "#FFC46B", "#FF8A2B", "#E8501C", "#9C1B07"]  # ceniza -> brasa -> ascua


# ------------------------------------------------------------------ estadística
def habilidad_estaciones(habilidad):
    """MAE por estación y modelo, y con qué probabilidad cada modelo es el mejor de esa estación.

    El bootstrap remuestrea los días de esa estación: es la unidad que sí es independiente.
    """
    rng = np.random.default_rng(20261123)
    total = habilidad.groupby(["sitio", "grupo", "lat", "lon", "modelo"], as_index=False).agg(
        err=("err", "sum"), n=("n", "sum"))
    total["mae"] = total.err / total.n
    filas = []
    for sid, trozo in habilidad.groupby("sitio"):
        diario = trozo.pivot_table(index="dia", columns="modelo", values="mae")
        valores = diario.to_numpy(dtype=float)
        valores = valores[np.isfinite(valores).all(axis=1)]
        if len(valores) < 3:
            continue
        indice = rng.integers(0, len(valores), size=(C.SKILL_BOOTSTRAP, len(valores)))
        muestras = valores[indice].mean(axis=1)
        gana = pd.Series(diario.columns.to_numpy()[muestras.argmin(axis=1)]).value_counts(normalize=True)
        filas.append(dict(sitio=sid, mejor=gana.index[0], p_mejor=float(gana.iloc[0])))
    if not filas:
        return total.assign(mejor=None, p_mejor=np.nan)
    return total.merge(pd.DataFrame(filas), on="sitio", how="left")


def tabla_zonas(por_estacion):
    """MAE medio por zona y modelo, con el intervalo del ganador (bootstrap de estaciones)."""
    ancho = por_estacion.pivot_table(index="sitio", columns="modelo", values="mae")
    grupos = por_estacion.groupby("sitio")["grupo"].first()
    rng = np.random.default_rng(7)
    filas = []
    for zona in ZONAS:
        sub = ancho.loc[ancho.index.intersection(grupos.index[grupos == zona])]
        if sub.empty:
            continue
        matriz = sub.to_numpy(dtype=float)
        medias = np.nanmean(matriz, axis=0)
        indice = rng.integers(0, len(matriz), size=(C.SKILL_BOOTSTRAP, len(matriz)))
        muestras = np.nanmean(matriz[indice], axis=1)
        k = int(np.nanargmin(medias))
        bajo, alto = np.nanpercentile(muestras[:, k], [2.5, 97.5])
        fila = {"Zona": zona.capitalize(), "Estaciones": len(sub)}
        fila |= {m: medias[j] for j, m in enumerate(ancho.columns)}
        fila["Gana"] = F.MODELOS[ancho.columns[k]][0]
        fila["IC 95 %"] = f"{bajo:.2f} – {alto:.2f}"
        filas.append(fila)
    return pd.DataFrame(filas), ancho, grupos


# ------------------------------------------------------------------ geometría
def distancia_km(lat0, lon0, lat, lon):
    """Equirectangular local: sobra para 2° de extensión y evita otra dependencia."""
    return 111.32 * np.hypot(lat - lat0, (lon - lon0) * np.cos(np.deg2rad(lat0)))


def campo_idw(lat, lon, valores, radio=RADIO_KM, potencia=2.0):
    """Malla regular con la interpolación inversa de la distancia; NaN fuera del radio."""
    malla_lon = np.arange(OESTE, ESTE + PASO / 2, PASO)
    malla_lat = np.arange(NORTE, SUR - PASO / 2, -PASO)
    lon2, lat2 = np.meshgrid(malla_lon, malla_lat)
    d = distancia_km(lat[None, None, :], lon[None, None, :], lat2[..., None], lon2[..., None])
    with np.errstate(divide="ignore"):
        peso = np.where(d < radio, 1.0 / np.power(d, potencia), 0.0)
    suma = peso.sum(axis=-1)
    rejilla = np.where(suma > 0, (peso * valores[None, None, :]).sum(axis=-1) / np.where(suma > 0, suma, 1), np.nan)
    return malla_lat, malla_lon, rejilla


def _recorta(poly, a, b, c):
    """Sutherland-Hodgman: deja la parte del polígono convexo donde a*x + b*y <= c."""
    salida = []
    for k in range(len(poly)):
        p, q = poly[k], poly[(k + 1) % len(poly)]
        fp, fq = a * p[0] + b * p[1] - c, a * q[0] + b * q[1] - c
        if fp <= 0:
            salida.append(p)
        if (fp <= 0) != (fq <= 0):
            t = fp / (fp - fq)
            salida.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return salida


def celdas_voronoi(lat, lon):
    """Polígono de Voronoi de cada punto, recortado a la caja de la región.

    Se calcula en coordenadas equirectangulares para que la bisectriz no se deforme con la latitud.
    """
    cos = float(np.cos(np.deg2rad(np.mean(lat))))
    caja = [(OESTE * cos, SUR), (ESTE * cos, SUR), (ESTE * cos, NORTE), (OESTE * cos, NORTE)]
    salida = []
    for i in range(len(lat)):
        x, y = lon[i] * cos, lat[i]
        poly = caja
        for j in range(len(lat)):
            if j == i:
                continue
            x2, y2 = lon[j] * cos, lat[j]
            poly = _recorta(poly, 2 * (x2 - x), 2 * (y2 - y), x2**2 - x**2 + y2**2 - y**2)
            if not poly:
                break
        salida.append([(float(yy), float(xx / cos)) for xx, yy in poly])
    return salida


# ------------------------------------------------------------------ datos del mapa
def rgba(hexa):
    """'#RRGGBB' o '#RRGGBBAA' -> [r, g, b, a]. El canvas pinta con listas, no con strings."""
    h = hexa.lstrip("#")
    return [int(h[k:k + 2], 16) for k in (0, 2, 4)] + [int(h[6:8], 16) if len(h) == 8 else 255]


def escala_de(valores):
    """Escala secuencial ajustada al rango del error (5 tramos)."""
    limpio = valores[np.isfinite(valores)]
    bajo, alto = float(limpio.min()), float(limpio.max())
    alto = alto if alto > bajo else bajo + 1.0
    return [(round(bajo + (alto - bajo) * k / (len(COLORES_ERROR) - 1), 3), COLORES_ERROR[k])
            for k in range(len(COLORES_ERROR))]


def leyenda_gradiente(escala, unidad):
    """Barra de color con marcas, como la de los mapas de superficie."""
    lims = [v for v, _ in escala]
    pos = lambda v: 100 * (v - lims[0]) / (lims[-1] - lims[0])  # noqa: E731
    pasos = ", ".join(f"{h} {pos(v):.1f}%" for v, h in escala)
    marcas = "".join(f'<span style="position:absolute;left:{pos(v):.1f}%;transform:translateX(-50%)">{v:g}</span>'
                     for v in lims[::2])
    return (f'<div style="width:220px;font-size:11px"><div style="height:9px;border-radius:3px;'
            f'background:linear-gradient(90deg,{pasos})"></div>'
            f'<div style="position:relative;height:14px;margin-top:2px">{marcas}</div>'
            f'<div style="text-align:right">{unidad}</div></div>')


def leyenda_categorica(modelos, notas):
    filas = "".join(f'<div><i style="background:{F.MODELOS[m][2]}"></i>{C.nombre_modelo(m)}</div>' for m in modelos)
    filas += f'<div><i style="background:{GRIS}"></i>{notas}</div>'
    return f'<div class="leyenda">{filas}</div>'


def _detalle(serie, unidad, dec):
    """Los tres mejores modelos de esa estación, para el tooltip."""
    orden = serie.dropna().sort_values().head(3)
    return " · ".join(f"{F.MODELOS[m][0]} {v:.{dec}f}" for m, v in orden.items())


def datos_zonas(por_estacion, variable):
    """Celdas de Voronoi coloreadas por el modelo que gana en cada estación."""
    dec = F.VARIABLES[variable]["decimales"] + 1
    ancho = por_estacion.pivot_table(index="sitio", columns="modelo", values="mae")
    ancho = ancho[ancho.mean().sort_values().index]
    info = por_estacion.drop_duplicates("sitio").set_index("sitio")
    ancho = ancho.loc[ancho.index.intersection(info.index)]
    lat = info.loc[ancho.index, "lat"].to_numpy(float)
    lon = info.loc[ancho.index, "lon"].to_numpy(float)
    poligonos = celdas_voronoi(lat, lon)

    celdas, estaciones, usados = [], [], []
    for k, sid in enumerate(ancho.index):
        fila = info.loc[sid]
        nombre, grupo = F.SITIO[sid]["nombre"], fila["grupo"]
        mejor, p = fila["mejor"], float(fila["p_mejor"]) if pd.notna(fila["p_mejor"]) else 0.0
        seguro = p >= SEGURO and mejor in F.MODELOS
        color = F.MODELOS[mejor][2] if seguro else GRIS
        if seguro and mejor not in usados:
            usados.append(mejor)
        tip = (f"<b>{nombre}</b> · {grupo}<br>mejor: {F.MODELOS[mejor][0] if seguro else 'sin diferencia clara'}"
               f" ({p:.0%} de las remuestras)<br>{_detalle(ancho.loc[sid], F.VARIABLES[variable]['unidad'], dec)}")
        celdas.append({"type": "Feature", "properties": {"color": color, "tapa": 0.5 if seguro else 0.22, "tip": tip},
                       "geometry": {"type": "Polygon", "coordinates": [[[lo, la] for la, lo in poligonos[k]]]}})
        estaciones.append({"lat": float(lat[k]), "lon": float(lon[k]), "tip": tip})

    usados = sorted(usados, key=list(F.MODELOS).index)
    return dict(modo="zonas", celdas=celdas, valores=None, estaciones=estaciones,
                leyenda=leyenda_categorica(usados, "sin diferencia clara"),
                titulo=f"Habilidad por estación · {F.VARIABLES[variable]['nombre']}",
                subtitulo="cada estación manda en su polígono · color = modelo con menor MAE")


def datos_campo(por_estacion, variable, modelo):
    """Campo interpolado (IDW) del MAE del modelo elegido."""
    dec = F.VARIABLES[variable]["decimales"] + 1
    ancho = por_estacion.pivot_table(index="sitio", columns="modelo", values="mae")
    info = por_estacion.drop_duplicates("sitio").set_index("sitio")
    comunes = ancho.index.intersection(info.index)
    ancho, info = ancho.loc[comunes], info.loc[comunes]
    lat = info["lat"].to_numpy(float)
    lon = info["lon"].to_numpy(float)
    valores = ancho[modelo].to_numpy(float)
    vale = np.isfinite(valores)
    if vale.sum() < 4:
        return None
    malla_lat, malla_lon, rejilla = campo_idw(lat[vale], lon[vale], valores[vale])
    escala = escala_de(rejilla)

    estaciones = []
    for sid in ancho.index:
        fila = info.loc[sid]
        estaciones.append({
            "lat": float(fila["lat"]), "lon": float(fila["lon"]),
            "tip": (f"<b>{F.SITIO[sid]['nombre']}</b> · {fila['grupo']}<br>"
                    f"MAE {F.MODELOS[modelo][0]}: {ancho.loc[sid, modelo]:.{dec}f} "
                    f"{F.VARIABLES[variable]['unidad']}<br>{_detalle(ancho.loc[sid], '', dec)}")})
    plana = [None if not np.isfinite(v) else round(float(v), 3) for v in rejilla.ravel()]
    return dict(modo="campo", celdas=[], valores=plana, nx=len(malla_lon), ny=len(malla_lat),
                estaciones=estaciones, escala=[[v, rgba(h)] for v, h in escala], opacidad=0.72,
                leyenda=leyenda_gradiente(escala, f"MAE ({F.VARIABLES[variable]['unidad']})"),
                titulo=f"MAE de {C.nombre_modelo(modelo)} · {F.VARIABLES[variable]['nombre']}",
                subtitulo=f"interpolado (IDW) a {PASO:g}° · se oculta a más de {RADIO_KM:g} km de una estación")


# ------------------------------------------------------------------ HTML
PAGINA = """<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="__LEAFLET__/leaflet.css">
<script src="__LEAFLET__/leaflet.js"></script>
<style>
html,body{margin:0;overflow:hidden;font-family:"Source Sans Pro",sans-serif;color:#E9E6E1}
#m{width:100%;height:100vh;background:#11141A}
.caja{background:rgba(16,19,24,.88);color:#E9E6E1;border:1px solid rgba(255,255,255,.12);border-radius:8px;padding:6px 10px;font-size:12px;line-height:1.45}
.titulo{font-size:13px;font-weight:700;margin-bottom:2px}
.leyenda{display:flex;flex-direction:column;gap:2px}
.leyenda i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:6px;vertical-align:-1px}
</style></head><body>
<div id="m"></div>
<script>
const D = __DATOS__;
const B = L.latLngBounds([[D.sur, D.oeste], [D.norte, D.este]]);
const m = L.map("m", {zoomSnap: 0, maxBounds: B, maxBoundsViscosity: 1});
L.tileLayer(D.teselas, {attribution: D.credito + " · límites: BCN · modelos: Open-Meteo", maxZoom: 13}).addTo(m);
m.fitBounds(B, {animate: false});
new ResizeObserver(() => { m.invalidateSize(); m.fitBounds(B, {animate: false}); }).observe(document.getElementById("m"));

L.geoJSON(D.comunas, {style: {color: D.linea, weight: 1, opacity: .7, fill: false}, interactive: false}).addTo(m);

if (D.celdas.length) {
  L.geoJSON({type: "FeatureCollection", features: D.celdas}, {
    style: f => ({color: "rgba(255,255,255,.45)", weight: 1, fillColor: f.properties.color,
                  fillOpacity: f.properties.tapa}),
    onEachFeature: (f, l) => l.bindTooltip(f.properties.tip, {sticky: true})
  }).addTo(m);
}

if (D.valores) {
  const S = 8, W = (D.nx - 1) * S + 1, H = (D.ny - 1) * S + 1;
  const cv = document.createElement("canvas"); cv.width = W; cv.height = H;
  const cx = cv.getContext("2d"), img = cx.createImageData(W, H);
  function aRgba(c) {  // acepta [r,g,b,a] o "#RRGGBB" / "#RRGGBBAA"
    if (Array.isArray(c)) return c;
    const h = String(c).replace("#", "");
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16),
            h.length > 6 ? parseInt(h.slice(6, 8), 16) : 255];
  }
  const E = D.escala.map(([v, c]) => [v, aRgba(c)]);
  function color(v) {
    if (v === null || isNaN(v)) return [0, 0, 0, 0];
    if (v <= E[0][0]) return E[0][1];
    for (let k = 1; k < E.length; k++) if (v <= E[k][0]) {
      const f = (v - E[k - 1][0]) / (E[k][0] - E[k - 1][0]);
      return E[k][1].map((c, j) => E[k - 1][1][j] + f * (c - E[k - 1][1][j]));
    }
    return E[E.length - 1][1];
  }
  for (let py = 0; py < H; py++) {
    const gy = py / S, y0 = Math.floor(gy), y1 = Math.min(y0 + 1, D.ny - 1), fy = gy - y0;
    for (let px = 0; px < W; px++) {
      const gx = px / S, x0 = Math.floor(gx), x1 = Math.min(x0 + 1, D.nx - 1), fx = gx - x0;
      const a = D.valores[y0 * D.nx + x0], b = D.valores[y0 * D.nx + x1],
            c = D.valores[y1 * D.nx + x0], d = D.valores[y1 * D.nx + x1];
      const v = (a === null || b === null || c === null || d === null) ? null :
        (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy;
      img.data.set(color(v), (py * W + px) * 4);
    }
  }
  cx.putImageData(img, 0, 0);
  L.imageOverlay(cv.toDataURL(), B, {opacity: D.opacidad}).addTo(m);
}

D.estaciones.forEach(e => L.circleMarker([e.lat, e.lon], {radius: 4, color: "#fff", weight: 1.5,
  fillColor: "#111", fillOpacity: .85}).bindTooltip(e.tip, {sticky: true}).addTo(m));

const info = L.control({position: "topright"});
info.onAdd = () => {
  const d = L.DomUtil.create("div", "caja");
  d.innerHTML = '<div class="titulo">' + D.titulo + "</div>" + D.subtitulo;
  return d;
};
info.addTo(m);
const ley = L.control({position: "bottomleft"});
ley.onAdd = () => { const d = L.DomUtil.create("div", "caja"); d.innerHTML = D.leyenda; return d; };
ley.addTo(m);
</script></body></html>"""


def html_mapa(datos):
    base = C.BASES[C.base_actual()]
    datos = datos | dict(sur=SUR, norte=NORTE, oeste=OESTE, este=ESTE, teselas=base["teselas"],
                         credito=base["credito"], linea=base["linea"], comunas=C.COMUNAS)
    return (PAGINA.replace("__LEAFLET__", LEAFLET)
            .replace("__DATOS__", json.dumps(datos, ensure_ascii=False, default=float)))


# ------------------------------------------------------------------ página
var = st.segmented_control("Variable", C.SKILL_VARS, default="temperatura", required=True,
                           format_func=lambda k: F.VARIABLES[k]["nombre"], key="skill_var")
V = F.VARIABLES[var]

habilidad = C.carga_habilidad(var)
if habilidad.empty:
    st.info(icon=":material/sensors_off:", body="No hay horas en común entre pronóstico y observación "
            "para esta variable. Prueba con otra o vuelve más tarde.")
    st.stop()

por_estacion = habilidad_estaciones(habilidad)
tabla, ancho, grupos = tabla_zonas(por_estacion)
dias, horas = habilidad.dia.nunique(), int(habilidad.n.max())
st.caption(f"{ancho.shape[0]} estaciones · {dias} días · {horas} h por día · ventana publicada de "
           f"{F.DIAS_PUBLICADOS} días. Métricas sólo sobre horas ya ocurridas.")

vista = st.segmented_control("Vista", ["Por zona", "Campo interpolado"], default="Por zona",
                             required=True, key="vista_skill")
if vista == "Por zona":
    datos = datos_zonas(por_estacion, var)
else:
    orden = list(ancho.mean().sort_values().index)
    modelo = st.selectbox("Modelo", orden, format_func=C.nombre_modelo, key="skill_modelo")
    datos = datos_campo(por_estacion, var, modelo)
    if datos is None:
        st.info(icon=":material/sensors_off:", body="Muy pocas estaciones con dato para interpolar.")
        st.stop()

st.iframe(html_mapa(datos), height=620)

# ------------------------------------------------------------------ tabla y gráfico
dec = V["decimales"] + 1
st.markdown(f"**¿Qué modelo falla menos en cada zona?** MAE contra lo observado en las horas ya ocurridas. "
            f"El intervalo del ganador sale de remuestrear estaciones y días, no horas.")
columnas = {m: F.MODELOS[m][0] for m in ancho.columns}
vista_tabla = tabla.rename(columns=columnas)
st.dataframe(
    vista_tabla, hide_index=True, width="stretch",
    column_config={F.MODELOS[m][0]: st.column_config.NumberColumn(format=f"%.{dec}f") for m in ancho.columns}
    | {"Estaciones": st.column_config.NumberColumn(format="%d")})

fig = go.Figure()
for zona in tabla.Zona:
    fila = tabla[tabla.Zona == zona].iloc[0]
    fig.add_trace(go.Bar(x=[F.MODELOS[m][0] for m in ancho.columns],
                         y=[fila[m] for m in ancho.columns], name=zona))
fig.update_layout(barmode="group", title=f"MAE medio por zona y modelo ({V['unidad']}) · menor es mejor",
                  height=360, margin=dict(l=10, r=10, t=50, b=10), yaxis_title=V["unidad"],
                  legend=dict(orientation="h", y=-0.2, yanchor="top"))
C.grafico(fig, f"habilidad_{var}")

st.caption("Cada estación manda sólo en su polígono: entre estaciones no se inventan valores. El gris es "
           "«los modelos no se distinguen» (< 60 % de las remuestras). La red tiene un espaciado parecido "
           "al de la grilla de los modelos (~25 km), así que el campo interpolado suaviza pero no agrega "
           "información nueva; y La Araucanía tiene gradientes fuertes de relieve, que la interpolación "
           "por distancia no conoce. Para conclusiones estables hace falta acumular más que "
           f"{F.DIAS_PUBLICADOS} días.")
