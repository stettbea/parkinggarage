# Data Pipeline – Zurich Parking Garage Analytics

*Status: final run with the data cut-off on 20 December 2026.*

## 1. Overview

This project collects, cleans and stores parking garage occupancy and weather data for Zurich, and uses them for exploratory data analysis, clustering and a classification model.

```text
PLS feed (City of Zurich, RSS/XML)              Open-Meteo API (JSON)
        |  every 15 min, GitHub Actions                 |  daily, GitHub Actions
        |  via Cloudflare Worker relay (since 9 Dec)     |
        v                                               v
collect_parking_data.py                       collect_weather_data.py
        |                                               |
        v                                               v
data/raw/parking_YYYY-MM.csv                  data/raw/weather_YYYY-MM.csv
        |  sync_parking_data.py                         |
        v                                               v
   occupancy_snapshot  ------------- Neon PostgreSQL -------------  weather_hourly
        |
        v
Integration and cleaning (B, notebook 02)  +  city garage dataset, web scraping, swisstopo
        |
        v
data/processed/garages.csv, occupancy_clean.csv
        |  sync_processed_data.py (A)
        v
   parking_garage, occupancy_clean  -------- Neon PostgreSQL
        |
        v
k-means clustering and tests (B, notebook 04) -> data/processed/garage_clusters.csv
        |  load_garage_clusters.py (A)
        v
   garage_cluster  -------------------------- Neon PostgreSQL
        |
        v
SQL joins from Python
        |-- notebook 01: collection and database (A)
        |-- notebook 03: EDA (C)
        '-- notebook 05: model (C)
```

## 2. Data Sources

### 2.1 Parking Garage Data

- **Source:** Zurich Parking Guidance System (PLS), `https://www.pls-zh.ch/plsFeed/rss`, licence CC-0
- **Original format:** XML/RSS
- **Collection frequency:** every 15 minutes via GitHub Actions (cron `7,22,37,52 * * * *`)
- **Python scripts:** `src/collect_parking_data.py` (download and CSV), `src/sync_parking_data.py` (new rows to the database)
- **CSV storage:** `data/raw/parking_YYYY-MM.csv` (one file per month, committed to GitHub)
- **Database table:** `occupancy_snapshot`

Each snapshot contains all 37 garages of the feed: `parking_id`, name, address, status (open / closed / unknown), free spaces, and the time of the garage's last report (`source_updated_at_utc`).

**Relay and retries:** Since 9 December the PLS server blocks requests from GitHub's servers. The feed is therefore fetched through a Cloudflare Worker relay (`cloudflare/pls-relay-worker.js`); its URL is stored as the GitHub secret `PLS_FEED_URL`. The PLS server also drops many connections from the relay (HTTP 522), so the collector retries up to 8 times (about 5 minutes).

### 2.2 Garage Master Data (integration, B)

The feed only contains *free* spaces. To compute the occupancy rate, B adds the capacity of each garage (notebook 02):

| Source | Access | Content |
|---|---|---|
| City of Zurich: "Öffentlich zugängliche Parkhäuser" | web API (WFS, GeoJSON) | capacity, coordinates |
| Detail pages on pls-zh.ch | web scraping (BeautifulSoup) | capacity of garages missing in the city dataset |
| swisstopo address search | web API | coordinates of garages missing in the city dataset |

The feed and the city dataset have no common key; they are matched by normalised name (29 garages), by hand (5) and by scraping (2). Result: `data/processed/garages.csv`.

### 2.3 Weather Data

- **Source:** Open-Meteo Historical Forecast API, point Zurich centre (47.377 N / 8.542 E)
- **Original format:** JSON
- **Collection frequency:** daily via GitHub Actions (12:13 UTC)
- **Python script:** `src/collect_weather_data.py` (CSV and database in one step)
- **CSV storage:** `data/raw/weather_YYYY-MM.csv`
- **Database table:** `weather_hourly`

Hourly values: temperature, precipitation, snowfall, wind speed, cloud cover, weather code.

