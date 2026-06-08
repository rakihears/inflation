"""
data_sources.py — Registry of authentic API data sources with fetch + parse logic.

Every dataset has:
  - url / url_fn: endpoint (static string or callable returning one)
  - parser:       fn(raw_bytes, [extra_args]) → list[dict]  (normalised records)
  - description:  human-readable label
  - attribution:  official data provenance
"""

import urllib.request
import json
import datetime
import csv
import io
import os
from typing import List, Dict, Any, Optional

_UA = {"User-Agent": "Mozilla/5.0 (InflationDashboard/2.0)"}

_IMF_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
    "Referer": "https://www.imf.org/external/datamapper/"
}



# ═══════════════════════════════════════════════════════════════════════════════
# PARSERS — each takes raw response bytes and returns clean list[dict]
# ═══════════════════════════════════════════════════════════════════════════════

def _parse_worldbank_indicator(raw: bytes) -> list[dict]:
    """Parse World Bank v2 JSON for a single country (legacy) → [{Year: int, Value: float}, ...]"""
    data = json.loads(raw)
    if len(data) < 2 or not isinstance(data[1], list):
        return []
    records = []
    for entry in data[1]:
        year_str = entry.get("date")
        val = entry.get("value")
        if year_str and val is not None:
            records.append({"Year": int(year_str), "Value": round(float(val), 4)})
    records.sort(key=lambda x: x["Year"], reverse=True)
    return records


def _parse_worldbank_multi(raw: bytes) -> list[dict]:
    """Parse World Bank v2 JSON with multi-country data → [{Year, Value, Country}, ...]"""
    data = json.loads(raw)
    if len(data) < 2 or not isinstance(data[1], list):
        return []
    records = []
    for entry in data[1]:
        year_str = entry.get("date")
        val = entry.get("value")
        # Extract country 3-letter ISO code
        country_code = entry.get("countryiso3code")
        if not country_code:
            country_info = entry.get("country", {})
            country_id = country_info.get("id", "")
            # Map 2-char code to 3-char if necessary
            country_mapping = {
                "IN": "IND", "US": "USA", "CN": "CHN", 
                "JP": "JPN", "DE": "DEU", "GB": "GBR", "1W": "WLD"
            }
            country_code = country_mapping.get(country_id, country_id)
            
        if year_str and val is not None and country_code:
            records.append({
                "Year": int(year_str),
                "Value": round(float(val), 4),
                "Country": country_code
            })
    records.sort(key=lambda x: (x["Country"], x["Year"]), reverse=True)
    return records


PRE_2000_USD_INR = {
    1999: 43.06, 1998: 41.26, 1997: 36.31, 1996: 35.43, 1995: 32.43,
    1994: 31.37, 1993: 30.49, 1992: 25.92, 1991: 22.74, 1990: 17.50,
    1989: 16.23, 1988: 13.92, 1987: 12.96, 1986: 12.61, 1985: 12.38,
    1984: 11.36, 1983: 10.10, 1982: 9.46,  1981: 8.66,  1980: 7.86,
    1979: 8.13,  1978: 8.19,  1977: 8.74,  1976: 8.96,  1975: 8.38,
    1974: 8.10,  1973: 7.74,  1972: 7.59,  1971: 7.50,  1970: 7.50,
    1969: 7.50,  1968: 4.76,  1967: 7.50,  1966: 7.50,  1965: 4.76,
    1964: 4.76,  1963: 4.76,  1962: 4.76,  1961: 4.76,  1960: 4.76
}


