"""
actualizar_estadisticas.py
==========================
Regenera Estadisticas-Por-Equipo.csv desde el CSV maestro (base_partidos.csv).

Uso cada jornada:
    1. Sustituye base_partidos.csv por el nuevo maestro (mismo nombre, misma carpeta).
    2. Ejecuta:
           python actualizar_estadisticas.py
       O con rutas propias:
           python actualizar_estadisticas.py --entrada base_partidos.csv --salida Estadisticas-Por-Equipo.csv

Criterios:
    - BTTS SI:  FTHG > 0 y FTAG > 0
    - BTTS SI G/E/P: de los partidos con BTTS SI, cuantos Gana/Empata/Pierde (Total, Local, Visitante).
    - HT 0,5:   HTHG + HTAG > 0,5  (al menos 1 gol en 1a parte)
    - Over 1,5: FTHG + FTAG > 1,5  (2 o mas goles al final)
    - Over 2,5: FTHG + FTAG > 2,5  (3 o mas goles al final)
    - HT 0,5 + Over 2,5: HTHG + HTAG > 0,5 y FTHG + FTAG > 2,5
    - Over 3,5: FTHG + FTAG > 3,5  (4 o mas goles al final)
    - Over 1,5 2P: goles 2a parte > 1,5  (2 o mas goles del 46' al final, Total - HT)
    - Local / Visitante: desde la perspectiva del equipo (gana/empata/pierde).
    - 0-0: FTHG == 0 y FTAG == 0, con su jornada y condicion (L = Local, V = Visitante).
    - Liga: la mas frecuente de ese equipo en el maestro.
No toca ningun otro archivo. Solo lee la entrada y reescribe la salida.
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def cargar_base(ruta_entrada: Path) -> pd.DataFrame:
    df = pd.read_csv(ruta_entrada, on_bad_lines="skip", low_memory=False)
    for col in ["HomeTeam", "AwayTeam", "League"]:
        if col not in df.columns:
            sys.exit(f"ERROR: falta la columna '{col}' en {ruta_entrada}")
    for col in ["FTHG", "FTAG", "HTHG", "HTAG"]:
        if col not in df.columns:
            sys.exit(f"ERROR: falta la columna '{col}' en {ruta_entrada}")
        df[col] = pd.to_numeric(df[col], errors="coerce")
    # Sin resultado final no se puede contar: se descartan, se avisa.
    antes = len(df)
    df = df.dropna(subset=["FTHG", "FTAG"]).copy()
    if len(df) < antes:
        print(f"AVISO: {antes - len(df)} filas sin FTHG/FTAG descartadas.")
    df["HTHG"] = df["HTHG"].fillna(0)
    df["HTAG"] = df["HTAG"].fillna(0)
    if "jornada_num" in df.columns:
        df["Jornada"] = df["jornada_num"].astype(str).str.extract(r"(\d+)").astype(float).fillna(0).astype(int)
    elif "Jornada" in df.columns:
        df["Jornada"] = pd.to_numeric(df["Jornada"], errors="coerce").fillna(0).astype(int)
    else:
        df["Jornada"] = 0
    df["Date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce") if "Date" in df.columns else pd.NaT
    return df


def generar_estadisticas(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["TotalGoles"] = df["FTHG"] + df["FTAG"]
    df["GolesHT"] = df["HTHG"] + df["HTAG"]
    df["BTTS"] = ((df["FTHG"] > 0) & (df["FTAG"] > 0)).astype(int)
    df["HT_Over05"] = (df["GolesHT"] > 0.5).astype(int)
    df["Over15"] = (df["TotalGoles"] > 1.5).astype(int)
    df["Over25"] = (df["TotalGoles"] > 2.5).astype(int)
    df["Over25_BTTS"] = ((df["Over25"] == 1) & (df["BTTS"] == 1)).astype(int)
    df["HT05_Over25"] = ((df["HT_Over05"] == 1) & (df["Over25"] == 1)).astype(int)
    df["Over35"] = (df["TotalGoles"] > 3.5).astype(int)
    df["Goles2P"] = df["TotalGoles"] - df["GolesHT"]
    df["Over15_2P"] = (df["Goles2P"] > 1.5).astype(int)
    df["HT05_Over25"] = ((df["GolesHT"] > 0.5) & (df["TotalGoles"] > 2.5)).astype(int)
    df["HT00"] = (df["GolesHT"] == 0).astype(int)
    df["HT00_Over15_2P"] = ((df["GolesHT"] == 0) & (df["Goles2P"] > 1.5)).astype(int)
    df["CeroCero"] = ((df["FTHG"] == 0) & (df["FTAG"] == 0)).astype(int)
    df["BTTS_NO"] = (1 - df["BTTS"]).astype(int)
    df["HT_Under05"] = (df["GolesHT"] < 0.5).astype(int)
    df["Under15"] = (df["TotalGoles"] < 1.5).astype(int)
    df["Under25"] = (df["TotalGoles"] < 2.5).astype(int)
    df["Under35"] = (df["TotalGoles"] < 3.5).astype(int)
    df["Under15_2P"] = (df["Goles2P"] < 1.5).astype(int)

    home = pd.DataFrame({
        "Equipo": df["HomeTeam"].astype(str).str.strip(),
        "Date": df["Date"],
        "Liga": df["League"].astype(str).str.strip(),
        "Condicion": "Local",
        "Jornada": df["Jornada"],
        "CeroCero": df["CeroCero"],
        "BTTS": df["BTTS"],
        "HT_Over05": df["HT_Over05"],
        "Over15": df["Over15"],
        "Over25": df["Over25"],
        "Over25_BTTS": df["Over25_BTTS"],
        "HT05_Over25": df["HT05_Over25"],
        "Over35": df["Over35"],
        "Over15_2P": df["Over15_2P"],
        "BTTS_NO": df["BTTS_NO"], "HT_Under05": df["HT_Under05"],
        "Under15": df["Under15"], "Under25": df["Under25"],
        "Under35": df["Under35"], "Under15_2P": df["Under15_2P"],
        "HT05_Over25": df["HT05_Over25"],
        "HT00": df["HT00"],
        "HT00_Over15_2P": df["HT00_Over15_2P"],
        "Resultado": np.where(df["FTHG"] > df["FTAG"], "Gana",
                       np.where(df["FTHG"] == df["FTAG"], "Empata", "Pierde")),
    })
    away = pd.DataFrame({
        "Equipo": df["AwayTeam"].astype(str).str.strip(),
        "Date": df["Date"],
        "Liga": df["League"].astype(str).str.strip(),
        "Condicion": "Visitante",
        "Jornada": df["Jornada"],
        "CeroCero": df["CeroCero"],
        "BTTS": df["BTTS"],
        "HT_Over05": df["HT_Over05"],
        "Over15": df["Over15"],
        "Over25": df["Over25"],
        "Over25_BTTS": df["Over25_BTTS"],
        "HT05_Over25": df["HT05_Over25"],
        "Over35": df["Over35"],
        "Over15_2P": df["Over15_2P"],
        "BTTS_NO": df["BTTS_NO"], "HT_Under05": df["HT_Under05"],
        "Under15": df["Under15"], "Under25": df["Under25"],
        "Under35": df["Under35"], "Under15_2P": df["Under15_2P"],
        "HT00": df["HT00"],
        "HT00_Over15_2P": df["HT00_Over15_2P"],
        "Resultado": np.where(df["FTAG"] > df["FTHG"], "Gana",
                       np.where(df["FTAG"] == df["FTHG"], "Empata", "Pierde")),
    })
    long = pd.concat([home, away], ignore_index=True)

    def pack(sub: pd.DataFrame, ult_n: int = 5) -> dict:
        n = len(sub)
        b = int(sub["BTTS"].sum()) if n else 0
        h = int(sub["HT_Over05"].sum()) if n else 0
        o = int(sub["Over25"].sum()) if n else 0
        o25_btts = int(sub["Over25_BTTS"].sum()) if n else 0
        h05_o25 = int(sub["HT05_Over25"].sum()) if n else 0
        o15 = int(sub["Over15"].sum()) if n else 0
        o35 = int(sub["Over35"].sum()) if n else 0
        o15_2p = int(sub["Over15_2P"].sum()) if n else 0
        btts_no = int(sub["BTTS_NO"].sum()) if n else 0
        ht_u = int(sub["HT_Under05"].sum()) if n else 0
        u15 = int(sub["Under15"].sum()) if n else 0
        u25 = int(sub["Under25"].sum()) if n else 0
        u35 = int(sub["Under35"].sum()) if n else 0
        u15_2p = int(sub["Under15_2P"].sum()) if n else 0
        ht05_o25 = int(sub["HT05_Over25"].sum()) if n else 0
        ht00_n = int(sub["HT00"].sum()) if n else 0
        ht00_o15 = int(sub["HT00_Over15_2P"].sum()) if n else 0
        _ult = {}
        for _k, _c in [("btts", "BTTS"), ("ht", "HT_Over05"), ("o15", "Over15"), ("o25", "Over25"), ("o25_btts", "Over25_BTTS"), ("h05_o25", "HT05_Over25"), ("o35", "Over35"), ("o15_2p", "Over15_2P"), ("btts_no", "BTTS_NO"), ("ht_u", "HT_Under05"), ("u15", "Under15"), ("u25", "Under25"), ("u35", "Under35"), ("u15_2p", "Under15_2P")]:
            _u = sub.sort_values("Date", kind="stable").tail(ult_n)
            _ult[_k + "_ult"] = f"{int(_u[_c].sum())}/{len(_u)}"
        return {
            "n": n, **_ult,
            "btts_sal": b, "btts_pct": round(b / n * 100, 1) if n else 0.0,
            "ht_sal": h, "ht_pct": round(h / n * 100, 1) if n else 0.0,
            "o25_sal": o, "o25_pct": round(o / n * 100, 1) if n else 0.0,
            "o25_btts_sal": o25_btts, "o25_btts_pct": round(o25_btts / n * 100, 1) if n else 0.0,
            "h05_o25_sal": h05_o25, "h05_o25_pct": round(h05_o25 / n * 100, 1) if n else 0.0,
            "o15_sal": o15, "o15_pct": round(o15 / n * 100, 1) if n else 0.0,
            "o35_sal": o35, "o35_pct": round(o35 / n * 100, 1) if n else 0.0,
            "o15_2p_sal": o15_2p, "o15_2p_pct": round(o15_2p / n * 100, 1) if n else 0.0,
            "btts_no_sal": btts_no, "btts_no_pct": round(btts_no / n * 100, 1) if n else 0.0,
            "ht_u_sal": ht_u, "ht_u_pct": round(ht_u / n * 100, 1) if n else 0.0,
            "u15_sal": u15, "u15_pct": round(u15 / n * 100, 1) if n else 0.0,
            "u25_sal": u25, "u25_pct": round(u25 / n * 100, 1) if n else 0.0,
            "u35_sal": u35, "u35_pct": round(u35 / n * 100, 1) if n else 0.0,
            "u15_2p_sal": u15_2p, "u15_2p_pct": round(u15_2p / n * 100, 1) if n else 0.0,
            "ht05_o25_sal": ht05_o25, "ht05_o25_pct": round(ht05_o25 / n * 100, 1) if n else 0.0,
            "ht00_n": ht00_n, "ht00_pct": round(ht00_n / n * 100, 1) if n else 0.0, "ht00_o15_sal": ht00_o15, "ht00_o15_pct": round(ht00_o15 / ht00_n * 100, 1) if ht00_n else 0.0,
            "gana": int((sub["Resultado"] == "Gana").sum()),
            "empata": int((sub["Resultado"] == "Empata").sum()),
            "pierde": int((sub["Resultado"] == "Pierde").sum()),
            "btts_gana": int(((sub["BTTS"] == 1) & (sub["Resultado"] == "Gana")).sum()),
            "btts_empata": int(((sub["BTTS"] == 1) & (sub["Resultado"] == "Empata")).sum()),
            "btts_pierde": int(((sub["BTTS"] == 1) & (sub["Resultado"] == "Pierde")).sum()),
            "btts_gana_pct": round(int(((sub["BTTS"] == 1) & (sub["Resultado"] == "Gana")).sum()) / int(sub["BTTS"].sum()) * 100, 1) if int(sub["BTTS"].sum()) else 0.0,
            "btts_empata_pct": round(int(((sub["BTTS"] == 1) & (sub["Resultado"] == "Empata")).sum()) / int(sub["BTTS"].sum()) * 100, 1) if int(sub["BTTS"].sum()) else 0.0,
            "btts_pierde_pct": round(int(((sub["BTTS"] == 1) & (sub["Resultado"] == "Pierde")).sum()) / int(sub["BTTS"].sum()) * 100, 1) if int(sub["BTTS"].sum()) else 0.0,
        }

    rows = []
    for equipo, g in long.groupby("Equipo"):
        liga = g["Liga"].mode().iloc[0] if not g["Liga"].mode().empty else ""
        tot, loc, vis = pack(g), pack(g[g["Condicion"] == "Local"], 4), pack(g[g["Condicion"] == "Visitante"], 4)
        def _lista_00(_sub):
            _cc = _sub[_sub["CeroCero"] == 1].sort_values("Jornada")
            return ", ".join([f"J{int(r['Jornada'])} ({'L' if r['Condicion'] == 'Local' else 'V'})" for _, r in _cc.iterrows()]) if not _cc.empty else "-"
        _cc_tot = int(g["CeroCero"].sum())
        _cc_loc = int(g[g["Condicion"] == "Local"]["CeroCero"].sum())
        _cc_vis = int(g[g["Condicion"] == "Visitante"]["CeroCero"].sum())
        rows.append({
            "Equipo": equipo,
            "Liga": liga,
            "CeroCero_Total": _cc_tot,
            "CeroCero_Local": _cc_loc,
            "CeroCero_Visitante": _cc_vis,
            "Jornadas_0-0": _lista_00(g),
            "Jornadas_0-0_Local": _lista_00(g[g["Condicion"] == "Local"]),
            "Jornadas_0-0_Visitante": _lista_00(g[g["Condicion"] == "Visitante"]),
            "Partidos_Total": tot["n"],
            "Partidos_Local": loc["n"],
            "Partidos_Visitante": vis["n"],
            "BTTS_SI_Total_Ult5": tot["btts_ult"], "BTTS_SI_Local_Ult4": loc["btts_ult"], "BTTS_SI_Visitante_Ult4": vis["btts_ult"],
            "HT_Over05_Total_Ult5": tot["ht_ult"], "HT_Over05_Local_Ult4": loc["ht_ult"], "HT_Over05_Visitante_Ult4": vis["ht_ult"],
            "Over15_Total_Ult5": tot["o15_ult"], "Over15_Local_Ult4": loc["o15_ult"], "Over15_Visitante_Ult4": vis["o15_ult"],
            "Over25_Total_Ult5": tot["o25_ult"], "Over25_Local_Ult4": loc["o25_ult"], "Over25_Visitante_Ult4": vis["o25_ult"],
            "Over25_BTTS_Total_Ult5": tot["o25_btts_ult"], "Over25_BTTS_Local_Ult4": loc["o25_btts_ult"], "Over25_BTTS_Visitante_Ult4": vis["o25_btts_ult"],
            "HT05_Over25_Total_Ult5": tot["h05_o25_ult"], "HT05_Over25_Local_Ult4": loc["h05_o25_ult"], "HT05_Over25_Visitante_Ult4": vis["h05_o25_ult"],
            "Over35_Total_Ult5": tot["o35_ult"], "Over35_Local_Ult4": loc["o35_ult"], "Over35_Visitante_Ult4": vis["o35_ult"],
            "Over15_2P_Total_Ult5": tot["o15_2p_ult"], "Over15_2P_Local_Ult4": loc["o15_2p_ult"], "Over15_2P_Visitante_Ult4": vis["o15_2p_ult"],
            "BTTS_NO_Total_Ult5": tot["btts_no_ult"], "BTTS_NO_Local_Ult4": loc["btts_no_ult"], "BTTS_NO_Visitante_Ult4": vis["btts_no_ult"],
            "HT_Under05_Total_Ult5": tot["ht_u_ult"], "HT_Under05_Local_Ult4": loc["ht_u_ult"], "HT_Under05_Visitante_Ult4": vis["ht_u_ult"],
            "Under15_Total_Ult5": tot["u15_ult"], "Under15_Local_Ult4": loc["u15_ult"], "Under15_Visitante_Ult4": vis["u15_ult"],
            "Under25_Total_Ult5": tot["u25_ult"], "Under25_Local_Ult4": loc["u25_ult"], "Under25_Visitante_Ult4": vis["u25_ult"],
            "Under35_Total_Ult5": tot["u35_ult"], "Under35_Local_Ult4": loc["u35_ult"], "Under35_Visitante_Ult4": vis["u35_ult"],
            "Under15_2P_Total_Ult5": tot["u15_2p_ult"], "Under15_2P_Local_Ult4": loc["u15_2p_ult"], "Under15_2P_Visitante_Ult4": vis["u15_2p_ult"],
            "BTTS_SI_Total": f"{tot['btts_sal']}/{tot['n']}",
            "BTTS_SI_Total_%": tot["btts_pct"],
            "BTTS_SI_Local": f"{loc['btts_sal']}/{loc['n']}",
            "BTTS_SI_Local_%": loc["btts_pct"],
            "BTTS_SI_Visitante": f"{vis['btts_sal']}/{vis['n']}",
            "BTTS_SI_Visitante_%": vis["btts_pct"],
            "BTTS_SI_Gana_Total": f"{tot['btts_gana']}/{tot['btts_sal']}",
            "BTTS_SI_Gana_Total_%": tot["btts_gana_pct"],
            "BTTS_SI_Empata_Total": f"{tot['btts_empata']}/{tot['btts_sal']}",
            "BTTS_SI_Empata_Total_%": tot["btts_empata_pct"],
            "BTTS_SI_Pierde_Total": f"{tot['btts_pierde']}/{tot['btts_sal']}",
            "BTTS_SI_Pierde_Total_%": tot["btts_pierde_pct"],
            "BTTS_SI_Gana_Local": f"{loc['btts_gana']}/{loc['btts_sal']}",
            "BTTS_SI_Gana_Local_%": loc["btts_gana_pct"],
            "BTTS_SI_Empata_Local": f"{loc['btts_empata']}/{loc['btts_sal']}",
            "BTTS_SI_Empata_Local_%": loc["btts_empata_pct"],
            "BTTS_SI_Pierde_Local": f"{loc['btts_pierde']}/{loc['btts_sal']}",
            "BTTS_SI_Pierde_Local_%": loc["btts_pierde_pct"],
            "BTTS_SI_Gana_Visitante": f"{vis['btts_gana']}/{vis['btts_sal']}",
            "BTTS_SI_Gana_Visitante_%": vis["btts_gana_pct"],
            "BTTS_SI_Empata_Visitante": f"{vis['btts_empata']}/{vis['btts_sal']}",
            "BTTS_SI_Empata_Visitante_%": vis["btts_empata_pct"],
            "BTTS_SI_Pierde_Visitante": f"{vis['btts_pierde']}/{vis['btts_sal']}",
            "BTTS_SI_Pierde_Visitante_%": vis["btts_pierde_pct"],
            "HT_Over05_Total": f"{tot['ht_sal']}/{tot['n']}",
            "HT_Over05_Total_%": tot["ht_pct"],
            "HT_Over05_Local": f"{loc['ht_sal']}/{loc['n']}",
            "HT_Over05_Local_%": loc["ht_pct"],
            "HT_Over05_Visitante": f"{vis['ht_sal']}/{vis['n']}",
            "HT_Over05_Visitante_%": vis["ht_pct"],
            "HT00_Total": f"{tot['ht00_n']}/{tot['n']}",
            "HT00_Total_%": tot["ht00_pct"],
            "HT00_Local": f"{loc['ht00_n']}/{loc['n']}",
            "HT00_Local_%": loc["ht00_pct"],
            "HT00_Visitante": f"{vis['ht00_n']}/{vis['n']}",
            "HT00_Visitante_%": vis["ht00_pct"],
            "Over15_Total": f"{tot['o15_sal']}/{tot['n']}",
            "Over15_Total_%": tot["o15_pct"],
            "Over15_Local": f"{loc['o15_sal']}/{loc['n']}",
            "Over15_Local_%": loc["o15_pct"],
            "Over15_Visitante": f"{vis['o15_sal']}/{vis['n']}",
            "Over15_Visitante_%": vis["o15_pct"],
            "Over25_Total": f"{tot['o25_sal']}/{tot['n']}",
            "Over25_Total_%": tot["o25_pct"],
            "Over25_Local": f"{loc['o25_sal']}/{loc['n']}",
            "Over25_Local_%": loc["o25_pct"],
            "Over25_Visitante": f"{vis['o25_sal']}/{vis['n']}",
            "Over25_Visitante_%": vis["o25_pct"],
            "Over25_BTTS_Total": f"{tot['o25_btts_sal']}/{tot['n']}",
            "Over25_BTTS_Total_%": tot["o25_btts_pct"],
            "Over25_BTTS_Local": f"{loc['o25_btts_sal']}/{loc['n']}",
            "Over25_BTTS_Local_%": loc["o25_btts_pct"],
            "Over25_BTTS_Visitante": f"{vis['o25_btts_sal']}/{vis['n']}",
            "Over25_BTTS_Visitante_%": vis["o25_btts_pct"],
            "HT05_Over25_Total": f"{tot['h05_o25_sal']}/{tot['n']}",
            "HT05_Over25_Total_%": tot["h05_o25_pct"],
            "HT05_Over25_Local": f"{loc['h05_o25_sal']}/{loc['n']}",
            "HT05_Over25_Local_%": loc["h05_o25_pct"],
            "HT05_Over25_Visitante": f"{vis['h05_o25_sal']}/{vis['n']}",
            "HT05_Over25_Visitante_%": vis["h05_o25_pct"],
            "Over35_Total": f"{tot['o35_sal']}/{tot['n']}",
            "Over35_Total_%": tot["o35_pct"],
            "Over35_Local": f"{loc['o35_sal']}/{loc['n']}",
            "Over35_Local_%": loc["o35_pct"],
            "Over35_Visitante": f"{vis['o35_sal']}/{vis['n']}",
            "Over35_Visitante_%": vis["o35_pct"],
            "Over15_2P_Total": f"{tot['o15_2p_sal']}/{tot['n']}",
            "Over15_2P_Total_%": tot["o15_2p_pct"],
            "Over15_2P_Local": f"{loc['o15_2p_sal']}/{loc['n']}",
            "Over15_2P_Local_%": loc["o15_2p_pct"],
            "Over15_2P_Visitante": f"{vis['o15_2p_sal']}/{vis['n']}",
            "Over15_2P_Visitante_%": vis["o15_2p_pct"],
            "BTTS_NO_Total": f"{tot['btts_no_sal']}/{tot['n']}", "BTTS_NO_Total_%": tot["btts_no_pct"],
            "BTTS_NO_Local": f"{loc['btts_no_sal']}/{loc['n']}", "BTTS_NO_Local_%": loc["btts_no_pct"],
            "BTTS_NO_Visitante": f"{vis['btts_no_sal']}/{vis['n']}", "BTTS_NO_Visitante_%": vis["btts_no_pct"],
            "HT_Under05_Total": f"{tot['ht_u_sal']}/{tot['n']}", "HT_Under05_Total_%": tot["ht_u_pct"],
            "HT_Under05_Local": f"{loc['ht_u_sal']}/{loc['n']}", "HT_Under05_Local_%": loc["ht_u_pct"],
            "HT_Under05_Visitante": f"{vis['ht_u_sal']}/{vis['n']}", "HT_Under05_Visitante_%": vis["ht_u_pct"],
            "Under15_Total": f"{tot['u15_sal']}/{tot['n']}", "Under15_Total_%": tot["u15_pct"],
            "Under15_Local": f"{loc['u15_sal']}/{loc['n']}", "Under15_Local_%": loc["u15_pct"],
            "Under15_Visitante": f"{vis['u15_sal']}/{vis['n']}", "Under15_Visitante_%": vis["u15_pct"],
            "Under25_Total": f"{tot['u25_sal']}/{tot['n']}", "Under25_Total_%": tot["u25_pct"],
            "Under25_Local": f"{loc['u25_sal']}/{loc['n']}", "Under25_Local_%": loc["u25_pct"],
            "Under25_Visitante": f"{vis['u25_sal']}/{vis['n']}", "Under25_Visitante_%": vis["u25_pct"],
            "Under35_Total": f"{tot['u35_sal']}/{tot['n']}", "Under35_Total_%": tot["u35_pct"],
            "Under35_Local": f"{loc['u35_sal']}/{loc['n']}", "Under35_Local_%": loc["u35_pct"],
            "Under35_Visitante": f"{vis['u35_sal']}/{vis['n']}", "Under35_Visitante_%": vis["u35_pct"],
            "Under15_2P_Total": f"{tot['u15_2p_sal']}/{tot['n']}", "Under15_2P_Total_%": tot["u15_2p_pct"],
            "Under15_2P_Local": f"{loc['u15_2p_sal']}/{loc['n']}", "Under15_2P_Local_%": loc["u15_2p_pct"],
            "Under15_2P_Visitante": f"{vis['u15_2p_sal']}/{vis['n']}", "Under15_2P_Visitante_%": vis["u15_2p_pct"],
            "HT00_Over15_2P_Total": f"{tot['ht00_o15_sal']}/{tot['ht00_n']}",
            "HT00_Over15_2P_Total_%": tot["ht00_o15_pct"],
            "HT00_Over15_2P_Local": f"{loc['ht00_o15_sal']}/{loc['ht00_n']}",
            "HT00_Over15_2P_Local_%": loc["ht00_o15_pct"],
            "HT00_Over15_2P_Visitante": f"{vis['ht00_o15_sal']}/{vis['ht00_n']}",
            "HT00_Over15_2P_Visitante_%": vis["ht00_o15_pct"],
            "Local_Gana": loc["gana"],
            "Local_Empata": loc["empata"],
            "Local_Pierde": loc["pierde"],
            "Local_Total": loc["n"],
            "Visitante_Gana": vis["gana"],
            "Visitante_Empata": vis["empata"],
            "Visitante_Pierde": vis["pierde"],
            "Visitante_Total": vis["n"],
        })

    out = pd.DataFrame(rows).sort_values(["Liga", "Equipo"]).reset_index(drop=True)
    return out


def verificar(out: pd.DataFrame) -> None:
    """Chequeo rapido: ninguna suma puede descuadrar."""
    mal = out[
        (out["Local_Gana"] + out["Local_Empata"] + out["Local_Pierde"] != out["Local_Total"])
        | (out["Visitante_Gana"] + out["Visitante_Empata"] + out["Visitante_Pierde"] != out["Visitante_Total"])
        | (out["Partidos_Local"] + out["Partidos_Visitante"] != out["Partidos_Total"])
    ]
    if len(mal):
        print(f"AVISO: {len(mal)} equipos con sumas mal: {mal['Equipo'].tolist()[:5]}")
    else:
        print("Verificacion OK: todas las sumas cuadran.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Regenera Estadisticas-Por-Equipo.csv desde base_partidos.csv")
    ap.add_argument("--entrada", default="base_partidos.csv", help="CSV maestro (por defecto: base_partidos.csv)")
    ap.add_argument("--salida", default="Estadisticas-Por-Equipo.csv", help="CSV generado (por defecto: Estadisticas-Por-Equipo.csv)")
    args = ap.parse_args()

    entrada = Path(args.entrada)
    salida = Path(args.salida)
    if not entrada.exists():
        sys.exit(f"ERROR: no existe {entrada}. Pon el maestro en esa ruta.")

    df = cargar_base(entrada)
    out = generar_estadisticas(df)
    verificar(out)
    out.to_csv(salida, index=False, encoding="utf-8-sig")
    print(f"CSV listo: {salida}")
    salida_parquet = salida.with_suffix(".parquet")
    pd.read_csv(salida, encoding="utf-8-sig").to_parquet(salida_parquet, index=False)
    print(f"Parquet listo: {salida_parquet}")
    print(f"Listo: {len(out)} equipos | {len(df)} partidos leidos | guardado en {salida} y {salida_parquet}")


if __name__ == "__main__":
    main()
