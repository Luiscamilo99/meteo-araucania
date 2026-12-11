# Meteo Araucanía

Monitor meteorológico de la Región de La Araucanía.

App Streamlit que junta en un solo lugar lo **observado** en todas las estaciones públicas de La Araucanía
y lo **pronosticado** por 7 modelos globales y un super-ensamble de 143 miembros, para lluvia, temperatura,
humedad, viento, ráfagas, dirección del viento y presión. Sirve para ver qué viene y, sobre todo,
para **comparar modelos entre sí y contra la observación**, y para ver en qué zona acierta cada uno.

Interfaz propia: tema oscuro «humo y brasas», tipografía condensada en títulos y cifras, navegación
lateral y mapas de habilidad por estación.

Se actualiza sola y no necesita claves ni base de datos: las observaciones se descargan al abrir la app
(caché de 15 minutos) y los pronósticos los publica cada hora una GitHub Action (ver más abajo).

## Vistas

| Vista | Qué muestra |
|---|---|
| **Home** | Portada: qué es el proyecto, las condiciones de ahora, lo que viene en 24 h y los próximos 3 días, accesos a cada vista, cómo funciona, fuentes y advertencias. |
| **Comparar modelos** | Una variable a la vez en el sitio elegido: los 7 modelos, la banda p10–p90 del super-ensamble y lo observado. Debajo, una tabla con sesgo, MAE, RMSE y correlación de cada modelo en las horas ya ocurridas. La lluvia se dibuja como histograma horario. |
| **Lluvia** | Mapa satelital con el acumulado observado por estación, histograma horario (mediana y p10–p90 del ensamble contra el observado de la estación o de su comuna), acumulado y tarjetas de lluvia esperada cada 6 h con ráfaga. |
| **Meteograma** | Las 6 variables apiladas en un mismo eje de tiempo, para un modelo o la mediana de los modelos elegidos. |
| **Mapa de estaciones** | Última medición (o lluvia acumulada en las últimas N horas) de cada estación sobre imagen satelital, con los límites comunales. Al elegir una comuna el mapa se acerca a ella, la resalta y la tabla muestra sus estaciones (o la más cercana, si no tiene). |
| **Mapas de superficie** | *Viento y campos*: el viento de 10 m de un modelo (o la mediana de los 7) animado con partículas ([leaflet-velocity](https://github.com/onaci/leaflet-velocity)) sobre un fondo de viento, ráfaga, temperatura, presión o lluvia. El mapa recibe todas las horas de una vez y se recorre en el navegador (barra de tiempo y ▶), sin recargar la página; el cuadro tiene la proporción de la grilla y no se sale de ella. En las horas pasadas, las estaciones se pintan con lo observado en la misma escala, para compararlas con el modelo. *Rosas de viento*: la rosa de cada modelo junto a la del METAR en las mismas horas (o las de los próximos días), con dirección predominante, velocidad media y error medio de dirección. |
| **¿Qué modelo acierta?** | Habilidad de los 7 modelos contra lo observado, estación por estación, en las horas ya ocurridas. Dos vistas: por zona, con cada estación mandando sólo en su polígono de Voronoi (sin inventar valores entre estaciones) y en gris cuando los modelos no se distinguen; o campo interpolado (IDW) del MAE de un modelo, oculto a más de 70 km de una estación. Debajo, MAE por zona (costa, valle, cordillera) con intervalo del ganador, calculado remuestreando días y estaciones —no horas— porque las horas seguidas están correlacionadas. |

Cada gráfico tiene debajo los botones **PNG** y **PDF** para guardarlo: PNG a doble resolución o PDF
vectorial, con fondo blanco y la fuente de los datos. La imagen se genera al hacer clic (tarda 2–4 s)
con [Kaleido](https://github.com/plotly/Kaleido), que usa Chrome: en Streamlit Cloud lo instala
`packages.txt` (`chromium`); en tu computador basta con tener Chrome o Chromium.

Los modelos se consultan en las coordenadas del sitio elegido arriba, en «Sitio» (se puede escribir
para buscar entre las 72 estaciones, por nombre o por comuna). Todos los mapas dibujan los límites de
las 32 comunas de la región, sobre imagen satelital o sobre un mapa de calles («Mapa base»; la elección
se mantiene al cambiar de página).

## La red: 72 sitios

- **71 estaciones VIPNet** (DGA/MOP): todas las de la región que hoy entregan datos. Miden cada 30 min
  lluvia (66), temperatura (55), humedad (46) y viento (10).
- **METAR SCQP** (aeropuerto La Araucanía, Freire): la única estación de la región que publica METAR,
  y la única fuente pública de ráfagas, dirección del viento y presión. Maquehue (SCTC) ya no informa.

Control de calidad (verificado el 26/09/2026 con una semana de datos):
- Se descartan los valores fuera de rango físico (lluvia < 0 o > 40 mm en 30 min, temperatura fuera de
  −25…45 °C, etc.): por ejemplo −18 mm en Villarrica, 82 mm en media hora en Llafenco o 560 °C en Malalcahuello.
- No se usan los sensores que esa semana informaban datos fijos o nulos: pluviómetros en 0 mientras
  alrededor caían ~150 mm (Tranamán, Pailahueque, Quitratúe, Chanlelfu, Río Truful, Río Cruces ante
  Loncoche), humedad fija en 100 % (Río Huichahue, Puesco, Lago Caburgua, Gorbea, Licán Ray) o en
  35–47 % con lluvia (Río Truful) y viento fijo en 81 km/h (Quitratúe). Esas estaciones siguen en la
  red con sus demás variables; Río Cruces ante Loncoche, que solo mide lluvia, queda fuera.
- Río Cautín en Almagro y Río Trafampulli en Rinconada están en el catálogo pero no entregan datos.

## Fuentes (todas públicas)

| Fuente | Variables | Cobertura |
|---|---|---|
| [VIPNet](https://vipnet.mop.gob.cl) (DGA/MOP) | lluvia (66 estaciones), temperatura (55), humedad (46), viento (10) | toda la región, cada 30 min |
| [METAR SCQP](https://aviationweather.gov/data/api/) (aeropuerto La Araucanía, NOAA Aviation Weather Center) | temperatura, humedad, viento, ráfaga, dirección, presión QNH | aeropuerto, cada hora |
| [Open-Meteo Forecast](https://open-meteo.com/en/docs) | GFS, IFS, ICON, GEM, GSM, UM, ARPEGE | 1–7 días atrás y 1–7 días hacia adelante |
| [Open-Meteo Ensemble](https://open-meteo.com/en/docs/ensemble-api) | GEFS (31) + IFS-ENS (51) + ICON-EPS (40) + GEPS (21) | ídem |
| Esri World Imagery | imagen satelital de los mapas y de la portada | — |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) (© colaboradores de OpenStreetMap) | mapa base de calles | — |
| [BCN](https://www.bcn.cl/siit/mapas_vectoriales) (división político-administrativa, vía [chile-geojson](https://github.com/caracena/chile-geojson)) | límites comunales (`static/comunas_araucania.geojson`, simplificados a ~400 m) | — |

Advertencias:
- Observaciones preliminares, sin control de calidad oficial (solo el filtro descrito arriba).
- El viento de VIPNet es la media horaria de lecturas instantáneas cada 30 min: es más ruidoso que el del METAR.
- Los METAR informan ráfaga solo cuando es significativa.
- Los días pasados de Open-Meteo son pronósticos de corto plazo de corridas recientes, no reanálisis;
  la verificación compara un punto de grilla con una estación, así que incluye error de representatividad.
- El super-ensamble se calcula por celdas de 0,5° (ver abajo): estaciones cercanas comparten la misma banda.
- Es una herramienta de divulgación: no reemplaza los avisos de SENAPRED ni de la DMC.
- Open-Meteo es gratuito para uso no comercial.
- Los mapas de superficie usan una grilla de 0,2° (~20 km): no resuelven valles ni lagos, y la cordillera
  queda suavizada. La dirección del viento observada solo existe en el aeropuerto (METAR); las estaciones
  VIPNet miden la velocidad pero no la dirección. El METAR informa como «variable» (VRB) el viento débil
  sin dirección definida: en las rosas cuenta junto con la calma.

## Cómo se actualizan los pronósticos

Open-Meteo gratuito limita las consultas por dirección IP (5000 por hora, 10 000 por día) y la IP de
Streamlit Community Cloud es compartida con muchas otras apps: consultado desde ahí suele responder
`429 Too Many Requests`. Por eso:

1. La GitHub Action [`pronosticos.yml`](.github/workflows/pronosticos.yml) corre cada hora (minuto 17),
   ejecuta `actualiza_pronosticos.py` (7 días atrás y 7 adelante) y publica 4 archivos parquet más
   `meta.json` en la rama [`datos`](../../tree/datos). La rama se reescribe en cada corrida, sin
   historial, así el repositorio no crece.
2. La app lee esa copia. Si falta o tiene más de 3 horas, consulta Open-Meteo en vivo (con reintentos);
   si tampoco responde, muestra un aviso y sigue mostrando las observaciones.

Con 72 sitios hay que cuidar la cuota. Open-Meteo cuenta cada miembro del ensamble como una variable,
así que el super-ensamble de un sitio (143 miembros × 6 variables × 14 días) pesa unas 85 consultas:
pedirlo en los 72 sitios agota el límite horario en una sola corrida. Por eso:

- Los **7 modelos** se piden en las coordenadas de **cada estación** (~5 consultas por sitio).
- El **super-ensamble** se pide una vez por **celda de 0,5°** (el tamaño de sus grillas), en la estación
  más cercana al centro de la celda: 19 nodos en vez de 72 (`NODO` en `fuentes.py`).
- Open-Meteo acepta varias coordenadas en una misma consulta: se piden lotes de 8 puntos.

Una corrida tarda unos 3 minutos: los lotes del ensamble van de a uno, separados por un minuto, para
no pasar el límite de 600 consultas por minuto.

Al final se baja la **grilla de los mapas de superficie** (`F.grilla`): los 7 modelos en 11 × 15 puntos
cada 0,2° (de 37,6° a 39,6° S y de 73,6° a 70,8° O), 1 día atrás y 5 adelante, en lotes de 20 puntos
(~330 consultas en total). Se guarda en `grilla.parquet`; si falla, se publica el resto igual y la app
intenta la grilla en vivo.

Para forzar una actualización: pestaña *Actions* → *Actualizar pronósticos* → *Run workflow*.
GitHub pausa las Actions programadas de un repositorio público tras 60 días sin actividad; si pasa,
basta reactivarla desde la misma pestaña.

## Estructura

```
app.py                     punto de entrada: st.App que mantiene la caché caliente
streamlit_app.py           navegación (st.navigation), controles y encabezado
app_pages/                 una página por vista: presentación, comparar, lluvia, meteograma, mapa, superficie
comun.py                   cargas con caché y utilidades compartidas por las páginas
fuentes.py                 descarga y ordena los datos; catálogo de variables, modelos, estaciones y nodos
actualiza_pronosticos.py   baja los pronósticos de todos los sitios (lo corre la GitHub Action)
tests/                     pruebas de humo con st.testing.AppTest
.github/workflows/         Actions: pronósticos cada hora y pruebas en cada push
.streamlit/                tema, archivos estáticos y configuración de la caché
static/                    imagen de portada (Esri World Imagery), marca y límites comunales (GeoJSON)
requirements.txt           dependencias de Python
packages.txt               dependencias del sistema en Streamlit Cloud (chromium, para exportar PNG/PDF)
```

## Velocidad

- Las cargas usan caché con `ttl` de 15 minutos y `refresh_mode="background"`: cuando una entrada
  vence, el visitante recibe al instante la versión anterior y la nueva se baja por detrás.
- `app.py` envuelve la app en `st.App` y, desde el servidor, toca esas cargas al arrancar y cada 5
  minutos, así que la caché está caliente aunque nadie haya entrado en horas. Bajar las 4 variables de
  las 71 estaciones VIPNet toma ~25 s (12 consultas en paralelo).
- Las claves de caché no dependen de los controles: siempre se pide la ventana máxima (7 días) y se
  recorta en la página.
- Solo se ejecuta la página abierta.

## Enlaces compartibles

El sitio, los días, la variable y la estación elegida quedan en la URL, así que se puede compartir una
vista exacta; por ejemplo
`/comparar?sitio=Pucón+(DGA)&variable=Precipitación&pasado=5`.

## Agregar o quitar estaciones

Editar `SITIOS` en `fuentes.py` (`vars` = variables que mide cada una; `comuna` = la comuna del
GeoJSON donde cae). El catálogo completo de VIPNet
sale de `POST https://vipnet.mop.gob.cl/v1/vipnet/estaciones` con `{"tipoEstacion": 0}`; las de
La Araucanía son las que traen `region` o `regionEstacion` igual a 9. La serie de una estación sale de
`POST https://vipnet.mop.gob.cl/v1/vipnet/estacion/valores` con
`{"codigoEstacion", "tipoEstacion", "fetchHour", "fetchDay", "hoursRange"}`
(tipos: 0 lluvia, 1 temperatura, 4 humedad, 5 viento en km/h). Los nodos del ensamble se recalculan solos.

## Correr en tu computador

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Pruebas: `cd tests && python -m pytest -q`.

Para usar una copia local de los pronósticos (por ejemplo, recién generada con
`python actualiza_pronosticos.py salida`), definir `MONITOR_DATOS=salida` antes de lanzar la app.

## Publicar

1. Crear el repositorio `Luiscamilo99/meteo-araucania` en GitHub y subir la rama `main`
   (la app lee los pronósticos de su rama `datos`; si el repositorio tiene otro nombre, cambiar `REPO`
   en `fuentes.py`).
2. En *Settings* → *Actions* → *General*, dar permiso de escritura a `GITHUB_TOKEN` y lanzar a mano
   *Actualizar pronósticos* una vez para crear la rama `datos`.
3. En [share.streamlit.io](https://share.streamlit.io): *Create app* → este repositorio, rama `main`,
   archivo `app.py` → *Deploy*.

La app se duerme tras unos días sin visitas; la Action la visita en cada corrida para mantenerla despierta.

## Licencia

Código bajo licencia [MIT](LICENSE): conserva el aviso de copyright original del proyecto en el que se
basa. La marca de esta app —la lupa con la nube, generada con `.tools/haz_marca.py`— no proviene de ese
proyecto.

Imagen de portada: Esri World Imagery (Esri, Maxar, Earthstar Geographics y la comunidad de usuarios SIG).
Los datos observados son de VIPNet (DGA/MOP) y del METAR SCQP (NOAA AWC); los pronósticos, de Open-Meteo.