def _parse_frankfurter_range(raw: bytes) -> list[dict]:
    """Parse Frankfurter date-range JSON → yearly averages [{Year, Rate}, ...]"""
    data = json.loads(raw)
    rates = data.get("rates", {})
    yearly: dict[int, list[float]] = {}
    for date_str, rate_dict in rates.items():
        year = int(date_str.split("-")[0])
        val = rate_dict.get("INR")
        if val is not None:
            yearly.setdefault(year, []).append(val)
    records = []
    for year, vals in yearly.items():
        avg = round(sum(vals) / len(vals), 2)
        records.append({"Year": year, "Rate": avg})

    # Merge pre-2000 historical rates
    for year, rate in PRE_2000_USD_INR.items():
        records.append({"Year": year, "Rate": rate})

    # Sort ascending by Year to compute YoY change
    records.sort(key=lambda x: x["Year"])

    # Compute YoY change fields
    for i, entry in enumerate(records):
        if i == 0:
            entry["PrevRate"]      = None
            entry["ChangeINR"]     = None
            entry["ChangePercent"] = None
            entry["Trend"]         = "baseline"
        else:
            prev_rate  = records[i - 1]["Rate"]
            curr_rate  = entry["Rate"]
            change_inr = round(curr_rate - prev_rate, 2)
            change_pct = round(((curr_rate - prev_rate) / prev_rate) * 100, 2)
            entry["PrevRate"]      = prev_rate
            entry["ChangeINR"]     = change_inr
            entry["ChangePercent"] = change_pct
            entry["Trend"]         = "depreciation" if change_pct > 0 else ("appreciation" if change_pct < 0 else "stable")

    records.sort(key=lambda x: x["Year"], reverse=True)
    return records


def _parse_frankfurter_latest(raw: bytes) -> list[dict]:
    """Parse Frankfurter /latest → single record [{Date, Rate}]"""
    data = json.loads(raw)
    rate = data.get("rates", {}).get("INR")
    date = data.get("date", "")
    if rate is not None:
        return [{"Date": date, "Rate": rate}]
    return []


def _parse_gold_csv(raw: bytes) -> list[dict]:
    """Parse GitHub gold-prices monthly CSV → [{Year, Month, PriceUSD}, ...]"""
    text = raw.decode("utf-8")
    reader = csv.DictReader(io.StringIO(text))
    records = []
    for row in reader:
        date_str = row.get("Date", "")
        price_str = row.get("Price", "")
        if date_str and price_str:
            try:
                parts = date_str.split("-")
                year = int(parts[0])
                month = int(parts[1]) if len(parts) > 1 else 1
                records.append({
                    "Year": year,
                    "Month": month,
                    "PriceUSD": round(float(price_str), 2)
                })
            except (ValueError, IndexError):
                continue
    records.sort(key=lambda x: (x["Year"], x["Month"]), reverse=True)
    return records


def _gold_to_yearly_avg(monthly_records: list[dict]) -> list[dict]:
    """Aggregate monthly gold records to yearly averages."""
    yearly: dict[int, list[float]] = {}
    for rec in monthly_records:
        yearly.setdefault(rec["Year"], []).append(rec["PriceUSD"])
    result = []
    for year, prices in yearly.items():
        avg = round(sum(prices) / len(prices), 2)
        result.append({"Year": year, "AvgPriceUSD_oz": avg})
    result.sort(key=lambda x: x["Year"], reverse=True)
    return result


def _parse_imf_weo_inflation(raw: bytes) -> list[dict]:
    """Parse IMF WEO DataMapper JSON → [{Year, Value}, ...] for India (IND)."""
    data = json.loads(raw)
    ind_data = data.get("values", {}).get("PCPIPCH", {}).get("IND", {})
    records = []
    for year_str, val in ind_data.items():
        try:
            records.append({"Year": int(year_str), "Value": round(float(val), 2)})
        except (ValueError, TypeError):
            continue
    records.sort(key=lambda x: x["Year"], reverse=True)
    return records


def _parse_imf_weo_cpi_index(raw: bytes) -> list[dict]:
    """Parse IMF WEO DataMapper JSON → [{Year, Value}, ...] for India CPI index."""
    data = json.loads(raw)
    for key in ["PCPIE", "PCPI"]:
        ind_data = data.get("values", {}).get(key, {}).get("IND", {})
        if ind_data:
            records = []
            for year_str, val in ind_data.items():
                try:
                    records.append({"Year": int(year_str), "Value": round(float(val), 4)})
                except (ValueError, TypeError):
                    continue
            records.sort(key=lambda x: x["Year"], reverse=True)
            return records
    return []


