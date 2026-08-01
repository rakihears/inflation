# 🇮🇳 India Economic Observatory

> A full-stack macroeconomic intelligence platform for India — from inflation tracking and purchasing-power analysis to mutual fund NFOs and government open data. Runs locally as a FastAPI web dashboard, a Tkinter desktop app, or pure CLI.

---

## Table of Contents

1. [What This Project Does](#what-this-project-does)
2. [Quick Start](#quick-start)
3. [Modes of Operation](#modes-of-operation)
4. [Architecture Overview](#architecture-overview)
5. [Data Sources & Indicators](#data-sources--indicators)
6. [Web Dashboard Tabs](#web-dashboard-tabs)
7. [REST API Reference](#rest-api-reference)
8. [Database Schema](#database-schema)
9. [Data Quality & Validation](#data-quality--validation)
10. [File & Directory Map](#file--directory-map)
11. [Feature Status — Full Registry](#feature-status--full-registry)
12. [Roadmap — Planned / Yet-To-Be-Implemented](#roadmap--planned--yet-to-be-implemented)
13. [Configuration & Environment](#configuration--environment)
14. [Contributing](#contributing)

---

## What This Project Does

The **India Economic Observatory** is a self-contained, offline-first platform that:

- **Tracks India's inflation** using World Bank, IMF, and FRED data, with CPI compounding and cross-source validation
- **Compares purchasing power** across decades using a 12-item goods basket (gold, petrol, rent, food, cars, electronics, etc.)
- **Monitors USD/INR exchange rates** from 1960 to present with YoY depreciation analysis
- **Tracks central bank policy rates** — RBI Repo Rate, US Fed Funds Rate, ECB Deposit Rate
- **Lists active Mutual Fund NFOs** from AMFI with scheme details, open/close dates, and SID document links
- **Aggregates Government of India open data** across 7 categories — Census, RBI DBIE, Agmarknet, IMD Weather, MoRTH Transport, ABDM Health, UDISE Education
- **Compares macro indicators globally** — GDP, inflation, population, exports, unemployment, debt across IND, USA, CHN, JPN, DEU, GBR, WLD
- **Auto-syncs daily** with a built-in background scheduler, version-tracking, and change-detection engine

All data is sourced **exclusively from authentic, official public APIs** — no scraped or unofficial data.

---

## Quick Start

### Prerequisites

- **Python 3.10+**
- **pip packages**: `fastapi`, `uvicorn`, `matplotlib`

```bash
pip install fastapi uvicorn matplotlib
```

### Launch the Web Dashboard (Recommended)

```bash
python main.py web
```

Opens `http://127.0.0.1:8000` in your browser automatically.

### Other Commands

```bash
python main.py              # Default: starts web server
python main.py gui          # Legacy Tkinter desktop app
python main.py sync         # Force-sync all data sources from APIs
python main.py basket 2000 2024  # CLI: compare goods basket prices
python main.py convert 10000 2000 2024  # CLI: CPI inflation compounding
```

---

## Modes of Operation

| Mode | Command | Description |
|------|---------|-------------|
| **Web Dashboard** | `python main.py web` | FastAPI + Chart.js interactive dashboard (default) |
| **Desktop GUI** | `python main.py gui` | Tkinter desktop app with Matplotlib charts |
| **CLI – Basket** | `python main.py basket <from> <to>` | Compare goods basket prices between two years |
| **CLI – Convert** | `python main.py convert <amount> <from> <to>` | CPI-based inflation compounding calculator |
| **CLI – Sync** | `python main.py sync` | Force data sync from all REST APIs |

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                        EXTERNAL DATA SOURCES                        │
│  World Bank API │ IMF DataMapper │ FRED (CSV) │ Frankfurter │ AMFI  │
└────────┬──────────────┬──────────────┬──────────────┬───────────────┘
         │              │              │              │
         ▼              ▼              ▼              ▼
┌─────────────────────────────────────────────────────────────────────┐
│                   INGESTION ENGINE (data_sources.py)                 │
│  22 registered DATA_SOURCES  │  17 MACRO_INDICATORS                 │
│  Custom parsers per source   │  Multi-country fetching              │
└────────┬──────────────────────────────┬─────────────────────────────┘
         │                              │
         ▼                              ▼
┌──────────────────────┐    ┌──────────────────────────────┐
│  JSON File Cache     │    │  SQLite DB (economy.db)      │
│  (data/cache/*.json) │    │  raw_series → validation →   │
│  Version snapshots   │    │  validated_series + anomalies │
│  (data/versions/)    │    │  + sync_manifest             │
└────────┬─────────────┘    └──────────────┬───────────────┘
         │                                 │
         ▼                                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    FASTAPI BACKEND (main.py)                        │
│  16 REST endpoints  │  Background scheduler  │  Auto-seed on start  │
└────────┬──────────────────────────┬─────────────────────────────────┘
         │                          │
         ▼                          ▼
┌────────────────────┐    ┌────────────────────────────┐
│  Web Dashboard     │    │  Tkinter Desktop GUI       │
│  (dashboard.html)  │    │  (Matplotlib charts)       │
│  Chart.js + CSS    │    │  Legacy desktop interface   │
│  7 navigation tabs │    │                            │
└────────────────────┘    └────────────────────────────┘
```

### Key Design Principles

1. **Offline-first**: All data cached locally; works without internet after first sync
2. **Dual storage**: JSON file cache (fast reads, version history) + SQLite (relational queries, validation)
3. **Auto-sync**: Background scheduler checks data freshness hourly; syncs every 24 hours
4. **Change detection**: SHA-256 hashing — only writes snapshots when data actually changes
5. **Cross-source validation**: Compares World Bank vs IMF data to flag discrepancies
6. **PyInstaller compatible**: Resolves paths for `_MEIPASS` bundled executables

---

## Data Sources & Indicators

### Legacy Cache Sources (`DATA_SOURCES` — 21 datasets)

These are fetched, parsed, and stored as JSON files in `data/cache/`:

| Dataset Key | Description | Source API | Coverage |
|-------------|-------------|------------|----------|
| `inflation_rates` | India CPI Inflation Rate (annual %) | World Bank `FP.CPI.TOTL.ZG` | 1960–present |
| `imf_weo_inflation` | India CPI Inflation — IMF estimates | IMF DataMapper `PCPIPCH` | 1980–2029 |
| `cpi_index` | India CPI Total Index (2010=100) | World Bank `FP.CPI.TOTL` | 1960–present |
| `usd_inr_rates` | USD/INR Annual Avg Exchange Rate | Frankfurter API + pre-2000 reference | 1960–present |
| `usd_inr_latest` | USD/INR Live Rate | Frankfurter `/latest` | Today |
| `gold_prices_usd` | Gold Price Monthly (USD/troy oz) | GitHub datasets/gold-prices (LBMA) | 1950–present |
| `food_prod_index` | India Food Production Index | World Bank `AG.PRD.FOOD.XD` | 1961–present |
| `health_expenditure` | India Health Expenditure per Capita (USD) | World Bank `SH.XPD.CHEX.PC.CD` | 2000–present |
| `energy_use` | India Energy Use per Capita (kg oil eq.) | World Bank `EG.USE.PCAP.KG.OE` | 1971–present |
| `gni_per_capita` | India GNI per Capita (current INR) | World Bank `NY.GNP.PCAP.CN` | 1962–present |
| `broad_money_growth` | India Broad Money M3 Growth (annual %) | World Bank `FM.LBL.BMNY.ZG` | 1960–present |
| `plfs_employment_earnings` | Avg Monthly Earnings by Employment Group | MoSPI PLFS Reports (local seed) | Survey rounds |
| `wrri_rural_wages` | Avg Daily Wage Rates for Rural Occupations | Labour Bureau WRRI (local seed) | Survey rounds |
| `amfi_nfo` | Active Mutual Fund NFOs | AMFI India Next.js API | Live |
| `goi_census` | Census Demographics Data | Registrar General India (local seed) | 2011 Census |
| `goi_rbi_dbie` | RBI Database on Indian Economy | RBI (local seed) | State-level |
| `goi_agmarknet` | Agriculture Mandi Commodity Prices | Agmarknet, Min. of Agriculture (local seed) | State-level |
| `goi_imd_weather` | IMD Temperature & Rainfall Stats | IMD (local seed) | Regional |
| `goi_morth_transport` | MoRTH EV Registration Data | Vahan Dashboard (local seed) | State-level |
| `goi_abdm_health` | ABDM HMIS Healthcare Resources | NHA / ABDM (local seed) | State-level |
| `goi_udise_education` | UDISE+ School Education Metrics | Min. of Education (local seed) | State-level |

### Database-Level Macro Indicators (`MACRO_INDICATORS` — 17 series)

These are fetched, validated, and stored in SQLite for 7 countries (IND, USA, CHN, JPN, DEU, GBR, WLD):

| Series Key | Description | Source |
|------------|-------------|--------|
| `wb_gdp_current_usd` | GDP (current USD) | World Bank |
| `wb_gdp_growth_annual` | GDP Growth (annual %) | World Bank |
| `wb_inflation_rate` | CPI Inflation Rate (annual %) | World Bank |
| `wb_population_total` | Population (total) | World Bank |
| `wb_exports_pct_gdp` | Exports of Goods & Services (% of GDP) | World Bank |
| `wb_food_production_index` | Food Production Index | World Bank |
| `imf_inflation_rate` | CPI Inflation — IMF estimates | IMF DataMapper |
| `imf_gdp_growth_annual` | Real GDP Growth — IMF estimates | IMF DataMapper |
| `imf_unemployment_rate` | Unemployment Rate (%) | IMF DataMapper |
| `imf_gov_debt_pct_gdp` | Government Gross Debt (% of GDP) | IMF DataMapper |
| `fred_us_cpi` | US CPI Urban Consumers (Index) | FRED / BLS |
| `fred_us_funds_rate` | US Effective Federal Funds Rate (%) | FRED / NY Fed |
| `fred_in_repo_rate` | India Policy Repo Rate (%) | FRED / RBI |
| `fred_eu_deposit_rate` | ECB Deposit Facility Rate (%) | FRED / ECB |
| `fred_in_money_supply` | India M3 Broad Money (Index 2015=100) | FRED / OECD |
| `fred_in_household_credit` | India Credit to Households (% of GDP) | FRED / BIS |

### Derived / Computed Datasets

| Dataset | How It's Computed |
|---------|-------------------|
| `gold_prices_inr` | Gold USD/oz × USD/INR rate → INR/gram |
| Merged Inflation | World Bank primary + IMF WEO gap-fill (2025+) |
| Extended CPI Index | Forward-projected using merged inflation rates |

---

## Web Dashboard Tabs

The web UI at `http://127.0.0.1:8000` has **7 main tabs** in a sidebar navigation:

### Section 1: Macro Economics
| Tab | Features |
|-----|----------|
| **📊 Macro Economics** | Interactive Chart.js line chart · Country selector (IND/USA/CHN/JPN/DEU/GBR/WLD) · Indicator dropdown (GDP, Inflation, Population, Exports, Food Prod, Unemployment, Debt, Policy Rate, Money Supply, Household Credit) · Dual-range year slider · Top KPI cards (India Inflation, US Inflation, India GDP Growth, RBI Repo Rate, USD/INR Depreciation) |
| **🛒 Goods Basket** | 12-item basket comparison across two years · INR price change + % · USD-held value calculation · "Would need ₹X" inflation compounding · Color-coded KPI cards (red/green) |
| **📈 Inflation History** | Annual inflation bar chart · Color-coded bars (red >6%, orange >4%, green ≤4%) · Dual year-range slider |
| **💱 USD/INR History** | Annual exchange rate bars · Depreciation/appreciation color coding · 1960–present coverage |
| **🩺 System Health** | Sync manifest status per dataset · Data quality anomaly log · Last-synced timestamps |

### Section 2: Mutual Funds
| Tab | Features |
|-----|----------|
| **📋 Mutual Funds (NFO)** | Live NFO cards from AMFI · Open Date + Close Date · Scheme category/type · Scrollable Objective text · Min Subscription · Load Structure · Clickable PDF SID links · Version history dropdown · Force Sync button |

### Section 3: Government Data (GOI)
| Tab | Features |
|-----|----------|
| **🏛️ Government Data** | Two-column layout: left sub-nav + right data pane · 7 data categories (Demographics, Economy, Agriculture, Weather, Transport, Health, Education) · KPI summary cards per category · Searchable tables with column sorting · Version history dropdown · Force Sync per dataset · State Open Data Portals index (TN, Karnataka, Maharashtra, Gujarat, Kerala, Telangana) |

---

## REST API Reference

Base URL: `http://127.0.0.1:8000`

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Serve the web dashboard HTML |
| `GET` | `/api/metadata` | Years, indicator ranges, KPI summary |
| `GET` | `/api/series?country=IND&indicator=wb_inflation_rate&start_year=2000&end_year=2024` | Time-series data for any indicator/country |
| `GET` | `/api/basket?from_year=2000&to_year=2024&amount=10000` | Goods basket comparison with inflation summary |
| `GET` | `/api/inflation-history?start_year=2000&end_year=2024` | Annual inflation rate history |
| `GET` | `/api/usd-inr-history?start_year=2000&end_year=2024` | Annual USD/INR rate history |
| `GET` | `/api/kpis?year=2024` | KPI snapshot for a specific year |
| `GET` | `/api/validation` | Sync manifest + quality anomalies |
| `GET` | `/api/nfo/current` | Current AMFI NFO listings |
| `GET` | `/api/nfo/versions` | NFO version history (snapshots) |
| `GET` | `/api/nfo/version/{file}` | Specific NFO snapshot |
| `GET` | `/api/gov/current/{dataset}` | Current GOI dataset records |
| `GET` | `/api/gov/versions/{dataset}` | GOI dataset version history |
| `GET` | `/api/gov/version/{dataset}/{file}` | Specific GOI dataset snapshot |
| `POST` | `/api/gov/sync/{dataset}` | Force-sync a GOI dataset |
| `POST` | `/api/sync` | Force-sync all data sources + database |

---

## Database Schema

SQLite database at `data/economy.db` with 4 tables:

| Table | Purpose | Primary Key |
|-------|---------|-------------|
| `raw_series` | Staging area for raw API data (Data Lake) | `(series_id, country, year)` |
| `validated_series` | Production analytics — only validated data | `(series_id, country, year)` |
| `anomalies` | Quality flags (outliers, gaps, divergences) | `(series_id, country, year, issue_type)` |
| `sync_manifest` | Sync audit trail (timestamps, hashes, counts) | `dataset_name` |

See [docs/architecture.md](docs/architecture.md) for full schema details and data flow diagrams.

---

## Data Quality & Validation

The validation pipeline (`validation.py`) runs automatically after every sync:

| Check | Rule | Threshold |
|-------|------|-----------|
| **Completeness** | Detects year gaps in time series | Any missing year flagged |
| **Bounds** | Year must be in `[1960, current+1]` | Out-of-bounds flagged |
| **Invalid Numbers** | Catches NaN / Infinity values | Any NaN/Inf flagged |
| **YoY Outlier** | Z-score on year-over-year change | Z > 3.5 AND change > 3.0 pp |
| **Cross-Source Divergence** | World Bank vs IMF comparison | Inflation > 2.0 pp, GDP > 1.5 pp |

Anomalies are logged to the `anomalies` table and displayed in the **System Health** tab.

---

## File & Directory Map

```
d:\Data\inflation\
│
├── main.py                     # 2,633 lines — Consolidated entrypoint
│                                 (data sources, cache, sync, inflation logic,
│                                  basket calc, charts, Tkinter GUI, FastAPI)
│
├── data_sources.py             # 871 lines — API registry, parsers, fetchers
│                                 (DATA_SOURCES + MACRO_INDICATORS + merge helpers)
│
├── data_cache.py               # 439 lines — Versioned cache manager
│                                 (sync, hash, snapshot, version tracking)
│
├── database.py                 # 216 lines — SQLite schema & interface
│                                 (raw_series, validated_series, anomalies, manifest)
│
├── validation.py               # 159 lines — Data quality validation engine
│                                 (completeness, bounds, outlier, cross-source)
│
├── basket.py                   # 437 lines — Goods basket definitions & pricing
│                                 (12 items, milestone prices, CPI scaling)
│
├── charts.py                   # 14,477 bytes — Matplotlib chart rendering (GUI)
│
├── inflation.py                # 2,977 bytes — CPI inflation compounding logic
│
├── compute_fx_change.py        # 2,395 bytes — FX year-over-year change calc
│
├── api_sync.py                 # 1,913 bytes — Legacy sync script
│
├── data/
│   ├── dashboard.html          # 149 KB — Single-file web dashboard (HTML+CSS+JS)
│   ├── economy.db              # SQLite database (raw + validated + anomalies)
│   ├── manifest.json           # Cache sync manifest
│   ├── commodity_milestones.json  # Authenticated historical retail prices
│   ├── goi_*.json              # 7 GOI seed data files
│   ├── plfs_employment_earnings.json  # PLFS earnings seed
│   ├── wrri_rural_wages.json   # Rural wages seed
│   ├── cache/                  # Active JSON cache files (16 datasets)
│   └── versions/               # Timestamped snapshots of changed datasets
│
├── docs/
│   ├── architecture.md         # System architecture & DB design
│   ├── implementation_plan.md  # Implementation plan
│   ├── walkthrough.md          # Development walkthrough
│   └── task.md                 # Task checklist
│
├── scripts/
│   ├── search_logs.py          # Log search utility
│   └── update_nfo_readme.py    # NFO readme generator
│
├── inflation_basiclocal/       # Archived baseline copy of the project
│
├── NFOReadMe.md                # Auto-generated NFO listings markdown
├── .gitignore
└── README.md                   # ← You are here
```

---

## Feature Status — Full Registry

### ✅ Implemented & Working

| # | Feature | Status | Where |
|---|---------|--------|-------|
| 1 | India CPI Inflation tracking (World Bank + IMF merged) | ✅ Done | `data_sources.py`, `main.py` |
| 2 | CPI Index with forward projection | ✅ Done | `data_sources.py` merge helpers |
| 3 | USD/INR exchange rate history (1960–present) | ✅ Done | Frankfurter API + pre-2000 reference |
| 4 | USD/INR live rate | ✅ Done | Frankfurter `/latest` |
| 5 | Gold prices (USD monthly → yearly avg → INR/gram derived) | ✅ Done | LBMA via GitHub + Frankfurter FX |
| 6 | 12-item goods basket with CPI-scaled pricing | ✅ Done | `basket.py` |
| 7 | Inflation compounding calculator (CLI + API) | ✅ Done | `main.py` Section 4 |
| 8 | Multi-country macro indicators (7 countries × 6 WB series) | ✅ Done | `MACRO_INDICATORS` |
| 9 | IMF WEO indicators (inflation, GDP, unemployment, debt) | ✅ Done | `MACRO_INDICATORS` |
| 10 | FRED indicators (US CPI, Fed Funds, RBI Repo, ECB Rate, M3, Credit) | ✅ Done | `MACRO_INDICATORS` |
| 11 | Central bank policy rate comparison (IND/USA/DEU) | ✅ Done | Unified `policy_rate` routing |
| 12 | SQLite database with raw + validated + anomaly tables | ✅ Done | `database.py` |
| 13 | Data quality validation pipeline | ✅ Done | `validation.py` |
| 14 | Cross-source divergence checks (WB vs IMF) | ✅ Done | `validation.py` |
| 15 | Versioned JSON cache with SHA-256 change detection | ✅ Done | `data_cache.py` |
| 16 | Background auto-sync scheduler (24-hour cycle) | ✅ Done | `main.py` `run_scheduler()` |
| 17 | Auto-seed on first startup | ✅ Done | `main.py` `startup_event()` |
| 18 | FastAPI REST API (16 endpoints) | ✅ Done | `main.py` Section 8 |
| 19 | Web dashboard — Macro Economics tab | ✅ Done | `dashboard.html` |
| 20 | Web dashboard — Goods Basket tab | ✅ Done | `dashboard.html` |
| 21 | Web dashboard — Inflation History tab | ✅ Done | `dashboard.html` |
| 22 | Web dashboard — USD/INR History tab | ✅ Done | `dashboard.html` |
| 23 | Web dashboard — System Health tab | ✅ Done | `dashboard.html` |
| 24 | Web dashboard — Mutual Funds NFO tab | ✅ Done | `dashboard.html` |
| 25 | AMFI NFO scraper (recursive scheme details) | ✅ Done | `data_sources.py` |
| 26 | Web dashboard — GOI Observatory tab (7 categories) | ✅ Done | `dashboard.html` |
| 27 | GOI data seeds (Census, RBI, Agmarknet, IMD, MoRTH, ABDM, UDISE) | ✅ Done | `data/goi_*.json` |
| 28 | State Open Data Portals index | ✅ Done | `dashboard.html` GOI tab |
| 29 | PLFS Employment Earnings data | ✅ Done | `data/plfs_employment_earnings.json` |
| 30 | WRRI Rural Wages data | ✅ Done | `data/wrri_rural_wages.json` |
| 31 | Tkinter desktop GUI (legacy) | ✅ Done | `main.py` Section 7 |
| 32 | Matplotlib charts (bar charts, tooltips, dark mode) | ✅ Done | `main.py` Section 6 |
| 33 | CLI basket comparison | ✅ Done | `main.py` argparse |
| 34 | CLI inflation converter | ✅ Done | `main.py` argparse |
| 35 | PyInstaller-compatible path resolution | ✅ Done | `main.py` `_MEIPASS` handling |

---

## Roadmap — Planned / Yet-To-Be-Implemented

### 🔴 High Priority — Data Source Upgrades

| # | Feature | Description | Complexity |
|---|---------|-------------|------------|
| R1 | **Live Data.gov.in API integration** | Replace local GOI seed JSON files with real-time API calls to `api.data.gov.in` using resource IDs. Requires a free API key. | Medium |
| R2 | **RBI DBIE live API** | Connect directly to RBI's Database on Indian Economy for live state-level banking/economic data | Medium |
| R3 | **NITI Aayog SDG indicators** | Integrate SDG India Index data from NITI Aayog for state-level sustainable development tracking | Medium |
| R4 | **Census 2021+ data** | When released, integrate the latest Census data replacing the 2011 baseline | Low |

### 🟡 Medium Priority — Dashboard Enhancements

| # | Feature | Description | Complexity |
|---|---------|-------------|------------|
| R5 | **Interactive charts in GOI tab** | Add Chart.js visualizations for GOI datasets (bar charts, line trends per state) | Medium |
| R6 | **State-level comparison view** | Side-by-side comparison of two states across GOI indicators | Medium |
| R7 | **Export to CSV/Excel** | Download button on any table or chart view | Low |
| R8 | **Dark/Light theme toggle** | User-selectable theme (currently dark only) | Low |
| R9 | **NFO alerts/notifications** | Track NFO close dates and alert when nearing expiry | Medium |
| R10 | **Responsive mobile layout** | Optimize dashboard for tablet/phone screens | Medium |
| R11 | **Year-over-year animated transitions** | Animate chart transitions when year range changes | Low |

### 🟢 Low Priority — Infrastructure

| # | Feature | Description | Complexity |
|---|---------|-------------|------------|
| R12 | **Docker containerization** | Dockerfile + compose for one-command deployment | Low |
| R13 | **Test suite** | Formalize existing test files into pytest-based CI suite | Medium |
| R14 | **API key management** | Secure vault for Data.gov.in and other API keys | Low |
| R15 | **Historical NFO archive** | Persist all past NFO listings for trend analysis | Low |
| R16 | **Multi-user support** | Auth layer for shared deployment | High |
| R17 | **PLFS/WRRI live API** | Replace seed files with real-time MoSPI/Labour Bureau feeds when available | Medium |
| R18 | **Gold INR chart in dashboard** | Dedicated gold price history visualization tab | Low |
| R19 | **Commodity prices (oil, steel, etc.)** | Expand basket beyond gold to more commodities | Medium |
| R20 | **PDF report generation** | Auto-generate printable economic reports from current data | High |

---

## Configuration & Environment

### Environment Variables (Optional)

| Variable | Description | Default |
|----------|-------------|---------|
| `DATA_GOV_IN_API_KEY` | API key for data.gov.in (for future R1) | Not set |
| `FRED_API_KEY` | FRED API key (not needed — uses keyless CSV endpoint) | Not set |

### Ports

| Service | Port | Configurable |
|---------|------|-------------|
| FastAPI Web Server | `8000` | Edit `uvicorn.run()` in `main.py` |

### Sync Schedule

- **Auto-sync interval**: Every 24 hours (configurable in `run_scheduler()`)
- **Staleness check**: Every 1 hour
- **Trigger manually**: `POST /api/sync` or `python main.py sync`

---

## Contributing

1. Follow the rules in [`.agents/workflows/rules.md`](.agents/workflows/rules.md)
2. All data sources must come from **authentic, official public APIs** with attribution
3. All changes go through `main.py` — no separate auxiliary scripts requiring compilation
4. Deliver **ready-to-run** code — no manual steps required by the user
5. Test and verify internally before delivery

---

*Built with ❤️ for understanding India's economic landscape.*
