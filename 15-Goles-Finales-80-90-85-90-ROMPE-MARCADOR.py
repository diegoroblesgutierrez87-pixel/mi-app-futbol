"""
15-Goles-Finales-80-90-85-90-ROMPE-MARCADOR.py - BLOQUE APARTE, NO TOCA CRUCE
Hace 2 cosas en orden, cada vez que lo ejecutas:

1º ACTUALIZA los 4 CSV para cada jornada (los reescribe completos desde los base):
    Goles-Tardios-80_90-ROMPE-MARCADOR.csv            (por equipo)
    Goles-Tardios-85_90-ROMPE-MARCADOR.csv            (por equipo)
    Goles-Tardios-LIGA-80_90-ROMPE-MARCADOR.csv      (global por liga)
    Goles-Tardios-LIGA-85_90-ROMPE-MARCADOR.csv      (global por liga)

2º GENERA el parquet unico para la app:
    Goles-Tardios-ROMPE-MARCADOR.parquet
    Columnas nuevas: Tramo (80-90 / 85-90) + Nivel (EQUIPO / LIGA)

Entrada: base_partidos.csv + base_goles.csv (al lado del script)
NO borra los base. Solo reescribe estos 4 CSV + 1 parquet.

Definicion ROMPE MARCADOR (uso en vivo):
    Estado en min 80 = marcador con goles minuto < 80
    Estado en min 85 = marcador con goles minuto < 85
    Se rompe = hay >=1 gol de CUALQUIERA en [80,90] o [85,90]
    % rompe = partidos donde se rompe / partidos que llegaron a ese minuto en ese estado
Ambito: TOTAL = colectivo (local+visitante), LOCAL, VISITANTE
Excluye: Missed Penalty. Cuenta: Normal Goal + Penalty + Own Goal.
Minuto: entero limpio, sin 90+3.

Uso:
    python 15-Goles-Finales-80-90-85-90-ROMPE-MARCADOR.py
    python 15-Goles-Finales-80-90-85-90-ROMPE-MARCADOR.py "LALIGA EA SPORTS"
"""
import csv, re, sys, collections, pathlib

BASE = pathlib.Path(__file__).parent.resolve()
FILE_PARTIDOS = BASE / "base_partidos.csv"
FILE_GOLES = BASE / "base_goles.csv"

OUT_EQUIPO = {
    "80_90": BASE / "Goles-Tardios-80_90-ROMPE-MARCADOR.csv",
    "85_90": BASE / "Goles-Tardios-85_90-ROMPE-MARCADOR.csv",
}
OUT_LIGA = {
    "80_90": BASE / "Goles-Tardios-LIGA-80_90-ROMPE-MARCADOR.csv",
    "85_90": BASE / "Goles-Tardios-LIGA-85_90-ROMPE-MARCADOR.csv",
}
OUT_PARQUET = BASE / "Goles-Tardios-ROMPE-MARCADOR.parquet"

def parse_min(s):
    m = re.match(r"^(\d+)", str(s).strip())
    return int(m.group(1)) if m else None

def fid(x):
    try:
        f = float(str(x).strip())
        return str(int(f)) if f == int(f) else str(x).strip()
    except Exception:
        return str(x).strip()

def pct(n, d):
    return round(n / d * 100, 1) if d else ""

