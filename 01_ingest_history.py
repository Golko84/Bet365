import os
import io
import sqlite3
import hashlib
import pandas as pd
import requests

os.makedirs("data/db", exist_ok=True)
DB_PATH = "data/db/football_master.db"

MAIN_LEAGUES = {
    "E0": ("Premier League", "Inglaterra"),
    "SP1": ("LaLiga", "España"),
    "I1": ("Serie A", "Italia"),
    "D1": ("Bundesliga", "Alemania"),
    "F1": ("Ligue 1", "Francia"),
    "N1": ("Eredivisie", "Países Bajos"),
    "B1": ("Pro League", "Bélgica"),
    "SC0": ("Premiership", "Escocia"),
    "P1": ("Primeira Liga", "Portugal"),
    "T1": ("Süper Lig", "Turquía"),
    "G1": ("Super League", "Grecia")
}

SEASONS = ["2122", "2223", "2324", "2425", "2526", "2627"]

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS matches (
            match_id TEXT PRIMARY KEY,
            league_id TEXT,
            season TEXT,
            match_date TEXT,
            status TEXT DEFAULT 'FINISHED',
            home_team TEXT,
            away_team TEXT,
            fthg INTEGER, ftag INTEGER,
            hthg INTEGER, htag INTEGER,
            hs INTEGER, `as` INTEGER,
            hst INTEGER, ast INTEGER,
            hc INTEGER, ac INTEGER,
            hy INTEGER, ay INTEGER,
            hr INTEGER, ar INTEGER,
            odds_h REAL, odds_d REAL, odds_a REAL,
            odds_over25 REAL
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_date ON matches(match_date)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_teams ON matches(home_team, away_team)")
    conn.commit()
    return conn

def generate_match_id(date_str, home, away):
    raw = f"{date_str}_{home.strip().lower()}_{away.strip().lower()}"
    return hashlib.md5(raw.encode()).hexdigest()

def ingest_main_leagues(conn):
    for code, (name, country) in MAIN_LEAGUES.items():
        for season in SEASONS:
            url = f"https://www.football-data.co.uk/mmz4281/{season}/{code}.csv"
            try:
                res = requests.get(url, timeout=15)
                if res.status_code != 200:
                    continue
                df = pd.read_csv(io.StringIO(res.text), on_bad_lines="skip")
                df = df.dropna(subset=["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"])
                rows = []
                for _, r in df.iterrows():
                    m_date = pd.to_datetime(r["Date"], dayfirst=True, errors="coerce")
                    if pd.isna(m_date):
                        continue
                    date_str = m_date.strftime("%Y-%m-%d")
                    m_id = generate_match_id(date_str, str(r["HomeTeam"]), str(r["AwayTeam"]))
                    rows.append((
                        m_id, code, season, date_str, "FINISHED",
                        str(r["HomeTeam"]).strip(), str(r["AwayTeam"]).strip(),
                        int(r["FTHG"]), int(r["FTAG"]),
                        int(r["HTHG"]) if pd.notna(r.get("HTHG")) else None,
                        int(r["HTAG"]) if pd.notna(r.get("HTAG")) else None,
                        int(r["HS"]) if pd.notna(r.get("HS")) else None,
                        int(r["AS"]) if pd.notna(r.get("AS")) else None,
                        int(r["HST"]) if pd.notna(r.get("HST")) else None,
                        int(r["AST"]) if pd.notna(r.get("AST")) else None,
                        int(r["HC"]) if pd.notna(r.get("HC")) else None,
                        int(r["AC"]) if pd.notna(r.get("AC")) else None,
                        int(r["HY"]) if pd.notna(r.get("HY")) else None,
                        int(r["AY"]) if pd.notna(r.get("AY")) else None,
                        int(r["HR"]) if pd.notna(r.get("HR")) else None,
                        int(r["AR"]) if pd.notna(r.get("AR")) else None,
                        float(r["AvgH"]) if pd.notna(r.get("AvgH")) else None,
                        float(r["AvgD"]) if pd.notna(r.get("AvgD")) else None,
                        float(r["AvgA"]) if pd.notna(r.get("AvgA")) else None,
                        float(r["Avg>2.5"]) if pd.notna(r.get("Avg>2.5")) else None
                    ))
                conn.executemany("""
                    INSERT OR REPLACE INTO matches VALUES
                    (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """, rows)
                conn.commit()
                print(f"[OK] {name} ({season}): {len(rows)} partidos.")
            except Exception as e:
                print(f"[SKIP] {code} {season}: {e}")

if __name__ == "__main__":
    connection = init_db()
    ingest_main_leagues(connection)
    connection.close()
