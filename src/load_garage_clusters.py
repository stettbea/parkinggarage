import csv
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv


# --------------------------------------------------
# 1. Projektverzeichnis bestimmen
# --------------------------------------------------

project_dir = Path(__file__).resolve().parent.parent


# --------------------------------------------------
# 2. Datenbankverbindung vorbereiten
# --------------------------------------------------

load_dotenv(project_dir / ".env")
database_url = os.getenv("DATABASE_URL")

if not database_url:
    raise ValueError("DATABASE_URL fehlt.")


# --------------------------------------------------
# 3. Cluster-Datei von Person B einlesen
# --------------------------------------------------

clusters_file = project_dir / "data" / "processed" / "garage_clusters.csv"

if not clusters_file.exists():
    raise FileNotFoundError(f"Datei nicht gefunden: {clusters_file}")

with open(clusters_file, newline="", encoding="utf-8") as file:
    clusters = list(csv.DictReader(file))

if not clusters:
    raise ValueError("garage_clusters.csv ist leer.")

print(f"{len(clusters)} Parkhäuser mit Cluster gefunden.")


# --------------------------------------------------
# 4. Zeilen prüfen und vorbereiten
# --------------------------------------------------

cluster_rows = []
seen_ids = set()
names_per_cluster = {}

for row in clusters:

    parking_id = row["parking_id"].strip()
    cluster = int(row["cluster"])
    cluster_name = row["cluster_name"].strip()

    if parking_id in seen_ids:
        raise ValueError(f"Parkhaus doppelt in der Datei: {parking_id}")

    seen_ids.add(parking_id)

    # Jede Clusternummer muss genau einen Namen haben
    known_name = names_per_cluster.setdefault(cluster, cluster_name)

    if known_name != cluster_name:
        raise ValueError(
            f"Cluster {cluster} hat zwei Namen: "
            f"{known_name} / {cluster_name}"
        )

    cluster_rows.append((parking_id, cluster, cluster_name))


# --------------------------------------------------
# 5. Verbindung zu Neon herstellen
# --------------------------------------------------

with psycopg.connect(database_url) as conn:
    with conn.cursor() as cur:

        # ------------------------------------------
        # 5.1 Tabelle anlegen, falls sie fehlt
        # ------------------------------------------

        cur.execute("""
            CREATE TABLE IF NOT EXISTS garage_cluster (
                parking_id TEXT PRIMARY KEY,
                cluster SMALLINT NOT NULL CHECK (cluster >= 1),
                cluster_name TEXT NOT NULL,

                FOREIGN KEY (parking_id)
                    REFERENCES parking_garage(parking_id)
            )
        """)

        # ------------------------------------------
        # 5.2 Bisherige Cluster ersetzen
        # ------------------------------------------

        cur.execute("DELETE FROM garage_cluster")

        # Unbekannte parking_id führt hier zu einem Fehler
        # (Fremdschlüssel) und alles wird zurückgerollt.
        cur.executemany(
            """
            INSERT INTO garage_cluster (parking_id, cluster, cluster_name)
            VALUES (%s, %s, %s)
            """,
            cluster_rows
        )

        # ------------------------------------------
        # 5.3 Ergebnis kontrollieren
        # ------------------------------------------

        cur.execute("""
            SELECT gc.cluster, gc.cluster_name, COUNT(*)
            FROM garage_cluster gc
            JOIN parking_garage pg USING (parking_id)
            GROUP BY gc.cluster, gc.cluster_name
            ORDER BY gc.cluster
        """)
        summary = cur.fetchall()

        if sum(n for _, _, n in summary) != len(cluster_rows):
            raise ValueError("Anzahl importierter Cluster stimmt nicht.")

        cur.execute("""
            SELECT pg.parking_id
            FROM parking_garage pg
            LEFT JOIN garage_cluster gc USING (parking_id)
            WHERE gc.parking_id IS NULL
            ORDER BY pg.parking_id
        """)
        without_cluster = [r[0] for r in cur.fetchall()]

# Erst hier werden die Änderungen gespeichert.
# Bei einem Fehler wird die Transaktion zurückgerollt.


# --------------------------------------------------
# 6. Ergebnis ausgeben
# --------------------------------------------------

for cluster, name, count in summary:
    print(f"Cluster {cluster} ({name}): {count} Parkhäuser")

print(f"Ohne Cluster: {', '.join(without_cluster) or '-'}")
print("Cluster erfolgreich in Neon gespeichert.")
