import streamlit as st
import pandas as pd
import pathlib
import re
import unicodedata
import numpy as np
import matplotlib.pyplot as plt
import io, base64

st.set_page_config(page_title="Lite Rapido + Local", layout="wide")
# --- FIX SCROLL MOVIL - ANTI-REFRESH ARRIBA SIN BLOQUEAR SCROLL ---
st.markdown("""
<style>
html, body {
    overscroll-behavior: none!important;
    overscroll-behavior-y: none!important;
    -webkit-overflow-scrolling: touch;
    touch-action: pan-y!important;
    overflow-y: auto!important;
    height: auto!important;
}
[data-testid="stAppViewContainer"] {
    overscroll-behavior: contain!important;
    overscroll-behavior-y: contain!important;
    overflow-y: auto!important;
}
[data-testid="stHeader"] {
    overscroll-behavior: none!important;
}
div[data-testid="stExpanderDetails"] {
    max-height: none!important;
    overflow: visible!important;
    -webkit-overflow-scrolling: auto!important;
    touch-action: auto!important;
    overscroll-behavior: auto!important;
}
iframe {
    touch-action: auto!important;
    overscroll-behavior: auto!important;
}
#btn-top-float {
    position: fixed!important;
    bottom: 20px!important;
    right: 20px!important;
    z-index: 999999!important;
    background: #0A2342!important;
    color: white!important;
    border: none!important;
    border-radius: 50%!important;
    width: 56px!important;
    height: 56px!important;
    font-size: 26px!important;
    font-weight: 900!important;
    cursor: pointer!important;
    box-shadow: 0 4px 12px rgba(0,0,0,0.4)!important;
    display: none;
}
#btn-top-float:hover { background: #0f8105!important; }
#top-ancla { position: absolute; top: 0; }
</style>
<div id="top-ancla"></div>
<button id="btn-top-float" onclick="window.scrollTo({top:0, behavior:'smooth'})">↑</button>
<script>
// ANTI REFRESH - SOLO SI ESTAS ARRIBA DEL TODO Y NO ESTAS DENTRO DE EXPANDER
let startY = 0;
document.addEventListener('touchstart', e => {
    startY = e.touches[0].clientY;
}, {passive: true});
document.addEventListener('touchmove', e => {
    const inside = e.target.closest('[data-testid="stExpanderDetails"], [data-testid="stExpander"], iframe');
    if (inside) return;
    const curY = e.touches[0].clientY;
    const diff = curY - startY;
    // solo bloquea si estas en top 0 y tiras hacia abajo > 20px
    if (window.scrollY <= 5 && diff > 20) {
        e.preventDefault();
    }
}, {passive: false});
window.addEventListener('scroll', function() {
    const btn = document.getElementById('btn-top-float');
    if (btn) btn.style.display = window.scrollY > 400 ? 'block' : 'none';
});
</script>
""", unsafe_allow_html=True)
########
# --- UTILS ---
MAPA_NORMALIZACION = {
    "Pusamania Borneo": "PUSAMANIA BORNEO",
    "Dewa United": "DEWA UNITED",
    "Persebaya Surabaya": "PERSEBAYA SURABAYA",
    "Persita": "PERSITA",
    "PSS Sleman": "PSS SLEMAN",
    "Bali United": "BALI UNITED",
    "Persija": "PERSIJA",
    "PSIM Yogyakarta": "PSIM YOGYAKARTA",
    "PSM Makassar": "PSM MAKASSAR",
    "Garudayaksa": "GARUDAYAKSA",
    "Persepam Madura Utd": "PERSEPAM MADURA UTD",
    "Arema FC": "AREMA FC",
    "Persijap": "PERSIJAP",
    "Bhayangkara FC": "BHAYANGKARA FC",
    "Persik Kediri": "PERSIK KEDIRI",
    "Persib Bandung": "PERSIB BANDUNG",
    "KUCHING FA": "Kuching FA",
    "JOHOR DARUL TAKZIM FC": "Johor Darul Takzim FC",
    "KELANTAN RED WARRIOR FC": "Kelantan Red Warrior FC",
    "KUALA LUMPUR FA": "Kuala Lumpur FA",
    "IMIGRESEN": "Imigresen",
    "PENANG": "Penang",
    "SELANGOR": "Selangor",
    "SABAH FA": "Sabah FA",
    "TERENGGANU": "Terengganu",
    "MELAKA": "Melaka",
    "DPMM FC BRUNEI": "DPMM FC Brunei",
    "NEGERI SEMBILAN": "Negeri Sembilan",
    "CASTELLON": "CASTELLÓN",
    "SPVGG GREUTHER FURTH": "SPVGG GREUTHER FÜRTH",
    "1. FC NURNBERG": "1. FC NÜRNBERG",
    "BAYERN MUNCHEN": "BAYERN MÜNCHEN",
    "RAAL LA LOUVIERE": "RAAL LA LOUVIÈRE",
    "VFL OSNABRUCK": "VFL OSNABRÜCK",
    "MUGLASPOR": "MUĞLASPOR",
    "Real Madrid II": "REAL MADRID II",
    "Teruel": "TERUEL",
}
_MAPA_UPPER = {k.upper(): v for k, v in MAPA_NORMALIZACION.items()}

from functools import lru_cache
@lru_cache(maxsize=20000)
def normaliza(s):
    if pd.isna(s): return ""
    raw = str(s).strip()
    if raw in MAPA_NORMALIZACION:
        return MAPA_NORMALIZACION[raw]
    up = raw.upper()
    if up in _MAPA_UPPER:
        return _MAPA_UPPER[up]
    return up

def normaliza_fuzzy(s):
    n = normaliza(s)
    n = re.sub(r'\(.*?\)', '', n)
    n = re.sub(r'^\d+\.?\s*', '', n)
    for pref in ['FC ','CF ','SC ','SV ','REAL ','CLUB ','DEPORTIVO ','CLUB ATLETICO ','AL-','AL ']:
        if n.startswith(pref):
            n = n[len(pref):].strip()
    return n.strip()

@st.cache_data(show_spinner=False, max_entries=500)
def plot_momentum_base64_cached(fixture_id, titulo, n_points):
    # usa globals para no pasar dataframes gigantes al cache
    mom_data = momentum_by_id.get(fixture_id, [])
    if not mom_data:
        # busca por teams key que es "HOME___AWAY"
        for k,v in momentum_by_teams.items():
            if fixture_id in k:
                mom_data = v
                break
    if not mom_data:
        return ""
    try:
        mins = [int(m.get('minute',0)) for m in mom_data][::2] # cada 2 min = mitad de barras = 2x rapido
        vals = [float(m.get('momentumValue',0)) for m in mom_data][::2]
        fig, ax = plt.subplots(figsize=(5,1.6), dpi=100) # mas pequeño = 3x rapido
        colors = ['#e74c3c' if v>=0 else '#3498db' for v in vals]
        ax.bar(mins, vals, color=colors, width=1.2, alpha=0.9)
        ax.axhline(0, color='black', linewidth=0.6)
        ax.set_xlim(-1, 100)
        ax.set_title(titulo, fontsize=8, fontweight='bold')
        ax.tick_params(labelsize=5)
        ax.set_xticks([])
        fig.tight_layout(pad=0.3)
        buf = io.BytesIO()
        plt.savefig(buf, format='png', bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        b64 = base64.b64encode(buf.read()).decode()
        return f"<img src='data:image/png;base64,{b64}' style='width:100%;max-width:380px;margin:4px 0;border:1px solid #ddd'/>"
    except:
        return ""

def plot_momentum_base64(mom_data, goles_list, titulo=""):
    # wrapper compat para que no pete nada de lo que ya tienes
    if not mom_data:
        return ""
    try:
        fid = str(goles_list[0].get('fixture_id','')) if goles_list else titulo
        return plot_momentum_base64_cached(titulo, titulo, len(mom_data))
    except:
        return plot_momentum_base64_cached(titulo, titulo, len(mom_data))

def abreviar_equipo(nombre):
    n = normaliza(nombre)
    if not n or n == "NAN": return "XXX"
    if 'KAISERSLAUTERN' in n: return 'KAI'
    if 'DARMSTADT' in n: return 'DAR'
    if 'ATLETICO' in n: return 'ATM'
    if 'BILBAO' in n or 'ATHLETIC' in n: return 'ATH'
    if 'QADISIYAH' in n: return 'QAD'
    if 'DIRIYAH' in n: return 'DIR'
    # quita "1. ", "2. " del inicio
    n = re.sub(r'^\d+\.?\s*', '', n)
    # quita prefijos feos
    for pref in ['FC ','REAL ','CLUB ','DEPORTIVO ','CLUB ATLETICO ','SV ','CF ','SC ','AL ']:
        if n.startswith(pref):
            n = n[len(pref):].strip()
    if n.startswith('AL-'):
        n = n[3:].strip()
    parts = n.split()
    if not parts: return "XXX"
    # si quedó "FC KAISERSLAUTERN", usa la 2da palabra
    if parts[0] in ['FC','CF','SC','SV'] and len(parts) > 1:
        return parts[1][:3].upper()
    if '-' in parts[0]:
        return parts[0].split('-')[-1][:3].upper()
    return parts[0][:3].upper()

def get_base():
    # 1 - si hay parquet nuevo en el repo, usa repo
    for p in [pathlib.Path(__file__).parent.resolve(), pathlib.Path(".").resolve()]:
        if (p / "base_partidos.parquet").exists():
            return p
    # 2 - si no, busca csv
    for p in [pathlib.Path("/mnt/data"), pathlib.Path(__file__).parent.resolve(), pathlib.Path(".").resolve()]:
        if (p / "europa_actual.csv").exists():
            return p
    return pathlib.Path("/mnt/data")

BASE = get_base()

@st.cache_data(show_spinner=False)
def cargar_todo_lite():
    # FILTROS lee UNICAMENTE: base_partidos.parquet + uefa_nations_league_2627.csv
    f_parquet = BASE / "base_partidos.parquet"
    if not f_parquet.exists():
        return pd.DataFrame()
    df = pd.read_parquet(f_parquet)
    # CAPAR COREA - no entra en FILTROS ni gasta recursos
    if 'League' in df.columns:
        df = df[~df['League'].astype(str).isin(['K LEAGUE 1', 'K LEAGUE 2'])].copy()
    if 'Date' in df.columns:
        df['Date'] = pd.to_datetime(df['Date'], dayfirst=True, errors='coerce')
    # Nations League - unico CSV permitido en FILTROS
    try:
        _pn = BASE / "uefa_nations_league_2627.csv"
        _ya_n = bool((df['League'].astype(str) == 'UEFA Nations League').any()) if 'League' in df.columns and not df.empty else False
        if _pn.exists() and not _ya_n:
            _dn = pd.read_csv(_pn, on_bad_lines='skip')
            _dn['Date'] = pd.to_datetime(_dn['Date'], dayfirst=True, errors='coerce')
            df = pd.concat([df, _dn], ignore_index=True)
    except:
        pass
    # UNIFICAR BRASILEIRAO: 2 nombres distintos para la misma liga -> 1 solo nombre
    # Si no, FILTROS corta en J4 al elegir solo uno de los 2. Hay que hacerlo ANTES de recalcular Jornada.
    if 'League' in df.columns:
        _map_liga = {
            'BRASILEIRAO SERIE A': 'SERIE A BRASIL',
            'BRASILEIRAO SERIE B': 'SERIE B BRASIL',
        }
        df['League'] = df['League'].astype(str).str.strip().replace(_map_liga)
        # Unificar tambien Season de Brasileirao: 2026 + 2026/2027 -> 2026
        # Si no, el recuento de Jornada por League+Season vuelve a partir J1-J4 en 2 trozos
        _es_br = df['League'].isin(['SERIE A BRASIL', 'SERIE B BRASIL'])
        df.loc[_es_br, 'Season'] = '2026'
    if 'Season' in df.columns:
        df['Season'] = df['Season'].astype(str)
    if 'fixture_id' in df.columns and not df.empty:
        df = df.sort_values('Date').drop_duplicates(subset=['fixture_id'], keep='last')

    # NO RECALCULAR Jornada si el parquet ya la trae - la Jornada del parquet es la real
    # Solo recalcula si Jornada no existe o esta toda a 0 / vacia
    if not df.empty:
        _tiene_j = 'Jornada' in df.columns and pd.to_numeric(df['Jornada'], errors='coerce').fillna(0).gt(0).any()
        if not _tiene_j:
            df = df.sort_values(['League','Season','Date']).copy()
            df['Jornada'] = 0
            for (l,s), g in df.groupby(['League','Season'], sort=False):
                teams = pd.unique(pd.concat([g['HomeTeam'], g['AwayTeam']]).dropna())
                for team in teams:
                    mask = (g['HomeTeam'] == team) | (g['AwayTeam'] == team)
                    sub = g[mask].sort_values('Date')
                    if sub.empty:
                        continue
                    idxs = sub.index.to_numpy()
                    df.loc[idxs, 'Jornada'] = range(1, len(idxs)+1)

    if 'HomeAbbr' not in df.columns and 'HomeTeam' in df.columns:
        df['HomeAbbr'] = df['HomeTeam'].apply(abreviar_equipo)
        df['AwayAbbr'] = df['AwayTeam'].apply(abreviar_equipo)
    return df

@st.cache_data(show_spinner=False)
def cargar_goles_lite():
    # FILTROS lee UNICAMENTE: base_goles.parquet + uefa_nations_league_2627_goles.csv
    f_parquet = BASE / "base_goles.parquet"
    if not f_parquet.exists():
        return {}
    dg_all = pd.read_parquet(f_parquet)
    # CAPAR COREA - goles
    if 'League' in dg_all.columns:
        dg_all = dg_all[~dg_all['League'].astype(str).isin(['K LEAGUE 1', 'K LEAGUE 2'])].copy()
    # Nations League goles - unico CSV permitido en FILTROS
    try:
        _pg = BASE / "uefa_nations_league_2627_goles.csv"
        if _pg.exists():
            _dg_n = pd.read_csv(_pg, dtype=str, on_bad_lines='skip')
            if not dg_all.empty and 'fixture_id' in dg_all.columns:
                _ex = set(dg_all['fixture_id'].astype(str).str.split('.').str[0])
                _dg_n = _dg_n[~_dg_n['fixture_id'].astype(str).str.split('.').str[0].isin(_ex)]
            if not _dg_n.empty:
                dg_all = pd.concat([dg_all, _dg_n], ignore_index=True)
    except:
        pass
    ev = {}
    if dg_all.empty:
        return ev
    try:
        # RAPIDO: minuto de una vez para todos, no gol a gol
        _min_txt = dg_all['minuto'].astype(str).str.split('+', n=1).str[0]
        dg_all = dg_all.assign(_m=pd.to_numeric(_min_txt, errors='coerce').fillna(0).astype(int))
        # RAPIDO: cada equipo se normaliza UNA SOLA VEZ, no 20.000 veces
        _equipos_unicos = dg_all['equipo'].astype(str).unique()
        _map_team = {e: str(e).upper().strip() for e in _equipos_unicos}
        _map_abbr = {t: abreviar_equipo(t) for t in set(_map_team.values())}
        dg_all = dg_all.assign(_team=dg_all['equipo'].astype(str).map(_map_team))
        dg_all = dg_all[dg_all['_team'].astype(str).str.len() > 0]
        dg_all = dg_all.assign(_abbr=dg_all['_team'].map(_map_abbr))
        _gol = dg_all['goleador'].astype(str).str.strip().replace({'nan': '', 'None': ''})
        _asi = dg_all['asistente'].astype(str).str.strip().replace({'nan': '', 'None': ''})
        dg_all = dg_all.assign(_gol=_gol, _asi=_asi)
        _cols = ['_m', '_team', '_gol', '_asi', '_abbr', 'tipo', 'fixture_id']
        for fid, g in dg_all.groupby('fixture_id'):
            fid_c = str(fid).split('.')[0]
            # to_numpy() es mucho mas rapido que iterrows()
            arr = g[_cols].to_numpy()
            lista = [{"m": int(r[0]), "team": r[1], "gol": r[2], "asi": r[3], "abbr": r[4], "tipo": str(r[5]).strip() if str(r[5]).strip() else "Normal Goal"} for r in arr]
            if lista:
                lista.sort(key=lambda x: x['m'])
                ev[fid_c] = lista
    except:
        pass
    return ev

@st.cache_data(show_spinner=False)
def cargar_momentum_lite():
    f_parquet = BASE / "base_momentum.parquet"
    f_pkl = BASE / "base_momentum.pkl"
    dm = None
    if f_parquet.exists():
        dm = pd.read_parquet(f_parquet)
    elif f_pkl.exists():
        dm = pd.read_pickle(f_pkl)
    else:
        return {}, {}
    mom_by_id = {}
    mom_by_teams = {}
    try:
        for fid, g in dm.groupby('fixture_id'):
            fid_c = str(fid).split('.')[0]
            g_sorted = g.sort_values('minute')
            recs = g_sorted.to_dict('records')
            mom_by_id[fid_c] = recs
            if not g_sorted.empty:
                h_raw = str(g_sorted.iloc[0].get('home',''))
                a_raw = str(g_sorted.iloc[0].get('away',''))
                hn = normaliza_fuzzy(h_raw)
                an = normaliza_fuzzy(a_raw)
                if hn and an:
                    mom_by_teams[(hn, an)] = recs
                    mom_by_teams[(an, hn)] = recs
    except:
        pass
    return mom_by_id, mom_by_teams

df = cargar_todo_lite()
eventos = cargar_goles_lite()
momentum_by_id, momentum_by_teams = {}, {}
if df.empty:
    st.error("No CSVs encontrados en /mnt/data")
    st.stop()

# --- UI ---
if 'show_partidos' not in st.session_state:
    st.session_state.show_partidos = False
#########################

####################


######################################

####################


######################################

####################


######################################

####################


######################################

####################


######################################

####################


######################################

######################################

####################


######################################

####################


######################################

####################


######################################

####################


######################################

######################################

####################


######################################

####################


######################################

####################


######################################

####################


######################################

####################


######################################

####################


##############
@st.cache_data(show_spinner=False)
def cargar_clasificacion_main():
    import pathlib
    for p in [pathlib.Path("/mnt/data/Base-Clasificacion-Jornada.csv"), pathlib.Path(__file__).parent.resolve()/ "Base-Clasificacion-Jornada.csv"]:
        if p.exists():
            try:
                return pd.read_csv(p, on_bad_lines='skip')
            except:
                pass
    return pd.DataFrame()
df_clas_main = cargar_clasificacion_main()
clas_dict_main = {}
clas_max_j_main = {}
if not df_clas_main.empty:
    for _, rc in df_clas_main.iterrows():
        try:
            k = (normaliza(rc.get('League','')), int(rc.get('jornada_int',0)), normaliza(rc.get('Team','')))
            clas_dict_main[k] = rc
            ln = normaliza(rc.get('League',''))
            clas_max_j_main[ln] = max(clas_max_j_main.get(ln,0), int(rc.get('jornada_int',0)))
        except:
            pass
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
##############################################################################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
##############################################################################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
##############################################################################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################

filtros = st.expander("FILTROS", expanded=False)
with filtros:
    if st.button("Ocultar partidos" if st.session_state.show_partidos else "Mostrar partidos", key="toggle_partidos", use_container_width=True):
        st.session_state.show_partidos = not st.session_state.show_partidos
        st.rerun()

ligas = sorted(df['League'].dropna().unique()) if 'League' in df.columns else []
ligas = [l for l in ligas if "TUNIS" not in str(l).upper() and "TUNEZ" not in str(l).upper() and "TUNISIA" not in str(l).upper()]
c1,c2,c3,c4d = filtros.columns(4)
with c1: liga_sel = st.selectbox("Liga", ["Todas"] + ligas)
df_f = df if liga_sel == "Todas" else df[df['League'] == liga_sel]
_TUNIS_EQ = {"STADE TUNISIEN","ES METLAOUI","ES HAMMAM SOUSSE","US MONASTIRIENNE","CS SFAXIEN","ES TUNIS","OLYMPIQUE BEJA","AS MARSA","JEUNESSE SPORTIVE OMRANE","ES SAHEL","CA BIZERTIN","PROGRES SAKIET EDDAIER","US BEN GUERDANE","CLUB AFRICAIN"}
df_f = df_f[~df_f['HomeTeam'].astype(str).str.upper().isin(_TUNIS_EQ) & ~df_f['AwayTeam'].astype(str).str.upper().isin(_TUNIS_EQ)]
# FIX TEMPORADA NUEVA J1/J2 - solo J-League empieza 07/08/2026 (K League NO)
if not df_f.empty and 'Date' in df_f.columns:
    try:
        mask_new = df_f['League'].astype(str).str.contains('J1 League|J2 League', case=False, na=False)
        if mask_new.any():
            df_f = df_f[~mask_new | (df_f['Date'] >= pd.to_datetime('2026-08-07'))].copy()
    except:
        pass

# --- FILTRO FECHA POR LIGA ---
if not df_f.empty and 'Date' in df_f.columns:
    try:
        fechas_unicas = sorted(df_f['Date'].dropna().dt.date.unique(), reverse=True)
        fechas_str = ["Todas"] + [d.strftime("%d/%m/%Y") for d in fechas_unicas]
    except:
        fechas_unicas = []
        fechas_str = ["Todas"]
else:
    fechas_unicas = []
    fechas_str = ["Todas"]

with c4d:
    fecha_sel_str = st.selectbox("Desde fecha", fechas_str, key="fecha_desde")

if fecha_sel_str != "Todas" and fechas_unicas:
    try:
        fecha_sel_date = pd.to_datetime(fecha_sel_str, dayfirst=True).date()
        mask_fecha = df_f['Date'].dt.date >= fecha_sel_date
        df_f = df_f[mask_fecha]
    except:
        pass

# Equipo lista - BASE YA NORMALIZADA V5
if not df_f.empty:
    equipos = sorted(pd.concat([df_f['HomeTeam'], df_f['AwayTeam']]).dropna().astype(str).str.upper().unique().tolist())
else:
    equipos = []

with c2: eq1 = st.selectbox("Equipo 1", ["Ninguno"] + equipos, key="eq1_main")
with c3: eq1_loc = st.selectbox("Eq1 Condición", ["Todos","Local","Visitante"], key="eq1loc")

# --- NUEVO: COINCIDIR FECHAS -> AUTO EQUIPO 2 (FUTURO) ---
@st.cache_data(show_spinner=False)
def _cargar_cal_completo():
    import pathlib
    for p in [pathlib.Path("/mnt/data/calendario_completo_2026_2027.csv"), pathlib.Path("calendario_completo_2026_2027.csv"), pathlib.Path(__file__).parent / "calendario_completo_2026_2027.csv"]:
        if p.exists():
            try:
                _dfc = pd.read_csv(p, on_bad_lines='skip')
                _dfc['Date'] = pd.to_datetime(_dfc['Date'], dayfirst=True, errors='coerce')
                return _dfc
            except:
                pass
    return pd.DataFrame()

_df_cal = _cargar_cal_completo()
if not _df_cal.empty and 'Date' in _df_cal.columns:
    try:
        fechas_cal_unicas = sorted(_df_cal['Date'].dropna().dt.date.unique())
        fechas_cal_str = [d.strftime("%d/%m/%Y") for d in fechas_cal_unicas]
    except:
        fechas_cal_str = fechas_str
else:
    fechas_cal_str = fechas_str

# Coincidir fechas (futuro) quitado

c4,c5 = filtros.columns(2)
with c4:
    lista_eq2 = [e for e in equipos if e.upper() != str(eq1).upper()]
    default_idx = 0
    eq2 = st.selectbox("Equipo 2", ["Ninguno"] + lista_eq2, index=default_idx, key="eq2_main")
with c5: eq2_loc = st.selectbox("Eq2 Condición", ["Todos","Local","Visitante"], key="eq2loc")

# --- BUSCADOR POR % ---
c6,c7,c8 = filtros.columns([2,1,1])
with c6:
    filtro_tipo = st.selectbox("Filtro %", ["Ninguno","Ambos SI","Ambos NO","Over 2.5","Over 2.5+BTTS SI","Under 2.5","HT Over 0.5","HT Over 1.5","Corners Over 9.5","Corners Under 9.5","Amarillas Over 4.5","Amarillas Under 4.5","Tiros Puerta Over 8.5","Tiros Puerta Under 8.5","Tiros Totales Over 24.5","Tiros Totales Under 24.5","Faltas Over 24.5","Faltas Under 24.5","Gana","Pierde","Empata","GanaEmpata","GanaPierde","PierdeEmpata"], key="filtro_tipo")
with c7:
    filtro_pct = st.number_input("% mínimo", min_value=0, max_value=100, value=60, step=5, key="filtro_pct")
with c8:
    modo_stats = st.selectbox("Detalle stats", ["ON","OFF"], key="modo_stats")
mostrar_partidos_filtro = st.selectbox("Mostrar partidos", ["NO","SI"], key="mostrar_partidos_filtro")
detalle_filtros = st.selectbox("Detalle filtros", ["OFF","ON"], key="detalle_filtros")

c9,c_min1,c_min2 = filtros.columns([1,1,1])
with c9:
    modo_jugadores = st.selectbox("JUGADORES", ["ON","OFF"], key="jugadores")
with c_min1:
    min_desde_raw = st.text_input("MIN DESDE", key="min_desde", placeholder="-")
with c_min2:
    min_hasta_raw = st.text_input("MIN HASTA", key="min_hasta", placeholder="-")

def parse_min(v):
    try:
        if v is None or str(v).strip() in ["", "-", "–", "—"]:
            return None
        return int(str(v).strip().replace("'", ""))
    except:
        return None

MIN_DESDE = parse_min(min_desde_raw)
MIN_HASTA = parse_min(min_hasta_raw)

# --- FILTRO VECTORIZADO - BASE YA NORMALIZADA V5 ---
def filtrar_equipo(dframe, equipo, condicion):
    if equipo == "Ninguno" or dframe.empty:
        return dframe.iloc[0:0] if equipo!= "Ninguno" else dframe
    n_eq = str(equipo).strip().upper()
    if 'HomeNorm' not in dframe.columns:
        dframe = dframe.copy()
        dframe['HomeNorm'] = dframe['HomeTeam'].astype(str).str.upper()
        dframe['AwayNorm'] = dframe['AwayTeam'].astype(str).str.upper()
    if condicion == "Local":
        return dframe[dframe['HomeNorm']==n_eq]
    if condicion == "Visitante":
        return dframe[dframe['AwayNorm']==n_eq]
    return dframe[(dframe['HomeNorm']==n_eq) | (dframe['AwayNorm']==n_eq)]

if eq1!= "Ninguno" and eq2!= "Ninguno":
    df_eq1 = filtrar_equipo(df_f, eq1, eq1_loc)
    df_eq2 = filtrar_equipo(df_f, eq2, eq2_loc)
    modo_doble = True
elif eq1!= "Ninguno":
    df_mostrar = filtrar_equipo(df_f, eq1, eq1_loc)
    modo_doble = False
elif eq2!= "Ninguno":
    df_mostrar = filtrar_equipo(df_f, eq2, eq2_loc)
    modo_doble = False
else:
    df_mostrar = df_f
    modo_doble = False

# --- MINI RESUMEN FILTROS - para ver si filtra bien ---
try:
    _n_base = len(df_f)
    _n_out = (len(df_eq1) + len(df_eq2)) if modo_doble else len(df_mostrar)
    _min_txt = f"{min_desde_raw or '-'} -> {min_hasta_raw or '-'}"
    _filtro_txt = f"{filtro_tipo} >= {filtro_pct}%" if filtro_tipo != "Ninguno" else "Ninguno"
    st.markdown(
        f"<div style='font-family:monospace;font-size:10px;color:#000;font-weight:900;background:#f0f0f0;border:1px solid #0A2342;border-radius:6px;padding:6px 8px;margin:8px 0;white-space:pre-wrap;word-break:break-word'>"
        f"FILTROS | Liga={liga_sel} | Desde fecha={fecha_sel_str} | "
        f"Eq1={eq1} ({eq1_loc}) | Eq2={eq2} ({eq2_loc}) | "
        f"Filtro%={_filtro_txt} | Stats={modo_stats} | Jugadores={modo_jugadores} | MIN={_min_txt} | "
        f"Partidos={_n_out}/{_n_base}</div>",
        unsafe_allow_html=True,
    )
except:
    pass

def fmt_rapido(r, eq_refs_norm, current_eq_norm, current_eq_orig):
    j = int(r.get('Jornada',0) or 0)
    h = str(r.get('HomeTeam','')); a = str(r.get('AwayTeam',''))
    hab = h.strip()
    aab = a.strip()
    try: hg = int(float(r.get('FTHG',0) or 0)); ag = int(float(r.get('FTAG',0) or 0))
    except: hg = 0; ag = 0
    try: hthg = int(float(r.get('HTHG',0) or 0)); htag = int(float(r.get('HTAG',0) or 0))
    except: hthg = 0; htag = 0

    col = "#0A2342"
    if eq_refs_norm:
        hn = normaliza(h); an = normaliza(a)
        for ern in eq_refs_norm:
            if ern == hn and hg > ag: col = "#0f8105"
            if ern == an and ag > hg: col = "#0f8105"
            if ern == hn and hg < ag: col = "#f31818"
            if ern == an and ag < hg: col = "#f31818"
            if ern == hn and hg == ag: col = "#8B4513"
            if ern == an and hg == ag: col = "#8B4513"
    else:
        if hg == ag:
            col = "#8B4513"

    mins_1t = []
    mins_2t = []
    marc_h, marc_a = 0, 0
    try:
        fid = str(r.get('fixture_id','')).split('.')[0]
        home_abbr_fix = str(r.get('HomeAbbr','')).strip().upper()
        h_norm = str(r.get('HomeTeam','')).upper().strip(); a_norm = str(r.get('AwayTeam','')).upper().strip()
        _evs_fid = eventos.get(fid, [])
        _tot_ev = len([e for e in _evs_fid if 'Missed' not in str(e.get('tipo',''))])
        _todos_cero = len(_evs_fid) > 1 and all(int(e.get('m', 0)) == 0 for e in _evs_fid)
        if _tot_ev != hg + ag or _todos_cero:
            _evs_fid = []
        for ev in _evs_fid:
            m = ev['m']; team = ev['team']
            gol = ev.get('gol',''); asi = ev.get('asi','')
            if team == h_norm:
                abbr = r.get('HomeAbbr') or abreviar_equipo(r.get('HomeTeam',''))
            elif team == a_norm:
                abbr = r.get('AwayAbbr') or abreviar_equipo(r.get('AwayTeam',''))
            else:
                abbr = ev.get('abbr') or abreviar_equipo(team)
            if not abbr or abbr == "XXX":
                abbr = "A."
            tipo_ev = ev.get('tipo','Normal Goal')
            es_fallado = 'Missed' in tipo_ev
            es_propia = 'Own Goal' in tipo_ev

            if not es_fallado:
                if es_propia:
                    # gol en propia: cuenta para el rival
                    if team == h_norm:
                        marc_a += 1
                    else:
                        marc_h += 1
                else:
                    if team == h_norm:
                        marc_h += 1
                    else:
                        marc_a += 1
            alterador = f" {marc_h}-{marc_a}"
            if es_fallado:
                alterador = (alterador + " [PEN FALLADO]") if alterador else " [PEN FALLADO]"

            # --- NO filtrar goles aquí, el filtro de partido se hace fuera ---

            es_mio = any(ern in team or team in ern for ern in eq_refs_norm) if eq_refs_norm else False
            mj = globals().get('modo_jugadores', 'OFF')
            def abrev(n):
                s = str(n).strip()
                if not s or s.lower() == 'nan': return ""
                p = s.split()
                if len(p) == 1: return p[0]
                return f"{p[0][0]}. {p[-1]}"
            gol_raw = str(gol).strip()
            asi_raw = str(asi).strip()
            if gol_raw.lower() == 'nan': gol_raw = ""
            if asi_raw.lower() == 'nan': asi_raw = ""
            gol_ab = abrev(gol_raw).upper()
            asi_ab = abrev(asi_raw).lower()

            # si no hay goleador, no intentes pintar "" ()
            if mj == "ON" and gol_raw and gol_ab:
                txt_extra = f' "{gol_ab}" ({asi_ab})({abbr}){alterador}' if asi_ab else f' "{gol_ab}" ({abbr}){alterador}'
            else:
                txt_extra = f'({abbr}){alterador}'

            if not txt_extra.strip():
                txt_extra = f'({abbr}){alterador}'

            is_local = (team == h_norm)
            es_mio = any(ern in team or team in ern for ern in eq_refs_norm) if eq_refs_norm else False
            filtro_activo = (MIN_DESDE is not None or MIN_HASTA is not None)
            en_rango = (MIN_DESDE is None or m >= MIN_DESDE) and (MIN_HASTA is None or m <= MIN_HASTA)
            # ahora color del gol = color del resultado si es mi equipo, resto BLANCO para verse
            color_gol = col if es_mio else "#000000"
            deco = ""
            if filtro_activo and en_rango:
                bold = "font-weight:900;"
                gris = "background:#D3D3D3; border-radius:3px; padding:1px 4px;"
            else:
                bold = ""
                gris = ""
            extra_style = f"{deco} {bold}"
            if mj == "ON" and gol_ab:
                extra_jug = f' "{gol_ab}"' + (f' ({asi_ab})' if asi_ab else '')
            else:
                extra_jug = ""
            min_txt = f"<span style='font-size:12px; {bold} {gris}'>{m}'</span>"
            bolita = "⚽"
            if is_local:
                html_gol = f"<div style='text-align:left; color:{color_gol}; {extra_style} margin:0; padding:0; line-height:1.0; font-size:11px'>{min_txt} {alterador.strip()}{extra_jug} {bolita}</div>"
            else:
                html_gol = f"<div style='text-align:right; color:{color_gol}; {extra_style} margin:0; padding:0; line-height:1.0; font-size:11px'>{bolita} {min_txt} {alterador.strip()}{extra_jug}</div>"
            if m <= 45:
                mins_1t.append(html_gol)
            else:
                mins_2t.append(html_gol)
    except: pass

    if not mins_1t and not mins_2t:
        pass

    # separador 1T/2T linea continua gris flojita ancho completo
    sep_1t = "<div style='display:flex;align-items:center;gap:8px;margin:6px 0'><div style='flex:1;height:1px;background:#D3D3D3'></div><span style='color:#A9A9A9;font-weight:900;font-size:9px;white-space:nowrap'>1T</span><div style='flex:1;height:1px;background:#D3D3D3'></div></div>"
    sep_2t = "<div style='display:flex;align-items:center;gap:8px;margin:6px 0'><div style='flex:1;height:1px;background:#D3D3D3'></div><span style='color:#A9A9A9;font-weight:900;font-size:9px;white-space:nowrap'>2T</span><div style='flex:1;height:1px;background:#D3D3D3'></div></div>"
    if mins_1t and mins_2t:
        txt_mins = sep_1t + "".join(mins_1t) + sep_2t + "".join(mins_2t)
    elif mins_1t:
        txt_mins = sep_1t + "".join(mins_1t)
    elif mins_2t:
        txt_mins = sep_2t + "".join(mins_2t)
    else:
        txt_mins = "-"

    # --- MOMENTUM DESACTIVADO TOTAL - CERO GRAFICAS ---
    mom_html = ""

    # Si hay filtro MIN y no hay goles en ese rango, no renderizar - DESACTIVADO para no limitar
    pass

    # FIX L/V - ahora sí usa el equipo del bloque
    loc_tag = ""
    if current_eq_orig:
        if r.get('HomeTeam','') == current_eq_orig: loc_tag = " (L)"
        elif r.get('AwayTeam','') == current_eq_orig: loc_tag = " (V)"

    # extra stats - ON muestra todo diferenciado con color / OFF normal
    extra = ""
    try:
        def _iv(v):
            try:
                if v is None or pd.isna(v): return None
                return int(float(v))
            except: return None

        if 'modo_stats' in locals() or 'modo_stats' in globals():
            ms = modo_stats
        else:
            ms = "OFF"

        # --- ROJAS AUTO DESACTIVADO ---

        if ms == "ON":
            hy = _iv(r.get('HY')); ay = _iv(r.get('AY'))
            hr = _iv(r.get('HR')); ar = _iv(r.get('AR'))
            hc = _iv(r.get('HC')); ac = _iv(r.get('AC'))
            hst = _iv(r.get('HST')); ast = _iv(r.get('AST'))
            hs = _iv(r.get('HS')); _as = _iv(r.get('AS'))
            hf = _iv(r.get('HF')); af = _iv(r.get('AF'))
            hsv = _iv(r.get('HomeSaves')); asv = _iv(r.get('AwaySaves'))

            hp = _iv(r.get('HomePasses')); ap = _iv(r.get('AwayPasses'))
            hpos = _iv(r.get('HomePos')); apos = _iv(r.get('AwayPos'))

            if (hy is not None or ay is not None) and ((hy or 0) + (ay or 0) > 0):
                extra += f" <span style='color:#b8860b'>Amarillas Local {hy if hy is not None else '-'} - Visitante {ay if ay is not None else '-'}</span><br>"
            if (hr is not None or ar is not None) and ((hr or 0) + (ar or 0) > 0):
                extra += f" <span style='color:#FF0000'>Rojas Local {hr if hr is not None else '-'} - Visitante {ar if ar is not None else '-'}</span><br>"
            if (hc is not None or ac is not None) and ((hc or 0) + (ac or 0) > 0):
                extra += f" <span style='color:#1E90FF'>Corners Local {hc if hc is not None else '-'} - Visitante {ac if ac is not None else '-'}</span><br>"
            if (hst is not None or ast is not None) and ((hst or 0) + (ast or 0) > 0):
                extra += f" <span style='color:#0066cc'>Tiros Puerta Local {hst if hst is not None else '-'} - Visitante {ast if ast is not None else '-'}</span><br>"
            if (hs is not None or _as is not None) and ((hs or 0) + (_as or 0) > 0):
                extra += f" <span style='color:#004080'>Tiros Totales Local {hs if hs is not None else '-'} - Visitante {_as if _as is not None else '-'}</span><br>"
            if (hf is not None or af is not None) and ((hf or 0) + (af or 0) > 0):
                extra += f" <span style='color:#666'>Faltas Local {hf if hf is not None else '-'} - Visitante {af if af is not None else '-'}</span><br>"
            if (hsv is not None or asv is not None) and ((hsv or 0) + (asv or 0) > 0):
                extra += f" <span style='color:#008080'>Paradas Local {hsv if hsv is not None else '-'} - Visitante {asv if asv is not None else '-'}</span><br>"
            if (hp is not None or ap is not None) and ((hp or 0) + (ap or 0) > 0):
                extra += f" <span style='color:#2E8B57'>Pases Local {hp if hp is not None else '-'} - Visitante {ap if ap is not None else '-'}</span><br>"
            if (hpos is not None or apos is not None) and ((hpos or 0) + (apos or 0) > 0):
                extra += f" <span style='color:#8B4513'>Posesion Local {hpos if hpos is not None else '-'}% - Visitante {apos if apos is not None else '-'}%</span><br>"
        else:
            # OFF - comportamiento original tuyo
            if "Corners" in filtro_tipo:
                hc = r.get('HC'); ac = r.get('AC')
                if hc is not None and ac is not None and pd.notna(hc) and pd.notna(ac):
                    tot_c = int(float(hc)+float(ac))
                    extra += f" <span style='color:#555'>[{tot_c}c]</span>"
            if "Amarillas" in filtro_tipo:
                hy = r.get('HY'); ay = r.get('AY')
                if hy is not None and ay is not None and pd.notna(hy) and pd.notna(ay):
                    tot_y = int(float(hy)+float(ay))
                    extra += f" <span style='color:#b8860b'>[{tot_y}y]</span>"
            if "Tiros Puerta" in filtro_tipo:
                hst = r.get('HST'); ast = r.get('AST')
                if hst is not None and ast is not None and pd.notna(hst) and pd.notna(ast):
                    tot_sot = int(float(hst)+float(ast))
                    extra += f" <span style='color:#0066cc'>[{tot_sot}tp]</span>"
            if "Tiros Totales" in filtro_tipo:
                hs = r.get('HS'); _as = r.get('AS')
                if hs is not None and _as is not None and pd.notna(hs) and pd.notna(_as):
                    tot_s = int(float(hs)+float(_as))
                    extra += f" <span style='color:#0066cc'>[{tot_s}t]</span>"
            if "Faltas" in filtro_tipo:
                hf = r.get('HF'); af = r.get('AF')
                if hf is not None and af is not None and pd.notna(hf) and pd.notna(af):
                    tot_f = int(float(hf)+float(af))
                    extra += f" <span style='color:#888'>[{tot_f}f]</span>"
    except: pass

    # G/E/P del equipo seleccionado: 1P / FINAL
    def res_eq(gf, gc):
        if gf > gc: return "G"
        if gf == gc: return "E"
        return "P"

    es_local = current_eq_orig and r.get('HomeTeam','') == current_eq_orig
    es_visit = current_eq_orig and r.get('AwayTeam','') == current_eq_orig

    if es_local:
        r1 = res_eq(hthg, htag)
        rF = res_eq(hg, ag)
        btts_txt = f"{r1}/{rF}"
    elif es_visit:
        r1 = res_eq(htag, hthg)
        rF = res_eq(ag, hg)
        btts_txt = f"{r1}/{rF}"
    else:
        btts = hg > 0 and ag > 0
        btts_txt = "G/G" if btts else "NG/NG"

    col_j = "#0A2342"
    # --- CLASIFICACION ---
    clas_html = ""
    try:
        lg_norm = normaliza(r.get('League',''))
        j_act = int(j)
        j_max = clas_max_j_main.get(lg_norm, j_act)
        def _get_main(jn, team_norm):
            return clas_dict_main.get((lg_norm, jn, team_norm))
        _h_norm_clas = hn if 'hn' in locals() else normaliza(h)
        _a_norm_clas = an if 'an' in locals() else normaliza(a)
        rh_act = _get_main(j_max, _h_norm_clas)
        ra_act = _get_main(j_max, _a_norm_clas)
        if rh_act is not None and ra_act is not None:
            txt_actual_main = f"({int(rh_act.get('Pts',0))}pts){int(rh_act.get('Pos',0))}º vs {int(ra_act.get('Pos',0))}º({int(ra_act.get('Pts',0))}pts) actual"
            clas_html = f"<div style='text-align:center;margin:3px 0;'><span style='background:#E8E8E8;color:#000;padding:1px 6px;border-radius:3px;font-size:10px;font-weight:900;'>{txt_actual_main}</span></div>"
    except:
        clas_html = ""
    # --- TODA LA LINEA COLOREADA + SUBRAYADO EQUIPO FILTRO ---
    h_norm_chk = normaliza(h)
    a_norm_chk = normaliza(a)
    col_line = col_j
    h_html = h
    a_html = a
    if current_eq_norm:
        col_line = col
        if h_norm_chk == current_eq_norm:
            h_html = f"<span style='background:#a0a0a0;color:#000;padding:2px 8px;border-radius:3px;font-weight:900'>{h}</span>"
        elif a_norm_chk == current_eq_norm:
            a_html = f"<span style='background:#a0a0a0;color:#000;padding:2px 8px;border-radius:3px;font-weight:900'>{a}</span>"
    # REMONTADA - primer gol del partido. 'equipo' ya es el que marca, tambien en Own Goal. No se le da la vuelta.
    _rem_txt = ""
    if current_eq_norm:
        try:
            _fid_rem = str(r.get('fixture_id','')).split('.')[0]
            _sel_n = str(current_eq_norm).upper().strip()
            for _e0 in sorted(eventos.get(_fid_rem, []), key=lambda x: x.get('m',0)):
                if 'Missed' in str(_e0.get('tipo','')): continue
                _benef0 = str(_e0.get('team','')).upper().strip()
                _enc0 = a_norm_chk if _benef0 == h_norm_chk else h_norm_chk
                _gf0, _ga0 = (hg, ag) if _sel_n == h_norm_chk else (ag, hg)
                if _enc0 == _sel_n:
                    if _gf0 > _ga0: _rem_txt = "<span style='background:#00c800;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>RE-GANA</span>"
                    elif _gf0 == _ga0: _rem_txt = "<span style='background:#ffcc00;color:#000;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>RE-EMPATA</span>"
                elif _benef0 == _sel_n:
                    if _gf0 == _ga0: _rem_txt = "<span style='background:#ffcc00;color:#000;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>LE REMONTAN-EMPATE</span>"
                    elif _gf0 < _ga0: _rem_txt = "<span style='background:#ff0000;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>LE REMONTAN-PIERDE</span>"
                break
        except:
            _rem_txt = ""
    return f"<div style='font-family:monospace;font-size:11px;padding:8px 6px;border:2px solid #0A2342;border-radius:10px;line-height:1.2;max-width:380px;margin:10px auto;background:#ffffff;color:#000;box-shadow:0 2px 6px rgba(0,0,0,0.15)'><div style='text-align:left;color:{col_line};font-weight:900'><span style='background:{col};color:#fff;padding:1px 5px;border-radius:3px;font-weight:900;margin-right:4px'>{btts_txt}</span> <span style='background:#0A2342;color:#fff;padding:2px 8px;border-radius:6px;font-weight:900'>Jornada {j}</span> {h_html} vs {a_html} {_rem_txt}</div>{clas_html}<div style='text-align:center;font-weight:900;word-break:break-word'>{extra}</div><div style='text-align:center;font-weight:900;margin-top:4px'><span style='background:#E8E8E8;color:#000;padding:2px 10px;border-radius:3px;border:1px solid #0A2342'>Final {hg}-{ag}</span></div><div style='text-align:center;color:#666;font-weight:700;font-size:10px;margin-top:2px'>[1ª parte {hthg}-{htag}]</div><div style='color:#000;white-space:normal;word-break:break-word;line-height:1.1;margin-top:3px'>{txt_mins}</div>{mom_html}</div>"

eq_refs_orig = [e for e in [eq1, eq2] if e!= "Ninguno"]
eq_refs_norm = [str(e).upper().strip() for e in eq_refs_orig]

html = ""

# mensaje ocultos borrado

# MODO FILTRO POR % - PRIORITARIO
if st.session_state.show_partidos and filtro_tipo!= "Ninguno":
    def get_val(r, keys):
        for k in keys:
            if k in r and pd.notna(r.get(k)):
                try: return float(r.get(k))
                except: pass
        return None
    def cumple(r, team_norm=None):
        try: hg = int(float(r.get('FTHG',0) or 0)); ag = int(float(r.get('FTAG',0) or 0))
        except: hg=0; ag=0
        try: hthg = int(float(r.get('HTHG',0) or 0)); htag = int(float(r.get('HTAG',0) or 0))
        except: hthg=0; htag=0
        hc = get_val(r, ['HC']) or 0; ac = get_val(r, ['AC']) or 0
        tot_c = get_val(r, ['Corners','TotalCorners'])
        if tot_c is None: tot_c = hc + ac
        hy = get_val(r, ['HY']) or 0; ay = get_val(r, ['AY']) or 0
        tot_y = get_val(r, ['YellowCards'])
        if tot_y is None: tot_y = hy + ay
        hst = get_val(r, ['HST']) or 0; ast = get_val(r, ['AST']) or 0
        tot_sot = get_val(r, ['SOT'])
        if tot_sot is None: tot_sot = hst + ast
        hs = get_val(r, ['HS']) or 0; _as = get_val(r, ['AS']) or 0
        tot_s = get_val(r, ['Shots'])
        if tot_s is None: tot_s = hs + _as
        hf = get_val(r, ['HF']) or 0; af = get_val(r, ['AF']) or 0
        tot_f = get_val(r, ['Fouls'])
        if tot_f is None: tot_f = hf + af
        if filtro_tipo == "Ambos SI": return hg>0 and ag>0
        if filtro_tipo == "Ambos NO": return not (hg>0 and ag>0)
        if filtro_tipo == "Over 2.5+BTTS SI": return (hg+ag) > 2.5 and hg>0 and ag>0
        if filtro_tipo == "Over 2.5": return (hg+ag) > 2.5
        if filtro_tipo == "Under 2.5": return (hg+ag) < 2.5
        if filtro_tipo == "HT Over 0.5": return (hthg+htag) > 0.5
        if filtro_tipo == "HT Over 1.5": return (hthg+htag) > 1.5
        if filtro_tipo == "Corners Over 9.5": return tot_c > 9.5
        if filtro_tipo == "Corners Under 9.5": return tot_c < 9.5 and tot_c>0
        if filtro_tipo == "Amarillas Over 4.5": return tot_y > 4.5
        if filtro_tipo == "Amarillas Under 4.5": return tot_y <= 4.5
        if filtro_tipo == "Tiros Puerta Over 8.5": return tot_sot > 8.5
        if filtro_tipo == "Tiros Puerta Under 8.5": return tot_sot < 8.5 and tot_sot>0
        if filtro_tipo == "Tiros Totales Over 24.5": return tot_s > 24.5
        if filtro_tipo == "Tiros Totales Under 24.5": return tot_s < 24.5 and tot_s>0
        if filtro_tipo == "Faltas Over 24.5": return tot_f > 24.5
        if filtro_tipo == "Faltas Under 24.5": return tot_f < 24.5 and tot_f>0
        # --- NUEVOS: resultado relativo al equipo ---
        if team_norm is not None:
            hn = normaliza(r.get('HomeTeam','')); an = normaliza(r.get('AwayTeam',''))
            if team_norm == hn: gf, gc = hg, ag
            elif team_norm == an: gf, gc = ag, hg
            else: return False
            if filtro_tipo == "Gana": return gf > gc
            if filtro_tipo == "Pierde": return gf < gc
            if filtro_tipo == "Empata": return gf == gc
            if filtro_tipo == "GanaEmpata": return gf >= gc
            if filtro_tipo == "GanaPierde": return gf != gc
            if filtro_tipo == "PierdeEmpata": return gf <= gc
        return False

    columnas = set(df_f.columns)
    hay_datos = True
    if "Corners" in filtro_tipo and not ({"HC","AC","Corners"}.intersection(columnas)):
        st.warning(f"⚠️ {liga_sel} no tiene corners"); hay_datos=False
    if "Amarillas" in filtro_tipo and not ({"HY","AY"}.intersection(columnas)):
        st.warning(f"⚠️ {liga_sel} no tiene amarillas"); hay_datos=False

    if hay_datos:
        equipos_con_loc = []
        if eq1!= "Ninguno":
            equipos_con_loc.append((eq1, eq1_loc))
        if eq2!= "Ninguno":
            equipos_con_loc.append((eq2, eq2_loc))

        if equipos_con_loc:
            equipos_a_chequear = equipos_con_loc
        else:
            base_eq = equipos if liga_sel!="Todas" else sorted(pd.unique(pd.concat([df['HomeTeam'], df['AwayTeam']]).dropna()).tolist())
            equipos_a_chequear = [(t, "Todos") for t in base_eq]

        calificados = []
        _df_f_sin_nations = df_f[~df_f['League'].astype(str).str.contains('NATIONS', case=False, na=False)] if 'League' in df_f.columns else df_f
        for team, loc_cond in equipos_a_chequear:
            d_team = filtrar_equipo(_df_f_sin_nations, team, loc_cond)
            if len(d_team) < 1:
                continue
            # para filtros de stats, excluye partidos sin dato para no penalizar %
            if "Corners" in filtro_tipo:
                d_team_valid = d_team[(pd.to_numeric(d_team['HC'], errors='coerce').fillna(0) + pd.to_numeric(d_team['AC'], errors='coerce').fillna(0)) > 0]
            elif "Amarillas" in filtro_tipo:
                d_team_valid = d_team[(pd.to_numeric(d_team['HY'], errors='coerce').fillna(0) + pd.to_numeric(d_team['AY'], errors='coerce').fillna(0)) > 0]
            elif "Tiros Puerta" in filtro_tipo:
                d_team_valid = d_team[(pd.to_numeric(d_team['HST'], errors='coerce').fillna(0) + pd.to_numeric(d_team['AST'], errors='coerce').fillna(0)) > 0]
            elif "Tiros Totales" in filtro_tipo:
                d_team_valid = d_team[(pd.to_numeric(d_team['HS'], errors='coerce').fillna(0) + pd.to_numeric(d_team['AS'], errors='coerce').fillna(0)) > 0]
            elif "Faltas" in filtro_tipo:
                d_team_valid = d_team[(pd.to_numeric(d_team['HF'], errors='coerce').fillna(0) + pd.to_numeric(d_team['AF'], errors='coerce').fillna(0)) > 0]
            else:
                d_team_valid = d_team
            if len(d_team_valid) < 1:
                continue
            c_ok = 0
            jornadas_ok = []
            t_norm = normaliza(team)
            _c_loc_ok = 0; _c_loc_tot = 0; _c_vis_ok = 0; _c_vis_tot = 0
            for _, rr in d_team_valid.iterrows():
                _es_loc_c = (normaliza(rr.get('HomeTeam','')) == t_norm)
                if _es_loc_c: _c_loc_tot += 1
                else: _c_vis_tot += 1
                if cumple(rr.to_dict(), t_norm):
                    c_ok+=1
                    if _es_loc_c: _c_loc_ok += 1
                    else: _c_vis_ok += 1
                    try: jornadas_ok.append(int(float(rr.get('Jornada',0))))
                    except: pass
            pct = (c_ok / len(d_team_valid) * 100) if len(d_team_valid)>0 else 0
            if pct >= filtro_pct:
                calificados.append((team, loc_cond, pct, len(d_team_valid), c_ok, sorted(jornadas_ok), _c_loc_ok, _c_loc_tot, _c_vis_ok, _c_vis_tot))

        calificados = sorted(calificados, key=lambda x: x[2], reverse=True)

    if not calificados:
        st.info(f"Ningún equipo cumple {filtro_tipo} >= {filtro_pct}%")
    else:
        # --- PRECALCULO RAPIDO FILTROS: 1 sola pasada por df_f, no 1 por equipo ---
        _MAP_J_FILTROS = {}
        _GEP_FILTROS = {}
        _GEP_LV_FILTROS = {}
        _BTTS_FILTROS = {}
        _OVER_FILTROS = {}
        _HT_FILTROS = {}
        _LIGA_COUNT_FILTROS = {}
        for _, _rr0 in df_f.iterrows():
            try:
                _h0 = str(_rr0.get('HomeTeam','')).upper(); _a0 = str(_rr0.get('AwayTeam','')).upper()
                _hg0 = int(float(_rr0.get('FTHG',0) or 0)); _ag0 = int(float(_rr0.get('FTAG',0) or 0))
                try: _hthg0 = int(float(_rr0.get('HTHG',0) or 0)); _htag0 = int(float(_rr0.get('HTAG',0) or 0))
                except: _hthg0 = 0; _htag0 = 0
                _j0 = int(float(_rr0.get('Jornada',0) or 0))
                _lg0 = str(_rr0.get('League',''))
                for _tm0, _gf0, _gc0 in ((_h0, _hg0, _ag0), (_a0, _ag0, _hg0)):
                    _MAP_J_FILTROS[(_tm0, _j0)] = (_hg0, _ag0, _tm0 == _h0, _hthg0, _htag0)
                    _g0 = _GEP_FILTROS.get(_tm0, [0, 0, 0])
                    if _gf0 > _gc0: _g0[0] += 1
                    elif _gf0 == _gc0: _g0[1] += 1
                    else: _g0[2] += 1
                    _GEP_FILTROS[_tm0] = _g0
                    _glv = _GEP_LV_FILTROS.get(_tm0, [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
                    if _tm0 == _h0:
                        _glv[9] += 1
                    else:
                        _glv[10] += 1
                    if _gf0 > _gc0:
                        _glv[0] += 1
                        if _tm0 == _h0:
                            _glv[3] += 1
                        else:
                            _glv[6] += 1
                    elif _gf0 == _gc0:
                        _glv[1] += 1
                        if _tm0 == _h0:
                            _glv[4] += 1
                        else:
                            _glv[7] += 1
                    else:
                        _glv[2] += 1
                        if _tm0 == _h0:
                            _glv[5] += 1
                        else:
                            _glv[8] += 1
                    _GEP_LV_FILTROS[_tm0] = _glv
                    _b0 = _BTTS_FILTROS.get(_tm0, [0, 0, 0, 0, 0, 0])
                    _b0[1] += 1
                    if _hg0 > 0 and _ag0 > 0:
                        _b0[0] += 1
                    if _tm0 == _h0:
                        _b0[3] += 1
                        if _hg0 > 0 and _ag0 > 0:
                            _b0[2] += 1
                    else:
                        _b0[5] += 1
                        if _hg0 > 0 and _ag0 > 0:
                            _b0[4] += 1
                    _BTTS_FILTROS[_tm0] = _b0
                    _o0 = _OVER_FILTROS.get(_tm0, [0, 0, 0, 0, 0, 0])
                    _o0[1] += 1
                    if _hg0 + _ag0 > 2.5:
                        _o0[0] += 1
                    if _tm0 == _h0:
                        _o0[3] += 1
                        if _hg0 + _ag0 > 2.5:
                            _o0[2] += 1
                    else:
                        _o0[5] += 1
                        if _hg0 + _ag0 > 2.5:
                            _o0[4] += 1
                    _OVER_FILTROS[_tm0] = _o0
                    _ht0 = _HT_FILTROS.get(_tm0, [0, 0, 0, 0, 0, 0])
                    _ht0[1] += 1
                    try: _hthg0 = int(float(_rr0.get('HTHG',0) or 0)); _htag0 = int(float(_rr0.get('HTAG',0) or 0))
                    except: _hthg0 = 0; _htag0 = 0
                    if _hthg0 + _htag0 > 0.5:
                        _ht0[0] += 1
                    if _tm0 == _h0:
                        _ht0[3] += 1
                        if _hthg0 + _htag0 > 0.5:
                            _ht0[2] += 1
                    else:
                        _ht0[5] += 1
                        if _hthg0 + _htag0 > 0.5:
                            _ht0[4] += 1
                    _HT_FILTROS[_tm0] = _ht0
                    _dc0 = _LIGA_COUNT_FILTROS.setdefault(_tm0, {})
                    _dc0[_lg0] = _dc0.get(_lg0, 0) + 1
            except:
                pass
        _LIGA_FILTROS = {k: max(v, key=v.get) for k, v in _LIGA_COUNT_FILTROS.items()}
        from collections import defaultdict
        resumen = defaultdict(list)
        for team, loc_cond, pct, total, ok, jors_list, _lok, _ltot, _vok, _vtot in calificados:
            liga_r = _LIGA_FILTROS.get(str(team).upper(), liga_sel)
            resumen[liga_r].append((team, pct, ok, total, jors_list, _lok, _ltot, _vok, _vtot))
        header_html = "<div style='font-family:monospace;background:#fff;color:#000;padding:8px;border-radius:6px;margin:6px 0;font-size:11px;border:1px solid #000'>"
        for liga_name in sorted(resumen.keys(), key=lambda _ln: len(resumen[_ln]), reverse=True):
            _eqs_liga = pd.unique(pd.concat([df_f[df_f['League']==liga_name]['HomeTeam'], df_f[df_f['League']==liga_name]['AwayTeam']]).dropna()) if 'League' in df_f.columns and not df_f.empty else []
            _tot_liga = len(_eqs_liga)
            _cumplen_liga = len(resumen[liga_name])
            _pct_liga = (_cumplen_liga/_tot_liga*100 if _tot_liga else 0)
            header_html += f"<div style='font-weight:900;margin-top:10px;background:#0A2342;color:#fff;padding:4px 8px;border-radius:4px'>{liga_name}: {_pct_liga:.0f}% {_cumplen_liga} equipos / {_tot_liga}</div>"
            for team_r, pct_r, ok_r, tot_r, jors_r, _lok_r, _ltot_r, _vok_r, _vtot_r in sorted(resumen[liga_name], key=lambda x: x[1], reverse=True):
                def _j_btts(jj):
                    try:
                        _hg, _ag, _es_loc, _hthg, _htag = _MAP_J_FILTROS[(str(team_r).upper(), int(jj))]
                        _dhg, _dag = (_hthg, _htag) if filtro_tipo in ("HT Over 0.5", "HT Over 1.5") else (_hg, _ag)
                        _gf = _dhg if _es_loc else _dag; _gc = _dag if _es_loc else _dhg
                        _col = "#2fdd4c" if _gf > _gc else "#DAA520" if _gf == _gc else "#df625b"
                        _txt = "black"
                        _lv = "(L)" if _es_loc else "(V)"
                        return f"<span style='background:{_col};color:{_txt};padding:0 4px;border-radius:3px;font-weight:900'>J{jj}({_dhg}-{_dag}){_lv}</span>"
                    except:
                        pass
                    return f"J{jj}"
                _todas_j = sorted([_jj for (_tm,_jj) in _MAP_J_FILTROS.keys() if _tm == str(team_r).upper()])
                _set_ok = set(jors_r)
                j_str = "<br>".join([_j_btts(j) if j in _set_ok else "_" for j in sorted(_todas_j, reverse=1)]) if _todas_j else ""
                _glv = _GEP_LV_FILTROS.get(str(team_r).upper(), [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
                _n_tot = _glv[9] + _glv[10]
                _pg = (_glv[0]/_n_tot*100) if _n_tot else 0; _pe = (_glv[1]/_n_tot*100) if _n_tot else 0; _pd = (_glv[2]/_n_tot*100) if _n_tot else 0
                _pg_loc = (_glv[3]/_glv[9]*100) if _glv[9] else 0; _pg_vis = (_glv[6]/_glv[10]*100) if _glv[10] else 0
                _pe_loc = (_glv[4]/_glv[9]*100) if _glv[9] else 0; _pe_vis = (_glv[7]/_glv[10]*100) if _glv[10] else 0
                _pd_loc = (_glv[5]/_glv[9]*100) if _glv[9] else 0; _pd_vis = (_glv[8]/_glv[10]*100) if _glv[10] else 0
                _gep_txt = f"<br>G {_pg:.0f}% (L {_pg_loc:.0f}% / V {_pg_vis:.0f}%)<br>E {_pe:.0f}% (L {_pe_loc:.0f}% / V {_pe_vis:.0f}%)<br>P {_pd:.0f}% (L {_pd_loc:.0f}% / V {_pd_vis:.0f}%)"
                _bt = _BTTS_FILTROS.get(str(team_r).upper(), [0, 0, 0, 0, 0, 0])
                _p_bt_tot = (_bt[0]/_bt[1]*100) if _bt[1] else 0
                _p_bt_loc = (_bt[2]/_bt[3]*100) if _bt[3] else 0
                _p_bt_vis = (_bt[4]/_bt[5]*100) if _bt[5] else 0
                _btts_txt = f"<br>BTTS SI {_p_bt_tot:.0f}% (L {_p_bt_loc:.0f}% / V {_p_bt_vis:.0f}%)" if filtro_tipo in ("Over 2.5", "Under 2.5", "Over 2.5+BTTS SI") else ""
                _ov = _OVER_FILTROS.get(str(team_r).upper(), [0, 0, 0, 0, 0, 0])
                _p_ov_tot = (_ov[0]/_ov[1]*100) if _ov[1] else 0
                _p_ov_loc = (_ov[2]/_ov[3]*100) if _ov[3] else 0
                _p_ov_vis = (_ov[4]/_ov[5]*100) if _ov[5] else 0
                _over_txt = f"<br>Over 2.5 {_p_ov_tot:.0f}% (L {_p_ov_loc:.0f}% / V {_p_ov_vis:.0f}%)" if filtro_tipo in ("Ambos SI", "Over 2.5+BTTS SI") else ""
                _ht = _HT_FILTROS.get(str(team_r).upper(), [0, 0, 0, 0, 0, 0])
                _p_ht_tot = (_ht[0]/_ht[1]*100) if _ht[1] else 0
                _p_ht_loc = (_ht[2]/_ht[3]*100) if _ht[3] else 0
                _p_ht_vis = (_ht[4]/_ht[5]*100) if _ht[5] else 0
                _ht_txt = f"<br>HT Over 0.5 {_p_ht_tot:.0f}% (L {_p_ht_loc:.0f}% / V {_p_ht_vis:.0f}%)" if filtro_tipo == "HT Over 0.5" else ""
                _pct_lok = (_lok_r/_ltot_r*100 if _ltot_r else 0); _pct_vok = (_vok_r/_vtot_r*100 if _vtot_r else 0)
                _clas_span = ""
                try:
                    _colmap = {str(c).upper(): c for c in df_f.columns}
                    _c_home = _colmap.get("hometeam")
                    _c_away = _colmap.get("awayteam")
                    _c_hp = _colmap.get("homeclaspos")
                    _c_hpts = _colmap.get("homeclaspts")
                    _c_ap = _colmap.get("awayclaspos")
                    _c_apts = _colmap.get("awayclaspts")
                    _tn = str(team_r).upper().strip()
                    _p_cl = 0
                    _pts_cl = 0
                    _tot_cl = _tot_liga
                    if _c_hp is not None and _c_ap is not None and _c_home is not None and _c_away is not None:
                        _df_cl = df_f[(df_f[_c_home].astype(str).str.upper() == _tn) | (df_f[_c_away].astype(str).str.upper() == _tn)]
                        if not _df_cl.empty:
                            _r_cl = _df_cl.iloc[0]
                            if str(_r_cl.get(_c_home, "")).upper().strip() == _tn:
                                _p_cl = _r_cl.get(_c_hp)
                                _pts_cl = _r_cl.get(_c_hpts)
                            else:
                                _p_cl = _r_cl.get(_c_ap)
                                _pts_cl = _r_cl.get(_c_apts)
                    _ok_cl = False
                    try:
                        if pd.notna(_p_cl) and pd.notna(_pts_cl) and int(float(_p_cl)) > 0:
                            _ok_cl = True
                    except:
                        _ok_cl = False
                    if not _ok_cl:
                        try:
                            _lg_n = normaliza(liga_name)
                            _j_max = clas_max_j_main.get(_lg_n, 0)
                            _row_cl = clas_dict_main.get((_lg_n, _j_max, normaliza(team_r)))
                            if _row_cl is not None:
                                _d_cl = {str(k).lower(): v for k, v in _row_cl.items()}
                                _p_cl = int(float(_d_cl.get("pos", 0) or 0))
                                _pts_cl = int(float(_d_cl.get("pts", 0) or 0))
                                _tot_cl = 0
                                for _k_cl in clas_dict_main:
                                    if _k_cl[0] == _lg_n and _k_cl[1] == _j_max:
                                        _tot_cl += 1
                                if _p_cl > 0:
                                    _ok_cl = True
                        except:
                            pass
                    if _ok_cl and pd.notna(_p_cl) and pd.notna(_pts_cl) and int(float(_p_cl)) > 0:
                        _clas_span = f" {int(float(_p_cl))}º/{_tot_cl} ({int(float(_pts_cl))}pts)" if _tot_cl else f" {int(float(_p_cl))}º ({int(float(_pts_cl))}pts)"
                except:
                    _clas_span = ""
                if detalle_filtros == "OFF":
                    header_html += f"<div style='margin-left:10px;color:#000'><span style='background:#FFE600;padding:0 4px;border-radius:2px;font-weight:900'>{team_r}{_clas_span}</span> {ok_r}/{tot_r} -> <span style='text-decoration:underline;text-decoration-thickness:3px;text-underline-offset:3px;text-decoration-color:#00bfff;font-weight:900'>{pct_r:.0f}%</span> | Local {_lok_r}/{_ltot_r} - <span style='text-decoration:underline;text-decoration-thickness:3px;text-underline-offset:3px;text-decoration-color:#00bfff;font-weight:900'>{_pct_lok:.0f}%</span> | Visitante {_vok_r}/{_vtot_r} - <span style='text-decoration:underline;text-decoration-thickness:3px;text-underline-offset:3px;text-decoration-color:#00bfff;font-weight:900'>{_pct_vok:.0f}%</span></div>"
                    continue
                header_html += f"<div style='margin-left:10px;color:#000'><span style='background:#FFE600;padding:0 4px;border-radius:2px;text-decoration:underline;text-decoration-thickness:3px;text-underline-offset:3px;text-decoration-color:#FF9800;font-weight:900'>{team_r}{_clas_span}</span> {ok_r}/{tot_r} -> <span style='text-decoration:underline;text-decoration-thickness:3px;text-underline-offset:3px;text-decoration-color:#00bfff;font-weight:900'>{pct_r:.0f}%</span> | Local {_lok_r}/{_ltot_r} - <span style='text-decoration:underline;text-decoration-thickness:3px;text-underline-offset:3px;text-decoration-color:#00bfff;font-weight:900'>{_pct_lok:.0f}%</span> | Visitante {_vok_r}/{_vtot_r} - <span style='text-decoration:underline;text-decoration-thickness:3px;text-underline-offset:3px;text-decoration-color:#00bfff;font-weight:900'>{_pct_vok:.0f}%</span><br>{j_str}{_gep_txt}{_btts_txt}{_over_txt}{_ht_txt}</div>"
        header_html += "</div>"
        html_partidos = ""
        _cal_part = calificados if mostrar_partidos_filtro == "SI" else []
        for team, loc_cond, pct, total, ok, jors in _cal_part:
            d_team_full = filtrar_equipo(df_f, team, loc_cond)
            d_team_cumple = d_team_full[d_team_full.apply(lambda rr: cumple(rr.to_dict(), normaliza(team)), axis=1)]
            d_team_cumple = d_team_cumple.sort_values(['Jornada','Date'], ascending=[False, False]).head(20)
            try:
                liga_team = df_f[(df_f['HomeTeam']==team)|(df_f['AwayTeam']==team)]['League'].mode().iloc[0]
            except:
                liga_team = liga_sel
            color_pct = "#0f8105" if pct>=70 else "#0A2342"
            # FONDO BEIGE PARA FILTRO
            html_partidos += f"<div style='font-family:monospace;font-weight:900;background:{color_pct};color:#fff;padding:4px 6px;margin:8px 0 2px 0'>{team} {loc_cond} - {liga_team} | {filtro_tipo} {pct:.0f}% ({ok}/{total})</div>"
            for _, r in d_team_cumple.iterrows():
                # fmt_rapido normal devuelve fondo #111, lo convertimos a beige
                _html_tmp = fmt_rapido(r.to_dict(), [normaliza(team)], normaliza(team), team)
                _html_tmp = _html_tmp.replace("background:#111", "background:#F5E6C8").replace("background:#111111", "background:#F5E6C8").replace("color:#fff", "color:#000").replace("color:#bbb", "color:#444")
                # mantiene el color del equipo filtrado pero fondo beige
                _html_tmp = _html_tmp.replace("border-bottom:2px solid #333", "border-bottom:2px solid #D2C4A3")
                html_partidos += _html_tmp.replace("<div style='font-family:monospace;font-size:11px;padding:6px 4px;border-bottom:2px solid #333;line-height:1.2;max-width:380px;margin:0 auto;background:#111;color:#fff'", "<div style='font-family:monospace;font-size:11px;padding:6px 4px;border-bottom:2px solid #D2C4A3;line-height:1.2;max-width:380px;margin:0 auto;background:#F5E6C8;color:#000'")
        html = header_html + html_partidos
        # --- FIX COPIAR FILTRO - SOLO PARTIDOS ---
        if header_html:
            import streamlit.components.v1 as components
            bloque_copy_filtro = f"""
            <div>
                <button onclick="copyFiltro()" id="btnCopyFiltro" style="position:sticky;top:0;z-index:99999;width:100%;background:#0f8105;color:white;border:none;border-radius:6px;padding:12px;font-weight:900;cursor:pointer;margin-bottom:8px;">📋 COPIAR PARTIDOS ({len(calificados)} equipos)</button>
                {header_html}
                <div id="targetFiltro">{html_partidos}</div>
            </div>
            <script>
            function copyFiltro(){{
                var txt = document.getElementById('targetFiltro').innerText;
                navigator.clipboard.writeText(txt).then(()=>{{
                    var b = document.getElementById('btnCopyFiltro');
                    b.innerText = '✓ COPIADO';
                    b.style.background = '#0A2342';
                    setTimeout(()=>{{ b.innerText=' COPIAR FILTRO ({len(calificados)} equipos)'; b.style.background='#0f8105'; }},1200);
                }});
            }}
            </script>
            """
            components.html(bloque_copy_filtro, height=900, scrolling=True)

elif st.session_state.show_partidos:
    # MODO NORMAL (tu logica original intacta)
    if modo_doble:
        for eq_orig, df_eq in [(eq1, df_eq1), (eq2, df_eq2)]:
            cond = eq1_loc if eq_orig == eq1 else eq2_loc
            # FIX MIN en modo doble
            try:
                if MIN_DESDE is not None or MIN_HASTA is not None:
                    fids_v = set()
                    for fid_c, evs_c in eventos.items():
                        for ev_c in evs_c:
                            mm_c = ev_c.get('m', -1)
                            if MIN_DESDE is not None and mm_c < MIN_DESDE: continue
                            if MIN_HASTA is not None and mm_c > MIN_HASTA: continue
                            fids_v.add(str(fid_c))
                            break
                    df_eq = df_eq[df_eq['fixture_id'].astype(str).str.split('.').str[0].isin(fids_v)]
            except:
                pass
            # FIX J10 ARRIBA = respeta Jornada base
            if not df_eq.empty:
                df_eq = df_eq.sort_values('Jornada', ascending=False)
            df_eq = df_eq.head(30) if not df_eq.empty else df_eq
            html += f"<div style='font-family:monospace;font-weight:900;background:#0A2342;color:#fff;padding:4px 6px;margin:8px 0 2px 0;text-decoration:underline;text-decoration-thickness:2px;text-underline-offset:4px'>{eq_orig} {cond} | {len(df_eq)}</div>"
            eq_norm_single = normaliza(eq_orig)
            for _, r in df_eq.iterrows():
                html += fmt_rapido(r.to_dict(), [eq_norm_single], eq_norm_single, eq_orig)
    else:
        # Pre-filtro por MIN para que el contador sea real
        df_filtrada_min = df_mostrar.copy()
        try:
            if MIN_DESDE is not None or MIN_HASTA is not None:
                fids_validos = set()
                for fid_check, evs_check in eventos.items():
                    for ev_c in evs_check:
                        if 'Missed' in ev_c.get('tipo',''): continue
                        mm_c = ev_c.get('m', -1)
                        if MIN_DESDE is not None and mm_c < MIN_DESDE: continue
                        if MIN_HASTA is not None and mm_c > MIN_HASTA: continue
                        fids_validos.add(str(fid_check))
                        break
                df_filtrada_min = df_mostrar[df_mostrar['fixture_id'].astype(str).str.split('.').str[0].isin(fids_validos)]
        except:
            pass

        # FIX J10 CADIZ ARRIBA - respeta Jornada base, no recalcula
        if not df_filtrada_min.empty:
            df_mostrar = df_filtrada_min.sort_values('Jornada', ascending=False)
        else:
            df_mostrar = df_filtrada_min
        if eq_refs_orig:
            cond_txt = eq1_loc if eq1!= "Ninguno" else eq2_loc
            html += f"<div style='font-family:monospace;font-weight:900;background:#0A2342;color:#fff;padding:4px 6px;margin:6px 0 2px 0;text-decoration:underline;text-decoration-thickness:2px;text-underline-offset:4px'>{eq_refs_orig[0]} {cond_txt} | {len(df_mostrar)}</div>"
        for _, r in df_mostrar.iterrows():
            # --- FILTRO POR MINUTO A NIVEL PARTIDO ---
            try:
                if MIN_DESDE is not None or MIN_HASTA is not None:
                    fid_f = str(r.get('fixture_id','')).split('.')[0]
                    evs = eventos.get(fid_f, [])
                    tiene = False
                    for ev in evs:
                        mm = ev.get('m', -1)
                        if MIN_DESDE is not None and mm < MIN_DESDE: continue
                        if MIN_HASTA is not None and mm > MIN_HASTA: continue
                        tiene = True
                        break
                    if not tiene:
                        continue
            except:
                pass

            curr_norm = eq_refs_norm[0] if eq_refs_norm else ""
            curr_orig = eq_refs_orig[0] if eq_refs_orig else ""
            html += fmt_rapido(r.to_dict(), eq_refs_norm, curr_norm, curr_orig)

    if (modo_doble and (not df_eq1.empty or not df_eq2.empty)) or (not modo_doble and not df_mostrar.empty):
        import streamlit.components.v1 as components
        import html as _html
        safe_html = _html.escape(html)
        # FIX HUECO GIGANTE BLANCO - FILTROS
        total_partidos_btn = (len(df_eq1) + len(df_eq2)) if modo_doble else len(df_mostrar)
        h_dinamica = min(3000, max(600, total_partidos_btn * 280))
        bloque_copy = f"""
        <div>
            <button onclick="copyPartidos()" id="btnCopyPartidos" style="position:sticky;top:0;z-index:99999;width:100%;background:#0A2342;color:white;border:none;border-radius:6px;padding:12px;font-weight:900;cursor:pointer;margin-bottom:8px;">📋 COPIAR PARTIDOS ({total_partidos_btn} partidos)</button>
            <div id="targetPartidos">{html}</div>
        </div>
        <script>
        function copyPartidos(){{
            var txt = document.getElementById('targetPartidos').innerText;
            navigator.clipboard.writeText(txt).then(()=>{{
                var b = document.getElementById('btnCopyPartidos');
                b.innerText = '✓ COPIADO';
                b.style.background = '#0f8105';
                setTimeout(()=>{{ b.innerText='📋 COPIAR PARTIDOS ({total_partidos_btn} partidos)'; b.style.background='#0A2342'; }},1500);
            }});
        }}
        </script>
        """
        components.html(bloque_copy, height=h_dinamica, scrolling=True)
    else:
        st.info("Selecciona equipo")

# caption base borrado

if st.button("Ocultar partidos 2" if st.session_state.show_partidos else "Mostrar partidos 2", key="toggle_partidos_2", use_container_width=True):
    st.session_state.show_partidos = not st.session_state.show_partidos
    st.rerun()
    #######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
##############################################################################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
#######################################################
##########################################
##########################################
######################################
###############
############################
####################################################################
##########################################
######################################
###############
############################
####################################################################
##########################################
######################################
###############
############################
####################################################################
##########################################
######################################
###############
############################
####################################################################
##########################################
######################################
###############
############################
####################################################################
##########################################
######################################
###############
############################
####################################################################
##########################################
######################################
###############
############################
##########################

###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
################################################################################################################################## CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
################################################################################################################################## CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
################################################################################################################################## CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
################################################################################################################################## CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
################################################################### CLONADO FIX3 - DOBLE
# 
###################################################################
## ================= BLOQUE PATRONES V1 - 0-0 HASTA 80' GOL 80-90' =================
# TAG: [PATRONES-0-0-80-90-V1]
with st.expander("BLOQUE PATRONES - 0-0 HASTA 80' + GOL 80-90'", expanded=False):
    import pathlib
    pat_on = st.toggle("ACTIVAR PATRONES", value=False, key="pat_on")
    pat_mtime = max([p.stat().st_mtime for d in (pathlib.Path(__file__).parent, pathlib.Path(".")) for g in ("patrones_0_0_COMBINADO.*", "Base-Clasificacion-Jornada.csv") for p in d.glob(g)] or [0])
    @st.cache_data(show_spinner=False)
    def cargar_patrones_0_0_80_90(tipo, _on, _mtime):
        if not _on:
            return pd.DataFrame()
        mapa = {"0-0 FINALES":"0-0_FINAL","HT 0-0 + OVER":"HT0-0_FT_OVER","0-0 HASTA 80+ GOL 80-90":"0-0_HASTA80_GOL80-90","1 GOL HT + OVER 1.5 FT":"1GOL_HT_OVER15","1.5 HT + OVER 2.5 FT":"15HT_OVER25FT","0-0 HT + 1 GOL FT":"HT00_FT1","GOL 80' HASTA FINAL":"GOL80_FINAL","OVER 0.5 1ª PARTE":"OVER05_HT"}
        patron_buscado = mapa.get(tipo, "0-0_HASTA80_GOL80-90")
        for p in [pathlib.Path(__file__).parent.resolve() / "patrones_0_0_COMBINADO.parquet", pathlib.Path("patrones_0_0_COMBINADO.parquet"), pathlib.Path(__file__).parent.resolve() / "patrones_0_0_COMBINADO.csv", pathlib.Path("patrones_0_0_COMBINADO.csv"), pathlib.Path(f"/mnt/data/patrones_0_0_COMBINADO.parquet"), pathlib.Path(f"/mnt/data/patrones_0_0_COMBINADO.csv"), pathlib.Path(f"/mnt/data/patrones_0_0_COMBINADO.pkl")]:
            if p.exists():
                try:
                    if p.suffix == ".parquet":
                        df_all = pd.read_parquet(p)
                    elif p.suffix == ".pkl":
                        df_all = pd.read_pickle(p)
                    else:
                        df_all = pd.read_csv(p, on_bad_lines='skip')
                    df_all['Date'] = pd.to_datetime(df_all['Date'], dayfirst=True, errors='coerce')
                    mask_tn = df_all['Home'].astype(str).str.contains('ES SAHEL|ES METLAOUI|ES ZARZIS|ES HAMMAM|CA BIZERTIN|AS MARSA|CLUB AFRICAIN|PROGRES SAKIET|CS HAMMAM|US BEN GUERDANE|OLYMPIQUE BEJA|US MONASTIRIENNE|STADE TUNISIEN|CS SFAXIEN|JEUNESSE SPORTIVE OMRANE|ES TUNIS', na=False) | df_all['Away'].astype(str).str.contains('ES SAHEL|ES METLAOUI|ES ZARZIS|ES HAMMAM|CA BIZERTIN|AS MARSA|CLUB AFRICAIN|PROGRES SAKIET|CS HAMMAM|US BEN GUERDANE|OLYMPIQUE BEJA|US MONASTIRIENNE|STADE TUNISIEN|CS SFAXIEN|JEUNESSE SPORTIVE OMRANE|ES TUNIS', na=False)
                    df_all.loc[mask_tn, 'League'] = 'LIGA 1 TUNEZ'
                    # === MERGE CLASIFICACION REAL - DICCIONARIO (no falla) ===
                    try:
                        import pathlib as _pl
                        p_clas = _pl.Path(__file__).parent.resolve() / "Base-Clasificacion-Jornada.csv"
                        if not p_clas.exists():
                            p_clas = _pl.Path("Base-Clasificacion-Jornada.csv")
                        if p_clas.exists():
                            df_clas = pd.read_csv(p_clas, encoding='utf-8-sig')
                            # diccionario (LIGA, JORNADA, EQUIPO) -> Pos
                            dic_pos = {}
                            for _, cc in df_clas.iterrows():
                                k = (str(cc['League']).upper().strip(), str(cc['jornada_num']).upper().strip(), str(cc['Team']).upper().strip())
                                dic_pos[k] = cc['Pos']
                            def get_pos(liga, jornada, equipo):
                                return dic_pos.get((str(liga).upper().strip(), str(jornada).upper().strip(), str(equipo).upper().strip()), "")
                            df_all['Pos_Home'] = df_all.apply(lambda x: get_pos(x['League'], x['Jornada_Liga'], x['Home']), axis=1)
                            df_all['Pos_Away'] = df_all.apply(lambda x: get_pos(x['League'], x['Jornada_Liga'], x['Away']), axis=1)
                    except Exception as e:
                        pass
                    if patron_buscado == "GOL80_FINAL":
                        if 'PATRON' in df_all.columns and (df_all['PATRON'] == "GOL80_FINAL").any():
                            df = df_all[df_all['PATRON'] == "GOL80_FINAL"].copy()
                        else:
                            df = df_all.copy()
                    elif 'PATRON' in df_all.columns:
                        df = df_all[df_all['PATRON'] == patron_buscado].copy()
                    else:
                        df = df_all.copy()
                    if 'fid' in df.columns:
                        df = df.drop_duplicates(subset=['fid'])
                    return df
                except:
                    pass
        return pd.DataFrame()

    tipo_pat = st.selectbox("TIPO PATRON", ["0-0 HASTA 80+ GOL 80-90", "0-0 FINALES", "HT 0-0 + OVER", "1 GOL HT + OVER 1.5 FT", "1.5 HT + OVER 2.5 FT", "0-0 HT + 1 GOL FT", "GOL 80' HASTA FINAL", "OVER 0.5 1ª PARTE"], key="tipo_pat_0_0")
    mostrar_00 = st.selectbox("MOSTRAR 0-0", ["SI", "NO"], key="mostrar_00_pat")
    # nuevo desplegable solo para HT 0-0
    over_pat = "TODOS"
    if tipo_pat == "HT 0-0 + OVER":
        over_pat = st.selectbox("OVER 2DA PARTE", ["OVER 1.5", "OVER 2.5"], key="over_ht_pat")
    df_pat = cargar_patrones_0_0_80_90(tipo_pat, pat_on, pat_mtime)
    if df_pat.empty:
        st.warning("Patrones desactivado" if not pat_on else "No encuentro Partidos-0-0-Hasta80-Gol80-90.csv en la carpeta del app.py")
    else:
        txt_tipo = "0-0 FINALES" if tipo_pat == "0-0 FINALES" else ("OVER 0.5 1ª PARTE" if tipo_pat == "OVER 0.5 1ª PARTE" else "0-0 hasta 80' + gol 80-90'")
        st.caption(f"Total patrones: {len(df_pat)} partidos {txt_tipo}")

        c_p1, c_p2, c_p3 = st.columns([1,1,1])
        with c_p1:
            ligas_all = sorted(df_pat['League'].dropna().unique().tolist())
            liga_pat_sel = st.multiselect("LIGA PATRONES", ["TODAS"] + ligas_all, default=["TODAS"], key="liga_patrones_0_0")
            if not liga_pat_sel:
                liga_pat_sel = ["TODAS"]
        df_l = df_pat if "TODAS" in liga_pat_sel else df_pat[df_pat['League'].isin(liga_pat_sel)]
        with c_p2:
            equipos_all = sorted(pd.concat([df_l['Home'], df_l['Away']]).dropna().unique().tolist())
            eq_pat_sel = st.multiselect("EQUIPO PATRONES", ["TODOS"] + equipos_all, default=["TODOS"], key="eq_patrones_0_0")
            if not eq_pat_sel:
                eq_pat_sel = ["TODOS"]
        with c_p3:
            fecha_pat = st.selectbox("DESDE", ["Todas"] + sorted(pd.to_datetime(df_l['Date'], dayfirst=True, errors='coerce').dt.date.dropna().astype(str).unique().tolist(), reverse=True)[:30], key="fecha_pat_0_0")

        res_pat = "-"
        if tipo_pat == "0-0 HASTA 80+ GOL 80-90" and "TODOS" not in eq_pat_sel:
            res_pat = st.selectbox("GOL ENTRE 80-90 SI EQUIPO VA", ["-","EMPATA","GANA","PIERDE"], key="res_pat_0_0")

        df_f = df_l.copy()
        if tipo_pat == "0-0 HASTA 80+ GOL 80-90" and "TODOS" not in eq_pat_sel and res_pat != "-":
            def _cumple_res(r):
                for eq in eq_pat_sel:
                    if r['Home']==eq:
                        if res_pat=="GANA" and r['FTHG']>r['FTAG']: return True
                        if res_pat=="PIERDE" and r['FTHG']<r['FTAG']: return True
                        if res_pat=="EMPATA" and r['FTHG']==r['FTAG']: return True
                    if r['Away']==eq:
                        if res_pat=="GANA" and r['FTAG']>r['FTHG']: return True
                        if res_pat=="PIERDE" and r['FTAG']<r['FTHG']: return True
                        if res_pat=="EMPATA" and r['FTHG']==r['FTAG']: return True
                return False
            df_f = df_f[df_f.apply(_cumple_res, axis=1)]
        # filtro OVER para HT 0-0 - FIX HT real 0-0
        def _es_ht00(row):
            try:
                import ast
                g2 = ast.literal_eval(str(row.get('gols_2t','[]')))
                gt = ast.literal_eval(str(row.get('gols_todos','[]')))
                gt_int = [int(str(x).strip().replace("'", "")) for x in gt]
                g2_int = [int(str(x).strip().replace("'", "")) for x in g2]
                return len(g2_int)==len(gt_int) and len(gt_int)>0 and not any(m<=45 for m in gt_int)
            except:
                return False
        if tipo_pat == "HT 0-0 + OVER":
            df_f['Total_Goles'] = pd.to_numeric(df_f['FTHG'], errors='coerce') + pd.to_numeric(df_f['FTAG'], errors='coerce')
            df_f = df_f[df_f.apply(_es_ht00, axis=1)]
            if over_pat == "OVER 1.5":
                df_f = df_f[df_f['Total_Goles'] > 1.5]
            elif over_pat == "OVER 2.5":
                df_f = df_f[df_f['Total_Goles'] > 2.5]
        if tipo_pat == "0-0 HT + 1 GOL FT":
            df_f['Total_Goles'] = pd.to_numeric(df_f['FTHG'], errors='coerce') + pd.to_numeric(df_f['FTAG'], errors='coerce')
            df_f = df_f[df_f.apply(_es_ht00, axis=1)]
            df_f = df_f[df_f['Total_Goles'] == 1]
        if tipo_pat == "1 GOL HT + OVER 1.5 FT":
            # ya filtrado arriba, asegura 1 HT y >1.5 FT
            pass
        # GOL 80' HASTA FINAL - sea cual sea el resultado previo
        if tipo_pat == "GOL 80' HASTA FINAL":
            def _tiene_gol80(row):
                try:
                    import ast
                    gt = ast.literal_eval(str(row.get('gols_todos','[]')))
                    gt_int = [int(float(str(x).replace("'", "").strip())) for x in gt if str(x).strip()!='']
                    return any(m >= 80 for m in gt_int)
                except:
                    return False
            df_f = df_f[df_f.apply(_tiene_gol80, axis=1)]
        # MOSTRAR 0-0
        if mostrar_00 == "NO":
            df_f = df_f[~((df_f['FTHG'] == 0) & (df_f['FTAG'] == 0))]
        if "TODOS" not in eq_pat_sel:
            df_f = df_f[(df_f['Home'].isin(eq_pat_sel)) | (df_f['Away'].isin(eq_pat_sel))]
        if fecha_pat != "Todas":
            try:
                fd = pd.to_datetime(fecha_pat).date()
                df_f = df_f[df_f['Date'].dt.date >= fd]
            except:
                pass

        # RESUMEN DE FILTROS SELECCIONADOS - multi
        liga_txt = ",".join(liga_pat_sel[:3]) + (f"+{len(liga_pat_sel)-3}" if len(liga_pat_sel)>3 else "") if "TODAS" not in liga_pat_sel else "TODAS"
        eq_txt = ",".join(eq_pat_sel[:3]) + (f"+{len(eq_pat_sel)-3}" if len(eq_pat_sel)>3 else "") if "TODOS" not in eq_pat_sel else "TODOS"
        st.markdown(f"<div style='font-family:monospace;font-size:11px;background:#0A2342;color:#fff;padding:6px 8px;border-radius:4px;margin-top:4px'>RESUMEN: TIPO={tipo_pat} | MOSTRAR 0-0={mostrar_00} | LIGA={liga_txt} | EQUIPO={eq_txt} | DESDE={fecha_pat} -> {len(df_f)}/{len(df_pat)} partidos</div>", unsafe_allow_html=True)

        # --- RESUMEN EQUIPOS POR LIGA + RESUMEN POR LIGA Y JORNADA ---
        _tot_reales = {}
        try:
            _df_base = pd.DataFrame()
            for _pb in [pathlib.Path(__file__).parent.resolve() / "base_partidos.csv", pathlib.Path("base_partidos.csv")]:
                if _pb.exists():
                    _df_base = pd.read_csv(_pb, on_bad_lines='skip')
                    break
            if not _df_base.empty:
                if fecha_pat != "Todas":
                    try:
                        _fd = pd.to_datetime(fecha_pat)
                        _df_base['Date'] = pd.to_datetime(_df_base['Date'], dayfirst=True, errors='coerce')
                        _df_base = _df_base[_df_base['Date'] >= _fd]
                    except:
                        pass
                for _, _rb in _df_base.iterrows():
                    for _eq2, _loc2 in [(_rb.get('Home',''), True), (_rb.get('Away',''), False)]:
                        _k = (str(_rb.get('League','')), str(_eq2))
                        if _k not in _tot_reales:
                            _tot_reales[_k] = [0, 0, 0]
                        _tot_reales[_k][0] += 1
                        if _loc2:
                            _tot_reales[_k][1] += 1
                        else:
                            _tot_reales[_k][2] += 1
        except:
            _tot_reales = {}
        resumen_eq_html = ""
        for liga2, df_liga2 in df_f.groupby('League'):
            if "TODAS" not in liga_pat_sel and liga2 not in liga_pat_sel:
                continue
            conteo = {}
            for _, rr in df_liga2.iterrows():
                j = str(rr.get('Jornada_Liga','')).replace('J','')
                for eq, _es_loc in [(rr['Home'], True), (rr['Away'], False)]:
                    if "TODOS" not in eq_pat_sel and eq not in eq_pat_sel:
                        continue
                    if eq not in conteo:
                        conteo[eq] = {'L': [], 'V': []}
                    _lst = conteo[eq]['L'] if _es_loc else conteo[eq]['V']
                    if j not in _lst:
                        _lst.append(j)
            if conteo:
                resumen_eq_html += f"<div style='background:#0A2342;color:#fff;padding:6px 8px;margin-top:10px;font-weight:900;font-family:monospace'>LIGA: {liga2}</div>"
                _tot_j_pat = len(df_liga2['Jornada_Liga'].dropna().unique()) if 'Jornada_Liga' in df_liga2.columns else 0
                for eq, d in sorted(conteo.items(), key=lambda x: (-(len(x[1]['L'])+len(x[1]['V'])), x[0])):
                    _jl = " ".join([f"J{j}" for j in sorted(d['L'], key=lambda x: int(x) if x.isdigit() else 999)])
                    _jv = " ".join([f"J{j}" for j in sorted(d['V'], key=lambda x: int(x) if x.isdigit() else 999)])
                    _nl = len(d['L']); _nv = len(d['V']); _nt = _nl + _nv
                    _tr = _tot_reales.get((liga2, eq), [_tot_j_pat, (_tot_j_pat + 1) // 2, _tot_j_pat // 2]); _tot_t, _tot_loc, _tot_vis = _tr[0], _tr[1], _tr[2]; _pl = (_nl/_tot_loc*100 if _tot_loc else 0); _pv = (_nv/_tot_vis*100 if _tot_vis else 0); _pt = (_nt/_tot_t*100 if _tot_t else 0); _f_t = " 🔥" if _pt > 50 else ""; _f_l = " 🔥" if _pl > 50 else ""; _f_v = " 🔥" if _pv > 50 else ""
                    resumen_eq_html += f"<div style='font-family:monospace;font-size:11px;padding:2px 8px;background:#e8ffe8;border-bottom:1px solid #ccc'><b>{eq}</b>: Total {_nt}/{_tot_t} - {_pt:.1f}%{_f_t}<br>&nbsp;&nbsp;Local {_jl} ({_nl}/{_tot_loc} - {_pl:.1f}%{_f_l})<br>&nbsp;&nbsp;Visitante {_jv} ({_nv}/{_tot_vis} - {_pv:.1f}%{_f_v})</div>"

        resumen_html = resumen_eq_html
        def j_num(x):
            s=str(x).replace('J','')
            return int(s) if s.isdigit() else 999
        # totales reales por liga/jornada desde el propio CSV si tiene Total_Jornada
        for liga, df_liga in df_f.groupby('League'):
            resumen_html += f"<div style='background:#0A2342;color:#fff;padding:6px 8px;margin-top:10px;font-weight:900;font-family:monospace'>LIGA: {liga}</div>"
            for j_liga, df_j in sorted(df_liga.groupby('Jornada_Liga'), key=lambda x: j_num(x[0])):
                # total real - FIX: si Total_Jornada viene inflado por Túnez, corrige por tamaño real de liga
                if 'Total_Jornada' in df_j.columns:
                    total_j_raw = int(pd.to_numeric(df_j['Total_Jornada'], errors='coerce').max())
                    if liga in ['2 LIGA AUSTRIA 2DA','LIGA 1 TUNEZ']:
                        total_j = 8
                    else:
                        total_j = total_j_raw if total_j_raw >= len(df_j) else len(df_j)
                        if total_j < 10:
                            total_j = 10
                else:
                    total_j = len(df_j)
                
                _pct_j = (len(df_j)/total_j*100 if total_j else 0); _f_j = " 🔥" if _pct_j > 50 else ""
                resumen_html += f"<div style='background:#e8e8e8;padding:4px 8px;font-family:monospace;font-weight:900;border:1px solid #000'>Jornada {str(j_liga).replace('J','')}: [{len(df_j)}/{total_j}] - {_pct_j:.1f}%{_f_j}</div>"
                for _, r in df_j.sort_values('Date').iterrows():
                    if tipo_pat == "OVER 0.5 1ª PARTE":
                        mins = r.get('gols_ht','') or r.get('gols_todos','')
                    elif tipo_pat == "HT 0-0 + OVER":
                        mins = r.get('gols_2t','') or r.get('gols_todos','')
                    elif tipo_pat in ["1 GOL HT + OVER 1.5 FT", "1.5 HT + OVER 2.5 FT", "0-0 HT + 1 GOL FT"]:
                        mins = r.get('gols_todos','') or r.get('mins','') or r.get('gols_2t','') or r.get('gols_80_90','')
                    elif tipo_pat == "GOL 80' HASTA FINAL":
                        mins = r.get('gols_todos','') or r.get('gols_80_90','')
                    else:
                        mins = r.get('gols_80_90','') or r.get('gols_todos','')
                    try:
                        import ast
                        mlist = ast.literal_eval(str(mins)) if isinstance(mins, str) and mins.startswith('[') else [mins]
                        mlist_int = [int(float(str(m).replace('[','').replace(']','').replace("'", "").strip())) for m in mlist if str(m).strip()!='']
                        if tipo_pat in ["0-0 HASTA 80+ GOL 80-90", "GOL 80' HASTA FINAL"]:
                            mlist_int = [m for m in mlist_int if m>=80]
                        elif tipo_pat == "HT 0-0 + OVER":
                            mlist_int = [m for m in mlist_int if m>45]
                        total_real = int(r.get('FTHG',0)) + int(r.get('FTAG',0))
                        if len(mlist_int) != total_real:
                            mlist_int = mlist_int[:total_real]
                        # --- NUEVO: split HT | 2T y negrita local si existe gols_home ---
                        try:
                            gh = ast.literal_eval(str(r.get('gols_home','[]')))
                            gh = [int(float(x)) for x in gh]
                            gt_all = ast.literal_eval(str(r.get('gols_todos','[]')))
                            gt_all = [int(float(x)) for x in gt_all]
                        except:
                            gh = []
                            gt_all = []
                        def fmt(m):
                            es_home = m in gh
                            if "TODOS" not in eq_pat_sel:
                                home_sel = r['Home'] in eq_pat_sel
                                away_sel = r['Away'] in eq_pat_sel
                                if home_sel or away_sel:
                                    # si es gol del equipo seleccionado -> verde, rival -> rojo
                                    if es_home:
                                        if home_sel:
                                            return f"<span style='background:#00E676;color:#000;font-weight:900;padding:0 4px;border-radius:3px'>{m}'</span>"
                                        else:
                                            return f"<span style='background:#FF8A80;color:#000;font-weight:900;padding:0 4px;border-radius:3px'>{m}'</span>"
                                    else:
                                        if away_sel:
                                            return f"<span style='background:#00E676;color:#000;font-weight:900;padding:0 4px;border-radius:3px'>{m}'</span>"
                                        else:
                                            return f"<span style='background:#FF8A80;color:#000;font-weight:900;padding:0 4px;border-radius:3px'>{m}'</span>"
                            if es_home:
                                return f"<span style='color:#000;font-weight:900;'>{m}'</span>"
                            else:
                                return f"<span style='color:#666'>{m}'</span>"
                        ht = [m for m in mlist_int if m <= 45]
                        st2 = [m for m in mlist_int if m > 45]
                        if ht and st2:
                            mtxt = ",".join([fmt(x) for x in ht]) + " | " + ",".join([fmt(x) for x in st2])
                        else:
                            mtxt = ",".join([fmt(x) for x in mlist_int])
                    except:
                        mtxt = str(mins)
                    def _pos_real(v):
                        if pd.isna(v) or v=='' or str(v).upper()=='NAN':
                            return ""
                        s=str(v).replace('º','').strip()
                        return f"<span style='color:#9C27B0;font-weight:900'>{s}º</span> " if s.isdigit() else ""
                    ph = _pos_real(r.get('Pos_Home','')) if 'Pos_Home' in r else ""
                    pa = _pos_real(r.get('Pos_Away','')) if 'Pos_Away' in r else ""
                    if tipo_pat == "0-0 FINALES":
                        linea_res = f"{ph}{r['Home']} {r['FTHG']}-{r['FTAG']} {r['Away']} {pa}"
                    else:
                        if tipo_pat == "1 GOL HT + OVER 1.5 FT" and not mtxt:
                            try:
                                ht_h = int(r.get('HTHG',1)); ht_a = int(r.get('HTAG',0))
                                linea_res = f"{ph}{r['Home']} {r['FTHG']}-{r['FTAG']} {r['Away']} {pa}[HT {ht_h}-{ht_a}]"
                            except:
                                linea_res = f"{ph}{r['Home']} {r['FTHG']}-{r['FTAG']} {r['Away']} {pa}"
                        else:
                            linea_res = f"{ph}{r['Home']} {r['FTHG']}-{r['FTAG']} {r['Away']} {pa}[{mtxt}]" if mtxt else f"{ph}{r['Home']} {r['FTHG']}-{r['FTAG']} {r['Away']} {pa}"
                            if not mtxt:
                                linea_res = f"{ph}{r['Home']} {r['FTHG']}-{r['FTAG']} {r['Away']} {pa}"
                    resumen_html += f"<div style='font-family:monospace;font-size:11px;padding:2px 8px;border-bottom:1px solid #ddd'>{linea_res}</div>"

        st.markdown(f"<div style='font-family:monospace;font-size:10px;background:#f0f0f0;border:1px solid #000;padding:6px'>LIGA={liga_txt} EQUIPO={eq_txt} -> {len(df_f)}/{len(df_pat)} partidos</div>", unsafe_allow_html=True)
        import streamlit.components.v1 as components
        import html as _html2
        # texto plano del resumen para copiar - multi + equipos repiten
        resumen_bar = f"RESUMEN: TIPO={tipo_pat} | MOSTRAR 0-0={mostrar_00} | LIGA={','.join(liga_pat_sel)} | EQUIPO={','.join(eq_pat_sel)} | DESDE={fecha_pat} | VA={res_pat} -> {len(df_f)}/{len(df_pat)} partidos"
        # genera texto de equipos que repiten para copiar
        resumen_eq_txt = ""
        for liga2, df_liga2 in df_f.groupby('League'):
            if "TODAS" not in liga_pat_sel and liga2 not in liga_pat_sel:
                continue
            conteo2 = {}
            for _, rr in df_liga2.iterrows():
                j = str(rr.get('Jornada_Liga','')).replace('J','')
                for eq, _es_loc in [(rr['Home'], True), (rr['Away'], False)]:
                    if "TODOS" not in eq_pat_sel and eq not in eq_pat_sel:
                        continue
                    if eq not in conteo2:
                        conteo2[eq] = {'L': [], 'V': []}
                    _lst2 = conteo2[eq]['L'] if _es_loc else conteo2[eq]['V']
                    if j not in _lst2:
                        _lst2.append(j)
            if conteo2:
                resumen_eq_txt += f"LIGA: {liga2}\n"
                _tot_j_pat2 = len(df_liga2['Jornada_Liga'].dropna().unique()) if 'Jornada_Liga' in df_liga2.columns else 0
                for eq, d in sorted(conteo2.items(), key=lambda x: (-(len(x[1]['L'])+len(x[1]['V'])), x[0])):
                    _jl2 = " ".join([f"J{j}" for j in sorted(d['L'], key=lambda x: int(x) if x.isdigit() else 999)])
                    _jv2 = " ".join([f"J{j}" for j in sorted(d['V'], key=lambda x: int(x) if x.isdigit() else 999)])
                    _nl2 = len(d['L']); _nv2 = len(d['V']); _nt2 = _nl2 + _nv2
                    _tr2 = _tot_reales.get((liga2, eq), [_tot_j_pat2, (_tot_j_pat2 + 1) // 2, _tot_j_pat2 // 2]); _tot_t2, _tot_loc2, _tot_vis2 = _tr2[0], _tr2[1], _tr2[2]; _pl2 = (_nl2/_tot_loc2*100 if _tot_loc2 else 0); _pv2 = (_nv2/_tot_vis2*100 if _tot_vis2 else 0); _pt2 = (_nt2/_tot_t2*100 if _tot_t2 else 0); _f_t2 = " 🔥" if _pt2 > 50 else ""; _f_l2 = " 🔥" if _pl2 > 50 else ""; _f_v2 = " 🔥" if _pv2 > 50 else ""
                    resumen_eq_txt += f"{eq}: Total {_nt2}/{_tot_t2} - {_pt2:.1f}%{_f_t2}\n  Local {_jl2} ({_nl2}/{_tot_loc2} - {_pl2:.1f}%{_f_l2})\n  Visitante {_jv2} ({_nv2}/{_tot_vis2} - {_pv2:.1f}%{_f_v2})\n"
                resumen_eq_txt += "\n"
        resumen_txt = resumen_bar + "\n\n" + resumen_eq_txt + "\n"
        for liga, df_liga in df_f.groupby('League'):
            resumen_txt += f"LIGA: {liga}\n"
            for j_liga, df_j in sorted(df_liga.groupby('Jornada_Liga'), key=lambda x: j_num(x[0])):
                total_j_raw = int(pd.to_numeric(df_j['Total_Jornada'], errors='coerce').max()) if 'Total_Jornada' in df_j.columns else len(df_j)
                if liga in ['2 LIGA AUSTRIA 2DA','LIGA 1 TUNEZ'] and total_j_raw > 10:
                    total_j = 8
                else:
                    total_j = total_j_raw
                resumen_txt += f"Jornada {str(j_liga).replace('J','')}: [{len(df_j)}/{total_j}]\n"
                for _, r in df_j.sort_values('Date').iterrows():
                    if tipo_pat == "HT 0-0 + OVER":
                        mins = r.get('gols_2t','') or r.get('gols_todos','')
                    elif tipo_pat in ["1 GOL HT + OVER 1.5 FT", "1.5 HT + OVER 2.5 FT"]:
                        mins = r.get('gols_todos','') or r.get('mins','') or r.get('gols_2t','') or r.get('gols_80_90','')
                    elif tipo_pat == "GOL 80' HASTA FINAL":
                        mins = r.get('gols_todos','') or r.get('gols_80_90','')
                    else:
                        mins = r.get('gols_80_90','') or r.get('gols_todos','')
                    try:
                        import ast
                        mlist = ast.literal_eval(str(mins)) if isinstance(mins, str) and mins.startswith('[') else [mins]
                        mlist_int = [int(float(str(m).replace('[','').replace(']','').replace("'", "").strip())) for m in mlist if str(m).strip()!='']
                        if tipo_pat in ["0-0 HASTA 80+ GOL 80-90", "GOL 80' HASTA FINAL"]:
                            mlist_int = [m for m in mlist_int if m>=80]
                        elif tipo_pat == "HT 0-0 + OVER":
                            mlist_int = [m for m in mlist_int if m>45]
                        else:
                            mlist_int = mlist_int
                        total_real = int(r.get('FTHG',0)) + int(r.get('FTAG',0))
                        if len(mlist_int) != total_real:
                            mlist_int = mlist_int[:total_real]
                        mtxt = ",".join([f"{m}'" for m in mlist_int])
                    except:
                        mtxt = str(mins)
                    if tipo_pat == "0-0 FINALES" or not mtxt:
                        resumen_txt += f"{r['Home']} {r['FTHG']}-{r['FTAG']} {r['Away']}\n"
                    else:
                        resumen_txt += f"{r['Home']} {r['FTHG']}-{r['FTAG']} {r['Away']} [{mtxt}]\n"
        components.html(f"""
        <div style='max-height:500px;overflow-y:auto;background:#fff;border:1px solid #000;padding:6px;font-family:monospace;font-size:11px'>{resumen_html}</div>
        <textarea id='txt_resumen' style='position:absolute;left:-9999px'>{_html2.escape(resumen_txt)}</textarea>
        <button onclick="navigator.clipboard.writeText(document.getElementById('txt_resumen').value).then(()=>{{let b=document.getElementById('btn_resumen'); b.innerText='✓ COPIADO RESUMEN';}})" id='btn_resumen' style='width:100%;background:#0A2342;color:white;border:none;border-radius:6px;padding:10px;font-weight:900;margin-top:6px'>📋 COPIAR RESUMEN ({len(df_f)})</button>
        """, height=500, scrolling=True)

#
# ================= FIN BLOQUE PATRONES V1 =================
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##################
################################################################### CLONADO################################################################# CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##################
################################################################### CLONADO################################################################# CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##################
################################################################### CLONADO################################################################# CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##################
################################################################### CLONADO################################################################# CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##################
################################################################### CLONADO################################################################# CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##################
################################################################### CLONADO################################################################# CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##################
################################################################### CLONADO################################################################# CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##################
################################################################### CLONADO################################################################# CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##################
################################################################### CLONADO################################################################# CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##################
################################################################### CLONADO
################################################################# CLONADO
##################
################################################################### CLONADO
with st.expander("PREDICCION - PARTIDOS FUTUROS + HISTORIAL FIX 2", expanded=False):
    import pathlib

    @st.cache_data(show_spinner=False)
    def cargar_futuro_fix2():
        # CALENDARIO YA NO SE USA - solo manual - devolvemos vacío para no leer el CSV
        return pd.DataFrame(columns=['League_CSV','Date','HomeTeam','AwayTeam','fixture_id'])

    df_futuro_fix2 = cargar_futuro_fix2()

    @st.cache_data(show_spinner=False)
    def cargar_stats_equipo_fix2():
        _todo = {}
        for _nombre in ["Estadisticas-Por-Equipo.parquet", "Estadisticas-Por-Equipo-Goles80.parquet", "Estadisticas-Ventanas-Goles.parquet"]:
            for _base in [pathlib.Path(__file__).parent.resolve() / _nombre, pathlib.Path(_nombre), pathlib.Path("/mnt/data") / _nombre]:
                if _base.exists():
                    try:
                        _d = pd.read_parquet(_base)
                        _d["Equipo_UP"] = _d["Equipo"].astype(str).str.upper().str.strip()
                        for _k, _v in _d.set_index("Equipo_UP").to_dict("index").items():
                            if _k not in _todo:
                                _todo[_k] = {}
                            _todo[_k].update(_v)
                    except:
                        pass
                    break
        return _todo

    STATS_EQUIPO_FIX2 = cargar_stats_equipo_fix2()

    @st.cache_data(show_spinner=False)
    def cargar_etiquetas_nivel_fix2():
        _todo = {}
        for _base in [pathlib.Path(__file__).parent.resolve() / "Estadisticas-Etiquetas-Nivel.parquet",
                      pathlib.Path("Estadisticas-Etiquetas-Nivel.parquet"),
                      pathlib.Path("/mnt/data") / "Estadisticas-Etiquetas-Nivel.parquet"]:
            if _base.exists():
                try:
                    _d = pd.read_parquet(_base)
                    for _, _r in _d.iterrows():
                        _todo[(str(_r.get("Equipo_UP", "")).upper().strip(),
                               str(_r.get("Lado", "")), str(_r.get("Vs", "")))] = (
                            str(_r.get("Etiqueta", "") or ""), str(_r.get("Linea", "") or ""))
                except:
                    pass
                break
        return _todo

    ETIQUETAS_NIVEL_FIX2 = cargar_etiquetas_nivel_fix2()

    def _etiquetas_html_fix2(eq, lado):
        import html as _h_et
        _up = str(eq).upper().strip()
        _lin = []
        for _lado, _vs in [(lado, "MEDIA+ABAJO"), (lado, "ARRIBA"), ("Total", "ARRIBA")]:
            _et, _linea = ETIQUETAS_NIVEL_FIX2.get((_up, _lado, _vs), ("", ""))
            if not _linea or _linea == "nan":
                continue
            if _et and _et != "nan":
                _lin.append(f"<div style='background:#3a2a00;border-left:4px solid #ffcc00;padding:2px 5px;margin:3px 0'><b>{_h_et.escape(_linea)}</b></div>")
            else:
                _lin.append(f"<div style='opacity:0.75;padding:1px 5px;margin:3px 0'>{_h_et.escape(_linea)}</div>")
        if not _lin:
            return ""
        return ("<div style='font-family:monospace;font-size:10px;color:#e8e8e8;background:#111;"
                "border:1px solid #ffcc00;border-radius:6px;padding:5px 6px;margin:0 0 4px 0;line-height:1.4'>"
                f"<b>🏷 ETIQUETAS NIVEL RIVAL {str(eq).upper().strip()}{_pos_pts_fix2(eq)}</b><br>" + "".join(_lin) + "</div>")

    def _cruce_mercados_fix2():
        try:
            _eqs = list(st.session_state.get("eq_manual_1_fix2", []))
            if len(_eqs) < 2:
                return set()
            _loc = STATS_EQUIPO_FIX2.get(str(_eqs[0]).upper().strip(), {})
            _vis = STATS_EQUIPO_FIX2.get(str(_eqs[1]).upper().strip(), {})
            _cruce = set()
            for _lab, _cands in [("BTTS SI", ["BTTS_SI"]), ("BTTS NO", ["BTTS_NO"]),
                                 ("HT 0,5", ["HT_Over05"]), ("HT Under 0,5", ["HT_Under05", "HT_Under_05"]),
                                 ("Over 1,5", ["Over15"]), ("Under 1,5", ["Under15"]),
                                 ("Over 2,5", ["Over25"]), ("Under 2,5", ["Under25"]),
                                 ("Over 2,5 + BTTS SI", ["Over25_BTTS"]),
                                 ("HT 0,5 + Over 2,5", ["HT05_Over25"]),
                                 ("Over 3,5", ["Over35"]), ("Under 3,5", ["Under35"]),
                                 ("Goles 2ª parte 2+", ["Over15_2P"]),
                                 ("Under 1,5 2ª parte", ["Under15_2P", "Under_15_2P"]),
                                 ("HT 0-0 -> Over 1,5 2ª", ["HT00_Over15_2P"])]:
                for _p in _cands:
                    try:
                        if float(_loc.get(_p + '_Local_%') or 0) >= 60 and float(_vis.get(_p + '_Visitante_%') or 0) >= 60:
                            _cruce.add(_lab)
                    except:
                        pass
            return _cruce
        except:
            return set()

    def _mural_fix2(eq, _cruce=None, lado=None):
        _st = dict(STATS_EQUIPO_FIX2.get(str(eq).upper().strip(), {}))
        if not _st:
            return ""
        # ULT6 DE SU LADO: local del equipo 1, visitante del equipo 2
        _ult6_rows = []
        try:
            _up6 = str(eq).upper().strip()
            _df6 = df_fix2[(df_fix2['HomeNorm'] == _up6) | (df_fix2['AwayNorm'] == _up6)].copy()
            _df6 = _df6.sort_values('Date')
            for _rr6 in _df6.to_dict('records'):
                _es_loc6 = str(_rr6.get('HomeTeam', '')).upper().strip() == _up6
                if lado == "Local" and not _es_loc6:
                    continue
                if lado == "Visitante" and _es_loc6:
                    continue
                try:
                    _hg6 = int(float(_rr6.get('FTHG', 0) or 0)); _ag6 = int(float(_rr6.get('FTAG', 0) or 0))
                    _hthg6 = int(float(_rr6.get('HTHG', 0) or 0)); _htag6 = int(float(_rr6.get('HTAG', 0) or 0))
                except:
                    continue
                _pos6 = _rr6.get('AwayClasPos') if _es_loc6 else _rr6.get('HomeClasPos')
                try: _pos6 = f"{int(float(_pos6))}º"
                except: _pos6 = "?º"
                _j6 = str(int(_rr6.get('JornadaHome' if _es_loc6 else 'JornadaAway', 0) or 0))
                _ult6_rows.append({'j': _j6, 'pos': _pos6, 'hg': _hg6, 'ag': _ag6,
                                   'hthg': _hthg6, 'htag': _htag6, 'loc': _es_loc6})
            _ult6_rows = _ult6_rows[-6:]
        except:
            _ult6_rows = []
        _cond6 = {
            "BTTS SI": (lambda r: r['hg'] > 0 and r['ag'] > 0, False),
            "BTTS NO": (lambda r: not (r['hg'] > 0 and r['ag'] > 0), False),
            "HT 0,5": (lambda r: r['hthg'] + r['htag'] > 0.5, True),
            "HT Under 0,5": (lambda r: r['hthg'] + r['htag'] < 0.5, True),
            "Over 1,5": (lambda r: r['hg'] + r['ag'] > 1.5, False),
            "Under 1,5": (lambda r: r['hg'] + r['ag'] < 1.5, False),
            "Over 2,5": (lambda r: r['hg'] + r['ag'] > 2.5, False),
            "Under 2,5": (lambda r: r['hg'] + r['ag'] < 2.5, False),
            "Over 2,5 + BTTS SI": (lambda r: r['hg'] + r['ag'] > 2.5 and r['hg'] > 0 and r['ag'] > 0, False),
            "HT 0,5 + Over 2,5": (lambda r: r['hthg'] + r['htag'] > 0.5 and r['hg'] + r['ag'] > 2.5, False),
            "Over 3,5": (lambda r: r['hg'] + r['ag'] > 3.5, False),
            "Under 3,5": (lambda r: r['hg'] + r['ag'] < 3.5, False),
            "Goles 2ª parte 2+": (lambda r: (r['hg'] + r['ag']) - (r['hthg'] + r['htag']) > 1.5, False),
            "Under 1,5 2ª parte": (lambda r: (r['hg'] + r['ag']) - (r['hthg'] + r['htag']) < 1.5, False),
            "HT 0-0 -> Over 1,5 2ª": (lambda r: r['hthg'] + r['htag'] == 0 and (r['hg'] + r['ag']) > 1.5, False),
        }
        def _ult6_html(_lab6):
            if not _ult6_rows or _lab6 not in _cond6:
                return ""
            _cumple6, _es_ht6 = _cond6[_lab6]
            _out6 = [f"&nbsp;&nbsp;<span style='color:#888'>ult6 {lado or ''}:</span>"]
            for _r6 in reversed(_ult6_rows):
                _ok6 = _cumple6(_r6)
                _marca6 = "<span style='color:#00c800;font-weight:900'>✓</span>" if _ok6 else "<span style='color:#ff2a2a;font-weight:900'>✗</span>"
                if _lab6 == "HT 0-0 -> Over 1,5 2ª":
                    _res6 = f"[{_r6['hthg']}-{_r6['htag']}] {_r6['hg']}-{_r6['ag']}"
                else:
                    _res6 = f"{_r6['hthg']}-{_r6['htag']}" if _es_ht6 else f"{_r6['hg']}-{_r6['ag']}"
                _extra6 = "➜1,5" if (_lab6 == "HT 0,5" and _r6['hthg'] + _r6['htag'] > 1.5) else ""
                _out6.append(f"&nbsp;&nbsp;&nbsp;&nbsp;J{_r6['j']}: {_res6} vs {_r6['pos']} {_marca6}{(' ' + _extra6) if _extra6 else ''}")
            return "<br>" + "<br>".join(_out6)
        # UNDER 1,5 / UNDER 2,5: si el parquet no los trae, se sacan del Over contrario
        import re as _re_under
        for _u, _o in [("Under15", "Over15"), ("Under25", "Over25")]:
            for _cond in ["Total", "Local", "Visitante"]:
                if _u + '_' + _cond not in _st:
                    _m = _re_under.match(r'\s*(\d+)\s*/\s*(\d+)', str(_st.get(_o + '_' + _cond, '')))
                    if _m:
                        _n, _t = int(_m.group(1)), int(_m.group(2))
                        if _t:
                            _st[_u + '_' + _cond] = f"{_t - _n}/{_t}"
                            _st[_u + '_' + _cond + '_%'] = round((_t - _n) / _t * 100, 1)
        def _v(k):
            return _st.get(k, '-')
        _lin = []
        for _lab, _cands in [("BTTS SI", ["BTTS_SI"]), ("BTTS NO", ["BTTS_NO"]),
                             ("HT 0,5", ["HT_Over05"]), ("HT Under 0,5", ["HT_Under05", "HT_Under_05"]),
                             ("Over 1,5", ["Over15"]), ("Under 1,5", ["Under15"]),
                             ("Over 2,5", ["Over25"]), ("Under 2,5", ["Under25"]),
                             ("Over 2,5 + BTTS SI", ["Over25_BTTS"]),
                             ("HT 0,5 + Over 2,5", ["HT05_Over25"]),
                             ("Over 3,5", ["Over35"]), ("Under 3,5", ["Under35"]),
                             ("Goles 2ª parte 2+", ["Over15_2P"]),
                             ("Under 1,5 2ª parte", ["Under15_2P", "Under_15_2P"]),
                             ("HT 0-0 -> Over 1,5 2ª", ["HT00_Over15_2P"])]:
            _p = next((_c for _c in _cands if _c + '_Total' in _st), None)
            if _p is None:
                continue
            _sub = []
            for _cond in ["Total", "Local", "Visitante"]:
                try:
                    _pct = float(_st.get(_p + '_' + _cond + '_%') or 0)
                except:
                    _pct = 0
                if _pct > 50:
                    _sub.append(f"&nbsp;&nbsp;{_cond} {_v(_p+'_'+_cond)} ({_v(_p+'_'+_cond+'_%')}%)")
            if _sub:
                if _cruce and _lab in _cruce:
                    _lin.append(f"🔥 <b style='text-decoration:underline;text-decoration-color:#ffcc00;text-decoration-thickness:3px;text-underline-offset:3px'>{_lab} CRUCE:</b><br>" + " |<br>".join(_sub) + _ult6_html(_lab))
                else:
                    _lin.append(f"🔥 <b>{_lab}:</b><br>" + " |<br>".join(_sub) + _ult6_html(_lab))
        _sub = []
        for _cond in ["Total", "Local", "Visitante"]:
            _ent = []
            for _let, _res in [("G", "Gana"), ("E", "Empata"), ("P", "Pierde")]:
                _k = f'BTTS_SI_{_res}_{_cond}'
                try:
                    _pct = float(_st.get(_k + '_%') or 0)
                except:
                    _pct = 0
                if _pct > 50:
                    _ent.append(f"{_let} {_v(_k)} ({_v(_k+'_%')}%)")
            if _ent:
                _sub.append(f"&nbsp;&nbsp;{_cond}: " + " / ".join(_ent))
        if _sub:
            _lin.append("🔥 <b>BTTS SI G/E/P:</b><br>" + "<br>".join(_sub))
        for _lab, _p in [("Goles 80+ GANANDO", "G80_Gana"), ("Goles 80+ EMPATANDO", "G80_Empata"), ("Goles 80+ PERDIENDO", "G80_Pierde")]:
            _sub = []
            for _cond in ["Total", "Local", "Visitante"]:
                try:
                    _pct = float(_st.get(_p + '_' + _cond + '_ConGolFavor_%') or 0)
                except:
                    _pct = 0
                if _pct > 50:
                    _extra = f" GF {_v(_p+'_Total_GF')} GC {_v(_p+'_Total_GC')}" if _cond == "Total" else ""
                    _sub.append(f"&nbsp;&nbsp;{_cond} {_v(_p+'_'+_cond+'_ConGolFavor')}/{_v(_p+'_'+_cond+'_Partidos')} ({_v(_p+'_'+_cond+'_ConGolFavor_%')}%){_extra}")
            if _sub:
                _lin.append(f"🔥 <b>{_lab}:</b><br>" + " |<br>".join(_sub))
        _tg = int(_st.get('Local_Gana', 0) or 0) + int(_st.get('Visitante_Gana', 0) or 0)
        _te = int(_st.get('Local_Empata', 0) or 0) + int(_st.get('Visitante_Empata', 0) or 0)
        _tp = int(_st.get('Local_Pierde', 0) or 0) + int(_st.get('Visitante_Pierde', 0) or 0)
        _tt = int(_st.get('Local_Total', 0) or 0) + int(_st.get('Visitante_Total', 0) or 0)
        _sub = []
        for _cond, _g, _e, _p2, _t in [("Total", _tg, _te, _tp, _tt),
                                       ("Local", int(_st.get('Local_Gana', 0) or 0), int(_st.get('Local_Empata', 0) or 0), int(_st.get('Local_Pierde', 0) or 0), int(_st.get('Local_Total', 0) or 0)),
                                       ("Visitante", int(_st.get('Visitante_Gana', 0) or 0), int(_st.get('Visitante_Empata', 0) or 0), int(_st.get('Visitante_Pierde', 0) or 0), int(_st.get('Visitante_Total', 0) or 0))]:
            _ent = [f"{_let} {_n}/{_t} ({_n/_t*100:.1f}%)" for _let, _n in [("G", _g), ("E", _e), ("P", _p2)] if _t and _n / _t * 100 > 50]
            if _ent:
                _sub.append(f"&nbsp;&nbsp;{_cond}: " + " / ".join(_ent))
        if _sub:
            _lin.append("🔥 <b>G/E/P:</b><br>" + "<br>".join(_sub))
        if False:
            def _pf(k):
                try: return float(_st.get(k, 0) or 0)
                except: return 0.0
            _lin.append("<div style='background:#0A2342;color:#fff;font-weight:900;text-align:center;padding:2px;margin:6px 0 3px 0;border-radius:4px'>━━ VENTANAS 1ª PARTE ━━</div>")
            for _tag_v, _lab_v, _col_v, _txt_v in [("V0115", "01-15", "#00BFFF", "#000"), ("V1630", "16-30", "#00c800", "#000"), ("V3145", "31-45+", "#ffcc00", "#000"), ("V4660", "46-60", "#ff8c00", "#000"), ("V6175", "61-75", "#ff2a2a", "#fff"), ("V7690", "76-90+", "#A020F0", "#fff")]:
                if _tag_v == "V4660":
                    _lin.append("<div style='background:#8a4b00;color:#fff;font-weight:900;text-align:center;padding:2px;margin:6px 0 3px 0;border-radius:4px'>━━ VENTANAS 2ª PARTE ━━</div>")
                _lin.append(
                    f"<div style='border-left:4px solid {_col_v};padding:2px 0 2px 5px;margin:4px 0;line-height:1.35'>"
                    f"<span style='background:{_col_v};color:{_txt_v};font-weight:900;padding:0 5px;border-radius:3px'>{_lab_v}</span> gol {_pf(_tag_v+'_Totales_Total_%'):.1f}% [ult5 {_v(_tag_v+'_Totales_Total_Ult5')}]<br>"
                    f"marca {_pf(_tag_v+'_Favor_Total_%'):.1f}% | encaja {_pf(_tag_v+'_Contra_Total_%'):.1f}%<br>"
                    f"&nbsp;&nbsp;Local {_pf(_tag_v+'_Totales_Local_%'):.1f}% [ult4 {_v(_tag_v+'_Totales_Local_Ult4')}]<br>"
                    f"&nbsp;&nbsp;Visitante {_pf(_tag_v+'_Totales_Visitante_%'):.1f}% [ult4 {_v(_tag_v+'_Totales_Visitante_Ult4')}]"
                    f"</div>"
                )
        if not _lin:
            return ""
        return ("<div style='font-family:monospace;font-size:10px;color:#e8e8e8;background:#000;"
                "border:1px solid #333;border-radius:6px;padding:5px 6px;margin:0 0 4px 0;line-height:1.4'>"
                + "<br>".join(_lin) + "</div>")
############

    import json, time
    FILE_PERSIST_PRED_FIX2 = pathlib.Path(__file__).parent.resolve() / ".persist_pred_48h_fix2.json"
    TTL_48H = 48 * 3600
    def _load_persist_48h_fix2():
        if not FILE_PERSIST_PRED_FIX2.exists():
            return {}
        try:
            if time.time() - FILE_PERSIST_PRED_FIX2.stat().st_mtime > TTL_48H:
                FILE_PERSIST_PRED_FIX2.unlink(missing_ok=True)
                return {}
            with open(FILE_PERSIST_PRED_FIX2, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return {}
    def _save_persist_48h_fix2():
        try:
            data = {
                "ligas_pred_fix2": st.session_state.get("ligas_pred_fix2", []),
                "fecha_pred_fix2": st.session_state.get("fecha_pred_fix2", "Todas"),
                "min_desde_pred_fix2": st.session_state.get("min_desde_pred_fix2", ""),
                "min_hasta_pred_fix2": st.session_state.get("min_hasta_pred_fix2", ""),
                "partidos_pred_sel_fix2": st.session_state.get("partidos_pred_sel_fix2", []),
                "eq_manual_1_fix2": st.session_state.get("eq_manual_1_fix2", []),
                "eq_manual_2_fix2": st.session_state.get("eq_manual_2_fix2", []),
                "cond_loc_pred_fix2": st.session_state.get("cond_loc_pred_fix2", "Local en casa / Visitante fuera"),
                "filtro_ht_ft_unico_2026_v9_fix2": st.session_state.get("filtro_ht_ft_unico_2026_v9_fix2", []),
                "ver_goleadores_fix2": st.session_state.get("ver_goleadores_fix2", "OFF"),
                "ambos_marcan_fix2": st.session_state.get("ambos_marcan_fix2", "-"),
            }
            with open(FILE_PERSIST_PRED_FIX2, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except:
            pass

    _persist_fix2 = _load_persist_48h_fix2()
    if "ligas_pred_fix2" not in st.session_state:
        st.session_state.ligas_pred_fix2 = _persist_fix2.get("ligas_pred_fix2") or st.query_params.get_all("ligas_pred_fix2")
    if "fecha_pred_fix2" not in st.session_state:
        st.session_state.fecha_pred_fix2 = _persist_fix2.get("fecha_pred_fix2") or st.query_params.get("fecha_pred_fix2", "Todas")
    if "min_desde_pred_fix2" not in st.session_state:
        st.session_state.min_desde_pred_fix2 = _persist_fix2.get("min_desde_pred_fix2") or st.query_params.get("min_desde_pred_fix2", "")
    if "min_hasta_pred_fix2" not in st.session_state:
        st.session_state.min_hasta_pred_fix2 = _persist_fix2.get("min_hasta_pred_fix2") or st.query_params.get("min_hasta_pred_fix2", "")
    if "partidos_pred_sel_fix2" not in st.session_state:
        st.session_state.partidos_pred_sel_fix2 = _persist_fix2.get("partidos_pred_sel_fix2") or st.query_params.get_all("partidos_pred_sel_fix2")
    if "eq_manual_1_fix2" not in st.session_state:
        st.session_state.eq_manual_1_fix2 = _persist_fix2.get("eq_manual_1_fix2") or st.query_params.get_all("eq_manual_1_fix2")
    if "eq_manual_2_fix2" not in st.session_state:
        st.session_state.eq_manual_2_fix2 = _persist_fix2.get("eq_manual_2_fix2") or st.query_params.get_all("eq_manual_2_fix2")
    if "cond_loc_pred_fix2" not in st.session_state:
        st.session_state.cond_loc_pred_fix2 = _persist_fix2.get("cond_loc_pred_fix2") or st.query_params.get("cond_loc_pred_fix2", "Local en casa / Visitante fuera")
    if "filtro_ht_ft_unico_2026_v9_fix2" not in st.session_state:
        st.session_state.filtro_ht_ft_unico_2026_v9_fix2 = _persist_fix2.get("filtro_ht_ft_unico_2026_v9_fix2") or st.query_params.get_all("filtro_ht_ft_unico_2026_v9_fix2")
    if "ambos_marcan_fix2" not in st.session_state:
        st.session_state.ambos_marcan_fix2 = _persist_fix2.get("ambos_marcan_fix2") or st.query_params.get("ambos_marcan_fix2", "-")

    if st.button(" LIMPIAR TODO EL BLOQUE PREDICCION FIX2", key="btn_limpiar_pred_fix2", use_container_width=True):
        for k in ["ligas_pred_fix2","fecha_pred_fix2","min_desde_pred_fix2","min_hasta_pred_fix2","partidos_pred_sel_fix2","eq_manual_1_fix2","eq_manual_2_fix2","filtro_ht_ft_unico_2026_v9_fix2","cond_loc_pred_fix2"]:
            if k in st.session_state:
                del st.session_state[k]
        for k in ["ligas_pred_fix2","fecha_pred_fix2","min_desde_pred_fix2","min_hasta_pred_fix2"]:
            if k in st.query_params:
                del st.query_params[k]
        try:
            FILE_PERSIST_PRED_FIX2.unlink(missing_ok=True)
        except:
            pass
        st.rerun()

    _save_persist_48h_fix2()

    @st.cache_data(show_spinner=False)
    def cargar_base_europa_fix2_v2():
        def _find_first(names):
            for name in names:
                for base in [pathlib.Path(name), pathlib.Path(__file__).parent.resolve()/name, pathlib.Path("/mnt/data")/name]:
                    if base.exists():
                        return base
            return None
        def _load_concat_partidos(file_list):
            dfs=[]
            for name in file_list:
                for base in [pathlib.Path(name), pathlib.Path(__file__).parent.resolve()/name, pathlib.Path("/mnt/data")/name]:
                    if base.exists():
                        try:
                            if str(base).endswith('.parquet'):
                                dfs.append(pd.read_parquet(base))
                            else:
                                dfs.append(pd.read_csv(base, on_bad_lines='skip'))
                        except:
                            pass
                        break
            if not dfs:
                return pd.DataFrame()
            df_all = pd.concat(dfs, ignore_index=True)
            if 'fixture_id' in df_all.columns:
                df_all = df_all.drop_duplicates(subset=['fixture_id'], keep='last')
            return df_all

        def _load_concat_goles(file_list):
            dfs=[]
            for name in file_list:
                for base in [pathlib.Path(name), pathlib.Path(__file__).parent.resolve()/name, pathlib.Path("/mnt/data")/name]:
                    if base.exists():
                        try:
                            if str(base).endswith('.parquet'):
                                dfs.append(pd.read_parquet(base))
                            else:
                                dfs.append(pd.read_csv(base, on_bad_lines='skip'))
                        except:
                            pass
                        break
            if not dfs:
                return pd.DataFrame()
            df_all = pd.concat(dfs, ignore_index=True)
            # NO borrar por fixture_id solo - perderias minutos
            if 'fixture_id' in df_all.columns:
                cols = [c for c in ['fixture_id','minuto','minute','m','equipo','team_id'] if c in df_all.columns]
                if len(cols) >=2:
                    df_all = df_all.drop_duplicates(subset=cols, keep='last')
                else:
                    df_all = df_all.drop_duplicates(subset=['fixture_id'], keep='last')
            return df_all

        # partidos: solo 1 fichero
        df_e = _load_concat_partidos(["base_partidos.parquet"])
        if not df_e.empty:
            df_e['HomeNorm'] = df_e['HomeTeam'].astype(str).str.upper().str.strip()
            df_e['AwayNorm'] = df_e['AwayTeam'].astype(str).str.upper().str.strip()
            # Fechas en bloque: mismo resultado, sin ir fila a fila
            _date_orig_fix2 = df_e['Date'].astype(str)
            df_e['Date'] = pd.to_datetime(_date_orig_fix2, dayfirst=True, errors='coerce')
            _mask_nat_fix2 = df_e['Date'].isna()
            if _mask_nat_fix2.any():
                df_e.loc[_mask_nat_fix2, 'Date'] = pd.to_datetime(_date_orig_fix2[_mask_nat_fix2], errors='coerce')
            df_e = df_e.sort_values(['League','Season','Date']).copy()
            # USA TU jornada_num DEL CSV/PARQUET - NO RECALCULA
            if 'jornada_num' in df_e.columns:
                df_e['Jornada'] = df_e['jornada_num'].astype(str).str.extract(r'(\d+)').astype(float).fillna(0).astype(int)
            # ORDEN JUGADO POR EQUIPO: local jornada_home, visitante jornada_away
            for _col_j, _col_nueva in [('jornada_home', 'JornadaHome'), ('jornada_away', 'JornadaAway')]:
                if _col_j in df_e.columns:
                    df_e[_col_nueva] = df_e[_col_j].astype(str).str.extract(r'(\d+)').astype(float).fillna(0).astype(int)
                else:
                    df_e[_col_nueva] = df_e['Jornada']
            else:
                df_e['Jornada'] = 0
                for (l_name, s_name), g_s in df_e.groupby(['League','Season'], sort=False):
                    g_s = g_s.sort_values('Date')
                    idxs = g_s.index.to_numpy()
                    n_teams = len(pd.unique(pd.concat([g_s['HomeTeam'], g_s['AwayTeam']]).dropna()))
                    ppj = max(n_teams // 2, 1)
                    df_e.loc[idxs, 'Jornada'] = (np.arange(len(idxs)) // ppj) + 1

        # goles: solo 1 fichero
        df_g = _load_concat_goles(["base_goles.parquet"])
        ev = {}
        ###########BLOQUE GOLES FIX 2 GOLEADOR ASISTENTE
        if not df_g.empty:
            # Minutos en bloque: mismo resultado, sin ir fila a fila
            # "45+2" -> 47, "45'" -> 45, "45.0" -> 45, vacío -> 0
            df_g['fid_str'] = df_g['fixture_id'].astype(str).str.split('.').str[0]
            _min_raw_fix2 = df_g.get('minuto', 0).astype(str).str.replace("'", "", regex=False).str.strip()
            _min_partes_fix2 = _min_raw_fix2.str.split("+", n=1, expand=True)
            _min_base_fix2 = pd.to_numeric(_min_partes_fix2[0], errors='coerce').fillna(0)
            if _min_partes_fix2.shape[1] > 1:
                _min_extra_fix2 = pd.to_numeric(_min_partes_fix2[1], errors='coerce').fillna(0)
            else:
                _min_extra_fix2 = 0
            df_g['m'] = (_min_base_fix2 + _min_extra_fix2).astype(int)
            for fid, sub in df_g.groupby('fid_str'):
                _lista_ev = [{'m': int(r.get('m', 0)), 'team': str(r.get('equipo','')), 'tipo': str(r.get('tipo','')), 'goleador': str(r.get('goleador','')), 'asistente': str(r.get('asistente',''))} for _, r in sub.iterrows()]
                _lista_ev.sort(key=lambda x: x.get('m', 0))
                ev[fid] = _lista_ev
        return df_e, ev

    df_europa_fix2, eventos_europa_fix2 = cargar_base_europa_fix2_v2()

#
    # CLAS: ya viene en el parquet (HomeClasPos/HomeClasPts/AwayClasPos/AwayClasPts)
    # No se carga Base-Clasificacion-Jornada.csv

    df_fix2 = df_europa_fix2
    eventos_fix2 = eventos_europa_fix2

    def _pos_pts_fix2(eq):
        try:
            _up = str(eq).upper().strip()
            _df = df_fix2[(df_fix2['HomeNorm'] == _up) | (df_fix2['AwayNorm'] == _up)].sort_values('Date', ascending=False)
            for _, _rr in _df.iterrows():
                _es_loc = str(_rr.get('HomeTeam','')).upper().strip() == _up
                try:
                    _pos = int(float(_rr.get('HomeClasPos') if _es_loc else _rr.get('AwayClasPos')))
                    _pts = int(float(_rr.get('HomeClasPts') if _es_loc else _rr.get('AwayClasPts')))
                    return f" {_pos}º {_pts}pts"
                except:
                    continue
        except:
            pass
        return ""

    # CSV YA VIENE LIMPIO DEL 11 - sin normaliza, compara directo

    # BOTON MOSTRAR PARTIDOS FIX2 BORRADO - SOLO RESUMEN

    ligas_fut_all_fix2 = sorted(df_futuro_fix2['League_CSV'].dropna().unique().tolist())
    keywords_eu = ["Eliteserien","Eredivisie","Bundesliga","LaLiga","Premier","Serie A","Ligue","Pro League","First League Bulgaria","Super Lig","Ekstraklasa","Primeira Liga","K League","K LEAGUE","J1 League","J2 League","CSL","Chinese Super League","A-League","MLS","Brasileirao","Liga MX"]
    if not df_europa_fix2.empty and 'League' in df_europa_fix2.columns:
        ligas_europa_set_fix2 = set(df_europa_fix2['League'].dropna().astype(str).tolist())
        ligas_por_europa = [l for l in ligas_fut_all_fix2 if any(str(l) == str(le) or str(l) in str(le) or str(le) in str(l) for le in ligas_europa_set_fix2)]
        ligas_por_key = [l for l in ligas_fut_all_fix2 if any(k.lower() in l.lower() for k in keywords_eu)]
        ligas_fut_fix2 = sorted(list(set(ligas_por_europa + ligas_por_key)))
        if not ligas_fut_fix2:
            ligas_fut_fix2 = sorted(list(set(ligas_por_key)))
    else:
        ligas_fut_fix2 = [l for l in ligas_fut_all_fix2 if any(k.lower() in l.lower() for k in keywords_eu)]
        if not ligas_fut_fix2:
            ligas_fut_fix2 = ligas_fut_all_fix2

    c_lp4_fix2 = st.columns([1])[0]
    with c_lp4_fix2:
        ver_goleadores_fix2 = st.selectbox("GOLEADOR+ASIST", ["ON","OFF"], index=0 if st.session_state.get("ver_goleadores_fix2","OFF")=="ON" else 1, key="ver_goleadores_fix2")
        cond_loc_pred_fix2 = "TODOS"
        res_1p_tipo_fix2 = st.selectbox("Resultado 1ªP", ["TODOS","EMPATE","GANA","PIERDE","EMPATEGANA","EMPATEPIERDE","GANAPIERDE"], index=0, key="res_1p_tipo_pred_fix2")
        res_ft_tipo_fix2 = st.selectbox("Resultado FINAL FIX2", ["TODOS","GANA","EMPATA","PIERDE","GANAEMPATA","GANAPIERDE","EMPATAPIERDE"], index=0, key="res_ft_tipo_fix2")
        opciones_res_fix2 = [f"{a}-{b}_1ªP" for a in range(5) for b in range(5)] + [f"{a}-{b}_2ªP" for a in range(5) for b in range(5)]
        resultados_pred_sel_fix2 = st.multiselect("Resultado 1ªP / 2ªP", opciones_res_fix2, default=[], key="filtro_ht_ft_unico_2026_v9_fix2", placeholder="Ej: 0-0_1ªP")
        # AMBOS MARCAN movido debajo de Overs
        res_live_tipo_fix2 = "TODOS"
        min_live_raw_fix2 = ""

    # --- NUEVO DESPLEGABLE LIGAS PARA FILTRAR EQUIPOS ---
    ligas_hist_fix2 = ["TODAS"] + sorted(df_fix2['League'].dropna().astype(str).unique().tolist()) if not df_fix2.empty and 'League' in df_fix2.columns else ["TODAS"]
    liga_hist_sel_fix2 = st.selectbox("LIGA HISTORIAL FIX2", ligas_hist_fix2, index=0, key="liga_hist_fix2")
    if liga_hist_sel_fix2 != "TODAS":
        df_liga_filt = df_fix2[df_fix2['League'].astype(str) == liga_hist_sel_fix2]
        lista_hist_equipos_fix2 = sorted(pd.concat([df_liga_filt['HomeTeam'], df_liga_filt['AwayTeam']]).dropna().astype(str).unique().tolist())
    else:
        lista_hist_equipos_fix2 = sorted(pd.concat([df_fix2['HomeTeam'], df_fix2['AwayTeam']]).dropna().astype(str).unique().tolist())

    # MIN DESDE/HASTA - MISMA LINEA IZQ/DCHA PEQUEÑO CENTRADO - FIX MOVIL REAL
    c_min_a_fix2, c_min_b_fix2 = st.columns([1,1], gap="small")
    with c_min_a_fix2:
        min_desde_pred_raw_fix2 = st.text_input("MIN DESDE FIX2", key="min_desde_pred_fix2", placeholder="-")
    with c_min_b_fix2:
        min_hasta_pred_raw_fix2 = st.text_input("MIN HASTA FIX2", key="min_hasta_pred_fix2", placeholder="-")

    import streamlit.components.v1 as components
    components.html("""
    <script>
    (function(){
      const doc = window.parent.document;
      function fixMin(){
        const a = doc.querySelector('input[aria-label="MIN DESDE FIX2"]');
        if(!a) return;
        const hb = a.closest('div[data-testid="stHorizontalBlock"]');
        if(!hb) return;
        hb.style.setProperty('display','flex','important');
        hb.style.setProperty('flex-direction','row','important');
        hb.style.setProperty('flex-wrap','nowrap','important');
        hb.style.setProperty('justify-content','center','important');
        hb.style.setProperty('align-items','center','important');
        hb.style.setProperty('gap','10px','important');
        hb.style.setProperty('max-width','230px','important');
        hb.style.setProperty('width','230px','important');
        hb.style.setProperty('margin','0 auto','important');
        hb.querySelectorAll(':scope > div[data-testid="column"]').forEach(col=>{
          col.style.setProperty('flex','0 0 105px','important');
          col.style.setProperty('min-width','105px','important');
          col.style.setProperty('max-width','105px','important');
          col.style.setProperty('width','105px','important');
        });
        // aprieta el input interno para que no ocupe 100vw
        hb.querySelectorAll('input[aria-label="MIN DESDE FIX2"], input[aria-label="MIN HASTA FIX2"]').forEach(inp=>{
          inp.style.setProperty('max-width','105px','important');
          inp.style.setProperty('width','105px','important');
          const wrap = inp.closest('div[data-testid="stTextInput"]');
          if(wrap){
            wrap.style.setProperty('max-width','105px','important');
            wrap.style.setProperty('width','105px','important');
            wrap.style.setProperty('margin','0 auto','important');
          }
        });
      }
      setTimeout(fixMin, 200);
      setTimeout(fixMin, 800);
    })();
    </script>
    """, height=0)

    equipos_manuales_2_fix2 = []
    # EQUIPOS MANUALES 2 QUITADO - solo uso el 1
    # --- EQUIPOS MANUALES 1 FIX2 - CHIPS MOVIL, 1 TOQUE = BORRAR ---
    if "eq_manual_1_fix2" not in st.session_state:
        st.session_state.eq_manual_1_fix2 = []

    st.markdown("**Equipos manuales 1 FIX2**")

    nuevo_eq_fix2 = st.selectbox(
        "Añadir equipo",
        ["-"] + [e for e in lista_hist_equipos_fix2 if e not in st.session_state.eq_manual_1_fix2],
        index=0,
        key="eq_manual_1_add_fix2",
    )

    if nuevo_eq_fix2 != "-" and nuevo_eq_fix2 not in st.session_state.eq_manual_1_fix2:
        st.session_state.eq_manual_1_fix2.append(nuevo_eq_fix2)
        st.rerun()

    equipos_manuales_1_fix2 = list(st.session_state.eq_manual_1_fix2)

    if equipos_manuales_1_fix2:
        if st.button("🗑 BORRAR TODOS LOS EQUIPOS", key="del_todos_eq1_fix2", use_container_width=True):
            st.session_state.eq_manual_1_fix2 = []
            st.rerun()

    if equipos_manuales_1_fix2:
        cols_quitar = st.columns(len(equipos_manuales_1_fix2))
        for i, eq in enumerate(equipos_manuales_1_fix2):
            with cols_quitar[i]:
                if st.button(f"❌ {eq}", key=f"del_eq1_fix2_{eq}", use_container_width=True):
                    st.session_state.eq_manual_1_fix2.remove(eq)
                    st.rerun()
    else:
        st.caption("Sin equipos seleccionados")

    goles_parte_fix2 = st.selectbox("GOLES PARTE", ["Todo","1ªParte","2ªParte"], index=0, key="goles_parte_fix2")
    overs_sel_fix2 = st.multiselect("Overs / Unders por parte", ["1P >0.5","1P >1.5","1P >2.5","2P >0.5","2P >1.5","2P >2.5"], default=[], key="overs_unders_pred_fix2", placeholder="Ej: 1P >0.5")
    ambos_marcan_fix2 = st.selectbox("AMBOS MARCAN", ["-","SI","NO"], index=["-","SI","NO"].index(st.session_state.get("ambos_marcan_fix2","-")), key="ambos_marcan_fix2")

    ligas_pred_sel_fix2 = []
    fecha_pred_sel_fix2 = "Todas"
    df_base_pred_fix2 = df_futuro_fix2

    def _parse_min_pred_fix2(v):
        try:
            if v is None or str(v).strip() in ["", "-", "–", "—"]: return None
            return int(str(v).strip().replace("'", ""))
        except: return None
    MIN_DESDE_PRED_FIX2 = _parse_min_pred_fix2(min_desde_pred_raw_fix2)
    MIN_HASTA_PRED_FIX2 = _parse_min_pred_fix2(min_hasta_pred_raw_fix2)
    MIN_LIVE_FIX2 = _parse_min_pred_fix2(min_live_raw_fix2)

    if fecha_pred_sel_fix2!= "Todas":
        try:
            f_date_fix2 = pd.to_datetime(fecha_pred_sel_fix2, dayfirst=True).date()
            df_base_pred_fix2 = df_base_pred_fix2[df_base_pred_fix2['Date'].dt.date >= f_date_fix2]
        except: pass

    df_base_pred_fix2 = df_base_pred_fix2.sort_values('Date').head(1000)

    opciones_partidos_fix2 = []
    for _, r in df_base_pred_fix2.iterrows():
        try:
            fecha_s = r['Date'].strftime("%d/%m")
            liga_s = str(r['League_CSV'])[:15]
            h = str(r['HomeTeam']).strip()
            a = str(r['AwayTeam']).strip()
            fid = str(r.get('fixture_id',''))
            opciones_partidos_fix2.append(f"{fecha_s} | {liga_s} | {h} vs {a} | {fid}")
        except: continue

    partidos_sel_fix2 = []
    # DESPLEGABLE PARTIDO FUTURO QUITADO - solo uso manual

    partidos_pred_copy_fix2 = []
    equipos_a_mostrar_fix2 = []
    tiene_manuales_fix2 = (len(equipos_manuales_1_fix2) > 0 or len(equipos_manuales_2_fix2) > 0)

    if not partidos_sel_fix2 and not tiene_manuales_fix2:
        pass
    else:
        partidos_pred_copy_fix2 = []
        lista_resumen_fix2 = []
        _murales_pares_fix2 = []
        partidos_a_iterar_fix2 = partidos_sel_fix2 if partidos_sel_fix2 else ["MANUAL | Manual | Manual vs Manual | 0"]

        for partido_str_fix2 in partidos_a_iterar_fix2:
            try:
                partes_fix2 = partido_str_fix2.split("|")
                teams_part_fix2 = partes_fix2[2].strip() if len(partes_fix2)>=3 else ""
                if " vs " in teams_part_fix2:
                    h_fut_fix2, a_fut_fix2 = [x.strip() for x in teams_part_fix2.split(" vs ")]
                else:
                    continue
            except:
                continue

            # calcula 2/5 y 1/9 para el futuro antes de pintar
            def _cnt_fut_fix2(nom):
                _up = nom.upper().strip()
                _df = df_fix2[(df_fix2['HomeNorm'] == _up) | (df_fix2['AwayNorm'] == _up)] if 'HomeNorm' in df_fix2.columns else df_fix2[(df_fix2['HomeTeam'].astype(str).str.upper().str.strip() == _up) | (df_fix2['AwayTeam'].astype(str).str.upper().str.strip() == _up)]
                _tot = len(_df)
                _df_f = _df.copy()
                if resultados_pred_sel_fix2:
                    sel_fix2 = resultados_pred_sel_fix2
                    set_1p = set(); set_2p = set()
                    for s in sel_fix2:
                        if "_1ªP" in s:
                            try: _x,_y = s.replace("_1ªP","").split("-"); set_1p.add((int(_x),int(_y)))
                            except: pass
                        if "_2ªP" in s:
                            try: _x,_y = s.replace("_2ªP","").split("-"); set_2p.add((int(_x),int(_y)))
                            except: pass
                    if set_1p or set_2p:
                        def _cumple(rr):
                            try:
                                hg_ = int(float(rr.get('FTHG',0) or 0)); ag_ = int(float(rr.get('FTAG',0) or 0))
                                hthg_ = int(float(rr.get('HTHG',0) or 0)); htag_ = int(float(rr.get('HTAG',0) or 0))
                            except: return False
                            if set_1p and (hthg_, htag_) in set_1p: return True
                            if set_2p and (hg_, ag_) in set_2p: return True
                            return False
                        _df_f = _df_f[_df_f.apply(_cumple, axis=1)]
                return len(_df_f), _tot
            f_h_filt, f_h_tot = _cnt_fut_fix2(h_fut_fix2)
            f_a_filt, f_a_tot = _cnt_fut_fix2(a_fut_fix2)
            st.markdown(f"<div style='font-family:monospace;font-weight:900;background:#FFFFFF;color:#000;padding:6px 8px;margin:12px 0 4px 0;font-size:12px;border:1px solid #000'>🔮 FUTURO FIX2: {h_fut_fix2} {f_h_filt}/{f_h_tot} vs {a_fut_fix2} {f_a_filt}/{f_a_tot} | {partes_fix2[0].strip()}</div>", unsafe_allow_html=True)

            if "MANUAL" in partido_str_fix2:
                equipos_a_mostrar_fix2 = []
                if equipos_manuales_1_fix2: equipos_a_mostrar_fix2.extend(equipos_manuales_1_fix2)
                if equipos_manuales_2_fix2: equipos_a_mostrar_fix2.extend(equipos_manuales_2_fix2)
            else:
                equipos_a_mostrar_fix2 = [h_fut_fix2, a_fut_fix2]
                if equipos_manuales_1_fix2: equipos_a_mostrar_fix2.extend(equipos_manuales_1_fix2)
                if equipos_manuales_2_fix2: equipos_a_mostrar_fix2.extend(equipos_manuales_2_fix2)

            for nombre_eq_fix2 in equipos_a_mostrar_fix2:
                # SIN normaliza: tu equipo tal cual del parquet, en mayúsculas y sin espacios, igual que los goles
                norm_eq_fix2 = nombre_eq_fix2.upper().strip()
                eq_up_fix2 = nombre_eq_fix2.upper().strip()
                df_team_fix2 = df_fix2[(df_fix2['HomeNorm'] == eq_up_fix2) | (df_fix2['AwayNorm'] == eq_up_fix2)] if 'HomeNorm' in df_fix2.columns else df_fix2[(df_fix2['HomeTeam'].astype(str).str.upper().str.strip() == eq_up_fix2) | (df_fix2['AwayTeam'].astype(str).str.upper().str.strip() == eq_up_fix2)]

                if cond_loc_pred_fix2 == "equipo local solamente partidos de local" and nombre_eq_fix2 == h_fut_fix2:
                    df_team_fix2 = df_team_fix2[df_team_fix2['HomeNorm'] == eq_up_fix2] if 'HomeNorm' in df_team_fix2.columns else df_team_fix2[df_team_fix2['HomeTeam'].astype(str).str.upper().str.strip() == eq_up_fix2]
                elif cond_loc_pred_fix2 == "equipo visitante solamente sus partidos de visitante" and nombre_eq_fix2 == a_fut_fix2:
                    df_team_fix2 = df_team_fix2[df_team_fix2['AwayTeam'].astype(str).str.upper().str.strip() == eq_up_fix2]
                elif cond_loc_pred_fix2 == "Local en casa / Visitante fuera":
                    if nombre_eq_fix2 == h_fut_fix2:
                        df_team_fix2 = df_team_fix2[df_team_fix2['HomeTeam'].astype(str).str.upper().str.strip() == eq_up_fix2]
                    elif nombre_eq_fix2 == a_fut_fix2:
                        df_team_fix2 = df_team_fix2[df_team_fix2['AwayTeam'].astype(str).str.upper().str.strip() == eq_up_fix2]

                # BASE TOTAL SIN FILTROS - Para testigo JX ante cualquier filtro
                df_team_base_total_fix2 = df_team_fix2.copy()
                try:
                    df_team_base_total_fix2['Date_parsed_tmp'] = pd.to_datetime(df_team_base_total_fix2['Date'], dayfirst=True, errors='coerce')
                    df_team_base_total_fix2 = df_team_base_total_fix2.sort_values('Date_parsed_tmp').reset_index(drop=True)
                    df_team_base_total_fix2['J_EQ'] = range(1, len(df_team_base_total_fix2)+1)
                    df_team_fix2['J_EQ'] = df_team_base_total_fix2['J_EQ'].values
                    df_team_base_pred_fix2 = df_team_base_total_fix2.copy()
                except:
                    df_team_base_total_fix2['J_EQ'] = range(1, len(df_team_base_total_fix2)+1)
                    df_team_fix2['J_EQ'] = df_team_base_total_fix2['J_EQ'].values
                    df_team_base_pred_fix2 = df_team_base_total_fix2.copy()

                # Esta es la base que usaremos para sacar las 15 jornadas - SIN filtros de desplegables
                df_team_base_pred_fix2 = df_team_base_total_fix2.copy()
                if resultados_pred_sel_fix2: # [TAG-FIX2-SET-UNICO-NO-TOCAR-FIX3] - [TAG-FIX2-SET-FINAL]
                    sel_fix2 = resultados_pred_sel_fix2
                    set_1p_fix2 = set(); set_2p_fix2 = set()
                    for s in sel_fix2:
                        if "_1ªP" in s:
                            try: _x,_y = s.replace("_1ªP","").split("-"); set_1p_fix2.add((int(_x),int(_y))) # 
                            except: pass
                        if "_2ªP" in s:
                            try: _x,_y = s.replace("_2ªP","").split("-"); set_2p_fix2.add((int(_x),int(_y))) # 
                            except: pass
                    if set_1p_fix2 or set_2p_fix2:
                        def _cumple_res_pred_fix2(rr):
                            try:
                                hg_ = int(float(rr.get('FTHG',0) or 0)); ag_ = int(float(rr.get('FTAG',0) or 0))
                                hthg_ = int(float(rr.get('HTHG',0) or 0)); htag_ = int(float(rr.get('HTAG',0) or 0))
                            except: return False
                            if set_1p_fix2 and (hthg_, htag_) in set_1p_fix2: return True
                            if set_2p_fix2 and (hg_, ag_) in set_2p_fix2: return True
                            return False
                        df_team_fix2 = df_team_fix2[df_team_fix2.apply(_cumple_res_pred_fix2, axis=1)]

                if overs_sel_fix2:
                    def _cumple_overs_pred_fix2(rr):
                        try:
                            hg_ = int(float(rr.get('FTHG',0) or 0)); ag_ = int(float(rr.get('FTAG',0) or 0))
                            hthg_ = int(float(rr.get('HTHG',0) or 0)); htag_ = int(float(rr.get('HTAG',0) or 0))
                            if hthg_==0 and htag_==0:
                                try:
                                    fid = str(rr.get('fixture_id','')).split('.')[0]
                                    c1=0; c2=0
                                    for ev in eventos_fix2.get(fid, []):
                                        if ev.get('m',999)<=45 and 'Missed' not in ev.get('tipo',''):
                                            if str(ev.get('team','')) == str(rr.get('HomeTeam','')):
                                                c1+=1
                                            else:
                                                c2+=1
                                    if c1+c2>0:
                                        hthg_=c1; htag_=c2
                                except:
                                    pass
                        except:
                            return False
                        g1 = hthg_ + htag_
                        g2 = (hg_ + ag_) - g1
                        if g2 < 0: g2 = 0
                        for o in overs_sel_fix2:
                            if o == "1P >0.5" and not (g1 > 0.5): return False
                            if o == "1P >1.5" and not (g1 > 1.5): return False
                            if o == "1P >2.5" and not (g1 > 2.5): return False
                            if o == "2P >0.5" and not (g2 > 0.5): return False
                            if o == "2P >1.5" and not (g2 > 1.5): return False
                            if o == "2P >2.5" and not (g2 > 2.5): return False
                        return True
                    df_team_fix2 = df_team_fix2[df_team_fix2.apply(_cumple_overs_pred_fix2, axis=1)]

                if ambos_marcan_fix2 != "-":
                    def _cumple_btts_fix2(rr):
                        try:
                            hg_ = int(float(rr.get('FTHG',0) or 0)); ag_ = int(float(rr.get('FTAG',0) or 0))
                        except:
                            return False
                        btts = (hg_ > 0 and ag_ > 0)
                        return btts if ambos_marcan_fix2 == "SI" else not btts
                    df_team_fix2 = df_team_fix2[df_team_fix2.apply(_cumple_btts_fix2, axis=1)]

                if res_1p_tipo_fix2!= "TODOS":
                    def _cumple_1p_tipo_fix2(rr):
                        try:
                            hthg_ = int(float(rr.get('HTHG',0) or 0)); htag_ = int(float(rr.get('HTAG',0) or 0))
                        except: return False
                        hn_ = str(rr.get('HomeTeam','')); an_ = str(rr.get('AwayTeam',''))
                        if norm_eq_fix2 == hn_:
                            r_ = "GANA" if hthg_ > htag_ else "EMPATE" if hthg_ == htag_ else "PIERDE"
                        elif norm_eq_fix2 == an_:
                            r_ = "GANA" if htag_ > hthg_ else "EMPATE" if htag_ == hthg_ else "PIERDE"
                        else:
                            return False
                        if res_1p_tipo_fix2 == "EMPATE": return r_ == "EMPATE"
                        if res_1p_tipo_fix2 == "GANA": return r_ == "GANA"
                        if res_1p_tipo_fix2 == "PIERDE": return r_ == "PIERDE"
                        if res_1p_tipo_fix2 == "EMPATEGANA": return r_ in ("EMPATE","GANA")
                        if res_1p_tipo_fix2 == "EMPATEPIERDE": return r_ in ("EMPATE","PIERDE")
                        if res_1p_tipo_fix2 == "GANAPIERDE": return r_ in ("GANA","PIERDE")
                        return True
                    df_team_fix2 = df_team_fix2[df_team_fix2.apply(_cumple_1p_tipo_fix2, axis=1)]

                if res_ft_tipo_fix2 != "TODOS":
                    def _cumple_ft_tipo_fix2(rr):
                        try:
                            hg_ = int(float(rr.get('FTHG',0) or 0)); ag_ = int(float(rr.get('FTAG',0) or 0))
                        except: return False
                        hn_ = str(rr.get('HomeTeam','')); an_ = str(rr.get('AwayTeam',''))
                        if norm_eq_fix2 == hn_:
                            r_ = "GANA" if hg_ > ag_ else "EMPATA" if hg_ == ag_ else "PIERDE"
                        elif norm_eq_fix2 == an_:
                            r_ = "GANA" if ag_ > hg_ else "EMPATA" if ag_ == hg_ else "PIERDE"
                        else:
                            return False
                        if res_ft_tipo_fix2 == "GANA": return r_ == "GANA"
                        if res_ft_tipo_fix2 == "EMPATA": return r_ == "EMPATA"
                        if res_ft_tipo_fix2 == "PIERDE": return r_ == "PIERDE"
                        if res_ft_tipo_fix2 == "GANAEMPATA": return r_ in ("GANA","EMPATA")
                        if res_ft_tipo_fix2 == "GANAPIERDE": return r_ in ("GANA","PIERDE")
                        if res_ft_tipo_fix2 == "EMPATAPIERDE": return r_ in ("EMPATA","PIERDE")
                        return True
                    df_team_fix2 = df_team_fix2[df_team_fix2.apply(_cumple_ft_tipo_fix2, axis=1)]

                # --- EDGE LIVE: RESULTADO EN MINUTO X - FIX HT + 2ª PARTE ---
                if res_live_tipo_fix2!= "TODOS" and MIN_LIVE_FIX2 is not None:
                    def _strip_acc_l(s):
                        try:
                            return ''.join(c for c in unicodedata.normalize('NFKD', str(s)) if not unicodedata.combining(c))
                        except:
                            return str(s)
                    def _cumple_live_fix2(rr):
                        fid = str(rr.get('fixture_id','')).split('.')[0]
                        hn_ = str(rr.get('HomeTeam','')); an_ = str(rr.get('AwayTeam',''))
                        hn_c = _strip_acc_l(hn_); an_c = _strip_acc_l(an_)
                        norm_eq_c = _strip_acc_l(norm_eq_fix2)
                        try:
                            hg_ft = int(float(rr.get('FTHG',0) or 0)); ag_ft = int(float(rr.get('FTAG',0) or 0))
                            hthg = int(float(rr.get('HTHG',0) or 0)); htag = int(float(rr.get('HTAG',0) or 0))
                        except:
                            hg_ft=0; ag_ft=0; hthg=0; htag=0
                        evs = eventos_fix2.get(fid, [])
                        # cuenta goles 2ª parte hasta MIN
                        sh_total = (hg_ft - hthg) + (ag_ft - htag)
                        if sh_total <0: sh_total=0
                        sh_up_to = 0
                        hg_live = 0; ag_live = 0; cnt_match=0
                        for ev in evs:
                            m = ev.get('m',0)
                            if m <= 45 or m > MIN_LIVE_FIX2: 
                                if m <= MIN_LIVE_FIX2:
                                    # 1ª parte
                                    team_ev = _strip_acc_l(ev.get('team',''))
                                    tipo = ev.get('tipo','')
                                    if 'Missed' in tipo: continue
                                    if 'Own Goal' in tipo:
                                        if team_ev == hn_c: hg_live+=1; cnt_match+=1
                                        elif team_ev == an_c: ag_live+=1; cnt_match+=1
                                    else:
                                        if team_ev == hn_c: hg_live+=1; cnt_match+=1
                                        elif team_ev == an_c: ag_live+=1; cnt_match+=1
                                continue
                            # 2ª parte hasta MIN
                            sh_up_to += 1
                            team_ev = _strip_acc_l(ev.get('team',''))
                            tipo = ev.get('tipo','')
                            if 'Missed' in tipo: continue
                            # FIX OWN GOAL LIVE
                            es_local_raw_live = (team_ev == hn_c)
                            is_home_live = es_local_raw_live
                            if is_home_live: hg_live+=1; cnt_match+=1
                            else: ag_live+=1; cnt_match+=1
                        # LOGICA HT
                        if MIN_LIVE_FIX2 <= 45:
                            # solo 1ª parte
                            if cnt_match==0:
                                hg_live = hthg if hthg+htag>0 else 0
                                ag_live = htag if hthg+htag>0 else 0
                        else:
                            # >45
                            if sh_up_to == 0:
                                hg_live = hthg; ag_live = htag
                            elif sh_up_to == sh_total and sh_total>0:
                                hg_live = hg_ft; ag_live = ag_ft
                            else:
                                # si hay goles parciales 2ª parte pero no tenemos match, usa HT + lo contado
                                if cnt_match==0 and sh_up_to>0:
                                    # no podemos saber equipo, fallback a FT si ya paso todo
                                    hg_live = hg_ft if sh_up_to==sh_total else hthg
                                    ag_live = ag_ft if sh_up_to==sh_total else htag
                        if norm_eq_c == hn_c:
                            r_ = "GANA" if hg_live > ag_live else "EMPATE" if hg_live == ag_live else "PIERDE"
                        elif norm_eq_c == an_c:
                            r_ = "GANA" if ag_live > hg_live else "EMPATE" if ag_live == hg_live else "PIERDE"
                        else:
                            return False
                        if res_live_tipo_fix2 == "EMPATE": return r_ == "EMPATE"
                        if res_live_tipo_fix2 == "GANA": return r_ == "GANA"
                        if res_live_tipo_fix2 == "PIERDE": return r_ == "PIERDE"
                        if res_live_tipo_fix2 == "EMPATEGANA": return r_ in ("EMPATE","GANA")
                        if res_live_tipo_fix2 == "EMPATEPIERDE": return r_ in ("EMPATE","PIERDE")
                        if res_live_tipo_fix2 == "GANAPIERDE": return r_ in ("GANA","PIERDE")
                        return True
                    df_team_fix2 = df_team_fix2[df_team_fix2.apply(_cumple_live_fix2, axis=1)]

                if df_team_fix2.empty:
                    # FIX BAYERN MÜNCHEN / ARSENAL - si parquet no trae equipo, usa base_partidos.csv
                    try:
                        import pathlib as _p
                        _pp = _p.Path(__file__).parent.resolve() / "base_partidos.parquet"
                        _gp = _p.Path(__file__).parent.resolve() / "base_goles.parquet"
                        if _pp.exists():
                            _df_csv = pd.read_parquet(_pp)
                            _df_csv['Date'] = pd.to_datetime(_df_csv['Date'], dayfirst=True, errors='coerce')
##
                            _up = nombre_eq_fix2.upper().strip()
                            _df_try = _df_csv[(_df_csv['HomeTeam'].astype(str).str.upper().str.strip() == _up) | (_df_csv['AwayTeam'].astype(str).str.upper().str.strip() == _up)]
                            if not _df_try.empty:
                                _df_try = _df_try.copy()
                                _df_try['Jornada'] = _df_try.get('jornada_num','').astype(str).str.extract(r'(\d+)').astype(float).fillna(0).astype(int)
                                for _cj, _cn in [('jornada_home', 'JornadaHome'), ('jornada_away', 'JornadaAway')]:
                                    _df_try[_cn] = _df_try[_cj].astype(str).str.extract(r'(\d+)').astype(float).fillna(0).astype(int) if _cj in _df_try.columns else _df_try['Jornada']
                                _df_try['fixture_id'] = _df_try.get('fixture_id', _df_try.index)
                                df_team_fix2 = _df_try
                                df_team_base_total_fix2 = _df_try.copy()
                                df_team_base_pred_fix2 = _df_try.copy()
                                # carga eventos de base_goles.csv para que filtre 25-45
                                if _gp.exists():
                                    try:
                                        _df_g = pd.read_csv(_gp, on_bad_lines='skip')
                                        _df_g['fid_str'] = _df_g['fixture_id'].astype(str).str.split('.').str[0]
                                        _df_g['m'] = pd.to_numeric(_df_g.get('minuto', 0), errors='coerce').fillna(0).astype(int)
                                        for fid, sub in _df_g.groupby('fid_str'):
                                            if fid not in eventos_fix2:
                                                eventos_fix2[fid] = [{'m': int(r.get('m', 0)), 'team': normaliza(r.get('equipo','')), 'tipo': str(r.get('tipo','')), 'goleador': str(r.get('goleador','')), 'asistente': str(r.get('asistente',''))} for _, r in sub.iterrows()]
                                    except:
                                        pass
                            else:
                                st.caption(f"{nombre_eq_fix2} - sin historial en base actual FIX2")
                                continue
                        else:
                            st.caption(f"{nombre_eq_fix2} - sin historial en base actual FIX2")
                            continue
                    except:
                        st.caption(f"{nombre_eq_fix2} - sin historial en base actual FIX2")
                        continue

                total_fix2 = len(df_team_base_total_fix2) if 'df_team_base_total_fix2' in locals() else len(df_team_fix2)
                # filt con MIN incluido
                if MIN_DESDE_PRED_FIX2 is not None or MIN_HASTA_PRED_FIX2 is not None:
                    def _tiene_min_eq(rr):
                        fid = str(rr.get('fixture_id','')).split('.')[0]
                        evs = eventos_fix2.get(fid, [])
                        if not evs:
                            # Sin goles cargados = sin gol en ese rango. No releer el CSV.
                            return False
                        for ev in evs:
                            if 'Missed' in ev.get('tipo',''): continue
                            mm = ev.get('m',-1)
                            if MIN_DESDE_PRED_FIX2 is not None and mm < MIN_DESDE_PRED_FIX2: continue
                            if MIN_HASTA_PRED_FIX2 is not None and mm > MIN_HASTA_PRED_FIX2: continue
                            return True
                        return False
                    df_filtrada_real_fix2 = df_team_fix2[df_team_fix2.apply(_tiene_min_eq, axis=1)] if not df_team_fix2.empty else df_team_fix2
                    filt_fix2 = len(df_filtrada_real_fix2)
                else:
                    df_filtrada_real_fix2 = df_team_fix2
                    filt_fix2 = len(df_team_fix2)

                # DESGLOSE LOCAL/VISITANTE FIX CON NORMALIZA - 100% = J_EQ
                try:
                    _mask_local_total = df_team_base_total_fix2['HomeTeam'].astype(str) == norm_eq_fix2
                    local_total = int(_mask_local_total.sum())
                    visitante_total = total_fix2 - local_total
                    _mask_local_filt = df_filtrada_real_fix2['HomeTeam'].astype(str) == norm_eq_fix2 if not df_filtrada_real_fix2.empty else _mask_local_total[:0]
                    local_filt = int(_mask_local_filt.sum())
                    visitante_filt = filt_fix2 - local_filt
                    desglose = f" [Local:{local_filt}/{local_total} Visitante:{visitante_filt}/{visitante_total}]"
                except:
                    desglose = ""

                cabecera_txt = f"{nombre_eq_fix2.upper()}{_pos_pts_fix2(nombre_eq_fix2)} {filt_fix2}/{total_fix2} FIX2{desglose}"
                partidos_pred_copy_fix2.append(cabecera_txt)
                _st_fix2 = STATS_EQUIPO_FIX2.get(nombre_eq_fix2.upper().strip(), {})
                _lado_et_fix2 = "Local" if len(_murales_pares_fix2) % 2 == 0 else "Visitante"
                _mural_html_fix2 = _mural_fix2(nombre_eq_fix2, _cruce_mercados_fix2(), _lado_et_fix2)
                _cab_html_fix2 = f"<div style='font-family:monospace;font-weight:900;background:#FFFFFF;color:#000;padding:2px 6px;margin:6px 0 2px 0;font-size:10px;border:1px solid #000'>{cabecera_txt}</div>"
                def _ventanas_detalle_fix2(eq, lado=None):
                    try:
                        _up = str(eq).upper().strip()
                        _df = df_fix2[(df_fix2['HomeNorm'] == _up) | (df_fix2['AwayNorm'] == _up)].copy()
                        _df = _df.sort_values('Date', ascending=False)
                        _partidos = []
                        for _, _rr in _df.iterrows():
                            _es_loc = str(_rr.get('HomeTeam','')).upper().strip() == _up
                            _fid = str(_rr.get('fixture_id','')).split('.')[0]
                            _pos_riv = _rr.get('AwayClasPos') if _es_loc else _rr.get('HomeClasPos')
                            _pos_propia = _rr.get('HomeClasPos') if _es_loc else _rr.get('AwayClasPos')
                            try:
                                _pr = int(float(_pos_riv)); _pp = int(float(_pos_propia))
                                _flecha = "<span style='color:#fff;font-weight:900'>↑</span>" if _pr < _pp else "<span style='color:#fff;font-weight:900'>↓</span>" if _pr > _pp else ""
                                _pos_riv = f"{_pr}º{_flecha}"
                            except: _pos_riv = "?º"
                            _j = str(int(_rr.get('JornadaHome' if _es_loc else 'JornadaAway', 0) or 0))
                            _goles = [(int(_ev.get('m',0)), str(_ev.get('team','')).upper().strip() == _up)
                                      for _ev in eventos_fix2.get(_fid, []) if 'Missed' not in str(_ev.get('tipo',''))]
                            _partidos.append((_es_loc, _j, _pos_riv, _goles))
                        _partidos.sort(key=lambda _p: int(_p[1]) if str(_p[1]).isdigit() else 0, reverse=True)
                        _html = [f"<div style='background:#0A2342;color:#fff;font-weight:900;text-align:center;padding:2px;margin:6px 0 3px 0;border-radius:4px'>━━ VENTANAS DETALLE {_up}{_pos_pts_fix2(eq)} ━━</div>"]
                        for _ini, _fin, _lab, _col in [(1,15,"01-15","#00BFFF"),(16,30,"16-30","#00c800"),(31,45,"31-45+","#ffcc00"),(46,60,"46-60","#ff8c00"),(61,75,"61-75","#ff2a2a"),(76,999,"76-90+","#A020F0")]:
                            _f = sum(1 for _,_,_,_g in _partidos for _m,_mio in _g if _ini <= _m <= _fin and _mio)
                            _c = sum(1 for _,_,_,_g in _partidos for _m,_mio in _g if _ini <= _m <= _fin and not _mio)
                            _html.append(f"<div style='border-left:4px solid {_col};padding:2px 0 2px 5px;margin:4px 0;line-height:1.35'><span style='background:{_col};color:#000;font-weight:900;padding:0 5px;border-radius:3px'>{_lab}</span> <span style='color:#00c800;font-weight:900'>F:{_f}</span> <span style='color:#ff2a2a;font-weight:900'>C:{_c}</span>")
                            for _es_loc, _tit in [(True,"Local"),(False,"Visitante")]:
                                _lineas = []
                                _hay_favor = False
                                _hay_contra = False
                                for _loc,_j,_pos,_g in _partidos:
                                    if _loc != _es_loc: continue
                                    _mins = []
                                    for _m,_mio in _g:
                                        if _ini <= _m <= _fin:
                                            if _mio: _hay_favor = True
                                            else: _hay_contra = True
                                            _col_m = "#00c800" if _mio else "#ff2a2a"
                                            _mins.append(f"<span style='color:{_col_m};font-weight:900'>{_m}'</span>")
                                    if _mins:
                                        _lineas.append(f"&nbsp;&nbsp;J{_j} vs {_pos}: " + " ".join(_mins))
                                if _lineas:
                                    _subrayado = "display:block;border:3px solid #FFFFFF;border-radius:6px;padding:3px 5px;margin:4px 0;" if lado == _tit else "display:block;padding:3px 5px;margin:4px 0;"
                                    _flechas = ""
                                    if lado == _tit and (_hay_favor or _hay_contra):
                                        _flechas = " ⚠️"
                                        if _hay_favor: _flechas += " <span style='color:#00c800;font-weight:900;font-size:13px'>←</span>"
                                        if _hay_contra: _flechas += " <span style='color:#ff2a2a;font-weight:900;font-size:13px'>←</span>"
                                    _html.append(f"<br><span style='{_subrayado}'><b>{_tit}:{_flechas}</b><br>" + "<br>".join(_lineas) + "</span>")
                            _html.append("</div>")
                        return ("<div style='font-family:monospace;font-size:10px;color:#e8e8e8;background:#000;border:1px solid #333;border-radius:6px;padding:5px 6px;margin:0 0 4px 0;line-height:1.4;overflow:hidden;word-break:break-word'>" + "".join(_html) + "</div>")
                    except:
                        return ""
                _murales_pares_fix2.append(_cab_html_fix2 + (_mural_html_fix2 or "") + _ventanas_detalle_fix2(nombre_eq_fix2, _lado_et_fix2) + _etiquetas_html_fix2(nombre_eq_fix2, _lado_et_fix2))
                if st.session_state.get("_mural_viejo_fix2", False):
                    _tg_fix2 = int(_st_fix2.get('Local_Gana', 0) or 0) + int(_st_fix2.get('Visitante_Gana', 0) or 0)
                    _te_fix2 = int(_st_fix2.get('Local_Empata', 0) or 0) + int(_st_fix2.get('Visitante_Empata', 0) or 0)
                    _tp_fix2 = int(_st_fix2.get('Local_Pierde', 0) or 0) + int(_st_fix2.get('Visitante_Pierde', 0) or 0)
                    _tt_fix2 = int(_st_fix2.get('Local_Total', 0) or 0) + int(_st_fix2.get('Visitante_Total', 0) or 0)
                    def _em_fix2(*_ks):
                        try:
                            return "🔥 " if max([float(_st_fix2.get(_k, 0) or 0) for _k in _ks]) > 50 else ""
                        except:
                            return ""
                    _e1 = _em_fix2('BTTS_SI_Total_%', 'BTTS_SI_Local_%', 'BTTS_SI_Visitante_%')
                    _e2 = _em_fix2('BTTS_SI_Gana_Total_%', 'BTTS_SI_Empata_Total_%', 'BTTS_SI_Pierde_Total_%', 'BTTS_SI_Gana_Local_%', 'BTTS_SI_Empata_Local_%', 'BTTS_SI_Pierde_Local_%', 'BTTS_SI_Gana_Visitante_%', 'BTTS_SI_Empata_Visitante_%', 'BTTS_SI_Pierde_Visitante_%')
                    _e3 = _em_fix2('HT_Over05_Total_%', 'HT_Over05_Local_%', 'HT_Over05_Visitante_%')
                    _e4 = _em_fix2('Over15_Total_%', 'Over15_Local_%', 'Over15_Visitante_%')
                    _e5 = _em_fix2('Over25_Total_%', 'Over25_Local_%', 'Over25_Visitante_%')
                    _e5b = _em_fix2('Over25_BTTS_Total_%', 'Over25_BTTS_Local_%', 'Over25_BTTS_Visitante_%')
                    _e5c = _em_fix2('HT05_Over25_Total_%', 'HT05_Over25_Local_%', 'HT05_Over25_Visitante_%')
                    _e6 = _em_fix2('Over35_Total_%', 'Over35_Local_%', 'Over35_Visitante_%')
                    _e7 = _em_fix2('Over15_2P_Total_%', 'Over15_2P_Local_%', 'Over15_2P_Visitante_%')
                    _e8 = _em_fix2('HT00_Over15_2P_Total_%', 'HT00_Over15_2P_Local_%', 'HT00_Over15_2P_Visitante_%')
                    _e9 = _em_fix2('G80_Gana_Total_ConGolFavor_%', 'G80_Gana_Local_ConGolFavor_%', 'G80_Gana_Visitante_ConGolFavor_%')
                    _e10 = _em_fix2('G80_Empata_Total_ConGolFavor_%', 'G80_Empata_Local_ConGolFavor_%', 'G80_Empata_Visitante_ConGolFavor_%')
                    _e11 = _em_fix2('G80_Pierde_Total_ConGolFavor_%', 'G80_Pierde_Local_ConGolFavor_%', 'G80_Pierde_Visitante_ConGolFavor_%')
                    def _ord_fix2(_h):
                        import re as _re_ord
                        _h = _re_ord.sub(r'(^|<br>|>)([^<]{2,45}?): Total ', r'\1<b>\2:</b><br>&nbsp;&nbsp;Total ', _h)
                        _h = _h.replace(' | Local ', ' |<br>&nbsp;&nbsp;Local ').replace(' | Visitante ', ' |<br>&nbsp;&nbsp;Visitante ')
                        _h = _h.replace('BTTS SI G/E/P: Totales:', '<b>BTTS SI G/E/P:</b><br>&nbsp;&nbsp;Totales:')
                        _h = _h.replace('<br>Local G ', '<br>&nbsp;&nbsp;Local G ').replace('<br>Visitante G ', '<br>&nbsp;&nbsp;Visitante G ')
                        _h = _h.replace('<br>Total G/E/P: ', '<br><b>G/E/P:</b><br>&nbsp;&nbsp;Total ')
                        return _h
                    st.markdown(_ord_fix2(f"<div style='font-family:monospace;font-size:10px;color:#e8e8e8;background:#000;border:1px solid #333;border-radius:6px;padding:5px 6px;margin:0 0 4px 0;line-height:1.4'>{_e1}BTTS SI: Total {_st_fix2.get('BTTS_SI_Total','-')} ({_st_fix2.get('BTTS_SI_Total_%','-')}%) | Local {_st_fix2.get('BTTS_SI_Local','-')} ({_st_fix2.get('BTTS_SI_Local_%','-')}%) | Visitante {_st_fix2.get('BTTS_SI_Visitante','-')} ({_st_fix2.get('BTTS_SI_Visitante_%','-')}%)<br>{_e2}BTTS SI G/E/P: Totales: G {_st_fix2.get('BTTS_SI_Gana_Total','-')} ({_st_fix2.get('BTTS_SI_Gana_Total_%','-')}%) / E {_st_fix2.get('BTTS_SI_Empata_Total','-')} ({_st_fix2.get('BTTS_SI_Empata_Total_%','-')}%) / P {_st_fix2.get('BTTS_SI_Pierde_Total','-')} ({_st_fix2.get('BTTS_SI_Pierde_Total_%','-')}%)<br>Local G {_st_fix2.get('BTTS_SI_Gana_Local','-')} ({_st_fix2.get('BTTS_SI_Gana_Local_%','-')}%) / E {_st_fix2.get('BTTS_SI_Empata_Local','-')} ({_st_fix2.get('BTTS_SI_Empata_Local_%','-')}%) / P {_st_fix2.get('BTTS_SI_Pierde_Local','-')} ({_st_fix2.get('BTTS_SI_Pierde_Local_%','-')}%)<br>Visitante G {_st_fix2.get('BTTS_SI_Gana_Visitante','-')} ({_st_fix2.get('BTTS_SI_Gana_Visitante_%','-')}%) / E {_st_fix2.get('BTTS_SI_Empata_Visitante','-')} ({_st_fix2.get('BTTS_SI_Empata_Visitante_%','-')}%) / P {_st_fix2.get('BTTS_SI_Pierde_Visitante','-')} ({_st_fix2.get('BTTS_SI_Pierde_Visitante_%','-')}%)<br>{_e3}HT 0,5: Total {_st_fix2.get('HT_Over05_Total','-')} ({_st_fix2.get('HT_Over05_Total_%','-')}%) | Local {_st_fix2.get('HT_Over05_Local','-')} ({_st_fix2.get('HT_Over05_Local_%','-')}%) | Visitante {_st_fix2.get('HT_Over05_Visitante','-')} ({_st_fix2.get('HT_Over05_Visitante_%','-')}%)<br>{_e4}Over 1,5: Total {_st_fix2.get('Over15_Total','-')} ({_st_fix2.get('Over15_Total_%','-')}%) | Local {_st_fix2.get('Over15_Local','-')} ({_st_fix2.get('Over15_Local_%','-')}%) | Visitante {_st_fix2.get('Over15_Visitante','-')} ({_st_fix2.get('Over15_Visitante_%','-')}%)<br>{_e5}Over 2,5: Total {_st_fix2.get('Over25_Total','-')} ({_st_fix2.get('Over25_Total_%','-')}%) | Local {_st_fix2.get('Over25_Local','-')} ({_st_fix2.get('Over25_Local_%','-')}%) | Visitante {_st_fix2.get('Over25_Visitante','-')} ({_st_fix2.get('Over25_Visitante_%','-')}%)<br>{_e5b}Over 2,5 + BTTS SI: Total {_st_fix2.get('Over25_BTTS_Total','-')} ({_st_fix2.get('Over25_BTTS_Total_%','-')}%) | Local {_st_fix2.get('Over25_BTTS_Local','-')} ({_st_fix2.get('Over25_BTTS_Local_%','-')}%) | Visitante {_st_fix2.get('Over25_BTTS_Visitante','-')} ({_st_fix2.get('Over25_BTTS_Visitante_%','-')}%)<br>{_e5c}HT 0,5 + Over 2,5: Total {_st_fix2.get('HT05_Over25_Total','-')} ({_st_fix2.get('HT05_Over25_Total_%','-')}%) | Local {_st_fix2.get('HT05_Over25_Local','-')} ({_st_fix2.get('HT05_Over25_Local_%','-')}%) | Visitante {_st_fix2.get('HT05_Over25_Visitante','-')} ({_st_fix2.get('HT05_Over25_Visitante_%','-')}%)<br>{_e6}Over 3,5: Total {_st_fix2.get('Over35_Total','-')} ({_st_fix2.get('Over35_Total_%','-')}%) | Local {_st_fix2.get('Over35_Local','-')} ({_st_fix2.get('Over35_Local_%','-')}%) | Visitante {_st_fix2.get('Over35_Visitante','-')} ({_st_fix2.get('Over35_Visitante_%','-')}%)<br>{_e7}Goles 2ª parte 2+: Total {_st_fix2.get('Over15_2P_Total','-')} ({_st_fix2.get('Over15_2P_Total_%','-')}%) | Local {_st_fix2.get('Over15_2P_Local','-')} ({_st_fix2.get('Over15_2P_Local_%','-')}%) | Visitante {_st_fix2.get('Over15_2P_Visitante','-')} ({_st_fix2.get('Over15_2P_Visitante_%','-')}%)<br>{_e8}HT 0-0 -> Over 1,5 2ª: Total {_st_fix2.get('HT00_Over15_2P_Total','-')} ({_st_fix2.get('HT00_Over15_2P_Total_%','-')}%) | Local {_st_fix2.get('HT00_Over15_2P_Local','-')} ({_st_fix2.get('HT00_Over15_2P_Local_%','-')}%) | Visitante {_st_fix2.get('HT00_Over15_2P_Visitante','-')} ({_st_fix2.get('HT00_Over15_2P_Visitante_%','-')}%)<br>{_e9}Goles 80+ GANANDO: Total {_st_fix2.get('G80_Gana_Total_ConGolFavor','-')}/{_st_fix2.get('G80_Gana_Total_Partidos','-')} ({_st_fix2.get('G80_Gana_Total_ConGolFavor_%','-')}%) GF {_st_fix2.get('G80_Gana_Total_GF','-')} GC {_st_fix2.get('G80_Gana_Total_GC','-')} | Local {_st_fix2.get('G80_Gana_Local_ConGolFavor','-')}/{_st_fix2.get('G80_Gana_Local_Partidos','-')} ({_st_fix2.get('G80_Gana_Local_ConGolFavor_%','-')}%) | Visitante {_st_fix2.get('G80_Gana_Visitante_ConGolFavor','-')}/{_st_fix2.get('G80_Gana_Visitante_Partidos','-')} ({_st_fix2.get('G80_Gana_Visitante_ConGolFavor_%','-')}%)<br>{_e10}Goles 80+ EMPATANDO: Total {_st_fix2.get('G80_Empata_Total_ConGolFavor','-')}/{_st_fix2.get('G80_Empata_Total_Partidos','-')} ({_st_fix2.get('G80_Empata_Total_ConGolFavor_%','-')}%) GF {_st_fix2.get('G80_Empata_Total_GF','-')} GC {_st_fix2.get('G80_Empata_Total_GC','-')} | Local {_st_fix2.get('G80_Empata_Local_ConGolFavor','-')}/{_st_fix2.get('G80_Empata_Local_Partidos','-')} ({_st_fix2.get('G80_Empata_Local_ConGolFavor_%','-')}%) | Visitante {_st_fix2.get('G80_Empata_Visitante_ConGolFavor','-')}/{_st_fix2.get('G80_Empata_Visitante_Partidos','-')} ({_st_fix2.get('G80_Empata_Visitante_ConGolFavor_%','-')}%)<br>{_e11}Goles 80+ PERDIENDO: Total {_st_fix2.get('G80_Pierde_Total_ConGolFavor','-')}/{_st_fix2.get('G80_Pierde_Total_Partidos','-')} ({_st_fix2.get('G80_Pierde_Total_ConGolFavor_%','-')}%) GF {_st_fix2.get('G80_Pierde_Total_GF','-')} GC {_st_fix2.get('G80_Pierde_Total_GC','-')} | Local {_st_fix2.get('G80_Pierde_Local_ConGolFavor','-')}/{_st_fix2.get('G80_Pierde_Local_Partidos','-')} ({_st_fix2.get('G80_Pierde_Local_ConGolFavor_%','-')}%) | Visitante {_st_fix2.get('G80_Pierde_Visitante_ConGolFavor','-')}/{_st_fix2.get('G80_Pierde_Visitante_Partidos','-')} ({_st_fix2.get('G80_Pierde_Visitante_ConGolFavor_%','-')}%)<br>Total G/E/P: {_tg_fix2}/{_te_fix2}/{_tp_fix2} ({_tt_fix2}) | Local G/E/P: {_st_fix2.get('Local_Gana','-')}/{_st_fix2.get('Local_Empata','-')}/{_st_fix2.get('Local_Pierde','-')} ({_st_fix2.get('Local_Total','-')}) | Visitante G/E/P: {_st_fix2.get('Visitante_Gana','-')}/{_st_fix2.get('Visitante_Empata','-')}/{_st_fix2.get('Visitante_Pierde','-')} ({_st_fix2.get('Visitante_Total','-')})</div>"), unsafe_allow_html=True)
                partidos_pred_copy_fix2.append(cabecera_txt)
                # --- GENERA RESUMEN L/V CON JORNADAS + RESULTADO FILTRADO CORREGIDO: 1P MUESTRA HT ---
                try:
                    def _es_filtro_1p():
                        try:
                            # Overs 1P
                            for o in (overs_sel_fix2 if 'overs_sel_fix2' in locals() else []):
                                if "1P" in str(o):
                                    return True
                            # Resultado 1ªP 0-0_1ªP etc
                            for r in (resultados_pred_sel_fix2 if 'resultados_pred_sel_fix2' in locals() else []):
                                if "_1ªP" in str(r):
                                    return True
                            # MIN DESDE/HASTA <=45
                            if MIN_DESDE_PRED_FIX2 is not None and MIN_DESDE_PRED_FIX2 <= 45:
                                return True
                            if MIN_HASTA_PRED_FIX2 is not None and MIN_HASTA_PRED_FIX2 <= 45:
                                return True
                            # Si Tipo Resultado 1P != TODOS, es filtro de 1P
                            if 'res_1p_tipo_fix2' in locals() and res_1p_tipo_fix2 != "TODOS":
                                return True
                        except:
                            pass
                        return False

                    def _es_filtro_2p():
                        try:
                            for o in (overs_sel_fix2 if 'overs_sel_fix2' in locals() else []):
                                if "2P" in str(o):
                                    return True
                            for r in (resultados_pred_sel_fix2 if 'resultados_pred_sel_fix2' in locals() else []):
                                if "_2ªP" in str(r):
                                    return True
                            if MIN_DESDE_PRED_FIX2 is not None and MIN_DESDE_PRED_FIX2 > 45:
                                return True
                        except:
                            pass
                        return False

                    es_filtro_1p_activo = _es_filtro_1p()
                    es_filtro_2p_activo = _es_filtro_2p() and not es_filtro_1p_activo

                    lista_loc_detalle = []
                    lista_vis_detalle = []

                    for _, rr in df_filtrada_real_fix2.iterrows():
                        try:
                            jn = int(rr.get('Jornada', 0))
                        except:
                            continue
                        es_loc = str(rr.get('HomeTeam','')).upper().strip() == eq_up_fix2
                        try:
                            hg = int(float(rr.get('FTHG',0) or 0)); ag = int(float(rr.get('FTAG',0) or 0))
                            hthg = int(float(rr.get('HTHG',0) or 0)); htag = int(float(rr.get('HTAG',0) or 0))
                        except:
                            hg=0; ag=0; hthg=0; htag=0

                        # LOGICA CORREGIDA: 1P>0.5=HT real, 2P>0.5=2P real
                        _is_1p = any("1P" in str(o) for o in (overs_sel_fix2 if 'overs_sel_fix2' in locals() else [])) or any("_1ªP" in str(r) for r in (resultados_pred_sel_fix2 if 'resultados_pred_sel_fix2' in locals() else []))
                        _is_2p = any("2P" in str(o) for o in (overs_sel_fix2 if 'overs_sel_fix2' in locals() else [])) or any("_2ªP" in str(r) for r in (resultados_pred_sel_fix2 if 'resultados_pred_sel_fix2' in locals() else []))
                        if _is_1p:
                            g_home = hthg
                            g_away = htag
                        elif _is_2p:
                            g_home = hg - hthg
                            g_away = ag - htag
                            if g_home < 0: g_home = 0
                            if g_away < 0: g_away = 0
                        else:
                            g_home = hg
                            g_away = ag

                        if es_loc:
                            g_fav = g_home
                            g_riv = g_away
                        else:
                            g_fav = g_away
                            g_riv = g_home

                        # Colores: fav VERDE #00c800, rival ROJO #ff2a2a, 0 negro
                        c_fav = "#00c800" if g_fav>0 else "#000000"
                        c_riv = "#ff2a2a" if g_riv>0 else "#000000"
                        fav_txt = f"<span style='color:{c_fav};font-weight:900'>{g_fav}</span>"
                        riv_txt = f"<span style='color:{c_riv};font-weight:900'>{g_riv}</span>"

                        if es_loc:
                            detalle = f"J{jn}({fav_txt}-{riv_txt})"
                            lista_loc_detalle.append((jn, detalle))
                        else:
                            detalle = f"J{jn}({riv_txt}-{fav_txt})"
                            lista_vis_detalle.append((jn, detalle))

                    # --- RESUMEN 3 LINEAS + RESULTADO + MINUTOS VERDE/ROJO + HUECOS _ ---
                    lista_loc_plain = []
                    lista_vis_plain = []
                    # dict filtrados por jornada para lookup rapido - USA J_EQ
                    filt_por_j = {}
                    for _, rr in df_filtrada_real_fix2.iterrows():
                        try:
                            jn = int(rr.get('J_EQ', rr.get('Jornada',0)))
                            hg = int(float(rr.get('FTHG',0) or 0))
                            ag = int(float(rr.get('FTAG',0) or 0))
                            es_loc = str(rr.get('HomeTeam','')).upper().strip() == eq_up_fix2
                            if not st.session_state.get("ver_reves_fix2", False) and es_loc != (len(lista_resumen_fix2) % 2 == 0):
                                continue
                            fid_r = str(rr.get('fixture_id','')).split('.')[0]
                            # --- rival + clasificacion FUZZY ---
                            opp_team = str(rr.get('AwayTeam','')).strip() if es_loc else str(rr.get('HomeTeam','')).strip()
##
                            try:
                                _hr_res = int(float(rr.get('HR', 0) or 0))
                            except:
                                _hr_res = 0
                            try:
                                _ar_res = int(float(rr.get('AR', 0) or 0))
                            except:
                                _ar_res = 0
                            if es_loc:
                                _roja_self_n = _hr_res
                                _roja_opp_n = _ar_res
                            else:
                                _roja_self_n = _ar_res
                                _roja_opp_n = _hr_res
                            _roja_self = f"<span style='color:#ff0000;font-weight:900'> ({_roja_self_n})</span>" if _roja_self_n > 0 else ""
                            _roja_opp = f"<span style='color:#ff0000;font-weight:900'> ({_roja_opp_n})</span>" if _roja_opp_n > 0 else ""
                            self_team = nombre_eq_fix2.strip() + _roja_self
                            opp_team = opp_team + _roja_opp
                            self_norm = norm_eq_fix2
                            try:
                                # CLAS desde parquet
                                def _cn(v):
                                    try:
                                        if pd.isna(v): return None
                                        return int(float(v))
                                    except: return None
                                if es_loc:
                                    _ps = _cn(rr.get('HomeClasPos')); _pts_s = _cn(rr.get('HomeClasPts'))
                                    _po = _cn(rr.get('AwayClasPos')); _pts_o = _cn(rr.get('AwayClasPts'))
                                else:
                                    _ps = _cn(rr.get('AwayClasPos')); _pts_s = _cn(rr.get('AwayClasPts'))
                                    _po = _cn(rr.get('HomeClasPos')); _pts_o = _cn(rr.get('HomeClasPts'))
                                r_self = {'Pos': _ps, 'Pts': _pts_s} if _ps is not None else None
                                r_opp = {'Pos': _po, 'Pts': _pts_o} if _po is not None else None
                                # POS AL LADO DEL NOMBRE: 13ºTEAM
                                def _pos_celeste(rec):
                                    return f"<span style='color:#00BFFF;font-size:12px;font-weight:900'>{int(rec.get('Pos',0))}º</span>" if rec is not None else ""
                                pos_self_html = _pos_celeste(r_self)
                                pos_opp_html = _pos_celeste(r_opp)
                                pts_self_html = ""
                                pts_opp_html = ""
                                if r_opp is not None:
                                    if es_loc:
                                        rival_txt = f" <span style='font-size:9px;font-weight:400'>{pos_self_html}<span style='color:#fff;font-weight:900'>{self_team}</span>{pts_self_html} <span style='color:#888'>vs</span> {pos_opp_html}<span style='color:#888'>{opp_team}</span>{pts_opp_html}</span>"
                                    else:
                                        rival_txt = f" <span style='font-size:9px;font-weight:400'>{pos_opp_html}<span style='color:#888'>{opp_team}</span>{pts_opp_html} <span style='color:#888'>vs</span> {pos_self_html}<span style='color:#fff;font-weight:900'>{self_team}</span>{pts_self_html}</span>"
                                else:
                                    if es_loc:
                                        rival_txt = f" <span style='font-size:9px;font-weight:400'>{pos_self_html}<span style='color:#fff;font-weight:900'>{self_team}</span> <span style='color:#888'>vs {opp_team}</span></span>"
                                    else:
                                        rival_txt = f" <span style='font-size:9px;font-weight:400'><span style='color:#888'>{opp_team} vs </span>{pos_self_html}<span style='color:#fff;font-weight:900'>{self_team}</span></span>"
                            except:
                                rival_txt = f" <span style='font-size:9px;font-weight:400'><span style='color:#888'>{opp_team} vs </span><span style='color:#fff;font-weight:900'>{self_team}</span></span>" if not es_loc else f" <span style='font-size:9px;font-weight:400'><span style='color:#fff;font-weight:900'>{self_team}</span><span style='color:#888'> vs {opp_team}</span></span>"

                            if es_loc:
                                _ch = "#00c800" if hg>0 else "#888"
                                _ca = "#FF6B6B" if ag>0 else "#888"
                                res_txt = f"[<span style='color:{_ch};font-weight:900'>{hg}</span>-<span style='color:{_ca};font-weight:900'>{ag}</span>]"
                                letra = "G" if hg>ag else "E" if hg==ag else "P"
                            else:
                                _ch = "#FF6B6B" if hg>0 else "#888"
                                _ca = "#00c800" if ag>0 else "#888"
                                res_txt = f"[<span style='color:{_ch};font-weight:900'>{hg}</span>-<span style='color:{_ca};font-weight:900'>{ag}</span>]"
                                letra = "G" if ag>hg else "E" if ag==hg else "P"
                            _flecha_00 = "<span style='color:#fff;font-weight:900'>-&gt; </span>" if hg==0 and ag==0 else ""
                            if letra == "G":
                                badge = "<span style='background:#00c800;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>G</span>"
                            elif letra == "E":
                                badge = "<span style='background:#ffcc00;color:#000;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>E</span>"
                            else:
                                badge = "<span style='background:#ff2a2a;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>P</span>"
                            badge = _flecha_00 + badge
                                    # --- FILTRO GOLES PARTE PARA RESUMEN + HT REAL FIX ---
                            goles_parte_f = st.session_state.get("goles_parte_fix2", "Todo")
                            mins_1p = []
                            mins_2p = []
                            hthg_calc = 0
                            htag_calc = 0
                            for ev in eventos_fix2.get(fid_r, []):
                                if 'Missed' in ev.get('tipo',''): continue
                                mm = ev.get('m',-1)
                                # para HT calc cuenta todo <=45 sin filtro MIN
                                if mm <= 45:
                                    try:
                                        t = str(ev.get('team',''))
                                        hn_tmp = str(rr.get('HomeTeam',''))
                                        if t == hn_tmp:
                                            hthg_calc += 1
                                        else:
                                            htag_calc += 1
                                    except:
                                        pass
                                _hay_franja = (MIN_DESDE_PRED_FIX2 is not None or MIN_HASTA_PRED_FIX2 is not None)
                                _en_rango = (not _hay_franja) or ((MIN_DESDE_PRED_FIX2 is None or mm >= MIN_DESDE_PRED_FIX2) and (MIN_HASTA_PRED_FIX2 is None or mm <= MIN_HASTA_PRED_FIX2))
                                _balon = " ⚽" if (_hay_franja and _en_rango) else ""
                                es_mio = (str(ev.get('team','')) == norm_eq_fix2)
                                col = "#00c800" if es_mio else "#FF6B6B"
                                _nom_txt = ""
                                if st.session_state.get("ver_goleadores_fix2","OFF") != "OFF":
                                    _gol_n = str(ev.get('goleador','') or '').strip()
                                    _ast_n = str(ev.get('asistente','') or '').strip()
                                    if _gol_n and _gol_n.lower() not in ["nan","none",""]:
                                        _nom_txt = f" <span style='color:#FFDCEB;font-weight:700'>{_gol_n}</span>" + (f" <span style='color:#FFDCEB;font-weight:700'>({_ast_n})</span>" if _ast_n and _ast_n.lower() not in ["nan","none",""] else "")
                                tag = f"<span style='color:{col};font-weight:900'>{mm}'{_balon}{_nom_txt}</span>"
                                if mm <= 45:
                                    mins_1p.append(tag)
                                else:
                                    mins_2p.append(tag)
                            # HT real - si parquet trae 0-0 lo recalcula de goles
                            try:
                                _hthg_parq = int(float(rr.get('HTHG',0) or 0))
                                _htag_parq = int(float(rr.get('HTAG',0) or 0))
                            except:
                                _hthg_parq = 0; _htag_parq = 0
                            if _hthg_parq == 0 and _htag_parq == 0 and (hthg_calc+htag_calc)>0:
                                _hthg_fix = hthg_calc
                                _htag_fix = htag_calc
                            else:
                                _hthg_fix = _hthg_parq
                                _htag_fix = _htag_parq
                            if es_loc:
                                _c1 = "#D0D0D0" if _hthg_fix>0 else "#888"
                                _c2 = "#888"
                                _ht_txt = f"<span style='color:#888'>[</span><span style='color:{_c1};font-weight:900'>{_hthg_fix}</span><span style='color:#888'>-</span><span style='color:{_c2};font-weight:900'>{_htag_fix}</span><span style='color:#888'>]</span>"
                            else:
                                _c1 = "#888"
                                _c2 = "#D0D0D0" if _htag_fix>0 else "#888"
                                _ht_txt = f"<span style='color:#888'>[</span><span style='color:{_c1};font-weight:900'>{_hthg_fix}</span><span style='color:#888'>-</span><span style='color:{_c2};font-weight:900'>{_htag_fix}</span><span style='color:#888'>]</span>"
                            # HT GRIS SIEMPRE VISIBLE + FINAL COLOREADO SIEMPRE
                            if goles_parte_f == "1ªParte":
                                mins_txt = " ".join(mins_1p) if mins_1p else ""
                            elif goles_parte_f == "2ªParte":
                                mins_txt = " ".join(mins_2p) if mins_2p else ""
                            else:
                                if mins_1p and mins_2p:
                                    mins_txt = " ".join(mins_1p) + " <span style='color:#888'>|</span> " + " ".join(mins_2p)
                                elif mins_1p:
                                    mins_txt = " ".join(mins_1p)
                                elif mins_2p:
                                    mins_txt = " ".join(mins_2p)
                                else:
                                    mins_txt = ""
                            # REMONTADA FIX2 - primer gol del partido, equipo ya es el que marca (tambien Own Goal)
                            _rem_txt = ""
                            _sel_n = norm_eq_fix2
                            _hn_n = str(rr.get('HomeTeam',''))
                            _an_n = str(rr.get('AwayTeam',''))
                            for _e0 in sorted(eventos_fix2.get(fid_r, []), key=lambda x: x.get('m',0)):
                                if 'Missed' in _e0.get('tipo',''): continue
                                _benef0 = str(_e0.get('team',''))
                                _enc0 = _an_n if _benef0 == _hn_n else _hn_n
                                _gf0, _ga0 = (hg, ag) if _sel_n == _hn_n else (ag, hg)
                                if _enc0 == _sel_n:
                                    if _gf0 > _ga0: _rem_txt = "<span style='background:#00c800;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>RE-GANA</span>"
                                    elif _gf0 == _ga0: _rem_txt = "<span style='background:#ffcc00;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>RE-EMPATA</span>"
                                elif _benef0 == _sel_n:
                                    if _gf0 == _ga0: _rem_txt = "<span style='background:#ffcc00;color:#000;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>LE REMONTAN-EMPATE</span>"
                                    elif _gf0 < _ga0: _rem_txt = "<span style='background:#ff0000;color:#000;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>LE REMONTAN-PIERDE</span>"
                                break
                            # res_txt ya es el FINAL coloreado, siempre se muestra
                            # G/E/P primero, mensaje de remontada despues del HT
                            _rem_line = (" " + _rem_txt) if _rem_txt else ""
                            _col_h_lin = "#fff" if es_loc else "#888"
                            _col_a_lin = "#888" if es_loc else "#fff"
                            _ph_lin = locals().get("pos_self_html", "")
                            _pa_lin = locals().get("pos_opp_html", "")
                            inner = f"<span style='font-size:11px;font-weight:900'>{res_txt} {_ht_txt}{_rem_line}</span><br><span style='font-size:11px'>{_ph_lin if es_loc else _pa_lin}<span style='color:{_col_h_lin};font-weight:900'>{self_team if es_loc else opp_team}</span></span><br><span style='font-size:11px'>{_pa_lin if es_loc else _ph_lin}<span style='color:{_col_a_lin};font-weight:900'>{opp_team if es_loc else self_team}</span></span><br><span style='display:inline-block;margin:2px 0 0 18px;font-size:11px;font-weight:900'>{mins_txt}</span>"
                            filt_por_j[jn] = (inner, es_loc, badge)
                            continue
                            
##########
                        except:
                            continue
                    # recorre TODAS las jornadas base para meter _ - FIX CON J_EQ
                    try:
                        jornadas_base = sorted(pd.to_numeric(df_team_base_total_fix2['J_EQ'], errors='coerce').dropna().unique().astype(int).tolist(), reverse=True)
                    except:
                        jornadas_base = sorted(filt_por_j.keys(), reverse=True)
                    _hay_filtro_fix2 = bool(resultados_pred_sel_fix2 or overs_sel_fix2 or ambos_marcan_fix2 != "-" or res_1p_tipo_fix2 != "TODOS" or res_ft_tipo_fix2 != "TODOS" or MIN_DESDE_PRED_FIX2 is not None or MIN_HASTA_PRED_FIX2 is not None or res_live_tipo_fix2 != "TODOS")
                    _borde_resumen_fix2 = "border:1px solid #00BFFF" if _hay_filtro_fix2 else "border-top:2px solid #888;border-left:none;border-right:none;border-bottom:none"
                    for jn in jornadas_base:
                        j_tag = f"<span style='color:#A020F0;font-weight:900'>J{jn}</span>"
                        if jn in filt_por_j:
                            try:
                                inner, es_loc, badge = filt_por_j[jn]
                            except:
                                inner, es_loc = filt_por_j[jn]
                                badge = ""
                            _borde_j = "border:none;box-shadow:none"
                            if es_loc:
                                lista_loc_plain.append(f"<div style='margin:7px 0;padding:2px 6px;line-height:1.15;background:#0E1E2E;{_borde_j};border-radius:6px'>{badge} {j_tag} {inner}</div>")
                            else:
                                lista_vis_plain.append(f"<div style='margin:7px 0;padding:2px 6px;line-height:1.15;background:#0E1E2E;{_borde_j};border-radius:6px'>{badge} {j_tag} {inner}</div>")
                        else:
                            try:
                                _r_hueco = df_team_base_total_fix2[df_team_base_total_fix2['J_EQ']==jn].iloc[0]
                                _es_loc_hueco = str(_r_hueco.get('HomeTeam','')) == norm_eq_fix2
                                _txt_hueco = f"<div style='margin:0;padding:1px 6px;line-height:1.1;background:#000;border:none;border-radius:6px;opacity:0.45'><span style='color:#888;font-weight:900;font-size:8px'>J{jn}</span> <span style='color:#888'>_</span></div>"
                                if _es_loc_hueco:
                                    lista_loc_plain.append(_txt_hueco)
                                else:
                                    lista_vis_plain.append(_txt_hueco)
                                continue
                            except:
                                pass
                            # HUECO - [E]J9([1-1][0-1]) + EQUIPO vs EQUIPO + PUNTOS - VERDE FILTRADO ROJO RIVAL 0 GRIS
                            try:
                                if 'J_EQ' in df_team_base_total_fix2.columns:
                                    _df_b = df_team_base_total_fix2[df_team_base_total_fix2['J_EQ']==jn]
                                    r_base = _df_b.iloc[0] if not _df_b.empty else df_team_base_total_fix2[df_team_base_total_fix2['Jornada']==jn].iloc[0]
                                else:
                                    r_base = df_team_base_total_fix2[df_team_base_total_fix2['Jornada']==jn].iloc[0]
                                es_loc_base = str(r_base.get('HomeTeam','')) == norm_eq_fix2
                                _h0 = str(r_base.get('HomeTeam','')).strip()
                                _a0 = str(r_base.get('AwayTeam','')).strip()
                                _j0_antes = int(jn) - 1
                                try:
                                    _hg = int(float(r_base.get('FTHG',0) or 0)); _ag = int(float(r_base.get('FTAG',0) or 0))
                                    _hthg = int(float(r_base.get('HTHG',0) or 0)); _htag = int(float(r_base.get('HTAG',0) or 0))
                                except:
                                    _hg=0; _ag=0; _hthg=0; _htag=0
                                if _hthg==0 and _htag==0:
                                    try:
                                        _fid_tmp = str(r_base.get('fixture_id','')).split('.')[0]
                                        _c1=0; _c2=0
                                        for _ev in eventos_fix2.get(_fid_tmp, []):
                                            if _ev.get('m',999) <=45 and 'Missed' not in _ev.get('tipo',''):
                                                _t = str(_ev.get('team',''))
                                                if _t == _h0:
                                                    _c1+=1
                                                else:
                                                    _c2+=1
                                        if _c1+_c2>0:
                                            _hthg=_c1; _htag=_c2
                                    except:
                                        pass
                                if es_loc_base:
                                    _letra = "G" if _hg>_ag else "E" if _hg==_ag else "P"
                                else:
                                    _letra = "G" if _ag>_hg else "E" if _ag==_hg else "P"
                                if _letra=="G":
                                    _badge = "<span style='background:#00c800;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>G</span>"
                                elif _letra=="E":
                                    _badge = "<span style='background:#ffcc00;color:#000;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>E</span>"
                                else:
                                    _badge = "<span style='background:#ff2a2a;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>P</span>"
                                # COLORES FT - verde filtrado / rojo rival / 0 gris | HT - blanco filtrado / gris rival
                                if es_loc_base:
                                    _hg_c = f"<span style='color:#00c800;font-weight:900'>{_hg}</span>" if _hg>0 else f"<span style='color:#888;font-weight:900'>{_hg}</span>"
                                    _ag_c = f"<span style='color:#ff2a2a;font-weight:900'>{_ag}</span>" if _ag>0 else f"<span style='color:#888;font-weight:900'>{_ag}</span>"
                                    _hthg_c = f"<span style='color:#FFFFFF;font-weight:900'>{_hthg}</span>" if _hthg>0 else f"<span style='color:#888;font-weight:900'>{_hthg}</span>"
                                    _htag_c = f"<span style='color:#888;font-weight:900'>{_htag}</span>"
                                else:
                                    _hg_c = f"<span style='color:#ff2a2a;font-weight:900'>{_hg}</span>" if _hg>0 else f"<span style='color:#888;font-weight:900'>{_hg}</span>"
                                    _ag_c = f"<span style='color:#00c800;font-weight:900'>{_ag}</span>" if _ag>0 else f"<span style='color:#888;font-weight:900'>{_ag}</span>"
                                    _hthg_c = f"<span style='color:#888;font-weight:900'>{_hthg}</span>"
                                    _htag_c = f"<span style='color:#FFFFFF;font-weight:900'>{_htag}</span>" if _htag>0 else f"<span style='color:#888;font-weight:900'>{_htag}</span>"
                                # CLAS desde parquet (r_base)
                                def _cn2(v):
                                    try:
                                        if pd.isna(v): return None
                                        return int(float(v))
                                    except: return None
                                _ph2 = _cn2(r_base.get('HomeClasPos')); _pth2 = _cn2(r_base.get('HomeClasPts'))
                                _pa2 = _cn2(r_base.get('AwayClasPos')); _pta2 = _cn2(r_base.get('AwayClasPts'))
                                rh = {'Pos': _ph2, 'Pts': _pth2} if _ph2 is not None else None
                                ra = {'Pos': _pa2, 'Pts': _pta2} if _pa2 is not None else None
                                try:
                                    _hr_hueco = int(float(r_base.get('HR', 0) or 0))
                                except:
                                    _hr_hueco = 0
                                try:
                                    _ar_hueco = int(float(r_base.get('AR', 0) or 0))
                                except:
                                    _ar_hueco = 0
                                _roja_h0 = f"<span style='color:#ff0000;font-weight:900'> ({_hr_hueco})</span>" if _hr_hueco > 0 else ""
                                _roja_a0 = f"<span style='color:#ff0000;font-weight:900'> ({_ar_hueco})</span>" if _ar_hueco > 0 else ""
                                if rh is not None and ra is not None:
                                    vs_txt = f" <span style='color:#888;font-size:7px;font-weight:400'>{_h0}{_roja_h0} {int(rh.get('Pos',0))}º vs {_a0}{_roja_a0} {int(ra.get('Pos',0))}º</span>"
                                else:
                                    vs_txt = f" <span style='color:#888;font-size:7px;font-weight:400'>{_h0}{_roja_h0} vs {_a0}{_roja_a0}</span>"
                                _txt = f"<div style='margin:0;padding:1px 6px;line-height:1.1;background:#000;border:none;border-radius:6px;opacity:0.45'>{_badge} <span style='color:#888;font-weight:900;font-size:8px'>J{jn}</span> <span style='font-size:7px'>[{_hg_c}-{_ag_c}] [{_hthg_c}-{_htag_c}]{vs_txt}</span></div>"
                            except:
                                es_loc_base = True
                                _txt = f"{j_tag}(<span style='color:#888;font-weight:900'>_</span>)"
                            if es_loc_base:
                                lista_loc_plain.append(_txt)
                            else:
                                lista_vis_plain.append(_txt)
                    j_loc_plain_txt = "".join(lista_loc_plain) if lista_loc_plain else "-"
                    j_vis_plain_txt = "".join(lista_vis_plain) if lista_vis_plain else "-"
                    try:
                        last_j_fix2 = int(pd.to_numeric(df_team_base_total_fix2['J_EQ'], errors='coerce').max())
                    except:
                        last_j_fix2 = 0
                    # --- CLASIFICACION PROPIA desde parquet ---
                    try:
                        _r0_self = df_team_base_total_fix2.iloc[0]
                        def _cn3(v):
                            try:
                                if pd.isna(v): return None
                                return int(float(v))
                            except: return None
                        if str(_r0_self.get('HomeTeam','')) == norm_eq_fix2:
                            _pos_self = _cn3(_r0_self.get('HomeClasPos'))
                        else:
                            _pos_self = _cn3(_r0_self.get('AwayClasPos'))
                        _clas_txt = f" <span style='color:#888;font-size:12px;font-weight:400'>{_pos_self}º</span>" if _pos_self is not None else ""
                    except:
                        _clas_txt = ""
                    _00_raw = str(_st_fix2.get('Jornadas_0-0','-')) if _st_fix2 else "-"
                    _00_txt = _00_raw.replace(" (L)", "casa").replace(" (V)", "fuera") if _00_raw not in ["-", "nan", ""] else "-"
                    _gg_t = int(_st_fix2.get('Local_Gana', 0) or 0) + int(_st_fix2.get('Visitante_Gana', 0) or 0)
                    _ge_t = int(_st_fix2.get('Local_Empata', 0) or 0) + int(_st_fix2.get('Visitante_Empata', 0) or 0)
                    _gp_t = int(_st_fix2.get('Local_Pierde', 0) or 0) + int(_st_fix2.get('Visitante_Pierde', 0) or 0)
                    _gg_l = int(_st_fix2.get('Local_Gana', 0) or 0)
                    _ge_l = int(_st_fix2.get('Local_Empata', 0) or 0)
                    _gp_l = int(_st_fix2.get('Local_Pierde', 0) or 0)
                    _gg_v = int(_st_fix2.get('Visitante_Gana', 0) or 0)
                    _ge_v = int(_st_fix2.get('Visitante_Empata', 0) or 0)
                    _gp_v = int(_st_fix2.get('Visitante_Pierde', 0) or 0)
                    _tt2 = int(_st_fix2.get('Local_Total', 0) or 0) + int(_st_fix2.get('Visitante_Total', 0) or 0)
                    _lt2 = int(_st_fix2.get('Local_Total', 0) or 0)
                    _vt2 = int(_st_fix2.get('Visitante_Total', 0) or 0)
                    _pg_gt = (_gg_t/_tt2*100 if _tt2 else 0); _pg_gl = (_gg_l/_lt2*100 if _lt2 else 0); _pg_gv = (_gg_v/_vt2*100 if _vt2 else 0)
                    _pg_et = (_ge_t/_tt2*100 if _tt2 else 0); _pg_el = (_ge_l/_lt2*100 if _lt2 else 0); _pg_ev = (_ge_v/_vt2*100 if _vt2 else 0)
                    _pg_pt = (_gp_t/_tt2*100 if _tt2 else 0); _pg_pl = (_gp_l/_lt2*100 if _lt2 else 0); _pg_pv = (_gp_v/_vt2*100 if _vt2 else 0)
                    _gep_txt = f"Local: G {_gg_l}/{_lt2} - {_pg_gl:.1f}% | E {_ge_l}/{_lt2} - {_pg_el:.1f}% | P {_gp_l}/{_lt2} - {_pg_pl:.1f}%<br>Visitante: G {_gg_v}/{_vt2} - {_pg_gv:.1f}% | E {_ge_v}/{_vt2} - {_pg_ev:.1f}% | P {_gp_v}/{_vt2} - {_pg_pv:.1f}%"
                    _par_es_local_fix2 = (len(lista_resumen_fix2) % 2 == 0)
                    _sec_loc_fix2 = f"🏠 Local:{local_filt}/{local_total} ({(local_filt/local_total*100 if local_total else 0):.1f}%)<br>{j_loc_plain_txt}"
                    _sec_vis_fix2 = f"✈ Visitante:{visitante_filt}/{visitante_total} ({(visitante_filt/visitante_total*100 if visitante_total else 0):.1f}%)<br>{j_vis_plain_txt}"
                    _seccion_cruce_fix2 = (_sec_loc_fix2 + "<br>" + _sec_vis_fix2) if st.session_state.get("ver_reves_fix2", False) else (_sec_loc_fix2 if _par_es_local_fix2 else _sec_vis_fix2)
                    linea_res = f"<span style='color:#fff;font-weight:900;background:#808080;padding:0 4px;border-radius:2px'>{nombre_eq_fix2.upper()}{_pos_pts_fix2(nombre_eq_fix2)}</span>: {filt_fix2}/{total_fix2} <span style='color:#A020F0;font-weight:900'>_Jornada {last_j_fix2}</span><br>0-0: {_00_txt}<br>{_gep_txt}<br><br>{_seccion_cruce_fix2}"
                    linea_res = linea_res.replace(" vs ", " <span style='color:#888'>vs</span> ")
                    lista_resumen_fix2.append(linea_res)
                except Exception as e:
                    try:
                        j_loc = []
                        j_vis = []
                        for _, rr in df_filtrada_real_fix2.iterrows():
                            jn = int(rr.get('Jornada', 0))
                            es_loc = str(rr.get('HomeTeam','')).upper().strip() == eq_up_fix2
                            if es_loc:
                                j_loc.append(f"J{jn}")
                            else:
                                j_vis.append(f"J{jn}")
                        j_loc_txt = ", ".join(sorted(j_loc, key=lambda x: int(x[1:]) if x[1:].isdigit() else 999)) if j_loc else "-"
                        j_vis_txt = ", ".join(sorted(j_vis, key=lambda x: int(x[1:]) if x[1:].isdigit() else 999)) if j_vis else "-"
                        linea_res = f"<span style='color:#00BFFF;font-weight:900'>{nombre_eq_fix2.upper()}</span>: {filt_fix2}/{total_fix2} | Local:{local_filt}/{local_total} [{j_loc_txt}] | Visitante:{visitante_filt}/{visitante_total} [{j_vis_txt}]"
                        lista_resumen_fix2.append(linea_res)
                    except:
                        pass
#########
#######

    if True: # FIX BOTON SIEMPRE VISIBLE AUNQUE NO CONCUERDE
        import html as _html
        # cabecera filtros - TODO lo de los desplegables
        try:
            _ligas_txt = ", ".join(ligas_pred_sel_fix2) if ligas_pred_sel_fix2 else "TODAS"
            _fecha_txt = fecha_pred_sel_fix2
            _goles_parte_txt = st.session_state.get("goles_parte_fix2", "Todo")
            _cond_loc_txt = cond_loc_pred_fix2
            _res_1p_tipo_txt = res_1p_tipo_fix2
            _res_ht_ft_txt = ", ".join(resultados_pred_sel_fix2) if resultados_pred_sel_fix2 else "TODOS"
            _overs_txt = ", ".join(overs_sel_fix2) if overs_sel_fix2 else "TODOS"
            _live_txt = f"{res_live_tipo_fix2} MIN:{min_live_raw_fix2 or '-'}"
            _min_desde_txt = min_desde_pred_raw_fix2 or "-"
            _min_hasta_txt = min_hasta_pred_raw_fix2 or "-"
            _eq_man1_txt = f"{equipos_manuales_1_fix2}" if equipos_manuales_1_fix2 else "-"
            _eq_man2_txt = f"{equipos_manuales_2_fix2}" if equipos_manuales_2_fix2 else "-"
            _partidos_fut_txt = f"{len(partidos_sel_fix2)}: {partidos_sel_fix2[:2]}" if partidos_sel_fix2 else "MANUAL"
            filtros_txt_fix2 = (
                f"FILTROS FIX2 | PARTIDOS FUT={_partidos_fut_txt} | Ligas=[{_ligas_txt}] | Fecha={_fecha_txt} | "
                f"GOLES_PARTE={_goles_parte_txt} | Filtro={_cond_loc_txt} | "
                f"1P_TIPO={_res_1p_tipo_txt} | 1P/2P_RES=[{_res_ht_ft_txt}] | Overs=[{_overs_txt}] | "
                f"BTTS=[{ambos_marcan_fix2}] | LIVE={_live_txt} | MIN_DESDE={_min_desde_txt} HASTA={_min_hasta_txt} | "
                f"MANUAL1={_eq_man1_txt} | MANUAL2={_eq_man2_txt} | EQUIPOS_MOSTRADOS={equipos_a_mostrar_fix2}"
            )
        except Exception as e:
            filtros_txt_fix2 = f"FILTROS FIX2: {ligas_pred_sel_fix2} {fecha_pred_sel_fix2} {cond_loc_pred_fix2} | ERR:{e}"
        # TEXTO VISIBLE EN PANTALLA PARA VER FILTROS PUESTOS
        st.markdown(f"<div style='font-family:monospace; font-size:9px; color:#000; font-weight:900; background:#f0f0f0; border:1px solid #0A2342; border-radius:6px; padding:6px 8px; margin:8px 0; white-space:pre-wrap; word-break:break-word;'>{filtros_txt_fix2}</div>", unsafe_allow_html=True)
        # --- CABECERA FINAL VISUAL ORDENADA ---
        if "ver_reves_fix2" not in st.session_state:
            st.session_state.ver_reves_fix2 = False
        st.toggle("＋ AL REVÉS (visitante 1º + local 2º)", key="ver_reves_fix2")
        try:
            if lista_resumen_fix2:
                _filas_res_fix2 = []
                for _i_res_fix2 in range(0, len(lista_resumen_fix2), 2):
                    _izq_res_fix2 = lista_resumen_fix2[_i_res_fix2]
                    _der_res_fix2 = lista_resumen_fix2[_i_res_fix2 + 1] if _i_res_fix2 + 1 < len(lista_resumen_fix2) else ""
                    _filas_res_fix2.append(
                        "<div style='display:flex;flex-direction:row;flex-wrap:nowrap;gap:6px;align-items:flex-start;width:100%'>"
                        f"<div style='flex:0 0 calc(50% - 3px);width:calc(50% - 3px);min-width:0;box-sizing:border-box;overflow:hidden;border-radius:10px;padding:4px;margin:2px 0;background:#000'>{_izq_res_fix2}</div>"
                        f"<div style='flex:0 0 calc(50% - 3px);width:calc(50% - 3px);min-width:0;box-sizing:border-box;overflow:hidden;border-radius:10px;padding:4px;margin:2px 0;background:#000'>{_der_res_fix2}</div>"
                        "</div>"
                    )
                resumen_html = "".join(_filas_res_fix2)
                st.markdown(f"<div style='font-family:monospace; font-size:10px; color:#e8e8e8; font-weight:900; background:#000; border:1px solid #333; border-radius:8px; padding:6px; margin:4px 0; line-height:1.15;'>🔎 RESUMEN FINAL FIX2<br>{resumen_html}</div>", unsafe_allow_html=True)
        except:
            pass
        try:
            import re as _re_fix2
            def _strip_html_fix2(s):
                s = s.replace('</div>', '\n').replace('<br>', '\n').replace('<br/>','\n').replace('<br />','\n')
                return _re_fix2.sub(r'<[^>]+>', '', s).replace('&nbsp;',' ').replace('&gt;','>').strip()
            resumen_copy_html = "\n".join(lista_resumen_fix2) if lista_resumen_fix2 else ""
            resumen_copy_clean = _strip_html_fix2(resumen_copy_html)
            partidos_clean = [_strip_html_fix2(x) for x in (partidos_pred_copy_fix2 or ["SIN DATOS FIX2 - filtros no coinciden"])[:300]]
            if resumen_copy_clean:
                texto_final_fix2 = filtros_txt_fix2 + "\n" + "\n".join(partidos_clean) + "\n\n--- RESUMEN FINAL ---\n" + resumen_copy_clean
            else:
                texto_final_fix2 = filtros_txt_fix2 + "\n" + "\n".join(partidos_clean)
        except:
            texto_final_fix2 = filtros_txt_fix2 + "\n" + "\n".join(partidos_pred_copy_fix2[:300])
        safe_txt_fix2 = _html.escape(texto_final_fix2)
        import streamlit.components.v1 as components
        components.html(f"""
        <textarea id="txt_pred_fix2" style="position:absolute;left:-9999px;top:-9999px;">{safe_txt_fix2}</textarea>
        <button onclick="navigator.clipboard.writeText(document.getElementById('txt_pred_fix2').value).then(()=>{{let b=document.getElementById('btn_pred_copy_fix2'); b.innerText='✓ COPIADO'; b.style.background='#0f8105'; setTimeout(()=>{{b.innerText=' COPIAR PREDICCION FIX2'; b.style.background='#0A2342'}},1200)}})"
        id="btn_pred_copy_fix2"
        style="width:100%;background:#0A2342;color:white;border:none;border-radius:6px;padding:12px;font-weight:900;cursor:pointer;">
         COPIAR PREDICCION FIX2 ({len(partidos_sel_fix2)} partidos futuros)
        </button>
        """, height=55, scrolling=False)

        # MURALES POR PARES FIX2: 1º/3º izquierda (local), 2º/4º derecha (visitante)
        _pares_fix2 = locals().get("_murales_pares_fix2", [])
        for _i_par_fix2 in range(0, len(_pares_fix2), 2):
            _izq_fix2 = _pares_fix2[_i_par_fix2]
            _der_fix2 = _pares_fix2[_i_par_fix2 + 1] if _i_par_fix2 + 1 < len(_pares_fix2) else ""
            st.markdown(
                "<div style='display:flex;flex-direction:row;flex-wrap:nowrap;gap:6px;align-items:flex-start;width:100%'>"
                f"<div style='flex:0 0 calc(50% - 3px);width:calc(50% - 3px);min-width:0;box-sizing:border-box;overflow:hidden'>{_izq_fix2}</div>"
                f"<div style='flex:0 0 calc(50% - 3px);width:calc(50% - 3px);min-width:0;box-sizing:border-box;overflow:hidden'>{_der_fix2}</div>"
                "</div>",
                unsafe_allow_html=True,
            )

        def _gep_detalle_fix2(eq, lado=None):
            try:
                _up = str(eq).upper().strip()
                _df = df_fix2[(df_fix2['HomeNorm'] == _up) | (df_fix2['AwayNorm'] == _up)].copy()
                _df = _df.sort_values('Date', ascending=False)
                _html = [f"<div style='background:#fff;color:#000;font-weight:900;padding:2px 6px;margin:6px 0 2px 0;font-size:10px;border:1px solid #000'>{_up} G/E/P{_pos_pts_fix2(eq)}</div>"]
                for _es_loc, _tit in [(True, "🏠 Local"), (False, "✈ Visitante")]:
                    _grupos = {"G": [], "E": [], "P": []}
                    for _, _rr in _df.iterrows():
                        if (str(_rr.get('HomeTeam','')).upper().strip() == _up) != _es_loc: continue
                        _hg = int(float(_rr.get('FTHG',0) or 0)); _ag = int(float(_rr.get('FTAG',0) or 0))
                        _hthg = int(float(_rr.get('HTHG',0) or 0)); _htag = int(float(_rr.get('HTAG',0) or 0))
                        _gf, _ga = (_hg, _ag) if _es_loc else (_ag, _hg)
                        _letra = "G" if _gf > _ga else "E" if _gf == _ga else "P"
                        _pos_riv = _rr.get('AwayClasPos') if _es_loc else _rr.get('HomeClasPos')
                        _pos_propia = _rr.get('HomeClasPos') if _es_loc else _rr.get('AwayClasPos')
                        try:
                            _pr = int(float(_pos_riv)); _pp = int(float(_pos_propia))
                            _flecha = "↑" if _pr < _pp else "↓" if _pr > _pp else ""
                            _pos_txt = f"{_pr}º{_flecha}"
                        except: _pos_txt = "?º"
                        _j = str(int(_rr.get('JornadaHome' if _es_loc else 'JornadaAway', 0) or 0))
                        _grupos[_letra].append(f"&nbsp;&nbsp;J{_j} vs {_pos_txt} {_hg}-{_ag} [{_hthg}-{_htag}]")
                    _tot = sum(len(_v) for _v in _grupos.values())
                    _subrayado = "border:3px solid #FFFFFF;border-radius:6px;padding:3px 5px;margin:4px 0;" if lado and lado in _tit else "padding:3px 5px;margin:4px 0;"
                    _html.append(f"{'</div>' if len(_html) > 1 else ''}<div style='{_subrayado}'><div style='background:#0A2342;color:#fff;font-weight:900;text-align:center;padding:2px;margin:6px 0 3px 0;border-radius:4px'>{_tit}: G{len(_grupos['G'])} E{len(_grupos['E'])} P{len(_grupos['P'])} /{_tot}</div>")
                    for _letra, _lab, _col in [("G","GANA","#00c800"),("E","EMPATA","#ffcc00"),("P","PIERDE","#ff2a2a")]:
                        if _grupos[_letra]:
                            _html.append(f"<div style='border-left:4px solid {_col};padding:2px 0 2px 5px;margin:4px 0;line-height:1.35'><b style='color:{_col}'>{_lab}:</b><br>" + "<br>".join(_grupos[_letra]) + "</div>")
                return ("<div style='font-family:monospace;font-size:10px;color:#e8e8e8;background:#000;border:1px solid #333;border-radius:6px;padding:5px 6px;margin:0 0 4px 0;line-height:1.4;overflow:hidden;word-break:break-word'>" + "".join(_html) + "</div>" + ("</div>" if len(_html) > 1 else ""))
            except:
                return ""
        _gep_htmls_fix2 = [_gep_detalle_fix2(_eq, "Local" if _i_eq % 2 == 0 else "Visitante") for _i_eq, _eq in enumerate(locals().get("equipos_a_mostrar_fix2", []))]
        for _i_gep in range(0, len(_gep_htmls_fix2), 2):
            _izq_gep = _gep_htmls_fix2[_i_gep]
            _der_gep = _gep_htmls_fix2[_i_gep + 1] if _i_gep + 1 < len(_gep_htmls_fix2) else ""
            st.markdown("<div style='display:flex;flex-direction:row;flex-wrap:nowrap;gap:6px;align-items:flex-start;width:100%'>" + f"<div style='flex:0 0 calc(50% - 3px);width:calc(50% - 3px);min-width:0;box-sizing:border-box'>{_izq_gep}</div>" + f"<div style='flex:0 0 calc(50% - 3px);width:calc(50% - 3px);min-width:0;box-sizing:border-box'>{_der_gep}</div>" + "</div>", unsafe_allow_html=True)

        def _mercado_detalle_fix2(eq, titulo, cumple, lado=None):
            try:
                _up = str(eq).upper().strip()
                _df = df_fix2[(df_fix2['HomeNorm'] == _up) | (df_fix2['AwayNorm'] == _up)].copy()
                _df = _df.sort_values('Date', ascending=False)
                _html = [f"<div style='background:#fff;color:#000;font-weight:900;padding:2px 6px;margin:6px 0 2px 0;font-size:10px;border:1px solid #000'>{_up} {titulo}{_pos_pts_fix2(eq)}</div>"]
                for _es_loc, _tit in [(True, "🏠 Local"), (False, "✈ Visitante")]:
                    _grupos = {"SI": [], "NO": []}
                    for _, _rr in _df.iterrows():
                        if (str(_rr.get('HomeTeam','')).upper().strip() == _up) != _es_loc: continue
                        _hg = int(float(_rr.get('FTHG',0) or 0)); _ag = int(float(_rr.get('FTAG',0) or 0))
                        _hthg = int(float(_rr.get('HTHG',0) or 0)); _htag = int(float(_rr.get('HTAG',0) or 0))
                        _pos_riv = _rr.get('AwayClasPos') if _es_loc else _rr.get('HomeClasPos')
                        _pos_propia = _rr.get('HomeClasPos') if _es_loc else _rr.get('AwayClasPos')
                        try:
                            _pr = int(float(_pos_riv)); _pp = int(float(_pos_propia))
                            _flecha = "↑" if _pr < _pp else "↓" if _pr > _pp else ""
                            _pos_txt = f"{_pr}º{_flecha}"
                        except: _pos_txt = "?º"
                        _j = str(int(_rr.get('JornadaHome' if _es_loc else 'JornadaAway', 0) or 0))
                        _grupos["SI" if cumple(_hg, _ag) else "NO"].append(f"&nbsp;&nbsp;J{_j} vs {_pos_txt} {_hg}-{_ag} [{_hthg}-{_htag}]")
                    _tot = len(_grupos["SI"]) + len(_grupos["NO"])
                    _subrayado = "border:3px solid #FFFFFF;border-radius:6px;padding:3px 5px;margin:4px 0;" if lado and lado in _tit else "padding:3px 5px;margin:4px 0;"
                    _html.append(f"{'</div>' if len(_html) > 1 else ''}<div style='{_subrayado}'><div style='background:#0A2342;color:#fff;font-weight:900;text-align:center;padding:2px;margin:6px 0 3px 0;border-radius:4px'>{_tit}: SI {len(_grupos['SI'])}/{_tot} NO {len(_grupos['NO'])}/{_tot}</div>")
                    for _lab, _col in [("SI", "#00c800"), ("NO", "#ff2a2a")]:
                        if _grupos[_lab]:
                            _html.append(f"<div style='border-left:4px solid {_col};padding:2px 0 2px 5px;margin:4px 0;line-height:1.35'><b style='color:{_col}'>{_lab}:</b><br>" + "<br>".join(_grupos[_lab]) + "</div>")
                return ("<div style='font-family:monospace;font-size:10px;color:#e8e8e8;background:#000;border:1px solid #333;border-radius:6px;padding:5px 6px;margin:0 0 4px 0;line-height:1.4;overflow:hidden;word-break:break-word'>" + "".join(_html) + "</div>" + ("</div>" if len(_html) > 1 else ""))
            except:
                return ""
        _mercados_htmls_fix2 = []
        for _tit_m, _cumple_m in [("AMBOS MARCAN", lambda _hg, _ag: _hg > 0 and _ag > 0),
                                  ("OVER 2,5", lambda _hg, _ag: _hg + _ag > 2.5),
                                  ("OVER 3,5", lambda _hg, _ag: _hg + _ag > 3.5),
                                  ("UNDER 1,5", lambda _hg, _ag: _hg + _ag < 1.5),
                                  ("UNDER 2,5", lambda _hg, _ag: _hg + _ag < 2.5)]:
            _m_htmls = [_mercado_detalle_fix2(_eq, _tit_m, _cumple_m, "Local" if _i_eq % 2 == 0 else "Visitante") for _i_eq, _eq in enumerate(locals().get("equipos_a_mostrar_fix2", []))]
            _mercados_htmls_fix2.extend(_m_htmls)
            for _i_m in range(0, len(_m_htmls), 2):
                _izq_m = _m_htmls[_i_m]
                _der_m = _m_htmls[_i_m + 1] if _i_m + 1 < len(_m_htmls) else ""
                st.markdown("<div style='display:flex;flex-direction:row;flex-wrap:nowrap;gap:6px;align-items:flex-start;width:100%'>" + f"<div style='flex:0 0 calc(50% - 3px);width:calc(50% - 3px);min-width:0;box-sizing:border-box'>{_izq_m}</div>" + f"<div style='flex:0 0 calc(50% - 3px);width:calc(50% - 3px);min-width:0;box-sizing:border-box'>{_der_m}</div>" + "</div>", unsafe_allow_html=True)

        # --- BOTON MORADO: COPIA TODOS LOS MURALES PARA LA IA ---
        try:
            _todo_html_fix2 = "\n".join(list(locals().get("_pares_fix2", [])) + list(locals().get("lista_resumen_fix2", [])) + list(locals().get("_gep_htmls_fix2", [])) + _mercados_htmls_fix2)
            _texto_murales_fix2 = "FIX2 MURALES PARA IA\n" + filtros_txt_fix2 + "\n\n" + _strip_html_fix2(_todo_html_fix2)
        except:
            _texto_murales_fix2 = filtros_txt_fix2
        _safe_murales_fix2 = _html.escape(_texto_murales_fix2)
        components.html(f"""
        <textarea id="txt_murales_fix2" style="position:absolute;left:-9999px;top:-9999px;">{_safe_murales_fix2}</textarea>
        <button onclick="navigator.clipboard.writeText(document.getElementById('txt_murales_fix2').value).then(()=>{{let b=document.getElementById('btn_murales_copy_fix2'); b.innerText='✓ MURALES COPIADOS'; b.style.background='#0f8105'; setTimeout(()=>{{b.innerText='🟣 COPIAR MURALES FIX2 PARA IA'; b.style.background='#A020F0'}},1200)}})"
        id="btn_murales_copy_fix2"
        style="width:100%;background:#A020F0;color:white;border:none;border-radius:6px;padding:14px;font-weight:900;cursor:pointer;font-size:14px;">
        🟣 COPIAR MURALES FIX2 PARA IA
        </button>
        """, height=60, scrolling=False)

##################
################################################################### CLONADO
##################
##################
################################################################### CLONADO########################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##########################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##########################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##########################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##########################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##########################################################################
################################################################### CLONADO FIX3 - DOBLE
###################
################################################################### CLONADO
##################
################################################################### CLONADOF
##################
################################################################### CLONADO##################
################################################################### CLONADO
##################
##################
_fix3_persist_file = pathlib.Path(__file__).parent.resolve() / "fix3_persist.json"
def _fix3_load():
    try:
        import json as _js
        import time as _tm
        _d = _js.loads(_fix3_persist_file.read_text(encoding="utf-8"))
        if _tm.time() - float(_d.get("ts", 0)) > 86400:
            return {}
        return _d.get("v", {})
    except:
        return {}
def _fix3_save(_v):
    try:
        import json as _js
        import time as _tm
        _fix3_persist_file.write_text(_js.dumps({"ts": _tm.time(), "v": _v}), encoding="utf-8")
    except:
        pass
_fix3_mem = _fix3_load()
with st.expander("JORNADAS - HISTORIAL COMPLETO L/V", expanded=False):
    @st.cache_data(show_spinner=False)
    def cargar_base_jornadas():
        dfs=[]
        for name in ["base_partidos.parquet"]:
            for base in [pathlib.Path(name), pathlib.Path(__file__).parent.resolve()/name, pathlib.Path("/mnt/data")/name]:
                if base.exists():
                    try: dfs.append(pd.read_parquet(base))
                    except: pass
                    break
        for name in []:
            for base in [pathlib.Path(name), pathlib.Path(__file__).parent.resolve()/name, pathlib.Path("/mnt/data")/name]:
                if base.exists():
                    try: dfs.append(pd.read_csv(base, on_bad_lines='skip'))
                    except: pass
                    break
        df_p = pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()
        if not df_p.empty and 'fixture_id' in df_p.columns:
            df_p = df_p.drop_duplicates(subset=['fixture_id'], keep='last')
        # CARPETITAS: se calcula UNA SOLA VEZ al cargar, no en cada equipo
        # HomeNorm/AwayNorm es EXACTAMENTE lo mismo que .upper().strip() que usabas abajo
        # Date_parsed es EXACTAMENTE lo mismo que pd.to_datetime(..., dayfirst=True) que usabas abajo
        if not df_p.empty:
            df_p['HomeNorm'] = df_p['HomeTeam'].astype(str).str.upper().str.strip()
            df_p['AwayNorm'] = df_p['AwayTeam'].astype(str).str.upper().str.strip()
            df_p['Date_parsed'] = pd.to_datetime(df_p['Date'], dayfirst=True, errors='coerce')
        dfs_g=[]
        for name in ["base_goles.parquet"]:
            for base in [pathlib.Path(name), pathlib.Path(__file__).parent.resolve()/name, pathlib.Path("/mnt/data")/name]:
                if base.exists():
                    try: dfs_g.append(pd.read_parquet(base))
                    except: pass
                    break
        for name in []:
            for base in [pathlib.Path(name), pathlib.Path(__file__).parent.resolve()/name, pathlib.Path("/mnt/data")/name]:
                if base.exists():
                    try: dfs_g.append(pd.read_csv(base, on_bad_lines='skip'))
                    except: pass
                    break
        df_g = pd.concat(dfs_g, ignore_index=True) if dfs_g else pd.DataFrame()
        ev={}
        if not df_g.empty:
            df_g['fid_str']=df_g['fixture_id'].astype(str).str.split('.').str[0]
            # VECTORIZADO: sin apply(axis=1) ni re.search por fila
            # 1. Si hay min_num, úsalo. Si no, extrae el número de "45'" / "45'+2'" con str.extract (vectorizado)
            if 'min_num' in df_g.columns:
                m_num = pd.to_numeric(df_g['min_num'], errors='coerce')
            else:
                m_num = pd.Series(np.nan, index=df_g.index)
            m_txt = df_g['minuto'].astype(str).str.extract(r'(\d+)', expand=False)
            df_g['m'] = m_num.fillna(pd.to_numeric(m_txt, errors='coerce')).fillna(0).astype(int)
            # 2. Un solo zip en vez de groupby + iterrows. Mismo resultado, misma forma de ev.
            _fid_list = df_g['fid_str'].tolist()
            _m_list = df_g['m'].tolist()
            # SIN normaliza: el parquet viene de base_partidos, ya viene con 1 solo nombre por equipo
            # equipo se guarda tal cual, sin traducir
            _team_list = df_g['equipo'].astype(str).tolist()
            _tipo_list = df_g['tipo'].astype(str).tolist()
            _gol_list = df_g['goleador'].astype(str).tolist() if 'goleador' in df_g.columns else [""] * len(df_g)
            _asi_list = df_g['asistente'].astype(str).tolist() if 'asistente' in df_g.columns else [""] * len(df_g)
            for _fid, _mm, _tm, _tp, _gol, _asi in zip(_fid_list, _m_list, _team_list, _tipo_list, _gol_list, _asi_list):
                if _fid not in ev:
                    ev[_fid] = []
                ev[_fid].append({'m': int(_mm), 'team': _tm, 'tipo': _tp, 'gol': _gol, 'asi': _asi})
            # ORDENAR 1 VEZ: ya no hay que hacer sorted() en cada partido
            for _fid in ev:
                ev[_fid].sort(key=lambda x: x.get('m', 0))
        return df_p, ev

    df_jorn, ev_jorn = cargar_base_jornadas()

    @st.cache_data(show_spinner=False)
    def cargar_stats_jorn():
        _todo = {}
        for _nombre in ["Estadisticas-Por-Equipo.parquet", "Estadisticas-Por-Equipo-Goles80.parquet"]:
            for _base in [pathlib.Path(__file__).parent.resolve() / _nombre, pathlib.Path(_nombre), pathlib.Path("/mnt/data") / _nombre]:
                if _base.exists():
                    try:
                        _d = pd.read_parquet(_base)
                        _d["Equipo_UP"] = _d["Equipo"].astype(str).str.upper().str.strip()
                        for _k, _v in _d.set_index("Equipo_UP").to_dict("index").items():
                            _todo.setdefault(_k, {}).update(_v)
                    except:
                        pass
                    break
        return _todo

    STATS_JORN = cargar_stats_jorn()

    def _mural_jorn(eq):
        _st = STATS_JORN.get(str(eq).upper().strip(), {})
        if not _st:
            return ""
        def _v(k):
            return _st.get(k, '-')
        def _em(*ks):
            try:
                return "🔥 " if max([float(_st.get(k, 0) or 0) for k in ks]) > 50 else ""
            except:
                return ""
        _lin = []
        for _lab, _cands in [("BTTS SI", ["BTTS_SI"]), ("BTTS NO", ["BTTS_NO"]),
                             ("HT 0,5", ["HT_Over05"]), ("HT Under 0,5", ["HT_Under05", "HT_Under_05"]),
                             ("Over 1,5", ["Over15"]), ("Under 1,5", ["Under15"]),
                             ("Over 2,5", ["Over25"]), ("Under 2,5", ["Under25"]),
                             ("Over 2,5 + BTTS SI", ["Over25_BTTS"]),
                             ("HT 0,5 + Over 2,5", ["HT05_Over25"]),
                             ("Over 3,5", ["Over35"]), ("Under 3,5", ["Under35"]),
                             ("Goles 2ª parte 2+", ["Over15_2P"]),
                             ("Under 1,5 2ª parte", ["Under15_2P", "Under_15_2P"]),
                             ("HT 0-0 -> Over 1,5 2ª", ["HT00_Over15_2P"])]:
            _p = next((_c for _c in _cands if _c + '_Total' in _st), None)
            if _p is None:
                continue
            _sub = []
            for _cond in ["Total", "Local", "Visitante"]:
                try:
                    _pct = float(_st.get(_p + '_' + _cond + '_%') or 0)
                except:
                    _pct = 0
                if _pct > 50:
                    _sub.append(f"&nbsp;&nbsp;{_cond} {_v(_p+'_'+_cond)} ({_v(_p+'_'+_cond+'_%')}%)")
            if _sub:
                _lin.append(f"🔥 <b>{_lab}:</b><br>" + " |<br>".join(_sub))
        _sub = []
        for _cond in ["Total", "Local", "Visitante"]:
            _ent = []
            for _let, _res in [("G", "Gana"), ("E", "Empata"), ("P", "Pierde")]:
                _k = f'BTTS_SI_{_res}_{_cond}'
                try:
                    _pct = float(_st.get(_k + '_%') or 0)
                except:
                    _pct = 0
                if _pct > 50:
                    _ent.append(f"{_let} {_v(_k)} ({_v(_k+'_%')}%)")
            if _ent:
                _sub.append(f"&nbsp;&nbsp;{_cond}: " + " / ".join(_ent))
        if _sub:
            _lin.append("🔥 <b>BTTS SI G/E/P:</b><br>" + "<br>".join(_sub))
        for _lab, _p in [("Goles 80+ GANANDO", "G80_Gana"), ("Goles 80+ EMPATANDO", "G80_Empata"), ("Goles 80+ PERDIENDO", "G80_Pierde")]:
            _sub = []
            for _cond in ["Total", "Local", "Visitante"]:
                try:
                    _pct = float(_st.get(_p + '_' + _cond + '_ConGolFavor_%') or 0)
                except:
                    _pct = 0
                if _pct > 50:
                    _extra = f" GF {_v(_p+'_Total_GF')} GC {_v(_p+'_Total_GC')}" if _cond == "Total" else ""
                    _sub.append(f"&nbsp;&nbsp;{_cond} {_v(_p+'_'+_cond+'_ConGolFavor')}/{_v(_p+'_'+_cond+'_Partidos')} ({_v(_p+'_'+_cond+'_ConGolFavor_%')}%){_extra}")
            if _sub:
                _lin.append(f"🔥 <b>{_lab}:</b><br>" + " |<br>".join(_sub))
        _tg = int(_st.get('Local_Gana', 0) or 0) + int(_st.get('Visitante_Gana', 0) or 0)
        _te = int(_st.get('Local_Empata', 0) or 0) + int(_st.get('Visitante_Empata', 0) or 0)
        _tp = int(_st.get('Local_Pierde', 0) or 0) + int(_st.get('Visitante_Pierde', 0) or 0)
        _tt = int(_st.get('Local_Total', 0) or 0) + int(_st.get('Visitante_Total', 0) or 0)
        _sub = []
        for _cond, _g, _e, _p2, _t in [("Total", _tg, _te, _tp, _tt),
                                       ("Local", int(_st.get('Local_Gana', 0) or 0), int(_st.get('Local_Empata', 0) or 0), int(_st.get('Local_Pierde', 0) or 0), int(_st.get('Local_Total', 0) or 0)),
                                       ("Visitante", int(_st.get('Visitante_Gana', 0) or 0), int(_st.get('Visitante_Empata', 0) or 0), int(_st.get('Visitante_Pierde', 0) or 0), int(_st.get('Visitante_Total', 0) or 0))]:
            _ent = [f"{_let} {_n}/{_t} ({_n/_t*100:.1f}%)" for _let, _n in [("G", _g), ("E", _e), ("P", _p2)] if _t and _n / _t * 100 > 50]
            if _ent:
                _sub.append(f"&nbsp;&nbsp;{_cond}: " + " / ".join(_ent))
        if _sub:
            _lin.append("🔥 <b>G/E/P:</b><br>" + "<br>".join(_sub))
        return ("<div style='font-family:monospace;font-size:10px;color:#e8e8e8;background:#000;"
                "border:1px solid #333;border-radius:6px;padding:5px 6px;margin:4px 0;line-height:1.4'>"
                + "<br>".join(_lin) + "</div>")
    # CLAS: ya viene en el parquet (HomeClasPos/HomeClasPts/AwayClasPos/AwayClasPts)
    # No se carga Base-Clasificacion-Jornada.csv, no se usa _get_clas_fuzzy
    if df_jorn.empty:
        st.caption("Sin base")
    else:
        ligas_j = ["TODAS"] + sorted(df_jorn['League'].dropna().astype(str).unique().tolist())
        if "liga_jornadas_sel" not in st.session_state and _fix3_mem.get("liga") in ligas_j:
            st.session_state["liga_jornadas_sel"] = _fix3_mem.get("liga")
        liga_j_sel = st.selectbox("LIGA JORNADAS", ligas_j, key="liga_jornadas_sel")
        df_l = df_jorn if liga_j_sel=="TODAS" else df_jorn[df_jorn['League'].astype(str)==liga_j_sel]
        equipos_j = sorted(pd.concat([df_l['HomeTeam'], df_l['AwayTeam']]).dropna().astype(str).unique().tolist())
        if "eq_jornadas" not in st.session_state:
            _eqs_mem = [x for x in _fix3_mem.get("eqs", []) if x in equipos_j]
            st.session_state["eq_jornadas"] = _eqs_mem
        if "goles_parte2" not in st.session_state and _fix3_mem.get("goles") in ["Todo", "1ªParte", "2ªParte"]:
            st.session_state["goles_parte2"] = _fix3_mem.get("goles")
        if "ambos_marcan_fix3" not in st.session_state and _fix3_mem.get("btts") in ["-", "SI", "NO"]:
            st.session_state["ambos_marcan_fix3"] = _fix3_mem.get("btts")
        if "goleadores_fix3" not in st.session_state and _fix3_mem.get("goleadores") in ["OFF", "ON"]:
            st.session_state["goleadores_fix3"] = _fix3_mem.get("goleadores")
        if "min_desde_fix3" not in st.session_state:
            st.session_state["min_desde_fix3"] = _fix3_mem.get("mind", "")
        if "min_hasta_fix3" not in st.session_state:
            st.session_state["min_hasta_fix3"] = _fix3_mem.get("minh", "")
        eqs_j = st.multiselect("EQUIPOS JORNADAS", equipos_j, default=[], key="eq_jornadas", placeholder="Elige 1 o varios")
        goles_parte2 = st.selectbox("GOLES PARTE2", ["Todo","1ªParte","2ªParte"], index=0, key="goles_parte2")
        ambos_marcan_fix3 = st.selectbox("AMBOS MARCAN FIX3", ["-","SI","NO"], index=0, key="ambos_marcan_fix3")
        goleadores_fix3 = st.selectbox("GOLEADORES+ASISTENTES", ["OFF", "ON"], index=0, key="goleadores_fix3")

        # MIN DESDE/HASTA FIX3 - PEQUEÑO CENTRADO MOVIL
        c_min_a_fix3, c_min_b_fix3 = st.columns([1,1], gap="small")
        with c_min_a_fix3:
            min_desde_raw_fix3 = st.text_input("MIN DESDE FIX3", key="min_desde_fix3", placeholder="-")
        with c_min_b_fix3:
            min_hasta_raw_fix3 = st.text_input("MIN HASTA FIX3", key="min_hasta_fix3", placeholder="-")

        import streamlit.components.v1 as components
        components.html("""
        <script>
        (function(){
          const doc = window.parent.document;
          function fixMin3(){
            const a = doc.querySelector('input[aria-label="MIN DESDE FIX3"]');
            if(!a) return;
            const hb = a.closest('div[data-testid="stHorizontalBlock"]');
            if(!hb) return;
            hb.style.setProperty('display','flex','important');
            hb.style.setProperty('flex-direction','row','important');
            hb.style.setProperty('flex-wrap','nowrap','important');
            hb.style.setProperty('justify-content','center','important');
            hb.style.setProperty('gap','10px','important');
            hb.style.setProperty('max-width','230px','important');
            hb.style.setProperty('width','230px','important');
            hb.style.setProperty('margin','0 auto','important');
            hb.querySelectorAll(':scope > div[data-testid="column"]').forEach(col=>{
              col.style.setProperty('flex','0 0 105px','important');
              col.style.setProperty('max-width','105px','important');
              col.style.setProperty('width','105px','important');
            });
            hb.querySelectorAll('input[aria-label="MIN DESDE FIX3"], input[aria-label="MIN HASTA FIX3"]').forEach(inp=>{
              const wrap = inp.closest('div[data-testid="stTextInput"]');
              if(wrap){
                wrap.style.setProperty('max-width','105px','important');
                wrap.style.setProperty('width','105px','important');
              }
            });
          }
          setTimeout(fixMin3, 200);
          setTimeout(fixMin3, 800);
          // Sin setInterval: ya no recoloca los cuadritos cada 1,2 segundos, se acabaron los tirones
        })();
        </script>
        """, height=0)

        def _parse_min_fix3(v):
            try:
                if v is None or str(v).strip() in ["", "-", "–", "—"]: return None
                return int(str(v).strip().replace("'", ""))
            except: return None
        MIN_DESDE_FIX3 = _parse_min_fix3(min_desde_raw_fix3)
        MIN_HASTA_FIX3 = _parse_min_fix3(min_hasta_raw_fix3)
        try:
            _fix3_save({"liga": liga_j_sel, "eqs": eqs_j, "goles": goles_parte2, "btts": ambos_marcan_fix3, "goleadores": goleadores_fix3, "mind": min_desde_raw_fix3, "minh": min_hasta_raw_fix3})
        except:
            pass

        # --- RESUMEN FILTROS FIX3 VISIBLE ---
        try:
            _f3_liga = liga_j_sel
            _f3_eq = ", ".join(eqs_j) if eqs_j else "-"
            _f3_goles = goles_parte2
            _f3_md = min_desde_raw_fix3 or "-"
            _f3_mh = min_hasta_raw_fix3 or "-"
            _resumen_fix3 = f"FILTROS FIX3 | LIGA=[{_f3_liga}] | EQUIPOS=[{_f3_eq}] | GOLES_PARTE={_f3_goles} | BTTS={ambos_marcan_fix3} | MIN_DESDE={_f3_md} HASTA={_f3_mh}"
            st.markdown(f"<div style='font-family:monospace;font-size:9px;color:#000;font-weight:900;background:#f0f0f0;border:1px solid #0A2342;border-radius:6px;padding:6px 8px;margin:8px 0;white-space:pre-wrap;word-break:break-word;'>{_resumen_fix3}</div>", unsafe_allow_html=True)
        except:
            pass

        if not eqs_j:
            st.caption("Selecciona equipo(s)")

        # SOPORTE MULTI-EQUIPO - muestra los 2/3/4 seleccionados
        bloques_html=[]
        for eq_j in eqs_j:
            # SIN normaliza: eq_j ya viene del parquet, mismo nombre que en los goles
            norm_j = eq_j; up_j = eq_j.upper().strip()
            # Ya no busca entre 7.208 traduciendo: usa HomeNorm/AwayNorm ya calculados
            df_team = df_l[(df_l['HomeNorm']==up_j) | (df_l['AwayNorm']==up_j)].copy()
            # Ya no convierte fechas: usa Date_parsed ya calculada
            df_team['Date']=df_team['Date_parsed']
            df_team=df_team.sort_values('Date').reset_index(drop=True)
            df_team['J_EQ']=range(1, len(df_team)+1)

            total=len(df_team)
            loc_total=int((df_team['HomeNorm']==up_j).sum())
            vis_total=total-loc_total

            total_por_j={}
            filt_cnt=0
            # Se define UNA vez, no 35 veces por equipo
            def _clas_num(v):
                try:
                    if pd.isna(v): return None
                    return int(float(v))
                except: return None
            # to_dict('records') = la misma lista de partidos, pero sin el papeleo de iterrows
            # rr.get('...') funciona EXACTAMENTE igual que antes
            for rr in df_team.to_dict('records'):
                try:
                    jn=int(rr.get('J_EQ',0)); hg=int(float(rr.get('FTHG',0) or 0)); ag=int(float(rr.get('FTAG',0) or 0))
                    es_loc=(rr.get('HomeNorm','')==up_j)
                    fid=str(rr.get('fixture_id','')).split('.')[0]
                    h_team=str(rr.get('HomeTeam','')).strip(); a_team=str(rr.get('AwayTeam','')).strip()
                    try:
                        # CLAS desde parquet: HomeClasPos/HomeClasPts/AwayClasPos/AwayClasPts
                        # Nations League no tiene clas -> queda "" como antes, no peta
                        # _clas_num ya está definido fuera del bucle, no se redefine aquí
                        _ph=_clas_num(rr.get('HomeClasPos')); _pth=_clas_num(rr.get('HomeClasPts'))
                        _pa=_clas_num(rr.get('AwayClasPos')); _pta=_clas_num(rr.get('AwayClasPts'))
                        if _ph is not None:
                            pos_h_html=f"<span style='color:#00BFFF;font-size:14px;font-weight:900'>{_ph}º</span>"
                            pts_h_html=f"<span style='color:#888;font-size:9px;font-weight:400'>({_pth}pts)</span>" if _pth is not None else ""
                        else:
                            pos_h_html=""; pts_h_html=""
                        if _pa is not None:
                            pos_a_html=f"<span style='color:#00BFFF;font-size:14px;font-weight:900'>{_pa}º</span>"
                            pts_a_html=f"<span style='color:#888;font-size:9px;font-weight:400'>({_pta}pts)</span>" if _pta is not None else ""
                        else:
                            pos_a_html=""; pts_a_html=""
                        pts_txt=""
                        pos_txt=pts_txt
                    except:
                        pos_h_html=""; pos_a_html=""; pts_txt=""; pos_txt=""
                    try:
                        hthg=int(float(rr.get('HTHG',0) or 0)); htag=int(float(rr.get('HTAG',0) or 0))
                    except:
                        hthg=0; htag=0
                    # 1 SOLA VUELTA - aquí se apunta todo: descanso + MIN + minutos
                    # Ya viene ordenado desde cargar_base_jornadas, no se vuelve a ordenar
                    _evs_fid = ev_jorn.get(fid, [])
                    # REMONTADA + INVERSA - solo cuenta el primer gol del partido
                    # OJO: en base_goles, 'equipo' YA es el que marca, tambien en Own Goal. No se le da la vuelta.
                    _rem_txt = ""
                    for _e0 in _evs_fid:
                        if 'Missed' in _e0.get('tipo',''): continue
                        _benef0 = _e0.get('team','')
                        _enc0 = a_team if _benef0 == h_team else h_team
                        _gf0, _ga0 = (hg, ag) if norm_j == h_team else (ag, hg)
                        # Caso 1: le marcan primero al seleccionado
                        if _enc0 == norm_j:
                            if _gf0 > _ga0: _rem_txt = "<span style='background:#00c800;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>RE-GANA</span>"
                            elif _gf0 == _ga0: _rem_txt = "<span style='background:#ffcc00;color:#000;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>RE-EMPATA</span>"
                        # Caso 2: el seleccionado marca primero y no aguanta
                        elif _benef0 == norm_j:
                            if _gf0 == _ga0: _rem_txt = "<span style='background:#ffcc00;color:#000;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>LE REMONTAN-EMPATE</span>"
                            elif _gf0 < _ga0: _rem_txt = "<span style='background:#ff0000;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>LE REMONTAN-PIERDE</span>"
                        break
                    _c1 = 0; _c2 = 0
                    # SIN normaliza: h_team ya es el mismo nombre que el equipo del gol
                    _h_norm_once = h_team
                    _d_fix3 = MIN_DESDE_FIX3 if MIN_DESDE_FIX3 is not None else 0
                    _h_fix3 = MIN_HASTA_FIX3 if MIN_HASTA_FIX3 is not None else 999
                    _g_h_antes = _g_a_antes = _g_h_desp = _g_a_desp = 0
                    _hay_gol_franja_fix3 = False
                    _nota_franja_fix3 = ""
                    _tiene_cand = False
                    _mins_cand_1p = []; _mins_cand_2p = []
                    for _ev in _evs_fid:
                        if 'Missed' in _ev.get('tipo',''): continue
                        _mm = _ev.get('m',-1)
                        _es_home_gol = (_ev.get('team','') == _h_norm_once)
                        if _mm < _d_fix3:
                            if _es_home_gol: _g_h_antes += 1
                            else: _g_a_antes += 1
                        if _mm <= _h_fix3:
                            if _es_home_gol: _g_h_desp += 1
                            else: _g_a_desp += 1
                        if _d_fix3 <= _mm <= _h_fix3:
                            _hay_gol_franja_fix3 = True
                        if _mm <= 45:
                            if _ev.get('team','') == _h_norm_once: _c1+=1
                            else: _c2+=1
                        _hay_franja_fix3 = (MIN_DESDE_FIX3 is not None or MIN_HASTA_FIX3 is not None)
                        _en_rango_fix3 = (not _hay_franja_fix3) or ((MIN_DESDE_FIX3 is None or _mm >= MIN_DESDE_FIX3) and (MIN_HASTA_FIX3 is None or _mm <= MIN_HASTA_FIX3))
                        if _en_rango_fix3:
                            _tiene_cand = True
                        _es_mio_c = (_ev.get('team','')==norm_j)
                        _col_c = "#00c800" if _es_mio_c else "#e46060"
                        _gol_c = str(_ev.get('gol', '') or '').strip()
                        _asi_c = str(_ev.get('asi', '') or '').strip()
                        if _gol_c in ("nan", "none"): _gol_c = ""
                        if _asi_c in ("nan", "none"): _asi_c = ""
                        _nom_c = ""
                        if goleadores_fix3 == "ON" and _gol_c:
                            _nom_c = f" <span style='color:#ffc0cb;font-weight:700'>{_gol_c}</span>"
                            if _asi_c:
                                _nom_c += f" <span style='color:#ffc0cb;font-weight:400'>(asist. {_asi_c})</span>"
                        _balon_fix3 = " ⚽" if (_hay_franja_fix3 and _en_rango_fix3) else ""
                        _tag_c = f"<span style='color:{_col_c};font-weight:900'>{_mm}'{_balon_fix3}</span>{_nom_c}"
                        if _mm<=45: _mins_cand_1p.append(_tag_c)
                        else: _mins_cand_2p.append(_tag_c)
                    if hthg==0 and htag==0:
                        try:
                            if _c1+_c2>0: hthg=_c1; htag=_c2
                        except:
                            pass
                    if es_loc:
                        _col_hthg = "#D0D0D0" if hthg>0 else "#888"
                        _col_htag = "#888"
                        if htag==0:
                            _col_htag = "#888"
                        ht_gris = f"<span style='color:#888'>[</span><span style='color:{_col_hthg};font-weight:900'>{hthg}</span><span style='color:#888'>-</span><span style='color:{_col_htag};font-weight:900'>{htag}</span><span style='color:#888'>]</span>"
                    else:
                        _col_hthg = "#888"
                        _col_htag = "#D0D0D0" if htag>0 else "#888"
                        ht_gris = f"<span style='color:#888'>[</span><span style='color:{_col_hthg};font-weight:900'>{hthg}</span><span style='color:#888'>-</span><span style='color:{_col_htag};font-weight:900'>{htag}</span><span style='color:#888'>]</span>"
                    try:
                        _hr_j = int(float(rr.get('HR', 0) or 0))
                    except:
                        _hr_j = 0
                    try:
                        _ar_j = int(float(rr.get('AR', 0) or 0))
                    except:
                        _ar_j = 0
                    _roja_h_j = f"<span style='color:#ff0000;font-weight:900'> ({_hr_j})</span>" if _hr_j > 0 else ""
                    _roja_a_j = f"<span style='color:#ff0000;font-weight:900'> ({_ar_j})</span>" if _ar_j > 0 else ""
                    if es_loc:
                        h_txt=f"{pos_h_html}<span style='color:#FFFFFF;font-weight:900;'>{h_team}</span>{_roja_h_j}"
                        a_txt=f"{pos_a_html}<span style='color:#888888;font-weight:700'>{a_team}</span>{_roja_a_j}"
                        _c_h = "#00c800" if hg>0 else "#888"
                        _c_a = "#ff2a2a" if ag>0 else "#888"
                        res_txt=f"[<span style='color:{_c_h};font-weight:900'>{hg}</span>-<span style='color:{_c_a};font-weight:900'>{ag}</span>] {ht_gris}"
                        teams_txt=f"{h_txt} <span style='color:#888'>vs</span> {a_txt}"
                        letra="G" if hg>ag else "E" if hg==ag else "P"
                    else:
                        h_txt=f"{pos_h_html}<span style='color:#888888;font-weight:700'>{h_team}</span>{_roja_h_j}"
                        a_txt=f"{pos_a_html}<span style='color:#FFFFFF;font-weight:900;'>{a_team}</span>{_roja_a_j}"
                        _c_h = "#ff2a2a" if hg>0 else "#888"
                        _c_a = "#00c800" if ag>0 else "#888"
                        res_txt=f"[<span style='color:{_c_h};font-weight:900'>{hg}</span>-<span style='color:{_c_a};font-weight:900'>{ag}</span>] {ht_gris}"
                        teams_txt=f"{h_txt} <span style='color:#888'>vs</span> {a_txt}"
                        letra="G" if ag>hg else "E" if ag==hg else "P"
                    badge="<span style='background:#00c800;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>G</span>" if letra=="G" else "<span style='background:#ffcc00;color:#000;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>E</span>" if letra=="E" else "<span style='background:#ff2a2a;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>P</span>"
                    # --- FILTRO BTTS SI/NO ---
                    btts = (hg > 0 and ag > 0)
                    if ambos_marcan_fix3 == "SI":
                        btts_pasa = btts
                    elif ambos_marcan_fix3 == "NO":
                        btts_pasa = not btts
                    else:
                        btts_pasa = True

                    tiene_en_rango = btts_pasa
                    if btts_pasa and (MIN_DESDE_FIX3 is not None or MIN_HASTA_FIX3 is not None):
                        tiene_en_rango = _tiene_cand
                    if tiene_en_rango:
                        filt_cnt+=1
                    mins_1p = list(_mins_cand_1p) if tiene_en_rango else []
                    mins_2p = list(_mins_cand_2p) if tiene_en_rango else []
                    if not tiene_en_rango:
                        mins_txt=""
                    else:
                        if goles_parte2=="1ªParte": mins_txt=" ".join(mins_1p) if mins_1p else ""
                        elif goles_parte2=="2ªParte": mins_txt=" ".join(mins_2p) if mins_2p else ""
                        else: 
                            if mins_1p and mins_2p: mins_txt=" ".join(mins_1p)+" <span style='color:#888;font-weight:900'>|</span> "+" ".join(mins_2p)
                            elif mins_1p: mins_txt=" ".join(mins_1p)
                            elif mins_2p: mins_txt=" ".join(mins_2p)
                            else: mins_txt=""
                    _nota_franja_fix3 = ""
                    if (MIN_DESDE_FIX3 is not None or MIN_HASTA_FIX3 is not None) and _hay_gol_franja_fix3:
                        if es_loc:
                            _m_antes = _g_h_antes; _r_antes = _g_a_antes
                            _m_desp = _g_h_desp; _r_desp = _g_a_desp
                        else:
                            _m_antes = _g_a_antes; _r_antes = _g_h_antes
                            _m_desp = _g_a_desp; _r_desp = _g_h_desp
                        _dif_antes = _m_antes - _r_antes
                        _dif_desp = _m_desp - _r_desp
                        if _dif_antes > 0:
                            if _dif_desp > 0:
                                if _dif_desp > _dif_antes: _msg_franja = "aumenta victoria"
                                elif _dif_desp < _dif_antes: _msg_franja = "le recortan pero gana"
                                else: _msg_franja = "sigue ganando"
                            elif _dif_desp == 0: _msg_franja = "le empatan"
                            else: _msg_franja = "le remontan y pierde"
                        elif _dif_antes == 0:
                            if _dif_desp > 0: _msg_franja = "se adelanta y gana"
                            elif _dif_desp == 0: _msg_franja = "todo igual, sigue empate"
                            else: _msg_franja = "empate y le remontan y pierde"
                        else:
                            if _dif_desp > 0: _msg_franja = "remonta y gana"
                            elif _dif_desp == 0: _msg_franja = "remonta y empata"
                            else:
                                if _dif_desp < _dif_antes: _msg_franja = "le aumentan derrota"
                                elif _dif_desp > _dif_antes: _msg_franja = "recorta pero sigue perdiendo"
                                else: _msg_franja = "sigue perdiendo"
                        _nota_franja_fix3 = f" <span style='color:#ffffff;font-size:9px;font-weight:900'>{_d_fix3}'-{_h_fix3}': {_m_antes}-{_r_antes} &gt; {_m_desp}-{_r_desp}({_msg_franja})</span>"
                    if tiene_en_rango:
                        inner=f"<span><span style='font-size:11px;font-weight:900'>{res_txt}</span> {_rem_txt}{_nota_franja_fix3}</span><br><span style='font-size:11px'>{h_txt}</span><br><span style='font-size:11px'>{a_txt}</span><br><span style='display:inline-block;margin:2px 0 0 18px;font-size:11px;font-weight:900'>{mins_txt}</span>"
                    else:
                        _h_gris = h_txt.replace("#FFFFFF", "#888888").replace("#00BFFF", "#888")
                        _a_gris = a_txt.replace("#FFFFFF", "#888888").replace("#00BFFF", "#888")
                        inner=f"<span><span style='font-size:11px;font-weight:900'>{res_txt}</span> {_rem_txt}</span><br><span style='font-size:11px'>{_h_gris}</span><br><span style='font-size:11px'>{_a_gris}</span><br><span style='display:inline-block;margin:2px 0 0 18px'></span>"
                    total_por_j[jn]=(inner, es_loc, badge, tiene_en_rango)
                except: continue
            jornadas_ord=sorted(total_por_j.keys(), reverse=True)
            todo_list=[]
            for jn in jornadas_ord:
                j_tag=f"<span style='color:#A020F0;font-weight:900'>J{jn}</span>"
                try:
                    inner, es_loc, badge, _coincide = total_por_j[jn]
                except:
                    inner, es_loc = total_por_j[jn]
                    badge = ""
                    _coincide = False
                _con_filtro_fix3 = (MIN_DESDE_FIX3 is not None or MIN_HASTA_FIX3 is not None or ambos_marcan_fix3 != "-")
                _fondo_j = "#110B65E4" if (_con_filtro_fix3 and _coincide) else "#000"
                todo_list.append(f"<div style='margin:4px 0;padding:5px 6px;background:{_fondo_j};border:1px solid #555;border-radius:6px'>{badge} {j_tag} {inner}</div>")
            todo_txt="".join(todo_list) if todo_list else "-"
            filt_show = filt_cnt if (MIN_DESDE_FIX3 is not None or MIN_HASTA_FIX3 is not None or ambos_marcan_fix3 != "-") else total
            _hay_filtro_fix3 = (MIN_DESDE_FIX3 is not None or MIN_HASTA_FIX3 is not None or ambos_marcan_fix3 != "-")
            _pct_fix3 = round(filt_show / total * 100, 1) if total else 0.0
            if _hay_filtro_fix3:
                linea_res2=f"{eq_j.upper()}: {filt_show}/{total} ({_pct_fix3:.1f}%)<br>{_mural_jorn(eq_j)}<br>{todo_txt}"
            else:
                linea_res2=f"{eq_j.upper()}: {filt_show}/{total}<br>{_mural_jorn(eq_j)}<br>{todo_txt}"
            bloques_html.append(linea_res2)
        for bloque in bloques_html:
            _b = bloque
            for _a, _n in [("#110B65E4", "#dbeafe"),
                           ("background:#000", "background:#fff"),
                           ("color:#e8e8e8", "color:#111"),
                           ("color:#FFFFFF", "color:#000"),
                           ("color:#ffffff", "color:#000"),
                           ("#888888", "#555555"),
                           ("color:#888;", "color:#555;"),
                           ("color:#888'", "color:#555'"),
                           ("#00BFFF", "#0077cc"),
                           ("#D0D0D0", "#000"),
                           ("#ffc0cb", "#c2185b"),
                           ("#e46060", "#d32f2f"),
                           ("#00c800", "#009000"),
                           ("border:1px solid #333", "border:1px solid #bbb"),
                           ("border:1px solid #555", "border:1px solid #bbb")]:
                _b = _b.replace(_a, _n)
            st.markdown(f"<div style='border:2px solid #0A2342; border-radius:10px; padding:10px; margin:14px 0; background:#fff; font-family:monospace; font-size:10px; color:#111; line-height:1.6;'>{_b}</div>", unsafe_allow_html=True)

        # --- BOTON COPIAR FIX3: resumen + resultados ---
        if True:
            import html as _html_fix3, re as _re_fix3
            try:
                _resumen_copy = _resumen_fix3
            except:
                _resumen_copy = f"FILTROS FIX3 | LIGA={liga_j_sel} | EQUIPOS={eqs_j} | GOLES_PARTE={goles_parte2} | MIN {min_desde_raw_fix3}-{min_hasta_raw_fix3}"
            def _strip_fix3(s):
                s = s.replace('</div>', '\n').replace('<br>', '\n').replace('<br/>','\n').replace('<br />','\n')
                return _re_fix3.sub(r'<[^>]+>', '', s).replace('&nbsp;',' ').strip()
            _bloques_clean = "\n\n".join([_strip_fix3(b) for b in bloques_html]) if bloques_html else "SIN DATOS FIX3"
            _texto_final_fix3 = _resumen_copy + "\n\n" + _bloques_clean
            _safe_fix3 = _html_fix3.escape(_texto_final_fix3)
            import streamlit.components.v1 as components
            components.html(f"""
            <textarea id="txt_fix3" style="position:absolute;left:-9999px;top:-9999px;">{_safe_fix3}</textarea>
            <button onclick="navigator.clipboard.writeText(document.getElementById('txt_fix3').value).then(()=>{{let b=document.getElementById('btn_fix3_copy'); b.innerText='✓ COPIADO FIX3'; b.style.background='#0f8105'; setTimeout(()=>{{b.innerText=' COPIAR JORNADAS FIX3'; b.style.background='#A020F0'}},1200)}})"
            id="btn_fix3_copy"
            style="width:100%;background:#A020F0;color:white;border:none;border-radius:6px;padding:12px;font-weight:900;cursor:pointer;margin-top:10px;">
             COPIAR JORNADAS FIX3
            </button>
            """, height=55, scrolling=False)
#
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################

_fix_live_mem = {}
with st.expander("LIVE - EMPATE ROTO 80-90 / 85-90 / 90'", expanded=False):
    @st.cache_data(show_spinner=False)
    def cargar_base_live_roto():
        df_live = pd.DataFrame()
        for name in ["live_empate_roto.parquet"]:
            for base in [pathlib.Path(name), pathlib.Path(__file__).parent.resolve()/name, pathlib.Path("/mnt/data")/name]:
                if base.exists():
                    try:
                        df_live = pd.read_parquet(base)
                        break
                    except:
                        pass
            if not df_live.empty:
                break
        if df_live.empty:
            for name in ["live_empate_roto.csv"]:
                for base in [pathlib.Path(name), pathlib.Path(__file__).parent.resolve()/name, pathlib.Path("/mnt/data")/name]:
                    if base.exists():
                        try:
                            df_live = pd.read_csv(base, on_bad_lines='skip')
                            break
                        except:
                            pass
                if not df_live.empty:
                    break
        if not df_live.empty:
            df_live['Date_parsed'] = pd.to_datetime(df_live['fecha'], dayfirst=True, errors='coerce')
            for c in ["empate_80", "empate_85", "empate_90", "rompe_80_90", "rompe_85_90", "rompe_90", "n_no_rompe_80_90", "n_no_rompe_85_90", "n_no_rompe_90", "tiene_no_rompe_80_90", "tiene_no_rompe_85_90", "tiene_no_rompe_90", "min_no_rompe_80_90", "min_no_rompe_85_90", "min_no_rompe_90"]:
                if c in df_live.columns:
                    df_live[c] = pd.to_numeric(df_live[c], errors='coerce').fillna(0).astype(int)
        return df_live

    df_live = cargar_base_live_roto()
    if df_live.empty:
        st.caption("Sin live_empate_roto.parquet - ejecuta primero Crear-Live-Empate-Roto.py")
    else:
        ligas_live = ["TODAS"] + sorted(df_live['liga'].dropna().astype(str).unique().tolist())
        liga_live_sel = st.selectbox("LIGA LIVE", ligas_live, key="liga_live_sel")
        df_ll = df_live if liga_live_sel == "TODAS" else df_live[df_live['liga'].astype(str) == liga_live_sel]
        franja_live = st.selectbox("FRANJA LIVE", ["80-90", "85-90", "90'"], index=0, key="franja_live_sel")
        modo_live = st.selectbox("MODO LIVE", ["ROMPE EMPATE", "TODOS LOS GOLES"], index=0, key="modo_live_sel")
        _es_todos_live = "todos" in str(modo_live).lower()
        if franja_live == "80-90":
            _c_tiene_nr, _c_n_nr, _c_min_nr, _c_eq_nr, _c_ant_nr, _c_des_nr = "tiene_no_rompe_80_90", "n_no_rompe_80_90", "min_no_rompe_80_90", "equipo_no_rompe_80_90", "marcador_antes_no_rompe_80_90", "marcador_despues_no_rompe_80_90"
        elif franja_live == "85-90":
            _c_tiene_nr, _c_n_nr, _c_min_nr, _c_eq_nr, _c_ant_nr, _c_des_nr = "tiene_no_rompe_85_90", "n_no_rompe_85_90", "min_no_rompe_85_90", "equipo_no_rompe_85_90", "marcador_antes_no_rompe_85_90", "marcador_despues_no_rompe_85_90"
        else:
            _c_tiene_nr, _c_n_nr, _c_min_nr, _c_eq_nr, _c_ant_nr, _c_des_nr = "tiene_no_rompe_90", "n_no_rompe_90", "min_no_rompe_90", "equipo_no_rompe_90", "marcador_antes_no_rompe_90", "marcador_despues_no_rompe_90"
        if franja_live == "80-90":
            _c_emp, _c_rom, _c_min, _c_eq, _c_ant, _c_des, _c_marc = "empate_80", "rompe_80_90", "min_roto_80_90", "equipo_rompe_80_90", "marcador_antes_80_90", "marcador_despues_80_90", "marcador_80"
            _d_live, _h_live = 80, 90
        elif franja_live == "85-90":
            _c_emp, _c_rom, _c_min, _c_eq, _c_ant, _c_des, _c_marc = "empate_85", "rompe_85_90", "min_roto_85_90", "equipo_rompe_85_90", "marcador_antes_85_90", "marcador_despues_85_90", "marcador_85"
            _d_live, _h_live = 85, 90
        else:
            _c_emp, _c_rom, _c_min, _c_eq, _c_ant, _c_des, _c_marc = "empate_90", "rompe_90", "min_roto_90", "equipo_rompe_90", "marcador_antes_90", "marcador_despues_90", "marcador_90"
            _d_live, _h_live = 90, 999
        # RESUMEN GLOBAL DE LA FRANJA - sale del parquet, no esta escrito a mano
        if _es_todos_live:
            _tot_emp_live = len(df_ll)
            _tot_rom_live = int((((df_ll[_c_rom] == 1) | (df_ll[_c_tiene_nr] == 1)).sum())) if _c_rom in df_ll.columns and _c_tiene_nr in df_ll.columns else 0
            _tot_goles_nr = int(df_ll[_c_rom].sum() + df_ll[_c_n_nr].sum()) if _c_rom in df_ll.columns and _c_n_nr in df_ll.columns else 0
            _pct_live = round(_tot_rom_live / _tot_emp_live * 100, 1) if _tot_emp_live else 0.0
            _resumen_live = f"LIVE TODOS LOS GOLES | LIGA=[{liga_live_sel}] | FRANJA={franja_live} | PARTIDOS={_tot_emp_live} | CON_GOL={_tot_rom_live} ({_pct_live:.1f}%) | GOLES={_tot_goles_nr}"
        else:
            _tot_emp_live = int(df_ll[_c_emp].sum()) if _c_emp in df_ll.columns else 0
            _tot_rom_live = int(df_ll[_c_rom].sum()) if _c_rom in df_ll.columns else 0
            _pct_live = round(_tot_rom_live / _tot_emp_live * 100, 1) if _tot_emp_live else 0.0
            _resumen_live = f"LIVE EMPATE ROTO | LIGA=[{liga_live_sel}] | FRANJA={franja_live} | EMPATE={_tot_emp_live} | ROMPEN={_tot_rom_live} ({_pct_live:.1f}%)"
        st.markdown(f"<div style='font-family:monospace;font-size:9px;color:#000;font-weight:900;background:#f0f0f0;border:1px solid #0A2342;border-radius:6px;padding:6px 8px;margin:8px 0;white-space:pre-wrap;word-break:break-word;'>{_resumen_live}</div>", unsafe_allow_html=True)
        equipos_live = sorted(pd.concat([df_ll['local'], df_ll['visitante']]).dropna().astype(str).unique().tolist())
        eqs_live = st.multiselect("EQUIPOS LIVE", equipos_live, default=[], key="eq_live", placeholder="Elige 1 o varios")
        if not eqs_live:
            st.caption("Selecciona equipo(s)")
        bloques_live = []
        for eq_live in eqs_live:
            up_live = eq_live.upper().strip()
            df_team_live = df_ll[(df_ll['local'].astype(str).str.upper().str.strip() == up_live) | (df_ll['visitante'].astype(str).str.upper().str.strip() == up_live)].copy()
            _j_nums_live = []
            for _jj in df_team_live['jornada'].astype(str).tolist():
                _dd = "".join([ch for ch in _jj if ch.isdigit()])
                if _dd:
                    _j_nums_live.append(int(_dd))
            _jugados_live = len(df_team_live)
            _ult_j_live = max(_j_nums_live) if _j_nums_live else 0
            _prim_j_live = min(_j_nums_live) if _j_nums_live else 0
            if _es_todos_live:
                df_emp_live = df_team_live.copy()
                df_rom_live = df_team_live[(df_team_live[_c_rom] == 1) | (df_team_live[_c_tiene_nr] == 1)].copy()
            else:
                df_emp_live = df_team_live[df_team_live[_c_emp] == 1].copy()
                df_rom_live = df_emp_live[df_emp_live[_c_rom] == 1].copy()
            df_rom_live = df_rom_live.sort_values('Date_parsed', ascending=False).reset_index(drop=True)
            total_emp_eq = len(df_emp_live)
            total_rom_eq = len(df_rom_live)
            pct_eq = round(total_rom_eq / total_emp_eq * 100, 1) if total_emp_eq else 0.0
            todo_live = []
            for rr in df_rom_live.to_dict('records'):
                try:
                    h_team = str(rr.get('local', '')).strip()
                    a_team = str(rr.get('visitante', '')).strip()
                    es_loc = (h_team.upper().strip() == up_live)
                    jn = str(rr.get('jornada', '')).strip()
                    try:
                        _fin = str(rr.get('marcador_final', '')).split('-')
                        hg = int(float(_fin[0])); ag = int(float(_fin[1]))
                    except:
                        hg, ag = 0, 0
                    _min_roto = str(rr.get(_c_min, '')).strip()
                    _eq_rompe = str(rr.get(_c_eq, '')).strip()
                    _ant = str(rr.get(_c_ant, '')).strip()
                    _des = str(rr.get(_c_des, '')).strip()
                    _marc_inicio = str(rr.get(_c_marc, '')).strip()
                    # Nota de franja - mismo estilo blanco que FIX3
                    if franja_live == "90'":
                        _etiqueta_franja = "90'"
                    else:
                        _etiqueta_franja = f"{_d_live}'-{_h_live}'"
                    if _es_todos_live:
                        _m_rom = int(rr.get(_c_min, 0) or 0)
                        _m_nr = int(rr.get(_c_min_nr, 0) or 0)
                        if _m_rom > 0 and (_m_nr == 0 or _m_rom < _m_nr):
                            _palabra_live = "rompe"
                        elif _m_nr > 0:
                            _palabra_live = "gol"
                            _min_roto = str(rr.get(_c_min_nr, '')).strip()
                            _eq_rompe = str(rr.get(_c_eq_nr, '')).strip()
                            _ant = str(rr.get(_c_ant_nr, '')).strip()
                            _des = str(rr.get(_c_des_nr, '')).strip()
                        else:
                            _palabra_live = "gol"
                    else:
                        _palabra_live = "rompe"
                    _nota_live = f" <span style='color:#ffffff;font-size:9px;font-weight:900'>{_etiqueta_franja}: {_ant} &gt; {_des} - {_palabra_live} {_eq_rompe} {_min_roto}'</span>"
                    if es_loc:
                        h_txt = f"<span style='color:#FFFFFF;font-weight:900;'>{h_team}</span>"
                        a_txt = f"<span style='color:#888888;font-weight:700'>{a_team}</span>"
                        _c_h = "#00c800" if hg > 0 else "#888"
                        _c_a = "#ff2a2a" if ag > 0 else "#888"
                        letra = "G" if hg > ag else "E" if hg == ag else "P"
                    else:
                        h_txt = f"<span style='color:#888888;font-weight:700'>{h_team}</span>"
                        a_txt = f"<span style='color:#FFFFFF;font-weight:900;'>{a_team}</span>"
                        _c_h = "#ff2a2a" if hg > 0 else "#888"
                        _c_a = "#00c800" if ag > 0 else "#888"
                        letra = "G" if ag > hg else "E" if ag == hg else "P"
                    res_txt = f"[<span style='color:{_c_h};font-weight:900'>{hg}</span>-<span style='color:{_c_a};font-weight:900'>{ag}</span>]"
                    badge = "<span style='background:#00c800;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>G</span>" if letra == "G" else "<span style='background:#ffcc00;color:#000;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>E</span>" if letra == "E" else "<span style='background:#ff2a2a;color:#fff;padding:0 4px;border-radius:3px;font-size:9px;font-weight:900'>P</span>"
                    j_tag = f"<span style='color:#A020F0;font-weight:900'>{jn}</span>" if jn else ""
                    inner = f"<span><span style='font-size:11px;font-weight:900'>{res_txt}</span>{_nota_live}</span><br><span style='font-size:11px'>{h_txt}</span><br><span style='font-size:11px'>{a_txt}</span>"
                    todo_live.append(f"<div style='margin:4px 0;padding:5px 6px;background:#110B65E4;border:1px solid #555;border-radius:6px'>{badge} {j_tag} {inner}</div>")
                except:
                    continue
            todo_txt_live = "".join(todo_live) if todo_live else "-"
            linea_live = f"{eq_live.upper()}: {total_rom_eq}/{total_emp_eq} ({pct_eq:.1f}%) | jugados={_jugados_live} | jornadas j{_prim_j_live}-j{_ult_j_live}<br><br>{todo_txt_live}"
            bloques_live.append(linea_live)
        for bloque in bloques_live:
            st.markdown(f"<div style='border:2px solid #0A2342; border-radius:10px; padding:10px; margin:14px 0; background:#000; box-shadow:0 0 6px #000; font-family:monospace; font-size:10px; color:#e8e8e8; line-height:1.6;'>{bloque}</div>", unsafe_allow_html=True)
        if True:
            import html as _html_live, re as _re_live
            def _strip_live(s):
                s = s.replace('</div>', '\n').replace('<br>', '\n').replace('<br/>', '\n').replace('<br />', '\n')
                return _re_live.sub(r'<[^>]+>', '', s).replace('&nbsp;', ' ').strip()
            _bloques_clean_live = "\n\n".join([_strip_live(b) for b in bloques_live]) if bloques_live else "SIN DATOS LIVE"
            _texto_final_live = _resumen_live + "\n\n" + _bloques_clean_live
            _safe_live = _html_live.escape(_texto_final_live)
            import streamlit.components.v1 as components
            components.html(f"""
            <textarea id="txt_live" style="position:absolute;left:-9999px;top:-9999px;">{_safe_live}</textarea>
            <button onclick="navigator.clipboard.writeText(document.getElementById('txt_live').value).then(()=>{{let b=document.getElementById('btn_live_copy'); b.innerText='✓ COPIADO LIVE'; b.style.background='#0f8105'; setTimeout(()=>{{b.innerText=' COPIAR LIVE EMPATE ROTO'; b.style.background='#A020F0'}},1200)}})"
            id="btn_live_copy"
            style="width:100%;background:#A020F0;color:white;border:none;border-radius:6px;padding:12px;font-weight:900;cursor:pointer;margin-top:10px;">
             COPIAR LIVE EMPATE ROTO
            </button>
            """, height=55, scrolling=False)

################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
####################################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
####################################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
####################################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
####################################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
####################################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
####################################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO#################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
##################
################################################################### CLONADO
#
###############
###############
###############
###############
###############
###############
###########################################################################
###############
###############
###############
###############
###############
###############
###############
###############
###############
###########################################################################
###############
###############
###############
###############
###############
###############
########
# 
# 
# 
####################################
###############
###############
###############
###############
###############
###############
###############
###############
###############
###########################################################################
###############
###############
###############
###############
###############
###############
###############
####################################### ##################################################### #####################################################
##################################################### ##################################################### ##################################################### #####################################################
with st.expander("CRUCE ESTATS EQUIPOS", expanded=False):
    
    
    import pathlib

    @st.cache_data(show_spinner=False)
    def cargar_base_cruce():
        def _find(name):
            for b in [pathlib.Path(name), pathlib.Path(__file__).parent.resolve() / name, pathlib.Path("/mnt/data") / name]:
                if b.exists():
                    return b
            return None
        dfs = []
        p = _find("base_partidos.parquet")
        if p:
            try: dfs.append(pd.read_parquet(p))
            except: pass
        if not dfs:
            return pd.DataFrame()
        df_all = pd.concat(dfs, ignore_index=True)
        if 'fixture_id' in df_all.columns:
            df_all = df_all.drop_duplicates(subset=['fixture_id'], keep='last')
        # Normalizar numericos una sola vez
        for c in ['FTHG','FTAG','HTHG','HTAG','HC','AC','HY','AY','HST','AST','HS','AS','HF','AF','HR','AR']:
            if c in df_all.columns:
                df_all[c] = pd.to_numeric(df_all[c], errors='coerce').fillna(0)
            else:
                df_all[c] = 0
        df_all['HomeNorm'] = df_all['HomeTeam'].astype(str).str.upper().str.strip()
        df_all['AwayNorm'] = df_all['AwayTeam'].astype(str).str.upper().str.strip()
        df_all['Date'] = pd.to_datetime(df_all['Date'], dayfirst=True, errors='coerce')
        return df_all

    df_cruce = cargar_base_cruce()

    @st.cache_data
    def cargar_goles_cruce():
        ev_c = {}
        dg = []
        for name in ["base_goles.parquet"]:
            try:
                dg = pd.read_parquet(name)
            except:
                dg = []
            if len(dg) > 0:
                break
        if len(dg) == 0 or 'fixture_id' not in dg.columns:
            return ev_c
        dg = dg.copy()
        dg['fid_str'] = dg['fixture_id'].astype(str).str.split('.').str[0]
        dg['m'] = pd.to_numeric(dg['minuto'].astype(str).str.extract(r'(\d+)')[0], errors='coerce').fillna(0).astype(int)
        _goleadores_c = dg['goleador'].astype(str).tolist() if 'goleador' in dg.columns else [''] * len(dg)
        for _fid, _mm, _tm, _tp, _gl in zip(dg['fid_str'].tolist(), dg['m'].tolist(), dg['equipo'].astype(str).tolist(), dg['tipo'].astype(str).tolist(), _goleadores_c):
            if _fid not in ev_c:
                ev_c[_fid] = []
            ev_c[_fid].append({'m': int(_mm), 'team': _tm, 'tipo': _tp, 'goleador': _gl})
        for _fid in ev_c:
            ev_c[_fid].sort(key=lambda x: x.get('m', 0))
        return ev_c

    ev_cruce = cargar_goles_cruce()

    if df_cruce.empty:
        st.caption("Sin base de partidos")
    else:
        # --- ROMPE PATRON GLOBAL: lo que imprime el 19, dentro del bloque ---
        @st.cache_data(show_spinner=False)
        def _cargar_rompe_global():
            _out = {}
            _raices = [pathlib.Path.cwd(), pathlib.Path(__file__).parent.resolve()]
            _raices += list(pathlib.Path(__file__).parent.resolve().parents)[:3]
            for _nom in ["Rompe-Patron-Detalle", "Rompe-Patron-Equipo"]:
                for _ext in [".parquet", ".csv"]:
                    _candidatos = []
                    for _r in _raices:
                        _candidatos.append(_r / (_nom + _ext))
                        try:
                            _candidatos += list(_r.glob("*/" + _nom + _ext))
                        except:
                            pass
                    for _b in _candidatos:
                        if _b.exists():
                            try:
                                _out[_nom] = pd.read_parquet(_b) if _ext == ".parquet" else pd.read_csv(_b)
                            except:
                                pass
                            break
                    if _nom in _out:
                        break
            return _out
        _rompe_g = _cargar_rompe_global()
        with st.expander("⚠ ROMPE PATRÓN GLOBAL (script 19)", expanded=False):
            _det_g = _rompe_g.get("Rompe-Patron-Detalle", pd.DataFrame())
            _eq_g = _rompe_g.get("Rompe-Patron-Equipo", pd.DataFrame())
            if _det_g.empty:
                st.caption("Sin Rompe-Patron-Detalle.parquet, ejecuta python 19-Rompe-Patron.py")
            else:
                st.markdown(f"<div style='font-family:monospace;font-size:11px;background:#fff3cd;color:#000;border:1px solid #000;border-radius:8px;padding:8px;line-height:1.6'><b>Patrones fuertes revisados: {len(_det_g)} | roturas: {int(_det_g['Roto'].sum())} ({_det_g['Roto'].mean()*100:.1f}%)</b></div>", unsafe_allow_html=True)
                _tabla_g = (_det_g.groupby(["Patron", "Suele"]).agg(n=("Roto", "size"), pct_roto=("Roto", lambda s: round(s.mean()*100, 1))).reset_index().sort_values("n", ascending=False))
                _filas_g = ""
                for _, _r in _tabla_g.iterrows():
                    _col = "#00c853" if _r["pct_roto"] < 30 else "#ffd600" if _r["pct_roto"] < 45 else "#ff5252"
                    _filas_g += f"<tr style='border-bottom:1px solid #D9D9D9'><td style='padding:3px 6px;font-weight:900'>{_r['Patron']}</td><td style='padding:3px 6px;text-align:center'>suele {_r['Suele']}</td><td style='padding:3px 6px;text-align:center'>{int(_r['n'])}</td><td style='padding:3px 6px;text-align:center'><span style='background:{_col};color:#000;font-weight:900;padding:1px 6px;border-radius:3px'>{_r['pct_roto']:.1f}% roto</span></td></tr>"
                st.markdown(f"<div style='font-family:monospace;font-size:11px;background:#fff;color:#000;border:1px solid #000;border-radius:8px;padding:6px;overflow-x:auto'><table style='width:100%;border-collapse:collapse'><tr style='background:#0A2342;color:#fff'><th style='padding:4px 6px;text-align:left'>PATRÓN</th><th></th><th>n</th><th>% ROTO</th></tr>{_filas_g}</table></div>", unsafe_allow_html=True)
#

        ligas_cruce = ["TODAS"] + sorted(df_cruce['League'].dropna().astype(str).unique().tolist())
        c_lc1, c_lc2 = st.columns([1, 1])
        with c_lc1:
            liga_cruce_sel = st.selectbox("LIGA CRUCE", ligas_cruce, key="liga_cruce_v1")
        df_lc = df_cruce if liga_cruce_sel == "TODAS" else df_cruce[df_cruce['League'].astype(str) == liga_cruce_sel]

        equipos_cruce = sorted(pd.concat([df_lc['HomeTeam'], df_lc['AwayTeam']]).dropna().astype(str).unique().tolist())
        cond_cruce = "Todos"
        c_ec1, c_ec2 = st.columns([2, 2])
        with c_ec1:
            eqA_cruce = st.selectbox("EQUIPO A (LOCAL)", ["-"] + equipos_cruce, key="eqA_cruce_v1")
        with c_ec2:
            eqB_cruce = st.selectbox("EQUIPO B (VISITANTE)", ["-"] + [e for e in equipos_cruce if e != eqA_cruce], key="eqB_cruce_v1")
        _hueco_copiar_todo = st.empty()

        # ---------- CALCULO ----------
        def stats_equipo(df_base, equipo):
            up = str(equipo).upper().strip()
            if cond_cruce == "Local":
                d = df_base[df_base['HomeNorm'] == up].copy()
            elif cond_cruce == "Visitante":
                d = df_base[df_base['AwayNorm'] == up].copy()
            else:
                d = df_base[(df_base['HomeNorm'] == up) | (df_base['AwayNorm'] == up)].copy()
            n = len(d)
            if n == 0:
                return None, d
            # GF / GC desde el punto de vista del equipo
            es_local = (d['HomeNorm'] == up)
            d['GF'] = np.where(es_local, d['FTHG'], d['FTAG'])
            d['GC'] = np.where(es_local, d['FTAG'], d['FTHG'])
            d['GF_HT'] = np.where(es_local, d['HTHG'], d['HTAG'])
            d['GC_HT'] = np.where(es_local, d['HTAG'], d['HTHG'])
            d['GF_2P'] = d['GF'] - d['GF_HT']
            d['GC_2P'] = d['GC'] - d['GC_HT']
            d['TOT'] = d['FTHG'] + d['FTAG']
            d['TOT_HT'] = d['HTHG'] + d['HTAG']
            d['TOT_2P'] = d['TOT'] - d['TOT_HT']
            # Stats rival-independientes: totales del partido
            d['TOT_C'] = d['HC'] + d['AC']
            d['TOT_Y'] = d['HY'] + d['AY']
            d['TOT_SOT'] = d['HST'] + d['AST']
            d['TOT_S'] = d['HS'] + d['AS']
            d['TOT_F'] = d['HF'] + d['AF']
            # Stats propias
            d['C_PROP'] = np.where(es_local, d['HC'], d['AC'])
            d['Y_PROP'] = np.where(es_local, d['HY'], d['AY'])
            d['SOT_PROP'] = np.where(es_local, d['HST'], d['AST'])
            d['S_PROP'] = np.where(es_local, d['HS'], d['AS'])
            d['F_PROP'] = np.where(es_local, d['HF'], d['AF'])

            def pct(mask):
                return round(float(mask.mean() * 100), 1) if n else 0.0
            def avg(col):
                return round(float(d[col].mean()), 2) if n else 0.0
            def pct_over(col, linea):
                return pct(d[col] > linea)
            def pct_under(col, linea):
                return pct(d[col] < linea)

            s = {}
            s['n'] = n
            s['n_local'] = int(es_local.sum())
            s['n_visit'] = int(n - es_local.sum())
            s['G'] = int((d['GF'] > d['GC']).sum())
            s['E'] = int((d['GF'] == d['GC']).sum())
            s['P'] = int((d['GF'] < d['GC']).sum())
            s['G_%'] = pct(d['GF'] > d['GC'])
            s['E_%'] = pct(d['GF'] == d['GC'])
            s['P_%'] = pct(d['GF'] < d['GC'])
            # HT G/E/P
            s['HT_G'] = int((d['GF_HT'] > d['GC_HT']).sum())
            s['HT_E'] = int((d['GF_HT'] == d['GC_HT']).sum())
            s['HT_P'] = int((d['GF_HT'] < d['GC_HT']).sum())
            s['HT_G_%'] = pct(d['GF_HT'] > d['GC_HT'])
            s['HT_E_%'] = pct(d['GF_HT'] == d['GC_HT'])
            s['HT_P_%'] = pct(d['GF_HT'] < d['GC_HT'])
            # BTTS
            s['BTTS_SI'] = int(((d['FTHG'] > 0) & (d['FTAG'] > 0)).sum())
            s['BTTS_SI_%'] = pct((d['FTHG'] > 0) & (d['FTAG'] > 0))
            s['BTTS_NO_%'] = round(100 - s['BTTS_SI_%'], 1)
            # Over / Under FT
            for linea, tag in [(1.5, '15'), (2.5, '25'), (3.5, '35')]:
                s[f'Over{tag}'] = int((d['TOT'] > linea).sum())
                s[f'Over{tag}_%'] = pct_over('TOT', linea)
                s[f'Under{tag}_%'] = pct_under('TOT', linea)
            s['Over25_BTTS'] = int(((d['TOT'] > 2.5) & (d['FTHG'] > 0) & (d['FTAG'] > 0)).sum())
            s['Over25_BTTS_%'] = pct((d['TOT'] > 2.5) & (d['FTHG'] > 0) & (d['FTAG'] > 0))
            # HT Over 0.5
            s['HT_Over05'] = int((d['TOT_HT'] > 0.5).sum())
            s['HT_Over05_%'] = pct_over('TOT_HT', 0.5)
            _ht_loc = d[es_local]['TOT_HT']
            _ht_vis = d[~es_local]['TOT_HT']
            s['HT_Over05_L_%'] = round(float((_ht_loc > 0.5).mean() * 100), 1) if len(_ht_loc) else 0.0
            s['HT_Over05_V_%'] = round(float((_ht_vis > 0.5).mean() * 100), 1) if len(_ht_vis) else 0.0
            s['HT_Under05_%'] = pct_under('TOT_HT', 0.5)
            # Goles 2a parte 2+
            s['Goles2P_2+'] = int((d['TOT_2P'] >= 2).sum())
            s['Goles2P_2+_%'] = pct(d['TOT_2P'] >= 2)
            s['Goles2P_1+_%'] = pct(d['TOT_2P'] >= 1)
            # HT 0-0 -> Over 1.5 2a
            mask_ht00 = (d['TOT_HT'] == 0)
            n_ht00 = int(mask_ht00.sum())
            s['HT00_n'] = n_ht00
            if n_ht00 > 0:
                sub = d[mask_ht00]
                s['HT00_Over15_2P'] = int((sub['TOT_2P'] > 1.5).sum())
                s['HT00_Over15_2P_%'] = round(float((sub['TOT_2P'] > 1.5).mean() * 100), 1)
                s['HT00_Over05_2P_%'] = round(float((sub['TOT_2P'] > 0.5).mean() * 100), 1)
            else:
                s['HT00_Over15_2P'] = 0
                s['HT00_Over15_2P_%'] = 0.0
                s['HT00_Over05_2P_%'] = 0.0
            # Medias
            s['GF_avg'] = avg('GF')
            s['GC_avg'] = avg('GC')
            s['TOT_avg'] = avg('TOT')
            s['HT_avg'] = avg('TOT_HT')
            s['2P_avg'] = avg('TOT_2P')
            # Corners / Amarillas / Tiros / Faltas - partido total + propio
            for col_tot, col_prop, tag in [('TOT_C','C_PROP','Corners'), ('TOT_Y','Y_PROP','Amarillas'), ('TOT_SOT','SOT_PROP','TirosPuerta'), ('TOT_S','S_PROP','Tiros'), ('TOT_F','F_PROP','Faltas')]:
                s[f'{tag}_tot_avg'] = avg(col_tot)
                s[f'{tag}_prop_avg'] = avg(col_prop)
                # Over / Under tipicos
                linea = {'Corners': 9.5, 'Amarillas': 4.5, 'TirosPuerta': 8.5, 'Tiros': 24.5, 'Faltas': 24.5}[tag]
                s[f'{tag}_Over_%'] = pct_over(col_tot, linea)
                s[f'{tag}_Under_%'] = pct_under(col_tot, linea)
            return s, d

        if eqA_cruce != "-" and eqB_cruce != "-":
            sA, dA = stats_equipo(df_lc, eqA_cruce)
            sB, dB = stats_equipo(df_lc, eqB_cruce)
            _sa_loc, _ = stats_equipo(df_lc[df_lc['HomeNorm'] == eqA_cruce.upper().strip()], eqA_cruce)
            _sa_vis, _ = stats_equipo(df_lc[df_lc['AwayNorm'] == eqA_cruce.upper().strip()], eqA_cruce)
            _sb_loc, _ = stats_equipo(df_lc[df_lc['HomeNorm'] == eqB_cruce.upper().strip()], eqB_cruce)
            _sb_vis, _ = stats_equipo(df_lc[df_lc['AwayNorm'] == eqB_cruce.upper().strip()], eqB_cruce)
            for _k in list(sA.keys()):
                sA[_k + '_L'] = _sa_loc.get(_k, '-')
                sA[_k + '_V'] = _sa_vis.get(_k, '-')
            for _k in list(sB.keys()):
                sB[_k + '_L'] = _sb_loc.get(_k, '-')
                sB[_k + '_V'] = _sb_vis.get(_k, '-')

            if sA is None or sB is None:
                st.info(f"Sin historial: A={sA is None} B={sB is None} en {liga_cruce_sel} / {cond_cruce}")
            else:
                _hueco_coins = st.empty()
                _hueco_liga = st.container()
                def _clas_equipo(_eq):
                    try:
                        _d = df_lc[(df_lc['HomeNorm'] == _eq.upper().strip()) | (df_lc['AwayNorm'] == _eq.upper().strip())].sort_values('Date')
                        if _d.empty:
                            return ""
                        _r = _d.iloc[-1]
                        if _r['HomeNorm'] == _eq.upper().strip():
                            return f"{int(float(_r['HomeClasPos']))}º ({int(float(_r['HomeClasPts']))}pts)"
                        return f"{int(float(_r['AwayClasPos']))}º ({int(float(_r['AwayClasPts']))}pts)"
                    except:
                        return ""
                st.markdown(f"<div style='font-family:monospace;font-size:14px;font-weight:900;background:#fff;color:#000;border:1px solid #000;border-radius:8px;padding:8px;margin:6px 0;text-align:center'>{_clas_equipo(eqA_cruce)} {eqA_cruce} vs {eqB_cruce} {_clas_equipo(eqB_cruce)}</div>", unsafe_allow_html=True)
                # --- CRUCE COMBINADO: A en casa + B fuera (el escenario real del partido) ---
                # Si cond = Todos, el cruce usa A Local + B Visitante. Si cond = Local/Visitante, usa esa condicion para ambos.
                if cond_cruce == "Todos":
                    dfA_loc = df_lc[df_lc['HomeNorm'] == eqA_cruce.upper().strip()]
                    dfB_vis = df_lc[df_lc['AwayNorm'] == eqB_cruce.upper().strip()]
                    # Calculo manual rapido para el cruce: media de goles totales del partido en esos contextos
                    def _tot_avg(df_sub):
                        if len(df_sub) == 0: return 0.0
                        return round(float((df_sub['FTHG'] + df_sub['FTAG']).mean()), 2)
                    def _btts_pct(df_sub):
                        if len(df_sub) == 0: return 0.0
                        return round(float((((df_sub['FTHG'] > 0) & (df_sub['FTAG'] > 0)).mean()) * 100), 1)
                    def _over_pct(df_sub, linea):
                        if len(df_sub) == 0: return 0.0
                        return round(float((((df_sub['FTHG'] + df_sub['FTAG']) > linea).mean()) * 100), 1)
                    cruce_tot_avg = round((_tot_avg(dfA_loc) + _tot_avg(dfB_vis)) / 2, 2) if len(dfA_loc) and len(dfB_vis) else 0.0
                    cruce_btts = round((_btts_pct(dfA_loc) + _btts_pct(dfB_vis)) / 2, 1) if len(dfA_loc) and len(dfB_vis) else 0.0
                    cruce_over25 = round((_over_pct(dfA_loc, 2.5) + _over_pct(dfB_vis, 2.5)) / 2, 1) if len(dfA_loc) and len(dfB_vis) else 0.0
                    cruce_over15 = round((_over_pct(dfA_loc, 1.5) + _over_pct(dfB_vis, 1.5)) / 2, 1) if len(dfA_loc) and len(dfB_vis) else 0.0
                    cruce_ht05 = 0.0
                    if len(dfA_loc) and len(dfB_vis):
                        htA = round(float((((dfA_loc['HTHG'] + dfA_loc['HTAG']) > 0.5).mean()) * 100), 1)
                        htB = round(float((((dfB_vis['HTHG'] + dfB_vis['HTAG']) > 0.5).mean()) * 100), 1)
                        cruce_ht05 = round((htA + htB) / 2, 1)
                    st.markdown(f"<div style='font-family:monospace;font-size:11px;font-weight:900;background:#0A2342;color:#fff;padding:6px 8px;border-radius:6px;margin:6px 0'>CRUCE REAL: {eqA_cruce} (Local {len(dfA_loc)}) + {eqB_cruce} (Visitante {len(dfB_vis)}) | Media goles/partido cruce: {cruce_tot_avg} | BTTS SI cruce: {cruce_btts}% | Over 1.5 cruce: {cruce_over15}% | Over 2.5 cruce: {cruce_over25}% | HT Over 0.5 cruce: {cruce_ht05}%</div>", unsafe_allow_html=True)

                # --- INDICADOR 2o GOL HT LIVE (lee Estadisticas-Live-HT.parquet) ---
                import math as _math_live
                @st.cache_data(show_spinner=False)
                def _cargar_live_ht():
                    for _b in [pathlib.Path("Estadisticas-Live-HT.parquet"), pathlib.Path(__file__).parent.resolve() / "Estadisticas-Live-HT.parquet"]:
                        if _b.exists():
                            try:
                                _d = pd.read_parquet(_b)
                                _d["Equipo_UP"] = _d["Equipo"].astype(str).str.upper().str.strip()
                                return _d.set_index("Equipo_UP").to_dict("index")
                            except:
                                pass
                    return {}
                _live_ht = _cargar_live_ht()
                @st.cache_data(show_spinner=False)
                def _cargar_equipos_ht():
                    for _b in [pathlib.Path("Estadisticas-Equipos-HT.parquet"), pathlib.Path(__file__).parent.resolve() / "Estadisticas-Equipos-HT.parquet"]:
                        if _b.exists():
                            try:
                                _d = pd.read_parquet(_b)
                                _d["Equipo_UP"] = _d["Equipo"].astype(str).str.upper().str.strip()
                                return _d.set_index("Equipo_UP").to_dict("index")
                            except:
                                pass
                    return {}
                _equipos_ht = _cargar_equipos_ht()
                _cl1, _cl2, _cl3 = st.columns([1, 1, 1])
                with _cl1:
                    _min1_live = st.number_input("⚽ Min 1er gol", 1, 45, 16, key="live_min1_ht")
                with _cl2:
                    _actual_live = st.number_input("⏱ Min actual", 1, 45, 33, key="live_actual_ht")
                with _cl3:
                    _quien_live = st.selectbox("Marcó primero", ["🏠 Local", "✈ Visitante"], key="live_quien_ht")
                if _actual_live >= _min1_live:
                    _dfA_live = df_lc[df_lc['HomeNorm'] == eqA_cruce.upper().strip()]
                    _dfB_live = df_lc[df_lc['AwayNorm'] == eqB_cruce.upper().strip()]
                    def _ms_live(_s):
                        return (float(_s.sum()) + 4 * 0.55) / (len(_s) + 4) if len(_s) else 0.55
                    _eA = _equipos_ht.get(eqA_cruce.upper().strip(), {})
                    _eB = _equipos_ht.get(eqB_cruce.upper().strip(), {})
                    _exp_live = (float(_eA.get("Atq_L", 0.64)) + float(_eB.get("Def_V", 0.64))) / 2 + (float(_eB.get("Atq_V", 0.64)) + float(_eA.get("Def_L", 0.64))) / 2
                    _p_eq_live = 1 - _math_live.exp(-_exp_live * ((46 - int(_actual_live)) / 46) ** 0.82 * 1.15)
                    _listas_live = [sorted([_e['m'] for _e in _evs if _e['m'] <= 45 and 'missed' not in str(_e.get('tipo', '')).lower()]) for _evs in ev_cruce.values()]
                    _listas_live = [_v for _v in _listas_live if _v]
                    def _hist_live(_vent):
                        _coh = [_v for _v in _listas_live if abs(_v[0] - _min1_live) <= _vent and (len(_v) == 1 or _v[1] > _actual_live)]
                        return (sum(1 for _v in _coh if len(_v) >= 2) / len(_coh), len(_coh)) if _coh else (None, 0)
                    _p_hist_live, _n_hist_live = _hist_live(5)
                    if _n_hist_live < 30:
                        _p_hist_live, _n_hist_live = _hist_live(10)
                    _rA_live = _live_ht.get(eqA_cruce.upper().strip(), {})
                    _rB_live = _live_ht.get(eqB_cruce.upper().strip(), {})
                    _kA_live = "L_marca" if _quien_live.startswith("🏠") else "L_encaja"
                    _kB_live = "V_encaja" if _quien_live.startswith("🏠") else "V_marca"
                    def _tasa_live(_r, _k):
                        return (float(_r.get(_k + "_otro", 0) or 0) + 4 * 0.52) / (float(_r.get(_k + "_n", 0) or 0) + 4)
                    _p_marca_live = (_tasa_live(_rA_live, _kA_live) + _tasa_live(_rB_live, _kB_live)) / 2
                    _p_live = _p_eq_live
                    _franja_live = "🔥 MUY GOLEADOR" if _exp_live >= 1.45 else "🟢 GOLEADOR" if _exp_live >= 1.30 else "⚪ NORMAL" if _exp_live >= 1.10 else "🟠 POCO GOLEADOR" if _exp_live >= 0.90 else "🔴 MUY CERRADO"
                    _p_live = min(0.99, max(0.01, _p_live))
                    _verd_live, _col_live = ("🔥 CAE CASI SEGURO", "#00e676") if _p_live >= 0.75 else ("🟢 MUY PROBABLE", "#00c853") if _p_live >= 0.65 else ("🟢 PINTA A QUE CAE", "#69f0ae") if _p_live >= 0.55 else ("🟡 50/50 ARRIESGADO", "#ffd600") if _p_live >= 0.45 else ("🟡 OJO, PUEDE CAER", "#ffea00") if _p_live >= 0.35 else ("🟠 DIFÍCIL", "#ff9100") if _p_live >= 0.25 else ("🔴 MUY DIFÍCIL", "#ff5252") if _p_live >= 0.15 else ("⛔ NO METER", "#ff2a2a")
                    _verd_live = _verd_live + " · " + _franja_live
                    _hist_txt_live = f"Hist {_p_hist_live*100:.0f}% (n={_n_hist_live}) | " if _p_hist_live is not None else ""
                    st.markdown(f"<div style='font-family:monospace;font-size:11px;background:#000;color:#e8e8e8;border:2px solid {_col_live};border-radius:8px;padding:8px;margin:6px 0;line-height:1.6'><b style='font-size:15px;color:{_col_live}'>⚽ 2º GOL HT: {_p_live*100:.0f}% {_verd_live}</b><br>{_hist_txt_live}Equipos gf/gc {_p_eq_live*100:.0f}% | Marca/encaja {_p_marca_live*100:.0f}% | Exp HT {_exp_live:.2f}</div>", unsafe_allow_html=True)
                # --- TABLA COMPARATIVA ---
                def fila(label, kA, kB, suf=""):
                    _out = ""
                    for _lab, _sk in [("", ""), (" local", "_L"), (" visitante", "_V")]:
                        va, vb = sA.get(kA + _sk, "-"), sB.get(kB + _sk, "-")
                        if suf != "%" and not (label == 'Jugados / Totales' and _lab == ""):
                            continue
                        if suf == "%":
                            try:
                                if float(va) <= 50 and float(vb) <= 50:
                                    continue
                            except:
                                continue
                        bA = ""
                        bB = ""
                        fuego = ""
                        try:
                            fa = float(va)
                            fb = float(vb)
                            if suf == "%" and fa >= 75 and fb >= 75:
                                fuego = "🔥 "
                            if suf == "%" and fa > 50 and fb > 50:
                                bA = "background:#00c853;color:#000;font-weight:900;padding:1px 6px;border-radius:3px"
                                bB = "background:#00c853;color:#000;font-weight:900;padding:1px 6px;border-radius:3px"
                            elif suf == "%" and fa > 50:
                                bA = "background:#D9D9D9;color:#000;font-weight:900;padding:1px 6px;border-radius:3px"
                            elif suf == "%" and fb > 50:
                                bB = "background:#D9D9D9;color:#000;font-weight:900;padding:1px 6px;border-radius:3px"
                        except:
                            bA = bB = ""
                        _out += f"<tr style='border-bottom:1px solid #D9D9D9'><td style='padding:3px 6px;font-weight:900'>{fuego}{label}{_lab}</td><td style='padding:3px 6px;text-align:center'><span style='{bA}'>{fuego}{va}{suf}</span></td><td style='padding:3px 6px;text-align:center'><span style='{bB}'>{fuego}{vb}{suf}</span></td></tr>"
                    return _out

                html_cruce = f"""
                <div style='font-family:monospace;font-size:11px;background:#fff;color:#000;border:1px solid #000;border-radius:8px;padding:6px;overflow-x:auto'>
                <table style='width:100%;border-collapse:collapse'>
                <tr style='background:#0A2342;color:#fff'><th style='padding:4px 6px;text-align:left'>MÉTRICA ({cond_cruce})</th><th style='padding:4px 6px'>{eqA_cruce}<br><span style='font-weight:400;font-size:9px'>{sA['n']} pj ({sA['n_local']}L / {sA['n_visit']}V)</span></th><th style='padding:4px 6px'>{eqB_cruce}<br><span style='font-weight:400;font-size:9px'>{sB['n']} pj ({sB['n_local']}L / {sB['n_visit']}V)</span></th></tr>
                {fila('Jugados / Totales', 'n', 'n')}
                {fila('Gana %', 'G_%', 'G_%', '%')}
                {fila('Empata %', 'E_%', 'E_%', '%')}
                {fila('Pierde %', 'P_%', 'P_%', '%')}
                {fila('G / E / P', 'G', 'G')} 
                {fila('BTTS SI %', 'BTTS_SI_%', 'BTTS_SI_%', '%')}
                {fila('BTTS NO %', 'BTTS_NO_%', 'BTTS_NO_%', '%')}
                {fila('Over 1.5 %', 'Over15_%', 'Over15_%', '%')}
                {fila('Over 2.5 %', 'Over25_%', 'Over25_%', '%')}
                {fila('Over 2.5 + BTTS SI %', 'Over25_BTTS_%', 'Over25_BTTS_%', '%')}
                {fila('Over 3.5 %', 'Over35_%', 'Over35_%', '%')}
                {fila('Under 2.5 %', 'Under25_%', 'Under25_%', '%')}
                {fila('HT Over 0.5 Total %', 'HT_Over05_%', 'HT_Over05_%', '%')}
                {fila('HT Over 0.5 Local %', 'HT_Over05_L_%', 'HT_Over05_L_%', '%')}
                {fila('HT Over 0.5 Visitante %', 'HT_Over05_V_%', 'HT_Over05_V_%', '%')}
                {fila('HT Under 0.5 %', 'HT_Under05_%', 'HT_Under05_%', '%')}
                {fila('HT Gana %', 'HT_G_%', 'HT_G_%', '%')}
                {fila('HT Empata %', 'HT_E_%', 'HT_E_%', '%')}
                {fila('HT Pierde %', 'HT_P_%', 'HT_P_%', '%')}
                {fila('Goles 2ª parte 2+ %', 'Goles2P_2+_%', 'Goles2P_2+_%', '%')}
                {fila('Goles 2ª parte 1+ %', 'Goles2P_1+_%', 'Goles2P_1+_%', '%')}
                {fila('HT 0-0 -> Over 1.5 2ª %', 'HT00_Over15_2P_%', 'HT00_Over15_2P_%', '%')}
                {fila('HT 0-0 (n)', 'HT00_n', 'HT00_n')}
                {fila('Media GF', 'GF_avg', 'GF_avg')}
                {fila('Media GC', 'GC_avg', 'GC_avg')}
                {fila('Media goles partido', 'TOT_avg', 'TOT_avg')}
                {fila('Media goles 1ª parte', 'HT_avg', 'HT_avg')}
                {fila('Media goles 2ª parte', '2P_avg', '2P_avg')}
                {fila('Corners / partido', 'Corners_tot_avg', 'Corners_tot_avg')}
                {fila('Corners propios / partido', 'Corners_prop_avg', 'Corners_prop_avg')}
                {fila('Corners Over 9.5 %', 'Corners_Over_%', 'Corners_Over_%', '%')}
                {fila('Amarillas / partido', 'Amarillas_tot_avg', 'Amarillas_tot_avg')}
                {fila('Amarillas propias / partido', 'Amarillas_prop_avg', 'Amarillas_prop_avg')}
                {fila('Amarillas Over 4.5 %', 'Amarillas_Over_%', 'Amarillas_Over_%', '%')}
                {fila('Tiros Puerta / partido', 'TirosPuerta_tot_avg', 'TirosPuerta_tot_avg')}
                {fila('Tiros Puerta propios', 'TirosPuerta_prop_avg', 'TirosPuerta_prop_avg')}
                {fila('Tiros Puerta Over 8.5 %', 'TirosPuerta_Over_%', 'TirosPuerta_Over_%', '%')}
                {fila('Tiros Totales / partido', 'Tiros_tot_avg', 'Tiros_tot_avg')}
                {fila('Tiros propios / partido', 'Tiros_prop_avg', 'Tiros_prop_avg')}
                {fila('Tiros Over 24.5 %', 'Tiros_Over_%', 'Tiros_Over_%', '%')}
                {fila('Faltas / partido', 'Faltas_tot_avg', 'Faltas_tot_avg')}
                {fila('Faltas propias / partido', 'Faltas_prop_avg', 'Faltas_prop_avg')}
                {fila('Faltas Over 24.5 %', 'Faltas_Over_%', 'Faltas_Over_%', '%')}
                </table>
                <div style='font-size:9px;color:#666;margin-top:4px'>G/E/P en la fila G/E/P muestra solo Ganas de cada equipo (ver % arriba para E y P). Corners/Amarillas/Tiros/Faltas: total = suma de los 2 equipos del partido, propio = solo el equipo seleccionado. Under = 100 - Over en totales.</div>
                </div>
                """
                with st.expander("📊 MOSTRAR / OCULTAR TABLA COMPARATIVA", expanded=0):
                    st.markdown(html_cruce, unsafe_allow_html=1)
                    import html as _html_t, re as _re_t, streamlit.components.v1 as _comp_t
                    _txt_t = _re_t.sub(r'<[^>]+>', '', html_cruce.replace('</tr>', '\n').replace('</td>', ' | ').replace('</th>', ' | '))
                    _safe_t = _html_t.escape(_txt_t)
                    _comp_t.html(f"""
                    <textarea id="txt_tabla_cruce" style="position:absolute;left:-9999px;top:-9999px;">{_safe_t}</textarea>
                    <button onclick="navigator.clipboard.writeText(document.getElementById('txt_tabla_cruce').value).then(()=>{{let b=document.getElementById('btn_tabla_cruce'); b.innerText='✓ COPIADO'; b.style.background='#0f8105'; setTimeout(()=>{{b.innerText='📋 COPIAR TABLA COMPARATIVA'; b.style.background='#0A2342'}},1200)}})"
                    id="btn_tabla_cruce"
                    style="width:100%;background:#0A2342;color:white;border:none;border-radius:6px;padding:12px;font-weight:900;cursor:pointer;margin-top:8px;">
                     📋 COPIAR TABLA COMPARATIVA
                    </button>
                    """, height=55, scrolling=0)

                # ================= FIX2 VERDE DENTRO DE CRUCE =================
                # Usa df_lc completo, no el cond_cruce, para sacar Total/Local/Visitante reales
                def stats_fix2_verde(df_base, equipo):
                    up = str(equipo).upper().strip()
                    out = {}
                    def _fmt_jorn(d_sub, mask, up_x, ht=False):
                        def _num_j(v):
                            # Acepta J1, j1, 1, 1.0
                            try:
                                if pd.isna(v):
                                    return None
                                s = str(v).strip().upper().replace("J", "").replace(".0", "")
                                return int(float(s))
                            except:
                                return None
                        try:
                            if 'jornada_home' in d_sub.columns and 'jornada_away' in d_sub.columns:
                                j_all_raw = np.where(d_sub['HomeNorm'] == up_x, d_sub['jornada_home'], d_sub['jornada_away'])
                            elif 'jornada_num' in d_sub.columns:
                                j_all_raw = d_sub['jornada_num'].values
                            else:
                                return ""
                        except:
                            return ""
                        j_all = sorted(set([x for x in [_num_j(v) for v in j_all_raw] if x is not None]))
                        if not j_all:
                            return ""
                        j_ok = {}
                        try:
                            m = np.array(mask, dtype=bool)
                            if 'jornada_home' in d_sub.columns:
                                j_m = np.where(d_sub['HomeNorm'] == up_x, d_sub['jornada_home'], d_sub['jornada_away'])
                            else:
                                j_m = d_sub['jornada_num'].values
                            for i, (jj_raw, mm) in enumerate(zip(j_m, m)):
                                if mm:
                                    jj = _num_j(jj_raw)
                                    if jj is not None:
                                        row = d_sub.iloc[i]
                                        es_loc = str(row['HomeNorm']).upper().strip() == up_x
                                        # SIEMPRE marcador del partido: Local-Visitante, nunca equipo primero
                                        if ht:
                                            gf = int(row['HTHG'])
                                            gc = int(row['HTAG'])
                                        else:
                                            gf = int(row['FTHG'])
                                            gc = int(row['FTAG'])
                                        _c_mio = "#111" if (gf if es_loc else gc) == 0 else "#00c853"
                                        _c_riv = "#111" if (gc if es_loc else gf) == 0 else "#ff2a2a"
                                        _fid_c = str(row.get('fixture_id', '')).split('.')[0] if 'fixture_id' in row else ""
                                        _tags_c = []
                                        for _e_c in ev_cruce.get(_fid_c, []):
                                            if 'missed' in str(_e_c.get('tipo', '')).lower():
                                                continue
                                            _mm_c = _e_c.get('m', -1)
                                            if ht and _mm_c > 45:
                                                continue
                                            _es_favor_c = str(_e_c.get('team', '')).upper().strip() == up_x
                                            _col_min = "#00c853" if _es_favor_c else "#ff2a2a"
                                            _tags_c.append(f"<span style='color:{_col_min};font-weight:900'>{_mm_c}'{'F' if _es_favor_c else 'C'}</span>")
                                        _mins_c = " | " + ", ".join(_tags_c) if _tags_c else ""
                                        if es_loc:
                                            j_ok[jj] = f"<b style='color:{_c_mio};font-weight:900'>{gf}</b>-<b style='color:{_c_riv};font-weight:900'>{gc}</b>{_mins_c}"
                                        else:
                                            j_ok[jj] = f"<b style='color:{_c_riv};font-weight:900'>{gf}</b>-<b style='color:{_c_mio};font-weight:900'>{gc}</b>{_mins_c}"
                        except:
                            pass
                        partes = []
                        for jj in j_all:
                            if jj in j_ok:
                                partes.append(f"J{jj}({j_ok[jj]})")
                            else:
                                partes.append("_")
                        return ", ".join(partes)
                    for tag, d in [('T', df_base[(df_base['HomeNorm'] == up) | (df_base['AwayNorm'] == up)]),
                                   ('L', df_base[df_base['HomeNorm'] == up]),
                                   ('V', df_base[df_base['AwayNorm'] == up])]:
                        n = len(d)
                        if n == 0:
                            out[tag] = {'n': 0, 'BTTS_n': 0, 'BTTS_pct': 0.0, 'BTTS_G_n': 0, 'BTTS_G_pct': 0.0, 'BTTS_E_n': 0, 'BTTS_E_pct': 0.0, 'BTTS_P_n': 0, 'BTTS_P_pct': 0.0, 'HT05_n': 0, 'HT05_pct': 0.0, 'O15_n': 0, 'O15_pct': 0.0, 'O25_n': 0, 'O25_pct': 0.0, 'O25BTTS_n': 0, 'O25BTTS_pct': 0.0, 'O35_n': 0, 'O35_pct': 0.0, 'G2P_n': 0, 'G2P_pct': 0.0, 'HT00_n': 0, 'HT00_O15_n': 0, 'HT00_O15_pct': 0.0}
                            continue
                        TOT = d['FTHG'] + d['FTAG']
                        TOT_HT = d['HTHG'] + d['HTAG']
                        TOT_2P = TOT - TOT_HT
                        GF_GEP = np.where(d['HomeNorm'] == up, d['FTHG'], d['FTAG'])
                        GC_GEP = np.where(d['HomeNorm'] == up, d['FTAG'], d['FTHG'])
                        G_GEP = int((GF_GEP > GC_GEP).sum())
                        E_GEP = int((GF_GEP == GC_GEP).sum())
                        P_GEP = int((GF_GEP < GC_GEP).sum())
                        BTTS = (d['FTHG'] > 0) & (d['FTAG'] > 0)
                        n_btts = int(BTTS.sum())
                        if n_btts > 0:
                            sub = d[BTTS]
                            gf_s = np.where(sub['HomeNorm'] == up, sub['FTHG'], sub['FTAG'])
                            gc_s = np.where(sub['HomeNorm'] == up, sub['FTAG'], sub['FTHG'])
                            g_b, e_b, p_b = int((gf_s > gc_s).sum()), int((gf_s == gc_s).sum()), int((gf_s < gc_s).sum())
                        else:
                            g_b, e_b, p_b = 0, 0, 0
                        mask_ht00 = (TOT_HT == 0)
                        n_ht00 = int(mask_ht00.sum())
                        n_ht00_over = int((TOT_2P[mask_ht00] > 1.5).sum()) if n_ht00 > 0 else 0
                        _mask_o25btts = (TOT > 2.5) & BTTS
                        out[tag] = {'n': n, 'G_n': G_GEP, 'G_pct': round(G_GEP/n*100, 1),
                                    'E_n': E_GEP, 'E_pct': round(E_GEP/n*100, 1),
                                    'P_n': P_GEP, 'P_pct': round(P_GEP/n*100, 1),
                                    'BTTS_n': n_btts, 'BTTS_pct': round(n_btts/n*100, 1),
                                    'BTTS_G_n': g_b, 'BTTS_G_pct': round(g_b/n_btts*100, 1) if n_btts else 0.0,
                                    'BTTS_E_n': e_b, 'BTTS_E_pct': round(e_b/n_btts*100, 1) if n_btts else 0.0,
                                    'BTTS_P_n': p_b, 'BTTS_P_pct': round(p_b/n_btts*100, 1) if n_btts else 0.0,
                                    'HT05_n': int((TOT_HT > 0.5).sum()), 'HT05_pct': round(float((TOT_HT > 0.5).mean()*100), 1),
                                    'O15_n': int((TOT > 1.5).sum()), 'O15_pct': round(float((TOT > 1.5).mean()*100), 1),
                                    'O25_n': int((TOT > 2.5).sum()), 'O25_pct': round(float((TOT > 2.5).mean()*100), 1),
                                    'O25BTTS_n': int(_mask_o25btts.sum()), 'O25BTTS_pct': round(float(_mask_o25btts.mean()*100), 1),
                                    'O35_n': int((TOT > 3.5).sum()), 'O35_pct': round(float((TOT > 3.5).mean()*100), 1),
                                    'G2P_n': int((TOT_2P >= 2).sum()), 'G2P_pct': round(float((TOT_2P >= 2).mean()*100), 1),
                                    'HT00_n': n_ht00, 'HT00_O15_n': n_ht00_over, 'HT00_O15_pct': round(n_ht00_over/n_ht00*100, 1) if n_ht00 else 0.0}
                        # Jornadas que cumplen, por condicion
                        # BTTS / HT / Overs / Under - ya vienen con el hueco "_" donde no cumple
                        out[tag]['J_G'] = _fmt_jorn(d, (GF_GEP > GC_GEP), up)
                        out[tag]['J_E'] = _fmt_jorn(d, (GF_GEP == GC_GEP), up)
                        out[tag]['J_P'] = _fmt_jorn(d, (GF_GEP < GC_GEP), up)
                        out[tag]['J_BTTS'] = _fmt_jorn(d, BTTS, up)
                        out[tag]['J_BTTS_NO'] = _fmt_jorn(d, ~BTTS, up)
                        out[tag]['J_HT05'] = _fmt_jorn(d, (TOT_HT > 0.5), up, ht=True)
                        out[tag]['J_O15'] = _fmt_jorn(d, (TOT > 1.5), up)
                        out[tag]['J_O25'] = _fmt_jorn(d, (TOT > 2.5), up)
                        out[tag]['J_O25BTTS'] = _fmt_jorn(d, _mask_o25btts, up)
                        out[tag]['J_O35'] = _fmt_jorn(d, (TOT > 3.5), up)
                        out[tag]['J_U25'] = _fmt_jorn(d, (TOT <= 2.5), up)
                    return out

                sA_f2 = stats_fix2_verde(df_lc, eqA_cruce)
                sB_f2 = stats_fix2_verde(df_lc, eqB_cruce)
                # --- MURAL CRUCE: lee los 2 CSV de estadisticas ---
                _todo_mural = {}
                for _nombre in ["Estadisticas-Por-Equipo.parquet", "Estadisticas-Por-Equipo-Goles80.parquet", "Estadisticas-Franjas-Goles.parquet", "Estadisticas-Pronostico.parquet"]:
                    for _base in [pathlib.Path(__file__).parent.resolve() / _nombre, pathlib.Path(_nombre), pathlib.Path("/mnt/data") / _nombre]:
                        if _base.exists():
                            try:
                                _d = pd.read_parquet(_base)
                                _d["Equipo_UP"] = _d["Equipo"].astype(str).str.upper().str.strip()
                                for _k, _v in _d.set_index("Equipo_UP").to_dict("index").items():
                                    if _k not in _todo_mural:
                                        _todo_mural[_k] = {}
                                    _todo_mural[_k].update(_v)
                            except:
                                pass
                            break
                _mA = _todo_mural.get(eqA_cruce.upper().strip(), {})
                _mB = _todo_mural.get(eqB_cruce.upper().strip(), {})
                def _pct_mural(_d, _k):
                    try:
                        return float(_d.get(_k, 0) or 0)
                    except:
                        return 0.0
                def _txt_mural(_d, _k, _kp, _ku=None):
                    try:
                        _p = float(_d.get(_kp, 0) or 0)
                    except:
                        _p = 0.0
                    _f = "🔥 " if _p > 50 else ""
                    _u = f" [{_ku.rsplit('_', 1)[-1].lower()} {_d[_ku]}]" if _ku and _ku in _d else ""
                    _txt = f"{_f}{_d.get(_k, '-')} ({_d.get(_kp, '-')}%){_u}"
                    if _ku and _ku in _d:
                        try:
                            _un, _ud = [float(_x) for _x in str(_d[_ku]).split("/")]
                            _ur = _un / _ud if _ud else 0
                        except:
                            _ur = -1
                        if _ur >= 0:
                            if (_ur == 1 and _p < 65) or (_p >= 65 and _ur <= 0.2):
                                _col = "#ff2a2a"
                            elif _p >= 75 or (_p > 50 and _ur < 0.6):
                                _col = "#ffd600"
                            elif _p > 50 and _ur >= 0.6:
                                _col = "#00c853"
                            else:
                                _col = ""
                            if _col:
                                _txt = f"<span style='text-decoration:underline;text-decoration-color:{_col};text-decoration-thickness:3px;text-underline-offset:3px'>{_txt}</span>"
                    return _txt
                def _linea_mural(_d, _etiqueta, _kT, _kTp, _kL, _kLp, _kV, _kVp, _forzar=False):
                    _max_pct = max(_pct_mural(_d, _kTp), _pct_mural(_d, _kLp), _pct_mural(_d, _kVp))
                    if not _forzar and _max_pct <= 50:
                        return ""
                    if _forzar and _max_pct <= 50:
                        _etiqueta = "⚠ " + _etiqueta + " NO CUMPLE"
                    return f"<b>{_etiqueta}:</b><div style='padding-left:14px'>Total {_txt_mural(_d, _kT, _kTp, _kT + '_Ult5')}</div><div style='padding-left:14px'>Local {_txt_mural(_d, _kL, _kLp, _kL + '_Ult4')}</div><div style='padding-left:14px'>Visitante {_txt_mural(_d, _kV, _kVp, _kV + '_Ult4')}</div>"
                _murales_txt = []
                def _bloque_mural(_nombre, _d):
                    if not _d:
                        return f"<div style='font-family:monospace;font-size:11px;background:#fff;color:#000;border:1px solid #000;border-radius:8px;padding:8px;margin:10px 0'>MURAL { _nombre}: sin datos en Estadisticas-Por-Equipo.csv</div>"
                    _lineas = []
                    _lineas.append(_linea_mural(_d, "BTTS SI", "BTTS_SI_Total", "BTTS_SI_Total_%", "BTTS_SI_Local", "BTTS_SI_Local_%", "BTTS_SI_Visitante", "BTTS_SI_Visitante_%"))
                    _lineas.append(_linea_mural(_d, "HT 0,5", "HT_Over05_Total", "HT_Over05_Total_%", "HT_Over05_Local", "HT_Over05_Local_%", "HT_Over05_Visitante", "HT_Over05_Visitante_%", True))
                    _lineas.append(_linea_mural(_d, "Over 1,5", "Over15_Total", "Over15_Total_%", "Over15_Local", "Over15_Local_%", "Over15_Visitante", "Over15_Visitante_%"))
                    _lineas.append(_linea_mural(_d, "Over 2,5", "Over25_Total", "Over25_Total_%", "Over25_Local", "Over25_Local_%", "Over25_Visitante", "Over25_Visitante_%"))
                    _lineas.append(_linea_mural(_d, "Over 2,5 + BTTS SI", "Over25_BTTS_Total", "Over25_BTTS_Total_%", "Over25_BTTS_Local", "Over25_BTTS_Local_%", "Over25_BTTS_Visitante", "Over25_BTTS_Visitante_%"))
                    _lineas.append(_linea_mural(_d, "HT 0,5 + Over 2,5", "HT05_Over25_Total", "HT05_Over25_Total_%", "HT05_Over25_Local", "HT05_Over25_Local_%", "HT05_Over25_Visitante", "HT05_Over25_Visitante_%"))
                    _lineas.append(_linea_mural(_d, "Over 3,5", "Over35_Total", "Over35_Total_%", "Over35_Local", "Over35_Local_%", "Over35_Visitante", "Over35_Visitante_%"))
                    _lineas.append(_linea_mural(_d, "BTTS NO", "BTTS_NO_Total", "BTTS_NO_Total_%", "BTTS_NO_Local", "BTTS_NO_Local_%", "BTTS_NO_Visitante", "BTTS_NO_Visitante_%"))
                    _lineas.append(_linea_mural(_d, "HT Under 0,5", "HT_Under05_Total", "HT_Under05_Total_%", "HT_Under05_Local", "HT_Under05_Local_%", "HT_Under05_Visitante", "HT_Under05_Visitante_%"))
                    _lineas.append(_linea_mural(_d, "Under 1,5", "Under15_Total", "Under15_Total_%", "Under15_Local", "Under15_Local_%", "Under15_Visitante", "Under15_Visitante_%"))
                    _lineas.append(_linea_mural(_d, "Under 2,5", "Under25_Total", "Under25_Total_%", "Under25_Local", "Under25_Local_%", "Under25_Visitante", "Under25_Visitante_%"))
                    _lineas.append(_linea_mural(_d, "Under 3,5", "Under35_Total", "Under35_Total_%", "Under35_Local", "Under35_Local_%", "Under35_Visitante", "Under35_Visitante_%"))
                    _lineas.append(_linea_mural(_d, "Under 1,5 2ª parte", "Under15_2P_Total", "Under15_2P_Total_%", "Under15_2P_Local", "Under15_2P_Local_%", "Under15_2P_Visitante", "Under15_2P_Visitante_%"))
                    _lineas.append(_linea_mural(_d, "HT 0-0 -> Over 1,5 2ª", "HT00_Over15_2P_Total", "HT00_Over15_2P_Total_%", "HT00_Over15_2P_Local", "HT00_Over15_2P_Local_%", "HT00_Over15_2P_Visitante", "HT00_Over15_2P_Visitante_%"))
                    def _g80_txt(_d, _kc, _kp, _kpp):
                        try:
                            _p = float(_d.get(_kpp, 0) or 0)
                        except:
                            _p = 0.0
                        _f = "🔥 " if _p > 50 else ""
                        return f"{_f}{_d.get(_kc, '-')}/{_d.get(_kp, '-')} ({_d.get(_kpp, '-')}%)"
                    _lineas.append(f"<b>Goles 80+ GANANDO:</b><br>&nbsp;&nbsp;Total {_g80_txt(_d, 'G80_Gana_Total_ConGolFavor', 'G80_Gana_Total_Partidos', 'G80_Gana_Total_ConGolFavor_%')}<br>&nbsp;&nbsp;Local {_g80_txt(_d, 'G80_Gana_Local_ConGolFavor', 'G80_Gana_Local_Partidos', 'G80_Gana_Local_ConGolFavor_%')} |<br>&nbsp;&nbsp;Visitante {_g80_txt(_d, 'G80_Gana_Visitante_ConGolFavor', 'G80_Gana_Visitante_Partidos', 'G80_Gana_Visitante_ConGolFavor_%')}")
                    _lineas.append(f"<b>Goles 80+ EMPATANDO:</b><br>&nbsp;&nbsp;Total {_g80_txt(_d, 'G80_Empata_Total_ConGolFavor', 'G80_Empata_Total_Partidos', 'G80_Empata_Total_ConGolFavor_%')}<br>&nbsp;&nbsp;Local {_g80_txt(_d, 'G80_Empata_Local_ConGolFavor', 'G80_Empata_Local_Partidos', 'G80_Empata_Local_ConGolFavor_%')} |<br>&nbsp;&nbsp;Visitante {_g80_txt(_d, 'G80_Empata_Visitante_ConGolFavor', 'G80_Empata_Visitante_Partidos', 'G80_Empata_Visitante_ConGolFavor_%')}")
                    _lineas.append(f"<b>Goles 80+ PERDIENDO:</b><br>&nbsp;&nbsp;Total {_g80_txt(_d, 'G80_Pierde_Total_ConGolFavor', 'G80_Pierde_Total_Partidos', 'G80_Pierde_Total_ConGolFavor_%')}<br>&nbsp;&nbsp;Local {_g80_txt(_d, 'G80_Pierde_Local_ConGolFavor', 'G80_Pierde_Local_Partidos', 'G80_Pierde_Local_ConGolFavor_%')} |<br>&nbsp;&nbsp;Visitante {_g80_txt(_d, 'G80_Pierde_Visitante_ConGolFavor', 'G80_Pierde_Visitante_Partidos', 'G80_Pierde_Visitante_ConGolFavor_%')}")
                    _lineas.append("<b>FRANJAS GOLES (n y % de sus goles)</b>")
                    for _fr in ["01-15", "16-30", "31-45+", "46-60", "61-75", "76-90+"]:
                        _partes_fr = []
                        for _tp in ["Favor", "Contra", "Totales"]:
                            _partes_fr.append(f"{_tp} T {_d.get(f'{_fr}_{_tp}_Total', '-')} ({_pct_mural(_d, f'{_fr}_{_tp}_Total_%'):.1f}%) L {_d.get(f'{_fr}_{_tp}_Local', '-')} ({_pct_mural(_d, f'{_fr}_{_tp}_Local_%'):.1f}%) V {_d.get(f'{_fr}_{_tp}_Visitante', '-')} ({_pct_mural(_d, f'{_fr}_{_tp}_Visitante_%'):.1f}%)")
                        _lineas.append(f"<b>{_fr}:</b> " + " | ".join(_partes_fr))
                    _up_corn = _nombre.upper().strip()
                    _cond_corn = "Local" if _nombre == eqA_cruce else "Visitante"
                    _df_corn = df_lc[df_lc['HomeNorm'] == _up_corn] if _cond_corn == "Local" else df_lc[df_lc['AwayNorm'] == _up_corn]
                    _df_corn = _df_corn.sort_values('Date').iloc[::-1]
                    _corn_f = pd.to_numeric(_df_corn["HC"] if _cond_corn == "Local" else _df_corn["AC"], errors="coerce").fillna(0)
                    _corn_c = pd.to_numeric(_df_corn["AC"] if _cond_corn == "Local" else _df_corn["HC"], errors="coerce").fillna(0)
                    _corn_t = _corn_f + _corn_c
                    if len(_df_corn) and float(_corn_t.sum()) > 0:
                        _lineas.append(f"<b>CÓRNERES {_cond_corn}:</b> F {_corn_f.mean():.1f} C {_corn_c.mean():.1f} total {_corn_t.mean():.1f} | ult6 total {_corn_t.head(6).mean():.1f} | Over 8,5 {(_corn_t > 8.5).mean() * 100:.0f}% Over 9,5 {(_corn_t > 9.5).mean() * 100:.0f}% Over 10,5 {(_corn_t > 10.5).mean() * 100:.0f}%")
                    _lineas = [_l for _l in _lineas if _l]
                    @st.cache_data(show_spinner=False)
                    def _cargar_etiquetas():
                        for _b in [pathlib.Path(__file__).parent.resolve() / "Estadisticas-Etiquetas.parquet", pathlib.Path("Estadisticas-Etiquetas.parquet")]:
                            if _b.exists():
                                try:
                                    _de = pd.read_parquet(_b)
                                    _de["Equipo_UP"] = _de["Equipo"].astype(str).str.upper().str.strip()
                                    return _de.set_index("Equipo_UP").to_dict("index")
                                except:
                                    pass
                        return {}
                    _etq = _cargar_etiquetas().get(_nombre.upper().strip(), {})
                    _tag_etq = "Local" if _nombre == eqA_cruce else "Visitante"
                    _etq_tot = str(_etq.get("Etiqueta_Total", "") or "").strip()
                    _etq_cond = str(_etq.get("Etiqueta_" + _tag_etq, "") or "").strip()
                    _etq_html = ""
                    if _etq_tot or _etq_cond:
                        _etq_html = "<b>🏷 ETIQUETA " + _nombre + "</b><br>"
                        if _etq_tot:
                            _etq_html += _etq_tot.replace(chr(10), "<br>") + "<br>"
                        if _etq_cond:
                            _etq_html += "<b>" + ("🏠" if _tag_etq == "Local" else "✈") + _tag_etq + ":</b><br>" + _etq_cond.replace(chr(10), "<br>") + "<br>"
                        _etq_html += "<hr style='border:none;border-top:1px solid #444;margin:6px 0'>"
                    _etq_txt = ("etiqueta " + _nombre + chr(10) + _etq_tot + chr(10) + _tag_etq + ":" + chr(10) + _etq_cond + chr(10)) if (_etq_tot or _etq_cond) else ""
                    _murales_txt.append(_etq_txt + "mural " + _nombre + "\n" + "\n".join([_re_t.sub(r'<[^>]+>', '', _l.replace("</div>", "\n").replace("<br>", "\n").replace("&nbsp;", " ")) for _l in _lineas]))
                    return "<div style='font-family:monospace;font-size:11px;background:#000;color:#e8e8e8;border:1px solid #333;border-radius:8px;padding:8px;margin:10px 0;line-height:1.6'>" + _etq_html + "<b>MURAL " + _nombre + "</b><br>" + "<br>".join(_lineas) + "</div>"
                st.markdown("<div style='display:flex;gap:8px;align-items:flex-start'><div style='flex:1;min-width:0'>" + _bloque_mural(eqA_cruce, _mA) + "</div><div style='flex:1;min-width:0'>" + _bloque_mural(eqB_cruce, _mB) + "</div></div>", unsafe_allow_html=True)
                import html as _html_m, streamlit.components.v1 as _comp_m
                _comp_m.html(f"""
                <textarea id="txt_murales" style="position:absolute;left:-9999px">{_html_m.escape(chr(10).join(_murales_txt))}</textarea>
                <button onclick="navigator.clipboard.writeText(document.getElementById('txt_murales').value).then(()=>{{let b=document.getElementById('btn_murales'); b.innerText='✓ COPIADO'; b.style.background='#0f8105'; setTimeout(()=>{{b.innerText='📋 COPIAR MURALES'; b.style.background='#0A2342'}},1200)}})" id="btn_murales" style="width:100%;background:#0A2342;color:white;border:none;border-radius:6px;padding:12px;font-weight:900;cursor:pointer">📋 COPIAR MURALES</button>
                """, height=55, scrolling=0)
                # --- MURAL VENTANAS GOLES (script 20) ---
                @st.cache_data(show_spinner=False)
                def _cargar_ventanas():
                    for _nom in ["Estadisticas-Ventanas-Goles.parquet", "Estadisticas-Ventanas-Goles.csv"]:
                        for _b in [pathlib.Path(_nom), pathlib.Path(__file__).parent.resolve() / _nom]:
                            if _b.exists():
                                try:
                                    _d = pd.read_parquet(_b) if _nom.endswith(".parquet") else pd.read_csv(_b)
                                    _d["Equipo_UP"] = _d["Equipo"].astype(str).str.upper().str.strip()
                                    return _d.set_index("Equipo_UP").to_dict("index")
                                except:
                                    pass
                    return {}
                _vent = _cargar_ventanas()
                _vA = _vent.get(eqA_cruce.upper().strip(), {})
                _vB = _vent.get(eqB_cruce.upper().strip(), {})
                def _bloque_ventanas(_nombre, _d, _cond):
                    if not _d:
                        return f"<div style='font-family:monospace;font-size:11px;background:#000;color:#e8e8e8;border:1px solid #333;border-radius:8px;padding:8px;margin:10px 0'>⏱ VENTANAS {_nombre}: sin datos, ejecuta python 20-Ventanas-Goles.py</div>"
                    def _f(_k):
                        try: return float(_d.get(_k, 0) or 0)
                        except: return 0.0
                    _h = f"<div style='font-family:monospace;font-size:11px;background:#000;color:#e8e8e8;border:1px solid #333;border-radius:8px;padding:8px;margin:10px 0;line-height:1.7'><b>⏱ VENTANAS {_nombre}</b> ({_d.get('Partidos_Total','-')} pj)<br>"
                    for _tag, _lab in [("V0115","01-15"),("V1630","16-30"),("V3145","31-45+"),("V4660","46-60"),("V6175","61-75"),("V7690","76-90+")]:
                        if _tag == "V0115":
                            _h += "<div style='background:#0A2342;color:#fff;font-weight:900;text-align:center;padding:3px;margin:6px 0;border-radius:4px'>━━ 1ª PARTE ━━</div>"
                        if _tag == "V4660":
                            _h += "<div style='background:#8a4b00;color:#fff;font-weight:900;text-align:center;padding:3px;margin:10px 0 6px 0;border-radius:4px'>━━ 2ª PARTE ━━</div>"
                        _edge = _f(f"{_tag}_Totales_Total_EdgeLiga")
                        _col = "#00c853" if _edge >= 15 else "#69f0ae" if _edge >= 7 else "#ff5252" if _edge <= -15 else "#ff9100" if _edge <= -7 else "#e8e8e8"
                        _h += f"<b style='color:{_col}'>{_lab} {_d.get(f'{_tag}_Totales_Total','-')} ({_f(f'{_tag}_Totales_Total_%'):.1f}%) {_edge:+.1f} liga</b> [ult5 {_d.get(f'{_tag}_Totales_Total_Ult5','-')}]<br>"
                        _h += f"&nbsp;&nbsp;Favor {_f(f'{_tag}_Favor_Total_%'):.1f}% | Contra {_f(f'{_tag}_Contra_Total_%'):.1f}%<br>"
                        _h += f"&nbsp;&nbsp;🏠Local {_d.get(f'{_tag}_Totales_Local','-')} ({_f(f'{_tag}_Totales_Local_%'):.1f}%) | ✈Visitante {_d.get(f'{_tag}_Totales_Visitante','-')} ({_f(f'{_tag}_Totales_Visitante_%'):.1f}%)<br>"
                    _h += f"<hr style='border:none;border-top:1px solid #444;margin:6px 0'>"
                    _h += f"<b>1er gol {_cond}:</b> {_d.get(f'PrimerGol_Ventana_{_cond}','-')} ({_f(f'PrimerGol_Ventana_{_cond}_%'):.1f}%) | suyo {_f(f'PrimerGol_Favor_{_cond}_%'):.1f}%<br>"
                    _h += f"<b>Sin gol {_cond}:</b> al 30 {_d.get(f'SinGol30_{_cond}','-')} ({_f(f'SinGol30_{_cond}_%'):.1f}%) | al 45 {_d.get(f'SinGol45_{_cond}','-')} ({_f(f'SinGol45_{_cond}_%'):.1f}%)<br>"
                    _h += f"<b>Marca {_cond}:</b> empatado {_d.get(f'Marca_Empatado_{_cond}','-')} ({_f(f'Marca_Empatado_{_cond}_%'):.1f}%) | ganando {_d.get(f'Marca_Ganando_{_cond}','-')} ({_f(f'Marca_Ganando_{_cond}_%'):.1f}%) | perdiendo {_d.get(f'Marca_Perdiendo_{_cond}','-')} ({_f(f'Marca_Perdiendo_{_cond}_%'):.1f}%)<br>"
                    _h += f"<b>Encaja {_cond}:</b> empatado {_d.get(f'Encaja_Empatado_{_cond}','-')} ({_f(f'Encaja_Empatado_{_cond}_%'):.1f}%) | ganando {_d.get(f'Encaja_Ganando_{_cond}','-')} ({_f(f'Encaja_Ganando_{_cond}_%'):.1f}%) | perdiendo {_d.get(f'Encaja_Perdiendo_{_cond}','-')} ({_f(f'Encaja_Perdiendo_{_cond}_%'):.1f}%)<br>"
                    _h += f"<b>Tras marcar {_cond} (10 min):</b> vuelve {_d.get(f'TrasMarcar_Vuelve_{_cond}','-')} ({_f(f'TrasMarcar_Vuelve_{_cond}_%'):.1f}%) | encaja {_d.get(f'TrasMarcar_Encaja_{_cond}','-')} ({_f(f'TrasMarcar_Encaja_{_cond}_%'):.1f}%)<br>"
                    _h += f"<b>Tras encajar {_cond} (10 min):</b> responde {_d.get(f'TrasEncajar_Responde_{_cond}','-')} ({_f(f'TrasEncajar_Responde_{_cond}_%'):.1f}%) | otro en contra {_d.get(f'TrasEncajar_Otro_{_cond}','-')} ({_f(f'TrasEncajar_Otro_{_cond}_%'):.1f}%)</div>"
                    return _h
                st.markdown("<div style='display:flex;gap:8px;align-items:flex-start'><div style='flex:1;min-width:0'>" + _bloque_ventanas(eqA_cruce, _vA, "Local") + "</div><div style='flex:1;min-width:0'>" + _bloque_ventanas(eqB_cruce, _vB, "Visitante") + "</div></div>", unsafe_allow_html=True)
                # --- ULTIMOS 6 DE CADA EQUIPO ---
                def _bloque_ult6(_nombre):
                    _up = _nombre.upper().strip()
                    _d = df_lc[(df_lc['HomeNorm'] == _up) | (df_lc['AwayNorm'] == _up)].sort_values('Date').tail(6).iloc[::-1]
                    _h = f"<div style='font-family:monospace;font-size:11px;background:#fff;color:#000;border:1px solid #000;border-radius:8px;padding:8px;margin:10px 0;line-height:1.8'><b>🕐 ÚLTIMOS 6 {_nombre}</b><br>"
                    for _, _r in _d.iterrows():
                        _loc = _r['HomeNorm'] == _up
                        _gf = int(_r['FTHG']) if _loc else int(_r['FTAG'])
                        _gc = int(_r['FTAG']) if _loc else int(_r['FTHG'])
                        _res = "G" if _gf > _gc else "E" if _gf == _gc else "P"
                        _col = "#00c853" if _res == "G" else "#ffd600" if _res == "E" else "#ff5252"
                        _rival = _r['AwayTeam'] if _loc else _r['HomeTeam']
                        try:
                            _j = str(_r['jornada_home'] if _loc else _r['jornada_away']).strip().upper().replace(".0", "")
                            _j = _j if _j.startswith("J") else "J" + _j
                        except:
                            _j = "J-"
                        try:
                            _pos = f"{int(float(_r['HomeClasPos']))}ºvs{int(float(_r['AwayClasPos']))}º"
                        except:
                            _pos = ""
                        _h += f"{_j} <b>{int(_r['FTHG'])}-{int(_r['FTAG'])}</b> <span style='background:{_col};color:#000;font-weight:900;padding:0 5px;border-radius:3px'>{_res}</span> {'🏠Local' if _loc else '✈Visitante'} {_pos} vs {_rival}<br>"
                    return _h + "</div>"
                st.markdown("<div style='display:flex;gap:8px;align-items:flex-start'><div style='flex:1;min-width:0'>" + _bloque_ult6(eqA_cruce) + "</div><div style='flex:1;min-width:0'>" + _bloque_ult6(eqB_cruce) + "</div></div>", unsafe_allow_html=True)
                # --- MINUTOS GOLES: una linea por partido, solo condicion del cruce ---
                def _bloque_minutos():
                    _salida = ["<b>⏱ MINUTOS GOLES (solo condición del cruce)</b>"]
                    _resumen = []
                    _marcadores = []
                    _primer_suyo = []
                    _estado = []
                    _mural_ia = []
                    for _eq_m, _cond_m in [(eqA_cruce, "Local"), (eqB_cruce, "Visitante")]:
                        _up_m = _eq_m.upper().strip()
                        _d_m = df_lc[df_lc['HomeNorm'] == _up_m] if _cond_m == "Local" else df_lc[df_lc['AwayNorm'] == _up_m]
                        _d_m = _d_m.sort_values('Date').iloc[::-1]
                        _salida.append(f"<b>{_eq_m} {_cond_m} ({len(_d_m)} pj)</b>")
                        _partidos_m = []
                        for _, _r_m in _d_m.iterrows():
                            _loc_m = _r_m['HomeNorm'] == _up_m
                            try:
                                _j_m = str(_r_m['jornada_home'] if _loc_m else _r_m['jornada_away']).strip().upper().replace(".0", "")
                                _j_m = _j_m if _j_m.startswith("J") else "J" + _j_m
                            except:
                                _j_m = "J-"
                            try:
                                _pos_m = f"vs{int(float(_r_m['AwayClasPos'] if _loc_m else _r_m['HomeClasPos']))}º"
                            except:
                                _pos_m = ""
                            _fid_m = str(_r_m.get('fixture_id', '')).split('.')[0]
                            _goles_m = []
                            for _e_m in ev_cruce.get(_fid_m, []):
                                if 'missed' in str(_e_m.get('tipo', '')).lower():
                                    continue
                                _goles_m.append((int(_e_m.get('m', 0)), str(_e_m.get('team', '')).upper().strip() == _up_m))
                            _goles_m.sort()
                            _partidos_m.append(_goles_m)
                            if _goles_m:
                                _txt_m = " ".join([f"{_min_m}'{'F' if _fav_m else 'C'}" for _min_m, _fav_m in _goles_m])
                            elif int(_r_m['FTHG']) + int(_r_m['FTAG']) == 0:
                                _txt_m = "sin gol"
                            else:
                                _txt_m = "sin datos minutos"
                            _salida.append(f"{_j_m} {_pos_m} {int(_r_m['FTHG'])}-{int(_r_m['FTAG'])}: {_txt_m}")
                        _n_m = len(_partidos_m)
                        def _sin_gol_m(_desde, _hasta, _lab):
                            _sin = [_g for _g in _partidos_m if not any(_min <= _desde for _min, _f in _g)]
                            if not _sin:
                                return f"al{_desde} nunca sin gol"
                            _con = sum(1 for _g in _sin if any(_desde < _min <= _hasta for _min, _f in _g))
                            return f"al{_desde} {len(_sin)}/{_n_m} -> {_con}/{len(_sin)} {_lab}"
                        _resumen.append(f"{_eq_m} {_cond_m}: {_sin_gol_m(15, 45, 'gol antes HT')} | {_sin_gol_m(30, 45, 'gol 31-45')} | {_sin_gol_m(45, 60, 'gol 46-60')} | {_sin_gol_m(60, 75, 'gol 61-75')} | {_sin_gol_m(75, 200, 'gol 76-90+')}")
                        _primeros_m = []
                        _sin_ht_m = 0
                        for _g in _partidos_m:
                            _g_ht = [(_min, _f) for _min, _f in _g if _min <= 45]
                            if _g_ht:
                                _primeros_m.append(_g_ht[0])
                            else:
                                _sin_ht_m += 1
                        _primeros_m = [f"{_min}'{'F' if _f else 'C'}" for _min, _f in sorted(_primeros_m)]
                        _resumen.append(f"1er gol {_eq_m} {_cond_m}: {' '.join(_primeros_m) if _primeros_m else '-'} (sin gol 1ª parte {_sin_ht_m}/{_n_m})")
                        _ht_dist, _ft_dist = {}, {}
                        _marca2 = _encaja2 = _port0 = _sin_marcar = _g_m = _e_m = _p_m = 0
                        for _, _r_s in _d_m.iterrows():
                            _loc_s = _r_s['HomeNorm'] == _up_m
                            _gf_s = int(_r_s['FTHG']) if _loc_s else int(_r_s['FTAG'])
                            _gc_s = int(_r_s['FTAG']) if _loc_s else int(_r_s['FTHG'])
                            _ht_s = f"{int(_r_s['HTHG'])}-{int(_r_s['HTAG'])}"
                            _ft_s = f"{int(_r_s['FTHG'])}-{int(_r_s['FTAG'])}"
                            _ht_dist[_ht_s] = _ht_dist.get(_ht_s, 0) + 1
                            _ft_dist[_ft_s] = _ft_dist.get(_ft_s, 0) + 1
                            _marca2 += 1 if _gf_s >= 2 else 0
                            _encaja2 += 1 if _gc_s >= 2 else 0
                            _port0 += 1 if _gc_s == 0 else 0
                            _sin_marcar += 1 if _gf_s == 0 else 0
                            if _gf_s > _gc_s: _g_m += 1
                            elif _gf_s == _gc_s: _e_m += 1
                            else: _p_m += 1
                        def _dist_txt(_dist):
                            return ", ".join([f"{_k} {_v}/{_n_m}" for _k, _v in sorted(_dist.items(), key=lambda _x: (-_x[1], _x[0]))])
                        _marcadores.append(f"{_eq_m} {_cond_m}: HT {_dist_txt(_ht_dist)}")
                        _marcadores.append(f"{_eq_m} {_cond_m}: FT {_dist_txt(_ft_dist)}")
                        _marcadores.append(f"{_eq_m} {_cond_m}: marca 2+ {_marca2}/{_n_m} | encaja 2+ {_encaja2}/{_n_m} | portería 0 {_port0}/{_n_m} | sin marcar {_sin_marcar}/{_n_m} | G{_g_m} E{_e_m} P{_p_m} /{_n_m}")
                        _tot2 = {0: 0, 1: 0, 2: 0, 3: 0}
                        _marca_2a = _encaja_2a = _ambas = 0
                        for _g in _partidos_m:
                            _f2 = sum(1 for _min, _f in _g if _min > 45 and _f)
                            _c2 = sum(1 for _min, _f in _g if _min > 45 and not _f)
                            _tot2[min(_f2 + _c2, 3)] += 1
                            _marca_2a += 1 if _f2 else 0
                            _encaja_2a += 1 if _c2 else 0
                            _ambas += 1 if _f2 and any(_min <= 45 and _f for _min, _f in _g) else 0
                        _marcadores.append(f"{_eq_m} {_cond_m}: 2ª parte goles 0:{_tot2[0]} 1:{_tot2[1]} 2:{_tot2[2]} 3+:{_tot2[3]} /{_n_m} | marca 2ª {_marca_2a}/{_n_m} | encaja 2ª {_encaja_2a}/{_n_m} | marca en ambas {_ambas}/{_n_m}")
                        _seg_vent = []
                        for _nom_vent, _desde, _hasta in (("46-60", 46, 60), ("61-75", 61, 75), ("76-90+", 76, 999)):
                            _gol_v = sum(1 for _g in _partidos_m if any(_desde <= _min <= _hasta for _min, _f in _g))
                            _f_v = sum(1 for _g in _partidos_m if any(_desde <= _min <= _hasta and _f for _min, _f in _g))
                            _c_v = sum(1 for _g in _partidos_m if any(_desde <= _min <= _hasta and not _f for _min, _f in _g))
                            _seg_vent.append(f"{_nom_vent} gol {_gol_v}/{_n_m} F{_f_v} C{_c_v}")
                        _marcadores.append(f"{_eq_m} {_cond_m}: ventanas 2ª " + " | ".join(_seg_vent))
                        def _buscar_col(_claves, _lado):
                            for _c in _d_m.columns:
                                _cn = str(_c).lower().replace(" ", "").replace("_", "")
                                if not all(_k in _cn for _k in _claves):
                                    continue
                                _es_local = any(_x in _cn for _x in ("local", "home")) or _cn in ("hs", "hst", "hc", "hf", "hy", "hr")
                                _es_visit = any(_x in _cn for _x in ("visit", "away")) or _cn in ("as", "ast", "ac", "af", "ay", "ar")
                                if _lado == "Local" and _es_local:
                                    return _c
                                if _lado == "Visitante" and _es_visit:
                                    return _c
                            return None
                        def _media_col(_col, _sub):
                            if _col is None or not len(_sub):
                                return None
                            _s = pd.to_numeric(_sub[_col], errors="coerce").dropna()
                            return float(_s.mean()) if len(_s) else None
                        def _fmt_media(_v):
                            return f"{_v:.1f}" if _v is not None else "-"
                        _lado_f = "Local" if _cond_m == "Local" else "Visitante"
                        _lado_c = "Visitante" if _cond_m == "Local" else "Local"
                        _gf_med = sum(1 for _g in _partidos_m for _min, _f in _g if _f) / _n_m if _n_m else 0
                        _gc_med = sum(1 for _g in _partidos_m for _min, _f in _g if not _f) / _n_m if _n_m else 0
                        _gf_ht = sum(1 for _g in _partidos_m for _min, _f in _g if _f and _min <= 45) / _n_m if _n_m else 0
                        _gc_ht = sum(1 for _g in _partidos_m for _min, _f in _g if not _f and _min <= 45) / _n_m if _n_m else 0
                        _mural_ia.append(f"{_eq_m} {_cond_m}: GF {_gf_med:.2f} GC {_gc_med:.2f} | HT GF {_gf_ht:.2f} GC {_gc_ht:.2f}")
                        for _nom_sub, _sub in ((_cond_m, _d_m), ("ult6 " + _cond_m, _d_m.head(6))):
                            _tp_f = _media_col(_buscar_col(["tiro", "puerta"], _lado_f) or _buscar_col(["hst"] if _lado_f == "Local" else ["ast"], _lado_f), _sub)
                            _tp_c = _media_col(_buscar_col(["tiro", "puerta"], _lado_c) or _buscar_col(["hst"] if _lado_c == "Local" else ["ast"], _lado_c), _sub)
                            _tt_f = _media_col(_buscar_col(["tiro", "total"], _lado_f) or _buscar_col(["hs"] if _lado_f == "Local" else ["as"], _lado_f), _sub)
                            _tt_c = _media_col(_buscar_col(["tiro", "total"], _lado_c) or _buscar_col(["hs"] if _lado_c == "Local" else ["as"], _lado_c), _sub)
                            _gf_sub = _gf_med if _nom_sub == _cond_m else (sum(1 for _g in _partidos_m[:6] for _min, _f in _g if _f) / min(6, _n_m) if _n_m else 0)
                            _gc_sub = _gc_med if _nom_sub == _cond_m else (sum(1 for _g in _partidos_m[:6] for _min, _f in _g if not _f) / min(6, _n_m) if _n_m else 0)
                            _conv = f"{_gf_sub / _tp_f * 100:.0f}%" if _tp_f else "-"
                            _leconv = f"{_gc_sub / _tp_c * 100:.0f}%" if _tp_c else "-"
                            _mural_ia.append(f"{_eq_m} {_nom_sub}: tiros puerta F {_fmt_media(_tp_f)} C {_fmt_media(_tp_c)} | totales F {_fmt_media(_tt_f)} C {_fmt_media(_tt_c)} | convierte {_conv} | le convierten {_leconv}")
                        _roja_f = _media_col(_buscar_col(["roja"], _lado_f) or _buscar_col(["hr"] if _lado_f == "Local" else ["ar"], _lado_f), _d_m)
                        _roja_c = _media_col(_buscar_col(["roja"], _lado_c) or _buscar_col(["hr"] if _lado_c == "Local" else ["ar"], _lado_c), _d_m)
                        _mural_ia.append(f"{_eq_m} {_cond_m}: rojas (total) F {int(round(_roja_f * _n_m)) if _roja_f is not None else '-'} C {int(round(_roja_c * _n_m)) if _roja_c is not None else '-'} en {_n_m} pj")
                        _pos_rival = pd.to_numeric(_d_m["AwayClasPos"] if _cond_m == "Local" else _d_m["HomeClasPos"], errors="coerce")
                        _gf_col = pd.to_numeric(_d_m["FTHG"] if _cond_m == "Local" else _d_m["FTAG"], errors="coerce")
                        _gc_col = pd.to_numeric(_d_m["FTAG"] if _cond_m == "Local" else _d_m["FTHG"], errors="coerce")
                        for _zona, _mask in (("vs arriba 1-6", _pos_rival <= 6), ("vs abajo 13+", _pos_rival >= 13)):
                            _nz = int(_mask.fillna(False).sum())
                            if _nz:
                                _mural_ia.append(f"{_eq_m} {_cond_m} {_zona}: {_nz} pj GF {_gf_col[_mask].mean():.2f} GC {_gc_col[_mask].mean():.2f}")
                            else:
                                _mural_ia.append(f"{_eq_m} {_cond_m} {_zona}: 0 pj")
                        _cuenta_gol = {}
                        _total_gol = 0
                        _pen_f_tot = 0
                        for _evs_g in ev_cruce.values():
                            for _e_g in _evs_g:
                                if str(_e_g.get('team', '')).upper().strip() != _up_m:
                                    continue
                                _tipo_g = str(_e_g.get('tipo', '')).lower()
                                if 'missed' in _tipo_g:
                                    continue
                                if 'penalty' in _tipo_g:
                                    _pen_f_tot += 1
                                if 'own' in _tipo_g:
                                    continue
                                _nom_g = str(_e_g.get('goleador', '')).strip().lower()
                                if _nom_g and _nom_g != 'nan':
                                    _partes_g = _nom_g.replace('.', ' ').split()
                                    _clave_g = (_partes_g[0][0] + ' ' + _partes_g[-1]) if len(_partes_g) > 1 else _nom_g
                                    if _clave_g not in _cuenta_gol:
                                        _cuenta_gol[_clave_g] = [0, _nom_g]
                                    _cuenta_gol[_clave_g][0] += 1
                                    if len(_nom_g) > len(_cuenta_gol[_clave_g][1]):
                                        _cuenta_gol[_clave_g][1] = _nom_g
                                    _total_gol += 1
                        if _cuenta_gol:
                            _top_g = sorted(_cuenta_gol.values(), key=lambda _x: -_x[0])[:3]
                            _nombres_g = ", ".join([f"{_nom} {_cnt} ({_cnt / _total_gol * 100:.0f}%)" for _cnt, _nom in _top_g])
                            _mural_ia.append(f"{_eq_m}: goleador {_nombres_g} de {_total_gol} goles")
                        _pen_f = 0
                        _pen_c = 0
                        for _fid_p in _d_m['fixture_id'].astype(str).str.split('.').str[0].tolist() if 'fixture_id' in _d_m.columns else []:
                            for _e_p in ev_cruce.get(_fid_p, []):
                                _tipo_p = str(_e_p.get('tipo', '')).lower()
                                if 'penalty' not in _tipo_p or 'missed' in _tipo_p:
                                    continue
                                if str(_e_p.get('team', '')).upper().strip() == _up_m:
                                    _pen_f += 1
                                else:
                                    _pen_c += 1
                        _mural_ia.append(f"{_eq_m} {_cond_m}: penaltis F {_pen_f} (total {_pen_f_tot}) C {_pen_c} en {_n_m} pj")
                        _tp_f_b = _media_col(_buscar_col(["tiro", "puerta"], _lado_f) or _buscar_col(["hst"] if _lado_f == "Local" else ["ast"], _lado_f), _d_m)
                        _tp_c_b = _media_col(_buscar_col(["tiro", "puerta"], _lado_c) or _buscar_col(["hst"] if _lado_c == "Local" else ["ast"], _lado_c), _d_m)
                        _tt_f_b = _media_col(_buscar_col(["tiro", "total"], _lado_f) or _buscar_col(["hs"] if _lado_f == "Local" else ["as"], _lado_f), _d_m)
                        _tt_c_b = _media_col(_buscar_col(["tiro", "total"], _lado_c) or _buscar_col(["hs"] if _lado_c == "Local" else ["as"], _lado_c), _d_m)
                        _cn_f_b = _media_col(_buscar_col(["corner"], _lado_f) or _buscar_col(["hc"] if _lado_f == "Local" else ["ac"], _lado_f), _d_m)
                        _cn_c_b = _media_col(_buscar_col(["corner"], _lado_c) or _buscar_col(["hc"] if _lado_c == "Local" else ["ac"], _lado_c), _d_m)
                        def _esp_b(_v, _min):
                            return f"{_v * _min / 90:.1f}" if _v is not None else "-"
                        _tramos_b = []
                        for _min_b in (30, 45, 60, 75):
                            _corn_tot_b = (_cn_f_b + _cn_c_b) * _min_b / 90 if _cn_f_b is not None and _cn_c_b is not None else None
                            _tramos_b.append(f"al{_min_b} TP F{_esp_b(_tp_f_b, _min_b)} C{_esp_b(_tp_c_b, _min_b)} TT F{_esp_b(_tt_f_b, _min_b)} C{_esp_b(_tt_c_b, _min_b)} corn F{_esp_b(_cn_f_b, _min_b)} C{_esp_b(_cn_c_b, _min_b)} tot{f'{_corn_tot_b:.1f}' if _corn_tot_b is not None else '-'}")
                        _mural_ia.append(f"{_eq_m} {_cond_m} IA LIVE BASE: esperado " + " | ".join(_tramos_b))
                        _conv_b = f"{_gf_med / _tp_f_b * 100:.0f}%" if _tp_f_b else "-"
                        _leconv_b = f"{_gc_med / _tp_c_b * 100:.0f}%" if _tp_c_b else "-"
                        _mural_ia.append(f"{_eq_m} {_cond_m} IA LIVE PESO: gol esperado hoy = TP hoy x convierte {_conv_b} ; rival = TP rival hoy x le convierten {_leconv_b} ; si TP hoy igual o mayor que esperado al minuto y goles hoy menor que gol esperado hoy, subir gol ; si TP hoy menor que 60% del esperado, bajar aunque el historial sea bueno ; corners igual contra corn tot esperado")
                        _suyo_m = sum(1 for _g in _partidos_m if [(_min, _f) for _min, _f in _g if _min <= 45] and [(_min, _f) for _min, _f in _g if _min <= 45][0][1])
                        _primer_suyo.append(f"{_eq_m} {_cond_m} {_suyo_m}/{_n_m}")
                        for _corte in (45, 60, 75):
                            _seg = []
                            for _nom_est, _cond_est in (("ganando", lambda _d: _d > 0), ("empatando", lambda _d: _d == 0), ("perdiendo", lambda _d: _d < 0)):
                                _veces = _sig_f = _sig_c = _sig_sin = 0
                                for _g in _partidos_m:
                                    _dif = sum(1 if _f else -1 for _min, _f in _g if _min <= _corte)
                                    if not _cond_est(_dif):
                                        continue
                                    _veces += 1
                                    _despues = [(_min, _f) for _min, _f in _g if _min > _corte]
                                    if not _despues:
                                        _sig_sin += 1
                                    elif _despues[0][1]:
                                        _sig_f += 1
                                    else:
                                        _sig_c += 1
                                _seg.append(f"{_nom_est} {_veces} -> sig F{_sig_f} C{_sig_c} sin{_sig_sin}")
                            _estado.append(f"{_eq_m} {_cond_m} al{_corte}: " + " | ".join(_seg))
                        _tras = []
                        for _nom_tras, _es_favor in (("tras marcar", True), ("tras encajar", False)):
                            _veces = _en10_f = _en10_c = _en10_sin = 0
                            for _g in _partidos_m:
                                for _i, (_min, _f) in enumerate(_g):
                                    if _f != _es_favor:
                                        continue
                                    _veces += 1
                                    _sig = _g[_i + 1] if _i + 1 < len(_g) else None
                                    if _sig is None or _sig[0] > _min + 10:
                                        _en10_sin += 1
                                    elif _sig[1]:
                                        _en10_f += 1
                                    else:
                                        _en10_c += 1
                            _tras.append(f"{_nom_tras} {_veces} -> en 10' F{_en10_f} C{_en10_c} sin{_en10_sin}")
                        _estado.append(f"{_eq_m} {_cond_m}: " + " | ".join(_tras))
                        for _nom_emp, _es_cero in (("0-0", True), ("empate", False)):
                            _seg_emp = []
                            for _corte in (10, 20, 30, 45, 60, 75):
                                _veces = _gol10 = _gol10_f = _gol10_c = 0
                                for _g in _partidos_m:
                                    _antes = [(_min, _f) for _min, _f in _g if _min <= _corte]
                                    if _es_cero and _antes:
                                        continue
                                    if not _es_cero and sum(1 if _f else -1 for _min, _f in _antes) != 0:
                                        continue
                                    _veces += 1
                                    _sig = [(_min, _f) for _min, _f in _g if _corte < _min <= _corte + 10]
                                    if _sig:
                                        _gol10 += 1
                                        if _sig[0][1]:
                                            _gol10_f += 1
                                        else:
                                            _gol10_c += 1
                                _seg_emp.append(f"al{_corte} {_veces} -> gol10' {_gol10}/{_veces} F{_gol10_f} C{_gol10_c}" if _veces else f"al{_corte} 0")
                            _estado.append(f"{_eq_m} {_cond_m} {_nom_emp}: " + " | ".join(_seg_emp))
                        def _final_txt(_dif_final):
                            return "G" if _dif_final > 0 else ("E" if _dif_final == 0 else "P")
                        _seg_ht = []
                        for _nom_est, _cond_est in (("HT ganando", lambda _d: _d > 0), ("HT empate", lambda _d: _d == 0), ("HT perdiendo", lambda _d: _d < 0)):
                            _veces = _fin_g = _fin_e = _fin_p = 0
                            for _g in _partidos_m:
                                _dif_ht = sum(1 if _f else -1 for _min, _f in _g if _min <= 45)
                                if not _cond_est(_dif_ht):
                                    continue
                                _veces += 1
                                _fin = _final_txt(sum(1 if _f else -1 for _min, _f in _g))
                                if _fin == "G": _fin_g += 1
                                elif _fin == "E": _fin_e += 1
                                else: _fin_p += 1
                            _seg_ht.append(f"{_nom_est} {_veces} -> G{_fin_g} E{_fin_e} P{_fin_p}")
                        _estado.append(f"{_eq_m} {_cond_m}: " + " | ".join(_seg_ht))
                        _seg_1 = []
                        for _nom_1, _es_favor in (("marca 1º", True), ("encaja 1º", False)):
                            _veces = _fin_g = _fin_e = _fin_p = 0
                            for _g in _partidos_m:
                                if not _g or _g[0][1] != _es_favor:
                                    continue
                                _veces += 1
                                _fin = _final_txt(sum(1 if _f else -1 for _min, _f in _g))
                                if _fin == "G": _fin_g += 1
                                elif _fin == "E": _fin_e += 1
                                else: _fin_p += 1
                            _seg_1.append(f"{_nom_1} {_veces} -> G{_fin_g} E{_fin_e} P{_fin_p}")
                        _estado.append(f"{_eq_m} {_cond_m}: " + " | ".join(_seg_1))
                        _salida.append("")
                    _salida.append("<b>MARCADORES (Local-Visitante)</b>")
                    _salida += _marcadores
                    _salida.append("1er gol suyo en 1ª parte: " + " | ".join(_primer_suyo))
                    _salida.append("")
                    _salida.append("<b>SIN GOL -> GOL DESPUÉS</b>")
                    _salida += _resumen
                    _salida.append("")
                    _salida.append("<b>ESTADO -> SIGUIENTE GOL</b>")
                    _salida += _estado
                    _salida.append("")
                    _salida.append("<b>MURAL IA</b>")
                    _salida += _mural_ia
                    return "<div style='font-family:monospace;font-size:11px;background:#000;color:#e8e8e8;border:1px solid #333;border-radius:8px;padding:8px;margin:10px 0;line-height:1.7'>" + "<br>".join(_salida) + "</div>"
                st.markdown(_bloque_minutos(), unsafe_allow_html=True)
                _coins = []
                def _liga_de_cab(_eq):
                    if liga_cruce_sel != "TODAS":
                        return str(liga_cruce_sel)
                    _d_cab = df_cruce[(df_cruce['HomeNorm'] == _eq.upper().strip()) | (df_cruce['AwayNorm'] == _eq.upper().strip())]
                    return str(_d_cab['League'].astype(str).mode().iloc[0]) if not _d_cab.empty else "-"
                def _n_eq_liga_cab(_lg):
                    _dl_cab = df_cruce[df_cruce['League'].astype(str) == _lg]
                    return len(pd.concat([_dl_cab['HomeTeam'], _dl_cab['AwayTeam']]).dropna().astype(str).unique())
                _lgA_cab, _lgB_cab = _liga_de_cab(eqA_cruce), _liga_de_cab(eqB_cruce)
                if _lgA_cab == _lgB_cab:
                    _cab_liga = f"LIGA: {_lgA_cab} {_n_eq_liga_cab(_lgA_cab)} equipos<br>"
                else:
                    _cab_liga = f"LIGA LOCAL: {_lgA_cab} {_n_eq_liga_cab(_lgA_cab)} equipos<br>LIGA VISITANTE: {_lgB_cab} {_n_eq_liga_cab(_lgB_cab)} equipos<br>"
                _coins.append(f"<b>{_cab_liga}{_clas_equipo(eqA_cruce)} {eqA_cruce} (Local)<br>{_clas_equipo(eqB_cruce)} {eqB_cruce} (Visitante)</b>")
                _expA = (_pct_mural(_mA, "GF_aj_Local") + _pct_mural(_mB, "GC_aj_Visitante")) / 2
                _expB = (_pct_mural(_mB, "GF_aj_Visitante") + _pct_mural(_mA, "GC_aj_Local")) / 2
                _expA_ht = (_pct_mural(_mA, "GF_HT_aj_Local") + _pct_mural(_mB, "GC_HT_aj_Visitante")) / 2
                _expB_ht = (_pct_mural(_mB, "GF_HT_aj_Visitante") + _pct_mural(_mA, "GC_HT_aj_Local")) / 2
                if _expA > 0 and _expB > 0:
                    _lam = _expA + _expB
                    _lam_ht = _expA_ht + _expB_ht
                    _p_o15 = 1 - _math_live.exp(-_lam) * (1 + _lam)
                    _p_o25 = 1 - _math_live.exp(-_lam) * (1 + _lam + _lam ** 2 / 2)
                    _p_ht05 = 1 - _math_live.exp(-_lam_ht)
                    _p_ht15 = 1 - _math_live.exp(-_lam_ht) * (1 + _lam_ht)
                    _p_marcaA = 1 - _math_live.exp(-_expA)
                    _p_marcaB = 1 - _math_live.exp(-_expB)
                    _p_btts = _p_marcaA * _p_marcaB
                    _coins.append(f"📐 <b>PRONOSTICO GF/GC:</b><br>&nbsp;&nbsp;Esperados {_expA:.2f} - {_expB:.2f} (total {_lam:.2f})<br>&nbsp;&nbsp;Over 1,5 <b>{_p_o15*100:.0f}%</b> | Over 2,5 <b>{_p_o25*100:.0f}%</b><br>&nbsp;&nbsp;BTTS SI <b>{_p_btts*100:.0f}%</b><br>&nbsp;&nbsp;{eqA_cruce} marca {_p_marcaA*100:.0f}%<br>&nbsp;&nbsp;{eqB_cruce} encaja {_pct_mural(_mB, 'Encaja_%_Visitante'):.0f}%<br>&nbsp;&nbsp;{eqB_cruce} marca {_p_marcaB*100:.0f}%<br>&nbsp;&nbsp;{eqA_cruce} encaja {_pct_mural(_mA, 'Encaja_%_Local'):.0f}%<br>&nbsp;&nbsp;HT Over 0,5 <b>{_p_ht05*100:.0f}%</b> | HT Over 1,5 <b>{_p_ht15*100:.0f}%</b><br>&nbsp;&nbsp;Esperados HT {_lam_ht:.2f}")
                _corn_coin = []
                _corn_med = []
                for _eq_corn, _cond_corn in [(eqA_cruce, "Local"), (eqB_cruce, "Visitante")]:
                    _up_corn = _eq_corn.upper().strip()
                    _df_corn = df_lc[df_lc['HomeNorm'] == _up_corn] if _cond_corn == "Local" else df_lc[df_lc['AwayNorm'] == _up_corn]
                    _df_corn = _df_corn.sort_values('Date').iloc[::-1]
                    _cf = pd.to_numeric(_df_corn["HC"] if _cond_corn == "Local" else _df_corn["AC"], errors="coerce").fillna(0)
                    _cc = pd.to_numeric(_df_corn["AC"] if _cond_corn == "Local" else _df_corn["HC"], errors="coerce").fillna(0)
                    _ct = _cf + _cc
                    if len(_df_corn) and float(_ct.sum()) > 0:
                        _corn_med.append((float(_cf.mean()), float(_cc.mean())))
                        _corn_coin.append(f"&nbsp;&nbsp;{_eq_corn} {_cond_corn}: F {_cf.mean():.1f} C {_cc.mean():.1f} total {_ct.mean():.1f} | ult6 {_ct.head(6).mean():.1f} | Over 9,5 {(_ct > 9.5).mean() * 100:.0f}%")
                if len(_corn_med) == 2:
                    _corn_esp = ((_corn_med[0][0] + _corn_med[1][1]) + (_corn_med[1][0] + _corn_med[0][1])) / 2
                    _coins.append("🚩 <b>CÓRNERES:</b><br>" + "<br>".join(_corn_coin) + f"<br>&nbsp;&nbsp;Esperados cruce <b>{_corn_esp:.1f}</b>")
                _cache_ult6_coin = {}
                def _ult6_coin(_eq, _cond, _et):
                    _clave = (_eq, _cond, _et)
                    if _clave in _cache_ult6_coin:
                        return _cache_ult6_coin[_clave]
                    _up = _eq.upper().strip()
                    if _cond == "Local":
                        _d = df_lc[df_lc['HomeNorm'] == _up]
                    elif _cond == "Visitante":
                        _d = df_lc[df_lc['AwayNorm'] == _up]
                    else:
                        _d = df_lc[(df_lc['HomeNorm'] == _up) | (df_lc['AwayNorm'] == _up)]
                    _d = _d.sort_values('Date').tail(6).iloc[::-1]
                    _tot = _d['FTHG'] + _d['FTAG']
                    _ht = _d['HTHG'] + _d['HTAG']
                    _btts = (_d['FTHG'] > 0) & (_d['FTAG'] > 0)
                    _mascaras = {
                        "BTTS SI": _btts, "HT 0,5": _ht > 0.5, "Over 1,5": _tot > 1.5,
                        "Over 2,5": _tot > 2.5, "Over 2,5 + BTTS SI": (_tot > 2.5) & _btts,
                        "HT 0,5 + Over 2,5": (_ht > 0.5) & (_tot > 2.5), "Over 3,5": _tot > 3.5,
                        "Goles 2ª parte 2+": (_tot - _ht) >= 2, "BTTS NO": ~_btts,
                        "HT Under 0,5": _ht < 0.5, "Under 1,5": _tot < 1.5,
                        "Under 2,5": _tot < 2.5, "Under 3,5": _tot < 3.5,
                        "Under 1,5 2ª parte": (_tot - _ht) < 1.5,
                    }
                    _ok = _mascaras.get(_et, _tot > 99).tolist()
                    _partes = []
                    for (_i, _r), _cumple in zip(_d.iterrows(), _ok):
                        _loc = _r['HomeNorm'] == _up
                        try:
                            _j = str(_r['jornada_home'] if _loc else _r['jornada_away']).strip().upper().replace(".0", "")
                            _j = _j if _j.startswith("J") else "J" + _j
                        except:
                            _j = "J-"
                        try:
                            _pos = int(float(_r['AwayClasPos'] if _loc else _r['HomeClasPos']))
                            _vs = f"vs{_pos}º"
                        except:
                            _vs = ""
                        _marca = "<span style='color:#00a152;font-weight:900'>✓</span>" if _cumple else "<span style='color:#ff2a2a;font-weight:900'>✗</span>"
                        if _et in ("HT 0,5", "HT Under 0,5"):
                            _flecha = "➜1,5" if _et == "HT 0,5" and int(_r['HTHG']) + int(_r['HTAG']) >= 2 else ""
                            _partes.append(f"{_j}:{int(_r['HTHG'])}-{int(_r['HTAG'])}{_vs}{_marca}{_flecha}")
                        else:
                            _partes.append(f"{_j}:{int(_r['FTHG'])}-{int(_r['FTAG'])}{_vs}{_marca}")
                    _txt = "<br>".join([f"&nbsp;&nbsp;&nbsp;&nbsp;{_p}" for _p in _partes])
                    _cache_ult6_coin[_clave] = _txt
                    return _txt
                def _ht15_dentro(_eq, _cond):
                    _up = _eq.upper().strip()
                    _d = df_lc[df_lc['HomeNorm'] == _up] if _cond == "Local" else df_lc[df_lc['AwayNorm'] == _up]
                    _ht = _d['HTHG'] + _d['HTAG']
                    _n05 = int((_ht > 0.5).sum())
                    _n15 = int((_ht > 1.5).sum())
                    return f" ➜HT1,5 {_n15}/{_n05} ({_n15 / _n05 * 100:.1f}% de los 0,5)" if _n05 else ""
                for _et, _kA, _kB in [
                    ("BTTS SI", "BTTS_SI_Local_%", "BTTS_SI_Visitante_%"),
                    ("HT 0,5", "HT_Over05_Local_%", "HT_Over05_Visitante_%"),
                    ("Over 1,5", "Over15_Local_%", "Over15_Visitante_%"),
                    ("Over 2,5", "Over25_Local_%", "Over25_Visitante_%"),
                    ("Over 2,5 + BTTS SI", "Over25_BTTS_Local_%", "Over25_BTTS_Visitante_%"),
                    ("HT 0,5 + Over 2,5", "HT05_Over25_Local_%", "HT05_Over25_Visitante_%"),
                    ("Over 3,5", "Over35_Local_%", "Over35_Visitante_%"),
                    ("Goles 2ª parte 2+", "Over15_2P_Local_%", "Over15_2P_Visitante_%"),
                    ("BTTS NO", "BTTS_NO_Local_%", "BTTS_NO_Visitante_%"),
                    ("HT Under 0,5", "HT_Under05_Local_%", "HT_Under05_Visitante_%"),
                    ("Under 1,5", "Under15_Local_%", "Under15_Visitante_%"),
                    ("Under 2,5", "Under25_Local_%", "Under25_Visitante_%"),
                    ("Under 3,5", "Under35_Local_%", "Under35_Visitante_%"),
                    ("Under 1,5 2ª parte", "Under15_2P_Local_%", "Under15_2P_Visitante_%"),
                ]:
                    _pa = _pct_mural(_mA, _kA)
                    _pb = _pct_mural(_mB, _kB)
                    if (_pa > 50 and _pb > 50) or _et == "HT 0,5":
                        def _sub_coin(_p, _d, _kp):
                            _ku = _kp.replace("_%", "_Ult4")
                            _base = {"BTTS SI": 55, "HT 0,5": 72, "Over 1,5": 78, "Over 2,5": 56, "Over 2,5 + BTTS SI": 38, "HT 0,5 + Over 2,5": 42, "Over 3,5": 35, "Goles 2ª parte 2+": 45, "BTTS NO": 45, "HT Under 0,5": 28, "Under 1,5": 22, "Under 2,5": 44, "Under 3,5": 65, "Under 1,5 2ª parte": 55}.get(_et)
                            _adj = round((_p + _base) / 2, 1) if _base else None
                            if _ku not in _d:
                                return f"{_p:.1f}%", None
                            try:
                                _un, _ud = [float(_x) for _x in str(_d[_ku]).split("/")]
                                _ur = _un / _ud if _ud else 0
                            except:
                                return f"{_p:.1f}%", None
                            if (_ur == 1 and _p < 65) or (_p >= 65 and _ur <= 0.2):
                                _col = "#ff2a2a"
                            elif _p >= 75 or (_p > 50 and _ur < 0.6):
                                _col = "#ffd600"
                            elif _p > 50 and _ur >= 0.6:
                                _col = "#00c853"
                            else:
                                _col = ""
                            _t = f"{_p:.1f}% [ult4 {_d[_ku]}]"
                            _html = f"<span style='text-decoration:underline;text-decoration-color:{_col};text-decoration-thickness:3px;text-underline-offset:3px'>{_t}</span>" if _col else _t
                            return _html, _adj
                        _ha, _adja = _sub_coin(_pa, _mA, _kA)
                        _hb, _adjb = _sub_coin(_pb, _mB, _kB)
                        _glob = f" => <span style='color:#9c27b0;font-weight:900'>{round((_adja + _adjb) / 2, 1):.1f}%</span>" if _adja is not None and _adjb is not None else ""
                        _coins.append(f"{'🔥' if _pa > 50 and _pb > 50 else '⚠ NO COINCIDE'} <b>{_et}:</b><div style='display:flex;gap:8px;align-items:flex-start'><div style='flex:1;min-width:0'>&nbsp;&nbsp;{eqA_cruce} Local:<br>&nbsp;&nbsp;{_ha}{'<br>&nbsp;&nbsp;' + _ht15_dentro(eqA_cruce, 'Local') if _et == 'HT 0,5' else ''}<br>&nbsp;&nbsp;Total:<br>{_ult6_coin(eqA_cruce, 'Total', _et)}<br>&nbsp;&nbsp;Local:<br>{_ult6_coin(eqA_cruce, 'Local', _et)}</div><div style='flex:1;min-width:0'>&nbsp;&nbsp;{eqB_cruce} Visitante:<br>&nbsp;&nbsp;{_hb}{_glob}{'<br>&nbsp;&nbsp;' + _ht15_dentro(eqB_cruce, 'Visitante') if _et == 'HT 0,5' else ''}<br>&nbsp;&nbsp;Total:<br>{_ult6_coin(eqB_cruce, 'Total', _et)}<br>&nbsp;&nbsp;Visitante:<br>{_ult6_coin(eqB_cruce, 'Visitante', _et)}</div></div>")
                    if _et == "HT 0,5" and (_vA or _vB):
                        _vh = "⏱ <b>VENTANAS 1ª PARTE:</b>"
                        for _nom_v, _d_v, _cond_v in [(eqA_cruce, _vA, "Local"), (eqB_cruce, _vB, "Visitante")]:
                            _vh += f"<br><b>{_nom_v} {_cond_v}</b>"
                            for _tag_v, _lab_v in [("V0115", "01-15"), ("V1630", "16-30"), ("V3145", "31-45+")]:
                                _vh += f"<br>&nbsp;&nbsp;{_lab_v}: gol {_pct_mural(_d_v, f'{_tag_v}_Totales_{_cond_v}_%'):.1f}% [ult4 {_d_v.get(f'{_tag_v}_Totales_{_cond_v}_Ult4', '-')}] | marca {_pct_mural(_d_v, f'{_tag_v}_Favor_{_cond_v}_%'):.1f}% | encaja {_pct_mural(_d_v, f'{_tag_v}_Contra_{_cond_v}_%'):.1f}%"
                        _vh += "<br><b>Cruce:</b> " + " | ".join([f"{_lab_v} <span style='color:#9c27b0;font-weight:900'>{(_pct_mural(_vA, f'{_tag_v}_Totales_Local_%') + _pct_mural(_vB, f'{_tag_v}_Totales_Visitante_%')) / 2:.1f}%</span>" for _tag_v, _lab_v in [("V0115", "01-15"), ("V1630", "16-30"), ("V3145", "31-45+")]])
                        _liga_v = str(_vA.get("Liga", "") or _vB.get("Liga", ""))
                        _equipos_liga_v = [_d_l for _d_l in _vent.values() if str(_d_l.get("Liga", "")) == _liga_v] if _liga_v else []
                        if _equipos_liga_v:
                            _base_v = []
                            for _tag_v, _lab_v in [("V0115", "01-15"), ("V1630", "16-30"), ("V3145", "31-45+"), ("V4660", "46-60"), ("V6175", "61-75"), ("V7690", "76-90+")]:
                                _vals_v = [_pct_mural(_d_l, f"{_tag_v}_Totales_Total_%") for _d_l in _equipos_liga_v]
                                _base_v.append(f"{_lab_v} {sum(_vals_v) / len(_vals_v):.1f}%")
                            _vh += f"<br><b>Liga {_liga_v} gol en franja:</b> " + " | ".join(_base_v)
                        _coins.append(_vh)
                if _coins:
                    _hueco_coins.markdown("<div style='font-family:monospace;font-size:11px;background:#e3efe0;color:#000;border:1px solid #000;border-radius:8px;padding:8px;margin:10px 0;line-height:1.7'><b>COINCIDENCIAS CRUCE - A Local + B Visitante (los 2 > 50%)</b><br>" + "<br>".join([_c for _c in _coins if not _c.startswith("⏱ <b>VENTANAS")]) + "</div>", unsafe_allow_html=True)
                else:
                    _hueco_coins.markdown("<div style='font-family:monospace;font-size:11px;background:#fff;color:#000;border:1px solid #000;border-radius:8px;padding:8px;margin:10px 0'>COINCIDENCIAS CRUCE: ninguna con los 2 > 50% en A Local + B Visitante</div>", unsafe_allow_html=True)
                # --- BOTON COPIAR COINCIDENCIAS + LIGA ---
                import html as _html_cl, re as _re_cl, streamlit.components.v1 as _comp_cl
                def _limpio_cl(_s):
                    _s = str(_s or "").replace("</div>", "\n").replace("<br>", "\n")
                    _s = _re_cl.sub(r"<[^>]+>", "", _s)
                    _s = _html_cl.unescape(_s).replace("\xa0", " ")
                    return "\n".join([_re_cl.sub(r"[ \t]+", " ", _l).strip() for _l in _s.split("\n") if _l.strip()])
                _partes_cl = []
                if _coins:
                    _partes_cl.append("COINCIDENCIAS CRUCE - A Local + B Visitante (los 2 > 50%)\n" + _limpio_cl("<br>".join(_coins)))
                try:
                    _ligas_cl = []
                    for _eq_cl in [eqA_cruce, eqB_cruce]:
                        if liga_cruce_sel != "TODAS":
                            _lg_cl = str(liga_cruce_sel)
                        else:
                            _d_cl = df_cruce[(df_cruce['HomeNorm'] == _eq_cl.upper().strip()) | (df_cruce['AwayNorm'] == _eq_cl.upper().strip())]
                            _lg_cl = str(_d_cl['League'].astype(str).mode().iloc[0]) if not _d_cl.empty else "-"
                        if _lg_cl not in _ligas_cl:
                            _ligas_cl.append(_lg_cl)
                    for _lg_cl in _ligas_cl:
                        _dl_cl = df_cruce[df_cruce['League'].astype(str) == _lg_cl]
                        _t_cl = len(_dl_cl)
                        if not _t_cl:
                            continue
                        _neq_cl = len(pd.concat([_dl_cl['HomeTeam'], _dl_cl['AwayTeam']]).dropna().astype(str).unique())
                        _pj_cl = _neq_cl / 2 if _neq_cl else 1
                        _nj_cl = max(int(round(_t_cl / _pj_cl)) if _pj_cl else 1, 1)
                        def _fila_cl(_lab_cl, _n_cl):
                            return f"{_lab_cl} {_n_cl}/{_t_cl} ({_n_cl/_t_cl*100:.1f}%) - {_n_cl/_nj_cl:.1f}/{_pj_cl:.0f}"
                        _b_cl = int(((_dl_cl['FTHG'] > 0) & (_dl_cl['FTAG'] > 0)).sum())
                        _o15_cl = int(((_dl_cl['FTHG'] + _dl_cl['FTAG']) > 1.5).sum())
                        _o25_cl = int(((_dl_cl['FTHG'] + _dl_cl['FTAG']) > 2.5).sum())
                        _ht_cl = int(((_dl_cl['HTHG'] + _dl_cl['HTAG']) > 0.5).sum())
                        _partes_cl.append(f"LIGA: {_lg_cl} -\n" + "\n".join([_fila_cl("BTTS SI", _b_cl), _fila_cl("BTTS NO", _t_cl - _b_cl), _fila_cl("HT 0,5", _ht_cl), _fila_cl("Over 1,5", _o15_cl), _fila_cl("Over 2,5", _o25_cl), _fila_cl("Under 2,5", _t_cl - _o25_cl)]))
                except:
                    pass
                _txt_cl = "\n\n".join([_p for _p in _partes_cl if _p.strip()])
                _comp_cl.html(f"""
                <textarea id="txt_coins_liga" style="position:absolute;left:-9999px">{_html_cl.escape(_txt_cl)}</textarea>
                <button onclick="navigator.clipboard.writeText(document.getElementById('txt_coins_liga').value).then(()=>{{let b=document.getElementById('btn_coins_liga'); b.innerText='✓ COPIADO'; b.style.background='#0f8105'; setTimeout(()=>{{b.innerText='📋 COPIAR COINCIDENCIAS + LIGA'; b.style.background='#0A2342'}},1200)}})" id="btn_coins_liga" style="width:100%;background:#0A2342;color:white;border:none;border-radius:6px;padding:12px;font-weight:900;cursor:pointer">📋 COPIAR COINCIDENCIAS + LIGA</button>
                """, height=55, scrolling=False)
                VERDE_F2 = "background:#00c853;color:#000;font-weight:900;padding:1px 6px;border-radius:4px"
                def fire_f2(pct):
                    return "🔥 " if pct > 50 else ""
                def cell_f2(n, den, pct, pct_other, es_ht00=False):
                    if es_ht00 and den == 0:
                        return "- (-%)"
                    txt = f"{n}/{den} ({pct:.1f}%)"
                    if pct > 50 and pct_other > 50:
                        return f"<span style='{VERDE_F2}'>{txt}</span>"
                    if pct > 50:
                        return f"<span style='background:#D9D9D9;color:#000;font-weight:900;padding:1px 6px;border-radius:4px'>{txt}</span>"
                    return txt
                def bloque_f2(nombre, sX, sY):
                    nT, nL, nV = sX['T']['n'], sX['L']['n'], sX['V']['n']
                    h = f"<div style='font-family:monospace;font-size:12px;background:#fff;color:#000;border:1px solid #000;border-radius:8px;padding:8px;margin:10px 0;line-height:1.9'>"
                    h += "<div style='font-weight:900;"
                    h += "font-size:13px'>"
                    h += nombre + " " + str(nT) + "/"
                    h += str(nT) + " FIX2 [Local:"
                    h += str(nL) + "/" + str(nL)
                    h += " Visitante:" + str(nV) + "/"
                    h += str(nV) + "]</div>"
                    bT = cell_f2(sX['T']['BTTS_n'], nT,
                        sX['T']['BTTS_pct'], sY['T']['BTTS_pct'])
                    bL = cell_f2(sX['L']['BTTS_n'], nL,
                        sX['L']['BTTS_pct'], sY['L']['BTTS_pct'])
                    bV = cell_f2(sX['V']['BTTS_n'], nV,
                        sX['V']['BTTS_pct'], sY['V']['BTTS_pct'])
                    # Fuego cruce: A Local + B Visitante
                    es_A_btts = (nombre == eqA_cruce)
                    if es_A_btts:
                        coin_btts = sX['L']['BTTS_pct'] > 50
                        coin_btts = coin_btts and sY['V']['BTTS_pct'] > 50
                    else:
                        coin_btts = sX['V']['BTTS_pct'] > 50
                        coin_btts = coin_btts and sY['L']['BTTS_pct'] > 50
                    fL_btts = "🔥 " if es_A_btts and coin_btts else ""
                    fV_btts = "🔥 " if (not es_A_btts) and coin_btts else ""
                    # G/E/P con fuego cruzado
                    es_A_gep = (nombre == eqA_cruce)
                    if es_A_gep:
                        fL_G = "🔥 " if sX['L']['G_pct'] > 50 and sY['V']['P_pct'] > 50 else ""
                        fL_E = "🔥 " if sX['L']['E_pct'] > 50 and sY['V']['E_pct'] > 50 else ""
                        fL_P = "🔥 " if sX['L']['P_pct'] > 50 and sY['V']['G_pct'] > 50 else ""
                        fV_G = fV_E = fV_P = ""
                    else:
                        fV_P = "🔥 " if sX['V']['P_pct'] > 50 and sY['L']['G_pct'] > 50 else ""
                        fV_E = "🔥 " if sX['V']['E_pct'] > 50 and sY['L']['E_pct'] > 50 else ""
                        fV_G = "🔥 " if sX['V']['G_pct'] > 50 and sY['L']['P_pct'] > 50 else ""
                        fL_G = fL_E = fL_P = ""
                    h += "<div style='border-bottom:1px solid #D9D9D9;padding-bottom:3px;margin-bottom:3px'><b>G/E/P:</b> Total G " + cell_f2(sX['T']['G_n'], nT, sX['T']['G_pct'], sY['T']['G_pct']) + " / E " + cell_f2(sX['T']['E_n'], nT, sX['T']['E_pct'], sY['T']['E_pct']) + " / P " + cell_f2(sX['T']['P_n'], nT, sX['T']['P_pct'], sY['T']['P_pct']) + "</div>"
                    h += "<div style='padding-left:14px'>Local " + fL_G + "G " + cell_f2(sX['L']['G_n'], nL, sX['L']['G_pct'], sY['L']['G_pct']) + " / " + fL_E + "E " + cell_f2(sX['L']['E_n'], nL, sX['L']['E_pct'], sY['L']['E_pct']) + " / " + fL_P + "P " + cell_f2(sX['L']['P_n'], nL, sX['L']['P_pct'], sY['L']['P_pct']) + "</div>"
                    h += "<div style='padding-left:14px'>Visitante " + fV_G + "G " + cell_f2(sX['V']['G_n'], nV, sX['V']['G_pct'], sY['V']['G_pct']) + " / " + fV_E + "E " + cell_f2(sX['V']['E_n'], nV, sX['V']['E_pct'], sY['V']['E_pct']) + " / " + fV_P + "P " + cell_f2(sX['V']['P_n'], nV, sX['V']['P_pct'], sY['V']['P_pct']) + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Local G: " + sX['L'].get('J_G', '') + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Local E: " + sX['L'].get('J_E', '') + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Local P: " + sX['L'].get('J_P', '') + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Visitante G: " + sX['V'].get('J_G', '') + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Visitante E: " + sX['V'].get('J_E', '') + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Visitante P: " + sX['V'].get('J_P', '') + "</div>"
                    h += "<hr style='border:none;border-top:1px solid #000;margin:6px 0'>"
                    h += "<div><b>BTTS SI:</b> Total " + bT + " | " + fL_btts + "Local " + bL + " | " + fV_btts + "Visitante " + bV + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Local: " + sX['L'].get('J_BTTS', '') + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Visitante: " + sX['V'].get('J_BTTS', '') + "</div>"
                    # quitado BTTS SI G/E/P - no es pre-partido
                    # BTTS NO
                    bnT = cell_f2(nT - sX['T']['BTTS_n'], nT,
                        round(100 - sX['T']['BTTS_pct'], 1),
                        round(100 - sY['T']['BTTS_pct'], 1))
                    bnL = cell_f2(nL - sX['L']['BTTS_n'], nL,
                        round(100 - sX['L']['BTTS_pct'], 1),
                        round(100 - sY['L']['BTTS_pct'], 1))
                    bnV = cell_f2(nV - sX['V']['BTTS_n'], nV,
                        round(100 - sX['V']['BTTS_pct'], 1),
                        round(100 - sY['V']['BTTS_pct'], 1))
                    h += "<div><b>BTTS NO:</b> Total " + bnT + " | Local " + bnL + " | Visitante " + bnV + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Local: " + sX['L'].get('J_BTTS_NO', '') + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Visitante: " + sX['V'].get('J_BTTS_NO', '') + "</div>"
                    h += "<hr style='border:none;border-top:1px solid #000;margin:6px 0'>"
                    # HT 0,5 / Overs / Under 2,5 / Goles 2P
                    for label, kn, kp in [
                        ('HT 0,5', 'HT05_n', 'HT05_pct'),
                        ('Over 1,5', 'O15_n', 'O15_pct'),
                        ('Over 2,5', 'O25_n', 'O25_pct'),
                        ('Over 3,5', 'O35_n', 'O35_pct')]:
                        cT = cell_f2(sX['T'][kn], nT,
                            sX['T'][kp], sY['T'][kp])
                        cL = cell_f2(sX['L'][kn], nL,
                            sX['L'][kp], sY['L'][kp])
                        cV = cell_f2(sX['V'][kn], nV,
                            sX['V'][kp], sY['V'][kp])
                        es_A = (nombre == eqA_cruce)
                        if es_A:
                            coin = sX['L'][kp] > 50
                            coin = coin and sY['V'][kp] > 50
                        else:
                            coin = sX['V'][kp] > 50
                            coin = coin and sY['L'][kp] > 50
                        fL = "🔥 " if es_A and coin else ""
                        fV = "🔥 " if (not es_A) and coin else ""
                        h += "<div><b>" + label + ":</b> Total " + cT + " | " + fL + "Local " + cL + " | " + fV + "Visitante " + cV + "</div>"
                        mapa_j = {'HT05_pct': 'J_HT05', 'O15_pct': 'J_O15', 'O25_pct': 'J_O25', 'O35_pct': 'J_O35'}
                        kj = mapa_j.get(kp, '')
                        if kj:
                            h += "<div style='padding-left:14px;font-size:11px;color:#444'>Local: " + sX['L'].get(kj, '') + "</div>"
                            h += "<div style='padding-left:14px;font-size:11px;color:#444'>Visitante: " + sX['V'].get(kj, '') + "</div>"
                    _cT_o25b = cell_f2(sX['T']['O25BTTS_n'], nT, sX['T']['O25BTTS_pct'], sY['T']['O25BTTS_pct'])
                    _cL_o25b = cell_f2(sX['L']['O25BTTS_n'], nL, sX['L']['O25BTTS_pct'], sY['L']['O25BTTS_pct'])
                    _cV_o25b = cell_f2(sX['V']['O25BTTS_n'], nV, sX['V']['O25BTTS_pct'], sY['V']['O25BTTS_pct'])
                    _es_A_o25b = (nombre == eqA_cruce)
                    _coin_o25b = (sX['L']['O25BTTS_pct'] > 50 and sY['V']['O25BTTS_pct'] > 50) if _es_A_o25b else (sX['V']['O25BTTS_pct'] > 50 and sY['L']['O25BTTS_pct'] > 50)
                    _fL_o25b = "🔥 " if _es_A_o25b and _coin_o25b else ""
                    _fV_o25b = "🔥 " if (not _es_A_o25b) and _coin_o25b else ""
                    h += "<div><b>Over 2,5 + BTTS SI:</b> Total " + _cT_o25b + " | " + _fL_o25b + "Local " + _cL_o25b + " | " + _fV_o25b + "Visitante " + _cV_o25b + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Local: " + sX['L'].get('J_O25BTTS', '') + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Visitante: " + sX['V'].get('J_O25BTTS', '') + "</div>"
                    # Under 2,5 = resto de Over 2,5
                    uT = cell_f2(nT - sX['T']['O25_n'], nT,
                        round(100 - sX['T']['O25_pct'], 1),
                        round(100 - sY['T']['O25_pct'], 1))
                    uL = cell_f2(nL - sX['L']['O25_n'], nL,
                        round(100 - sX['L']['O25_pct'], 1),
                        round(100 - sY['L']['O25_pct'], 1))
                    uV = cell_f2(nV - sX['V']['O25_n'], nV,
                        round(100 - sX['V']['O25_pct'], 1),
                        round(100 - sY['V']['O25_pct'], 1))
                    h += "<div><b>Under 2,5:</b> Total " + uT + " | Local " + uL + " | Visitante " + uV + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Local: " + sX['L'].get('J_U25', '') + "</div>"
                    h += "<div style='padding-left:14px;font-size:11px;color:#444'>Visitante: " + sX['V'].get('J_U25', '') + "</div>"
                    # quitado HT 0-0 - no es pre-partido
                    # LIGA fuera de aqui: se muestra una sola vez abajo, aparte
                    h += "</div>"
                    _partes = h.split("<div")
                    _out = [_partes[0]]
                    _keep_j = False
                    for _i, _p in enumerate(_partes[1:], 1):
                        _seg = "<div" + _p
                        if _i <= 2:
                            _out.append(_seg)
                            continue
                        if "font-size:11px;color:#444" in _seg:
                            if _keep_j:
                                _out.append(_seg)
                            continue
                        if "background:#00c853" in _seg or "background:#D9D9D9" in _seg or "🔥" in _seg:
                            _out.append(_seg)
                            _keep_j = True
                        else:
                            _keep_j = False
                    h = "".join(_out)
                    h = h.replace(chr(76)+chr(111)+chr(99)+chr(97)+chr(108), "🏠"+chr(76)+chr(111)+chr(99)+chr(97)+chr(108))
                    h = h.replace(chr(86)+chr(105)+chr(115)+chr(105)+chr(116)+chr(97)+chr(110)+chr(116)+chr(101), "✈️"+chr(86)+chr(105)+chr(115)+chr(105)+chr(116)+chr(97)+chr(110)+chr(116)+chr(101))
                    return h
                # --- LIGA AL INICIO, UNA SOLA VEZ ---
                try:
                    _ligas_unicas = []
                    for _eq in [eqA_cruce, eqB_cruce]:
                        if liga_cruce_sel != "TODAS":
                            _lg = str(liga_cruce_sel)
                        else:
                            _d_eq = df_cruce[(df_cruce['HomeNorm'] == _eq.upper().strip()) | (df_cruce['AwayNorm'] == _eq.upper().strip())]
                            _lg = str(_d_eq['League'].astype(str).mode().iloc[0]) if not _d_eq.empty else "-"
                        if _lg not in _ligas_unicas:
                            _ligas_unicas.append(_lg)
                    for _liga_nom in _ligas_unicas:
                        _df_liga = df_cruce[df_cruce['League'].astype(str) == _liga_nom]
                        _tot_liga = len(_df_liga)
                        if _tot_liga == 0: continue
                        _n_eq_liga = len(pd.concat([_df_liga['HomeTeam'], _df_liga['AwayTeam']]).dropna().astype(str).unique())
                        _pj_jornada = _n_eq_liga / 2 if _n_eq_liga else 1
                        _nj_liga = int(round(_tot_liga / _pj_jornada)) if _pj_jornada else 1
                        if _nj_liga < 1: _nj_liga = 1
                        _lb = int(((_df_liga['FTHG'] > 0) & (_df_liga['FTAG'] > 0)).sum())
                        _lo15 = int(((_df_liga['FTHG'] + _df_liga['FTAG']) > 1.5).sum())
                        _lo25 = int(((_df_liga['FTHG'] + _df_liga['FTAG']) > 2.5).sum())
                        _lht05 = int(((_df_liga['HTHG'] + _df_liga['HTAG']) > 0.5).sum())
                        _lbn = _tot_liga - _lb
                        _lu25 = _tot_liga - _lo25
                        def _pct_l2(_c):
                            return f"{(_c/_tot_liga*100 if _tot_liga else 0):.1f}%"
                        _hueco_liga.markdown(f"<div style='font-family:monospace;font-size:12px;background:#fff;color:#000;border:1px solid #000;border-radius:8px;padding:8px;margin:10px 0;line-height:1.9'><b>LIGA: {_liga_nom}</b> -<br>BTTS SI {_lb}/{_tot_liga} ({_pct_l2(_lb)}) - {_lb/_nj_liga:.1f}/{_pj_jornada:.0f}<br>BTTS NO {_lbn}/{_tot_liga} ({_pct_l2(_lbn)}) - {_lbn/_nj_liga:.1f}/{_pj_jornada:.0f}<br>HT 0,5 {_lht05}/{_tot_liga} ({_pct_l2(_lht05)}) - {_lht05/_nj_liga:.1f}/{_pj_jornada:.0f}<br>Over 1,5 {_lo15}/{_tot_liga} ({_pct_l2(_lo15)}) - {_lo15/_nj_liga:.1f}/{_pj_jornada:.0f}<br>Over 2,5 {_lo25}/{_tot_liga} ({_pct_l2(_lo25)}) - {_lo25/_nj_liga:.1f}/{_pj_jornada:.0f}<br>Under 2,5 {_lu25}/{_tot_liga} ({_pct_l2(_lu25)}) - {_lu25/_nj_liga:.1f}/{_pj_jornada:.0f}</div>", unsafe_allow_html=True)
                except:
                    pass
                st.markdown(bloque_f2(eqA_cruce, sA_f2, sB_f2),
                    unsafe_allow_html=True)
                st.markdown(bloque_f2(eqB_cruce, sB_f2, sA_f2),
                    unsafe_allow_html=True)
                # LIGA ya mostrada arriba, antes de los equipos
                import html as _html_cruce, re as _re_cruce, streamlit.components.v1 as _comp_cruce
                def _limpio_cruce(_s):
                    _s = str(_s or "")
                    _s = _s.replace("</div>", "\n").replace("<br>", "\n").replace("<br/>", "\n")
                    _s = _s.replace("</tr>", "\n").replace("</td>", " | ").replace("</th>", " | ")
                    _s = _re_cruce.sub(r"<[^>]+>", "", _s)
                    _s = _html_cruce.unescape(_s).replace("\xa0", " ")
                    _s = _re_cruce.sub(r":(?=Total |Local |Visitante )", ":\n", _s)
                    _lineas = []
                    for _l in _s.split("\n"):
                        _l = _re_cruce.sub(r"[ \t]+", " ", _l).strip().strip("|").strip()
                        if _l:
                            _lineas.append(_l)
                    return "\n".join(_lineas)
                _partes_todo = []
                _partes_todo.append(f"CRUCE ESTATS EQUIPOS\nLiga: {liga_cruce_sel}")
                if "cruce_tot_avg" in locals():
                    _partes_todo.append(f"CRUCE REAL: {eqA_cruce} (Local {len(dfA_loc)}) + {eqB_cruce} (Visitante {len(dfB_vis)})\nMedia goles/partido cruce: {cruce_tot_avg} | BTTS SI cruce: {cruce_btts}% | Over 1.5 cruce: {cruce_over15}% | Over 2.5 cruce: {cruce_over25}% | HT Over 0.5 cruce: {cruce_ht05}%")
                if "_coins" in locals() and _coins:
                    _partes_todo.append("COINCIDENCIAS CRUCE - A Local + B Visitante (los 2 > 50%)\n" + _limpio_cruce("<br>".join(_coins)))
                def _sin_ruido_copia(_txt):
                    _out = []
                    _en_etiqueta = False
                    _en_franjas = False
                    for _l in str(_txt).split("\n"):
                        if _l.startswith("🏷 ETIQUETA") or _l.startswith("etiqueta "):
                            _en_etiqueta = True
                            _out.append(_l)
                            continue
                        if _en_etiqueta and _l.strip() in ("Local:", "Visitante:"):
                            _en_etiqueta = False
                            _out.append(_l)
                            continue
                        if _en_etiqueta and (_l.startswith("MURAL ") or _l.startswith("mural ")):
                            _en_etiqueta = False
                        elif _en_etiqueta:
                            continue
                        if _l.startswith("FRANJAS GOLES"):
                            _en_franjas = True
                            continue
                        if _en_franjas and _re_cruce.match(r"^\d\d-\d\d\+?: Favor", _l):
                            continue
                        _en_franjas = False
                        if _re_cruce.search(r"\bJ\d+\(", _l) and _re_cruce.match(r"^[^A-Za-z]*(Local|Visitante)( G| E| P)?:", _l):
                            continue
                        _out.append(_l)
                    return "\n".join(_out)
                if "_murales_txt" in locals() and _murales_txt:
                    _partes_todo.append(_sin_ruido_copia(_limpio_cruce("\n\n".join(_murales_txt))))
                try:
                    _nivel_txt = []
                    for _nom_niv in ["Estadisticas-Etiquetas-Nivel.parquet", "Estadisticas-Etiquetas-Nivel.csv"]:
                        _df_niv = None
                        for _b_niv in [pathlib.Path(_nom_niv), pathlib.Path(__file__).parent.resolve() / _nom_niv]:
                            if _b_niv.exists():
                                _df_niv = pd.read_parquet(_b_niv) if _nom_niv.endswith(".parquet") else pd.read_csv(_b_niv)
                                break
                        if _df_niv is not None and "Equipo" in _df_niv.columns and "Linea" in _df_niv.columns:
                            _df_niv["Equipo_UP"] = _df_niv["Equipo"].astype(str).str.upper().str.strip()
                            _orden_vs = {"ARRIBA": 0, "MEDIA": 1, "ABAJO": 2, "MEDIA+ABAJO": 3}
                            for _eq_niv, _cond_niv in [(eqA_cruce, "Local"), (eqB_cruce, "Visitante")]:
                                _sub_niv = _df_niv[(_df_niv["Equipo_UP"] == _eq_niv.upper().strip()) & (_df_niv["Lado"].astype(str).isin([_cond_niv, "Total"]))].copy()
                                _sub_niv["_ord_lado"] = _sub_niv["Lado"].astype(str).apply(lambda _x: 0 if _x == _cond_niv else 1)
                                _sub_niv["_ord_vs"] = _sub_niv["Vs"].astype(str).map(_orden_vs).fillna(9)
                                _sub_niv = _sub_niv.sort_values(["_ord_lado", "_ord_vs"])
                                _lineas_niv = [str(_t).strip() for _t in _sub_niv["Linea"].tolist() if str(_t).strip() and str(_t).strip().lower() != "nan"]
                                if _lineas_niv:
                                    _nivel_txt.append("🏷 NIVEL RIVAL " + _eq_niv + " " + _cond_niv + "\n" + "\n".join(_lineas_niv))
                            break
                    if _nivel_txt:
                        _partes_todo.append("\n\n".join(_nivel_txt))
                except Exception as _e_niv:
                    _partes_todo.append(f"NIVEL RIVAL error: {_e_niv!r}")
                try:
                    _ia = ["🧠 IA EXTRA"]
                    def _df_cond(_eq, _cond):
                        _up = _eq.upper().strip()
                        _d = df_lc[df_lc['HomeNorm'] == _up] if _cond == "Local" else df_lc[df_lc['AwayNorm'] == _up]
                        return _d.sort_values('Date')
                    def _gf_gc(_d, _eq):
                        _up = _eq.upper().strip()
                        _loc = _d['HomeNorm'] == _up
                        return (np.where(_loc, _d['FTHG'], _d['FTAG']), np.where(_loc, _d['FTAG'], _d['FTHG']),
                                np.where(_loc, _d['HTHG'], _d['HTAG']), np.where(_loc, _d['HTAG'], _d['HTHG']))
                    for _eq, _cond, _v in [(eqA_cruce, "Local", _vA), (eqB_cruce, "Visitante", _vB)]:
                        _up = _eq.upper().strip()
                        _dtot = df_cruce[(df_cruce['HomeNorm'] == _up) | (df_cruce['AwayNorm'] == _up)].sort_values('Date')
                        _dcond = _df_cond(_eq, _cond)
                        if len(_dtot):
                            _ult = _dtot['Date'].max()
                            _dias = max(0, (pd.Timestamp.now().normalize() - _ult.normalize()).days)
                            _carga = int(((_ult - _dtot['Date']).dt.days <= 14).sum())
                            _ia.append(f"{_eq}: ultimo {_ult.strftime('%d-%m')} hace {_dias} dias | {_carga} pj en 14 dias hasta ese | {_cond} {len(_dcond)} pj")
                        if _v and int(float(_v.get('Partidos_Total', 0) or 0)) != len(_dtot):
                            _ia.append(f"⚠ DATOS {_eq}: ventanas {int(float(_v.get('Partidos_Total', 0) or 0))} pj vs base {len(_dtot)} pj, falta ejecutar el 20")
                    if '_expA' in locals() and _expA > 0 and _expB > 0:
                        def _pois(_l, _k):
                            return _math_live.exp(-_l) * _l ** _k / _math_live.factorial(_k)
                        _p1 = sum(_pois(_expA, _i) * _pois(_expB, _j) for _i in range(10) for _j in range(10) if _i > _j)
                        _px = sum(_pois(_expA, _i) * _pois(_expB, _i) for _i in range(10))
                        _esc = sorted([(_pois(_expA, _i) * _pois(_expB, _j), _i, _j) for _i in range(6) for _j in range(6)], reverse=True)[:6]
                        _m1 = sum(_pois(_expA, _i) * _pois(_expB, _j) for _i in range(10) for _j in range(10) if abs(_i - _j) == 1)
                        _ia.append(f"1X2 Poisson: 1 {_p1*100:.0f}% X {_px*100:.0f}% 2 {(1-_p1-_px)*100:.0f}% | margen 1 gol {_m1*100:.0f}% | 2+ {(1-_px-_m1)*100:.0f}%")
                        _ia.append("Marcadores: " + ", ".join([f"{_i}-{_j} {_p*100:.0f}%" for _p, _i, _j in _esc]))
                        _lam2 = max(_lam - _lam_ht, 0)
                        _ia.append(f"2ª parte esperados {_lam2:.2f} | gol 2ª {(1-_math_live.exp(-_lam2))*100:.0f}% | 2+ goles 2ª {(1-_math_live.exp(-_lam2)*(1+_lam2))*100:.0f}%")
                    _marca2 = []
                    for _eq, _cond in [(eqA_cruce, "Local"), (eqB_cruce, "Visitante")]:
                        _d = _df_cond(_eq, _cond)
                        _gf, _gc, _gh, _ch = _gf_gc(_d, _eq)
                        if len(_d):
                            _marca2.append(f"{_eq} marca2ª {np.mean((_gf-_gh) > 0)*100:.0f}% encaja2ª {np.mean((_gc-_ch) > 0)*100:.0f}% ambas {np.mean(((_gf-_gh) > 0) & (_gh > 0))*100:.0f}%")
                    if _marca2:
                        _ia.append(" | ".join(_marca2))
                    if _vA or _vB:
                        _ia.append("Ventanas cruce 2ª: " + " | ".join([f"{_lab} {(_pct_mural(_vA, f'{_tag}_Totales_Local_%') + _pct_mural(_vB, f'{_tag}_Totales_Visitante_%'))/2:.0f}%" for _tag, _lab in [("V4660", "46-60"), ("V6175", "61-75"), ("V7690", "76-90+")]]))
                    def _med_cond(_eq, _cond, _col_l, _col_v):
                        _d = _df_cond(_eq, _cond)
                        if not len(_d):
                            return 0.0, 0.0
                        _f = pd.to_numeric(_d[_col_l if _cond == "Local" else _col_v], errors='coerce').fillna(0).mean()
                        _c = pd.to_numeric(_d[_col_v if _cond == "Local" else _col_l], errors='coerce').fillna(0).mean()
                        return float(_f), float(_c)
                    for _lab, _cl, _cv in [("TP", "HST", "AST"), ("Tiros", "HS", "AS"), ("Faltas", "HF", "AF"), ("Amarillas", "HY", "AY")]:
                        _af, _ac = _med_cond(eqA_cruce, "Local", _cl, _cv)
                        _bf, _bc = _med_cond(eqB_cruce, "Visitante", _cl, _cv)
                        if _af or _bf:
                            _ia.append(f"{_lab} esperados cruce: {eqA_cruce} {(_af+_bc)/2:.1f} | {eqB_cruce} {(_bf+_ac)/2:.1f}")
                    for _eq, _cond in [(eqA_cruce, "Local"), (eqB_cruce, "Visitante")]:
                        _d = _df_cond(_eq, _cond)
                        _est = []
                        for _lab, _col in [("posesion", "HomePos" if _cond == "Local" else "AwayPos"), ("pases", "HomePasses" if _cond == "Local" else "AwayPasses"), ("paradas", "HomeSaves" if _cond == "Local" else "AwaySaves")]:
                            if _col in _d.columns and len(_d):
                                _val = pd.to_numeric(_d[_col], errors='coerce').mean()
                                if pd.notna(_val) and _val > 0:
                                    _est.append(f"{_lab} {_val:.0f}" + ("%" if _lab == "posesion" else ""))
                        if _est:
                            _ia.append(f"Estilo {_eq} {_cond}: " + " | ".join(_est))
                        _up = _eq.upper().strip()
                        _dtot = df_lc[(df_lc['HomeNorm'] == _up) | (df_lc['AwayNorm'] == _up)].sort_values('Date')
                        _tend = []
                        for _n in (3, 6):
                            _sub = _dtot.tail(_n)
                            _gf, _gc, _gh, _ch = _gf_gc(_sub, _eq)
                            _tp = np.where(_sub['HomeNorm'] == _up, _sub['HST'], _sub['AST'])
                            _cn = np.where(_sub['HomeNorm'] == _up, _sub['HC'], _sub['AC'])
                            _tend.append(f"ult{_n} GF {np.mean(_gf):.1f} GC {np.mean(_gc):.1f} TP {np.mean(_tp):.1f} corn {np.mean(_cn):.1f}")
                        _ia.append(f"Tendencia {_eq} Total: " + " | ".join(_tend))
                        _gf, _gc, _gh, _ch = _gf_gc(_d, _eq)
                        _combos = {}
                        for _a, _b, _c, _e in zip(_gh, _ch, _gf, _gc):
                            _k = ("G" if _a > _b else "E" if _a == _b else "P") + "->" + ("G" if _c > _e else "E" if _c == _e else "P")
                            _combos[_k] = _combos.get(_k, 0) + 1
                        _top = sorted(_combos.items(), key=lambda _x: -_x[1])[:3]
                        _ia.append(f"HT/FT {_eq} {_cond}: " + ", ".join([f"{_k} {_v}/{len(_d)}" for _k, _v in _top]))
                    for _eq, _cond in [(eqA_cruce, "Local"), (eqB_cruce, "Visitante")]:
                        _up = _eq.upper().strip()
                        _d = _df_cond(_eq, _cond)
                        _est_min = {"ganando": 0, "empatando": 0, "perdiendo": 0}
                        _est_gf = {"ganando": 0, "empatando": 0, "perdiendo": 0}
                        _est_gc = {"ganando": 0, "empatando": 0, "perdiendo": 0}
                        _tipos = {}
                        for _, _r in _d.iterrows():
                            _fid = str(_r.get('fixture_id', '')).split('.')[0]
                            _goles = []
                            for _e in ev_cruce.get(_fid, []):
                                _tp = str(_e.get('tipo', '')).lower()
                                if 'missed' in _tp:
                                    continue
                                _fav = str(_e.get('team', '')).upper().strip() == _up
                                _goles.append((int(_e.get('m', 0)), _fav))
                                _clave = ("F " if _fav else "C ") + ("penalti" if 'penalty' in _tp else "propia" if 'own' in _tp else "cabeza" if 'head' in _tp else "falta" if 'free' in _tp else "jugada")
                                _tipos[_clave] = _tipos.get(_clave, 0) + 1
                            _goles.sort()
                            _dif, _prev = 0, 0
                            for _min, _fav in _goles:
                                _est = "ganando" if _dif > 0 else "empatando" if _dif == 0 else "perdiendo"
                                _est_min[_est] += max(0, min(_min, 90) - _prev)
                                if _fav:
                                    _est_gf[_est] += 1
                                    _dif += 1
                                else:
                                    _est_gc[_est] += 1
                                    _dif -= 1
                                _prev = min(_min, 90)
                            _est = "ganando" if _dif > 0 else "empatando" if _dif == 0 else "perdiendo"
                            _est_min[_est] += max(0, 90 - _prev)
                        _tot_min = sum(_est_min.values()) or 1
                        _ia.append(f"Estado {_eq} {_cond}: " + " | ".join([f"{_k} {_est_min[_k]/_tot_min*100:.0f}% tiempo GF{_est_gf[_k]} GC{_est_gc[_k]}" for _k in ("ganando", "empatando", "perdiendo")]))
                        if _tipos:
                            _ia.append(f"Tipo gol {_eq} {_cond}: " + ", ".join([f"{_k} {_v}" for _k, _v in sorted(_tipos.items(), key=lambda _x: -_x[1])]))
                        _d6 = _d.tail(6)
                        if len(_d6):
                            _gf6, _gc6, _gh6, _ch6 = _gf_gc(_d6, _eq)
                            _tp6 = np.where(_d6['HomeNorm'] == _up, _d6['HST'], _d6['AST'])
                            _cn6 = np.where(_d6['HomeNorm'] == _up, _d6['HC'], _d6['AC'])
                            _cnc6 = np.where(_d6['HomeNorm'] == _up, _d6['AC'], _d6['HC'])
                            _am6 = np.where(_d6['HomeNorm'] == _up, _d6['HY'], _d6['AY'])
                            _pos6 = pd.to_numeric(np.where(_d6['HomeNorm'] == _up, _d6['AwayClasPos'], _d6['HomeClasPos']), errors='coerce')
                            _ia.append(f"Ult6 {_eq} {_cond}: GF {np.mean(_gf6):.1f} GC {np.mean(_gc6):.1f} TP {np.mean(_tp6):.1f} corn F{np.mean(_cn6):.1f} C{np.mean(_cnc6):.1f} amar {np.mean(_am6):.1f} | rival medio {np.nanmean(_pos6):.0f}º | sin marcar {int(np.sum(_gf6 == 0))}/6 portería0 {int(np.sum(_gc6 == 0))}/6")
                    _h2h = df_cruce[((df_cruce['HomeNorm'] == eqA_cruce.upper().strip()) & (df_cruce['AwayNorm'] == eqB_cruce.upper().strip())) | ((df_cruce['HomeNorm'] == eqB_cruce.upper().strip()) & (df_cruce['AwayNorm'] == eqA_cruce.upper().strip()))].sort_values('Date').tail(3)
                    for _, _r in _h2h.iterrows():
                        _ia.append(f"H2H {_r['Date'].strftime('%d-%m-%y')} {_r['HomeTeam']} {int(_r['FTHG'])}-{int(_r['FTAG'])} {_r['AwayTeam']} (HT {int(_r['HTHG'])}-{int(_r['HTAG'])})")
                    _partes_todo.append("\n".join(_ia))
                except Exception as _e_ia:
                    _partes_todo.append(f"IA EXTRA error: {_e_ia!r}")
                try:
                    _der = ["🧭 CRUCE VENTANA (marca cada uno: su Favor cruzado con el Contra del rival)"]
                    if _vA or _vB:
                        for _tag_x, _lab_x in [("V0115", "01-15"), ("V1630", "16-30"), ("V3145", "31-45+"), ("V4660", "46-60"), ("V6175", "61-75"), ("V7690", "76-90+")]:
                            _ma_x = (_pct_mural(_vA, f"{_tag_x}_Favor_Local_%") + _pct_mural(_vB, f"{_tag_x}_Contra_Visitante_%")) / 2
                            _mb_x = (_pct_mural(_vB, f"{_tag_x}_Favor_Visitante_%") + _pct_mural(_vA, f"{_tag_x}_Contra_Local_%")) / 2
                            _gol_x = min(99.0, _ma_x + _mb_x - _ma_x * _mb_x / 100)
                            _der.append(f"{_lab_x}: gol {_gol_x:.0f}% | marca {eqA_cruce} {_ma_x:.0f}% | marca {eqB_cruce} {_mb_x:.0f}%")
                    if '_expA' in locals() and _expA > 0 and _expB > 0:
                        _lam_x = _expA + _expB
                        _lam_ht_x = _expA_ht + _expB_ht
                        _lam_2p_x = max(_lam_x - _lam_ht_x, 0)
                        _p_o35_x = 1 - _math_live.exp(-_lam_x) * (1 + _lam_x + _lam_x ** 2 / 2 + _lam_x ** 3 / 6)
                        _p_btts_o25_x = sum(_math_live.exp(-_expA) * _expA ** _i / _math_live.factorial(_i) * _math_live.exp(-_expB) * _expB ** _j / _math_live.factorial(_j) for _i in range(1, 8) for _j in range(1, 8) if _i + _j > 2.5)
                        _p_btts_ht_x = (1 - _math_live.exp(-_expA_ht)) * (1 - _math_live.exp(-_expB_ht))
                        _p_ambas_x = (1 - _math_live.exp(-_lam_ht_x)) * (1 - _math_live.exp(-_lam_2p_x))
                        _der.append(f"📐 MERCADOS DERIVADOS: Over 3,5 {_p_o35_x*100:.0f}% | Under 2,5 {(1 - (1 - _math_live.exp(-_lam_x) * (1 + _lam_x + _lam_x ** 2 / 2)))*100:.0f}% | BTTS+Over2,5 {_p_btts_o25_x*100:.0f}% | BTTS 1ª parte {_p_btts_ht_x*100:.0f}% | gol en ambas mitades {_p_ambas_x*100:.0f}%")
                        for _eq_x, _e_x, _e_ht_x in [(eqA_cruce, _expA, _expA_ht), (eqB_cruce, _expB, _expB_ht)]:
                            _p_amb_eq_x = (1 - _math_live.exp(-_e_ht_x)) * (1 - _math_live.exp(-max(_e_x - _e_ht_x, 0)))
                            _der.append(f"{_eq_x} marca en ambas mitades {_p_amb_eq_x*100:.0f}% | marca 1ª {(1 - _math_live.exp(-_e_ht_x))*100:.0f}% | marca 2ª {(1 - _math_live.exp(-max(_e_x - _e_ht_x, 0)))*100:.0f}%")
                    for _eq_x, _cond_x in [(eqA_cruce, "Local"), (eqB_cruce, "Visitante")]:
                        _up_x = _eq_x.upper().strip()
                        _d_x = df_lc[df_lc['HomeNorm'] == _up_x] if _cond_x == "Local" else df_lc[df_lc['AwayNorm'] == _up_x]
                        _d_x = _d_x.sort_values('Date').tail(6)
                        _seq_x = []
                        for _, _r_x in _d_x.iterrows():
                            _gf_x = int(_r_x['FTHG']) if _cond_x == "Local" else int(_r_x['FTAG'])
                            _gc_x = int(_r_x['FTAG']) if _cond_x == "Local" else int(_r_x['FTHG'])
                            _seq_x.append(("G" if _gf_x > _gc_x else "E" if _gf_x == _gc_x else "P") + f"{_gf_x}-{_gc_x}")
                        if _seq_x:
                            _der.append(f"📈 FORMA {_eq_x} {_cond_x} ult{len(_seq_x)} (viejo->nuevo): " + " ".join(_seq_x))
                    if len(_der) > 1:
                        _partes_todo.append("\n".join(_der))
                except Exception as _e_der:
                    _partes_todo.append(f"CRUCE VENTANA / DERIVADOS error: {_e_der!r}")
                try:
                    _der2 = ["⚽ PRIMER GOL / GOL ANTES DE / HT MARCADORES"]
                    if '_expA' in locals() and _expA > 0 and _expB > 0:
                        _lam_y = _expA + _expB
                        _p_sin_y = _math_live.exp(-_lam_y)
                        _der2.append(f"1er gol: {eqA_cruce} {_expA/_lam_y*(1-_p_sin_y)*100:.0f}% | {eqB_cruce} {_expB/_lam_y*(1-_p_sin_y)*100:.0f}% | sin gol {_p_sin_y*100:.0f}%")
                        _ht_esc_y = sorted([(_math_live.exp(-_expA_ht) * _expA_ht ** _i / _math_live.factorial(_i) * _math_live.exp(-_expB_ht) * _expB_ht ** _j / _math_live.factorial(_j), _i, _j) for _i in range(5) for _j in range(5)], reverse=True)[:6]
                        _der2.append("HT marcadores: " + ", ".join([f"{_i}-{_j} {_p*100:.0f}%" for _p, _i, _j in _ht_esc_y]))
                    if _vA or _vB:
                        _sin_y = 1.0
                        _antes_y = []
                        for _tag_y, _lab_y in [("V0115", "al15"), ("V1630", "al30"), ("V3145", "al45"), ("V4660", "al60"), ("V6175", "al75"), ("V7690", "al90+")]:
                            _ma_y = (_pct_mural(_vA, f"{_tag_y}_Favor_Local_%") + _pct_mural(_vB, f"{_tag_y}_Contra_Visitante_%")) / 2
                            _mb_y = (_pct_mural(_vB, f"{_tag_y}_Favor_Visitante_%") + _pct_mural(_vA, f"{_tag_y}_Contra_Local_%")) / 2
                            _gol_y = min(99.0, _ma_y + _mb_y - _ma_y * _mb_y / 100) / 100
                            _sin_y *= (1 - _gol_y)
                            _antes_y.append(f"{_lab_y} {(1-_sin_y)*100:.0f}%")
                        _der2.append("Gol antes de: " + " | ".join(_antes_y))
                    if '_corn_esp' in locals() and _corn_esp > 0:
                        def _p_over_y(_lam_c, _linea_c):
                            _k_c = int(_linea_c)
                            return 1 - sum(_math_live.exp(-_lam_c) * _lam_c ** _i / _math_live.factorial(_i) for _i in range(_k_c + 1))
                        _der2.append(f"🚩 Córneres esperados {_corn_esp:.1f}: Over 8,5 {_p_over_y(_corn_esp, 8.5)*100:.0f}% | Over 9,5 {_p_over_y(_corn_esp, 9.5)*100:.0f}% | Over 10,5 {_p_over_y(_corn_esp, 10.5)*100:.0f}% | Over 11,5 {_p_over_y(_corn_esp, 11.5)*100:.0f}%")
                    if len(_der2) > 1:
                        _partes_todo.append("\n".join(_der2))
                except Exception as _e_der2:
                    _partes_todo.append(f"PRIMER GOL / DERIVADOS2 error: {_e_der2!r}")
                try:
                    _gep_txt = ["🎯 G/E/P MARCADORES (condición del cruce, marcador Local-Visitante)"]
                    for _eq_g, _cond_g in [(eqA_cruce, "Local"), (eqB_cruce, "Visitante")]:
                        _up_g = _eq_g.upper().strip()
                        _d_g = df_lc[df_lc['HomeNorm'] == _up_g] if _cond_g == "Local" else df_lc[df_lc['AwayNorm'] == _up_g]
                        _grupos_g = {"G": {}, "E": {}, "P": {}}
                        for _, _r_g in _d_g.iterrows():
                            _gf_g = int(_r_g['FTHG']) if _cond_g == "Local" else int(_r_g['FTAG'])
                            _gc_g = int(_r_g['FTAG']) if _cond_g == "Local" else int(_r_g['FTHG'])
                            _k_g = "G" if _gf_g > _gc_g else "E" if _gf_g == _gc_g else "P"
                            _m_g = f"{int(_r_g['FTHG'])}-{int(_r_g['FTAG'])}"
                            _grupos_g[_k_g][_m_g] = _grupos_g[_k_g].get(_m_g, 0) + 1
                        _partes_g = []
                        for _k_g in ("G", "E", "P"):
                            _tot_g = sum(_grupos_g[_k_g].values())
                            _det_g = ", ".join([f"{_m} x{_c}" for _m, _c in sorted(_grupos_g[_k_g].items(), key=lambda _x: (-_x[1], _x[0]))]) or "-"
                            _partes_g.append(f"{_k_g}{_tot_g} [{_det_g}]")
                        _gep_txt.append(f"{_eq_g} {_cond_g} ({len(_d_g)} pj): " + " | ".join(_partes_g))
                    _partes_todo.append("\n".join(_gep_txt))
                except Exception as _e_gep:
                    _partes_todo.append(f"G/E/P MARCADORES error: {_e_gep!r}")
                try:
                    if _vA or _vB:
                        _dir_txt = ["🧭 VENTANAS DIRECCIÓN (🟢⬆ marca más que encaja | 🔴⬇ encaja más que marca | ⚠ los 2 empujan igual)"]
                        for _tag_d, _lab_d in [("V0115", "01-15"), ("V1630", "16-30"), ("V3145", "31-45+"), ("V4660", "46-60"), ("V6175", "61-75"), ("V7690", "76-90+")]:
                            _lados_d = []
                            _signos_d = []
                            for _eq_d, _v_d, _cond_d in [(eqA_cruce, _vA, "Local"), (eqB_cruce, _vB, "Visitante")]:
                                _f_d = _pct_mural(_v_d, f"{_tag_d}_Favor_{_cond_d}_%")
                                _c_d = _pct_mural(_v_d, f"{_tag_d}_Contra_{_cond_d}_%")
                                _t_d = _pct_mural(_v_d, f"{_tag_d}_Totales_{_cond_d}_%")
                                _flecha_d = "🟢⬆" if _f_d > _c_d else "🔴⬇" if _c_d > _f_d else "⚪➡"
                                _signos_d.append(1 if _f_d > _c_d else -1 if _c_d > _f_d else 0)
                                _lados_d.append(f"{_eq_d} {_flecha_d} F{_f_d:.0f}% C{_c_d:.0f}% gol{_t_d:.0f}%")
                            _aviso_d = " ⚠" if _signos_d[0] != 0 and _signos_d[0] == _signos_d[1] else ""
                            _dir_txt.append(f"{_lab_d}{_aviso_d}: " + " | ".join(_lados_d))
                        _partes_todo.append("\n".join(_dir_txt))
                except Exception as _e_dir:
                    _partes_todo.append(f"VENTANAS DIRECCIÓN error: {_e_dir!r}")
                _partes_todo.append(_limpio_cruce(_bloque_minutos()))
                _partes_todo.append(_limpio_cruce(_bloque_ventanas(eqA_cruce, _vA, "Local")))
                _partes_todo.append(_limpio_cruce(_bloque_ventanas(eqB_cruce, _vB, "Visitante")))
                try:
                    _eq_rp = _rompe_g.get("Rompe-Patron-Equipo", pd.DataFrame())
                    if not _eq_rp.empty and "Equipo" in _eq_rp.columns:
                        _eq_rp = _eq_rp.copy()
                        _eq_rp["Equipo_UP"] = _eq_rp["Equipo"].astype(str).str.upper().str.strip()
                        def _zona_rival(_eq_rival):
                            try:
                                _pos = int(str(_clas_equipo(_eq_rival)).split("º")[0])
                            except:
                                return "MEDIO"
                            return "ARRIBA" if _pos <= 6 else "ABAJO" if _pos >= 13 else "MEDIO"
                        _rp_txt = []
                        for _eq_rp_nom, _rival_rp in [(eqA_cruce, eqB_cruce), (eqB_cruce, eqA_cruce)]:
                            _zona = _zona_rival(_rival_rp)
                            _sub = _eq_rp[_eq_rp["Equipo_UP"] == _eq_rp_nom.upper().strip()].copy()
                            if _sub.empty:
                                continue
                            _sub["Veces"] = pd.to_numeric(_sub["Veces"], errors="coerce").fillna(0)
                            _sub = _sub[_sub["Veces"] >= 5].sort_values("Veces", ascending=False).head(8)
                            if _sub.empty:
                                continue
                            _lineas_rp = [f"⚠ ROMPE PATRÓN {_eq_rp_nom} (rival hoy zona {_zona})"]
                            for _, _r in _sub.iterrows():
                                _vz = _r.get(f"Veces_{_zona}", None)
                                _pz = _r.get(f"PctRotura_{_zona}", None)
                                _zona_txt = f" | vs {_zona} roto {_pz:.0f}% en {int(_vz)}" if pd.notna(_vz) and pd.notna(_pz) and float(_vz) >= 3 else ""
                                _lineas_rp.append(f"{_r['Patron']} suele {_r['Suele']} {_r['PatronPctMedio']:.0f}% | roto {int(_r['Roturas'])}/{int(_r['Veces'])} ({_r['PctRotura']:.0f}%){_zona_txt}")
                            _rp_txt.append("\n".join(_lineas_rp))
                        if _rp_txt:
                            _partes_todo.append("\n\n".join(_rp_txt))
                except Exception as _e_rp:
                    _partes_todo.append(f"ROMPE PATRON error: {_e_rp!r}")
                try:
                    _em_txt = []
                    for _nom_em in ["Estadisticas-Estado-Marcador.parquet", "Estadisticas-Estado-Marcador.csv"]:
                        _df_em = None
                        for _b_em in [pathlib.Path(_nom_em), pathlib.Path(__file__).parent.resolve() / _nom_em]:
                            if _b_em.exists():
                                _df_em = pd.read_parquet(_b_em) if _nom_em.endswith(".parquet") else pd.read_csv(_b_em)
                                break
                        if _df_em is not None and "Linea" in _df_em.columns:
                            _df_em["Equipo_UP"] = _df_em["Equipo"].astype(str).str.upper().str.strip()
                            _df_em["N"] = pd.to_numeric(_df_em["N"], errors="coerce").fillna(0)
                            for _eq_em, _cond_em in [(eqA_cruce, "Local"), (eqB_cruce, "Visitante")]:
                                _sub_em = _df_em[(_df_em["Ambito"].astype(str) == "Equipo") & (_df_em["Equipo_UP"] == _eq_em.upper().strip()) & (_df_em["Lado"].astype(str) == _cond_em) & (_df_em["N"] >= 3)].sort_values(["Corte", "Marcador"])
                                _lineas_em = [str(_t).strip() for _t in _sub_em["Linea"].tolist() if str(_t).strip() and str(_t).strip().lower() != "nan"]
                                if _lineas_em:
                                    _em_txt.append("🎯 ESTADO MARCADOR " + _eq_em + " " + _cond_em + " (marcador desde su punto de vista GF-GC)\n" + "\n".join(_lineas_em))
                            _ligas_em = []
                            for _lg_em in [_lgA_cab, _lgB_cab]:
                                if _lg_em not in _ligas_em:
                                    _ligas_em.append(_lg_em)
                            for _lg_em in _ligas_em:
                                _sub_em = _df_em[(_df_em["Ambito"].astype(str) == "Liga") & (_df_em["Equipo"].astype(str) == str(_lg_em))].sort_values(["Corte", "Marcador"])
                                def _sin_espejo_em(_m):
                                    try:
                                        _a_em, _b_em = [int(_x) for _x in str(_m).strip().split("-")[:2]]
                                        return _a_em >= _b_em
                                    except:
                                        return True
                                if "Marcador" in _sub_em.columns:
                                    _sub_em = _sub_em[_sub_em["Marcador"].apply(_sin_espejo_em)]
                                _lineas_em = [str(_t).strip() for _t in _sub_em["Linea"].tolist() if str(_t).strip() and str(_t).strip().lower() != "nan"]
                                if _lineas_em:
                                    _lineas_em = ["(solo GF>=GC, el espejo 0-1/1-2/etc es el mismo invertido F/C y G/P)"] + _lineas_em
                                if _lineas_em:
                                    _em_txt.append("🎯 ESTADO MARCADOR LIGA " + str(_lg_em) + " (GF-GC del equipo que se mire)\n" + "\n".join(_lineas_em))
                            break
                    if _em_txt:
                        _partes_todo.append("\n\n".join(_em_txt))
                except Exception as _e_em:
                    _partes_todo.append(f"ESTADO MARCADOR error: {_e_em!r}")
                # Ult6 y FIX2 fuera de la copia: ya van en MINUTOS GOLES y en el MURAL
                if "_p_live" in locals():
                    _partes_todo.append(f"2º GOL HT: {_p_live*100:.0f}% {_verd_live}\n{_hist_txt_live}Equipos gf/gc {_p_eq_live*100:.0f}% | Marca/encaja {_p_marca_live*100:.0f}% | Exp HT {_exp_live:.2f} (1er gol min {_min1_live}, actual min {_actual_live}, marcó {_quien_live})")
                try:
                    _ligas_copy = []
                    for _eq_c in [eqA_cruce, eqB_cruce]:
                        if liga_cruce_sel != "TODAS":
                            _lg_c = str(liga_cruce_sel)
                        else:
                            _d_c = df_cruce[(df_cruce['HomeNorm'] == _eq_c.upper().strip()) | (df_cruce['AwayNorm'] == _eq_c.upper().strip())]
                            _lg_c = str(_d_c['League'].astype(str).mode().iloc[0]) if not _d_c.empty else "-"
                        if _lg_c not in _ligas_copy:
                            _ligas_copy.append(_lg_c)
                    for _lg_c in _ligas_copy:
                        _dl_c = df_cruce[df_cruce['League'].astype(str) == _lg_c]
                        _t_c = len(_dl_c)
                        if not _t_c:
                            continue
                        _neq_c = len(pd.concat([_dl_c['HomeTeam'], _dl_c['AwayTeam']]).dropna().astype(str).unique())
                        _pj_c = _neq_c / 2 if _neq_c else 1
                        _nj_c = max(int(round(_t_c / _pj_c)) if _pj_c else 1, 1)
                        def _fila_liga_c(_lab_c, _n_c):
                            return f"{_lab_c} {_n_c}/{_t_c} ({_n_c/_t_c*100:.1f}%) - {_n_c/_nj_c:.1f}/{_pj_c:.0f}"
                        _b_c = int(((_dl_c['FTHG'] > 0) & (_dl_c['FTAG'] > 0)).sum())
                        _o15_c = int(((_dl_c['FTHG'] + _dl_c['FTAG']) > 1.5).sum())
                        _o25_c = int(((_dl_c['FTHG'] + _dl_c['FTAG']) > 2.5).sum())
                        _ht_c = int(((_dl_c['HTHG'] + _dl_c['HTAG']) > 0.5).sum())
                        _partes_todo.append(f"LIGA: {_lg_c}\n" + "\n".join([_fila_liga_c("BTTS SI", _b_c), _fila_liga_c("BTTS NO", _t_c - _b_c), _fila_liga_c("HT 0,5", _ht_c), _fila_liga_c("Over 1,5", _o15_c), _fila_liga_c("Over 2,5", _o25_c), _fila_liga_c("Under 2,5", _t_c - _o25_c)]))
                except:
                    pass
                _partes_todo.append("TABLA COMPARATIVA\n" + _limpio_cruce(html_cruce))
                try:
                    _alarma_txt = ["🚨 IA ALARMA REGLA: en live comparo el marcador exacto GF-GC de cada equipo en su condición al15/al30/al45/al60/al75/FT contra su IA ALARMA BASE. Muestra 8+: 0 veces = 🔴 JAMÁS, 1 vez = 🟡 casi jamás, 2+ = normal. Máximo 1 alarma por familia: Estado, marcador exacto HT/FT, Gol siguiente y Resultado FT. Si el corte lleva inc>0, el 0 es 🟡 provisional, nunca 🔴. al45 y FT son completos. Título especial FT: 3 🔴, o 2 🔴 + Poisson de ese marcador <10%."]
                    for _eq_al, _cond_al in [(eqA_cruce, "Local"), (eqB_cruce, "Visitante")]:
                        _up_al = _eq_al.upper().strip()
                        _d_al = df_lc[df_lc['HomeNorm'] == _up_al] if _cond_al == "Local" else df_lc[df_lc['AwayNorm'] == _up_al]
                        _partidos_al = []
                        _inc_al = 0
                        for _, _r_al in _d_al.iterrows():
                            _fid_al = str(_r_al.get('fixture_id', '')).split('.')[0]
                            _goles_al = []
                            for _e_al in ev_cruce.get(_fid_al, []):
                                if 'missed' in str(_e_al.get('tipo', '')).lower():
                                    continue
                                _goles_al.append((int(_e_al.get('m', 0)), str(_e_al.get('team', '')).upper().strip() == _up_al))
                            _goles_al.sort()
                            _gf_ft_al = int(_r_al['FTHG']) if _cond_al == "Local" else int(_r_al['FTAG'])
                            _gc_ft_al = int(_r_al['FTAG']) if _cond_al == "Local" else int(_r_al['FTHG'])
                            _gf_ht_al = int(_r_al['HTHG']) if _cond_al == "Local" else int(_r_al['HTAG'])
                            _gc_ht_al = int(_r_al['HTAG']) if _cond_al == "Local" else int(_r_al['HTHG'])
                            if len(_goles_al) != _gf_ft_al + _gc_ft_al:
                                _inc_al += 1
                            _partidos_al.append((_goles_al, _gf_ht_al, _gc_ht_al, _gf_ft_al, _gc_ft_al))
                        _n_al = len(_partidos_al)
                        _alarma_txt.append(f"🚨 IA ALARMA BASE {_eq_al} {_cond_al} ({_n_al} pj, marcador GF-GC desde su punto de vista)")
                        for _corte_al, _lab_al in [(15, "al15"), (30, "al30"), (45, "al45"), (60, "al60"), (75, "al75"), (999, "FT")]:
                            _dist_al = {}
                            _sig_f_al = _sig_c_al = _sig_sin_al = 0
                            _res_por_marc_al = {}
                            for _goles_al, _gf_ht_al, _gc_ht_al, _gf_ft_al, _gc_ft_al in _partidos_al:
                                if _corte_al == 45:
                                    _gf_al, _gc_al = _gf_ht_al, _gc_ht_al
                                elif _corte_al == 999:
                                    _gf_al, _gc_al = _gf_ft_al, _gc_ft_al
                                else:
                                    _gf_al = sum(1 for _min_al, _fav_al in _goles_al if _min_al <= _corte_al and _fav_al)
                                    _gc_al = sum(1 for _min_al, _fav_al in _goles_al if _min_al <= _corte_al and not _fav_al)
                                _marc_al = f"{_gf_al}-{_gc_al}"
                                _dist_al[_marc_al] = _dist_al.get(_marc_al, 0) + 1
                                if _corte_al != 999:
                                    _despues_al = [(_min_al, _fav_al) for _min_al, _fav_al in _goles_al if _min_al > _corte_al]
                                    if not _despues_al:
                                        _sig_sin_al += 1
                                    elif _despues_al[0][1]:
                                        _sig_f_al += 1
                                    else:
                                        _sig_c_al += 1
                                    if _corte_al in (45, 60, 75):
                                        _res_al = "G" if _gf_ft_al > _gc_ft_al else "E" if _gf_ft_al == _gc_ft_al else "P"
                                        if _marc_al not in _res_por_marc_al:
                                            _res_por_marc_al[_marc_al] = {"G": 0, "E": 0, "P": 0}
                                        _res_por_marc_al[_marc_al][_res_al] += 1
                            _dist_txt_al = ", ".join([f"{_k_al} {_v_al}/{_n_al}" for _k_al, _v_al in sorted(_dist_al.items(), key=lambda _x: (-_x[1], _x[0]))])
                            _inc_txt_al = f" inc{_inc_al}" if _inc_al and _corte_al not in (45, 999) else ""
                            _linea_al = f"{_eq_al} {_cond_al} {_lab_al}{_inc_txt_al}: {_dist_txt_al}"
                            if _corte_al != 999:
                                _linea_al += f" | sig F{_sig_f_al} C{_sig_c_al} sin{_sig_sin_al}"
                            if _res_por_marc_al:
                                _linea_al += " | FT desde ahí: " + ", ".join([f"{_k_al}->G{_v_al['G']} E{_v_al['E']} P{_v_al['P']}" for _k_al, _v_al in sorted(_res_por_marc_al.items(), key=lambda _x: (-sum(_x[1].values()), _x[0]))])
                            _alarma_txt.append(_linea_al)
                    _partes_todo.append("\n".join(_alarma_txt))
                except Exception as _e_al:
                    _partes_todo.append(f"IA ALARMA error: {_e_al!r}")
                _p_coins_t = [_p for _p in _partes_todo if _p.startswith("COINCIDENCIAS CRUCE")]
                _p_liga_t = [_p for _p in _partes_todo if _p.startswith("LIGA: ")]
                _p_resto_t = [_p for _p in _partes_todo if not _p.startswith(("CRUCE ESTATS", "CRUCE REAL", "COINCIDENCIAS CRUCE", "LIGA: ", "TABLA COMPARATIVA", "2º GOL HT"))]
                txt_todo_cruce = "\n\n".join([_p for _p in _p_coins_t + _p_liga_t + _p_resto_t if _p.strip()])
                txt_todo_cruce = _re_cruce.sub(r"(?<!\n)\n(?=(🏷 ETIQUETA|etiqueta |MURAL |mural |⏱ VENTANAS|🕐 ÚLTIMOS|MARCADORES \(|SIN GOL ->))", "\n\n", txt_todo_cruce)
                txt_todo_cruce = _re_cruce.sub(r"([^\n])((🏷 ETIQUETA|⏱ VENTANAS|🕐 ÚLTIMOS))", r"\1\n\n\2", txt_todo_cruce)
                txt_todo_cruce = _re_cruce.sub(r"(?<!\n\n)\n(?=[^\n]+ \d+/\d+ FIX2)", "\n\n", txt_todo_cruce)
                txt_todo_cruce = txt_todo_cruce.replace(f": {eqA_cruce} Local:", f":\n{eqA_cruce} Local:")
                txt_todo_cruce = _re_cruce.sub(r"(?<!\n\n)\n(?=🔥 |⏱ VENTANAS 1ª)", "\n\n", txt_todo_cruce)
                txt_todo_cruce = txt_todo_cruce.replace("\netiqueta ", "\n🏷 ETIQUETA ").replace("\nmural ", "\nMURAL ")
                with _hueco_copiar_todo:
                    _comp_cruce.html(f"""
                    <textarea id="txt_todo_cruce_top" style="position:absolute;left:-9999px">{_html_cruce.escape(txt_todo_cruce)}</textarea>
                    <button onclick="navigator.clipboard.writeText(document.getElementById('txt_todo_cruce_top').value).then(()=>{{let b=document.getElementById('btn_todo_cruce_top'); b.innerText='✓ COPIADO TODO'; b.style.background='#0f8105'; setTimeout(()=>{{b.innerText='📋 COPIAR TODO'; b.style.background='#0A2342'}},1200)}})" id="btn_todo_cruce_top" style="width:100%;background:#0A2342;color:white;border:none;border-radius:6px;padding:14px;font-weight:900;font-size:15px;cursor:pointer">📋 COPIAR TODO</button>
                    """, height=60)
                _comp_cruce.html(f"""
                <textarea id="txt_todo_cruce" style="position:absolute;left:-9999px">{_html_cruce.escape(txt_todo_cruce)}</textarea>
                <button onclick="navigator.clipboard.writeText(document.getElementById('txt_todo_cruce').value).then(()=>{{let b=document.getElementById('btn_todo_cruce'); b.innerText='✓ COPIADO TODO'; b.style.background='#0f8105'; setTimeout(()=>{{b.innerText='📋 COPIAR TODO'; b.style.background='#0A2342'}},1200)}})" id="btn_todo_cruce" style="width:100%;background:#0A2342;color:white;border:none;border-radius:6px;padding:14px;font-weight:900;font-size:15px;cursor:pointer">📋 COPIAR TODO</button>
                """, height=60)
        else:
            st.caption("Elige Equipo A y Equipo B")
#############
###############
###############
###############
###############
###############
###############
###############
###########################################################################
###############
###############
###############
###############
###############
###############
###############
####################################### ##################################################### #####################################################
##################################################### ####################################################
###############
###############
###############
###############
###############
###############
###############
###########################################################################
###############
###############
###############
###############
###############
###############
###############
####################################### ##################################################### #####################################################
##################################################### ####################################################
###############
###############
###############
###############
###############
###############
###############
###########################################################################
###############
###############
###############
###############
###############
###############
###############
####################################### ##################################################### #####################################################
##################################################### ####################################################
###############
###############
###############
###############
###############
###############
###############
###########################################################################
###############
###############
###############
###############
###############
###############
###############
####################################### ##################################################### #####################################################
##################################################### ####################################################
###############
###############
###############
###############
###############
###############
###############
###########################################################################
###############
###############
###############
###############
###############
###############
###############
####################################### ##################################################### #####################################################
##################################################### ####################################################
###############
###############
###############
###############
###############
###############
###############
###########################################################################
###############
###############
###############
###############
###############
###############
###############
####################################### ##################################################### #####################################################
##################################################### ####################################################
###############
###############
###############
###############
###############
###############
###############
###########################################################################
###############
###############
###############
###############
###############
###############
###############
####################################### ##################################################### #####################################################
##################################################### ####################################################
###############
###############
###############
###############
###############
###############
###############
###########################################################################
###############
###############
###############
###############
###############
###############
###############
####################################### ##################################################### #####################################################
##################################################### ####################################################
###############
###############
###############
###############
###############
###############
###############
###########################################################################
###############
###############
###############
###############
###############
###############
###############
####################################### ##################################################### #####################################################
##################################################### #######################################
with st.expander("FUTUROS CRUCE - COINCIDENCIAS POR FECHAS", expanded=False):
    import pathlib
    from datetime import date, timedelta

    @st.cache_data(show_spinner=False)
    def cargar_futuros_cruce():
        def _find(name):
            for b in [pathlib.Path(name), pathlib.Path(__file__).parent.resolve() / name, pathlib.Path("/mnt/data") / name]:
                if b.exists():
                    return b
            return None
        # Base historica: solo columnas necesarias
        df = pd.DataFrame()
        p = _find("base_partidos.parquet")
        if p:
            try: df = pd.read_parquet(p)
            except: df = pd.DataFrame()
        if df.empty:
            p = _find("base_partidos.csv")
            if p:
                try: df = pd.read_csv(p, on_bad_lines="skip")
                except: df = pd.DataFrame()
        # Futuros
        fut = pd.DataFrame()
        p = _find("partidos_futuros.parquet")
        if p:
            try: fut = pd.read_parquet(p)
            except: fut = pd.DataFrame()
        if fut.empty:
            p = _find("partidos_futuros.csv")
            if p:
                try: fut = pd.read_csv(p, on_bad_lines="skip")
                except: fut = pd.DataFrame()
        if df.empty or fut.empty:
            return {}, fut, {}
        for c in ["FTHG", "FTAG", "HTHG", "HTAG", "HC", "AC", "HST", "AST", "HS", "AS"]:
            if c not in df.columns:
                df[c] = 0
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
        df["TOT"] = df["FTHG"] + df["FTAG"]
        df["TOT_HT"] = df["HTHG"] + df["HTAG"]
        df["TOT_2P"] = df["TOT"] - df["TOT_HT"]
        df["Date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
        df = df.sort_values("Date", kind="stable").reset_index(drop=True)
        # Metricas del bloque verde COINCIDENCIAS CRUCE
        metricas = {
            "BTTS SI": (df["FTHG"] > 0) & (df["FTAG"] > 0),
            "HT 0,5": df["TOT_HT"] > 0.5,
            "Over 1,5": df["TOT"] > 1.5,
            "Over 2,5": df["TOT"] > 2.5,
            "Over 2,5 + BTTS SI": (df["TOT"] > 2.5) & (df["FTHG"] > 0) & (df["FTAG"] > 0),
            "HT 0,5 + Over 2,5": (df["TOT_HT"] > 0.5) & (df["TOT"] > 2.5),
            "Over 3,5": df["TOT"] > 3.5,
            "Goles 2ª parte 2+": df["TOT_2P"] >= 2,
            "BTTS NO": ~((df["FTHG"] > 0) & (df["FTAG"] > 0)),
            "HT Under 0,5": df["TOT_HT"] < 0.5,
            "Under 1,5": df["TOT"] < 1.5,
            "Under 2,5": df["TOT"] < 2.5,
            "Under 3,5": df["TOT"] < 3.5,
            "Under 1,5 2ª parte": df["TOT_2P"] < 1.5,
        }
        # Una sola pasada: stats[equipo][L/V][metrica] = (cumple, jugados, %)
        stats = {}
        home = df["HomeTeam"].astype(str).str.upper().str.strip().tolist()
        away = df["AwayTeam"].astype(str).str.upper().str.strip().tolist()
        cols = {k: v.astype(int).tolist() for k, v in metricas.items()}
        _hc = df["HC"].tolist()
        _ac = df["AC"].tolist()
        _hcp = df["HomeClasPos"].tolist() if "HomeClasPos" in df.columns else [None] * len(df)
        _hcpts = df["HomeClasPts"].tolist() if "HomeClasPts" in df.columns else [None] * len(df)
        _acp = df["AwayClasPos"].tolist() if "AwayClasPos" in df.columns else [None] * len(df)
        _acpts = df["AwayClasPts"].tolist() if "AwayClasPts" in df.columns else [None] * len(df)
        _jor = df["jornada_num"].tolist() if "jornada_num" in df.columns else [0] * len(df)
        _liga_hist = df["League"].astype(str).tolist() if "League" in df.columns else [""] * len(df)
        _fthg = df["FTHG"].tolist(); _ftag = df["FTAG"].tolist()
        _hthg = df["HTHG"].tolist(); _htag = df["HTAG"].tolist()
        for i in range(len(df)):
            for equipo, cond, _pro, _pos, _pts, _rpos, _gf, _gc, _gfht, _gcht in [(home[i], "L", _hc[i], _hcp[i], _hcpts[i], _acp[i], _fthg[i], _ftag[i], _hthg[i], _htag[i]), (away[i], "V", _ac[i], _acp[i], _acpts[i], _hcp[i], _ftag[i], _fthg[i], _htag[i], _hthg[i])]:
                s = stats.setdefault(equipo, {"L": {}, "V": {}})[cond]
                stats[equipo]["liga"] = _liga_hist[i]
                try:
                    stats[equipo]["clas"] = (int(float(_pos)), int(float(_pts)))
                except:
                    pass
                s["_n"] = s.get("_n", 0) + 1
                s["_gf"] = s.get("_gf", 0) + _gf
                s["_gc"] = s.get("_gc", 0) + _gc
                s["_gfht"] = s.get("_gfht", 0) + _gfht
                s["_gcht"] = s.get("_gcht", 0) + _gcht
                s["_corn_pro"] = s.get("_corn_pro", 0) + _pro
                s["_corn_tot"] = s.get("_corn_tot", 0) + _hc[i] + _ac[i]
                _j_corn = int("".join(ch for ch in str(_jor[i]) if ch.isdigit()) or 0)
                _contra_corn = _hc[i] + _ac[i] - _pro
                try:
                    _rival_corn = int(float(_rpos))
                except:
                    _rival_corn = 0
                s.setdefault("_corn_ult", []).append((_j_corn, int(_pro), int(_contra_corn), _rival_corn))
                stats[equipo].setdefault("_corn_ult_total", []).append((_j_corn, int(_pro), int(_contra_corn), _rival_corn))
                _tpf = int(df["HST"].iloc[i]) if cond == "L" else int(df["AST"].iloc[i])
                _tpc = int(df["AST"].iloc[i]) if cond == "L" else int(df["HST"].iloc[i])
                _fecha_ult = str(df["Date"].iloc[i])[:10]
                s["_tp_f"] = s.get("_tp_f", 0) + _tpf
                s["_tp_c"] = s.get("_tp_c", 0) + _tpc
                s["_tt_f"] = s.get("_tt_f", 0) + int(df["HS"].iloc[i] if cond == "L" else df["AS"].iloc[i])
                s["_tt_c"] = s.get("_tt_c", 0) + int(df["AS"].iloc[i] if cond == "L" else df["HS"].iloc[i])
                s["_g"] = s.get("_g", 0) + (1 if _gf > _gc else 0)
                s["_e"] = s.get("_e", 0) + (1 if _gf == _gc else 0)
                s["_p"] = s.get("_p", 0) + (1 if _gf < _gc else 0)
                s["_marca2"] = s.get("_marca2", 0) + (1 if _gf >= 2 else 0)
                s["_encaja2"] = s.get("_encaja2", 0) + (1 if _gc >= 2 else 0)
                s["_port0"] = s.get("_port0", 0) + (1 if _gc == 0 else 0)
                s["_sinmarcar"] = s.get("_sinmarcar", 0) + (1 if _gf == 0 else 0)
                s["_marca2p"] = s.get("_marca2p", 0) + (1 if _gf - _gfht > 0 else 0)
                _mft = s.setdefault("_marc_ft", {})
                _kft = f"{int(_gf)}-{int(_gc)}"
                _mft[_kft] = _mft.get(_kft, 0) + 1
                _mht = s.setdefault("_marc_ht", {})
                _kht = f"{int(_gfht)}-{int(_gcht)}"
                _mht[_kht] = _mht.get(_kht, 0) + 1
                s.setdefault("_ult_res", []).append((_j_corn, int(_gf), int(_gc), int(_gfht), int(_gcht), _rival_corn, _tpf, _tpc, int(_pro), int(_contra_corn), _fecha_ult))
                stats[equipo].setdefault("_ult_res_total", []).append((_j_corn, int(_gf), int(_gc), int(_gfht), int(_gcht), _rival_corn, _tpf, _tpc, int(_pro), int(_contra_corn), _fecha_ult))
                s.setdefault("_u_ht15", []).append(1 if _gfht + _gcht >= 2 else 0)
                stats[equipo].setdefault("_u_ht15_total", []).append(1 if _gfht + _gcht >= 2 else 0)
                for k in cols:
                    s[k] = s.get(k, 0) + cols[k][i]
                    s.setdefault("_u_" + k, []).append(cols[k][i])
                    stats[equipo].setdefault("_u_total_" + k, []).append(cols[k][i])
        for equipo in stats:
            for cond in ("L", "V"):
                s = stats[equipo][cond]
                n = s.get("_n", 0)
                for k in list(metricas):
                    cumple = s.get(k, 0)
                    s[k] = (cumple, n, round(cumple / n * 100, 1) if n else 0.0)
                    _ult4 = s.get("_u_" + k, [])[-4:]
                    s["_ult_" + k] = f"{sum(_ult4)}/{len(_ult4)}"
        fut["Date"] = pd.to_datetime(fut["Date"], errors="coerce")
        _n_eq_liga = {}
        for _lg, _g in df.groupby("League"):
            _n_eq_liga[str(_lg)] = len(set(_g["HomeTeam"].astype(str).str.upper().str.strip()) | set(_g["AwayTeam"].astype(str).str.upper().str.strip()))
        return stats, fut.dropna(subset=["Date"]), _n_eq_liga

    _stats_fut, _fut, _equipos_liga_fut = cargar_futuros_cruce()
    @st.cache_data(show_spinner=False)
    def _cargar_ventanas_fut():
        for _nom in ["Estadisticas-Ventanas-Goles.parquet", "Estadisticas-Ventanas-Goles.csv"]:
            for _b in [pathlib.Path(_nom), pathlib.Path(__file__).parent.resolve() / _nom]:
                if _b.exists():
                    try:
                        _d = pd.read_parquet(_b) if _nom.endswith(".parquet") else pd.read_csv(_b)
                        _d["Equipo_UP"] = _d["Equipo"].astype(str).str.upper().str.strip()
                        return _d.set_index("Equipo_UP").to_dict("index")
                    except:
                        pass
        return {}
    _vent_fut = _cargar_ventanas_fut()
    @st.cache_data(show_spinner=False)
    def _cargar_etiquetas_fut():
        for _b in [pathlib.Path(__file__).parent.resolve() / "Estadisticas-Etiquetas.parquet", pathlib.Path("Estadisticas-Etiquetas.parquet")]:
            if _b.exists():
                try:
                    _d = pd.read_parquet(_b)
                    _d["Equipo_UP"] = _d["Equipo"].astype(str).str.upper().str.strip()
                    return _d.set_index("Equipo_UP").to_dict("index")
                except:
                    pass
        return {}
    _etq_fut = _cargar_etiquetas_fut()
    @st.cache_data(show_spinner=False)
    def _cargar_nivel_fut():
        for _nom in ["Estadisticas-Etiquetas-Nivel.parquet", "Estadisticas-Etiquetas-Nivel.csv"]:
            for _b in [pathlib.Path(_nom), pathlib.Path(__file__).parent.resolve() / _nom]:
                if _b.exists():
                    try:
                        _d = pd.read_parquet(_b) if _nom.endswith(".parquet") else pd.read_csv(_b, encoding="utf-8-sig")
                        _sal = {}
                        for _, _f in _d.iterrows():
                            _sal[(str(_f["Equipo_UP"]).upper().strip(), str(_f["Lado"]).strip(), str(_f["Vs"]).strip())] = str(_f["Linea"]).strip()
                        if _sal:
                            return _sal
                    except:
                        pass
        return {}
    _nivel_fut = _cargar_nivel_fut()
    @st.cache_data(show_spinner=False)
    def _cargar_estado_fut():
        for _nom in ["Estadisticas-Estado-Marcador.parquet", "Estadisticas-Estado-Marcador.csv"]:
            for _b in [pathlib.Path(_nom), pathlib.Path(__file__).parent.resolve() / _nom]:
                if _b.exists():
                    try:
                        _d = pd.read_parquet(_b) if _nom.endswith(".parquet") else pd.read_csv(_b)
                        _sal = {}
                        for _, _f in _d.iterrows():
                            if str(_f["Ambito"]).strip() != "Equipo":
                                continue
                            try:
                                if float(_f["N"]) < 3:
                                    continue
                            except:
                                continue
                            _sal[(str(_f["Equipo"]).upper().strip(), str(_f["Lado"]).strip(), str(_f["Marcador"]).strip(), int(float(_f["Corte"])))] = str(_f["Linea"]).strip()
                        if _sal:
                            return _sal
                    except:
                        pass
        return {}
    _estado_fut = _cargar_estado_fut()
    @st.cache_data(show_spinner=False)
    def _cargar_alarma_fut():
        for _nom in ["Estadisticas-Estado-Marcador.parquet", "Estadisticas-Estado-Marcador.csv"]:
            for _b in [pathlib.Path(_nom), pathlib.Path(__file__).parent.resolve() / _nom]:
                if _b.exists():
                    try:
                        _d = pd.read_parquet(_b) if _nom.endswith(".parquet") else pd.read_csv(_b)
                        _sal = {}
                        for _, _f in _d.iterrows():
                            if str(_f["Ambito"]).strip() != "Equipo":
                                continue
                            try:
                                _gf_a, _gc_a = [int(float(_x)) for _x in str(_f["Marcador"]).strip().split("-")]
                                _n_a = int(float(_f["N"]))
                                _corte_a = int(float(_f["Corte"]))
                            except:
                                continue
                            _clave_a = (str(_f["Equipo"]).upper().strip(), str(_f["Lado"]).strip())
                            _por_corte = _sal.setdefault(_clave_a, {})
                            _g_a, _e_a, _p_a, _t_a = _por_corte.get(_corte_a, (0, 0, 0, 0))
                            if _gf_a > _gc_a:
                                _g_a += _n_a
                            elif _gf_a == _gc_a:
                                _e_a += _n_a
                            else:
                                _p_a += _n_a
                            _por_corte[_corte_a] = (_g_a, _e_a, _p_a, _t_a + _n_a)
                        if _sal:
                            return _sal
                    except:
                        pass
        return {}
    _alarma_fut = _cargar_alarma_fut()
    @st.cache_data(show_spinner=False)
    def _cargar_goleadores_fut():
        for _nom in ["base_goles.parquet", "base_goles.csv"]:
            for _b in [pathlib.Path(_nom), pathlib.Path(__file__).parent.resolve() / _nom]:
                if _b.exists():
                    try:
                        _d = pd.read_parquet(_b) if _nom.endswith(".parquet") else pd.read_csv(_b, on_bad_lines="skip")
                        if "tipo" in _d.columns:
                            _d = _d[~_d["tipo"].astype(str).str.contains("Missed", na=False)]
                        _col_eq = "equipo" if "equipo" in _d.columns else [c for c in _d.columns if "equipo" in str(c).lower()][0]
                        _col_jug = "jugador" if "jugador" in _d.columns else [c for c in _d.columns if any(_t in str(c).lower() for _t in ("jugador", "player", "goleador", "autor"))][0]
                        _conteo = {}
                        for _eq_raw, _jug_raw in zip(_d[_col_eq], _d[_col_jug]):
                            _eq = str(_eq_raw).upper().strip()
                            _jug = str(_jug_raw).strip()
                            if not _eq or not _jug or _jug.lower() in ("nan", "none"):
                                continue
                            _p = [x.strip(".") for x in _jug.lower().split() if x.strip(".")]
                            _clave = (_p[-1] + " " + _p[0][0]) if len(_p) >= 2 else _jug.lower()
                            _conteo.setdefault(_eq, {}).setdefault(_clave, []).append(_jug)
                        _sal = {}
                        for _eq, _jugs in _conteo.items():
                            _tot = sum(len(_v) for _v in _jugs.values())
                            _top = sorted(_jugs.values(), key=len, reverse=True)[:3]
                            _sal[_eq] = ", ".join(f"{max(_v, key=len)} {len(_v)} ({len(_v) / _tot * 100:.0f}%)" for _v in _top) + f" de {_tot} goles"
                        if _sal:
                            return _sal
                    except:
                        pass
        return {}
    _goleadores_fut = _cargar_goleadores_fut()
    if _fut.empty or not _stats_fut:
        st.caption("Sin partidos_futuros.csv o sin base de partidos")
    else:
        _hoy = date.today()
        _c1, _c2, _c3, _c4 = st.columns(4)
        with _c1:
            _desde = st.date_input("DESDE", _hoy, key="fut_desde")
        with _c2:
            _hasta = st.date_input("HASTA", _hoy + timedelta(days=7), key="fut_hasta")
        with _c3:
            _umbral = st.selectbox("UMBRAL % (los 2 >)", [50, 55, 60, 65, 70, 75], key="fut_umbral")
        with _c4:
            _min_coin = st.selectbox("MIN COINCIDENCIAS", [1, 2, 3, 4, 5, 6], index=2, key="fut_min_coin")
        _sel = _fut[(_fut["Date"].dt.date >= _desde) & (_fut["Date"].dt.date <= _hasta)]
        _ligas_fut = sorted(_sel["League"].dropna().astype(str).unique().tolist())
        _ligas_sel = st.multiselect("LIGAS", _ligas_fut, default=_ligas_fut, key="fut_ligas")
        _sel = _sel[_sel["League"].astype(str).isin(_ligas_sel)]
        _coincidir_corn = st.selectbox("COINCIDIR CORNERES", ["-", "SI"], key="fut_coincidir_corn")
        _slot_copiar_arriba_fut = st.empty()
        _alias = {"AUSTRIA VIENNA AM": "AUSTRIA VIENNA", "WIDZEW ODZ": "WIDZEW LODZ"}
        _salida = []
        for _, r in _sel.iterrows():
            _a_nom = str(r["HomeTeam"]).upper().strip()
            _b_nom = str(r["AwayTeam"]).upper().strip()
            _a = _stats_fut.get(_alias.get(_a_nom, _a_nom), {}).get("L", {})
            _b = _stats_fut.get(_alias.get(_b_nom, _b_nom), {}).get("V", {})
            if not _a or not _b:
                continue
            _coins = []
            for _k in ["BTTS SI", "HT 0,5", "Over 1,5", "Over 2,5", "Over 2,5 + BTTS SI",
                       "HT 0,5 + Over 2,5", "Over 3,5", "Goles 2ª parte 2+",
                       "BTTS NO", "HT Under 0,5", "Under 1,5", "Under 2,5",
                       "Under 3,5", "Under 1,5 2ª parte"]:
                _pa, _pb = _a[_k][2], _b[_k][2]
                if _pa > _umbral and _pb > _umbral:
                    _coins.append((_k, _pa, _pb, _a.get("_ult_" + _k, "-"), _b.get("_ult_" + _k, "-")))
            _h_lf = _a.get("_corn_pro", 0) / _a["_n"] if _a.get("_n") else 0.0
            _h_lc = (_a.get("_corn_tot", 0) - _a.get("_corn_pro", 0)) / _a["_n"] if _a.get("_n") else 0.0
            _a_vf = _b.get("_corn_pro", 0) / _b["_n"] if _b.get("_n") else 0.0
            _a_vc = (_b.get("_corn_tot", 0) - _b.get("_corn_pro", 0)) / _b["_n"] if _b.get("_n") else 0.0
            _hay_datos_corn = _a.get("_corn_tot", 0) > 0 and _b.get("_corn_tot", 0) > 0
            _hay_edge_corn = _hay_datos_corn and (
                (_h_lf >= 2.5 and _a_vc >= 2.5) or (_h_lf <= 1.5 and _a_vc <= 1.5) or
                (_a_vf >= 2.5 and _h_lc >= 2.5) or (_a_vf <= 1.5 and _h_lc <= 1.5)
            )
            if len(_coins) >= _min_coin and (_coincidir_corn == "-" or _hay_edge_corn):
                _fuerza = min(min(_pa, _pb) for _, _pa, _pb, _ua, _ub in _coins)
                _salida.append((len(_coins), _fuerza, r, _coins))
        # Dividido por ligas. Dentro de cada liga: de mayor % a menor %.
        # El % que ordena es el menor de los dos (A Local y B Visitante):
        # manda el mas flojo de la coincidencia, no la media.
        _por_liga = {}
        for _item in _salida:
            _por_liga.setdefault(str(_item[2]["League"]), []).append(_item)
        st.caption(f"{len(_sel)} partidos futuros entre {_desde} y {_hasta} | "
                   f"{len(_salida)} cumplen {_min_coin}+ coincidencias > {_umbral}% | "
                   f"{len(_por_liga)} ligas")
        _copia_fut = [f"futuros cruce {_desde} a {_hasta} | {_min_coin}+ coincidencias > {_umbral}% | {len(_salida)} partidos",
                      "IA LIVE PESO (vale para todos): gol esperado hoy = TP hoy x convierte de su linea IA TIROS ; rival = TP rival hoy x le convierten ; si TP hoy igual o mayor que esperado al minuto y goles hoy menor que gol esperado hoy, subir gol ; si TP hoy menor que 60% del esperado, bajar aunque el historial sea bueno ; corners igual contra corn tot esperado",
                      "IA ALARMA REGLA (vale para todos): comparar marcador y minuto de hoy contra IA ALARMA BASE de cada equipo en su condicion ; 0 veces con muestra 8+ = 🔴 JAMAS, 1 vez = 🟡 SOLO 1 VEZ, 2+ = normal y no se dice ; si el total del corte es menor que los pj de la muestra, ese corte esta incompleto y un 0 ahi baja a 🟡 provisional, nunca 🔴, porque el partido que falta podria ser justo ese estado ; el al45 y el FT si estan completos ; maximo 1 alarma por familia (Estado al corte / Marcador exacto solo HT y FT / Gol sin marcar-marca2a-encaja2a / Resultado FT) para no contar el mismo hecho varias veces ; 🔴 tiene prioridad sobre 🟡 ; solo en FT, si hay 3 familias en 🔴 o 2 familias en 🔴 + prob Poisson del marcador final menor 10%, titular 🔴🔴🔴 PARTIDO QUE DESTROZA TODAS LAS ESTADISTICAS con las familias rotas y la prob"]
        for _liga in sorted(_por_liga):
            _items = sorted(_por_liga[_liga],
                            key=lambda x: (-x[1], -x[0], str(x[2]["Date"])))
            _n_eq_txt = f" {_equipos_liga_fut[_liga]} equipos" if _liga in _equipos_liga_fut else ""
            _copia_fut.append("")
            _copia_fut.append(f"{_liga} ({len(_items)}){_n_eq_txt}")
            import math as _math_fut
            def _p_over_fut(_lam, _linea):
                if _lam <= 0:
                    return 0.0
                _k = int(_linea)
                return max(0.0, min(1.0, 1 - sum(_math_fut.exp(-_lam) * _lam ** _i / _math_fut.factorial(_i) for _i in range(_k + 1))))
            _vals_liga = [_v for _v in _stats_fut.values() if isinstance(_v, dict) and _v.get("liga") == _liga]
            _lig_n = sum(_v.get("L", {}).get("_n", 0) for _v in _vals_liga)
            if _lig_n > 0:
                _lig_gf_l = sum(_v.get("L", {}).get("_gf", 0) for _v in _vals_liga) / _lig_n
                _lig_gf_v = sum(_v.get("V", {}).get("_gf", 0) for _v in _vals_liga) / _lig_n
                _lig_ht_l = sum(_v.get("L", {}).get("_gfht", 0) for _v in _vals_liga) / _lig_n
                _lig_ht_v = sum(_v.get("V", {}).get("_gfht", 0) for _v in _vals_liga) / _lig_n
                _lig_corn_n = sum(_v.get("L", {}).get("_n", 0) for _v in _vals_liga if _v.get("L", {}).get("_corn_tot", 0) > 0)
                _lig_corn = sum(_v.get("L", {}).get("_corn_tot", 0) for _v in _vals_liga) / _lig_corn_n if _lig_corn_n else 0
                _copia_fut.append(f"IA BASE LIGA {_liga}: {_lig_n} partidos | goles/partido {_lig_gf_l + _lig_gf_v:.2f} (Local {_lig_gf_l:.2f} - Visitante {_lig_gf_v:.2f}) | HT goles/partido {_lig_ht_l + _lig_ht_v:.2f} ({_lig_ht_l:.2f} - {_lig_ht_v:.2f}) | corners/partido {_lig_corn:.1f}")
                _copia_fut.append(f"IA BASE LIGA mercados aprox: Over 1,5 {_p_over_fut(_lig_gf_l + _lig_gf_v, 1.5) * 100:.0f}% | Over 2,5 {_p_over_fut(_lig_gf_l + _lig_gf_v, 2.5) * 100:.0f}% | BTTS SI {(1 - _math_fut.exp(-_lig_gf_l)) * (1 - _math_fut.exp(-_lig_gf_v)) * 100:.0f}% | HT Over 0,5 {_p_over_fut(_lig_ht_l + _lig_ht_v, 0.5) * 100:.0f}% | Corners Over 9,5 {_p_over_fut(_lig_corn, 9.5) * 100:.0f}%")
                _eqs_liga_ia = [_n for _n, _v in _stats_fut.items() if isinstance(_v, dict) and _v.get("liga") == _liga and _vent_fut.get(_n)]
                if _eqs_liga_ia:
                    def _vp_liga_ia(_d, _kk):
                        try: return float(_d.get(_kk, 0) or 0)
                        except: return 0.0
                    _copia_fut.append(f"IA BASE LIGA ventanas gol en franja: " + " | ".join([f"{_lab} {sum(_vp_liga_ia(_vent_fut[_n], f'{_tag}_Totales_Total_%') for _n in _eqs_liga_ia) / len(_eqs_liga_ia):.1f}%" for _tag, _lab in [("V0115", "01-15"), ("V1630", "16-30"), ("V3145", "31-45+"), ("V4660", "46-60"), ("V6175", "61-75"), ("V7690", "76-90+")]]))
            st.markdown(f"<div style='font-family:monospace;font-size:13px;font-weight:900;"
                        f"background:#0A2342;color:#fff;padding:6px 8px;border-radius:6px;"
                        f"margin:14px 0 4px 0'>{_liga} ({len(_items)}){_n_eq_txt}</div>",
                        unsafe_allow_html=True)
            for _n_coin, _fuerza, r, _coins in _items:
                def _corn_vals(_nom):
                    _s = _stats_fut.get(_alias.get(str(_nom).upper().strip(), str(_nom).upper().strip()), {})
                    _lp = _s.get("L", {}).get("_corn_pro", 0); _lt = _s.get("L", {}).get("_corn_tot", 0); _ln = _s.get("L", {}).get("_n", 0)
                    _vp = _s.get("V", {}).get("_corn_pro", 0); _vt = _s.get("V", {}).get("_corn_tot", 0); _vn = _s.get("V", {}).get("_n", 0)
                    return {
                        "tf": (_lp + _vp) / (_ln + _vn) if (_ln + _vn) else 0.0,
                        "tc": ((_lt - _lp) + (_vt - _vp)) / (_ln + _vn) if (_ln + _vn) else 0.0,
                        "lf": _lp / _ln if _ln else 0.0,
                        "lc": (_lt - _lp) / _ln if _ln else 0.0,
                        "vf": _vp / _vn if _vn else 0.0,
                        "vc": (_vt - _vp) / _vn if _vn else 0.0,
                        "ult_t": _s.get("_corn_ult_total", []),
                        "ult_l": _s.get("L", {}).get("_corn_ult", []),
                        "ult_v": _s.get("V", {}).get("_corn_ult", []),
                    }
                _ch_corn = _corn_vals(r['HomeTeam'])
                _ca_corn = _corn_vals(r['AwayTeam'])
                def _edge_corn(_af, _cntr):
                    if _af >= 2.5 and _cntr >= 2.5:
                        return "#00c853"
                    if _af <= 1.5 and _cntr <= 1.5:
                        return "#ff2a2a"
                    return ""
                def _sub_corn(_v, _col):
                    _t = f"{_v:.1f}"
                    return f"<span style='text-decoration:underline;text-decoration-color:{_col};text-decoration-thickness:3px;text-underline-offset:3px;font-weight:900'>{_t}</span>" if _col else _t
                def _ult_corn(_lista, _idx, _lab):
                    _u = list(reversed(_lista[-6:]))
                    return f"{_lab}[" + " ".join(f"J{_x[0]}:{_x[_idx]}vs{_x[3]}º" if len(_x) > 3 and _x[3] else f"J{_x[0]}:{_x[_idx]}" for _x in _u) + "]" if _u else f"{_lab}[]"
                _col_h = _edge_corn(_ch_corn["lf"], _ca_corn["vc"])
                _col_a = _edge_corn(_ca_corn["vf"], _ch_corn["lc"])
                _lineas = []
                if _ch_corn['tf'] + _ch_corn['tc'] > 0 and _ca_corn['tf'] + _ca_corn['tc'] > 0:
                    _lineas = [
                        f"🚩 CORNERS {r['HomeTeam']}:",
                        f"Total {_ult_corn(_ch_corn['ult_t'], 1, 'af')} {_ult_corn(_ch_corn['ult_t'], 2, 'cntr')}",
                        f"media (a.f.) {_ch_corn['tf']:.1f} / (cntr) {_ch_corn['tc']:.1f}",
                        f"Local {_ult_corn(_ch_corn['ult_l'], 1, 'af')} {_ult_corn(_ch_corn['ult_l'], 2, 'cntr')}",
                        f"media (a.f.) {_sub_corn(_ch_corn['lf'], _col_h)} / (cntr) {_sub_corn(_ch_corn['lc'], _col_a)}",
                        f"Visitante (a.f.) {_ch_corn['vf']:.1f} / (cntr) {_ch_corn['vc']:.1f}",
                        f"🚩 CORNERS {r['AwayTeam']}:",
                        f"Total {_ult_corn(_ca_corn['ult_t'], 1, 'af')} {_ult_corn(_ca_corn['ult_t'], 2, 'cntr')}",
                        f"media (a.f.) {_ca_corn['tf']:.1f} / (cntr) {_ca_corn['tc']:.1f}",
                        f"Local (a.f.) {_ca_corn['lf']:.1f} / (cntr) {_ca_corn['lc']:.1f}",
                        f"Visitante {_ult_corn(_ca_corn['ult_v'], 1, 'af')} {_ult_corn(_ca_corn['ult_v'], 2, 'cntr')}",
                        f"media (a.f.) {_sub_corn(_ca_corn['vf'], _col_a)} / (cntr) {_sub_corn(_ca_corn['vc'], _col_h)}",
                    ]
                def _sub_fut(_p, _u):
                    try:
                        _un, _ud = [float(_x) for _x in str(_u).split("/")]
                        _ur = _un / _ud if _ud else 0
                    except:
                        return f"{_p:.1f}%"
                    if (_ur == 1 and _p < 65) or (_p >= 65 and _ur <= 0.2):
                        _col = "#ff2a2a"
                    elif _p >= 75 or (_p > 50 and _ur < 0.6):
                        _col = "#ffd600"
                    elif _p > 50 and _ur >= 0.6:
                        _col = "#00c853"
                    else:
                        _col = ""
                    _t = f"{_p:.1f}% [ult4 {_u}]"
                    return f"<span style='text-decoration:underline;text-decoration-color:{_col};text-decoration-thickness:3px;text-underline-offset:3px'>{_t}</span>" if _col else _t
                for _k, _pa, _pb, _ua, _ub in _coins:
                    _base = {"BTTS SI": 55, "HT 0,5": 72, "Over 1,5": 78, "Over 2,5": 56, "Over 2,5 + BTTS SI": 38, "HT 0,5 + Over 2,5": 42, "Over 3,5": 35, "Goles 2ª parte 2+": 45, "BTTS NO": 45, "HT Under 0,5": 28, "Under 1,5": 22, "Under 2,5": 44, "Under 3,5": 65, "Under 1,5 2ª parte": 55}.get(_k, 50)
                    _g = round(((_pa + _base) / 2 + (_pb + _base) / 2) / 2, 1)
                    _lineas.append(f"🔥 {_k}:")
                    _lineas.append(f"{r['HomeTeam']} Local {_sub_fut(_pa, _ua)}")
                    _lineas.append(f"{r['AwayTeam']} Visitante {_sub_fut(_pb, _ub)} => <span style='color:#9c27b0;font-weight:900'>{_g:.1f}%</span>")
                _ch = _stats_fut.get(_alias.get(str(r['HomeTeam']).upper().strip(), str(r['HomeTeam']).upper().strip()), {}).get("clas")
                _ca = _stats_fut.get(_alias.get(str(r['AwayTeam']).upper().strip(), str(r['AwayTeam']).upper().strip()), {}).get("clas")
                _h_txt = f"{_ch[0]}º ({_ch[1]}pts) {r['HomeTeam']} (Local)" if _ch else f"{r['HomeTeam']} (Local)"
                _a_txt = f"{_ca[0]}º ({_ca[1]}pts) {r['AwayTeam']} (Visitante)" if _ca else f"{r['AwayTeam']} (Visitante)"
                _copia_fut.append(f"{str(r['Date'])[:10]} {r.get('Hora','')} | {r.get('jornada','')} | {_fuerza:.1f}%")
                _copia_fut.append(f"- {_n_coin} coincidencias")
                _copia_fut.append(_h_txt)
                _copia_fut.append(_a_txt)
                import re as _re_fut
                _ini_copia = 12 if _lineas and _lineas[0].startswith("🚩") else 0
                if _ini_copia:
                    _copia_fut.append(f"CORNERS {r['HomeTeam']}: Total af {_ch_corn['tf']:.1f} cntr {_ch_corn['tc']:.1f} | Local af {_ch_corn['lf']:.1f} cntr {_ch_corn['lc']:.1f}")
                    _copia_fut.append(f"CORNERS {r['AwayTeam']}: Total af {_ca_corn['tf']:.1f} cntr {_ca_corn['tc']:.1f} | Visitante af {_ca_corn['vf']:.1f} cntr {_ca_corn['vc']:.1f}")
                _copia_fut.extend([_re_fut.sub(r"<[^>]+>", "", _l) for _l in _lineas[_ini_copia:]])
                import math as _math_fut
                def _p_over_fut(_lam, _linea):
                    if _lam <= 0:
                        return 0.0
                    _k = int(_linea)
                    return max(0.0, min(1.0, 1 - sum(_math_fut.exp(-_lam) * _lam ** _i / _math_fut.factorial(_i) for _i in range(_k + 1))))
                _exp_h_corn = (_ch_corn["lf"] + _ca_corn["vc"]) / 2
                _exp_a_corn = (_ca_corn["vf"] + _ch_corn["lc"]) / 2
                _exp_t_corn = _exp_h_corn + _exp_a_corn
                _sa_ia = _stats_fut.get(_alias.get(str(r['HomeTeam']).upper().strip(), str(r['HomeTeam']).upper().strip()), {}).get("L", {})
                _sb_ia = _stats_fut.get(_alias.get(str(r['AwayTeam']).upper().strip(), str(r['AwayTeam']).upper().strip()), {}).get("V", {})
                _na_ia = _sa_ia.get("_n", 0) or 1
                _nb_ia = _sb_ia.get("_n", 0) or 1
                _copia_fut.append(f"IA muestra: {r['HomeTeam']} Local {_sa_ia.get('_n', 0)} pj | {r['AwayTeam']} Visitante {_sb_ia.get('_n', 0)} pj | liga {_equipos_liga_fut.get(_liga, '-')} equipos")

                if "_gf" in _sa_ia and "_gf" in _sb_ia:
                    _exp_h_gol = (_sa_ia["_gf"] / _na_ia + _sb_ia["_gc"] / _nb_ia) / 2
                    _exp_a_gol = (_sb_ia["_gf"] / _nb_ia + _sa_ia["_gc"] / _na_ia) / 2
                    _exp_h_ht = (_sa_ia["_gfht"] / _na_ia + _sb_ia["_gcht"] / _nb_ia) / 2
                    _exp_a_ht = (_sb_ia["_gfht"] / _nb_ia + _sa_ia["_gcht"] / _na_ia) / 2
                    _lam_gol = _exp_h_gol + _exp_a_gol
                    _lam_ht = _exp_h_ht + _exp_a_ht
                    _copia_fut.append(f"IA GF/GC {r['HomeTeam']} Local: GF {_sa_ia['_gf'] / _na_ia:.2f} GC {_sa_ia['_gc'] / _na_ia:.2f} | HT GF {_sa_ia['_gfht'] / _na_ia:.2f} GC {_sa_ia['_gcht'] / _na_ia:.2f}")
                    _copia_fut.append(f"IA GF/GC {r['AwayTeam']} Visitante: GF {_sb_ia['_gf'] / _nb_ia:.2f} GC {_sb_ia['_gc'] / _nb_ia:.2f} | HT GF {_sb_ia['_gfht'] / _nb_ia:.2f} GC {_sb_ia['_gcht'] / _nb_ia:.2f}")
                    def _ult_res_txt(_s):
                        _u = list(reversed(_s.get("_ult_res", [])[-6:]))
                        def _uno(_x):
                            _base = f"J{_x[0]}:{_x[1]}-{_x[2]}(HT{_x[3]}-{_x[4]})" + (f"vs{_x[5]}º" if _x[5] else "")
                            if len(_x) > 9 and (_x[6] + _x[7] > 0 or _x[8] + _x[9] > 0):
                                _base += f" TP{_x[6]}-{_x[7]} Córn{_x[8]}-{_x[9]}"
                            return _base
                        return " ".join(_uno(_x) for _x in _u)
                    if _sa_ia.get("_ult_res"):
                        _copia_fut.append(f"IA ULT6 {r['HomeTeam']} Local (GF-GC): {_ult_res_txt(_sa_ia)}")
                    if _sb_ia.get("_ult_res"):
                        _copia_fut.append(f"IA ULT6 {r['AwayTeam']} Visitante (GF-GC): {_ult_res_txt(_sb_ia)}")
                    for _nom_x, _s_x, _cond_x in [(r['HomeTeam'], _sa_ia, "Local"), (r['AwayTeam'], _sb_ia, "Visitante")]:
                        _u_x = _s_x.get("_ult_res", [])[-6:]
                        if _u_x and len(_u_x[-1]) > 9 and sum(_x[6] + _x[7] for _x in _u_x) > 0:
                            _copia_fut.append(f"IA TP/CORN ult6 {_nom_x} {_cond_x}: TP F {sum(_x[6] for _x in _u_x) / len(_u_x):.1f} C {sum(_x[7] for _x in _u_x) / len(_u_x):.1f} | Córn F {sum(_x[8] for _x in _u_x) / len(_u_x):.1f} C {sum(_x[9] for _x in _u_x) / len(_u_x):.1f}")
                        _tot_x = _stats_fut.get(_alias.get(str(_nom_x).upper().strip(), str(_nom_x).upper().strip()), {}).get("_ult_res_total", [])
                        if _tot_x and len(_tot_x[-1]) > 10:
                            try:
                                _dias_x = (pd.to_datetime(r['Date']) - pd.to_datetime(_tot_x[-1][10])).days
                                _copia_fut.append(f"IA DESCANSO {_nom_x}: {_dias_x} días (último {_tot_x[-1][10]})")
                            except:
                                pass
                    _va_fut = _vent_fut.get(_alias.get(str(r['HomeTeam']).upper().strip(), str(r['HomeTeam']).upper().strip()), {})
                    _vb_fut = _vent_fut.get(_alias.get(str(r['AwayTeam']).upper().strip(), str(r['AwayTeam']).upper().strip()), {})
                    def _vp_fut(_d, _k):
                        try: return float(_d.get(_k, 0) or 0)
                        except: return 0.0
                    if _va_fut or _vb_fut:
                        for _nom_v, _d_v, _cond_v in [(r['HomeTeam'], _va_fut, "Local"), (r['AwayTeam'], _vb_fut, "Visitante")]:
                            if _d_v:
                                _copia_fut.append(f"IA VENTANAS HT {_nom_v} {_cond_v}: " + " | ".join([f"{_lab} gol {_vp_fut(_d_v, f'{_tag}_Totales_{_cond_v}_%'):.1f}% [ult4 {_d_v.get(f'{_tag}_Totales_{_cond_v}_Ult4', '-')}] marca {_vp_fut(_d_v, f'{_tag}_Favor_{_cond_v}_%'):.1f}% encaja {_vp_fut(_d_v, f'{_tag}_Contra_{_cond_v}_%'):.1f}%" for _tag, _lab in [("V0115", "01-15"), ("V1630", "16-30"), ("V3145", "31-45+")]]))
#
                    if _va_fut or _vb_fut:
                        for _nom_v, _d_v, _cond_v in [(r['HomeTeam'], _va_fut, "Local"), (r['AwayTeam'], _vb_fut, "Visitante")]:
                            if _d_v:
                                _copia_fut.append(f"IA VENTANAS 2P {_nom_v} {_cond_v}: " + " | ".join([f"{_lab} gol {_vp_fut(_d_v, f'{_tag}_Totales_{_cond_v}_%'):.1f}% [ult4 {_d_v.get(f'{_tag}_Totales_{_cond_v}_Ult4', '-')}] marca {_vp_fut(_d_v, f'{_tag}_Favor_{_cond_v}_%'):.1f}% encaja {_vp_fut(_d_v, f'{_tag}_Contra_{_cond_v}_%'):.1f}%" for _tag, _lab in [("V4660", "46-60"), ("V6175", "61-75"), ("V7690", "76-90+")]]))
#
                    for _nom_e, _cond_e in [(r['HomeTeam'], "Local"), (r['AwayTeam'], "Visitante")]:
                        _e_fut = _etq_fut.get(_alias.get(str(_nom_e).upper().strip(), str(_nom_e).upper().strip()), {})
                        _e_tot = str(_e_fut.get("Etiqueta_Total", "") or "").strip()
                        _e_cond = str(_e_fut.get("Etiqueta_" + _cond_e, "") or "").strip()
                        if _e_tot:
                            _copia_fut.append(f"IA ETIQUETA {_nom_e} Total: " + " | ".join(_e_tot.replace(chr(10), " | ").split(" | ")[:8]))
                        if _e_cond:
                            _copia_fut.append(f"IA ETIQUETA {_nom_e} {_cond_e}: " + " | ".join(_e_cond.replace(chr(10), " | ").split(" | ")[:8]))
                    _copia_fut.append(f"IA PRONOSTICO: esperados {_exp_h_gol:.2f} - {_exp_a_gol:.2f} (total {_lam_gol:.2f}) | Over 1,5 {_p_over_fut(_lam_gol, 1.5) * 100:.0f}% | Over 2,5 {_p_over_fut(_lam_gol, 2.5) * 100:.0f}% | Over 3,5 {_p_over_fut(_lam_gol, 3.5) * 100:.0f}%")
                    _copia_fut.append(f"IA PRONOSTICO: BTTS SI {(1 - _math_fut.exp(-_exp_h_gol)) * (1 - _math_fut.exp(-_exp_a_gol)) * 100:.0f}% | {r['HomeTeam']} marca {(1 - _math_fut.exp(-_exp_h_gol)) * 100:.0f}% | {r['AwayTeam']} marca {(1 - _math_fut.exp(-_exp_a_gol)) * 100:.0f}%")
                    _copia_fut.append(f"IA PRONOSTICO HT: esperados {_lam_ht:.2f} ({_exp_h_ht:.2f} - {_exp_a_ht:.2f}) | HT Over 0,5 {_p_over_fut(_lam_ht, 0.5) * 100:.0f}% | HT Over 1,5 {_p_over_fut(_lam_ht, 1.5) * 100:.0f}%")
                    _exp_h_2p = max(_exp_h_gol - _exp_h_ht, 0)
                    _exp_a_2p = max(_exp_a_gol - _exp_a_ht, 0)
                    _lam_2p = _exp_h_2p + _exp_a_2p
                    _copia_fut.append(f"IA PRONOSTICO 2ª PARTE: esperados {_lam_2p:.2f} ({_exp_h_2p:.2f} - {_exp_a_2p:.2f}) | Over 0,5 {_p_over_fut(_lam_2p, 0.5) * 100:.0f}% | Over 1,5 {_p_over_fut(_lam_2p, 1.5) * 100:.0f}% | {r['HomeTeam']} marca {(1 - _math_fut.exp(-_exp_h_2p)) * 100:.0f}% | {r['AwayTeam']} marca {(1 - _math_fut.exp(-_exp_a_2p)) * 100:.0f}%")
                    def _marc_fut(_lh, _la):
                        _lista = []
                        for _i in range(5):
                            for _j in range(5):
                                _p = _math_fut.exp(-_lh) * _lh ** _i / _math_fut.factorial(_i) * _math_fut.exp(-_la) * _la ** _j / _math_fut.factorial(_j)
                                _lista.append((_p, f"{_i}-{_j} {_p * 100:.0f}%"))
                        _lista.sort(reverse=True)
                        return " | ".join(_t for _, _t in _lista[:4])
                    _copia_fut.append(f"IA MARCADORES FT: {_marc_fut(_exp_h_gol, _exp_a_gol)}")
                    _copia_fut.append(f"IA MARCADORES HT: {_marc_fut(_exp_h_ht, _exp_a_ht)}")
                    def _pois_cruce(_lam, _k):
                        return _math_fut.exp(-_lam) * _lam ** _k / _math_fut.factorial(_k) if _lam > 0 else (1.0 if _k == 0 else 0.0)
                    _p1 = _px = _p2 = 0.0
                    for _i in range(8):
                        for _j in range(8):
                            _pp = _pois_cruce(_exp_h_gol, _i) * _pois_cruce(_exp_a_gol, _j)
                            if _i > _j:
                                _p1 += _pp
                            elif _i == _j:
                                _px += _pp
                            else:
                                _p2 += _pp
                    _htft = {}
                    for _ih in range(5):
                        for _jh in range(5):
                            _p_ht = _pois_cruce(_exp_h_ht, _ih) * _pois_cruce(_exp_a_ht, _jh)
                            _r_ht = "1" if _ih > _jh else "X" if _ih == _jh else "2"
                            for _i2 in range(6):
                                for _j2 in range(6):
                                    _p_ft = _p_ht * _pois_cruce(_exp_h_2p, _i2) * _pois_cruce(_exp_a_2p, _j2)
                                    _r_ft = "1" if _ih + _i2 > _jh + _j2 else "X" if _ih + _i2 == _jh + _j2 else "2"
                                    _htft[_r_ht + "/" + _r_ft] = _htft.get(_r_ht + "/" + _r_ft, 0.0) + _p_ft
                    _htft_top = " | ".join(f"{_k} {_v * 100:.0f}%" for _k, _v in sorted(_htft.items(), key=lambda x: -x[1])[:4])
                    _copia_fut.append(f"IA 1X2: {_p1 * 100:.0f}% - {_px * 100:.0f}% - {_p2 * 100:.0f}% | no pierde {r['HomeTeam']} {(_p1 + _px) * 100:.0f}% | no pierde {r['AwayTeam']} {(_px + _p2) * 100:.0f}%")
                    _copia_fut.append(f"IA MERCADOS EQUIPO: {r['HomeTeam']} Over1,5 {_p_over_fut(_exp_h_gol, 1.5) * 100:.0f}% | {r['AwayTeam']} Over1,5 {_p_over_fut(_exp_a_gol, 1.5) * 100:.0f}% | HT/FT {_htft_top}")
                    _sin_gol = _math_fut.exp(-_lam_gol) if _lam_gol > 0 else 1.0
                    _prim_h = (_exp_h_gol / _lam_gol) * (1 - _sin_gol) if _lam_gol > 0 else 0.0
                    _prim_a = (_exp_a_gol / _lam_gol) * (1 - _sin_gol) if _lam_gol > 0 else 0.0
                    _copia_fut.append(f"IA PRIMER GOL aprox: {r['HomeTeam']} {_prim_h * 100:.0f}% | {r['AwayTeam']} {_prim_a * 100:.0f}% | sin gol {_sin_gol * 100:.0f}%")
                    if _va_fut and _vb_fut:
                        _cruce_vent = []
                        _p_sin = 1.0
                        _antes = {}
                        for _tag, _lab, _min_antes in [("V0115", "01-15", 15), ("V1630", "16-30", 30), ("V3145", "31-45+", 45), ("V4660", "46-60", 60), ("V6175", "61-75", None), ("V7690", "76-90+", None)]:
                            _pl = min(max((_vp_fut(_va_fut, f"{_tag}_Favor_Local_%") + _vp_fut(_vb_fut, f"{_tag}_Contra_Visitante_%")) / 200, 0.0), 0.95)
                            _pv = min(max((_vp_fut(_vb_fut, f"{_tag}_Favor_Visitante_%") + _vp_fut(_va_fut, f"{_tag}_Contra_Local_%")) / 200, 0.0), 0.95)
                            _pg = 1 - (1 - _pl) * (1 - _pv)
                            _cruce_vent.append(f"{_lab} {_pg * 100:.0f}% ({r['HomeTeam']} {_pl * 100:.0f}% / {r['AwayTeam']} {_pv * 100:.0f}%)")
                            _p_sin *= (1 - _pg)
                            if _min_antes:
                                _antes[_min_antes] = (1 - _p_sin) * 100
                        _copia_fut.append("IA CRUCE VENTANA: " + " | ".join(_cruce_vent))
                        _copia_fut.append(f"IA GOL ANTES aprox: 15' {_antes.get(15, 0):.0f}% | 30' {_antes.get(30, 0):.0f}% | 45' {_antes.get(45, 0):.0f}% | 60' {_antes.get(60, 0):.0f}%")
                if _exp_t_corn > 0:
                    _copia_fut.append(f"IA CORNERS esperados: total {_exp_t_corn:.1f} ({r['HomeTeam']} {_exp_h_corn:.1f} - {r['AwayTeam']} {_exp_a_corn:.1f})")
                    _copia_fut.append("IA CORNERS total: " + " | ".join([f"Over {_l} {_p_over_fut(_exp_t_corn, _l) * 100:.0f}%" for _l in (8.5, 9.5, 10.5, 11.5)]))
                    _copia_fut.append(f"IA CORNERS {r['HomeTeam']}: " + " | ".join([f"Over {_l} {_p_over_fut(_exp_h_corn, _l) * 100:.0f}%" for _l in (3.5, 4.5, 5.5, 6.5)]))
                    _copia_fut.append(f"IA CORNERS {r['AwayTeam']}: " + " | ".join([f"Over {_l} {_p_over_fut(_exp_a_corn, _l) * 100:.0f}%" for _l in (3.5, 4.5, 5.5, 6.5)]))
                    def _riesgo_corn(_lista):
                        if not _lista or sum(_x[1] + _x[2] for _x in _lista) == 0:
                            return None
                        _af = sorted(_x[1] for _x in _lista)
                        _med = _af[len(_af) // 2] if len(_af) % 2 else (_af[len(_af) // 2 - 1] + _af[len(_af) // 2]) / 2
                        _tot6 = sum(1 for _x in _lista if _x[1] + _x[2] <= 6)
                        _eq3 = sum(1 for _x in _lista if _x[1] <= 3)
                        return f"total<=6 {_tot6}/{len(_lista)} | equipo<=3 {_eq3}/{len(_lista)} | mediana {_med:.0f} | min {min(_af)} max {max(_af)}"
                    _r_h = _riesgo_corn(_ch_corn.get("ult_l", []))
                    _r_a = _riesgo_corn(_ca_corn.get("ult_v", []))
                    if _r_h:
                        _copia_fut.append(f"IA CORN RIESGO {r['HomeTeam']} Local: {_r_h}")
                    if _r_a:
                        _copia_fut.append(f"IA CORN RIESGO {r['AwayTeam']} Visitante: {_r_a}")
                for _nom_x, _s_x, _cond_x, _corn_f_x, _corn_c_x, _pos_rival_x in [(r['HomeTeam'], _sa_ia, "Local", _ch_corn["lf"], _ch_corn["lc"], _ca[0] if _ca else 0), (r['AwayTeam'], _sb_ia, "Visitante", _ca_corn["vf"], _ca_corn["vc"], _ch[0] if _ch else 0)]:
                    _n_x = _s_x.get("_n", 0)
                    if not _n_x:
                        continue
                    def _pc_x(_v):
                        return f"{_v / _n_x * 100:.0f}%"
                    _copia_fut.append(f"IA PATRON {_nom_x} {_cond_x}: G{_s_x.get('_g', 0)} E{_s_x.get('_e', 0)} P{_s_x.get('_p', 0)}/{_n_x} | BTTS {_s_x['BTTS SI'][2]:.0f}% | Over2,5 {_s_x['Over 2,5'][2]:.0f}% | Over3,5 {_s_x['Over 3,5'][2]:.0f}% | HT0,5 {_s_x['HT 0,5'][2]:.0f}% | marca2+ {_pc_x(_s_x.get('_marca2', 0))} | encaja2+ {_pc_x(_s_x.get('_encaja2', 0))} | porteria0 {_pc_x(_s_x.get('_port0', 0))} | sin marcar {_pc_x(_s_x.get('_sinmarcar', 0))} | marca2a {_pc_x(_s_x.get('_marca2p', 0))}")
                    _tp_f_x = _s_x.get("_tp_f", 0) / _n_x
                    _tp_c_x = _s_x.get("_tp_c", 0) / _n_x
                    _tt_f_x = _s_x.get("_tt_f", 0) / _n_x
                    _tt_c_x = _s_x.get("_tt_c", 0) / _n_x
                    _conv_x = f"{(_s_x.get('_gf', 0) / _n_x) / _tp_f_x * 100:.0f}%" if _tp_f_x else "-"
                    _leconv_x = f"{(_s_x.get('_gc', 0) / _n_x) / _tp_c_x * 100:.0f}%" if _tp_c_x else "-"
                    _copia_fut.append(f"IA TIROS {_nom_x} {_cond_x}: puerta F {_tp_f_x:.1f} C {_tp_c_x:.1f} | totales F {_tt_f_x:.1f} C {_tt_c_x:.1f} | convierte {_conv_x} | le convierten {_leconv_x}")
                    def _esp_x(_v, _min):
                        return f"{_v * _min / 90:.1f}"
                    _tramos_x = []
                    for _min_x in (30, 45, 60, 75):
                        _tramos_x.append(f"al{_min_x} TP F{_esp_x(_tp_f_x, _min_x)} C{_esp_x(_tp_c_x, _min_x)} TT F{_esp_x(_tt_f_x, _min_x)} C{_esp_x(_tt_c_x, _min_x)} corn F{_esp_x(_corn_f_x, _min_x)} C{_esp_x(_corn_c_x, _min_x)} tot{_esp_x(_corn_f_x + _corn_c_x, _min_x)}")
                    _copia_fut.append(f"IA LIVE BASE {_nom_x} {_cond_x}: esperado " + " | ".join(_tramos_x))
#
                    def _top_marc_x(_d):
                        return ", ".join(f"{_k} {_v}/{_n_x}" for _k, _v in sorted(_d.items(), key=lambda x: -x[1])[:4])
                    if _s_x.get("_marc_ft"):
                        _copia_fut.append(f"IA MARCADORES REALES {_nom_x} {_cond_x} (GF-GC): HT {_top_marc_x(_s_x.get('_marc_ht', {}))} | FT {_top_marc_x(_s_x['_marc_ft'])}")
                    _f5_x = _stats_fut.get(_alias.get(str(_nom_x).upper().strip(), str(_nom_x).upper().strip()), {}).get("_ult_res_total", [])[-5:]
                    if _f5_x:
                        _dist_x = _s_x.get("_ult_res", [])
                        def _d_x(_idx):
                            return f"0:{sum(1 for _x in _dist_x if _x[_idx] == 0)} 1:{sum(1 for _x in _dist_x if _x[_idx] == 1)} 2:{sum(1 for _x in _dist_x if _x[_idx] == 2)} 3+:{sum(1 for _x in _dist_x if _x[_idx] >= 3)}"
                        _copia_fut.append(f"IA FORMA5 {_nom_x}: G{sum(1 for _x in _f5_x if _x[1] > _x[2])} E{sum(1 for _x in _f5_x if _x[1] == _x[2])} P{sum(1 for _x in _f5_x if _x[1] < _x[2])} GF{sum(_x[1] for _x in _f5_x)} GC{sum(_x[2] for _x in _f5_x)} | BTTS {sum(1 for _x in _f5_x if _x[1] > 0 and _x[2] > 0)}/{len(_f5_x)} Over2,5 {sum(1 for _x in _f5_x if _x[1] + _x[2] > 2)}/{len(_f5_x)} | GF {_cond_x} {_d_x(1)} | GC {_cond_x} {_d_x(2)}")
                        _rach_x = _stats_fut.get(_alias.get(str(_nom_x).upper().strip(), str(_nom_x).upper().strip()), {}).get("_ult_res_total", [])
                        def _r_x(_fn):
                            _n = 0
                            for _x in reversed(_rach_x):
                                if _fn(_x):
                                    _n += 1
                                else:
                                    break
                            return _n
                        _u5c_x = _dist_x[-5:]
                        def _tg_x(_lst):
                            return f"0-1:{sum(1 for _x in _lst if _x[1] + _x[2] <= 1)} 2:{sum(1 for _x in _lst if _x[1] + _x[2] == 2)} 3:{sum(1 for _x in _lst if _x[1] + _x[2] == 3)} 4+:{sum(1 for _x in _lst if _x[1] + _x[2] >= 4)}"
                        _copia_fut.append(f"IA TOTALES {_nom_x}: {_cond_x} {_tg_x(_dist_x)} | ult5 total {_tg_x(_rach_x[-5:])}")
                        def _mg_x(_lst):
                            return f"gana2+ {sum(1 for _x in _lst if _x[1] - _x[2] >= 2)} gana1 {sum(1 for _x in _lst if _x[1] - _x[2] == 1)} empate {sum(1 for _x in _lst if _x[1] == _x[2])} pierde1 {sum(1 for _x in _lst if _x[2] - _x[1] == 1)} pierde2+ {sum(1 for _x in _lst if _x[2] - _x[1] >= 2)}"
                        _copia_fut.append(f"IA MARGEN {_nom_x}: {_cond_x} {_mg_x(_dist_x)} | ult5 total {_mg_x(_rach_x[-5:])}")
                        def _htft_x(_lst):
                            def _sub_htft(_fn):
                                _s_htft = [_x for _x in _lst if _fn(_x)]
                                return f"{len(_s_htft)}->G{sum(1 for _x in _s_htft if _x[1] > _x[2])} E{sum(1 for _x in _s_htft if _x[1] == _x[2])} P{sum(1 for _x in _s_htft if _x[1] < _x[2])}"
                            return f"ganandoHT {_sub_htft(lambda _x: _x[3] > _x[4])} | empatandoHT {_sub_htft(lambda _x: _x[3] == _x[4])} | perdiendoHT {_sub_htft(lambda _x: _x[3] < _x[4])}"
                        _copia_fut.append(f"IA HT/FT {_nom_x} {_cond_x}: {_htft_x(_dist_x)} | ult10 total {_htft_x(_rach_x[-10:])}")
                        _copia_fut.append(f"IA RACHA {_nom_x}: marcando {_r_x(lambda _x: _x[1] > 0)} | sin marcar {_r_x(lambda _x: _x[1] == 0)} | encajando {_r_x(lambda _x: _x[2] > 0)} | porteria0 {_r_x(lambda _x: _x[2] == 0)} | invicto {_r_x(lambda _x: _x[1] >= _x[2])} | sin ganar {_r_x(lambda _x: _x[1] <= _x[2])} | ULT5 {_cond_x} G{sum(1 for _x in _u5c_x if _x[1] > _x[2])} E{sum(1 for _x in _u5c_x if _x[1] == _x[2])} P{sum(1 for _x in _u5c_x if _x[1] < _x[2])} GF{sum(_x[1] for _x in _u5c_x)} GC{sum(_x[2] for _x in _u5c_x)} BTTS {sum(1 for _x in _u5c_x if _x[1] > 0 and _x[2] > 0)}/{len(_u5c_x)} Over2,5 {sum(1 for _x in _u5c_x if _x[1] + _x[2] > 2)}/{len(_u5c_x)}")
                    _eq_niv = _alias.get(str(_nom_x).upper().strip(), str(_nom_x).upper().strip())
                    _n_eq_niv = _equipos_liga_fut.get(_liga, 24) or 24
                    _cat_niv = "ARRIBA" if _pos_rival_x and _pos_rival_x <= (_n_eq_niv + 2) // 3 else "MEDIA" if _pos_rival_x and _pos_rival_x <= (2 * _n_eq_niv + 2) // 3 else "ABAJO"
                    _niv_salio = False
                    for _vs_niv in ([_cat_niv, "MEDIA+ABAJO"] if _cat_niv != "ARRIBA" else [_cat_niv]):
                        _txt_niv = _nivel_fut.get((_eq_niv, _cond_x, _vs_niv), "")
                        if _txt_niv:
                            _copia_fut.append(f"IA NIVEL RIVAL {_nom_x} {_cond_x}: {_txt_niv}")
                            _niv_salio = True
                        else:
                            _copia_fut.append(f"IA NIVEL RIVAL {_nom_x} {_cond_x}: sin fila vs {_vs_niv}")
                    if _cat_niv == "ARRIBA":
                        _txt_niv = _nivel_fut.get((_eq_niv, "Total", "ARRIBA"), "")
                        if _txt_niv:
                            _copia_fut.append(f"IA NIVEL RIVAL {_nom_x} Total: {_txt_niv}")
                            _niv_salio = True
                    if not _nivel_fut:
                        _copia_fut.append(f"IA NIVEL RIVAL {_nom_x} {_cond_x}: SIN DATOS, archivo no cargado")
                    _gol_x = _goleadores_fut.get(_alias.get(str(_nom_x).upper().strip(), str(_nom_x).upper().strip()), "")
                    if _gol_x:
                        _copia_fut.append(f"IA GOLEADOR {_nom_x}: {_gol_x}")
                    _eq_est = _alias.get(str(_nom_x).upper().strip(), str(_nom_x).upper().strip())
                    _est_lineas = [_estado_fut[(_eq_est, _cond_x, _m_est, _c_est)] for _m_est, _c_est in [("0-0", 30), ("0-0", 45), ("1-0", 45), ("0-1", 45), ("1-0", 60), ("0-1", 60), ("1-1", 60), ("1-1", 75), ("2-0", 60), ("0-2", 60)] if (_eq_est, _cond_x, _m_est, _c_est) in _estado_fut]
                    if _est_lineas:
                        _copia_fut.append(f"IA ESTADO {_nom_x} {_cond_x} (GF-GC suyo): " + " || ".join(_est_lineas))
                    elif not _estado_fut:
                        _copia_fut.append(f"IA ESTADO {_nom_x} {_cond_x}: SIN DATOS, archivo no cargado")
                    _alm_x = dict(_alarma_fut.get((_eq_est, _cond_x), {}))
                    _ht_g = sum(_v for _k, _v in _s_x.get("_marc_ht", {}).items() if int(_k.split("-")[0]) > int(_k.split("-")[1]))
                    _ht_e = sum(_v for _k, _v in _s_x.get("_marc_ht", {}).items() if int(_k.split("-")[0]) == int(_k.split("-")[1]))
                    _ht_p = sum(_v for _k, _v in _s_x.get("_marc_ht", {}).items() if int(_k.split("-")[0]) < int(_k.split("-")[1]))
                    if _ht_g + _ht_e + _ht_p:
                        _alm_x[45] = (_ht_g, _ht_e, _ht_p, _ht_g + _ht_e + _ht_p)
                    _alm_partes = []
                    for _corte_x in (15, 30, 45, 60, 75):
                        if _corte_x in _alm_x:
                            _ga, _ea, _pa, _ta = _alm_x[_corte_x]
                            _alm_partes.append(f"al{_corte_x} G{_ga} E{_ea} P{_pa}/{_ta}")
                    _dist_alm = _s_x.get("_ult_res", [])
                    _encaja2a_x = sum(1 for _x in _dist_alm if _x[2] - _x[4] > 0)
                    _exacto_ht_x = ", ".join(f"{_k} {_v}" for _k, _v in sorted(_s_x.get("_marc_ht", {}).items(), key=lambda x: -x[1]))
                    _exacto_ft_x = ", ".join(f"{_k} {_v}" for _k, _v in sorted(_s_x.get("_marc_ft", {}).items(), key=lambda x: -x[1]))
                    _copia_fut.append(f"IA ALARMA BASE {_nom_x} {_cond_x} ({_n_x} pj): " + (" | ".join(_alm_partes) if _alm_partes else "sin cortes en archivo estado") + f" | FT G{_s_x.get('_g', 0)} E{_s_x.get('_e', 0)} P{_s_x.get('_p', 0)}/{_n_x} | sin marcar {_s_x.get('_sinmarcar', 0)} | marca2a {_s_x.get('_marca2p', 0)} | encaja2a {_encaja2a_x} | exacto HT (GF-GC) {_exacto_ht_x} | exacto FT {_exacto_ft_x}")
                _copia_fut.append("")
                _eq_a = _stats_fut.get(_alias.get(str(r['HomeTeam']).upper().strip(), str(r['HomeTeam']).upper().strip()), {})
                _eq_b = _stats_fut.get(_alias.get(str(r['AwayTeam']).upper().strip(), str(r['AwayTeam']).upper().strip()), {})
                _mural = []
                if "_gf" in _sa_ia and "_gf" in _sb_ia:
                    _mural += ["📐 PRONOSTICO GF/GC:",
                        f"&nbsp;&nbsp;Esperados {_exp_h_gol:.2f} - {_exp_a_gol:.2f} (total {_lam_gol:.2f})",
                        f"&nbsp;&nbsp;Over 1,5 {_p_over_fut(_lam_gol, 1.5) * 100:.0f}% | Over 2,5 {_p_over_fut(_lam_gol, 2.5) * 100:.0f}%",
                        f"&nbsp;&nbsp;BTTS SI {(1 - _math_fut.exp(-_exp_h_gol)) * (1 - _math_fut.exp(-_exp_a_gol)) * 100:.0f}%",
                        f"&nbsp;&nbsp;{r['HomeTeam']} marca {(1 - _math_fut.exp(-_exp_h_gol)) * 100:.0f}%",
                        f"&nbsp;&nbsp;{r['AwayTeam']} encaja {(1 - _math_fut.exp(-_exp_h_gol)) * 100:.0f}%",
                        f"&nbsp;&nbsp;{r['AwayTeam']} marca {(1 - _math_fut.exp(-_exp_a_gol)) * 100:.0f}%",
                        f"&nbsp;&nbsp;{r['HomeTeam']} encaja {(1 - _math_fut.exp(-_exp_a_gol)) * 100:.0f}%",
                        f"&nbsp;&nbsp;HT Over 0,5 {_p_over_fut(_lam_ht, 0.5) * 100:.0f}% | HT Over 1,5 {_p_over_fut(_lam_ht, 1.5) * 100:.0f}%",
                        f"&nbsp;&nbsp;Esperados HT {_lam_ht:.2f}"]
                if _ch_corn['tf'] + _ch_corn['tc'] > 0 and _ca_corn['tf'] + _ca_corn['tc'] > 0:
                    _mural.append(
                        "<table style='width:100%;border-collapse:collapse'><tr>"
                        f"<td style='width:50%;vertical-align:top;padding:0 8px 0 0'>{'<br>'.join(_lineas[:6])}</td>"
                        f"<td style='width:50%;vertical-align:top;padding:0 0 0 8px;border-left:1px solid #9db89a'>{'<br>'.join(_lineas[6:12])}</td>"
                        "</tr></table>")
                _chk_fut = {
                    "BTTS SI": lambda x: x[1] > 0 and x[2] > 0, "HT 0,5": lambda x: x[3] + x[4] > 0,
                    "Over 1,5": lambda x: x[1] + x[2] > 1, "Over 2,5": lambda x: x[1] + x[2] > 2,
                    "Over 2,5 + BTTS SI": lambda x: x[1] + x[2] > 2 and x[1] > 0 and x[2] > 0,
                    "HT 0,5 + Over 2,5": lambda x: x[3] + x[4] > 0 and x[1] + x[2] > 2,
                    "Over 3,5": lambda x: x[1] + x[2] > 3,
                    "Goles 2ª parte 2+": lambda x: (x[1] - x[3]) + (x[2] - x[4]) >= 2,
                    "BTTS NO": lambda x: not (x[1] > 0 and x[2] > 0), "HT Under 0,5": lambda x: x[3] + x[4] == 0,
                    "Under 1,5": lambda x: x[1] + x[2] < 2, "Under 2,5": lambda x: x[1] + x[2] < 3,
                    "Under 3,5": lambda x: x[1] + x[2] < 4,
                    "Under 1,5 2ª parte": lambda x: (x[1] - x[3]) + (x[2] - x[4]) < 2}
                def _ult_mural(_lista, _k):
                    _out = []
                    for _x in reversed(_lista[-6:]):
                        _ok = "<span style='color:#00a651;font-weight:900'>✓</span>" if _chk_fut[_k](_x) else "<span style='color:#e53935;font-weight:900'>✗</span>"
                        _sc = f"{_x[3]}-{_x[4]}" if _k in ("HT 0,5", "HT Under 0,5") else f"{_x[1]}-{_x[2]}"
                        _fl = "➜1,5" if _k == "HT 0,5" and _x[3] + _x[4] >= 2 else ""
                        _out.append(f"&nbsp;&nbsp;&nbsp;&nbsp;J{_x[0]}:{_sc}vs{_x[5]}º{_ok}{_fl}" if _x[5] else f"&nbsp;&nbsp;&nbsp;&nbsp;J{_x[0]}:{_sc}{_ok}{_fl}")
                    return _out
                for _k, _pa, _pb, _ua, _ub in _coins:
                    _base = {"BTTS SI": 55, "HT 0,5": 72, "Over 1,5": 78, "Over 2,5": 56, "Over 2,5 + BTTS SI": 38, "HT 0,5 + Over 2,5": 42, "Over 3,5": 35, "Goles 2ª parte 2+": 45, "BTTS NO": 45, "HT Under 0,5": 28, "Under 1,5": 22, "Under 2,5": 44, "Under 3,5": 65, "Under 1,5 2ª parte": 55}.get(_k, 50)
                    _g = round(((_pa + _base) / 2 + (_pb + _base) / 2) / 2, 1)
                    _mural.append(f"🔥 {_k}:")
                    _cols_m = []
                    for _nom_m, _eq_m, _cond_m, _p_m, _u_m, _es_b in [(r['HomeTeam'], _eq_a, "L", _pa, _ua, False), (r['AwayTeam'], _eq_b, "V", _pb, _ub, True)]:
                        _lab_m = "Local" if _cond_m == "L" else "Visitante"
                        _col_m = [f"{_nom_m} {_lab_m}:"]
                        _col_m.append(f"{_sub_fut(_p_m, _u_m)}" + (f" => <span style='color:#9c27b0;font-weight:900'>{_g:.1f}%</span>" if _es_b else ""))
                        if _k == "HT 0,5":
                            _den = sum(_eq_m.get(_cond_m, {}).get("_u_" + _k, []))
                            _num = sum(_eq_m.get(_cond_m, {}).get("_u_ht15", []))
                            if _den:
                                _col_m.append(f"&nbsp;➜HT1,5 {_num}/{_den} ({_num / _den * 100:.1f}% de los 0,5)")
                        _col_m.append("Total:")
                        _col_m += _ult_mural(_eq_m.get("_ult_res_total", []), _k)
                        _col_m.append(f"{_lab_m}:")
                        _col_m += _ult_mural(_eq_m.get(_cond_m, {}).get("_ult_res", []), _k)
                        _cols_m.append(_col_m)
                    _mural.append(
                        "<table style='width:100%;border-collapse:collapse'><tr>"
                        f"<td style='width:50%;vertical-align:top;padding:0 8px 0 0'>{'<br>'.join(_cols_m[0])}</td>"
                        f"<td style='width:50%;vertical-align:top;padding:0 0 0 8px;border-left:1px solid #9db89a'>{'<br>'.join(_cols_m[1])}</td>"
                        "</tr></table>")
                    if False:
                        _va_m = _vent_fut.get(_alias.get(str(r['HomeTeam']).upper().strip(), str(r['HomeTeam']).upper().strip()), {})
                        _vb_m = _vent_fut.get(_alias.get(str(r['AwayTeam']).upper().strip(), str(r['AwayTeam']).upper().strip()), {})
                        if _va_m or _vb_m:
                            def _vp_m(_d, _kk):
                                try: return float(_d.get(_kk, 0) or 0)
                                except: return 0.0
                            _mural.append("⏱ VENTANAS 1ª PARTE:")
                            for _nom_m, _d_m, _cond_m in [(r['HomeTeam'], _va_m, "Local"), (r['AwayTeam'], _vb_m, "Visitante")]:
                                if _d_m:
                                    _mural.append(f"{_nom_m} {_cond_m}")
                                    for _tag, _lab in [("V0115", "01-15"), ("V1630", "16-30"), ("V3145", "31-45+")]:
                                        _mural.append(f"&nbsp;&nbsp;{_lab}: gol {_vp_m(_d_m, f'{_tag}_Totales_{_cond_m}_%'):.1f}% [ult4 {_d_m.get(f'{_tag}_Totales_{_cond_m}_Ult4', '-')}] | marca {_vp_m(_d_m, f'{_tag}_Favor_{_cond_m}_%'):.1f}% | encaja {_vp_m(_d_m, f'{_tag}_Contra_{_cond_m}_%'):.1f}%")
                            if _va_m and _vb_m:
                                _mural.append("Cruce: " + " | ".join([f"{_lab} {(_vp_m(_va_m, f'{_tag}_Totales_Local_%') + _vp_m(_vb_m, f'{_tag}_Totales_Visitante_%')) / 2:.1f}%" for _tag, _lab in [("V0115", "01-15"), ("V1630", "16-30"), ("V3145", "31-45+")]]))
                            _eqs_liga = [_n for _n, _v in _stats_fut.items() if isinstance(_v, dict) and _v.get("liga") == _liga and _vent_fut.get(_n)]
                            if _eqs_liga:
                                _fr = []
                                for _tag, _lab in [("V0115", "01-15"), ("V1630", "16-30"), ("V3145", "31-45+"), ("V4660", "46-60"), ("V6175", "61-75"), ("V7690", "76-90+")]:
                                    _vs = [_vp_m(_vent_fut[_n], f"{_tag}_Totales_Total_%") for _n in _eqs_liga]
                                    _fr.append(f"{_lab} {sum(_vs) / len(_vs):.1f}%")
                                _mural.append(f"Liga {_liga} gol en franja: " + " | ".join(_fr))
                    _mural.append("")
                st.markdown(
                    "<div style='font-family:monospace;font-size:11px;background:#e3efe0;color:#1a2b1a;"
                    "border:1px solid #9db89a;border-radius:8px;padding:8px;margin:6px 0;line-height:1.7'>"
                    f"<b>{str(r['Date'])[:10]} {r.get('Hora','')} | {r.get('jornada','')} | {_fuerza:.1f}%</b><br>"
                    f"- {_n_coin} coincidencias<br>"
                    f"<b>{_h_txt}</b><br>"
                    f"<b>{_a_txt}</b><br>"
                    + "<br>".join(_mural) + "</div>", unsafe_allow_html=True)
        import html as _html_fut
        import streamlit.components.v1 as _comp_fut
        _txt_fut = _html_fut.escape("\n".join(_copia_fut))
        def _pintar_boton_copiar_fut(_suf):
            _comp_fut.html(f"""
            <textarea id="txt_fut_cruce_{_suf}" style="position:absolute;left:-9999px;top:-9999px;">{_txt_fut}</textarea>
            <button onclick="navigator.clipboard.writeText(document.getElementById('txt_fut_cruce_{_suf}').value).then(()=>{{let b=document.getElementById('btn_fut_cruce_{_suf}'); b.innerText='✓ COPIADO'; b.style.background='#0f8105'; setTimeout(()=>{{b.innerText=' COPIAR COINCIDENCIAS FUTUROS'; b.style.background='#0A2342'}},1200)}})"
            id="btn_fut_cruce_{_suf}"
            style="width:100%;background:#0A2342;color:white;border:none;border-radius:6px;padding:12px;font-weight:900;cursor:pointer;">
             COPIAR COINCIDENCIAS FUTUROS ({len(_salida)} partidos)
            </button>
            """, height=55, scrolling=False)
        with _slot_copiar_arriba_fut:
            _pintar_boton_copiar_fut("arriba")
        _pintar_boton_copiar_fut("abajo")
# ================= FIN FUTUROS CRUCE =================
################## ##################################################### #####################################################
          ##################################################### ##################################################### ##################################################### #####################################################
          ##################################################### ##################################################### ##################################################### #####################################################
          ##################################################### ##################################################### ##################################################### #####################################################
          ##################################################### ##################################################### ##################################################### #####################################################
          ##################################################### ##################################################### ##################################################### #####################################################
##################################################### ##################################################### ##################################################### #####################################################
##################################################### ############


########################################## ##################################################### ##################################################### #####################################################
          ##################################################### ##################################################### ##################################################### #####################################################
          ##################################################### ##################################################### ##################################################### #####################################################
          ##################################################### ##################################################### ##################################################### #####################################################
          ##################################################### ##################################################### ##################################################### #####################################################
          ##################################################### ##################################################### ##################################################### #####################################################
##################################################### ##################################################### ##################################################### #####################################################
####################################


# ============================================================
# BLOQUE GOLES FINALES 80-90 / 85-90 - ROMPE MARCADOR
# Entrada: 4 CSV al lado de la app
#   Goles-Tardios-80_90-ROMPE-MARCADOR.csv
#   Goles-Tardios-85_90-ROMPE-MARCADOR.csv
#   Goles-Tardios-LIGA-80_90-ROMPE-MARCADOR.csv
#   Goles-Tardios-LIGA-85_90-ROMPE-MARCADOR.csv
# Uso en vivo:
#   2-2 en 82' -> tramo 80-90, fila EMPATANDO
#   2-2 en 87' -> tramo 85-90, fila EMPATANDO
# ====# ============================================================
# BLOQUE GOLES FINALES 80-90 / 85-90 - ROMPE MARCADOR - PARQUET UNICO
# Entrada: 1 solo archivo al lado de la app
#   Goles-Tardios-ROMPE-MARCADOR.parquet
# Lo genera el script 15-... : 1º actualiza 4 CSV, 2º genera este parquet
# Uso en vivo:
#   2-2 en 82' -> tramo 80-90, fila EMPATANDO
#  # ============================================================
# BLOQUE GOLES FINALES 80-90 / 85-90 - ROMPE MARCADOR - PARQUET UNICO
# Entrada: 1 solo archivo en el repo
#   Goles-Tardios-ROMPE-MARCADOR.parquet
# Lo genera el script 15-... : 1º actualiza 4 CSV, 2º genera este parquet
# Uso en vivo:
#   2-2 en 82' -> tramo 80-90, fila EMPATANDO
#   2-2 en 87' -> tramo 85-90, fila EMPATANDO
#
