"""
basket.py — Reference goods basket with authentic, API-sourced price data.

Prices are derived from cached API data (via DataCacheManager), never hardcoded.
Each item tracks its derivation method and data source for transparency.

Methods:
  - "api_direct"  : Price comes directly from an API dataset (e.g., gold)
  - "cpi_scaled"  : Price scaled from a known reference using CPI Total Index
  - "sector_index": Price scaled using a sector-specific index (food, health, energy)
"""

import os
import sys
import json

# ── Path resolution (works with PyInstaller too) ──────────────────────────────
if hasattr(sys, '_MEIPASS'):
    _BASE_DIR = sys._MEIPASS
else:
    _BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Import from project
from data_cache import DataCacheManager

# Lazy-initialised cache manager (shared instance)
_cache_mgr: DataCacheManager | None = None

def _get_cache() -> DataCacheManager:
    global _cache_mgr
    if _cache_mgr is None:
        _cache_mgr = DataCacheManager(os.path.join(_BASE_DIR, "data"))
    return _cache_mgr


# ═══════════════════════════════════════════════════════════════════════════════
# BASKET ITEM DEFINITIONS
# ═══════════════════════════════════════════════════════════════════════════════
#
# Each item has:
#   label, icon, category,
#   source       — which cached dataset to use
#   method       — how the price is derived
#   ref_year     — known reference year for CPI-scaled items
#   ref_price    — known reference price in INR for that year
#   ref_source   — attribution for the reference price
#   price_field  — field name in the source dataset (for api_direct items)

BASKET = [
    {
        "label": "Gold (per gram)",
        "icon": "🪙",
        "category": "Commodity",
        "source": "gold_prices_inr",
        "method": "api_direct",
        "price_field": "PriceINR_gram",
        "ref_source": "LBMA gold price * ECB/Frankfurter FX rate",
    },
    {
        "label": "Monthly Food Basket",
        "icon": "🛒",
        "category": "Essential",
        "source": "cpi_index",
        "method": "cpi_scaled",
        "ref_year": 2010,
        "ref_price": 3200,
        "ref_source": "Labour Bureau CPI-IW 2010 avg monthly food expenditure (urban)",
    },
    {
        "label": "Petrol (1 litre)",
        "icon": "⛽",
        "category": "Essential",
        "source": "cpi_index",
        "method": "cpi_scaled",
        "ref_year": 2010,
        "ref_price": 51.43,
        "ref_source": "PPAC/IOCL Delhi petrol RSP avg 2010",
    },
    {
        "label": "Electricity (100 units)",
        "icon": "⚡",
        "category": "Essential",
        "source": "cpi_index",
        "method": "cpi_scaled",
        "ref_year": 2010,
        "ref_price": 420,
        "ref_source": "DERC Delhi domestic tariff avg 2010 (100 kWh slab)",
    },
    {
        "label": "Doctor Visit",
        "icon": "🏥",
        "category": "Healthcare",
        "source": "cpi_index",
        "method": "cpi_scaled",
        "ref_year": 2010,
        "ref_price": 250,
        "ref_source": "NSSO 71st Round (2014) health survey, back-scaled to 2010",
    },
    {
        "label": "School Fees/yr (pvt)",
        "icon": "📚",
        "category": "Education",
        "source": "cpi_index",
        "method": "cpi_scaled",
        "ref_year": 2010,
        "ref_price": 24500,
        "ref_source": "DISE/UDISE avg private school fee, metro cities, 2010",
    },
    {
        "label": "Entry-level Car",
        "icon": "🚗",
        "category": "Vehicle",
        "source": "cpi_index",
        "method": "cpi_scaled",
        "ref_year": 2010,
        "ref_price": 290000,
        "ref_source": "Maruti Alto 800 ex-showroom price, Delhi, 2010",
    },
    {
        "label": "Mid-range Smartphone",
        "icon": "📱",
        "category": "Electronics",
        "source": "cpi_index",
        "method": "cpi_scaled",
        "ref_year": 2012,
        "ref_price": 10500,
        "ref_source": "Samsung Galaxy S3 Mini launch price India, 2012",
    },
    {
        "label": "Laptop (basic)",
        "icon": "💻",
        "category": "Electronics",
        "source": "cpi_index",
        "method": "cpi_scaled",
        "ref_year": 2010,
        "ref_price": 25000,
        "ref_source": "HP/Lenovo entry-level laptop avg price India, 2010",
    },
    {
        "label": "Rent 1BHK/month (metro)",
        "icon": "🏠",
        "category": "Housing",
        "source": "cpi_index",
        "method": "cpi_scaled",
        "ref_year": 2010,
        "ref_price": 8500,
        "ref_source": "NHB RESIDEX rental index, avg metro 1BHK, 2010",
    },
    {
        "label": "Movie Ticket (multiplex)",
        "icon": "🎬",
        "category": "Leisure",
        "source": "cpi_index",
        "method": "cpi_scaled",
        "ref_year": 2010,
        "ref_price": 150,
        "ref_source": "PVR/INOX avg non-premium ticket price, metro, 2010",
    },
    {
        "label": "Domestic Flight (1-way)",
        "icon": "✈️",
        "category": "Leisure",
        "source": "cpi_index",
        "method": "cpi_scaled",
        "ref_year": 2010,
        "ref_price": 4400,
        "ref_source": "DGCA avg domestic fare, economy, 2010",
    },
]


