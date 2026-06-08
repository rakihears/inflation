# Implementation Plan — Macroeconomic & Income Statistics Prepare State Expansion

This plan details the expansion of the standalone "prepare state" data collection sub-project to fetch, cache, and version-control critical macroeconomic indicators and income distributions across different employment groups in India from official REST API feeds (World Bank, MoSPI/PLFS, and Labour Bureau/WRRI).

## User Review Required

We are adding both broad macroeconomic indicators and detailed employment-group income statistics to the cache observer system. These will be integrated into:
1. The `DATA_SOURCES` registry in [main.py](file:///d:/Data/inflation/main.py) and [data_sources.py](file:///d:/Data/inflation/data_sources.py).
2. The caching, change-detection, and version-control systems inside [data_cache.py](file:///d:/Data/inflation/data_cache.py).
3. The standalone prepare CLI tool [api_sync.py](file:///d:/Data/inflation/api_sync.py).

## Proposed Choice of Indicators

We will ingest the following new indicators:

### 1. Macroeconomic and National Income Baselines (REST APIs)
*   **gni_per_capita**:
    *   *Source*: World Bank National Accounts (GNI per capita in current LCU - INR)
    *   *Indicator ID*: `NY.GNP.PCAP.CN`
    *   *URL*: `https://api.worldbank.org/v2/country/IN/indicator/NY.GNP.PCAP.CN?format=json&per_page=100`
    *   *Use*: baseline national average per capita income in INR.
*   **broad_money_growth**:
    *   *Source*: World Bank (Broad Money M3 Growth, annual %)
    *   *Indicator ID*: `FM.LBL.BMNY.ZG`
    *   *URL*: `https://api.worldbank.org/v2/country/IN/indicator/FM.LBL.BMNY.ZG?format=json&per_page=100`
    *   *Use*: tracks liquidity expansion driving long-term inflation.

### 2. Income by Primary Employment Groups (MoSPI PLFS)
We will compile average monthly earnings in INR across the three primary categories defined by the **Periodic Labour Force Survey (PLFS)** from 2017 to 2026:
*   **plfs_employment_earnings**:
    *   *Source*: MoSPI, Govt of India (PLFS Annual Reports)
    *   *URL Portal*: [MoSPI Microdata Portal](https://microdata.gov.in/NADA/index.php/home)
    *   *Categories*: `Regular Wage/Salaried`, `Self-Employed`, `Casual Labor`
    *   *Implementation*: Maintained in [data/plfs_employment_earnings.json](file:///d:/Data/inflation/data/plfs_employment_earnings.json) and synced dynamically with SHA-256 change detection and versions snapshot archiving.

### 3. Daily Wage Rates by Occupation (Labour Bureau WRRI)
We will compile average rural daily wage rates in INR for key representative occupations from the **Wage Rates in Rural India (WRRI)** series from 2000 to 2026:
*   **wrri_rural_wages**:
    *   *Source*: Labour Bureau, Ministry of Labour & Employment, Govt of India
    *   *URL Portal*: [Labour Bureau WRRI Portal](https://labourbureau.gov.in)
    *   *Occupations*: `Carpenter`, `Mason` (Non-Agricultural); `Agricultural Laborer`, `Tractor Driver` (Agricultural/Rural)
    *   *Implementation*: Maintained in [data/wrri_rural_wages.json](file:///d:/Data/inflation/data/wrri_rural_wages.json) and synced dynamically with SHA-256 change detection and versions snapshot archiving.

---

## Proposed Changes

### 1. [main.py](file:///d:/Data/inflation/main.py) and [data_sources.py](file:///d:/Data/inflation/data_sources.py) [MODIFY]
*   Register `gni_per_capita` and `broad_money_growth` as active World Bank feeds using `_parse_worldbank_indicator`.
*   Establish data registries for `plfs_employment_earnings` and `wrri_rural_wages` with their respective parsing/mapping structures, pointing to their authentic government portal seeds.

### 2. [data_cache.py](file:///d:/Data/inflation/data_cache.py) [MODIFY]
*   Align the parser, fetcher, and datasets registry to match `main.py` so the standalone preparation step executes identical syncing operations.

---

## Verification Plan

### Automated Verification
*   Compile all scripts: `python -m py_compile main.py data_sources.py data_cache.py api_sync.py` (run internally).
*   Execute a dry run of the prepare step: `python api_sync.py` to verify:
    *   Successful API connection and data download.
    *   Successful creation of new cache files under [data/cache/](file:///d:/Data/inflation/data/cache/) (e.g. `gni_per_capita.json`, `plfs_employment_earnings.json`).
    *   Correct manifest registration in [data/manifest.json](file:///d:/Data/inflation/data/manifest.json).