def _parse_imf_datamapper_multi(raw: bytes, indicator_code: str) -> list[dict]:
    """Parse IMF DataMapper multi-country JSON → [{Year, Value, Country}, ...]"""
    data = json.loads(raw)
    vals = data.get("values", {}).get(indicator_code, {})
    records = []
    target_countries = {"IND", "USA", "CHN", "JPN", "DEU", "GBR", "WLD"}
    for cc, year_data in vals.items():
        mapped_cc = "WLD" if cc == "WORLD" else cc
        if mapped_cc not in target_countries:
            continue
        for yr_str, val in year_data.items():
            if val is not None:
                try:
                    records.append({
                        "Year": int(yr_str),
                        "Value": round(float(val), 4),
                        "Country": mapped_cc
                    })
                except (ValueError, TypeError):
                    continue
    records.sort(key=lambda x: (x["Country"], x["Year"]), reverse=True)
    return records


def _parse_fred_csv(raw: bytes) -> list[dict]:
    """Parse FRED CSV data feed and compute yearly average values → [{Year, Value}, ...]"""
    text = raw.decode("utf-8")
    reader = csv.reader(io.StringIO(text))
    # Skip header
    try:
        next(reader)
    except StopIteration:
        return []
        
    yearly_data = {}
    for row in reader:
        if len(row) < 2:
            continue
        date_str, val_str = row[0], row[1]
        if val_str.strip() == ".":
            continue
        try:
            year = int(date_str.split("-")[0])
            val = float(val_str)
            yearly_data.setdefault(year, []).append(val)
        except (ValueError, IndexError):
            continue
            
    records = []
    for year, vals in yearly_data.items():
        avg_val = round(sum(vals) / len(vals), 4)
        records.append({
            "Year": year,
            "Value": avg_val
        })
    records.sort(key=lambda x: x["Year"], reverse=True)
    return records


# ═══════════════════════════════════════════════════════════════════════════════
# URL BUILDERS — for endpoints that need dynamic dates
# ═══════════════════════════════════════════════════════════════════════════════

def _parse_json_direct(raw: bytes) -> list[dict]:
    """Directly parse pre-formatted JSON database seed records."""
    return json.loads(raw.decode("utf-8"))


def _plfs_earnings_url() -> str:
    import urllib.request
    base = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base, "data", "plfs_employment_earnings.json")
    return "file://" + urllib.request.pathname2url(path)


def _wrri_wages_url() -> str:
    import urllib.request
    base = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base, "data", "wrri_rural_wages.json")
    return "file://" + urllib.request.pathname2url(path)


def _frankfurter_range_url() -> str:
    safe_date = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
    return f"https://api.frankfurter.app/2000-01-01..{safe_date}?from=USD&to=INR"


# ═══════════════════════════════════════════════════════════════════════════════
# DATA SOURCES REGISTRY
# ═══════════════════════════════════════════════════════════════════════════════

