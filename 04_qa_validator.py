import json
import sqlite3
import sys

DB_PATH = "data/db/football_master.db"
PICKS_PATH = "docs/data/daily_picks.json"

def validate():
    conn = sqlite3.connect(DB_PATH)
    total_matches = conn.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
    total_elo = conn.execute("SELECT COUNT(*) FROM elo_ratings").fetchone()[0]
    conn.close()

    with open(PICKS_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    print(f"[QA] Partidos históricos en BD: {total_matches}")
    print(f"[QA] Clubes con Elo activo: {total_elo}")
    print(f"[QA] Picks diarios generados: {data.get('total_analyzed', 0)}")

    if total_matches < 1000:
        print("[QA ERROR] Volumen de datos históricos insuficiente.")
        sys.exit(1)

    print("[QA OK] Integridad validada correctamente.")

if __name__ == "__main__":
    validate()
