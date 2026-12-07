import os
import json
import sqlite3
from datetime import datetime
from difflib import get_close_matches
import numpy as np
from scipy.stats import poisson

DB_PATH = "data/db/football_master.db"
os.makedirs("data/api", exist_ok=True)
os.makedirs("docs/data", exist_ok=True)

def fuzzy_find(name, candidates):
    if not candidates:
        return None
    if name in candidates:
        return name
    lower_map = {c.lower(): c for c in candidates}
    if name.lower() in lower_map:
        return lower_map[name.lower()]
    matches = get_close_matches(name.lower(), list(lower_map.keys()), n=1, cutoff=0.55)
    return lower_map[matches[0]] if matches else None

def team_stats(conn, team_name, side="home", limit=12):
    col = "home_team" if side == "home" else "away_team"
    gf_col = "fthg" if side == "home" else "ftag"
    ga_col = "ftag" if side == "home" else "fthg"
    c_col = "hc" if side == "home" else "ac"
    y_col = "hy" if side == "home" else "ay"

    cur = conn.cursor()
    rows = cur.execute(f"""
        SELECT {gf_col}, {ga_col}, {c_col}, {y_col}
        FROM matches
        WHERE {col} = ? AND status = 'FINISHED'
        ORDER BY match_date DESC
        LIMIT ?
    """, (team_name, limit)).fetchall()

    if not rows:
        return {"gf": 1.35 if side == "home" else 1.05, "ga": 1.10 if side == "home" else 1.40, "corners": 5.0, "cards": 2.0, "n": 0}

    gfs = [r[0] for r in rows if r[0] is not None]
    gas = [r[1] for r in rows if r[1] is not None]
    cs = [r[2] for r in rows if r[2] is not None]
    ys = [r[3] for r in rows if r[3] is not None]

    return {
        "gf": float(np.mean(gfs)) if gfs else 1.2,
        "ga": float(np.mean(gas)) if gas else 1.2,
        "corners": float(np.mean(cs)) if cs else 4.8,
        "cards": float(np.mean(ys)) if ys else 2.1,
        "n": len(rows)
    }

def poisson_probs(lam_h, lam_a, max_goals=8):
    matrix = np.outer(poisson.pmf(range(max_goals), lam_h), poisson.pmf(range(max_goals), lam_a))
    p_home = float(np.sum(np.tril(matrix, -1)))
    p_draw = float(np.sum(np.diag(matrix)))
    p_away = float(np.sum(np.triu(matrix, 1)))
    p_btts = float(np.sum(matrix[1:, 1:]))
    p_over25 = 0.0
    for i in range(max_goals):
        for j in range(max_goals):
            if i + j > 2:
                p_over25 += matrix[i, j]
    return {
        "home": round(p_home * 100, 1),
        "draw": round(p_draw * 100, 1),
        "away": round(p_away * 100, 1),
        "over25": round(float(p_over25) * 100, 1),
        "btts": round(p_btts * 100, 1)
    }

def run_quant_engine():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    total_hist = cur.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
    all_teams = [r[0] for r in cur.execute("SELECT DISTINCT home_team FROM matches").fetchall()]
    elo_rows = cur.execute("SELECT team_name, elo FROM elo_ratings").fetchall()
    elo_dict = {r[0]: r[1] for r in elo_rows}
    elo_names = list(elo_dict.keys())

    upcoming = cur.execute("""
        SELECT event_id, league_id, league_name, country, match_date, home_team, away_team, status
        FROM upcoming_matches
        ORDER BY match_date ASC
    """).fetchall()

    picks_output = []
    for ev_id, lid, lname, country, mdate, h_raw, a_raw, status in upcoming:
        h_db = fuzzy_find(h_raw, all_teams) or h_raw
        a_db = fuzzy_find(a_raw, all_teams) or a_raw

        h_st = team_stats(conn, h_db, "home")
        a_st = team_stats(conn, a_db, "away")

        h_elo_key = fuzzy_find(h_raw, elo_names)
        a_elo_key = fuzzy_find(a_raw, elo_names)
        h_elo = round(elo_dict[h_elo_key], 0) if h_elo_key else 1500
        a_elo = round(elo_dict[a_elo_key], 0) if a_elo_key else 1500

        elo_adj = (h_elo - a_elo) / 800.0
        lam_h = max(0.35, min(3.8, (h_st["gf"] + a_st["ga"]) / 2.0 + elo_adj * 0.45))
        lam_a = max(0.25, min(3.5, (a_st["gf"] + h_st["ga"]) / 2.0 - elo_adj * 0.45))

        probs = poisson_probs(lam_h, lam_a)
        exp_corners = round(h_st["corners"] + a_st["corners"], 1)
        exp_cards = round(h_st["cards"] + a_st["cards"], 1)

        candidates = [
            ("Victoria Local (1)", probs["home"]),
            ("Victoria Visitante (2)", probs["away"]),
            ("Más de 2.5 Goles", probs["over25"]),
            ("Ambos Marcan (BTTS)", probs["btts"]),
            ("Local o Empate (1X)", round(probs["home"] + probs["draw"], 1)),
            ("Visitante o Empate (X2)", round(probs["away"] + probs["draw"], 1))
        ]
        best_market, best_prob = max(candidates[:4], key=lambda x: x[1])
        if best_prob < 56:
            best_market, best_prob = max(candidates[4:], key=lambda x: x[1])

        confidence = "ALTA" if best_prob >= 68 else ("MEDIA" if best_prob >= 58 else "VALOR")

        picks_output.append({
            "event_id": ev_id,
            "league_id": lid,
            "league": lname,
            "country": country,
            "date": mdate,
            "home": h_raw,
            "away": a_raw,
            "home_elo": h_elo,
            "away_elo": a_elo,
            "xg_home": round(lam_h, 2),
            "xg_away": round(lam_a, 2),
            "probs": probs,
            "exp_corners": exp_corners,
            "exp_cards": exp_cards,
            "best_pick": best_market,
            "pick_prob": best_prob,
            "confidence": confidence
        })

    picks_output.sort(key=lambda x: x["pick_prob"], reverse=True)

    payload = {
        "updated_at": datetime.utcnow().isoformat() + "Z",
        "historical_matches_db": total_hist,
        "total_analyzed": len(picks_output),
        "picks": picks_output
    }

    for path in ["data/api/daily_picks.json", "docs/data/daily_picks.json"]:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"[OK] Agente 2 completado: {len(picks_output)} partidos analizados sobre {total_hist} registros históricos.")
    conn.close()

if __name__ == "__main__":
    run_quant_engine()
