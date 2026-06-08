import json
import os
import sys

from data_cache import DataCacheManager
from data_sources import merge_inflation_sources

if hasattr(sys, '_MEIPASS'):
    base = sys._MEIPASS
else:
    base = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(base, "data")

cache_mgr = DataCacheManager(DATA_DIR)

def get_historical_inflation_rates():
    """
    Load historical Indian CPI inflation rates from the cache manager,
    merging World Bank and IMF WEO sources to get up-to-date data for 2025.
    """
    wb_data = cache_mgr.get("inflation_rates")
    imf_data = cache_mgr.get("imf_weo_inflation")

    if wb_data or imf_data:
        return merge_inflation_sources(wb_data, imf_data)

    # Fallback to local file in case cache is empty
    path = os.path.join(base, 'inflation_rates.json')
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    return []

def _get_cpi_index_lookup() -> dict[int, float]:
    data = cache_mgr.get("cpi_index")
    if not data:
        return {}
    cpi = {rec["Year"]: rec["Value"] for rec in data if "Value" in rec}
    
    # Project CPI forward dynamically for years that have inflation rates but no CPI index (e.g. 2025)
    rates = get_historical_inflation_rates()
    if rates and cpi:
        rates_sorted = sorted(rates, key=lambda x: x["Year"])
        for r in rates_sorted:
            yr = r["Year"]
            if yr not in cpi:
                prev_yr = yr - 1
                if prev_yr in cpi:
                    rate = r["InflationRate"]
                    cpi[yr] = round(cpi[prev_yr] * (1 + rate / 100), 4)
    return cpi

def convert_price_based_on_inflation(original_price, start_year, end_year):
    """
    Convert price based on historical inflation rates using single-step CPI scaling.
    """
    try:
        if start_year == end_year:
            return round(original_price, 2)

        cpi = _get_cpi_index_lookup()
        if cpi and start_year in cpi and end_year in cpi:
            converted_price = original_price * (cpi[end_year] / cpi[start_year])
            return round(converted_price, 2)

        # Fallback to compounding if CPI data is missing
        inflation_rates = get_historical_inflation_rates()
        converted_price = original_price
        if start_year < end_year:
            for year in range(start_year + 1, end_year + 1):
                rate_entry = next((rate for rate in inflation_rates if rate["Year"] == year), None)
                if rate_entry:
                    converted_price *= (1 + rate_entry["InflationRate"] / 100)
        else:
            for year in range(start_year, end_year, -1):
                rate_entry = next((rate for rate in inflation_rates if rate["Year"] == year), None)
                if rate_entry:
                    converted_price /= (1 + rate_entry["InflationRate"] / 100)
        return round(converted_price, 2)
    except Exception:
        return original_price