**Important:** precipitation and snowfall are the sums of the preceding hour. An hour counts as "rain" from 0.1 mm.

## 3. Database Structure

PostgreSQL hosted on Neon. Schema: `sql/schema.sql` (created with `src/create_tables.py`).

| Table | Content | Primary key | Foreign key | Rows (final run) |
|---|---|---|---|---|
| `parking_garage` | master data: name, address, capacity, coordinates, matching method | `parking_id` | – | 37 |
| `occupancy_snapshot` | raw snapshots from the collector | (`parking_id`, `fetched_at_utc`) | `parking_id` → `parking_garage` | 212,750 up to 20 Dec (keeps growing) |
| `occupancy_clean` | cleaned 15-minute slots with occupancy rate and local time features (B) | (`parking_id`, `slot_utc`) | `parking_id` → `parking_garage` | 181,761 |
| `weather_hourly` | hourly weather | `weather_time_utc` | – | one row per hour (keeps growing) |
| `garage_cluster` | k-means cluster per garage (B, notebook 04) | `parking_id` | `parking_id` → `parking_garage` | 33 |

Weather has no foreign key: it is linked by time (section 5.2). Garages without a cluster have no row in `garage_cluster`.

The database is accessed with the `DATABASE_URL` environment variable (`.env` locally, GitHub secret in the workflows). Credentials are never committed to the repository.

## 4. Data Collection, Cleaning and Synchronization

### 4.1 Automated Data Collection

Defined in `.github/workflows/collect.yml` and `.github/workflows/weather.yml`. Both workflows commit the new CSV rows to GitHub and write them to Neon. Both share the concurrency group `collect`, so they never push at the same time.

### 4.2 Data Cleaning (B, notebook 02)

The analysis period is **20 October to 20 December 2026** (data cut-off). The collector keeps running, but later rows are not used in the main analysis.

| Rule | Problem in the data | Decision |
|---|---|---|
| 1 | status `unknown` or no number (P West never reports a number) | remove the row |
| 2 | value unchanged for days | remove values unchanged for **more than 48 h** |
| 2b | Züri 11: value always 43 | remove garages whose value **never** changes |
| 3 | Messe: display stops at 999; Hafen Enge: no capacity | exclude both garages |
| 4 | several snapshots in the same 15-minute slot (double runs) | keep the first one per slot and garage |
| 5 | feed reports more free spaces than the city capacity (8 garages) | capacity = maximum of city value and highest reported value |

Occupancy rate = (capacity − free spaces) / capacity. Hour, date, weekday and weekend are computed in **Zurich local time** (including the change to winter time on 25 October).

**Result:** 212,750 raw rows → 181,761 clean rows for 33 of 37 garages (`data/processed/occupancy_clean.csv`).

### 4.3 Clustering (B, notebook 04)

k-means groups the 33 garages by their weekly occupancy profile into four clusters (`data/processed/garage_clusters.csv`):

| Cluster | Name | Garages |
|---|---|---|
| 1 | Selten voll | 9 |
| 2 | Werktags voll | 10 |
| 3 | Abends & wochenends voll | 9 |
| 4 | Fast immer voll | 5 |

### 4.4 Synchronization with the Database (A)

Changes in the processed CSV files are **not** synchronized automatically. After B pushes new files, A runs:

```bash
python src/sync_processed_data.py   # updates parking_garage, replaces occupancy_clean
python src/load_garage_clusters.py  # replaces garage_cluster
```

Both scripts check the data before writing (no duplicates, valid values, every `parking_id` known) and write in one transaction: if anything fails, the database stays unchanged.

### 4.5 Order of the Final Run

1. **B:** notebooks 02 and 04 → push `garages.csv`, `occupancy_clean.csv`, `garage_clusters.csv`
2. **A:** `sync_processed_data.py` and `load_garage_clusters.py` → run notebook 01
3. **C:** run notebooks 03 and 05

## 5. Data Integration Using SQL

### 5.1 Garage Information and Clusters

