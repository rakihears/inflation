# Macroeconomic Intelligence & Purchasing Power Dashboard — Architecture & Database Design

This document details the system architecture, data warehousing flow, database schemas, quality control validations, and ingestion pipelines for the Macroeconomic Dashboard.

---

## 🏛️ System Architecture & Data Flow

The platform employs a three-tier data warehousing architecture implemented on top of a local SQLite database (`data/economy.db`). It functions as an automated data engine that fetches raw values, sanitizes them through a validation pipeline, and exposes the verified time-series metrics via a REST API to both the Web Dashboard and the desktop GUI.

```mermaid
flowchart TD
    %% external APIs
    subgraph External Sources
        WB[World Bank API]
        IMF[IMF DataMapper]
        FRED[RBI via FRED API]
        FX[Frankfurter API]
    end

    %% db layers
    subgraph SQLite Database [data/economy.db]
        RAW[(1. raw_series Table)]
        VAL[(2. validated_series Table)]
        ANM[(3. anomalies Table)]
        MNF[(4. sync_manifest Table)]
    end

    %% engine modules
    subgraph Python Backend Engine
        Ingest[data_sources.py Ingestion Engine]
        Rules[validation.py Validation Pipeline]
        APIs[main.py REST API Service]
    end

    %% client UI
    subgraph Client UI [Web Dashboard / GUI]
        Charts[Chart.js Visualizations]
        Calc[INR / USD Purchasing Power Calc]
        Health[System Health Log]
    end

    %% Ingestion Flow
    WB & IMF & FRED & FX -->|HTTPS REST Queries| Ingest
    Ingest -->|Raw records| RAW
    Ingest -->|Log Sync metadata| MNF

    %% Validation Pipeline
    RAW -->|Read series| Rules
    Rules -->|Run YoY outlier & Z-score checks| Rules
    Rules -->|Run Cross-source comparisons| Rules
    Rules -->|Promote valid records| VAL
    Rules -->|Write detected data warnings| ANM

    %% API Consumption
    VAL -->|Query validated data| APIs
    ANM -->|Query quality logs| APIs
    MNF -->|Query sync status| APIs

    %% Frontend Rendering
    APIs -->|JSON data payloads| Charts & Calc
    APIs -->|JSON health status| Health
```

---

## 🗄️ Database Tables Schema (`database.py`)

The SQLite database consists of four key tables:

### 1. `raw_series` (Data Lake)
Stages the raw time-series records immediately after they are fetched from external REST APIs.
- `series_id` (TEXT): The unique identifier of the indicator (e.g., `wb_inflation_rate`).
- `country` (TEXT): ISO 3-letter country code (e.g., `IND`, `USA`).
- `year` (INTEGER): The year of the data point.
- `value` (REAL): The raw numeric value.
- `source` (TEXT): Sourcing details/attribution.
- `fetched_at` (TEXT): UTC ISO timestamp of retrieval.
- *Primary Key*: `(series_id, country, year)`

### 2. `validated_series` (Production Analytics DB)
Stores promoted data that has successfully passed all quality validations. The frontend queries only this table for rendering charts and calculations.
- Same columns as `raw_series`, plus:
- `validation_status` (TEXT): Promotion status (`valid`).
- `validated_at` (TEXT): UTC ISO timestamp of promotion.
- *Primary Key*: `(series_id, country, year)`

### 3. `anomalies` (Quality Assurance Log)
Maintains logs of records flagged by validation rules.
- `series_id` (TEXT), `country` (TEXT), `year` (INTEGER), `value` (REAL).
- `issue_type` (TEXT): Category of the anomaly (`missing_data`, `out_of_bounds`, `invalid_number`, `outlier`, `divergence`).
- `details` (TEXT): Detailed explanation/reason for validation failure.
- `detected_at` (TEXT): Validation run timestamp.
- *Primary Key*: `(series_id, country, year, issue_type)`

### 4. `sync_manifest` (Ingestion Audits)
Audits the background synchronization metadata.
- `dataset_name` (TEXT): Name of the dataset (e.g., `world_bank`).
- `last_synced` (TEXT): ISO timestamp of sync completion.
- `data_hash` (TEXT): SHA256 hash of raw payload for validation.
- `record_count` (INTEGER): Number of ingested records.
- `status` (TEXT): Ingestion status (`success`, `failed`).
- *Primary Key*: `dataset_name`

---

## ⚙️ Ingestion & Promotion Pipeline

### 1. External Ingestion (`data_sources.py`)
Queries external endpoints individually (fetching World Bank, IMF, FRED, and Frankfurter series), stages them directly into `raw_series`, and logs the outcome in `sync_manifest`.

### 2. Quality Pipeline (`validation.py`)
Cleans, runs rules, and promotes the staged records:
- **Completeness check**: Scans chronology for data gaps and logs `missing_data` anomalies.
- **Bounds verification**: Verifies years lie within `[1960, Current Year + 1]` (`out_of_bounds`) and checks for non-numeric/infinite values (`invalid_number`).
- **Z-Score YoY Volatility**: Runs a rolling YoY deviation test. Changes exceeding **3.5 standard deviations** and `>3.0%` absolute shifts on rates/percentages are flagged as `outlier` anomalies.
- **Cross-Source Divergence**: Compares overlapping series from separate organizations (e.g., World Bank vs. IMF inflation rates) and flags divergence values exceeding specified thresholds (`>1.5%` for GDP; `>2.0%` for inflation) as `divergence` anomalies.
- **Promotion**: Promoting clean records directly into `validated_series`.

### 3. Backend API Gateway (`main.py`)
Serves clean analytics, calculates basket values, and delivers JSON feeds to the web dashboard.
