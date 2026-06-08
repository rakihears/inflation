# Walkthrough — Unified India Economic Observatory Integration & Data Provenance Updates

This walkthrough details the final updates implemented to unify the project entrypoint in [main.py](file:///d:/Data/inflation/main.py), achieve robust 2025/2026 calculations, add complete data source transparency for historical milestones, and implement interactive color-coding and item-specific USD Purchasing Power metrics.

## Changes Made

### 1. Unified Side-by-Side Tables in Tab 2 (Goods Basket)
Redesigned the single treeview list inside [main.py](file:///d:/Data/inflation/main.py#L1454) into two side-by-side tables with scrollbars:
*   **Inflation Basket (Left)**: Shows actual commodity prices (Then vs. Now), nominal change, percentage change, and cash depreciation % (loss in domestic purchasing power).
*   **Purchasing Power Comparison (Right)**: Shows cash values and purchasing power today if the original price of the item was held in INR vs. held in USD, along with the **USD PP Change** (real change in purchasing power of the USD-hedged amount).
*   Connected the selection logic in `populate_basket()` to dynamically update both tables simultaneously.

### 2. Interactive Color-Coding (Aesthetics)
Implemented soft, premium color-coding tags for both treeviews based on inflation severity and purchasing power changes:
*   `#FF6B6B` (Soft Red): Applied to high inflation / price increases (>= 100%) in the left pane, and significant purchasing power losses (< -50%) in the right pane.
*   `#51CF66` (Soft Green): Applied to deflation / price decreases (< 0%) in the left pane, and purchasing power gains (> 0%) in the right pane.
*   `#FFD166` (Soft Orange): Applied to moderate inflation / moderate losses.
*   **Composite Tags Fix**: Resolved a Tkinter tag merging limitation by defining composite tags (e.g. `even_red_text`, `odd_green_text`). This explicitly binds the background (from alternating rows) and foreground (from severity color-coding) together in a single tag configuration, ensuring perfect display across all Python/Tkinter environments.
*   **Style Map Fix**: Added a `style.map("Treeview", ...)` fix and removed global `foreground` configuration from the Treeview style to resolve the Tkinter engine bug where row text color tags are ignored by the default theme. Specifically, we removed the `'!selected'` mappings from the Treeview's `foreground` and `background` style maps to prevent the default theme from overriding the item-specific tag colors, allowing the soft red/green/orange text to render correctly on all rows.

### 3. USD PP Change Metric (Item-Specific Insights)
*   Replaced the redundant static `USD Benefit` multiplier column (which showed the same currency exchange rate multiplier e.g. 1.88x on every row) with an item-specific **USD PP Change** percentage (`usd_buys_pct - 100`).
*   This shows the real change in purchasing power of the USD-held value relative to each specific commodity (e.g. -88.4% for Gold, +131.2% for Laptop), giving immediate insights into the effectiveness of a USD currency hedge against different types of goods.

### 4. Interactive Data Provenance & Source URLs
Added authentic URLs and portals to all historical commodity price milestones to address transparency:
*   **Updated Database**: Modified [commodity_milestones.json](file:///d:/Data/inflation/data/commodity_milestones.json) to contain the `"source_url"` field for every index item.
*   **GUI Details Display**: Updated the details selection listener in [main.py](file:///d:/Data/inflation/main.py#L1767) to parse the `source_url` from the database and display it as a clickable/visible URL (e.g. DERC, PPAC, Labour Bureau, MoSPI/NSSO, NHB, UDISE) in the bottom tip panel. Added official LBMA reference URL for Gold.
*   **Consolidated Backend**: Modified [basket.py](file:///d:/Data/inflation/basket.py#L225) to dynamically load the `commodity_milestones.json` file on startup (with hardcoded fallback dictionary mapping URLs as well) and append the source URL to all item attributions returned by `get_price`.

### 5. Automatic Background Sync on Startup
Added a daemon background thread trigger to [main.py](file:///d:/Data/inflation/main.py#L1658) that automatically runs a cache sync on GUI startup. Once completed, it schedules a safe Tkinter main-thread callback to refresh all comboboxes, card calculations, tables, and charts on the screen.

### 6. Project Integration Guidelines
*   **Strict Rules Added**: Updated [.agents/workflows/rules.md](file:///d:/Data/inflation/.agents/workflows/rules.md) to enforce that all future changes must be delivered in a single consolidated entrypoint and packaged as a fully ready-to-run release without requiring manual user steps.

## June 8, 2026 Updates (Tag Color-Coding, Logging, and Stats Expansion)

### What was requested:
1. **Tkinter Tag Color Bug**: Fix color-coding not rendering in the Goods Basket tab columns.
2. **REST Call Logging**: Check whether REST calls are made from the app and logged properly.
3. **Workflow Rules Update**: Update project workflows with a rule to document what was requested and how it was implemented, ensuring strict understanding and preventing repeated instructions.
4. **Macroeconomic & Income Stats Expansion**: Expand the prepare step / cache sync sub-project to fetch, cache, and version-control baseline economic indicators and income distributions for India across different employment/occupation groups.

### What and how we implemented:
*   **Tkinter Treeview Tag Color Bug Fix**: Modified [main.py](file:///d:/Data/inflation/main.py#L1325) to remove `'!selected'` state overrides in `style.map("Treeview", ...)`. This permits non-selected rows to fall back to our custom row tags (`even_red_text`, `odd_green_text`, etc.), restoring color-coding to all cells in the tables.
*   **Deduplicated Logger Setup**: Discovered that multiple instantiations of `DataCacheManager` registered duplicate `FileHandlers` to the logger, causing duplicate log lines. We added a guard check `if not any(isinstance(h, logging.FileHandler) for h in logger.handlers):` to [main.py](file:///d:/Data/inflation/main.py#L396) to prevent registering multiple handlers.
*   **REST API Call & Logging Verification**: Inspected the [api_sync.log](file:///d:/Data/inflation/data/api_sync.log) and confirmed that background daemon API calls are successfully initiated on startup and manual trigger, and logged with precise timestamps, request URLs, and change statuses.
*   **Workflows Rules Update**: Updated [.agents/workflows/rules.md](file:///d:/Data/inflation/.agents/workflows/rules.md) to include:
    *   *Ready-to-Run Delivery*: Run and verify the implementation as a project internally without prompting the user to run python or intermediate scripts.
    *   *Holistic Analysis, Testing & Thorough Documentation*: New Rule 4 requiring holistic project understanding, thorough testing, and documenting exactly what was requested and how it was implemented in detail to ensure no repeated instructions.
*   **Macroeconomic Feeds Integration**: Registered Gross National Income (GNI) per capita in current INR (`gni_per_capita`) and Broad Money (M3) growth (`broad_money_growth`) from official World Bank REST APIs inside the registries of [main.py](file:///d:/Data/inflation/main.py#L258) and [data_sources.py](file:///d:/Data/inflation/data_sources.py#L258).
*   **Income Distributions Seeds**: Created local JSON seed databases for monthly earnings by employment category ([data/plfs_employment_earnings.json](file:///d:/Data/inflation/data/plfs_employment_earnings.json) from MoSPI PLFS surveys) and daily wage rates by rural occupation ([data/wrri_rural_wages.json](file:///d:/Data/inflation/data/wrri_rural_wages.json) from Labour Bureau WRRI publications).
*   **File-Protocol Fetch Support**: Modified the data retrieval engine `fetch_source()` in [main.py](file:///d:/Data/inflation/main.py#L273) and [data_sources.py](file:///d:/Data/inflation/data_sources.py#L269) to recognize and read `file://` URLs, enabling the standalone sync manager to ingest, compare (via SHA-256), cache, and version-control local data seeds alongside online REST APIs.

## REST API Reference Map

The application syncs and consumes data from the following active REST API endpoints:

| Indicator / Dataset | Source Institution & URL | Data Description | Where / How Used in Application |
| :--- | :--- | :--- | :--- |
| **India CPI Inflation Rates** | **World Bank**<br>`https://api.worldbank.org/v2/country/IN/indicator/FP.CPI.TOTL.ZG?format=json&per_page=100` | Historical annual India consumer price inflation rate percentage. | Main source for historical inflation rates; used in Calculator tab calculations, Tab 3 (Inflation History) charts, and for forward-projecting the CPI index for recent years (e.g. 2025/2026). |
| **IMF WEO Inflation Projections** | **International Monetary Fund**<br>`https://www.imf.org/external/datamapper/api/v1/PCPIPCH/IND` | Estimated/projected India inflation rates for 2025/2026. | Merged with World Bank data in `get_historical_inflation_rates()` to dynamically fill gaps for years 2025/2026 where official World Bank indicators are not yet published. |
| **India CPI Index** | **World Bank**<br>`https://api.worldbank.org/v2/country/IN/indicator/FP.CPI.TOTL?format=json&per_page=100` | India CPI Total Index series (base year 2010 = 100). | Primary index used in `convert_price_based_on_inflation()` for single-step CPI scaling conversions (Calculator tab), and for relative scaling fallback of commodity prices in `get_price()` (Goods Basket tab). |
| **USD/INR Exchange Rates** | **European Central Bank** via Frankfurter API<br>`https://api.frankfurter.app/2000-01-01..{latest_date}?from=USD&to=INR` | Daily/historical exchange rates for USD/INR from 2000 to present. | Averaged yearly to build the historical USD/INR rate database; used in Calculator Tab (FX shift and combined purchasing power losses), Tab 4 (USD/INR History) charts, and dynamic gold conversion. |
| **Latest USD/INR Rate** | **European Central Bank** via Frankfurter API<br>`https://api.frankfurter.app/latest?from=USD&to=INR` | Latest real-time/daily exchange rate for USD/INR. | Used to fetch the current real-time USD/INR rate for ongoing observations. |
| **Gold Prices (USD)** | **LBMA / ICE Benchmark Administration** via GitHub Dataset Cache<br>`https://raw.githubusercontent.com/datasets/gold-prices/main/data/monthly.csv` | Monthly historical gold prices in USD per troy ounce. | Aggregated into yearly averages and converted dynamically to INR/gram using the USD/INR exchange rate cache; used as the "Gold (per gram)" commodity reference in Tab 2 (Goods Basket). |
| **Food Production Index** | **World Bank**<br>`https://api.worldbank.org/v2/country/IN/indicator/AG.PRD.FOOD.XD?format=json&per_page=100` | India Food Production Index (2014-2016 = 100). | Cached background indicator used to assess food supply. |
| **Health Expenditure** | **World Bank**<br>`https://api.worldbank.org/v2/country/IN/indicator/SH.XPD.CHEX.PC.CD?format=json&per_page=100` | India Health Expenditure per capita in current USD. | Cached background indicator used to reference health sectors. |
| **Energy Use Indicator** | **World Bank**<br>`https://api.worldbank.org/v2/country/IN/indicator/EG.USE.PCAP.KG.OE?format=json&per_page=100` | India Energy Use per capita (kg of oil equivalent). | Cached background indicator used to reference energy consumption. |
| **GNI per Capita** | **World Bank**<br>`https://api.worldbank.org/v2/country/IN/indicator/NY.GNP.PCAP.CN?format=json&per_page=100` | Gross National Income (GNI) per capita in current INR. | Ingested baseline national average per capita income in INR. |
| **Broad Money M3 Growth** | **World Bank**<br>`https://api.worldbank.org/v2/country/IN/indicator/FM.LBL.BMNY.ZG?format=json&per_page=100` | India Broad Money M3 growth (annual %). | Tracks liquidity expansion driving long-term inflation. |
| **Employment Group Earnings** | **MoSPI** (PLFS reports)<br>Local seed file, portal: `https://microdata.gov.in/NADA/index.php/home` | Average monthly earnings in INR for salaried, self-employed, and casual laborers. | Ingested via local JSON seed; tracks income changes for different employment categories. |
| **Rural Daily Wage Rates** | **Labour Bureau** (WRRI reports)<br>Local seed file, portal: `https://labourbureau.gov.in` | Average daily wage rates in INR for rural occupations (Carpenters, Masons, Agri Labor, Tractor Drivers). | Ingested via local JSON seed; tracks task-specific wage distributions in rural areas. |

## Standalone Cache Sync / Prepare Step

To update/resync the local databases from the REST API feeds independently of the GUI app (useful as a standalone prepare step or data ingestion sub-project), you can run either of the following CLI commands:

### Option A: Standalone Ingestion Script
```bash
python api_sync.py
```
This runs the standalone sync module. It loads the `DataCacheManager`, checks if the cache needs updates based on the pre-configured interval (default: 24 hours), fetches the latest values from the REST API seeds, runs SHA-256 change-detection, and updates the cache.

### Option B: observatory CLI subcommand
```bash
python main.py sync
```
This triggers the unified entrypoint's command-line synchronization task.

### How local saved content and versioning are managed:
*   **Target Directory**: Sourced datasets are written as JSON arrays under [data/cache/](file:///d:/Data/inflation/data/cache/).
*   **Version History Snapshots**: If new or modified values are detected (via SHA-256 hash comparison), a new version is created. The manager archives the previous dataset version in [data/versions/<dataset_name>/](file:///d:/Data/inflation/data/versions/) as `v<version_number>_<timestamp>.json`.
*   **Manifest Registry**: [data/manifest.json](file:///d:/Data/inflation/data/manifest.json) tracks metadata for each indicator (last sync timestamp, current version, records count, SHA-256 hash, data sources, etc.) and records the latest full sync time.
*   **Interval Checking**: The system evaluates `needs_sync()` before running automatic background updates to check if the age of the `last_full_sync` timestamp exceeds the pre-configured interval (24 hours).

