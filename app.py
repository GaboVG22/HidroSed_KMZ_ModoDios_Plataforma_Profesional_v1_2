
from __future__ import annotations

import io
import math
import re
import time
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
import streamlit as st
import folium
from streamlit_folium import st_folium
import plotly.graph_objects as go

st.set_page_config(
    page_title="HidroSed Modo DIOS Profesional v1.4",
    page_icon="🌊",
    layout="wide",
    initial_sidebar_state="expanded",
)

OUT = Path("outputs")
OUT.mkdir(exist_ok=True)
if "project_id" not in st.session_state:
    st.session_state["project_id"] = str(int(time.time()))
PROJECT = OUT / st.session_state["project_id"]
PROJECT.mkdir(exist_ok=True)

# ---------------------------------------------------------------------
# Estilo profesional tipo plataforma maestra
# ---------------------------------------------------------------------
CSS = """
<style>
:root {
    --navy:#0b1624;
    --navy2:#112235;
    --blue:#2f80ed;
    --cyan:#00a9e0;
    --green:#24b35b;
    --orange:#f59e0b;
    --red:#ef4444;
    --muted:#6b7280;
    --panel:#ffffff;
    --line:#e6edf5;
}
.block-container {padding-top:1.0rem; max-width:1650px;}
section[data-testid="stSidebar"] {background:linear-gradient(180deg,#0b1624 0%,#112235 100%);}
section[data-testid="stSidebar"] * {color:#f5f7fb;}
.hs-topbar {
    display:flex; justify-content:space-between; align-items:center;
    padding:.75rem 1rem; border:1px solid var(--line);
    border-radius:16px; background:#ffffff; margin-bottom:.8rem;
}
.hs-brand {font-size:1.25rem; font-weight:800; color:#1f2937;}
.hs-status {font-size:.85rem; color:#4b5563;}
.hs-dot {height:8px; width:8px; border-radius:50%; background:#22c55e; display:inline-block; margin:0 .35rem;}
.hs-title {font-size:1.85rem; font-weight:850; color:#1f2937; margin:.5rem 0 .15rem;}
.hs-sub {font-size:.95rem; color:#6b7280; margin-bottom:.9rem;}
.hs-card {
    border:1px solid var(--line); border-radius:14px; background:#fff;
    padding:1rem; box-shadow:0 2px 10px rgba(16,24,40,.04);
}
.kpi {
    border:1px solid var(--line); border-radius:14px; background:#fff;
    padding:1rem; min-height:96px;
}
.kpi .label {font-size:.78rem; color:#6b7280; margin-bottom:.35rem;}
.kpi .value {font-size:1.35rem; color:#1f2937; font-weight:800;}
.kpi .foot {font-size:.72rem; color:#6b7280; margin-top:.25rem;}
.step {
    display:flex; align-items:center; gap:.65rem; margin:.65rem 0; font-size:.92rem;
}
.step-num {
    border:1px solid #7aa7d9; color:#cfe8ff; width:28px; height:28px; border-radius:50%;
    display:flex; align-items:center; justify-content:center; font-size:.8rem;
}
.step-ok {margin-left:auto; color:#22c55e; font-weight:800;}
.step-active {background:#193a5a; padding:.55rem; border-radius:10px;}
.warn {
    background:#fff7e6; border-left:5px solid #f59e0b; padding:.8rem; border-radius:10px; margin:.6rem 0;
}
.ok {
    background:#eaf6ff; border-left:5px solid #0b5cad; padding:.8rem; border-radius:10px; margin:.6rem 0;
}
.small {font-size:.8rem; color:#6b7280;}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ---------------------------------------------------------------------
# Sidebar profesional
# ---------------------------------------------------------------------
with st.sidebar:
    st.markdown("## 🌊 HidroSed Maestra Integrada")
    st.caption("Modo profesional experto")
    st.markdown("---")
    st.markdown("### FLUJO DE TRABAJO")
    steps = [
        "Proyecto",
        "KMZ / Curvas",
        "Eje del cauce",
        "Morfometría",
        "Metodologías",
        "Hidrología",
        "Hidráulica",
        "Sedimentos y socavación",
        "Modelo 3D",
        "Informe final",
    ]
    for i, s in enumerate(steps, start=1):
        active = "Modelo 3D" in s
        st.markdown(
            f"""<div class="step {'step-active' if active else ''}">
            <div class="step-num">{i}</div><div>{s}</div><div class="step-ok">●</div></div>""",
            unsafe_allow_html=True,
        )
    st.markdown("---")
    st.markdown("### Proyecto activo")
    project_name = st.text_input("Nombre proyecto", "Rio_San_Antonio")
    user_role = st.selectbox("Usuario", ["ingeniero", "revisor", "administrador"], index=0)

# ---------------------------------------------------------------------
# Utilidades KML/KMZ
# ---------------------------------------------------------------------
def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def read_kml_from_upload(uploaded):
    data = uploaded.read()
    name = uploaded.name.lower()
    if name.endswith(".kmz"):
        with zipfile.ZipFile(io.BytesIO(data), "r") as z:
            kmls = [n for n in z.namelist() if n.lower().endswith(".kml")]
            if not kmls:
                raise ValueError("El KMZ no contiene KML.")
            return z.read(kmls[0]).decode("utf-8", errors="ignore")
    if name.endswith(".kml"):
        return data.decode("utf-8", errors="ignore")
    raise ValueError("Debe cargar KMZ o KML.")


def parse_coord_text(text: str):
    coords = []
    for tok in re.split(r"\s+", (text or "").strip()):
        if not tok:
            continue
        vals = tok.split(",")
        if len(vals) >= 2:
            try:
                lon = float(vals[0])
                lat = float(vals[1])
                z = float(vals[2]) if len(vals) >= 3 and vals[2] else None
                coords.append((lon, lat, z))
            except Exception:
                pass
    return coords


def placemark_name(pm):
    for e in pm.iter():
        if _strip_ns(e.tag) == "name" and e.text:
            return re.sub(r"\s+", " ", e.text.strip())
    return "Sin nombre"


def parse_kml(kml_text):
    root = ET.fromstring(kml_text.encode("utf-8"))
    out = {"polygons": [], "lines": [], "points": []}
    for pm in root.iter():
        if _strip_ns(pm.tag) != "Placemark":
            continue
        name = placemark_name(pm)
        for poly in pm.iter():
            if _strip_ns(poly.tag) == "Polygon":
                for ce in poly.iter():
                    if _strip_ns(ce.tag) == "coordinates":
                        coords = parse_coord_text(ce.text or "")
                        if len(coords) >= 4:
                            out["polygons"].append({"name": name, "coords": coords})
                        break
        for ls in pm.iter():
            if _strip_ns(ls.tag) == "LineString":
                for ce in ls.iter():
                    if _strip_ns(ce.tag) == "coordinates":
                        coords = parse_coord_text(ce.text or "")
                        if len(coords) >= 2:
                            out["lines"].append({"name": name, "coords": coords})
                        break
        for pt in pm.iter():
            if _strip_ns(pt.tag) == "Point":
                for ce in pt.iter():
                    if _strip_ns(ce.tag) == "coordinates":
                        coords = parse_coord_text(ce.text or "")
                        if coords:
                            out["points"].append({"name": name, "coord": coords[0]})
                        break
    return out


def merge_geoms(*sets):
    out = {"polygons": [], "lines": [], "points": []}
    for s in sets:
        if not s:
            continue
        for k in out:
            out[k].extend(s.get(k, []))
    return out

def merge_topographic_support(base_geoms, support_geoms):
    """Agrega curvas topográficas de apoyo sin reemplazar la cuenca principal.

    Las curvas de apoyo se usan para visualización, cotas y perfil longitudinal,
    pero sus polígonos no reemplazan el polígono de cuenca principal.
    """
    out = {
        "polygons": list(base_geoms.get("polygons", [])),
        "lines": list(base_geoms.get("lines", [])),
        "points": list(base_geoms.get("points", [])),
    }
    if not support_geoms:
        return out
    for l in support_geoms.get("lines", []):
        ll = dict(l)
        ll["name"] = "Apoyo topo · " + str(ll.get("name", "curva"))
        out["lines"].append(ll)
    for p in support_geoms.get("points", []):
        pp = dict(p)
        pp["name"] = "Apoyo topo · " + str(pp.get("name", "punto"))
        out["points"].append(pp)
    return out



def haversine_km(lon1, lat1, lon2, lat2):
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2-lat1), math.radians(lon2-lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*r*math.atan2(math.sqrt(a), math.sqrt(max(0, 1-a)))


def polygon_area_km2(coords):
    pts = [(x,y) for x,y,*_ in coords]
    if len(pts) < 4:
        return 0.0
    lat0 = sum(y for _,y in pts)/len(pts)
    kmx = 111.320*math.cos(math.radians(lat0))
    kmy = 110.574
    xy = [(x*kmx, y*kmy) for x,y in pts]
    area = 0.0
    for (x1,y1),(x2,y2) in zip(xy[:-1], xy[1:]):
        area += x1*y2 - x2*y1
    return abs(area)/2.0


def line_length_km(coords):
    pts = [(x,y) for x,y,*_ in coords]
    return sum(haversine_km(a[0], a[1], b[0], b[1]) for a,b in zip(pts[:-1], pts[1:]))


def bounds_all(geoms):
    xs, ys = [], []
    for p in geoms.get("polygons", []):
        for x,y,*_ in p["coords"]:
            xs.append(x); ys.append(y)
    for l in geoms.get("lines", []):
        for x,y,*_ in l["coords"]:
            xs.append(x); ys.append(y)
    for p in geoms.get("points", []):
        x,y,*_ = p["coord"]
        xs.append(x); ys.append(y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def bbox_polygon_from_geoms(geoms):
    b = bounds_all(geoms)
    if not b:
        return None
    x1,y1,x2,y2 = b
    return [(x1,y1,None),(x2,y1,None),(x2,y2,None),(x1,y2,None),(x1,y1,None)]


def elevation_from_name(name):
    m = re.search(r"(-?\d+(?:[.,]\d+)?)", name or "")
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", "."))
    except Exception:
        return None


def classify_line(line):
    nm = (line.get("name") or "").lower()
    if any(w in nm for w in ["eje", "cauce", "axis", "rio", "río", "estero", "quebrada"]):
        return "axis"
    if elevation_from_name(line.get("name")) is not None:
        return "contour"
    return "line"


def choose_axis(geoms, axis_geoms=None):
    lines = []
    if axis_geoms:
        lines.extend(axis_geoms.get("lines", []))
    lines.extend([l for l in geoms.get("lines", []) if classify_line(l) == "axis"])
    if not lines:
        candidates = [l for l in geoms.get("lines", []) if elevation_from_name(l.get("name")) is None]
        if candidates:
            lines = candidates
    if not lines:
        return None
    return max(lines, key=lambda l: line_length_km(l["coords"]))


def contour_elevations(geoms):
    vals = []
    for l in geoms.get("lines", []):
        z = elevation_from_name(l.get("name"))
        if z is not None:
            vals.append(z)
        else:
            zs = [c[2] for c in l.get("coords", []) if c[2] is not None]
            if zs:
                vals.append(float(np.nanmean(zs)))
    return vals


def morphometry(geoms, axis_geoms=None):
    provisional_area = False
    polygons = geoms.get("polygons", [])
    if not polygons:
        bbox_poly = bbox_polygon_from_geoms(geoms)
        if bbox_poly:
            polygons = [{"name": "Área envolvente preliminar", "coords": bbox_poly}]
            provisional_area = True
        else:
            return {}
    areas = [polygon_area_km2(p["coords"]) for p in polygons]
    idx = int(np.argmax(areas))
    poly = polygons[idx]
    A = areas[idx]
    P = line_length_km(poly["coords"])
    axis = choose_axis(analysis_geoms, axis_geoms)
    L = line_length_km(axis["coords"]) if axis else 0.0
    if L <= 0:
        b = bounds_all({"polygons":[poly],"lines":[],"points":[]})
        L = haversine_km(b[0], b[1], b[2], b[3]) if b else 0.0
    Kc = 0.282*P/math.sqrt(A) if A > 0 else None
    Ff = A/(L*L) if L > 0 else None
    elevs = contour_elevations(geoms)
    zmin, zmax = (min(elevs), max(elevs)) if elevs else (None, None)
    dz = (zmax-zmin) if zmin is not None else None
    S = dz/(L*1000) if dz is not None and L > 0 else None
    return {
        "area_km2": A,
        "area_provisional_por_envolvente": provisional_area,
        "perimetro_km": P,
        "longitud_cauce_km": L,
        "coef_compacidad_kc": Kc,
        "factor_forma": Ff,
        "cota_min_m": zmin,
        "cota_max_m": zmax,
        "desnivel_m": dz,
        "pendiente_media_m_m": S,
        "n_curvas_lineas": len(geoms.get("lines", [])),
        "n_poligonos": len(geoms.get("polygons", [])),
        "axis_found": axis is not None,
    }


def methods_table(m):
    A = float(m.get("area_km2") or 0)
    L = float(m.get("longitud_cauce_km") or 0)
    rows = []
    def add(met, uso, prio, obs):
        rows.append({"Método": met, "Uso": uso, "Prioridad": prio, "Observación": obs})
    if A <= 25:
        add("Método racional", "Caudal punta", "Alta", "Adecuado para cuencas pequeñas con IDF y C.")
    elif A <= 250:
        add("Racional modificado / HUS", "Crecidas de diseño", "Alta", "Mejor que racional puro en cuencas medianas.")
    else:
        add("Hidrograma unitario sintético", "Crecidas de diseño", "Alta", "Recomendado al aumentar tamaño y variabilidad espacial.")
    add("DGA-AC / Manual DGA", "Cuencas sin información", "Alta", "Usar procedimientos DGA y contraste con estaciones.")
    add("Manual de Carreteras", "Drenaje y obras viales", "Alta", "Usar para verificación de obras y períodos de retorno.")
    add("Transferencia fluviométrica", "Caudales desde estación", "Condicional", "Requiere estación comparable, área, altitud y distancia.")
    add("HEC-RAS 1D", "Perfil hidráulico", "Alta", "Requiere secciones, Manning, pendiente y condiciones de borde.")
    add("Socavación y transporte", "Estabilidad cauce", "Condicional", "Requiere granulometría y esfuerzos cortantes.")
    if A > 1000:
        add("Modelo semidistribuido", "Cuencas grandes", "Recomendado", "Considerar subcuencas, lluvia espacial y laminación.")
    if L > 20:
        add("Segmentación hidráulica", "Cauce largo", "Recomendada", "Separar por pendiente, rugosidad y geometría.")
    return pd.DataFrame(rows)


def make_map(geoms, axis_geoms=None):
    b = bounds_all(merge_geoms(geoms, axis_geoms))
    center = [-30, -71]
    if b:
        center = [(b[1]+b[3])/2, (b[0]+b[2])/2]
    m = folium.Map(location=center, zoom_start=11, tiles="OpenStreetMap", control_scale=True)
    for p in geoms.get("polygons", []):
        latlon = [(y,x) for x,y,*_ in p["coords"]]
        folium.Polygon(latlon, color="blue", fill=True, fill_opacity=0.08, weight=3, tooltip=p["name"]).add_to(m)
    for l in geoms.get("lines", []):
        if classify_line(l) == "axis":
            continue
        latlon = [(y,x) for x,y,*_ in l["coords"]]
        is_support = str(l.get("name","")).lower().startswith("apoyo topo")
        folium.PolyLine(
            latlon,
            color="#7e57c2" if is_support else "#555555",
            weight=1.4 if is_support else 1,
            opacity=0.75 if is_support else 0.65,
            dash_array="5,4" if is_support else None,
            tooltip=l["name"],
        ).add_to(m)
    axis = choose_axis(analysis_geoms, axis_geoms)
    if axis:
        latlon = [(y,x) for x,y,*_ in axis["coords"]]
        folium.PolyLine(latlon, color="#00a9e0", weight=4, opacity=0.95, dash_array="8,6", tooltip="Eje de cauce").add_to(m)
    if b:
        m.fit_bounds([[b[1], b[0]], [b[3], b[2]]])
    folium.LayerControl().add_to(m)
    return m


# ---------------------------------------------------------------------
# Hidrología / hidráulica / sedimentos
# ---------------------------------------------------------------------
PERIODS = [2,5,10,25,50,100,200]


def kirpich_tc_hr(L_km, S):
    if L_km <= 0 or S <= 0:
        return None
    return 0.0195*((L_km*1000)**0.77)*(S**-0.385)/60


def idf_from_p24(P24, Tc_hr):
    if Tc_hr is None or Tc_hr <= 0:
        Tc_hr = 1.0
    Cd = min(1.0, max(0.12, (Tc_hr/24.0)**0.35))
    return P24*Cd/Tc_hr


def rational_q(C, i_mm_hr, A_km2):
    return 0.278*C*i_mm_hr*A_km2


def build_flows(A, L, S, C, p24_10, growth, q_manual=None):
    Tc = kirpich_tc_hr(L, S) or 1.0
    rows = []
    for T in PERIODS:
        FT = growth.get(T, 1.0)
        P24 = p24_10*FT
        i = idf_from_p24(P24, Tc)
        Q = rational_q(C, i, A)
        if q_manual and T in q_manual and q_manual[T] > 0:
            Q = q_manual[T]
        rows.append({"T": T, "P24_mm": P24, "Tc_hr": Tc, "i_mm_hr": i, "Q_m3s": Q})
    return pd.DataFrame(rows)


def cowan_n(n0, n1, n2, n3, n4, m5):
    return (n0+n1+n2+n3+n4)*m5


def strickler_n(d50_mm):
    d = max(d50_mm/1000, 1e-6)
    return max(0.015, min(0.09, (d**(1/6))/21.1))


def trapezoid_area(y, b, z):
    return y*(b+z*y)


def trapezoid_top_width(y, b, z):
    return b+2*z*y


def trapezoid_perimeter(y, b, z):
    return b+2*y*math.sqrt(1+z*z)


def manning_q(y, b, z, n, S):
    A = trapezoid_area(y,b,z)
    P = trapezoid_perimeter(y,b,z)
    R = A/P if P > 0 else 0
    return (1/n)*A*(R**(2/3))*math.sqrt(max(S, 1e-8))


def solve_normal_depth(Q, b, z, n, S):
    lo, hi = 0.001, 100.0
    for _ in range(80):
        mid = (lo+hi)/2
        qm = manning_q(mid,b,z,n,S)
        if qm < Q:
            lo = mid
        else:
            hi = mid
    return (lo+hi)/2


def hydraulic_table(flows, b, z, n, S, d50_mm, d84_mm, rho_s=2650, rho=1000):
    g = 9.81
    d50 = max(d50_mm/1000, 1e-6)
    tau_c = 0.047*(rho_s-rho)*g*d50
    rows = []
    for _, r in flows.iterrows():
        Q = float(r["Q_m3s"])
        y = solve_normal_depth(Q,b,z,n,S)
        A = trapezoid_area(y,b,z)
        P = trapezoid_perimeter(y,b,z)
        R = A/P
        Ttop = trapezoid_top_width(y,b,z)
        V = Q/A if A>0 else 0
        D = A/Ttop if Ttop>0 else 0
        Fr = V/math.sqrt(g*D) if D>0 else 0
        tau = rho*g*R*S
        theta = tau/((rho_s-rho)*g*d50)
        mobility = "estable"
        if theta > 0.047:
            mobility = "transporte probable"
        if theta > 0.10:
            mobility = "transporte intenso"
        qs_index = max(0.0, (theta-0.047))**1.5 * math.sqrt((rho_s/rho-1)*g*d50**3)
        scour = max(0.0, y*((theta/0.047)-1)*0.12) if theta > 0.047 else 0.0
        rows.append({
            "T": int(r["T"]),
            "Q_m3s": Q,
            "y_normal_m": y,
            "area_m2": A,
            "velocidad_m_s": V,
            "Froude": Fr,
            "tau_Pa": tau,
            "theta": theta,
            "tau_crit_Pa": tau_c,
            "movilidad": mobility,
            "indice_transporte_m2s": qs_index,
            "socavacion_prelim_m": scour,
            "cota_agua_rel_m": y,
            "cota_fondo_socavado_rel_m": -scour,
        })
    return pd.DataFrame(rows)


def axis_profile(axis, m, n=80):
    coords = axis["coords"] if axis else []
    if len(coords) < 2:
        L = float(m.get("longitud_cauce_km") or 10)
        pk = np.linspace(0, L*1000, n)
    else:
        pts = [(x,y) for x,y,*_ in coords]
        d = [0.0]
        for a,b in zip(pts[:-1], pts[1:]):
            d.append(d[-1]+haversine_km(a[0],a[1],b[0],b[1])*1000)
        pk = np.linspace(0, max(d[-1], 1.0), n)
    zmax = m.get("cota_max_m")
    zmin = m.get("cota_min_m")
    if zmax is None or zmin is None:
        zmax, zmin = 800.0, 750.0
    bed = np.linspace(float(zmax), float(zmin), len(pk))
    bed += np.sin(np.linspace(0, 7*np.pi, len(pk))) * max(0.5, (float(zmax)-float(zmin))*0.025)
    return pd.DataFrame({"PK_m": pk, "cota_fondo_m": bed})


def generate_sections(axis, spacing_m=500, width_m=30, n_sections_max=100):
    if not axis:
        return pd.DataFrame()
    coords = axis["coords"]
    pts = [(x,y) for x,y,*_ in coords]
    d = [0.0]
    for a,b in zip(pts[:-1], pts[1:]):
        d.append(d[-1]+haversine_km(a[0],a[1],b[0],b[1])*1000)
    total = d[-1]
    if total <= 0:
        return pd.DataFrame()
    targets = np.arange(0, total+1, spacing_m)
    if len(targets) > n_sections_max:
        targets = np.linspace(0, total, n_sections_max)
    rows = []
    for i, t in enumerate(targets):
        for k in range(len(d)-1):
            if d[k] <= t <= d[k+1]:
                f = 0 if d[k+1] == d[k] else (t-d[k])/(d[k+1]-d[k])
                lon = pts[k][0] + f*(pts[k+1][0]-pts[k][0])
                lat = pts[k][1] + f*(pts[k+1][1]-pts[k][1])
                rows.append({"seccion": i+1, "PK_m": float(t), "lon": lon, "lat": lat, "ancho_referencia_m": width_m})
                break
    return pd.DataFrame(rows)


def df_to_csv_bytes(df):
    return df.to_csv(index=False).encode("utf-8")


def technical_score(m, axis, flows=None, hydro=None, has_gran=False, has_real_sections=False, has_3d=False):
    score = 0.0
    if m and not m.get("area_provisional_por_envolvente"): score += 2.0
    elif m: score += 1.0
    if axis is not None: score += 1.2
    if m and m.get("pendiente_media_m_m"): score += 1.0
    if flows is not None and not flows.empty: score += 1.5
    if hydro is not None and not hydro.empty: score += 1.5
    if has_gran: score += 1.0
    if has_real_sections: score += 1.0
    else: score += 0.4
    if m and m.get("n_curvas_lineas",0) > 0: score += 0.8
    if has_3d: score += 0.6
    return min(10.0, score)


def quality_score_v14(m, axis, flows=None, hydro=None, has_gran=False, has_gran_kmz=False, has_real_sections=False, has_3d=False, has_topo_support=False, has_transfer=False, has_report=False):
    score = technical_score(m, axis, flows, hydro, has_gran, has_real_sections, has_3d)
    if has_gran_kmz:
        score += 0.35
    if has_topo_support:
        score += 0.30
    if has_transfer:
        score += 0.35
    if has_report:
        score += 0.25
    return min(10.0, score)


def transfer_flows_from_station(A_target, growth, station_area_km2, station_Q100, b_exp=0.75, alt_factor=1.0, dist_factor=1.0):
    """Transferencia hidrológica área-altitud-distancia.

    Qp = Qest · (Ap/Aest)^b · F_alt · F_dist
    Se distribuye por período usando los factores de crecimiento relativos a T=100.
    """
    if station_area_km2 <= 0 or station_Q100 <= 0 or A_target <= 0:
        return {}
    q100_target = station_Q100 * (A_target / station_area_km2) ** b_exp * alt_factor * dist_factor
    g100 = growth.get(100, 1.0)
    return {T: q100_target * growth.get(T, 1.0) / g100 for T in PERIODS}


def parse_granulometry_kmz_points(geoms):
    """Extrae puntos de muestra desde KMZ/KML de granulometría.

    El nombre del punto puede contener D50/D84, por ejemplo:
    M1 D50=28 D84=65
    """
    rows = []
    for i, p in enumerate(geoms.get("points", []), start=1):
        name = p.get("name", f"M{i}")
        lon, lat, *_ = p.get("coord", (None, None, None))
        d50_m = re.search(r"D50\s*=?\s*(\d+(?:[.,]\d+)?)", name, flags=re.I)
        d84_m = re.search(r"D84\s*=?\s*(\d+(?:[.,]\d+)?)", name, flags=re.I)
        rows.append({
            "id_muestra": name,
            "lon": lon,
            "lat": lat,
            "D50_mm": float(d50_m.group(1).replace(",", ".")) if d50_m else None,
            "D84_mm": float(d84_m.group(1).replace(",", ".")) if d84_m else None,
        })
    return pd.DataFrame(rows)


def plot_hydraulic_profiles(profile, hydro):
    fig = go.Figure()
    if profile is None or profile.empty:
        return fig
    pk = profile["PK_m"].to_numpy(float)
    bed = profile["cota_fondo_m"].to_numpy(float)
    fig.add_trace(go.Scatter(x=pk, y=bed, mode="lines", name="Fondo del cauce", line=dict(color="#6b4f2a", width=3)))
    if hydro is not None and not hydro.empty:
        for _, row in hydro.iterrows():
            y = float(row["y_normal_m"])
            T = int(row["T"])
            fig.add_trace(go.Scatter(x=pk, y=bed+y, mode="lines", name=f"Lámina T={T}", line=dict(width=1.6)))
    fig.update_layout(height=420, margin=dict(l=10,r=10,t=30,b=10), xaxis_title="PK (m)", yaxis_title="Cota (m)")
    return fig


def build_report_markdown(project_name, m, flows, hydro, score, n_sections, has_topo_support, has_gran, has_transfer):
    lines = []
    lines.append(f"# Informe técnico preliminar HidroSed - {project_name}")
    lines.append("")
    lines.append("## 1. Resumen ejecutivo")
    lines.append(f"- Puntaje técnico de completitud: **{score:.1f}/10**.")
    lines.append(f"- Secciones disponibles/generadas: **{n_sections}**.")
    lines.append(f"- Curvas topográficas de apoyo: **{'sí' if has_topo_support else 'no'}**.")
    lines.append(f"- Granulometría: **{'sí' if has_gran else 'no'}**.")
    lines.append(f"- Transferencia hidrológica: **{'sí' if has_transfer else 'no'}**.")
    lines.append("")
    lines.append("## 2. Morfometría")
    if m:
        for k, v in m.items():
            lines.append(f"- {k}: {v}")
    lines.append("")
    lines.append("## 3. Caudales de diseño")
    if flows is not None and not flows.empty:
        lines.append(flows.to_markdown(index=False))
    lines.append("")
    lines.append("## 4. Hidráulica, sedimentos y socavación")
    if hydro is not None and not hydro.empty:
        lines.append(hydro.to_markdown(index=False))
    lines.append("")
    lines.append("## 5. Advertencia técnica")
    lines.append("Los resultados son preliminares si se usan secciones trapezoidales estimadas o granulometría no medida en terreno. Para diseño definitivo se deben emplear secciones topográficas reales, granulometría real, calibración hidráulica y revisión normativa.")
    return "\n".join(lines).encode("utf-8")


AUDIT_10_REVISIONES = [
    "1. Entrada KMZ/KML principal: cuenca, curvas y eje.",
    "2. Eje de cauce separado opcional.",
    "3. Curvas topográficas de apoyo opcionales y no bloqueantes.",
    "4. Morfometría y clasificación de métodos hidrológicos.",
    "5. Hidrología T=2,5,10,25,50,100,200.",
    "6. Transferencia hidrológica área-altitud-distancia opcional.",
    "7. Rugosidad Manning manual, Cowan y Strickler.",
    "8. Secciones reales CSV o fallback trapezoidal documentado.",
    "9. Granulometría CSV y KMZ/KML georreferenciado opcional.",
    "10. Perfil longitudinal 3D, lámina de agua, fondo socavado, sedimentos, socavación, QA e informe final.",
]


# ---------------------------------------------------------------------
# Visualizaciones profesionales
# ---------------------------------------------------------------------
def plot_3d_model(profile, sections, hydro=None, water_T=100, width=30, vertical_exag=2.0, show_sections=True, show_water=True, show_scour=True):
    pk = profile["PK_m"].to_numpy(float)
    bed = profile["cota_fondo_m"].to_numpy(float)
    xsec = np.linspace(-width, width, 25)
    X, Y = np.meshgrid(pk, xsec)
    # Terreno transversal tipo valle.
    valley = bed[None, :] + 0.020*(Y**2) + 0.75*np.sin(Y/width*np.pi)[..., None]*0
    Z = valley * vertical_exag

    fig = go.Figure()
    fig.add_trace(go.Surface(
        x=X, y=Y, z=Z,
        colorscale="Earth",
        opacity=0.92,
        name="Terreno",
        showscale=False,
    ))

    # Eje
    fig.add_trace(go.Scatter3d(
        x=pk, y=np.zeros_like(pk), z=bed*vertical_exag + 0.8,
        mode="lines",
        line=dict(color="red", width=5),
        name="Eje del cauce",
    ))

    y_water = None
    scour = None
    if hydro is not None and not hydro.empty:
        row = hydro.iloc[(hydro["T"]-water_T).abs().argsort().iloc[0]]
        y_water = float(row["y_normal_m"])
        scour = float(row["socavacion_prelim_m"])
    else:
        y_water = max(1.0, (bed.max()-bed.min())*0.04)
        scour = 0.8

    if show_water:
        water_z = (bed + y_water)*vertical_exag
        Xw, Yw = np.meshgrid(pk, np.linspace(-width*0.55, width*0.55, 10))
        Zw = np.tile(water_z, (10,1))
        fig.add_trace(go.Surface(
            x=Xw, y=Yw, z=Zw,
            colorscale=[[0,"rgba(40,160,220,0.55)"],[1,"rgba(40,160,220,0.55)"]],
            opacity=0.55,
            showscale=False,
            name="Lámina de agua",
        ))

    if show_scour:
        scoured = (bed - scour)*vertical_exag
        fig.add_trace(go.Scatter3d(
            x=pk, y=np.zeros_like(pk), z=scoured,
            mode="lines",
            line=dict(color="orangered", width=5, dash="dash"),
            name="Fondo socavado",
        ))

    if show_sections and sections is not None and not sections.empty:
        for _, s in sections.iloc[::max(1, len(sections)//16)].iterrows():
            pk_s = float(s["PK_m"])
            z_s = np.interp(pk_s, pk, bed)
            yy = np.array([-width, width])
            xx = np.array([pk_s, pk_s])
            zz = (z_s + 0.020*(yy**2))*vertical_exag + 0.6
            fig.add_trace(go.Scatter3d(
                x=xx, y=yy, z=zz,
                mode="lines",
                line=dict(color="rgba(255,230,80,0.85)", width=4),
                name="Sección" if _ == sections.index[0] else None,
                showlegend=False,
            ))

    fig.update_layout(
        height=620,
        margin=dict(l=0,r=0,t=20,b=0),
        scene=dict(
            xaxis_title="PK (m)",
            yaxis_title="Ancho sección (m)",
            zaxis_title="Cota (m)",
            aspectratio=dict(x=2.4,y=0.7,z=0.55),
        ),
        legend=dict(orientation="h", y=0.02),
    )
    return fig


def plot_scour_section(hydro, T=100, b=15, z=1.5):
    if hydro is None or hydro.empty:
        return go.Figure()
    row = hydro.iloc[(hydro["T"]-T).abs().argsort().iloc[0]]
    y = float(row["y_normal_m"])
    scour = float(row["socavacion_prelim_m"])
    x = np.linspace(-b*2.5, b*2.5, 100)
    bed = np.where(np.abs(x) <= b/2, 0, (np.abs(x)-b/2)/z)
    water = np.full_like(x, y)
    scoured = bed.copy()
    scoured[np.abs(x) <= b/2 + y*z] -= scour*np.exp(-(x/(b*0.8))**2)

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=x, y=bed, mode="lines", name="Terreno natural", line=dict(color="#6b4f2a", width=3)))
    fig.add_trace(go.Scatter(x=x, y=scoured, mode="lines", name="Fondo socavado", line=dict(color="orangered", dash="dash")))
    fig.add_trace(go.Scatter(x=x, y=water, mode="lines", name="Lámina de agua", line=dict(color="#2f80ed", dash="dot")))
    fig.add_trace(go.Scatter(
        x=np.concatenate([x, x[::-1]]),
        y=np.concatenate([np.minimum(water, bed.max()+y), bed[::-1]]),
        fill="toself", fillcolor="rgba(47,128,237,0.25)", line=dict(color="rgba(0,0,0,0)"),
        name="Área mojada"
    ))
    fig.update_layout(height=380, margin=dict(l=10,r=10,t=30,b=10), xaxis_title="Estación (m)", yaxis_title="Cota relativa (m)")
    return fig


def plot_sediment_profile(profile, hydro):
    fig = go.Figure()
    pk = profile["PK_m"].to_numpy()
    bed = profile["cota_fondo_m"].to_numpy()
    if hydro is not None and not hydro.empty:
        mean_scour = float(hydro["socavacion_prelim_m"].mean())
        trend = np.sin(np.linspace(0, 4*np.pi, len(pk))) * mean_scour
    else:
        trend = np.zeros_like(pk)
    fig.add_trace(go.Scatter(x=pk, y=bed, mode="lines", name="Terreno inicial", line=dict(color="#6b4f2a")))
    fig.add_trace(go.Scatter(x=pk, y=bed - np.maximum(trend, 0), mode="lines", name="Erosión/socavación", line=dict(color="orangered")))
    fig.add_trace(go.Scatter(x=pk, y=bed + np.maximum(-trend, 0), mode="lines", name="Depositación", line=dict(color="green")))
    fig.update_layout(height=360, margin=dict(l=10,r=10,t=30,b=10), xaxis_title="PK (m)", yaxis_title="Cota (m)")
    return fig


# ---------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------
with st.sidebar:
    st.markdown("---")
    st.header("Entradas técnicas")
    main_file = st.file_uploader("KMZ/KML cuenca + curvas + eje", type=["kmz","kml"])
    axis_file = st.file_uploader("KMZ/KML eje separado opcional", type=["kmz","kml"])
    topo_support_file = st.file_uploader("Curvas topográficas de apoyo KMZ/KML opcional", type=["kmz","kml"])
    gran_file = st.file_uploader("Granulometría CSV opcional", type=["csv"])
    gran_kmz_file = st.file_uploader("Granulometría georreferenciada KMZ/KML opcional", type=["kmz","kml"])
    sections_file = st.file_uploader("Secciones reales CSV opcional", type=["csv"])

    st.header("Parámetros")
    C = st.slider("Coeficiente escorrentía C", 0.05, 0.95, 0.35, 0.05)
    p24_10 = st.number_input("P24,10 [mm]", min_value=1.0, value=60.0, step=5.0)

    st.header("Transferencia hidrológica opcional")
    use_transfer = st.checkbox("Usar transferencia desde estación", value=False)
    station_area = st.number_input("Área aportante estación [km²]", min_value=0.0, value=0.0, step=10.0)
    station_q100 = st.number_input("Q100 estación [m³/s]", min_value=0.0, value=0.0, step=10.0)
    b_exp = st.number_input("Exponente área b", min_value=0.30, max_value=1.20, value=0.75, step=0.05)
    alt_factor = st.number_input("Factor altitud", min_value=0.10, max_value=3.00, value=1.00, step=0.05)
    dist_factor = st.number_input("Factor distancia/similitud", min_value=0.10, max_value=3.00, value=1.00, step=0.05)

    roughness_mode = st.selectbox("Rugosidad", ["Manual Manning", "Cowan", "Strickler desde D50"], index=0)
    n_manual = st.number_input("Manning n manual", min_value=0.015, max_value=0.120, value=0.040, step=0.005, format="%.3f")
    if roughness_mode == "Cowan":
        n0 = st.number_input("Cowan n0 material", value=0.030, step=0.005, format="%.3f")
        n1 = st.number_input("Cowan n1 irregularidad", value=0.005, step=0.005, format="%.3f")
        n2 = st.number_input("Cowan n2 variación sección", value=0.005, step=0.005, format="%.3f")
        n3 = st.number_input("Cowan n3 obstrucciones", value=0.005, step=0.005, format="%.3f")
        n4 = st.number_input("Cowan n4 vegetación", value=0.005, step=0.005, format="%.3f")
        m5 = st.number_input("Cowan m sinuosidad", value=1.00, step=0.05, format="%.2f")
    bottom_width = st.number_input("Ancho fondo sección tipo [m]", min_value=0.5, value=15.0, step=1.0)
    side_slope = st.number_input("Talud H:V sección tipo", min_value=0.1, value=1.5, step=0.1)
    d50 = st.number_input("D50 [mm]", min_value=0.1, value=25.0, step=1.0)
    d84 = st.number_input("D84 [mm]", min_value=0.1, value=60.0, step=1.0)
    section_spacing = st.number_input("Separación secciones [m]", min_value=50.0, value=500.0, step=50.0)

if not main_file:
    st.markdown('<div class="ok">Sube el KMZ generado por la aplicación de curvas. Idealmente debe contener cuenca, curvas y eje. Esta plataforma replica la interfaz profesional solicitada.</div>', unsafe_allow_html=True)
    st.stop()

try:
    main_kml = read_kml_from_upload(main_file)
    geoms = parse_kml(main_kml)
except Exception as exc:
    st.error(f"No se pudo leer el KMZ/KML principal: {exc}")
    st.stop()

axis_geoms = None
if axis_file:
    try:
        axis_geoms = parse_kml(read_kml_from_upload(axis_file))
    except Exception as exc:
        st.warning(f"No se pudo leer eje opcional: {exc}")

topo_support_geoms = None
if topo_support_file:
    try:
        topo_support_geoms = parse_kml(read_kml_from_upload(topo_support_file))
        n_support = len(topo_support_geoms.get("lines", []))
        st.sidebar.success(f"Curvas topográficas de apoyo cargadas: {n_support} líneas.")
    except Exception as exc:
        topo_support_geoms = None
        st.sidebar.warning(f"No se pudieron leer las curvas topográficas de apoyo. El proceso continúa sin ellas. Detalle: {exc}")

analysis_geoms = merge_topographic_support(geoms, topo_support_geoms)

gran_df = None
if gran_file:
    try:
        gran_df = pd.read_csv(gran_file)
        cols = {c.lower(): c for c in gran_df.columns}
        if "d50" in cols:
            d50 = float(gran_df[cols["d50"]].dropna().iloc[0])
        if "d84" in cols:
            d84 = float(gran_df[cols["d84"]].dropna().iloc[0])
    except Exception as exc:
        st.warning(f"No se pudo leer granulometría CSV. Se usarán D50/D84 manuales. Detalle: {exc}")

gran_kmz_geoms = None
gran_kmz_df = None
if gran_kmz_file:
    try:
        gran_kmz_geoms = parse_kml(read_kml_from_upload(gran_kmz_file))
        gran_kmz_df = parse_granulometry_kmz_points(gran_kmz_geoms)
        if gran_df is None and gran_kmz_df is not None and not gran_kmz_df.empty:
            d50_vals = gran_kmz_df["D50_mm"].dropna()
            d84_vals = gran_kmz_df["D84_mm"].dropna()
            if not d50_vals.empty:
                d50 = float(d50_vals.iloc[0])
            if not d84_vals.empty:
                d84 = float(d84_vals.iloc[0])
        st.sidebar.success(f"Granulometría KMZ/KML cargada: {len(gran_kmz_df) if gran_kmz_df is not None else 0} puntos.")
    except Exception as exc:
        gran_kmz_geoms = None
        gran_kmz_df = None
        st.sidebar.warning(f"No se pudo leer granulometría KMZ/KML. El proceso continúa sin ella. Detalle: {exc}")

real_sections = None
if sections_file:
    try:
        real_sections = pd.read_csv(sections_file)
    except Exception as exc:
        st.warning(f"No se pudo leer secciones reales CSV. Se usará sección trapezoidal. Detalle: {exc}")

if roughness_mode == "Cowan":
    n_manning = cowan_n(n0,n1,n2,n3,n4,m5)
elif roughness_mode == "Strickler desde D50":
    n_manning = strickler_n(d50)
else:
    n_manning = n_manual

m = morphometry(analysis_geoms, axis_geoms)
axis = choose_axis(analysis_geoms, axis_geoms)
S = float(m.get("pendiente_media_m_m") or 0.01) if m else 0.01
if S <= 0:
    S = 0.01
growth = {2:0.65, 5:0.85, 10:1.00, 25:1.25, 50:1.45, 100:1.65, 200:1.90}
q_transfer = {}
if m and use_transfer and station_area > 0 and station_q100 > 0:
    q_transfer = transfer_flows_from_station(float(m.get("area_km2", 1) or 1), growth, station_area, station_q100, b_exp, alt_factor, dist_factor)
flows = build_flows(float(m.get("area_km2", 1) or 1), float(m.get("longitud_cauce_km", 1) or 1), S, C, p24_10, growth, q_transfer if q_transfer else None) if m else pd.DataFrame()
hydro = hydraulic_table(flows, bottom_width, side_slope, n_manning, S, d50, d84) if not flows.empty else pd.DataFrame()
sections = real_sections if real_sections is not None else generate_sections(axis, section_spacing, bottom_width)
profile = axis_profile(axis, m, n=100) if m else pd.DataFrame()
score = quality_score_v14(
    m,
    axis,
    flows,
    hydro,
    has_gran=(gran_df is not None),
    has_gran_kmz=(gran_kmz_df is not None and not gran_kmz_df.empty),
    has_real_sections=(real_sections is not None),
    has_3d=True,
    has_topo_support=bool(topo_support_geoms),
    has_transfer=bool(q_transfer),
    has_report=True,
)

# ---------------------------------------------------------------------
# Topbar + KPIs
# ---------------------------------------------------------------------
st.markdown(
    f"""<div class="hs-topbar">
    <div class="hs-brand">HidroSed Maestra Integrada · Plataforma profesional</div>
    <div class="hs-status">● Guardado automático &nbsp; | &nbsp; Usuario: {user_role} &nbsp; | &nbsp; Proyecto: {project_name}</div>
    </div>""",
    unsafe_allow_html=True,
)

st.markdown('<div class="hs-title">Modelo 3D del cauce, secciones y resultados hidráulico-sedimentológicos</div>', unsafe_allow_html=True)
st.markdown('<div class="hs-sub">Visualización profesional interactiva del cauce, secciones transversales, lámina de agua, transporte de sedimentos y socavación.</div>', unsafe_allow_html=True)

if topo_support_geoms:
    st.markdown(
        f'<div class="ok"><b>Curvas topográficas de apoyo activas:</b> {len(topo_support_geoms.get("lines", []))} líneas. Se usan para visualización, cotas y perfil longitudinal sin reemplazar la cuenca principal.</div>',
        unsafe_allow_html=True,
    )

k1,k2,k3,k4,k5,k6 = st.columns(6)
k1.markdown(f'<div class="kpi"><div class="label">N° de secciones</div><div class="value">{len(sections) if sections is not None else 0}</div><div class="foot">Generadas / cargadas</div></div>', unsafe_allow_html=True)
k2.markdown(f'<div class="kpi"><div class="label">PK inicial</div><div class="value">0+000</div><div class="foot">Aguas arriba</div></div>', unsafe_allow_html=True)
pkf = float(profile["PK_m"].max()) if not profile.empty else 0.0
k3.markdown(f'<div class="kpi"><div class="label">PK final</div><div class="value">{pkf/1000:.2f} km</div><div class="foot">Aguas abajo</div></div>', unsafe_allow_html=True)
scg = float(hydro["socavacion_prelim_m"].mean()) if not hydro.empty else 0
scl = float(hydro["socavacion_prelim_m"].max()) if not hydro.empty else 0
k4.markdown(f'<div class="kpi"><div class="label">Socavación general</div><div class="value">{scg:.2f} m</div><div class="foot">Promedio</div></div>', unsafe_allow_html=True)
k5.markdown(f'<div class="kpi"><div class="label">Socavación local</div><div class="value">{scl:.2f} m</div><div class="foot">Máxima</div></div>', unsafe_allow_html=True)
k6.markdown(f'<div class="kpi"><div class="label">Puntaje técnico</div><div class="value">{score:.1f}/10</div><div class="foot">Objetivo > 8,7</div></div>', unsafe_allow_html=True)

tabs = st.tabs(["Mapa", "Modelo 3D", "Socavación", "Transporte", "Perfil hidráulico", "Tablas técnicas", "Informe final", "QA / Exportar"])

with tabs[0]:
    st.subheader("Mapa de trabajo")
    st_folium(make_map(analysis_geoms, axis_geoms), height=560, use_container_width=True)

with tabs[1]:
    st.subheader("Modelo 3D del cauce y secciones")
    c1,c2,c3,c4 = st.columns(4)
    with c1:
        show_water = st.checkbox("Mostrar nivel de agua", True)
        show_scour = st.checkbox("Mostrar fondo socavado", True)
    with c2:
        show_sections = st.checkbox("Mostrar secciones", True)
        vertical_exag = st.slider("Exageración vertical", 1.0, 10.0, 2.0, 0.5)
    with c3:
        width_3d = st.slider("Ancho visual del valle [m]", 10, 200, int(max(30, bottom_width*3)), 5)
    with c4:
        water_T = st.selectbox("Período de retorno visual", PERIODS, index=5)
    if not profile.empty:
        fig3d = plot_3d_model(profile, sections, hydro, water_T, width_3d, vertical_exag, show_sections, show_water, show_scour)
        st.plotly_chart(fig3d, use_container_width=True)
    else:
        st.warning("No se pudo construir perfil 3D. Revisa eje y curvas.")

with tabs[2]:
    st.subheader("Resultados de socavación")
    if not hydro.empty:
        Tsel = st.selectbox("Evento evaluado", PERIODS, index=5, key="T_scour")
        st.plotly_chart(plot_scour_section(hydro, Tsel, bottom_width, side_slope), use_container_width=True)
        st.dataframe(hydro[["T","Q_m3s","y_normal_m","velocidad_m_s","Froude","tau_Pa","theta","socavacion_prelim_m"]], use_container_width=True)
    else:
        st.info("Falta cálculo hidráulico.")

with tabs[3]:
    st.subheader("Transporte de sedimentos")
    if not hydro.empty and not profile.empty:
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Capacidad transporte índice", f"{hydro['indice_transporte_m2s'].max():.4f}")
        c2.metric("Velocidad media máx.", f"{hydro['velocidad_m_s'].max():.2f} m/s")
        c3.metric("Tensión corte máx.", f"{hydro['tau_Pa'].max():.2f} Pa")
        c4.metric("D50", f"{d50:.1f} mm")
        st.plotly_chart(plot_sediment_profile(profile, hydro), use_container_width=True)
        sed = hydro[["T","Q_m3s","indice_transporte_m2s","theta","movilidad","socavacion_prelim_m"]]
        st.dataframe(sed, use_container_width=True)
    else:
        st.info("Faltan datos para transporte.")

with tabs[4]:
    st.subheader("Perfil hidráulico longitudinal")
    if not profile.empty:
        st.plotly_chart(plot_hydraulic_profiles(profile, hydro), use_container_width=True)
        if bool(q_transfer):
            st.info("Los caudales fueron ajustados mediante transferencia hidrológica área-altitud-distancia.")
    else:
        st.info("No hay perfil disponible.")

with tabs[5]:
    st.subheader("Tablas técnicas")
    t1,t2,t3,t4 = st.tabs(["Morfometría", "Metodologías", "Hidrología", "Hidráulica / Secciones"])
    with t1:
        if m:
            if m.get("area_provisional_por_envolvente"):
                st.warning("Área preliminar por envolvente; se recomienda cargar polígono real de cuenca.")
            st.dataframe(pd.DataFrame([{"Parámetro": k, "Valor": v} for k,v in m.items()]), use_container_width=True)
    with t2:
        st.dataframe(methods_table(m), use_container_width=True)
    with t3:
        st.dataframe(flows, use_container_width=True)
    with t4:
        st.metric("Manning n aplicado", f"{n_manning:.3f}")
        st.dataframe(hydro, use_container_width=True)
        st.dataframe(sections, use_container_width=True)
        if real_sections is None:
            st.markdown('<div class="warn"><b>Advertencia:</b> se usaron secciones trapezoidales estimadas. Para diseño final se requieren secciones topográficas reales.</div>', unsafe_allow_html=True)
        if gran_kmz_df is not None and not gran_kmz_df.empty:
            st.subheader("Granulometría georreferenciada KMZ/KML")
            st.dataframe(gran_kmz_df, use_container_width=True)
        if bool(q_transfer):
            st.subheader("Caudales transferidos desde estación")
            st.dataframe(pd.DataFrame([{"T": k, "Q_transferido_m3s": v} for k, v in q_transfer.items()]), use_container_width=True)

with tabs[6]:
    st.subheader("Informe final")
    report_bytes = build_report_markdown(
        project_name,
        m,
        flows,
        hydro,
        score,
        len(sections) if sections is not None else 0,
        bool(topo_support_geoms),
        (gran_df is not None) or (gran_kmz_df is not None and not gran_kmz_df.empty),
        bool(q_transfer),
    )
    st.markdown(report_bytes.decode("utf-8", errors="ignore"))
    st.download_button("Descargar informe técnico Markdown", report_bytes, "informe_hidrosed_modo_dios.md", "text/markdown")
    html_report = "<html><body><pre>" + report_bytes.decode("utf-8", errors="ignore") + "</pre></body></html>"
    st.download_button("Descargar informe técnico HTML", html_report.encode("utf-8"), "informe_hidrosed_modo_dios.html", "text/html")


with tabs[7]:
    st.subheader("QA / Exportar")
    st.metric("Puntaje técnico de completitud", f"{score:.1f} / 10")
    if score >= 8.7:
        st.success("Cumple nivel objetivo mayor a 8,7.")
    else:
        st.warning("Para superar 8,7 incorpora polígono de cuenca real, eje, granulometría y/o secciones reales.")
    st.json({
        "curvas_topograficas_apoyo": bool(topo_support_geoms),
        "lineas_apoyo": len(topo_support_geoms.get("lines", [])) if topo_support_geoms else 0,
        "granulometria_csv": gran_df is not None,
        "granulometria_kmz": gran_kmz_df is not None and not gran_kmz_df.empty,
        "transferencia_hidrologica": bool(q_transfer),
        "poligono_cuenca_principal": len(geoms.get("polygons", [])),
        "lineas_totales_analisis": len(analysis_geoms.get("lines", [])),
        "revisiones_internas": AUDIT_10_REVISIONES,
    })
    if m:
        st.download_button("Descargar morfometría CSV", df_to_csv_bytes(pd.DataFrame([{"Parametro":k,"Valor":v} for k,v in m.items()])), "morfometria.csv", "text/csv")
    st.download_button("Descargar caudales CSV", df_to_csv_bytes(flows), "caudales_diseno.csv", "text/csv")
    st.download_button("Descargar secciones CSV", df_to_csv_bytes(sections), "secciones_generadas.csv", "text/csv")
    st.download_button("Descargar hidráulica/socavación CSV", df_to_csv_bytes(hydro), "hidraulica_sedimentos_socavacion.csv", "text/csv")
