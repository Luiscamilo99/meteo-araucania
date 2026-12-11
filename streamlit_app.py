"""
Meteo Araucanía: monitor meteorológico de La Araucanía. Lluvia,
temperatura, humedad, viento y presión, observados (VIPNet DGA/MOP y METAR
del aeropuerto La Araucanía) y pronosticados por 7 modelos globales y un super-ensamble
de 143 miembros.

La navegación y los controles viven en la barra lateral; el área principal queda
para el contenido. Cada vista vive en app_pages/.

Se lanza con `streamlit run app.py` (app.py envuelve este script en st.App
para mantener la caché caliente); `streamlit run streamlit_app.py` también
funciona, sin ese precalentamiento.
"""
import streamlit as st

import comun as C

st.set_page_config(page_title="Meteo Araucanía · monitor meteorológico", page_icon=str(C.MARCA_ICONO),
                   layout="wide")
st.logo(str(C.MARCA), icon_image=str(C.MARCA_ICONO), size="large")
st.html(C.CSS_MAPAS)  # esquinas redondeadas y filete de los mapas
st.html(C.CSS_TEMA)   # identidad «humo y brasas»: fondo, tarjetas, títulos

INICIO = st.Page("app_pages/presentacion.py", title="Home", icon=":material/home:", default=True)
ZONA = st.Page("app_pages/zona.py", title="¿Qué modelo acierta?", icon=":material/travel_explore:")
pagina = st.navigation([
    INICIO,
    st.Page("app_pages/comparar.py", title="Comparar modelos", icon=":material/stacked_line_chart:"),
    st.Page("app_pages/lluvia.py", title="Lluvia", icon=":material/water_drop:"),
    st.Page("app_pages/meteograma.py", title="Meteograma", icon=":material/monitoring:"),
    st.Page("app_pages/mapa.py", title="Mapa de estaciones", icon=":material/map:"),
    st.Page("app_pages/superficie.py", title="Mapas de superficie", icon=":material/air:"),
    ZONA,
], position="sidebar")

# Encabezado de las vistas: título a la izquierda y el «ahora» a la derecha.
# Los controles (sitio, comuna, ajustes) los dibuja C.controles() en la barra lateral.
# El Home arma su propia portada y la vista de habilidad no depende del sitio elegido.
if pagina.title not in (INICIO.title, ZONA.title):
    col_titulo, col_ahora = st.columns([1, 2.3], gap="large", vertical_alignment="center")
    with col_titulo:
        st.title(pagina.title, icon=pagina.icon, anchor=False)
    c = C.controles()
    with col_ahora:
        C.metricas_ahora(c)
    st.space("small")

pagina.run()