DATA_SOURCES: dict[str, dict] = {
    "inflation_rates": {
        "url": "https://api.worldbank.org/v2/country/IN/indicator/FP.CPI.TOTL.ZG?format=json&per_page=100",
        "parser": _parse_worldbank_indicator,
        "description": "India CPI Inflation Rate (annual %)",
        "attribution": "World Bank, World Development Indicators (FP.CPI.TOTL.ZG)",
        "timeout": 15,
    },
    "imf_weo_inflation": {
        "url": "https://www.imf.org/external/datamapper/api/v1/PCPIPCH/IND",
        "parser": _parse_imf_weo_inflation,
        "description": "India CPI Inflation Rate — IMF WEO (annual %, incl. estimates)",
        "attribution": "IMF World Economic Outlook (PCPIPCH)",
        "timeout": 20,
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://www.imf.org/external/datamapper/PCPIPCH@WEO/IND",
        },
    },
    "cpi_index": {
        "url": "https://api.worldbank.org/v2/country/IN/indicator/FP.CPI.TOTL?format=json&per_page=100",
        "parser": _parse_worldbank_indicator,
        "description": "India CPI Total Index (2010 = 100)",
        "attribution": "World Bank, World Development Indicators (FP.CPI.TOTL)",
        "timeout": 15,
    },
    "usd_inr_rates": {
        "url_fn": _frankfurter_range_url,
        "parser": _parse_frankfurter_range,
        "description": "USD/INR Annual Average Exchange Rate",
        "attribution": "Frankfurter API (European Central Bank reference rates)",
        "timeout": 20,
    },
    "usd_inr_latest": {
        "url": "https://api.frankfurter.app/latest?from=USD&to=INR",
        "parser": _parse_frankfurter_latest,
        "description": "USD/INR Latest Exchange Rate",
        "attribution": "Frankfurter API (European Central Bank reference rates)",
        "timeout": 10,
    },
    "gold_prices_usd": {
        "url": "https://raw.githubusercontent.com/datasets/gold-prices/main/data/monthly.csv",
        "parser": _parse_gold_csv,
        "description": "Gold Price Monthly (USD per troy ounce)",
        "attribution": "datasets/gold-prices on GitHub (sourced from ICE Benchmark Administration / LBMA)",
        "timeout": 15,
    },
    "food_prod_index": {
        "url": "https://api.worldbank.org/v2/country/IN/indicator/AG.PRD.FOOD.XD?format=json&per_page=100",
        "parser": _parse_worldbank_indicator,
        "description": "India Food Production Index (2014-2016 = 100)",
        "attribution": "World Bank, World Development Indicators (AG.PRD.FOOD.XD)",
        "timeout": 15,
    },
    "health_expenditure": {
        "url": "https://api.worldbank.org/v2/country/IN/indicator/SH.XPD.CHEX.PC.CD?format=json&per_page=100",
        "parser": _parse_worldbank_indicator,
        "description": "India Health Expenditure per Capita (current USD)",
        "attribution": "World Bank, World Development Indicators (SH.XPD.CHEX.PC.CD)",
        "timeout": 15,
    },
    "energy_use": {
        "url": "https://api.worldbank.org/v2/country/IN/indicator/EG.USE.PCAP.KG.OE?format=json&per_page=100",
        "parser": _parse_worldbank_indicator,
        "description": "India Energy Use per Capita (kg of oil equivalent)",
        "attribution": "World Bank, World Development Indicators (EG.USE.PCAP.KG.OE)",
        "timeout": 15,
    },
    "gni_per_capita": {
        "url": "https://api.worldbank.org/v2/country/IN/indicator/NY.GNP.PCAP.CN?format=json&per_page=100",
        "parser": _parse_worldbank_indicator,
        "description": "India GNI per Capita (current INR)",
        "attribution": "World Bank National Accounts (NY.GNP.PCAP.CN)",
        "timeout": 15,
    },
    "broad_money_growth": {
        "url": "https://api.worldbank.org/v2/country/IN/indicator/FM.LBL.BMNY.ZG?format=json&per_page=100",
        "parser": _parse_worldbank_indicator,
        "description": "India Broad Money M3 Growth (annual %)",
        "attribution": "World Bank, World Development Indicators (FM.LBL.BMNY.ZG)",
        "timeout": 15,
    },
    "plfs_employment_earnings": {
        "url_fn": _plfs_earnings_url,
        "parser": _parse_json_direct,
        "description": "Average Monthly Earnings by Primary Employment Groups (INR)",
        "attribution": "Periodic Labour Force Survey (PLFS) Annual Reports, MoSPI, Govt of India",
    },
    "wrri_rural_wages": {
        "url_fn": _wrri_wages_url,
        "parser": _parse_json_direct,
        "description": "Average Daily Wage Rates for Rural Occupations (INR)",
        "attribution": "Wage Rates in Rural India (WRRI) Publications, Labour Bureau, Govt of India",
    },
}

# ═══════════════════════════════════════════════════════════════════════════════
# EXPANDED GLOBAL/INDIA MACRO ECONOMIC INDICATORS REGISTRY
# ═══════════════════════════════════════════════════════════════════════════════

TARGET_COUNTRIES = "IND;USA;CHN;JPN;DEU;GBR;WLD"

