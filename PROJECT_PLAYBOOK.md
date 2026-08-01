# 📘 Project Playbook — India Economic Observatory

> Operational guide for developers, maintainers, and AI agents. Covers how every subsystem works, how to extend the platform, and common operational procedures.

---

## 1. System Topology

```
USER REQUEST
    │
    ▼
┌─────────────────────────────────────────────────────────────────┐
│  main.py (2,633 lines)                                          │
│  ┌─────────────┐ ┌──────────────┐ ┌──────────────────────────┐  │
│  │ Section 1   │ │ Section 2    │ │ Section 3                │  │
│  │ Data Sources│ │ Cache Manager│ │ Background Sync Engine   │  │
│  │ & Parsers   │ │ (in-process) │ │ (hourly check, 24h sync) │  │
│  └──────┬──────┘ └──────┬───────┘ └──────────────────────────┘  │
│         │               │                                        │
│  ┌──────┴──────┐ ┌──────┴───────┐ ┌──────────────────────────┐  │
│  │ Section 4   │ │ Section 5    │ │ Section 6                │  │
│  │ Inflation   │ │ Goods Basket │ │ Charts (Matplotlib)      │  │
│  │ Logic       │ │ Calculations │ │ Hover Tooltips           │  │
│  └─────────────┘ └──────────────┘ └──────────────────────────┘  │
│                                                                  │
│  ┌──────────────────────────────┐ ┌──────────────────────────┐  │
│  │ Section 7                    │ │ Section 8                │  │
│  │ Tkinter Desktop GUI          │ │ FastAPI + Scheduler      │  │
│  │ (Observer Interface)          │ │ (16 REST endpoints)      │  │
│  └──────────────────────────────┘ └──────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
         │                    │                    │
         ▼                    ▼                    ▼
  data_sources.py       data_cache.py         database.py
  (registry +           (versioned JSON       (SQLite schema
   parsers +             cache + SHA-256       + CRUD interface)
   fetchers)             change detection)
                              │
                              ▼
                        validation.py
                        (quality pipeline)
```

---

## 2. How Data Flows — End to End

### 2.1 Initial Launch

```
python main.py web
    │
    ├── Creates FastAPI app on port 8000
    ├── @app.on_event("startup"):
    │   ├── Starts run_scheduler() as daemon thread
    │   └── If DB is empty → kicks off sync_database_and_cache() in background
    ├── Opens browser to http://127.0.0.1:8000
    └── Browser loads dashboard.html from FileResponse
```

### 2.2 Data Sync Flow

```
sync_database_and_cache()
    │
    ├── Step 1: cache_mgr.sync_all()
    │   └── For each dataset in DATA_SOURCES:
    │       ├── fetch_source(name) → HTTP request → parser → records
    │       ├── SHA-256 hash comparison with existing cache
    │       ├── If changed: write to cache/*.json + snapshot to versions/
    │       └── Special: gold_prices_usd triggers gold_prices_inr derivation
    │
    ├── Step 2: Database sync via MACRO_INDICATORS
    │   └── For each indicator:
    │       ├── fetch_source(name) → HTTP request → parser → records
    │       ├── db.insert_raw_records() → raw_series table
    │       └── db.update_sync_manifest() → sync_manifest table
    │
    └── Step 3: run_validation(db)
        ├── For each (series_id, country) in raw_series:
        │   ├── Clear existing anomalies
        │   ├── Check year completeness (flag gaps)
        │   ├── Check bounds [1960, current+1]
        │   ├── Check for NaN/Infinity
        │   ├── Z-score outlier detection (>3.5σ AND >3pp)
        │   └── Promote valid records to validated_series
        └── Cross-source divergence checks (WB vs IMF)
```

### 2.3 Frontend Data Flow

```
Browser loads dashboard.html
    │
    ├── fetch('/api/metadata')
    │   └── Returns: years, indicator_ranges, KPIs
    │       → Populates year sliders, indicator dropdown, KPI cards
    │
    ├── User selects indicator + country + year range
    │   └── fetch('/api/series?...')
    │       → Returns: [{Year, Value, source}, ...]
    │       → Renders Chart.js line chart
    │
    ├── User switches to Basket tab
    │   └── fetch('/api/basket?from_year=X&to_year=Y&amount=Z')
    │       → Returns: {rows: [...], summary: {...}}
    │       → Renders basket comparison cards + inflation summary
    │
    ├── User switches to MF tab
    │   └── fetch('/api/nfo/current')
    │       → Returns: [{SchemeName, Close Date, Objective, ...}, ...]
    │       → Renders NFO cards
    │
    └── User switches to GOI tab
        └── fetch('/api/gov/current/{dataset}')
            → Returns: [{...record data...}, ...]
            → Renders KPI cards + searchable/sortable table
```

