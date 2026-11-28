# F1 Analytics Platform

An end-to-end data project on Formula 1 results: raw CSVs cleaned in Python, modelled as a star schema in PostgreSQL, analysed with SQL window functions, engineered into features with Pandas, and published as Tableau dashboards and a static website.

**Live links**
- Website: https://tanushxd.github.io/F1-analytics/
- Tableau dashboard: https://public.tableau.com/app/profile/namala.tanush/viz/F1_2020-24Dashboard/Formula1PerformanceReliabilityDashboard

<!-- Add your screenshots here. Export from Tableau (Dashboard > Export Image) and save in docs/images/ -->
<!-- ![Championship dashboard](docs/images/dashboard-championship.png) -->
<!-- ![Reliability dashboard](docs/images/dashboard-reliability.png) -->
<!-- ![Architecture](docs/images/architecture.png) -->

---

## What this project shows

| Skill | Where |
|---|---|
| Data extraction and cleaning | `src/extract.py`, `src/transform.py`, `notebooks/02_etl_cleaning.ipynb` |
| Dimensional modelling (star schema) | `sql/ddl/` |
| Loading a warehouse safely | `src/load.py` |
| Advanced SQL | `sql/analytics_queries/` |
| Feature engineering and testing | `src/features.py`, `tests/` |
| BI and dashboards | Tableau Public, `src/tableau_export.py` |
| Presentation | `docs/index.html` |

## Architecture

```
Kaggle datasets
      |
      v
  extract.py ---> data/raw/ (CSV + manifest)
      |
      v
  cleaning ---> data/processed/ (Parquet)
      |
      v
  load.py ---> PostgreSQL star schema (5 dimensions, 2 facts)
      |
      +--> sql/analytics_queries (window functions, CTEs, self-joins)
      +--> features.py (rolling form, reliability, grid delta, teammate delta)
      |
      v
  vw_tableau_main (flattened view)
      |
      +--> CSV / .hyper extract ---> Tableau Public dashboards
      +--> export_site_data.py ---> docs/data.js ---> website
```

## Tech stack

Python 3.12, Pandas, NumPy, PyArrow, SQLAlchemy, psycopg2, PostgreSQL 18, pytest, kagglehub, Tableau Hyper API, Tableau Public, HTML/CSS/JavaScript.

## The data