MACRO_INDICATORS: dict[str, dict] = {
    # ── WORLD BANK INDICATORS (Multi-Country) ──
    "wb_gdp_current_usd": {
        "url": f"https://api.worldbank.org/v2/country/{TARGET_COUNTRIES}/indicator/NY.GDP.MKTP.CD?format=json&per_page=5000",
        "parser": _parse_worldbank_multi,
        "description": "GDP (current USD)",
        "attribution": "World Bank, National Accounts (NY.GDP.MKTP.CD)",
        "type": "worldbank",
        "indicator_id": "NY.GDP.MKTP.CD"
    },
    "wb_gdp_growth_annual": {
        "url": f"https://api.worldbank.org/v2/country/{TARGET_COUNTRIES}/indicator/NY.GDP.MKTP.KD.ZG?format=json&per_page=5000",
        "parser": _parse_worldbank_multi,
        "description": "GDP Growth (annual %)",
        "attribution": "World Bank, National Accounts (NY.GDP.MKTP.KD.ZG)",
        "type": "worldbank",
        "indicator_id": "NY.GDP.MKTP.KD.ZG"
    },
    "wb_inflation_rate": {
        "url": f"https://api.worldbank.org/v2/country/{TARGET_COUNTRIES}/indicator/FP.CPI.TOTL.ZG?format=json&per_page=5000",
        "parser": _parse_worldbank_multi,
        "description": "CPI Inflation Rate (annual %)",
        "attribution": "World Bank, World Development Indicators (FP.CPI.TOTL.ZG)",
        "type": "worldbank",
        "indicator_id": "FP.CPI.TOTL.ZG"
    },
    "wb_population_total": {
        "url": f"https://api.worldbank.org/v2/country/{TARGET_COUNTRIES}/indicator/SP.POP.TOTL?format=json&per_page=5000",
        "parser": _parse_worldbank_multi,
        "description": "Population (total)",
        "attribution": "World Bank, World Development Indicators (SP.POP.TOTL)",
        "type": "worldbank",
        "indicator_id": "SP.POP.TOTL"
    },
    "wb_exports_pct_gdp": {
        "url": f"https://api.worldbank.org/v2/country/{TARGET_COUNTRIES}/indicator/NE.EXP.GNFS.ZS?format=json&per_page=5000",
        "parser": _parse_worldbank_multi,
        "description": "Exports of Goods and Services (% of GDP)",
        "attribution": "World Bank, National Accounts (NE.EXP.GNFS.ZS)",
        "type": "worldbank",
        "indicator_id": "NE.EXP.GNFS.ZS"
    },
    "wb_food_production_index": {
        "url": f"https://api.worldbank.org/v2/country/{TARGET_COUNTRIES}/indicator/AG.PRD.FOOD.XD?format=json&per_page=5000",
        "parser": _parse_worldbank_multi,
        "description": "Food Production Index (2014-2016 = 100)",
        "attribution": "World Bank, World Development Indicators (AG.PRD.FOOD.XD)",
        "type": "worldbank",
        "indicator_id": "AG.PRD.FOOD.XD"
    },
    
    # ── IMF DATAMAPPER INDICATORS (Multi-Country) ──
    "imf_inflation_rate": {
        "url": "https://www.imf.org/external/datamapper/api/v1/PCPIPCH/IND",
        "parser": lambda r: _parse_imf_datamapper_multi(r, "PCPIPCH"),
        "description": "CPI Inflation (annual %, IMF WEO estimates)",
        "attribution": "IMF World Economic Outlook (PCPIPCH)",
        "type": "imf",
        "indicator_id": "PCPIPCH",
        "headers": _IMF_HEADERS
    },
    "imf_gdp_growth_annual": {
        "url": "https://www.imf.org/external/datamapper/api/v1/NGDP_RPCH/IND",
        "parser": lambda r: _parse_imf_datamapper_multi(r, "NGDP_RPCH"),
        "description": "Real GDP Growth (annual %, IMF WEO estimates)",
        "attribution": "IMF World Economic Outlook (NGDP_RPCH)",
        "type": "imf",
        "indicator_id": "NGDP_RPCH",
        "headers": _IMF_HEADERS
    },
    "imf_unemployment_rate": {
        "url": "https://www.imf.org/external/datamapper/api/v1/LUR/IND",
        "parser": lambda r: _parse_imf_datamapper_multi(r, "LUR"),
        "description": "Unemployment Rate (%)",
        "attribution": "IMF World Economic Outlook (LUR)",
        "type": "imf",
        "indicator_id": "LUR",
        "headers": _IMF_HEADERS
    },
    "imf_gov_debt_pct_gdp": {
        "url": "https://www.imf.org/external/datamapper/api/v1/GGXWDG_NGDP/IND",
        "parser": lambda r: _parse_imf_datamapper_multi(r, "GGXWDG_NGDP"),
        "description": "General Government Gross Debt (% of GDP)",
        "attribution": "IMF World Economic Outlook (GGXWDG_NGDP)",
        "type": "imf",
        "indicator_id": "GGXWDG_NGDP",
        "headers": _IMF_HEADERS
    },

    # ── FRED SYSTEM & POLICY RATES (Keyless CSV graphs) ──
    "fred_us_cpi": {
        "url": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCSL",
        "parser": _parse_fred_csv,
        "description": "US CPI Urban Consumers (Index 1982-1984=100)",
        "attribution": "Bureau of Labor Statistics via FRED (CPIAUCSL)",
        "type": "fred",
        "country": "USA",
        "indicator_id": "cpi_index"
    },
    "fred_us_funds_rate": {
        "url": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFF",
        "parser": _parse_fred_csv,
        "description": "US Effective Federal Funds Rate (%)",
        "attribution": "Federal Reserve Bank of New York via FRED (DFF)",
        "type": "fred",
        "country": "USA",
        "indicator_id": "policy_rate"
    },
    "fred_in_repo_rate": {
        "url": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=IRSTCB01INM156N",
        "parser": _parse_fred_csv,
        "description": "India Policy Repo Rate (%)",
        "attribution": "Reserve Bank of India via FRED (IRSTCB01INM156N)",
        "type": "fred",
        "country": "IND",
        "indicator_id": "policy_rate"
    },
    "fred_eu_deposit_rate": {
        "url": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=ECBDFR",
        "parser": _parse_fred_csv,
        "description": "ECB Deposit Facility Rate (%)",
        "attribution": "European Central Bank via FRED (ECBDFR)",
        "type": "fred",
        "country": "DEU",
        "indicator_id": "policy_rate"
    },
    "fred_in_money_supply": {
        "url": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=MABMM301INM189N",
        "parser": _parse_fred_csv,
        "description": "India M3 Broad Money (Index 2015=100)",
        "attribution": "OECD via FRED (MABMM301INM189N)",
        "type": "fred",
        "country": "IND",
        "indicator_id": "broad_money"
    },
    "fred_in_household_credit": {
        "url": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=QINPAM770A",
        "parser": _parse_fred_csv,
        "description": "India Credit to Households (% of GDP)",
        "attribution": "Bank for International Settlements via FRED (QINPAM770A)",
        "type": "fred",
        "country": "IND",
        "indicator_id": "household_credit"
    }
}