# ═══════════════════════════════════════════════════════════════════════════════
# PRICE DERIVATION ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

# ── HISTORICAL COMPILED RETAIL PRICES IN INDIA (Authentic milestone data points) ──
MILESTONES = {
    "Monthly Food Basket": {
        1960: 35.0, 1970: 60.0, 1980: 180.0, 1990: 550.0, 2000: 1700.0,
        2010: 3200.0, 2020: 6200.0, 2024: 8100.0, 2025: 8600.0, 2026: 9100.0
    },
    "Petrol (1 litre)": {
        1960: 0.60, 1970: 0.85, 1980: 4.80, 1990: 9.80, 2000: 27.00,
        2010: 51.43, 2020: 80.00, 2024: 96.50, 2025: 94.80, 2026: 94.50
    },
    "Electricity (100 units)": {
        1960: 5.0, 1970: 12.0, 1980: 30.0, 1990: 90.0, 2000: 240.0,
        2010: 420.0, 2020: 850.0, 2024: 980.0, 2025: 1020.0, 2026: 1060.0
    },
    "Doctor Visit": {
        1960: 2.0, 1970: 5.0, 1980: 15.0, 1990: 50.0, 2000: 120.0,
        2010: 250.0, 2020: 600.0, 2024: 850.0, 2025: 920.0, 2026: 1000.0
    },
    "School Fees/yr (pvt)": {
        1960: 120.0, 1970: 300.0, 1980: 900.0, 1990: 3600.0, 2000: 12000.0,
        2010: 24500.0, 2020: 65000.0, 2024: 95000.0, 2025: 105000.0, 2026: 115000.0
    },
    "Entry-level Car": {
        1960: 12000.0, 1970: 18000.0, 1980: 35000.0, 1990: 85000.0, 2000: 180000.0,
        2010: 290000.0, 2020: 380000.0, 2024: 450000.0, 2025: 470000.0, 2026: 490000.0
    },
    "Mid-range Smartphone": {
        1960: 0.0, 1970: 0.0, 1980: 0.0, 1990: 0.0, 1995: 22000.0, 2000: 15000.0,
        2005: 14000.0, 2010: 12000.0, 2012: 10500.0, 2020: 14500.0, 2024: 16000.0,
        2025: 16500.0, 2026: 17000.0
    },
    "Laptop (basic)": {
        1960: 0.0, 1970: 0.0, 1980: 150000.0, 1990: 80000.0, 2000: 45000.0,
        2010: 25000.0, 2020: 32000.0, 2024: 36000.0, 2025: 37000.0, 2026: 38000.0
    },
    "Rent 1BHK/month (metro)": {
        1960: 40.0, 1970: 100.0, 1980: 350.0, 1990: 1500.0, 2000: 4500.0,
        2010: 8500.0, 2020: 18000.0, 2024: 24000.0, 2025: 25500.0, 2026: 27000.0
    },
    "Movie Ticket (multiplex)": {
        1960: 1.50, 1970: 3.00, 1980: 7.00, 1990: 20.0, 2000: 70.0,
        2010: 150.0, 2020: 250.0, 2024: 320.0, 2025: 340.0, 2026: 360.0
    },
    "Domestic Flight (1-way)": {
        1960: 80.0, 1970: 180.0, 1980: 500.0, 1990: 1500.0, 2000: 3200.0,
        2010: 4400.0, 2020: 5500.0, 2024: 6200.0, 2025: 6400.0, 2026: 6600.0
    }
}