---

## 3. Module Responsibilities

### 3.1 `data_sources.py` — The Registry

**Purpose**: Central registry of all data source definitions, parsers, and the fetch engine.

**Key structures**:
- `DATA_SOURCES` (dict, 21 entries) — Legacy cache-based datasets
- `MACRO_INDICATORS` (dict, 17 entries) — Database-synced time series
- `fetch_source(name)` — Universal fetcher that handles:
  - `file://` URLs (local seed files)
  - Multi-country World Bank batch fetching (splits `IND;USA;CHN;...` into individual requests)
  - FRED CSV parsing with short timeout
  - Normal HTTP GET with custom headers and timeouts

**Adding a new data source**:
```python
# In DATA_SOURCES dict:
"new_dataset": {
    "url": "https://api.example.com/data",    # or "url_fn": _my_url_builder,
    "parser": _parse_my_format,                # fn(bytes) → list[dict]
    "description": "Human-readable label",
    "attribution": "Official data provenance",
    "timeout": 15,                             # optional, default 15s
    "headers": {"Accept": "application/json"}, # optional
},
```

### 3.2 `data_cache.py` — Versioned Cache Manager

**Purpose**: Local-first JSON file cache with change detection and version snapshots.

**Key class**: `DataCacheManager`
- `get(name)` — Read from `data/cache/{name}.json` (falls back to `data/{name}.json`)
- `sync_dataset(name)` — Fetch, hash, compare, write if changed, snapshot to `data/versions/{name}/`
- `sync_all()` — Sync every `DATA_SOURCES` entry
- `get_version_history(name)` — List all timestamped snapshots

**Derived datasets**: After `gold_prices_usd` syncs, `_derive_gold_inr()` auto-computes `gold_prices_inr` by multiplying USD/oz × USD/INR rate ÷ 31.1035 (troy oz → grams).

### 3.3 `database.py` — SQLite Interface

**Purpose**: Structured storage for validated economic time-series data.

**4 tables**: `raw_series`, `validated_series`, `anomalies`, `sync_manifest`

All operations use `INSERT ... ON CONFLICT DO UPDATE` (upsert pattern), so re-syncing is idempotent.

### 3.4 `validation.py` — Quality Pipeline

**Purpose**: Runs after every sync. Promotes raw → validated. Flags anomalies.

**5 rules**: Completeness, Bounds, Invalid Numbers, YoY Outlier (Z-score), Cross-Source Divergence.

### 3.5 `basket.py` — Goods Basket Engine

**Purpose**: Defines and prices a 12-item consumer goods basket for purchasing power comparison.

**Pricing strategy** (in priority order):
1. `LOADED_MILESTONES` — Authentic compiled milestone prices from `commodity_milestones.json` (interpolated for non-milestone years)
2. `api_direct` — Direct API prices (gold)
3. `cpi_scaled` — Reference price × CPI(target year) / CPI(reference year)
4. `cpi_extrapolated` — Nearest API year × CPI ratio (fallback)

**12 basket items**: Gold, Food Basket, Petrol, Electricity, Doctor Visit, School Fees, Car, Smartphone, Laptop, Rent, Movie Ticket, Flight.

### 3.6 `dashboard.html` — Web Frontend

**Purpose**: Single 149 KB HTML file containing CSS, JavaScript, and markup for the entire web UI.

**Technology**: Vanilla HTML + CSS + JavaScript + Chart.js (CDN). No frameworks.

**Tab IDs**: `macro`, `basket`, `inflation-hist`, `usd-inr-hist`, `health`, `mf`, `gov`

---

## 4. Common Operations — Cookbook

### Force a full data refresh

```bash
python main.py sync
```
Or via API:
```bash
curl -X POST http://127.0.0.1:8000/api/sync
```

### Add a new World Bank indicator