# ═══════════════════════════════════════════════════════════════════════════════
# FETCHER — used by DataCacheManager and Database sync engines
# ═══════════════════════════════════════════════════════════════════════════════

def fetch_source(name: str) -> list[dict]:
    """Fetch and parse a named data source. Returns parsed records."""
    if name in DATA_SOURCES:
        source = DATA_SOURCES[name]
    elif name in MACRO_INDICATORS:
        source = MACRO_INDICATORS[name]
    else:
        raise ValueError(f"Source {name} not found in registry.")
        
    url = source.get("url") or source["url_fn"]()
    
    if url.startswith("file://"):
        path = urllib.request.url2pathname(url[7:])
        if os.name == 'nt' and path.startswith('\\') and len(path) > 2 and path[2] == ':':
            path = path[1:]
        with open(path, "rb") as f:
            raw = f.read()
        return source["parser"](raw)
        
    # Handle World Bank multi-country queries individually to prevent timeouts
    if source.get("type") == "worldbank" and "IND;USA;CHN;JPN;DEU;GBR;WLD" in url:
        all_records = []
        countries = ["IND", "USA", "CHN", "JPN", "DEU", "GBR", "WLD"]
        for cc in countries:
            cc_url = url.replace("IND;USA;CHN;JPN;DEU;GBR;WLD", cc)
            try:
                timeout = source.get("timeout", 15)
                hdrs = source.get("headers", _UA)
                req = urllib.request.Request(cc_url, headers=hdrs)
                with urllib.request.urlopen(req, timeout=timeout) as response:
                    raw = response.read()
                cc_records = source["parser"](raw)
                all_records.extend(cc_records)
            except Exception as e:
                print(f"Error fetching country {cc} for World Bank indicator {name}: {e}")
        return all_records

    # Normal single-URL fetching
    timeout = source.get("timeout", 15)
    # If the source is FRED, let's use a shorter timeout (e.g. 5 seconds) to avoid hanging
    if source.get("type") == "fred":
        timeout = 5
        
    hdrs = source.get("headers", _UA)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read()

    records = source["parser"](raw)
    return records