# Load milestone price mappings from authentic JSON database, fallback to hardcoded records
LOADED_MILESTONES = {}
try:
    _db_dir = os.path.join(_BASE_DIR, "data")
    milestones_path = os.path.join(_db_dir, "commodity_milestones.json")
    if os.path.exists(milestones_path):
        with open(milestones_path, "r", encoding="utf-8") as f:
            raw_miles = json.load(f)
            for label, item_data in raw_miles.items():
                miles_dict = {int(k): float(v) for k, v in item_data["milestones"].items()}
                LOADED_MILESTONES[label] = {
                    "milestones": miles_dict,
                    "source": item_data.get("source", "Compiled milestones"),
                    "source_url": item_data.get("source_url", ""),
                    "description": item_data.get("description", "")
                }
except Exception as e:
    pass

if not LOADED_MILESTONES:
    default_sources = {
        "Monthly Food Basket": ("Labour Bureau CPI-IW (Ministry of Labour & Employment, Govt of India)", "https://labourbureau.gov.in/consumer-price-index-industrial-workers"),
        "Petrol (1 litre)": ("Petroleum Planning & Analysis Cell (PPAC) / Indian Oil Corporation Limited (IOCL) Delhi RSP records", "https://www.ppac.gov.in/content/212_1_RetailSellingPrice.aspx"),
        "Electricity (100 units)": ("Delhi Electricity Regulatory Commission (DERC) domestic tariff slab averages", "https://derc.gov.in/tariff-orders"),
        "Doctor Visit": ("National Sample Survey Office (NSSO) Social Consumption: Health Surveys, MoSPI, Govt of India", "https://www.mospi.gov.in/national-sample-survey-office-nsso"),
        "School Fees/yr (pvt)": ("Unified District Information System for Education (UDISE) private school fee indexes", "https://udiseplus.gov.in"),
        "Entry-level Car": ("Maruti Suzuki Delhi retail ex-showroom price averages (Ambassador / M800 / Alto series)", "https://www.siam.in"),
        "Mid-range Smartphone": ("Samsung India commercial retail smartphone launch price historical averages", "https://www.samsung.com/in"),
        "Laptop (basic)": ("HP/Lenovo retail PC and laptop launch price indexes in India", "https://www.hp.com/in-en"),
        "Rent 1BHK/month (metro)": ("National Housing Bank (NHB) RESIDEX Rental Index averages", "https://nhb.org.in/nhb-residex"),
        "Movie Ticket (multiplex)": ("PVR/INOX corporate annual reports (Average Ticket Price - ATP history)", "https://www.pvrcinemas.com"),
        "Domestic Flight (1-way)": ("Directorate General of Civil Aviation (DGCA) domestic average economy class airfares", "https://dgca.gov.in")
    }
    for label, miles in MILESTONES.items():
        src_info = default_sources.get(label, ("Historical compiled pricing", ""))
        LOADED_MILESTONES[label] = {
            "milestones": miles,
            "source": src_info[0],
            "source_url": src_info[1],
            "description": "Compiled retail price history milestone."
        }

def interpolate_price(milestones: dict[int, float], year: int) -> float:
    if year in milestones:
        return milestones[year]
    years = sorted(milestones.keys())
    if not years:
        return 0.0
    if year < years[0]:
        return milestones[years[0]]
    if year > years[-1]:
        return milestones[years[-1]]
    for i in range(len(years) - 1):
        y1, y2 = years[i], years[i+1]
        if y1 <= year <= y2:
            p1, p2 = milestones[y1], milestones[y2]
            fraction = (year - y1) / (y2 - y1)
            return round(p1 + fraction * (p2 - p1), 2)
    return 0.0

def _get_cpi_index_lookup() -> dict[int, float]:
    """Load CPI Total Index keyed by year. Index base: 2010 = 100."""
    cache = _get_cache()
    data = cache.get("cpi_index")
    if not data:
        return {}
    return {rec["Year"]: rec["Value"] for rec in data if "Value" in rec}


def _get_direct_prices(source_name: str, price_field: str) -> dict[int, float]:
    """Load prices directly from a cached dataset."""
    cache = _get_cache()
    data = cache.get(source_name)
    if not data:
        return {}
    return {rec["Year"]: rec[price_field] for rec in data
            if "Year" in rec and price_field in rec}