1. Find the indicator code at https://data.worldbank.org/indicator
2. Add to `MACRO_INDICATORS` in `data_sources.py`:
   ```python
   "wb_new_indicator": {
       "url": f"https://api.worldbank.org/v2/country/{TARGET_COUNTRIES}/indicator/XX.YYY.ZZZ?format=json&per_page=5000",
       "parser": _parse_worldbank_multi,
       "description": "New Indicator Name",
       "attribution": "World Bank (XX.YYY.ZZZ)",
       "type": "worldbank",
       "indicator_id": "XX.YYY.ZZZ"
   },
   ```
3. Add the dropdown option in `dashboard.html` inside the indicator `<select>`.
4. Run `python main.py sync` to populate.

### Add a new GOI dataset

1. Create a seed JSON file at `data/goi_newdata.json`
2. Add a URL builder in `data_sources.py`:
   ```python
   def _goi_newdata_url() -> str:
       base = os.path.dirname(os.path.abspath(__file__))
       path = os.path.join(base, "data", "goi_newdata.json")
       return "file://" + urllib.request.pathname2url(path)
   ```
3. Register in `DATA_SOURCES`:
   ```python
   "goi_newdata": {
       "url_fn": _goi_newdata_url,
       "parser": _parse_json_direct,
       "description": "New GOI Dataset",
       "attribution": "Source Ministry",
   },
   ```
4. Mirror the same in `main.py` `DATA_SOURCES` dict.
5. Add the category entry in the dashboard's `GOV_CATEGORIES` JavaScript object.

### Add a new basket item

1. Add to `BASKET` list in `basket.py`:
   ```python
   {
       "label": "LPG Cylinder",
       "icon": "🔥",
       "category": "Essential",
       "source": "cpi_index",
       "method": "cpi_scaled",
       "ref_year": 2010,
       "ref_price": 345,
       "ref_source": "IOCL LPG domestic cylinder price 2010",
   },
   ```
2. Add milestone prices to `MILESTONES` dict (optional but recommended for accuracy).

### Check data quality anomalies

```bash
curl http://127.0.0.1:8000/api/validation | python -m json.tool
```
Or view the **System Health** tab in the dashboard.

---

## 5. Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| **Single HTML file for dashboard** | No build step, no npm, no framework overhead — loads instantly |
| **Dual storage (JSON + SQLite)** | JSON = fast reads for cache & UI; SQLite = relational queries for validation |
| **No API keys required by default** | World Bank, IMF, Frankfurter, AMFI are all keyless public APIs. FRED uses keyless CSV export. |
| **Consolidated main.py** | Per project rules: single entrypoint, no auxiliary scripts needing separate compilation |
| **Pre-2000 USD/INR hardcoded** | Frankfurter API only goes back to 1999. Pre-2000 rates from RBI historical records. |
| **Local seed files for GOI data** | data.gov.in API requires a key and has rate limits. Seeds provide instant offline demo. |
| **PyInstaller compatibility** | `_MEIPASS` path resolution allows packaging as a standalone `.exe` |

---

## 6. Troubleshooting

| Problem | Solution |
|---------|----------|
| Port 8000 already in use | Kill the existing process: `taskkill /F /PID <pid>` or change port in `main.py` |
| Empty database on first run | Wait 30–60 seconds — the startup auto-seed runs in background |
| Tab clicking doesn't work | Check `dashboard.html` for unclosed `<div>` tags in tab panels |
| IMF API returning empty data | IMF DataMapper has intermittent issues; the system falls back to cached data |
| AMFI NFO returns no schemes | AMFI API may be temporarily down; cached version is served automatically |
| Sync takes too long | FRED uses 5s timeout; World Bank batches by country to avoid single-request timeout |

---

## 7. Testing

Existing test files (can be run with `python -m pytest` or directly):

| File | Tests |
|------|-------|
| `test_apis.py` | Verifies API endpoint connectivity |
| `test_2025_sources.py` | Tests 2025+ data source parsing |
| `test_imf_cpi.py` | IMF CPI data parsing |
| `test_sources2.py` | Additional source validation |
| `test_wb_indicators.py` | World Bank indicator parsing |

> **Note**: These are ad-hoc test scripts. Formalizing into a pytest suite is on the roadmap (R13).

---

*Last updated: 2026-07-12*
