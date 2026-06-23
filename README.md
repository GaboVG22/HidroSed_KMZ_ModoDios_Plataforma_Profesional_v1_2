# HidroSed KMZ Modo DIOS Plataforma Profesional v1.4

Plataforma profesional interactiva basada en el diseño solicitado por el usuario:

- Sidebar de flujo de trabajo.
- KPIs superiores.
- Mapa Leaflet.
- Perfil longitudinal 3D con secciones.
- Lámina de agua.
- Fondo socavado.
- Gráfico de socavación por sección.
- Transporte de sedimentos.
- Morfometría.
- Metodologías hidrológicas.
- Hidrología / hidráulica / sedimentos / socavación.
- Exportables CSV.
- QA con objetivo > 8,7.

## Main file path

```text
app.py
```

## Entradas

- KMZ/KML cuenca + curvas + eje.
- KMZ/KML eje separado opcional.
- Granulometría CSV opcional.
- Secciones reales CSV opcional.

## Nota técnica

Si no se cargan secciones reales, la app usa secciones trapezoidales estimadas y marca los resultados como preliminares.


## v1.3 - Curvas topográficas de apoyo

Se agrega entrada opcional:

```text
Curvas topográficas de apoyo KMZ/KML opcional
```

Uso:
- Se visualizan en el mapa con estilo diferenciado.
- Se incorporan a cotas y perfil longitudinal.
- No reemplazan el polígono de cuenca principal.
- Si el archivo falla o no se carga, el proceso continúa sin detenerse.


## v1.4 - Revisión de 10 pasadas e incorporaciones pendientes

Se incorporó:
- Granulometría georreferenciada KMZ/KML opcional.
- Transferencia hidrológica área-altitud-distancia.
- Perfil hidráulico longitudinal para períodos de retorno.
- Informe final Markdown/HTML.
- Auditoría interna de 10 revisiones.
- QA ampliado para curvas de apoyo, granulometría, transferencia, informe y modelo 3D.

Ver archivo: `AUDITORIA_10_REVISIONES.md`.