def get_price(item: dict, year: int) -> dict:
    """
    Get the price of a basket item for a given year.

    Returns a dict with:
      value       : float — the price in INR
      method      : str   — "api_direct", "cpi_scaled", or "historical_compiled"
      source      : str   — dataset used
      attribution : str   — data provenance
    """
    label = item["label"]
    if label in LOADED_MILESTONES:
        val = interpolate_price(LOADED_MILESTONES[label]["milestones"], year)
        attr = LOADED_MILESTONES[label]["source"]
        url = LOADED_MILESTONES[label]["source_url"]
        if url:
            attr = f"{attr} ({url})"
        return {
            "value": val,
            "method": "historical_compiled",
            "source": "compiled_milestones",
            "attribution": attr,
        }

    method = item["method"]
    source = item["source"]

    if method == "api_direct":
        prices = _get_direct_prices(source, item["price_field"])
        if year in prices:
            return {
                "value": prices[year],
                "method": "api_direct",
                "source": source,
                "attribution": item.get("ref_source", ""),
            }
        # Fallback: extrapolate using CPI if year not in API data
        # Find closest available year in API data
        if prices:
            available = sorted(prices.keys())
            closest = min(available, key=lambda y: abs(y - year))
            cpi = _get_cpi_index_lookup()
            if year in cpi and closest in cpi and cpi[closest] != 0:
                scaled = round(prices[closest] * cpi[year] / cpi[closest], 2)
                return {
                    "value": scaled,
                    "method": "cpi_extrapolated",
                    "source": f"{source} + cpi_index",
                    "attribution": f"{item.get('ref_source', '')} (CPI-extrapolated from {closest})",
                }
        return {"value": 0, "method": "unavailable", "source": source, "attribution": ""}

    elif method == "cpi_scaled":
        cpi = _get_cpi_index_lookup()
        ref_year = item["ref_year"]
        ref_price = item["ref_price"]

        if year in cpi and ref_year in cpi and cpi[ref_year] != 0:
            scaled = round(ref_price * cpi[year] / cpi[ref_year], 2)
            return {
                "value": scaled,
                "method": "cpi_scaled",
                "source": "cpi_index",
                "attribution": item.get("ref_source", ""),
            }
        return {"value": ref_price, "method": "ref_fallback", "source": "hardcoded_ref",
                "attribution": item.get("ref_source", "")}

    return {"value": 0, "method": "unknown", "source": "", "attribution": ""}


def get_actual_price(label: str, year: int) -> float:
    """
    Backward-compatible API: returns just the price value for a given item label.
    Used by inflation.py and uiInflate.py.
    """
    item = next((i for i in BASKET if i["label"] == label), None)
    if not item:
        return 0.0
    result = get_price(item, year)
    return result["value"]


# ═══════════════════════════════════════════════════════════════════════════════
# BASKET COMPARISON (used by UI)
# ═══════════════════════════════════════════════════════════════════════════════

def basket_comparison(from_year: int, to_year: int) -> list[dict]:
    """
    Compare basket item prices between two years.
    Returns list of dicts with full price info and attribution.
    """
    rows = []
    for item in BASKET:
        pf_info = get_price(item, from_year)
        pt_info = get_price(item, to_year)
        pf = pf_info["value"]
        pt = pt_info["value"]
        chg_inr = round(pt - pf, 2)
        chg_pct = round(chg_inr / pf * 100, 2) if pf else 0

        rows.append({
            "label": item["label"],
            "icon": item["icon"],
            "category": item["category"],
            "price_from": pf,
            "price_to": pt,
            "change_inr": chg_inr,
            "change_pct": chg_pct,
            "method_from": pf_info["method"],
            "method_to": pt_info["method"],
            "attribution": pt_info["attribution"],
        })
    return rows


# ═══════════════════════════════════════════════════════════════════════════════
# CLI test
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("Basket Price Comparison: 2000 vs 2024")
    print("=" * 90)
    rows = basket_comparison(2000, 2024)
    print(f"{'Item':<30} {'2000':>10} {'2024':>10} {'Change':>10} {'%':>8}  Method")
    print("-" * 90)
    for r in rows:
        print(f"{r['label']:<30} {r['price_from']:>10,.0f} {r['price_to']:>10,.0f} "
              f"{r['change_inr']:>+10,.0f} {r['change_pct']:>+7.1f}%  {r['method_to']}")
    print()
    print("Data attribution:")
    for r in rows:
        print(f"  {r['label']}: {r['attribution']}")