The cleaned slots are linked to the master data and the clusters with the shared `parking_id`:

```sql
FROM occupancy_clean AS c
JOIN parking_garage AS g        ON c.parking_id = g.parking_id
LEFT JOIN garage_cluster AS gc  ON gc.parking_id = c.parking_id
```

The `LEFT JOIN` keeps garages without a cluster (their cluster is `NULL`).

### 5.2 Weather Data Integration

Occupancy is available every 15 minutes, weather hourly. Each slot is matched with the weather of its UTC hour:

```sql
LEFT JOIN weather_hourly AS w
    ON w.weather_time_utc = date_trunc('hour', c.slot_utc)
```

For example, a slot at 10:15 UTC gets the weather of 10:00 UTC. In the final run, every slot has weather data.

### 5.3 SQL Queries in the Repository

| File | Used by | Content |
|---|---|---|
| `sql/queries/c_analysis_dataset.sql` | `src/analysis_prep.py` → notebooks 03 and 05 | analysis dataset: clean slots + master data + clusters + weather |
| `sql/queries/parking_clean_with_details.sql` | – | clean slots + master data (simple example) |
| notebook `01_collection_database.ipynb` | A | five queries from Python with `JOIN`, `GROUP BY`, aggregations, window function |

## 6. Notebooks

| Notebook | Owner | Content |
|---|---|---|
| `01_collection_database.ipynb` | A | data collection, database tables and keys, SQL queries from Python |
| `02_integration_cleaning.ipynb` | B | integration of the sources, cleaning, map |
| `03_eda.ipynb` | C | exploratory data analysis (graphical and non-graphical) |
| `04_stats_clustering.ipynb` | B | k-means, cluster map, chi-squared test, ANOVA |
| `05_model.ipynb` | C | classification "high utilization (≥ 85 %) in 30 minutes", comparison by weekday/weekend and cluster |
| `06_christmas.ipynb` | B | optional extra: do the clusters behave as expected from 21 to 26 December? |

Notebooks 03 and 05 read their data from PostgreSQL with `load_data()` in `src/analysis_prep.py`. `load_data(source="csv")` runs the same join on the CSV files, only as an explicit offline check. Notebook 06 is a separate extra: it cleans the days after the cut-off itself and does not change the main data, the clusters or the database.

## 7. Team Responsibilities

| Team Member | Responsibilities |
|---|---|
| **Andrea (A)** | data collection, database setup, synchronization, SQL integration (notebook 01), technical documentation |
| **Kristina (B)** | data integration, cleaning, geodata, k-means, statistical tests |
| **Béa (C)** | exploratory data analysis, model, results and conclusions |

## 8. Data Quality and Maintenance

**Completeness of the collection** (notebook 01, query 3.1), 20 October to 20 December:

| Period | Filled 15-minute slots |
|---|---|
| 20–22 Oct (start-up) | 12 % |
| 23 Oct – 8 Dec | 99.7 % |
| 9–20 Dec (relay) | 89 % |
| overall | 93 % |

On 45 days GitHub started more than 96 runs; the double runs are removed in cleaning rule 4.

**Measures for data quality and reproducibility:**

- Raw data is kept unchanged in CSV files and in `occupancy_snapshot`; cleaned data is stored separately.
- Primary keys prevent duplicate measurements; foreign keys reject data for unknown garages; `CHECK` constraints reject impossible values (e.g. negative free spaces, occupancy above 100 %).
- Synchronization scripts write in one transaction and check the row counts afterwards.
- SQL joins combine the tables without modifying them.
- The figures of notebooks 01, 03 and 05 carry their source, period and sample size.
- Code, SQL and data are version-controlled on GitHub.

**Known limitations:**

- At several central garages the feed never reports more than part of the city capacity as free (e.g. Zürichhorn at most 50 of 195), so their occupancy may be overestimated.
- The weather is one point for the whole city.
- About two months of data; the model is tested on one week (14–20 Dec, the week before Christmas).
