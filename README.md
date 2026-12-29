# Zurich Parking Garage Analytics

## Project Overview

This project analyzes parking garage utilization patterns in Zurich, Switzerland, using parking occupancy and weather data.

The objective is to understand how parking garage utilization varies across locations, times of day, weekdays, weekends, and weather conditions. The project also investigates how reliably periods of high utilization can be identified.

## Research Question

**How do parking garage utilization patterns in Zurich differ by location, time of day, weekday/weekend and weather conditions, and how reliably can periods of high utilization be identified?**

## Key Results

Data from 20 October to 20 December 2026: 181,761 cleaned readings from 33 garages.

- **Location:** Four types of garages; the fullest are mostly in the city centre and near the lake.
- **Time:** Utilization peaks at 13:00 on weekdays and at 15:00 on weekends.
- **Weather:** Rain lowers utilization only slightly (2 to 4 percentage points).
- **Forecast:** High utilization in 30 minutes is predicted well overall (F1 0.92), but only 42% of the garages that are about to fill up are found.

## Data Sources

The project combines three main data sources:

| Data Source | Description |
|---|---|
| Zurich Parking Guidance System (PLS) | Parking garage availability and status data, collected approximately every 15 minutes |
| City of Zurich Open Data | Capacity, address and coordinates (web API). The city list contains 136 garages; we use it to look up the 37 garages in the live feed. Two missing capacities come from web scraping of pls-zh.ch, two missing coordinates from the swisstopo address search |
| Open-Meteo Historical Forecast API | Hourly weather data, including temperature, precipitation, snowfall, wind speed, and cloud cover |

## Technologies

- **Python:** Data collection, processing, and analysis
- **PostgreSQL (Neon):** Database storage
- **GitHub Actions:** Automated data collection
- **SQL:** Data integration and querying
- **Jupyter Notebooks:** Data integration, cleaning, exploratory analysis, clustering, statistical tests, and machine learning

## Repository Structure

```text
parkinggarage/
├── .github/workflows/     # Automated data collection
├── cloudflare/            # Relay for the parking feed
├── data/
│   ├── raw/               # Collected raw data
│   ├── processed/         # Cleaned datasets
│   └── external/          # Additional data sources
├── docs/                  # Technical documentation
├── figures/               # Visualizations and analysis results
├── notebooks/             # Data cleaning, EDA, and modeling
├── sql/
│   ├── queries/           # SQL analysis queries
│   └── schema.sql         # Database schema
├── src/                   # Python scripts
└── README.md
```

## Data Pipeline

1. Parking garage data is collected automatically from the Zurich PLS feed.
2. Weather data is retrieved daily from Open-Meteo.
3. Raw datasets are stored as CSV files and in Neon PostgreSQL.
4. Parking garage data is cleaned and prepared for analysis.
5. Cleaned datasets are synchronized with PostgreSQL.
6. SQL queries combine occupancy measurements with garage information and weather data.
7. The resulting datasets are used for exploratory data analysis and machine learning.

## Database

The PostgreSQL database contains five main tables:

| Table | Description |
|---|---|
| `parking_garage` | Parking garage master data |
| `occupancy_snapshot` | Raw parking occupancy measurements |
| `occupancy_clean` | Cleaned parking occupancy measurements |
| `weather_hourly` | Hourly weather data |
| `garage_cluster` | k-means cluster per parking garage (from notebook 04) |

Database access requires the `DATABASE_URL` environment variable. Database credentials are not stored in this repository.

## Analysis

The project focuses on:

- Parking garage utilization across different locations
- Daily and weekly occupancy patterns
- Differences between weekdays and weekends
- Relationships between weather conditions and parking utilization
- Identification and prediction of high-utilization periods
- Types of parking garages, found with k-means clustering
- Statistical tests: chi-squared, ANOVA, and correlation

## Documentation

For further information about data collection, database integration, synchronization, and data availability, see:

[`docs/data_pipeline.md`](docs/data_pipeline.md)

## Team Responsibilities

| Team Member | Main Responsibility |
|---|---|
| Andrea | Data collection, database management, SQL integration, and technical documentation |
| Kristina | Data integration, data cleaning, maps, k-means clustering, and statistical tests |
| Béa | Exploratory data analysis and machine learning |

## AI Usage

| Tool | Used for |
|---|---|
| Claude | Support with code (e.g. data cleaning, clustering, statistical tests, feed relay, loading the clusters into the database), slide design and structure and first draft of the appendix |
| GitHub Copilot | Support with code |

**Advantage:** Speed. When the parking server blocked GitHub on 9 December, a relay was ready on the same day.

**Disadvantage:** Answers can sound right and still be wrong. Every number has to be checked against the notebooks.

**What did not work:**

- The relay did not fully solve the block. The server also drops connections from the relay (HTTP 522). Even with up to 8 retries, only about 89 % of the 15-minute slots have been filled since 9 December (99.7 % before).
- Claude had no access to the live database. It could only recheck the results with the exported CSV files.
- **Wrong cleaning rule:** Claude first suggested deleting values older than 30 minutes. This would have removed valid night readings, because the feed time shows the last change, not the last measurement.
- **Missed frozen display:** Its 48-hour rule did not catch the garage Züri 11, because only the time stamp was refreshed. We noticed because 34 instead of 33 garages were left, and added a new rule.
- **Circular test:** It suggested an ANOVA between the clusters. This would be circular, because the clusters are built from the same utilization values. We compared weekdays instead.