Two Kaggle datasets are used:
- [F1 Drivers Dataset 1950-2026](https://www.kaggle.com/datasets/kushagrajain19/f1-drivers-dataset-1950-2026) (career summary, 876 drivers, 22 columns)
- [Formula 1 World Championship 1950-2020](https://www.kaggle.com/datasets/rohanrao/formula-1-world-championship-1950-2020) (14 relational tables, extended through 2024 in the downloaded version)

The career-summary file has no race-level grain, so it could not support race-by-race analysis alone. The relational dataset is the source for all facts in the warehouse.

| Source table | Rows |
|---|---|
| lap_times | 589,081 |
| driver_standings | 34,863 |
| results | 26,759 |
| constructor_standings | 13,391 |
| constructor_results | 12,625 |
| pit_stops | 11,371 |
| qualifying | 10,494 |
| races | 1,125 |
| drivers | 861 |
| sprint_results | 360 |
| constructors | 212 |
| status | 139 |
| circuits | 77 |
| seasons | 75 |

## Pipeline

### 1. Extract
`src/extract.py` downloads both datasets with kagglehub, copies the CSVs into `data/raw/`, and writes a `_manifest.json` (row counts, columns, file sizes, timestamp) for each dataset.

### 2. Clean
The raw files come from a MySQL export, where missing values are the literal text `\N`. Pandas cannot see these as nulls, so every column looked complete. `clean_nulls()` in `src/transform.py` converts them with a regex, and `parse_lap_time()` converts `M:SS.mmm` strings to milliseconds. A loop applies the cleaning to all 14 tables and saves Parquet files.

Null counts were checked against real F1 history, not just for "did it run". For example, 10,953 missing finishing positions in `results` correspond to retirements.

### 3. Model
A star schema in PostgreSQL:
- **Dimensions:** `dim_driver`, `dim_constructor`, `dim_circuit`, `dim_status`, `dim_race`
- **Facts:** `fact_race_results` (one driver in one race), `fact_qualifying`
- Surrogate keys (`SERIAL`) on every table, original IDs kept as business keys
- Foreign keys enforced by the database
- DDL scripts use `DROP TABLE IF EXISTS`, so they can be re-run safely

### 4. Load
`src/load.py` loads dimensions first, reads each one back to build a natural-key to surrogate-key lookup, then loads the fact tables. `run_full_load()` truncates and resets identity counters first, so the load can be re-run without duplicating rows. After loading, row counts matched the cleaned files exactly (26,759 and 10,494) and an orphan-key check returned 0.

### 5. Analyse in SQL
Five queries in `sql/analytics_queries/`:

| File | Technique | Question |
|---|---|---|
| `01_championship_progression.sql` | `SUM() OVER`, `RANK() OVER`, CTE | Cumulative points and standings after each race |
| `02_reliability_rate.sql` | `CASE WHEN`, `FILTER`, CTEs | Mechanical failure rate per constructor and season |
| `03_grid_delta.sql` | `HAVING`, `DENSE_RANK()` | Positions gained from grid to finish |
| `04_rolling_form.sql` | `ROWS BETWEEN 4 PRECEDING` | 5-race rolling average of points |
| `05_teammate_head_to_head.sql` | Self-join | Who beat their teammate more often |

Results were checked against real races. For 2023, Red Bull had a 0.0% mechanical failure rate and Ferrari the highest at 11.4%. Verstappen led Pérez 20 to 2 in head-to-head finishes.

### 6. Feature engineering
`src/features.py` builds four features from the warehouse: `rolling_form_index`, `reliability_rate`, `grid_delta` (with a running average) and `teammate_finish_delta`. They are saved as `feature_store.parquet` (26,759 rows).

Each was cross-validated against the matching SQL query. This caught a real bug: the Pandas rolling window ran across season boundaries, so round 1 of 2023 blended in late-2022 races. After grouping by driver and year, the Pandas and SQL values matched exactly. `tests/test_features.py` covers both no-lookahead behaviour and the season reset.

### 7. Publish
A flattened view, `vw_tableau_main`, joins every dimension into one wide, readable table. It is exported to a Tableau `.hyper` file and a CSV, because Tableau Public cannot open `.hyper` files directly or connect to a local database.

## Tableau dashboards

Views built in the Tableau workbook:
- Championship progression (running-total line chart)
- Constructor wins and podiums
- Constructor reliability heatmap
- Finish rate by constructor
- Qualifying vs race pace (grid vs finish scatter with a reference diagonal)

## Engineering notes

Problems found and fixed, because I verified outputs instead of trusting them:

| Problem | Cause | Fix |
|---|---|---|
| Tableau extract had 25,121 rows instead of 26,759 | A `WHERE grid > 0 OR grid IS NULL` filter dropped pit-lane starts, because "no grid slot" is stored as `0`, not `NULL` | Removed the filter and made only `grid_delta` null for those rows |
| Hyper API rejected `grid_delta` | Pandas silently turns an integer column with nulls into floats | Explicit per-value type conversion before insert |
| Rolling form disagreed between SQL and Pandas | Pandas window crossed season boundaries | Group by driver and year |
| Re-running the load failed with a unique violation | Load appended to existing data | `reset_tables()` with `TRUNCATE ... RESTART IDENTITY CASCADE` |
| Imports failed under pytest but worked in notebooks | Different working directories | `pytest.ini` with `pythonpath = .` |

The full day-by-day write-up is in [docs/PROJECT_LOG.md](docs/PROJECT_LOG.md).

## Project structure

```
F1-analytics/
├── data/            raw and processed data (not committed)
├── dashboards/tableau/   Tableau extracts and workbook
├── docs/            website (index.html, data.js), project log, KPI definitions
├── notebooks/       one notebook per pipeline stage
├── sql/
│   ├── ddl/         schema definitions
│   ├── views/       vw_tableau_main
│   └── analytics_queries/
├── src/             extract, transform, load, features, exports
├── tests/           pytest suite
├── pytest.ini
└── requirements.txt
```

## Running it

You need Python 3.12, PostgreSQL and a Kaggle API token.

```powershell
git clone https://github.com/TanushxD/F1-analytics.git
cd F1-analytics
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file (see `.env.example`):

```
KAGGLE_API_TOKEN=
DB_HOST=localhost
DB_PORT=5432
DB_NAME=f1_warehouse
DB_USER=postgres
DB_PASSWORD=
```

Then:

```powershell
# create the database once
psql -U postgres -c "CREATE DATABASE f1_warehouse;"

# 1. download data
python -m src.extract

# 2. clean: run notebooks/02_etl_cleaning.ipynb (Run All)

# 3. create tables, load, add the BI view
psql -U postgres -d f1_warehouse -f sql/ddl/01_dimensions.sql
psql -U postgres -d f1_warehouse -f sql/ddl/02_facts.sql
python -c "from src.load import run_full_load; run_full_load()"
psql -U postgres -d f1_warehouse -f sql/views/vw_tableau_main.sql

# 4. exports
python -m src.tableau_export
python -m src.export_site_data

# tests
pytest
```

## Limitations

- Points are from race results only. Sprint-race points are not included, so season totals are lower than official championship standings.
- The cleaning loop currently lives in a notebook rather than a command-line script.
- The website shows a snapshot exported from the warehouse, not a live database connection.

## Roadmap

- Move the cleaning step into `src/transform.py` and add a single pipeline entry point.
- Add sprint results so totals match official standings.
- Natural-language Text-to-SQL assistant over the warehouse.

## Data credits

Race data from the Kaggle datasets linked above. This is an independent analytics project and is not affiliated with Formula 1 or any team.Dashboard 1 : 
