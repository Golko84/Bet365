import os
import io
import json
import sqlite3
import hashlib
from datetime import datetime, timedelta
import pandas as pd
import requests

os.makedirs("data/db", exist_ok=True)
os.makedirs("data/api", exist_ok=True)
os.makedirs("docs/data", exist_ok=True)
DB_PATH = "data/db/football_master.db"

EXTRA_LEAGUES = {
    "DNK": "https://www.football-data.co.uk/new/DNK.csv",
    "SWZ": "https://www.football-data.co.uk/new/SWZ.csv",
    "AUT": "https://www.football-data.co.uk/new/AUT.csv",
    "NOR": "https://www.football-data.co.uk/new/NOR.csv",
    "SWE": "https://www.football-data.co.uk/new/SWE.csv"
}

ESPN_LEAGUES = {
    "eng.1": ("Premier League", "Inglaterra", "E0"),
    "esp.1": ("LaLiga", "España", "SP1"),
    "ita.1": ("Serie A", "Italia", "I1"),
    "ger.1": ("Bundesliga", "Alemania", "D1"),
    "fra.1": ("Ligue 1", "Francia", "F1"),
    "ned.1": ("Eredivisie", "Países Bajos", "N1"),
    "bel.1": ("Pro League", "Bélgica", "B1"),
    "den.1": ("Superliga", "Dinamarca", "DNK"),
    "sco.1": ("Premiership", "Escocia", "SC0"),
    "sui.1": ("Super League", "Suiza", "SWZ"),
    "por.1": ("Primeira Liga", "Portugal", "P1"),
    "tur.1": ("Süper Lig", "Turquía", "T1"),
    "aut.1": ("Bundesliga", "Austria", "AUT")
}

def init_extra_tables(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS elo_ratings (
            team_name TEXT PRIMARY KEY,
            country TEXT,
            elo REAL,
            updated_at TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS upcoming_matches (
            event_id TEXT PRIMARY KEY,
            league_slug TEXT,
            league_id TEXT,
            league_name TEXT,
            country TEXT,
            match_date TEXT,
            home_team TEXT,
            away_team TEXT,
            status TEXT
        )
    """)
    conn.commit()

def update_extra_leagues(conn):
    for code, url in EXTRA_LEAGUES.items():
        try:
            res = requests.get(url, timeout=15)
            if res.status_code != 200:
                continue
            df = pd.read_csv(io.StringIO(res.text), on_bad_lines="skip")
            df = df.dropna(subset=["Date", "Home", "Away", "HG", "AG"])
            rows = []
            for _, r in df.tail(1500).iterrows():
                m_date = pd.to_datetime(r["Date"], dayfirst=True, errors="coerce")
                if pd.isna(m_date):
                    continue
                date_str = m_date.strftime("%Y-%m-%d")
                raw_id = f"{date_str}_{str(r['Home']).strip().lower()}_{str(r['Away']).strip().lower()}"
                m_id = hashlib.md5(raw_id.encode()).hexdigest()
                rows.append((
                    m_id, code, str(r.get("Season", "")), date_str, "FINISHED",
                    str(r["Home"]).strip(), str(r["Away"]).strip(),
                    int(r["HG"]), int(r["AG"]),
                    None, None, None, None, None, None, None, None, None, None, None, None,
                    float(r["AvgH"]) if pd.notna(r.get("AvgH")) else None,
                    float(r["AvgD"]) if pd.notna(r.get("AvgD")) else None,
                    float(r["AvgA"]) if pd.notna(r.get("AvgA")) else None,
                    None
                ))
            conn.executemany("""
                INSERT OR REPLACE INTO matches VALUES
                (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, rows)
            conn.commit()
            print(f"[OK] Liga extra {code}: {len(rows)} partidos.")
        except Exception as e:
            print(f"[ERROR] Liga extra {code}: {e}")

def update_club_elo(conn):
    today = datetime.utcnow().strftime("%Y-%m-%d")
    url = f"http://api.clubelo.com/{today}"
    try:
        res = requests.get(url, timeout=15)
        df = pd.read_csv(io.StringIO(res.text))
        rows = [
            (str(r["Club"]).strip(), str(r["Country"]).strip(), float(r["Elo"]), today)
            for _, r in df.iterrows() if pd.notna(r.get("Elo"))
        ]
        conn.executemany("INSERT OR REPLACE INTO elo_ratings VALUES (?,?,?,?)", rows)
        conn.commit()
        print(f"[OK] ClubElo actualizado: {len(rows)} clubes.")
    except Exception as e:
        print(f"[ERROR] ClubElo: {e}")

def fetch_upcoming_matches(conn):
    today = datetime.utcnow()
    end_date = today + timedelta(days=4)
    date_range = f"{today.strftime('%Y%m%d')}-{end_date.strftime('%Y%m%d')}"
    upcoming_list = []

    for slug, (league_name, country, lid) in ESPN_LEAGUES.items():
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={date_range}"
        try:
            res = requests.get(url, timeout=10).json()
            for ev in res.get("events", []):
                comp = ev["competitions"][0]
                home = next(c["team"]["displayName"] for c in comp["competitors"] if c["homeAway"] == "home")
                away = next(c["team"]["displayName"] for c in comp["competitors"] if c["homeAway"] == "away")
                upcoming_list.append({
                    "event_id": ev["id"],
                    "league_slug": slug,
                    "league_id": lid,
                    "league_name": league_name,
                    "country": country,
                    "match_date": ev["date"],
                    "home_team": home,
                    "away_team": away,
                    "status": ev["status"]["type"]["name"]
                })
        except Exception as e:
            print(f"[SKIP] ESPN {slug}: {e}")

    if upcoming_list:
        conn.execute("DELETE FROM upcoming_matches")
        conn.executemany(
            "INSERT OR REPLACE INTO upcoming_matches VALUES (?,?,?,?,?,?,?,?,?)",
            [(m["event_id"], m["league_slug"], m["league_id"], m["league_name"], m["country"], m["match_date"], m["home_team"], m["away_team"], m["status"]) for m in upcoming_list]
        )
        conn.commit()

    payload = {
        "updated_at": datetime.utcnow().isoformat() + "Z",
        "total_matches": len(upcoming_list),
        "matches": upcoming_list
    }
    for path in ["data/api/matches_today.json", "docs/data/matches_today.json"]:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"[OK] Exportados {len(upcoming_list)} próximos partidos.")

if __name__ == "__main__":
    conn = sqlite3.connect(DB_PATH)
    init_extra_tables(conn)
    update_extra_leagues(conn)
    update_club_elo(conn)
    fetch_upcoming_matches(conn)
    conn.close()