# ═══════════════════════════════════════════════════════════════════════════════
# MERGE HELPERS — combine multiple sources
# ═══════════════════════════════════════════════════════════════════════════════

def merge_inflation_sources(wb_data: list[dict], imf_data: list[dict]) -> list[dict]:
    """Merge World Bank and IMF WEO inflation data.
    
    Strategy: World Bank is preferred (actual published data).
    IMF WEO fills gaps (2025+) and adds source attribution.
    Future projections (2027+) are excluded — only up to current year + 1.
    """
    current_year = datetime.date.today().year
    max_year = current_year + 1  # allow current year + 1 estimate

    # Build lookup from WB (primary)
    merged = {}
    for rec in (wb_data or []):
        yr = rec["Year"]
        if yr <= max_year:
            merged[yr] = {
                "Year": yr,
                "InflationRate": round(rec["Value"], 2),
                "source": "World Bank (FP.CPI.TOTL.ZG)",
            }

    # Fill gaps from IMF WEO (secondary)
    for rec in (imf_data or []):
        yr = rec["Year"]
        if yr not in merged and yr <= max_year:
            merged[yr] = {
                "Year": yr,
                "InflationRate": round(rec["Value"], 2),
                "source": "IMF World Economic Outlook",
            }

    result = sorted(merged.values(), key=lambda x: x["Year"], reverse=True)
    return result


def merge_cpi_with_inflation(cpi_index: list[dict], inflation_merged: list[dict]) -> list[dict]:
    """Extend CPI index into years where World Bank hasn't published yet,
    using the merged inflation rates to forward-project the index.
    
    CPI_index[year] = CPI_index[prev_year] * (1 + inflation[year] / 100)
    """
    if not cpi_index:
        return cpi_index

    # Build CPI lookup
    cpi_by_year = {rec["Year"]: rec["Value"] for rec in cpi_index}
    max_cpi_year = max(cpi_by_year.keys())

    # Build inflation lookup
    infl_by_year = {rec["Year"]: rec["InflationRate"] for rec in (inflation_merged or [])}

    current_year = datetime.date.today().year
    extended = list(cpi_index)  # start with existing

    # Forward-project for each missing year
    for yr in range(max_cpi_year + 1, current_year + 2):
        prev_val = cpi_by_year.get(yr - 1)
        infl_rate = infl_by_year.get(yr)
        if prev_val is not None and infl_rate is not None:
            new_val = round(prev_val * (1 + infl_rate / 100), 4)
            cpi_by_year[yr] = new_val
            extended.append({
                "Year": yr,
                "Value": new_val,
                "source": f"Projected from CPI({yr-1}) + IMF WEO inflation({yr})",
            })

    extended.sort(key=lambda x: x["Year"], reverse=True)
    return extended