def main():
    if not FILE_PARTIDOS.exists():
        print(f"ERROR: no existe {FILE_PARTIDOS.name} al lado del script")
        return
    if not FILE_GOLES.exists():
        print(f"ERROR: no existe {FILE_GOLES.name} al lado del script")
        return

    partidos = {}
    with open(FILE_PARTIDOS, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            partidos[fid(r["fixture_id"])] = r

    goles_by_fx = collections.defaultdict(list)
    ligas_con_goles = set()
    with open(FILE_GOLES, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if (r.get("tipo") or "").strip() == "Missed Penalty":
                continue
            goles_by_fx[fid(r["fixture_id"])].append(
                (parse_min(r["minuto"]), (r.get("equipo") or "").strip())
            )
            ligas_con_goles.add((r.get("League") or "").strip())

    ligas_sin_goles = sorted(set(p["League"].strip() for p in partidos.values()) - ligas_con_goles)
    if ligas_sin_goles:
        print(f"Aviso: ligas en partidos sin goles en base_goles, se excluyen: {ligas_sin_goles}")

    filtro_liga = sys.argv[1].strip().upper() if len(sys.argv) > 1 else None
    ligas_para_verif = {}

    # ============================================================
    # 1º ACTUALIZA LOS 4 CSV
    # ============================================================
    print("=== 1º ACTUALIZANDO LOS 4 CSV ===")
    for cutoff, label in [(80, "80_90"), (85, "85_90")]:
        team = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, 0, 0]))
        liga = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, 0, 0]))
        # team: (liga, equipo, ambito) -> estado -> [opp, rompe, gf, gc]
        # liga: liga -> estado -> [partidos, rompe, goles_local, goles_visitante]
        for fx, p in partidos.items():
            lg = (p["League"] or "").strip()
            if lg not in ligas_con_goles:
                continue
            home = (p["HomeTeam"] or "").strip()
            away = (p["AwayTeam"] or "").strip()
            glist = sorted(goles_by_fx.get(fx, []))
            gh_pre = sum(1 for m, t in glist if m is not None and m < cutoff and t == home)
            ga_pre = sum(1 for m, t in glist if m is not None and m < cutoff and t == away)
            gh_w = sum(1 for m, t in glist if m is not None and m >= cutoff and t == home)
            ga_w = sum(1 for m, t in glist if m is not None and m >= cutoff and t == away)
            hubo = 1 if (gh_w + ga_w) > 0 else 0
            est_local = "GANANDO" if gh_pre > ga_pre else "PERDIENDO" if gh_pre < ga_pre else "EMPATANDO"
            a = liga[lg][est_local]
            a[0] += 1; a[1] += hubo; a[2] += gh_w; a[3] += ga_w
            for tm, is_home, st, gf, gc in [
                (home, True, "GANANDO" if gh_pre > ga_pre else "PERDIENDO" if gh_pre < ga_pre else "EMPATANDO", gh_w, ga_w),
                (away, False, "GANANDO" if ga_pre > gh_pre else "PERDIENDO" if ga_pre < gh_pre else "EMPATANDO", ga_w, gh_w),
            ]:
                for ambito in ["TOTAL", "LOCAL" if is_home else "VISITANTE"]:
                    b = team[(lg, tm, ambito)][st]
                    b[0] += 1; b[1] += hubo; b[2] += gf; b[3] += gc

        # --- CSV 1 y 2: por equipo ---
        out_equipo = OUT_EQUIPO[label]
        with open(out_equipo, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["Liga", "Equipo", "Ambito", "Estado_en_minuto", "Oportunidades",
                        "Partidos_con_algun_gol_en_tramo", "Pct_rompe_marcador",
                        "Goles_a_favor_en_tramo", "Goles_en_contra_en_tramo",
                        "Pct_equipo_marca", "Pct_rival_marca"])
            for (lg, tm, amb) in sorted(team):
                for st in ["GANANDO", "EMPATANDO", "PERDIENDO"]:
                    opp, rompe, gf, gc = team[(lg, tm, amb)][st]
                    w.writerow([lg, tm, amb, st, opp, rompe, pct(rompe, opp), gf, gc, pct(gf, opp), pct(gc, opp)])
        print(f"OK {out_equipo.name}")

        # --- CSV 3 y 4: global por liga ---
        out_liga = OUT_LIGA[label]
        with open(out_liga, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["Liga", "Estado_en_minuto", "Oportunidades_partidos",
                        "Partidos_con_algun_gol_en_tramo", "Pct_rompe_marcador"])
            for lg in sorted(liga):
                for st in ["GANANDO", "EMPATANDO", "PERDIENDO"]:
                    opp, rompe, _, _ = liga[lg][st]
                    w.writerow([lg, st, opp, rompe, pct(rompe, opp)])
        print(f"OK {out_liga.name}")
        ligas_para_verif[label] = liga

    # ============================================================
    # 2º GENERA EL PARQUET UNICO DESDE LOS 4 CSV RECIEN ACTUALIZADOS
    # ============================================================
    print("\n=== 2º GENERANDO PARQUET UNICO ===")
    try:
        import pandas as pd
    except Exception as e:
        print(f"ERROR: no puedo generar el parquet, falta pandas: {e}")
        return

    partes = []
    # EQUIPO
    for label, tramo in [("80_90", "80-90"), ("85_90", "85-90")]:
        df = pd.read_csv(OUT_EQUIPO[label])
        df["Tramo"] = tramo
        df["Nivel"] = "EQUIPO"
        partes.append(df)
    # LIGA - renombro Oportunidades_partidos -> Oportunidades para que cuadre
    for label, tramo in [("80_90", "80-90"), ("85_90", "85-90")]:
        df = pd.read_csv(OUT_LIGA[label])
        df = df.rename(columns={"Oportunidades_partidos": "Oportunidades"})
        df["Tramo"] = tramo
        df["Nivel"] = "LIGA"
        df["Equipo"] = ""
        df["Ambito"] = "TOTAL"
        partes.append(df)

    todo = pd.concat(partes, ignore_index=True)
    # Orden fijo de columnas para que la app lo lea siempre igual
    cols = ["Tramo", "Nivel", "Liga", "Equipo", "Ambito", "Estado_en_minuto", "Oportunidades",
            "Partidos_con_algun_gol_en_tramo", "Pct_rompe_marcador",
            "Goles_a_favor_en_tramo", "Goles_en_contra_en_tramo",
            "Pct_equipo_marca", "Pct_rival_marca"]
    todo = todo.reindex(columns=cols)
    todo.to_parquet(OUT_PARQUET, index=False)
    print(f"OK {OUT_PARQUET.name}: {len(todo)} filas (EQUIPO + LIGA, 80-90 + 85-90)")

    # --- Verificacion en pantalla si se pasa una liga ---
    if filtro_liga:
        for label in ["80_90", "85_90"]:
            liga = ligas_para_verif[label]
            lg_found = [lg for lg in sorted(liga) if lg.upper() == filtro_liga]
            if not lg_found:
                print(f"\nLiga no encontrada: {filtro_liga}")
            else:
                lg = lg_found[0]
                print(f"\n=== {lg} | Tramo {label.replace('_', '-')} | % ROMPE MARCADOR (global liga) ===")
                for st in ["GANANDO", "EMPATANDO", "PERDIENDO"]:
                    opp, rompe, _, _ = liga[lg][st]
                    print(f"  {st}: {rompe}/{opp} = {pct(rompe, opp)}%")

    print("\n=== FIN - 4 CSV actualizados + 1 parquet generado, nada borrado ===")

if __name__ == "__main__":
    main()
