"""
main.py — India Economic Observatory & CLI Tools (Self-Contained Consolidated Application)

Usage:
  python main.py             # Launches Tkinter GUI mode (default)
  python main.py sync        # Syncs cache database from REST APIs
  python main.py basket      # Compares goods basket prices between years (CLI)
  python main.py convert     # Compares inflation-compounded values (CLI)
"""

import sys
import os
import json
import datetime
import urllib.request
import csv
import io
import hashlib
import time
import threading
import shutil
import logging
import argparse
import tkinter as tk
from tkinter import ttk, messagebox

# Web Server & DB imports
from fastapi import FastAPI
from fastapi.responses import FileResponse
import uvicorn
import webbrowser
from database import EconomyDatabase
from validation import run_validation

# Matplotlib configuration for Tkinter integration
import matplotlib
matplotlib.use('TkAgg')
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.patches import Patch

# ── PRE-2000 USD/INR REFERENCE DATA ──────────────────────────────────────────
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

# ── SHARED MATPLOTLIB STYLING (Premium Observational Dark Mode) ───────────────
plt.rcParams.update({
    'font.family'     : 'DejaVu Sans',
    'axes.facecolor'  : '#1e293b',    # card background (slate-800)
    'figure.facecolor': '#0f172a',    # main background (slate-900)
    'axes.edgecolor'  : '#334155',    # borders (slate-700)
    'axes.labelcolor' : '#cbd5e1',    # lighter grey text
    'xtick.color'     : '#94a3b8',    # subtext ticks
    'ytick.color'     : '#94a3b8',
    'xtick.labelsize' : 7,
    'ytick.labelsize' : 8,
    'axes.titlesize'  : 11,
    'axes.titleweight': 'bold',
    'axes.titlecolor' : '#f8fafc',    # off-white title
    'grid.color'      : '#334155',    # grid lines matching borders
    'grid.alpha'      : 0.5,
    'axes.grid'       : True,
    'axes.axisbelow'  : True,
})

C_RED    = '#f87171'  # slate-compatible soft red
C_GREEN  = '#4ade80'  # slate-compatible soft green
C_ORANGE = '#f97316'
C_YELLOW = '#eab308'
C_BLUE   = '#3b82f6'
C_GREY   = '#94a3b8'

_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# ── PATH RESOLUTION ──────────────────────────────────────────────────────────
if hasattr(sys, '_MEIPASS'):
    BASE_DIR = sys._MEIPASS
    EXE_DIR = os.path.dirname(sys.executable)
    DATA_DIR = os.path.join(EXE_DIR, "data")
    if not os.path.exists(DATA_DIR):
        try:
            shutil.copytree(os.path.join(sys._MEIPASS, "data"), DATA_DIR)
        except Exception:
            DATA_DIR = os.path.join(sys._MEIPASS, "data")
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DATA_DIR = os.path.join(BASE_DIR, "data")

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 1: DATA SOURCES & PARSERS
# ═══════════════════════════════════════════════════════════════════════════════

def _parse_worldbank_indicator(raw: bytes) -> list[dict]:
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

def _parse_frankfurter_range(raw: bytes) -> list[dict]:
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

    for year, rate in PRE_2000_USD_INR.items():
        records.append({"Year": year, "Rate": rate})

    records.sort(key=lambda x: x["Year"])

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
    data = json.loads(raw)
    rate = data.get("rates", {}).get("INR")
    date = data.get("date", "")
    if rate is not None:
        return [{"Date": date, "Rate": rate}]
    return []

def _parse_gold_csv(raw: bytes) -> list[dict]:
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

def _get_data_gov_in_url(resource_id: str, seed_filename: str) -> str:
    import urllib.request
    api_key = os.getenv("DATA_GOV_IN_API_KEY")
    if api_key:
        return f"https://api.data.gov.in/resource/{resource_id}?api-key={api_key}&format=json&limit=1000"
    base = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base, "data", seed_filename)
    return "file://" + urllib.request.pathname2url(path)

def _goi_census_url() -> str:
    return _get_data_gov_in_url("b3b55b3d-1b9a-4122-83b6-20090e544321", "goi_census.json")

def _goi_rbi_dbie_url() -> str:
    rbi_url = os.getenv("RBI_DBIE_API_URL")
    if rbi_url:
        return rbi_url
    import urllib.request
    base = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base, "data", "goi_rbi_dbie.json")
    return "file://" + urllib.request.pathname2url(path)

def _goi_agmarknet_url() -> str:
    return _get_data_gov_in_url("9ef84268-d588-465a-a308-a864a43d0070", "goi_agmarknet.json")

def _goi_imd_weather_url() -> str:
    return _get_data_gov_in_url("35985678-756b-420b-be76-5d7f64245f23", "goi_imd_weather.json")

def _goi_morth_transport_url() -> str:
    return _get_data_gov_in_url("1d977717-d2c6-4355-a22b-2f089600a94e", "goi_morth_transport.json")

def _goi_abdm_health_url() -> str:
    return _get_data_gov_in_url("b26c6d05-4c07-4f05-89f5-7f93dd35f299", "goi_abdm_health.json")

def _goi_udise_education_url() -> str:
    return _get_data_gov_in_url("9a527c19-158a-4c2d-947b-7b00ef461234", "goi_udise_education.json")

def _goi_niti_sdg_url() -> str:
    return _get_data_gov_in_url("5c697841-863a-44e2-8fa3-912b7a956100", "goi_niti_sdg.json")


def _frankfurter_range_url() -> str:
    safe_date = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
    return f"https://api.frankfurter.app/2000-01-01..{safe_date}?from=USD&to=INR"

def _parse_amfi_nfo(raw: bytes) -> list[dict]:
    """Parse AMFI NFO Next.js API data and fetch individual scheme details recursively."""
    import json
    import urllib.request
    import ssl
    import datetime
    
    def format_api_date(dt_str):
        if not dt_str:
            return "N/A"
        try:
            # e.g., "2026-05-29T00:00:00.000Z"
            date_part = dt_str.split("T")[0]
            dt = datetime.datetime.strptime(date_part, "%Y-%m-%d")
            return dt.strftime("%d-%b-%Y")
        except Exception:
            return dt_str

    try:
        data = json.loads(raw.decode("utf-8", errors="ignore"))
    except Exception as e:
        print(f"Error parsing AMFI Next.js base JSON: {e}")
        return []

    # The base JSON contains a list of mutual funds and their active schemes under "NewFundOffer"
    schemes = []
    if isinstance(data, dict) and "NewFundOffer" in data:
        for amc_group in data["NewFundOffer"]:
            if "items" in amc_group:
                schemes.extend(amc_group["items"])

    if not schemes:
        return []

    # Ignore SSL errors for fetching details
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    records = []
    # Fetch details for each Scheme_Id recursively
    for s in schemes:
        scheme_id = s.get("Scheme_Id")
        if not scheme_id:
            continue
            
        details_url = f"https://www.amfiindia.com/api/new-fund-offer?Scheme_Id={scheme_id}"
        req = urllib.request.Request(
            details_url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "application/json"
            }
        )
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=10) as resp:
                detail_data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                
            if detail_data and "NewFundOffer" in detail_data:
                for det_group in detail_data["NewFundOffer"]:
                    if "items" in det_group:
                        for det in det_group["items"]:
                            records.append({
                                "SchemeName": det.get("SchemeName", s.get("SchemeName")),
                                "pubDate": datetime.datetime.now().strftime("%a, %d %b %Y %H:%M:%S"),
                                "Mutual Fund": det.get("MutualFund"),
                                "Scheme Type": det.get("SchemeType"),
                                "Scheme Category": det.get("SchemeCategory"),
                                "Launch Date": format_api_date(det.get("NewFundLaunchDate")),
                                "Close Date": format_api_date(det.get("NewFundOfferClosureDate")),
                                "Objective": det.get("ObjectiveofScheme"),
                                "Minimum Subscription": det.get("MinimumSubscriptionAmount"),
                                "Load Structure": det.get("IndicateLoadSeparately"),
                                "Document Link": det.get("infoDocumentUrl")
                            })
        except Exception as e:
            print(f"Error fetching/parsing details for Scheme_Id {scheme_id}: {e}")
            records.append({
                "SchemeName": s.get("SchemeName"),
                "pubDate": datetime.datetime.now().strftime("%a, %d %b %Y %H:%M:%S"),
                "Mutual Fund": s.get("MutualFund"),
                "Scheme Type": "Open Ended",
                "Scheme Category": "Other Scheme",
                "Launch Date": "N/A",
                "Close Date": "N/A"
            })
            
    return records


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
    "amfi_nfo": {
        "url": "https://www.amfiindia.com/api/new-fund-offer",
        "parser": _parse_amfi_nfo,
        "description": "AMFI New Fund Offers (NFOs)",
        "attribution": "Association of Mutual Funds in India (AMFI)",
        "timeout": 20,
    },
    "goi_census": {
        "url_fn": _goi_census_url,
        "parser": _parse_json_direct,
        "description": "Government of India Census Demographics Data",
        "attribution": "Office of the Registrar General & Census Commissioner, India",
    },
    "goi_rbi_dbie": {
        "url_fn": _goi_rbi_dbie_url,
        "parser": _parse_json_direct,
        "description": "RBI Database on Indian Economy State-level Data",
        "attribution": "Reserve Bank of India (RBI)",
    },
    "goi_agmarknet": {
        "url_fn": _goi_agmarknet_url,
        "parser": _parse_json_direct,
        "description": "Agmarknet Agriculture Mandi Commodity Prices",
        "attribution": "Directorate of Marketing & Inspection (DMI), Ministry of Agriculture",
    },
    "goi_imd_weather": {
        "url_fn": _goi_imd_weather_url,
        "parser": _parse_json_direct,
        "description": "IMD Regional Temperature & Rainfall Statistics",
        "attribution": "India Meteorological Department (IMD)",
    },
    "goi_morth_transport": {
        "url_fn": _goi_morth_transport_url,
        "parser": _parse_json_direct,
        "description": "Ministry of Road Transport & Highways EV Split Data",
        "attribution": "Vahan Dashboard, Ministry of Road Transport & Highways",
    },
    "goi_abdm_health": {
        "url_fn": _goi_abdm_health_url,
        "parser": _parse_json_direct,
        "description": "ABDM HMIS Healthcare Resources Data",
        "attribution": "National Health Authority (NHA) / ABDM",
    },
    "goi_udise_education": {
        "url_fn": _goi_udise_education_url,
        "parser": _parse_json_direct,
        "description": "UDISE+ School Education Metrics",
        "attribution": "Ministry of Education, Govt of India",
    },
    "goi_niti_sdg": {
        "url_fn": _goi_niti_sdg_url,
        "parser": _parse_json_direct,
        "description": "NITI Aayog SDG India Index State Metrics",
        "attribution": "NITI Aayog, Government of India",
    },
}

def fetch_source(name: str) -> list[dict]:
    source = DATA_SOURCES[name]
    url = source.get("url") or source["url_fn"]()
    
    if url.startswith("file://"):
        path = urllib.request.url2pathname(url[7:])
        if os.name == 'nt' and path.startswith('\\') and len(path) > 2 and path[2] == ':':
            path = path[1:]
        with open(path, "rb") as f:
            raw = f.read()
    else:
        timeout = source.get("timeout", 15)
        hdrs = source.get("headers", _UA)
        req = urllib.request.Request(url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read()

    records = source["parser"](raw)
    return records

def merge_inflation_sources(wb_data: list[dict], imf_data: list[dict]) -> list[dict]:
    current_year = datetime.date.today().year
    max_year = current_year + 1

    merged = {}
    for rec in (wb_data or []):
        yr = rec["Year"]
        val = rec.get("Value") if rec.get("Value") is not None else rec.get("InflationRate")
        if yr <= max_year and val is not None:
            merged[yr] = {
                "Year": yr,
                "InflationRate": round(val, 2),
                "source": "World Bank (FP.CPI.TOTL.ZG)",
            }

    for rec in (imf_data or []):
        yr = rec["Year"]
        val = rec.get("Value") if rec.get("Value") is not None else rec.get("InflationRate")
        if yr not in merged and yr <= max_year and val is not None:
            merged[yr] = {
                "Year": yr,
                "InflationRate": round(val, 2),
                "source": "IMF World Economic Outlook",
            }

    result = sorted(merged.values(), key=lambda x: x["Year"], reverse=True)
    return result

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 2: DATA CACHE MANAGER
# ═══════════════════════════════════════════════════════════════════════════════

logger = logging.getLogger("data_cache")
_log_handler = logging.StreamHandler()
_log_handler.setFormatter(logging.Formatter(
    "[%(asctime)s] %(levelname)s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
))
logger.addHandler(_log_handler)
logger.setLevel(logging.INFO)

def _data_hash(data) -> str:
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H%M%S")

def _now_iso_full() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def _derive_gold_inr(cache_dir: str) -> list[dict]:
    gold_path = os.path.join(cache_dir, "gold_prices_usd.json")
    fx_path = os.path.join(cache_dir, "usd_inr_rates.json")

    if not os.path.exists(gold_path) or not os.path.exists(fx_path):
        return []

    with open(gold_path, "r", encoding="utf-8") as f:
        gold_monthly = json.load(f)
    with open(fx_path, "r", encoding="utf-8") as f:
        fx_data = json.load(f)

    gold_yearly = _gold_to_yearly_avg(gold_monthly)
    gold_by_year = {r["Year"]: r["AvgPriceUSD_oz"] for r in gold_yearly}

    fx_by_year = {}
    if isinstance(fx_data, list):
        for entry in fx_data:
            fx_by_year[entry["Year"]] = entry["Rate"]
    elif isinstance(fx_data, dict) and "data" in fx_data:
        for entry in fx_data["data"]:
            fx_by_year[entry["Year"]] = entry["Rate"]

    TROY_OZ_TO_GRAMS = 31.1035
    result = []
    for year in sorted(set(gold_by_year.keys()) & set(fx_by_year.keys()), reverse=True):
        usd_per_oz = gold_by_year[year]
        inr_per_usd = fx_by_year[year]
        inr_per_gram = round((usd_per_oz * inr_per_usd) / TROY_OZ_TO_GRAMS, 2)
        result.append({
            "Year": year,
            "PriceINR_gram": inr_per_gram,
            "PriceUSD_oz": usd_per_oz,
            "FX_rate": inr_per_usd,
            "method": "api_derived",
            "sources": "LBMA gold price + ECB/Frankfurter FX rate",
        })
    return result

DERIVED_DATASETS = {
    "gold_prices_inr": _derive_gold_inr,
}

class DataCacheManager:
    DEFAULT_SYNC_INTERVAL_HOURS = 24
    MAX_RETRIES = 3

    def __init__(self, data_dir: str = None):
        if data_dir is None:
            data_dir = DATA_DIR

        self.data_dir = data_dir
        self.cache_dir = os.path.join(data_dir, "cache")
        self.versions_dir = os.path.join(data_dir, "versions")
        self.manifest_path = os.path.join(data_dir, "manifest.json")

        os.makedirs(self.cache_dir, exist_ok=True)
        os.makedirs(self.versions_dir, exist_ok=True)
        self.manifest = self._load_manifest()

        # Dynamic file sync logging - check if a FileHandler is already registered to avoid duplicate logging
        if not any(isinstance(h, logging.FileHandler) for h in logger.handlers):
            _file_handler = logging.FileHandler(
                os.path.join(data_dir, "api_sync.log"), encoding="utf-8"
            )
            _file_handler.setFormatter(logging.Formatter(
                "[%(asctime)s] %(levelname)s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
            ))
            logger.addHandler(_file_handler)

    def _load_manifest(self) -> dict:
        if os.path.exists(self.manifest_path):
            with open(self.manifest_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {
            "datasets": {},
            "sync_config": {
                "interval_hours": self.DEFAULT_SYNC_INTERVAL_HOURS,
                "last_full_sync": None,
            },
        }

    def _save_manifest(self):
        with open(self.manifest_path, "w", encoding="utf-8") as f:
            json.dump(self.manifest, f, indent=4, ensure_ascii=False)

    def get(self, dataset_name: str) -> list[dict] | None:
        cache_file = os.path.join(self.cache_dir, f"{dataset_name}.json")
        if os.path.exists(cache_file):
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f)
        # Check if a local seed exists in data/ directory as a fallback
        seed_file = os.path.join(self.data_dir, f"{dataset_name}.json")
        if os.path.exists(seed_file):
            with open(seed_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return None

    def _save_to_cache(self, dataset_name: str, records: list[dict], source_info: dict = None) -> bool:
        cache_file = os.path.join(self.cache_dir, f"{dataset_name}.json")
        new_hash = _data_hash(records)

        ds_meta = self.manifest["datasets"].get(dataset_name, {})
        old_hash = ds_meta.get("data_hash")
        changed = (old_hash != new_hash)

        if changed:
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(records, f, indent=4, ensure_ascii=False)

            version_num = ds_meta.get("current_version", 0) + 1
            version_dir = os.path.join(self.versions_dir, dataset_name)
            os.makedirs(version_dir, exist_ok=True)
            version_file = os.path.join(
                version_dir, f"v{version_num}_{_now_iso()}.json"
            )
            shutil.copy2(cache_file, version_file)

            self.manifest["datasets"][dataset_name] = {
                "source": (source_info or {}).get("attribution", "unknown"),
                "description": (source_info or {}).get("description", ""),
                "cache_file": f"cache/{dataset_name}.json",
                "last_synced": _now_iso_full(),
                "last_changed": _now_iso_full(),
                "current_version": version_num,
                "data_hash": new_hash,
                "record_count": len(records),
            }
            logger.info(f"[{dataset_name}] DATA CHANGED → v{version_num} ({len(records)} records)")
        else:
            if dataset_name in self.manifest["datasets"]:
                self.manifest["datasets"][dataset_name]["last_synced"] = _now_iso_full()
            logger.info(f"[{dataset_name}] unchanged (hash={new_hash[:12]}…)")

        self._save_manifest()
        return changed

    def sync_dataset(self, name: str) -> bool:
        if name not in DATA_SOURCES:
            logger.warning(f"[{name}] not in DATA_SOURCES registry, skipping")
            return False

        source = DATA_SOURCES[name]
        url = source.get("url") or source["url_fn"]()

        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                logger.info(f"[{name}] Fetching from {url[:80]}… (attempt {attempt})")
                records = fetch_source(name)
                if not records:
                    logger.warning(f"[{name}] API returned empty data")
                    return False
                return self._save_to_cache(name, records, source)
            except Exception as e:
                wait = 2 ** (attempt - 1)
                logger.error(f"[{name}] Attempt {attempt} failed: {e}")
                if attempt < self.MAX_RETRIES:
                    logger.info(f"[{name}] Retrying in {wait}s…")
                    time.sleep(wait)

        cached = self.get(name)
        if cached:
            logger.warning(f"[{name}] All retries failed. Using cached data.")
        return False

    def sync_derived(self, name: str) -> bool:
        if name not in DERIVED_DATASETS:
            return False
        try:
            records = DERIVED_DATASETS[name](self.cache_dir)
            if records:
                return self._save_to_cache(name, records, {
                    "attribution": "Derived from cached API data",
                    "description": f"Derived dataset: {name}",
                })
            return False
        except Exception as e:
            logger.error(f"[{name}] derivation failed: {e}")
            return False

    def sync_all(self) -> dict[str, bool]:
        results = {}
        logger.info("=" * 60)
        logger.info("STARTING FULL DATA SYNC")
        logger.info("=" * 60)

        for name in DATA_SOURCES:
            results[name] = self.sync_dataset(name)

        for name in DERIVED_DATASETS:
            results[name] = self.sync_derived(name)

        self.manifest["sync_config"]["last_full_sync"] = _now_iso_full()
        self._save_manifest()

        changed = [k for k, v in results.items() if v]
        logger.info("=" * 60)
        logger.info(f"SYNC COMPLETE — {len(changed)}/{len(results)} datasets changed")
        logger.info("=" * 60)
        return results

    def needs_sync(self) -> bool:
        last_sync = self.manifest["sync_config"].get("last_full_sync")
        if not last_sync:
            return True
        interval = self.manifest["sync_config"].get("interval_hours", self.DEFAULT_SYNC_INTERVAL_HOURS)
        try:
            last_dt = datetime.datetime.fromisoformat(last_sync.replace("Z", "+00:00"))
            age_hours = (datetime.datetime.now(datetime.timezone.utc) - last_dt).total_seconds() / 3600
            return age_hours >= interval
        except (ValueError, TypeError):
            return True

    def get_version_history(self, dataset_name: str) -> list[dict]:
        """List all version snapshots for a dataset."""
        version_dir = os.path.join(self.versions_dir, dataset_name)
        if not os.path.isdir(version_dir):
            return []
        versions = []
        for fname in sorted(os.listdir(version_dir)):
            fpath = os.path.join(version_dir, fname)
            stat = os.stat(fpath)
            versions.append({
                "file": fname,
                "path": fpath,
                "size_bytes": stat.st_size,
                "modified": datetime.datetime.fromtimestamp(
                    stat.st_mtime
                ).isoformat(),
            })
        return versions

# Global instance of DataCacheManager to prevent redundant disk reads of manifest.json
cache_mgr = DataCacheManager(DATA_DIR)

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 3: BACKGROUND SYNC ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

def sync_data_from_apis(base_dir=None):
    if base_dir is None:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(base_dir, "data")
    mgr = DataCacheManager(data_dir)
    mgr.sync_all()

def start_background_sync(base_dir=None, on_success_callback=None):
    def run():
        sync_data_from_apis(base_dir)
        if on_success_callback:
            on_success_callback()
    t = threading.Thread(target=run, name="DataCacheSync", daemon=True)
    t.start()
    return t

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 4: INFLATION LOGIC
# ═══════════════════════════════════════════════════════════════════════════════

def get_historical_inflation_rates():
    wb_data = cache_mgr.get("inflation_rates")
    imf_data = cache_mgr.get("imf_weo_inflation")

    if wb_data or imf_data:
        return merge_inflation_sources(wb_data, imf_data)

    path = os.path.join(BASE_DIR, 'inflation_rates.json')
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    return []

def convert_price_based_on_inflation(original_price, start_year, end_year):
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

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 5: GOODS BASKET CALCULATIONS
# ═══════════════════════════════════════════════════════════════════════════════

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
    milestones_path = os.path.join(DATA_DIR, "commodity_milestones.json")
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
    print(f"Note: Using hardcoded milestones fallback. (Error loading JSON milestones: {e})")

# If JSON load failed or was empty, initialize with default MILESTONES and default ref_source/source_url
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

def _get_direct_prices(source_name: str, price_field: str) -> dict[int, float]:
    data = cache_mgr.get(source_name)
    if not data:
        return {}
    return {rec["Year"]: rec[price_field] for rec in data if "Year" in rec and price_field in rec}

def get_price(item: dict, year: int) -> dict:
    label = item["label"]
    if label in LOADED_MILESTONES:
        val = interpolate_price(LOADED_MILESTONES[label]["milestones"], year)
        attr = LOADED_MILESTONES[label]["source"]
        url = LOADED_MILESTONES[label].get("source_url", "")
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

def basket_comparison(from_year: int, to_year: int) -> list[dict]:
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
# SECTION 6: CHARTS LOGIC (Matplotlib drawing & hover tooltips)
# ═══════════════════════════════════════════════════════════════════════════════

_hover_cids = {}

def _clear_hover(canvas):
    for cid in _hover_cids.pop(id(canvas), []):
        canvas.mpl_disconnect(cid)

def _register_cid(canvas, cid):
    _hover_cids.setdefault(id(canvas), []).append(cid)

def _make_annot(ax):
    return ax.annotate(
        '', xy=(0, 0), xytext=(0, 0),
        textcoords='offset points',
        bbox=dict(boxstyle='round,pad=0.7', fc='#0f172a',
                  ec='#334155', alpha=0.93, lw=0.8),
        fontsize=8.5, color='#f1f5f9',
        zorder=20, multialignment='left',
        annotation_clip=False,
    )

def _connect_bar_hover(canvas, ax, bar_container, data_by_year, tooltip_fn):
    annot = _make_annot(ax)
    annot.set_visible(False)
    rects = list(bar_container)

    def on_move(event):
        if event.inaxes != ax:
            if annot.get_visible():
                annot.set_visible(False)
                canvas.draw_idle()
            return

        hit = False
        for rect in rects:
            if rect.contains(event)[0]:
                xc    = rect.get_x() + rect.get_width() / 2
                yval  = rect.get_height()
                year  = int(round(xc))
                d     = data_by_year.get(year)
                if d is not None:
                    xlim  = ax.get_xlim()
                    mid_x = (xlim[0] + xlim[1]) / 2
                    ox    = -140 if xc > mid_x else 12
                    oy    = 12   if yval >= 0   else -90
                    annot.xyann = (ox, oy)
                    annot.xy    = (xc, yval)
                    annot.set_text(tooltip_fn(year, d))
                    annot.set_visible(True)
                    canvas.draw_idle()
                    hit = True
                break

        if not hit and annot.get_visible():
            annot.set_visible(False)
            canvas.draw_idle()

    cid = canvas.mpl_connect('motion_notify_event', on_move)
    _register_cid(canvas, cid)

def _infl_tooltip(infl_data, avg):
    def fn(year, rate):
        if rate < 0:      cat = 'Deflation'
        elif rate < 4:    cat = 'Low (0–4%)'
        elif rate < 7:    cat = 'Moderate (4–7%)'
        elif rate < 10:   cat = 'High (7–10%)'
        else:             cat = 'Very High (>10%)'

        vs_avg   = round(rate - avg, 2)
        sign     = '+' if vs_avg >= 0 else ''

        years_sorted = sorted(infl_data.keys())
        idx   = years_sorted.index(year) if year in years_sorted else -1
        prev_r = infl_data.get(years_sorted[idx-1]) if idx > 0 else None
        next_r = infl_data.get(years_sorted[idx+1]) if 0 <= idx < len(years_sorted)-1 else None
        prev_yr = years_sorted[idx-1] if idx > 0 else None
        next_yr = years_sorted[idx+1] if 0 <= idx < len(years_sorted)-1 else None

        lines = [
            f"Year       : {year}",
            f"Inflation  : {rate:.2f}%",
            f"Category   : {cat}",
            f"vs Average : {sign}{vs_avg:.2f} pp  (avg {avg:.2f}%)",
        ]
        if prev_r is not None:
            chg = round(rate - prev_r, 2)
            lines.append(f"vs {prev_yr}  : {chg:+.2f} pp  ({prev_r:.2f}% → {rate:.2f}%)")
        if next_r is not None:
            lines.append(f"Next ({next_yr}): {next_r:.2f}%")
        return '\n'.join(lines)
    return fn

def _fx_rate_tooltip(fx_data, avg_rate):
    def fn(year, entry):
        rate     = entry.get('Rate', 0)
        prev_r   = entry.get('PrevRate')
        chg_inr  = entry.get('ChangeINR')
        chg_pct  = entry.get('ChangePercent')
        vs_avg   = round(rate - avg_rate, 2)
        arrow    = '↑ Appreciation' if (chg_pct or 0) < 0 else ('↓ Depreciation' if (chg_pct or 0) > 0 else '→ Stable')

        lines = [
            f"Year         : {year}",
            f"Rate         : 1 USD = INR {rate:.2f}",
            f"vs Avg (INR {avg_rate:.2f}): {vs_avg:+.2f}",
        ]
        if prev_r is not None:
            lines.append(f"Prev Year    : INR {prev_r:.2f}  ({year-1})")
        if chg_inr is not None:
            lines.append(f"INR Change   : {chg_inr:+.2f} per USD")
        if chg_pct is not None:
            lines.append(f"YoY Change   : {chg_pct:+.2f}%")
        lines.append(f"Trend        : {arrow}")

        years_sorted = sorted(fx_data.keys())
        first_yr  = years_sorted[0]
        first_rate = fx_data[first_yr]['Rate']
        cumul = round((rate - first_rate) / first_rate * 100, 2)
        lines.append(f"Since {first_yr}    : {cumul:+.2f}%")
        return '\n'.join(lines)
    return fn

def _fx_chg_tooltip(fx_data, avg_chg):
    def fn(year, entry):
        chg_pct  = entry.get('ChangePercent') or 0
        rate     = entry.get('Rate', 0)
        prev_r   = entry.get('PrevRate')
        chg_inr  = entry.get('ChangeINR')
        vs_avg   = round(chg_pct - avg_chg, 2)
        arrow    = '↑ Appreciation' if chg_pct < 0 else ('↓ Depreciation' if chg_pct > 0 else '→ Stable')

        lines = [
            f"Year         : {year}",
            f"YoY Change   : {chg_pct:+.2f}%",
            f"Trend        : {arrow}",
            f"vs Avg ({avg_chg:.2f}%): {vs_avg:+.2f} pp",
            f"Rate ({year})   : INR {rate:.2f} / USD",
        ]
        if prev_r is not None:
            lines.append(f"Rate ({year-1})   : INR {prev_r:.2f} / USD")
        if chg_inr is not None:
            lines.append(f"INR Shift    : {chg_inr:+.2f} per USD")
        return '\n'.join(lines)
    return fn

def _bar_color_inflation(rate):
    if rate < 0:   return C_GREEN
    if rate < 4:   return '#86efac'
    if rate < 7:   return C_YELLOW
    if rate < 10:  return C_ORANGE
    return C_RED

def _bar_color_change(pct):
    return C_RED if pct > 0 else C_GREEN

def make_canvas(parent, fig):
    canvas = FigureCanvasTkAgg(fig, master=parent)
    canvas.get_tk_widget().pack(fill='both', expand=True)
    return canvas

def draw_inflation(ax, fig, canvas, infl_data, yr_from, yr_to):
    _clear_hover(canvas)
    years = [y for y in sorted(infl_data) if yr_from <= y <= yr_to]
    rates = [infl_data[y] for y in years]
    if not years:
        return None

    ax.clear()
    colors = [_bar_color_inflation(r) for r in rates]
    bars   = ax.bar(years, rates, color=colors, width=0.75,
                    zorder=2, edgecolor='white', linewidth=0.4)

    avg = sum(rates) / len(rates)
    ax.axhline(avg, color=C_BLUE, linewidth=1.6, linestyle='--', zorder=3)
    ax.axhline(0,   color='#475569', linewidth=0.8, zorder=3)
    ax.text(years[-1] + 0.5, avg, f' Avg {avg:.2f}%',
            va='center', fontsize=7.5, color=C_BLUE, fontweight='bold')

    threshold = max(abs(r) for r in rates) * 0.75
    for bar, yr, rate in zip(bars, years, rates):
        if abs(rate) >= threshold:
            ax.text(bar.get_x() + bar.get_width() / 2,
                    rate + (0.3 if rate >= 0 else -0.7),
                    f'{rate:.1f}%', ha='center', va='bottom',
                    fontsize=6.5, color='#f8fafc', fontweight='bold')

    ax.set_title(f'India CPI Inflation Rate  ({yr_from}–{yr_to})')
    ax.set_xlabel('Year')
    ax.set_ylabel('Inflation Rate (%)')
    ax.set_xlim(years[0] - 1, years[-1] + 1)

    legend = ax.legend(handles=[
        Patch(facecolor=C_GREEN,   label='Deflation (<0%)'),
        Patch(facecolor='#86efac', label='Low (0–4%)'),
        Patch(facecolor=C_YELLOW,  label='Moderate (4–7%)'),
        Patch(facecolor=C_ORANGE,  label='High (7–10%)'),
        Patch(facecolor=C_RED,     label='Very High (>10%)'),
    ], fontsize=7, loc='upper left', framealpha=0.9, ncol=2)
    legend.get_frame().set_facecolor('#1e293b')
    legend.get_frame().set_edgecolor('#334155')
    for text in legend.get_texts():
        text.set_color('#f8fafc')

    fig.tight_layout()
    data_by_year = {y: r for y, r in zip(years, rates)}
    _connect_bar_hover(canvas, ax, bars, data_by_year, _infl_tooltip(infl_data, avg))
    return round(avg, 2)

def draw_fx(ax_top, ax_bot, fig, canvas, fx_data, yr_from, yr_to):
    _clear_hover(canvas)
    years   = [y for y in sorted(fx_data) if yr_from <= y <= yr_to]
    rates   = [fx_data[y]['Rate'] for y in years]
    changes = [fx_data[y].get('ChangePercent') or 0 for y in years]
    if not years:
        return None, None

    # Top: absolute rate
    ax_top.clear()
    bars_top = ax_top.bar(years, rates, color=C_BLUE, width=0.75,
                          alpha=0.85, zorder=2, edgecolor='white', linewidth=0.4)
    avg_rate = sum(rates) / len(rates)
    ax_top.axhline(avg_rate, color=C_ORANGE, linewidth=1.6, linestyle='--', zorder=3)
    ax_top.text(years[-1] + 0.5, avg_rate, f' Avg {avg_rate:.2f}',
                va='center', fontsize=7.5, color=C_ORANGE, fontweight='bold')

    for i, (yr, rate) in enumerate(zip(years, rates)):
        if i % 5 == 0 or yr in (years[0], years[-1]):
            ax_top.text(yr, rate + avg_rate * 0.012, f'{rate:.0f}',
                        ha='center', va='bottom', fontsize=6.5, color='#cbd5e1')

    ax_top.set_title(f'USD/INR Exchange Rate  ({yr_from}–{yr_to})')
    ax_top.set_ylabel('INR per 1 USD')
    ax_top.set_xlim(years[0] - 1, years[-1] + 1)
    
    legend_top = ax_top.legend(handles=[
        Patch(facecolor=C_BLUE, alpha=0.85, label='INR/USD Rate'),
        plt.Line2D([0],[0], color=C_ORANGE, linestyle='--', label=f'Average  INR {avg_rate:.2f}'),
    ], fontsize=7.5, loc='upper left')
    legend_top.get_frame().set_facecolor('#1e293b')
    legend_top.get_frame().set_edgecolor('#334155')
    for text in legend_top.get_texts():
        text.set_color('#f8fafc')

    # Bottom: YoY % change
    ax_bot.clear()
    colors   = [_bar_color_change(c) for c in changes]
    bars_bot = ax_bot.bar(years, changes, color=colors, width=0.75,
                          zorder=2, edgecolor='white', linewidth=0.4)
    avg_chg  = sum(changes) / len(changes)
    ax_bot.axhline(avg_chg, color=C_BLUE, linewidth=1.5, linestyle='--', zorder=3)
    ax_bot.axhline(0,       color='#475569', linewidth=0.8, zorder=3)
    ax_bot.text(years[-1] + 0.5, avg_chg, f' Avg {avg_chg:.2f}%',
                va='center', fontsize=7.5, color=C_BLUE, fontweight='bold')

    ax_bot.set_title('YoY Change in INR vs USD')
    ax_bot.set_ylabel('Change (%)')
    ax_bot.set_xlabel('Year')
    ax_bot.set_xlim(years[0] - 1, years[-1] + 1)
    
    legend_bot = ax_bot.legend(handles=[
        Patch(facecolor=C_RED,   label='Depreciation (INR weakened)'),
        Patch(facecolor=C_GREEN, label='Appreciation (INR strengthened)'),
        plt.Line2D([0],[0], color=C_BLUE, linestyle='--', label=f'Average  {avg_chg:.2f}%'),
    ], fontsize=7, loc='upper left', framealpha=0.9)
    legend_bot.get_frame().set_facecolor('#1e293b')
    legend_bot.get_frame().set_edgecolor('#334155')
    for text in legend_bot.get_texts():
        text.set_color('#f8fafc')

    fig.tight_layout()
    fig.subplots_adjust(hspace=0.55)

    data_by_year = {y: fx_data[y] for y in years}
    _connect_bar_hover(canvas, ax_top, bars_top, data_by_year, _fx_rate_tooltip(fx_data, avg_rate))
    _connect_bar_hover(canvas, ax_bot, bars_bot, data_by_year,
                       _fx_chg_tooltip(fx_data, avg_chg))

    return round(avg_rate, 2), round(avg_chg, 2)

# ── Feature 1: Draw Real Interest Rates ───────────────────────────────────────
def draw_real_rates(ax, fig, canvas, nominal_data, inflation_data, yr_from, yr_to, country_name):
    """Draw nominal rate, inflation, and real rate."""
    _clear_hover(canvas)
    
    years = [y for y in sorted(nominal_data) if yr_from <= y <= yr_to and y in inflation_data]
    if not years:
        ax.clear()
        canvas.draw()
        return None
        
    nom_rates = [nominal_data[y] for y in years]
    inf_rates = [inflation_data[y] for y in years]
    real_rates = [n - i for n, i in zip(nom_rates, inf_rates)]
    
    ax.clear()
    
    ax.plot(years, nom_rates, color=C_BLUE, linewidth=2, label="Nominal Policy Rate", zorder=3)
    ax.plot(years, inf_rates, color=C_ORANGE, linewidth=2, label="CPI Inflation", zorder=3)
    ax.plot(years, real_rates, color='#10b981', linewidth=2.5, label="Real Interest Rate", zorder=4)
    
    ax.axhline(0, color='#475569', linewidth=1, zorder=2)
    
    # Fill between for real rate positive/negative
    ax.fill_between(years, 0, real_rates, where=[r >= 0 for r in real_rates], color='#10b981', alpha=0.2, zorder=1)
    ax.fill_between(years, 0, real_rates, where=[r < 0 for r in real_rates], color=C_RED, alpha=0.3, zorder=1)
    
    ax.set_title(f'{country_name} Real Interest Rate Tracker ({yr_from}–{yr_to})')
    ax.set_ylabel('Rate (%)')
    ax.set_xlim(years[0] - 1 if years else yr_from, years[-1] + 1 if years else yr_to)
    
    ax.legend(fontsize=8, loc='upper left')
    fig.tight_layout()
    canvas.draw()
    
    return real_rates[-1] if real_rates else 0


# ── Feature 2: Draw Wealth Erosion Timeline ───────────────────────────────────
def draw_wealth_erosion(ax, fig, canvas, amount, base_rate, yr_from, yr_to):
    """Draw decay of purchasing power over time."""
    _clear_hover(canvas)
    ax.clear()
    
    if yr_to <= yr_from or base_rate == 0:
        canvas.draw()
        return 0
        
    years = list(range(yr_from, yr_to + 1))
    decay_values = [amount / ((1 + base_rate/100) ** (y - yr_from)) for y in years]
    
    ax.plot(years, decay_values, color=C_RED, linewidth=2.5, zorder=3)
    ax.fill_between(years, 0, decay_values, color=C_RED, alpha=0.15, zorder=1)
    
    halving_val = amount / 2.0
    halving_year = None
    for y, v in zip(years, decay_values):
        if v <= halving_val:
            halving_year = y
            break
            
    if halving_year:
        ax.axhline(halving_val, color=C_YELLOW, linestyle='--', linewidth=1.5, zorder=2)
        ax.axvline(halving_year, color=C_YELLOW, linestyle='--', linewidth=1.5, zorder=2)
        ax.plot([halving_year], [halving_val], marker='o', markersize=8, color=C_YELLOW, zorder=4)
        ax.text(halving_year + 0.5, halving_val * 1.05, f'Halves by {halving_year}', 
                color=C_YELLOW, fontweight='bold', fontsize=9)
    
    import matplotlib.ticker as ticker
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, p: f'₹{x:,.0f}'))
    
    ax.set_title(f'Wealth Erosion Timeline: ₹{amount:,.0f} at {base_rate:.1f}% Inflation')
    ax.set_ylabel('Real Purchasing Power (₹)')
    ax.set_xlim(years[0], years[-1])
    ax.set_ylim(0, amount * 1.1)
    
    fig.tight_layout()
    canvas.draw()
    
    return halving_year


# ── Feature 3: Draw Multi-Country Inflation ───────────────────────────────────
def draw_multi_country_inflation(ax, fig, canvas, multi_data, selected_countries, yr_from, yr_to):
    """Draw comparative inflation lines for multiple countries."""
    _clear_hover(canvas)
    ax.clear()
    
    colors = ['#2563eb', '#dc2626', '#16a34a', '#ea580c', '#9333ea', '#0891b2']
    
    plotted = 0
    for idx, country_code in enumerate(selected_countries):
        if country_code not in multi_data: continue
        
        c_data = multi_data[country_code]
        years = [y for y in sorted(c_data) if yr_from <= y <= yr_to]
        if not years: continue
            
        rates = [c_data[y] for y in years]
        c_color = colors[idx % len(colors)]
        
        ax.plot(years, rates, color=c_color, linewidth=2, label=country_code, zorder=3)
        plotted += 1
        
    if plotted > 0:
        ax.axhline(0, color='#475569', linewidth=1, zorder=2)
        ax.set_title(f'Multi-Country CPI Inflation ({yr_from}–{yr_to})')
        ax.set_ylabel('Inflation Rate (%)')
        ax.set_xlim(yr_from, yr_to)
        ax.legend(fontsize=8, loc='upper left', ncol=3)
    else:
        ax.text(0.5, 0.5, 'No data for selected countries/years', 
                ha='center', va='center', transform=ax.transAxes)
                
    fig.tight_layout()
    canvas.draw()
    return plotted


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 7: GUI COMPONENT & OBSERVER INTERFACE
# ═══════════════════════════════════════════════════════════════════════════════

infl_raw = []
infl_data = {}
fx_raw = []
fx_data = {}
INFL_YEARS = []
FX_YEARS = []

policy_rates = {"IND": {}, "USA": {}, "DEU": {}}
multi_infl = {}

def load_ui_data_from_cache():
    global infl_raw, infl_data, fx_raw, fx_data, INFL_YEARS, FX_YEARS
    global policy_rates, multi_infl
    
    wb_infl = cache_mgr.get("inflation_rates") or []
    imf_infl = cache_mgr.get("imf_weo_inflation") or []

    infl_raw = merge_inflation_sources(wb_infl, imf_infl)
    infl_data = {e['Year']: e['InflationRate'] for e in infl_raw}

    fx_raw = cache_mgr.get("usd_inr_rates") or []
    fx_data = {e['Year']: e for e in fx_raw}

    INFL_YEARS = sorted(infl_data.keys())
    FX_YEARS = sorted(fx_data.keys())
    
    # Load new data from EconomyDatabase for features 5,6,7
    from database import EconomyDatabase
    db = EconomyDatabase(DATA_DIR)
    
    try:
        # Load policy rates
        ind_repo = db.get_validated_series("fred_in_repo_rate", "IND")
        policy_rates["IND"] = {r["Year"]: r["Value"] for r in ind_repo} if ind_repo else {}
        
        us_funds = db.get_validated_series("fred_us_funds_rate", "USA")
        policy_rates["USA"] = {r["Year"]: r["Value"] for r in us_funds} if us_funds else {}
        
        eu_depo = db.get_validated_series("fred_eu_deposit_rate", "DEU")
        policy_rates["DEU"] = {r["Year"]: r["Value"] for r in eu_depo} if eu_depo else {}
        
        # Load multi-country inflation
        countries = ["IND", "USA", "CHN", "JPN", "DEU", "GBR"]
        for c in countries:
            c_infl = db.get_validated_series("wb_inflation_rate", c)
            if c_infl:
                multi_infl[c] = {r["Year"]: r["Value"] for r in c_infl}
    except Exception as e:
        print(f"Warning: Could not load extra series for new tabs from DB: {e}")


# Load data on startup
load_ui_data_from_cache()

def reload_ui_data():
    try:
        load_ui_data_from_cache()
        print("Main dashboard successfully refreshed with newly synced REST API data.")
    except Exception as e:
        print(f"Error reloading synced data: {e}")

def run_gui():
    # ── Color Palette (Slate Premium Dark Mode) ──────────────────────────────
    BG       = '#0f172a'  # Slate-900 (Deep app background)
    CARD_BG  = '#1e293b'  # Slate-800 (Cards and panels background)
    BORDER   = '#334155'  # Slate-700 (Dividers and outer card outlines)
    ACCENT   = '#3b82f6'  # Blue-500 (Interactive highlights)
    RED      = '#f87171'  # Soft red for warnings/increases
    GREEN    = '#4ade80'  # Soft green for success/decreases
    TEXT     = '#f8fafc'  # Off-white main text
    SUBTEXT  = '#94a3b8'  # Muted grey sub-text

    root = tk.Tk()
    root.title("India Economic Observatory — CPI Inflation & FX Tracker")
    root.geometry("1000x700")
    root.configure(bg=BG)
    root.resizable(True, True)

    style = ttk.Style()
    style.theme_use('clam')
    
    # Configure global styling for widgets
    style.configure('.',             background=BG, foreground=TEXT, font=('Segoe UI', 9))
    style.configure('TFrame',        background=BG)
    style.configure('TLabel',        background=BG, foreground=TEXT)
    style.configure('TRadiobutton',  background=BG, foreground=TEXT, focuscolor=BG)
    
    style.configure('TNotebook',     background=BG, borderwidth=0, highlightthickness=0)
    style.configure('TNotebook.Tab',
                    font=('Segoe UI', 9, 'bold'),
                    padding=[14, 4],
                    background=CARD_BG,
                    foreground=SUBTEXT)
    style.map('TNotebook.Tab',
              background=[('selected', ACCENT), ('!selected', CARD_BG)],
              foreground=[('selected', '#ffffff'), ('!selected', SUBTEXT)])
    
    style.configure('TButton',       font=('Segoe UI', 9, 'bold'), padding=6, background=ACCENT, foreground='#ffffff')
    style.map('TButton',
              background=[('active', '#2563eb'), ('!active', ACCENT)],
              foreground=[('active', '#ffffff'), ('!active', '#ffffff')])
              
    style.configure("Header.TButton", font=('Segoe UI', 8, 'bold'), padding=3)

    style.configure('TCombobox',     fieldbackground=BORDER, background=CARD_BG, foreground=TEXT)
    style.map('TCombobox',
              fieldbackground=[('readonly', BORDER)],
              background=[('readonly', CARD_BG)],
              foreground=[('readonly', TEXT)])

    style.configure("Treeview",
                    background=CARD_BG,
                    rowheight=26,
                    fieldbackground=CARD_BG,
                    font=('Segoe UI', 9))
    # CRITICAL: The clam theme injects foreground/background map entries
    # for states like !disabled+!selected that override tag_configure colors.
    # We must explicitly clear them by providing empty-string fallbacks.
    style.map("Treeview",
              foreground=[('selected', '#ffffff')],
              background=[('selected', ACCENT)])
    style.configure("Treeview.Heading",
                    background=BORDER,
                    foreground=TEXT,
                    font=('Segoe UI', 9, 'bold'))
    style.map("Treeview.Heading",
              background=[('active', '#475569'), ('!active', BORDER)],
              foreground=[('active', '#ffffff'), ('!active', TEXT)])
              
    style.configure("TScrollbar", gripcount=0, background=BORDER, troughcolor=BG, bordercolor=BG)

    # ── HEADER OBSERVATION PANEL ──────────────────────────────────────────────
    header = tk.Frame(root, bg=CARD_BG, height=65)
    header.pack(fill='x', side='top')
    
    title_frame = tk.Frame(header, bg=CARD_BG)
    title_frame.pack(side='left', padx=16, pady=8)
    tk.Label(title_frame, text="India Economic Observatory", font=('Segoe UI', 13, 'bold'), fg=TEXT, bg=CARD_BG).pack(anchor='w')
    tk.Label(title_frame, text="CPI Inflation & USD/INR Exchange Analysis", font=('Segoe UI', 8), fg=SUBTEXT, bg=CARD_BG).pack(anchor='w')
    
    sync_frame = tk.Frame(header, bg=CARD_BG)
    sync_frame.pack(side='right', padx=16, pady=8)
    
    # Format and show last sync timestamp
    last_sync = cache_mgr.manifest["sync_config"].get("last_full_sync", "")
    if last_sync:
        try:
            dt = datetime.datetime.fromisoformat(last_sync.replace("Z", "+00:00"))
            last_sync_str = dt.strftime("%Y-%m-%d %H:%M")
        except Exception:
            last_sync_str = last_sync[:16]
    else:
        last_sync_str = "Never"
        
    status_lbl = tk.Label(sync_frame, text=f"Status: Live (Synced: {last_sync_str})", font=('Segoe UI', 8, 'bold'), fg=GREEN, bg=CARD_BG)
    status_lbl.pack(side='left', padx=10)
    
    # Sync trigger thread handler
    def trigger_sync():
        sync_btn.config(state="disabled", text="Syncing...")
        status_lbl.config(text="Status: Syncing cache database in background...", fg=C_YELLOW)
        
        def on_sync_done():
            root.after(0, reload_ui_and_refresh_views)
            
        def reload_ui_and_refresh_views():
            try:
                load_ui_data_from_cache()
                status_lbl.config(text=f"Status: Live (Last synced: {datetime.datetime.now().strftime('%H:%M:%S')})", fg=GREEN)
                from_combo.config(values=INFL_YEARS)
                to_combo.config(values=INFL_YEARS)
                messagebox.showinfo("Sync Success", "Database successfully synced and UI observations updated!")
            except Exception as e:
                status_lbl.config(text="Status: Sync Error", fg=RED)
                messagebox.showerror("Sync Error", f"Error reloading synced data: {e}")
            finally:
                sync_btn.config(state="normal", text="🔄 Sync Now")
                
        start_background_sync(os.path.dirname(DATA_DIR), on_sync_done)

    sync_btn = ttk.Button(sync_frame, text="🔄 Sync Now", command=trigger_sync, style="Header.TButton")
    sync_btn.pack(side='left')

    # ── TABS NOTEBOOK ──────────────────────────────────────────────────────────
    notebook = ttk.Notebook(root)
    notebook.pack(fill='both', expand=True, padx=12, pady=10)

    def card(parent, row, col, title="", rowspan=1, colspan=1):
        outer = tk.Frame(parent, bg=BORDER, padx=1, pady=1)
        outer.grid(row=row, column=col, rowspan=rowspan, columnspan=colspan, sticky='nsew', padx=5, pady=5)
        inner = tk.Frame(outer, bg=CARD_BG, padx=14, pady=10)
        inner.pack(fill='both', expand=True)
        if title:
            tk.Label(inner, text=title, font=('Segoe UI', 8, 'bold'), fg=SUBTEXT, bg=CARD_BG).pack(anchor='w', pady=(0, 6))
        return inner

    def sep(parent):
        tk.Frame(parent, bg=BORDER, height=1).pack(fill='x', pady=6)

    def field(parent, label, default, width=10):
        f = tk.Frame(parent, bg=BG); f.pack(side='left', padx=8)
        tk.Label(f, text=label, font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(anchor='w')
        # Styled entry box
        e = tk.Entry(f, width=width, bg=BORDER, fg=TEXT, insertbackground=TEXT, bd=0, relief='flat', highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
        e.pack(pady=2)
        e.insert(0, default)
        return e

    def big_lbl(parent, txt='', color=TEXT, size=14):
        return tk.Label(parent, text=txt, font=('Segoe UI', size, 'bold'), fg=color, bg=CARD_BG)

    def small_lbl(parent, txt='', color=SUBTEXT):
        return tk.Label(parent, text=txt, font=('Segoe UI', 9), fg=color, bg=CARD_BG)

    def ctrl_row(parent, lbl_text, entry_default, btn_text, btn_cmd, width=6):
        f = tk.Frame(parent, bg=BG); f.pack(fill='x', padx=14, pady=(12, 4))
        tk.Label(f, text='From:', font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(0,3))
        ef = tk.Entry(f, width=width, bg=BORDER, fg=TEXT, insertbackground=TEXT, bd=0, relief='flat', highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
        ef.pack(side='left', padx=2)
        ef.insert(0, entry_default[0])
        tk.Label(f, text='To:', font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(10,3))
        et = tk.Entry(f, width=width, bg=BORDER, fg=TEXT, insertbackground=TEXT, bd=0, relief='flat', highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
        et.pack(side='left', padx=2)
        et.insert(0, entry_default[1])
        ttk.Button(f, text=btn_text, command=btn_cmd, width=14).pack(side='left', padx=12)
        avg_lbl = tk.Label(f, text='', font=('Segoe UI', 9, 'bold'), fg=ACCENT, bg=BG)
        avg_lbl.pack(side='left')
        return ef, et, avg_lbl

    # ════════════════════════════════════════════════════════════════════════════
    # TAB 1 — COMBINED CALCULATOR
    # ════════════════════════════════════════════════════════════════════════════
    t1 = ttk.Frame(notebook, padding=0)
    notebook.add(t1, text='  Calculator  ')

    inp = tk.Frame(t1, bg=BG); inp.pack(fill='x', padx=14, pady=(14, 6))
    e_amt   = field(inp, "Amount (INR)", "10000", 14)
    e_from  = field(inp, "From Year",    "2000",   8)
    e_to    = field(inp, "To Year",      "2024",   8)

    fxd_f = tk.Frame(inp, bg=BG); fxd_f.pack(side='left', padx=8)
    tk.Label(fxd_f, text="FX Direction", font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(anchor='w')
    fx_dir = tk.StringVar(value='USD_TO_INR')
    ttk.Radiobutton(fxd_f, text="USD→INR", variable=fx_dir, value='USD_TO_INR').pack(anchor='w')
    ttk.Radiobutton(fxd_f, text="INR→USD", variable=fx_dir, value='INR_TO_USD').pack(anchor='w')

    btn_f = tk.Frame(inp, bg=BG); btn_f.pack(side='left', padx=16)
    tk.Label(btn_f, text=' ', bg=BG).pack()
    ttk.Button(btn_f, text="Calculate", command=lambda: do_calc(), width=14).pack()

    rg = tk.Frame(t1, bg=BG); rg.pack(fill='both', expand=True, padx=14, pady=6)
    for c in range(3): rg.columnconfigure(c, weight=1)
    rg.rowconfigure(0, weight=1)

    c1 = card(rg, 0, 0, "INFLATION IMPACT  (India CPI)")
    c1_from = small_lbl(c1); c1_from.pack(anchor='w')
    c1_to   = small_lbl(c1, color=TEXT); c1_to.pack(anchor='w')
    sep(c1)
    c1_big  = big_lbl(c1, color=ACCENT, size=22); c1_big.pack()
    c1_sub  = small_lbl(c1); c1_sub.pack(pady=(2, 0))
    c1_yrs  = small_lbl(c1); c1_yrs.pack()

    c2 = card(rg, 0, 1, "USD / INR RATE CHANGE")
    c2_r1   = small_lbl(c2); c2_r1.pack(anchor='w')
    c2_r2   = small_lbl(c2, color=TEXT); c2_r2.pack(anchor='w')
    sep(c2)
    c2_inr  = big_lbl(c2, size=18); c2_inr.pack()
    c2_pct  = small_lbl(c2); c2_pct.pack(pady=(2, 0))
    c2_trnd = small_lbl(c2); c2_trnd.pack()

    c3 = card(rg, 0, 2, "COMBINED PURCHASING POWER")
    c3_a    = small_lbl(c3); c3_a.pack(anchor='w')
    c3_b    = small_lbl(c3, color=TEXT); c3_b.pack(anchor='w')
    sep(c3)
    c3_big  = big_lbl(c3, size=18); c3_big.pack()
    c3_pct  = small_lbl(c3); c3_pct.pack(pady=(2, 0))
    c3_note = tk.Label(c3, text='', font=('Segoe UI', 8), fg=SUBTEXT, bg=CARD_BG, wraplength=240, justify='left')
    c3_note.pack(pady=(4, 0), anchor='w')

    def do_calc():
        try:
            amt     = float(e_amt.get())
            yr_from = int(e_from.get())
            yr_to   = int(e_to.get())
        except ValueError:
            messagebox.showerror("Invalid Input", "Enter valid numbers."); return
        if yr_from >= yr_to:
            messagebox.showerror("Error", "To Year must be greater than From Year."); return

        inflated   = convert_price_based_on_inflation(amt, yr_from, yr_to)
        factor     = round(inflated / amt, 3)
        real_worth = round(amt / factor, 2)
        depr_pct   = round((real_worth - amt) / amt * 100, 2)

        c1_from.config(text=f"INR {amt:,.2f}  in  {yr_from}  (original)")
        c1_to.config(  text=f"Real worth in {yr_to}  :  INR {real_worth:,.2f}  \u2193")
        c1_big.config( text=f"{depr_pct:.2f}%", fg=RED)
        c1_sub.config( text=f"Purchasing power LOST  |  Inflation: {factor}\u00d7")
        c1_yrs.config( text=f"(Need INR {inflated:,.2f} in {yr_to} for same buying power)")

        df = fx_data.get(yr_from); dt = fx_data.get(yr_to)
        if df and dt:
            rf, rt    = df['Rate'], dt['Rate']
            rate_diff = round(rt - rf, 2)
            rate_pct  = round(rate_diff / rf * 100, 2)
            trend     = "INR Depreciation" if rate_diff > 0 else "INR Appreciation"
            diff_col  = RED if rate_diff > 0 else GREEN

            usd_orig    = round(amt        / rf, 2)
            usd_real    = round(real_worth / rt, 2)
            comb_loss   = round((usd_real - usd_orig) / usd_orig * 100, 2)
            comb_col    = RED if comb_loss < 0 else GREEN

            c2_r1.config( text=f"1 USD = INR {rf:.2f}   ({yr_from})")
            c2_r2.config( text=f"1 USD = INR {rt:.2f}   ({yr_to})")
            c2_inr.config(text=f"INR {rate_diff:+.2f} / USD", fg=diff_col)
            c2_pct.config(text=f"Rate change: {rate_pct:+.2f}%   |   {trend}")
            c2_trnd.config(
                text=(f"Real USD worth: USD {usd_orig:,.2f} ({yr_from}) "
                      f"\u2192 USD {usd_real:,.2f} ({yr_to})   [{comb_loss:.2f}%]"),
                fg=comb_col)

            inr_real_usd   = round(real_worth / rt, 2)
            usd_in_inr_now = round(usd_orig * rt, 2)
            usd_advantage  = round(usd_in_inr_now / real_worth, 2)

            infl_mult  = round(1 / factor, 4)
            fx_mult    = round(rf / rt, 4)
            comb_mult  = round(infl_mult * fx_mult, 4)
            comb_pct   = round(comb_mult * 100, 2)

            c3_a.config(text=(
                f"INR {amt:,.0f}"
                f"  \u2192[\u00f7{factor} infl]\u2192  INR {real_worth:,.2f}"
                f"  \u2192[\u00f7{rt:.2f} FX]\u2192  USD {inr_real_usd:,.2f}"))

            c3_b.config(text=(
                f"USD {usd_orig:,.2f} held"
                f"  \u2192[no infl loss]\u2192  USD {usd_orig:,.2f}"
                f"  \u2192[\u00d7{rt:.2f} FX]\u2192  INR {usd_in_inr_now:,.2f}"))

            c3_big.config(text=f"{comb_loss:.2f}%", fg=comb_col)
            c3_pct.config(text=(
                f"(1\u00f7{factor})\u00d7({rf:.2f}\u00f7{rt:.2f})"
                f" = {infl_mult}\u00d7{fx_mult} = {comb_mult}"
                f"  \u2192  only {comb_pct}% of original USD value survives"))

            c3_note.config(text=(
                f"Inflation alone eats {round((1-infl_mult)*100,2):.2f}% of domestic value.  "
                f"FX shift cuts dollar value by {round((1-fx_mult)*100,2):.2f}%.  "
                f"Together they compound to {comb_loss:.2f}% real USD loss.  "
                f"Holding USD gives {usd_advantage}\u00d7 more INR value in {yr_to}."))
        else:
            for w in (c2_r1, c2_r2, c2_inr, c2_pct, c2_trnd, c3_a, c3_b, c3_big, c3_pct, c3_note):
                w.config(text="No FX data" if w in (c2_r1,) else "")

    # ════════════════════════════════════════════════════════════════════════════
    # TAB 2 — GOODS BASKET COMPARISON (New Interactive Observer Tab)
    # ════════════════════════════════════════════════════════════════════════════
    t2 = ttk.Frame(notebook, padding=0)
    notebook.add(t2, text='  Goods Basket  ')

    ctrl = tk.Frame(t2, bg=BG)
    ctrl.pack(fill='x', padx=14, pady=(12, 6))

    tk.Label(ctrl, text="Compare Prices From:", font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=4)
    from_combo = ttk.Combobox(ctrl, values=INFL_YEARS, width=8, state="readonly")
    from_combo.pack(side='left', padx=4)
    from_combo.set("2000")

    tk.Label(ctrl, text="To:", font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=4)
    to_combo = ttk.Combobox(ctrl, values=INFL_YEARS, width=8, state="readonly")
    to_combo.pack(side='left', padx=4)
    to_combo.set("2024")

    # Goods comparative side-by-side layout setup
    tree_frame = tk.Frame(t2, bg=BG)
    tree_frame.pack(fill='both', expand=True, padx=14, pady=6)

    # Left Pane: Inflation Basket (INR)
    left_pane = tk.Frame(tree_frame, bg=BG)
    left_pane.pack(side="left", fill="both", expand=True, padx=(0, 6))
    tk.Label(left_pane, text="Inflation Basket (INR Prices & Erosion)", font=('Segoe UI', 10, 'bold'), fg=SUBTEXT, bg=BG).pack(anchor='w', pady=(0, 4))

    cols_left = ("icon", "label", "category", "price_from", "price_to", "change", "percent", "depreciation")
    tree_left = ttk.Treeview(left_pane, columns=cols_left, show="headings", selectmode="browse")

    tree_left.heading("icon", text="")
    tree_left.heading("label", text="Basket Item")
    tree_left.heading("category", text="Category")
    tree_left.heading("price_from", text="Price Then")
    tree_left.heading("price_to", text="Price Now")
    tree_left.heading("change", text="Change")
    tree_left.heading("percent", text="% Change")
    tree_left.heading("depreciation", text="Cash Depr. %")

    tree_left.column("icon", width=30, minwidth=30, anchor="center")
    tree_left.column("label", width=120, minwidth=80, anchor="w")
    tree_left.column("category", width=80, minwidth=60, anchor="center")
    tree_left.column("price_from", width=80, minwidth=60, anchor="e")
    tree_left.column("price_to", width=80, minwidth=60, anchor="e")
    tree_left.column("change", width=80, minwidth=60, anchor="e")
    tree_left.column("percent", width=70, minwidth=50, anchor="e")
    tree_left.column("depreciation", width=80, minwidth=60, anchor="e")

    scrollbar_left = ttk.Scrollbar(left_pane, orient="vertical", command=tree_left.yview)
    tree_left.configure(yscrollcommand=scrollbar_left.set)
    tree_left.pack(side="left", fill="both", expand=True)
    scrollbar_left.pack(side="right", fill="y")

    # Right Pane: Purchasing Power Comparison
    right_pane = tk.Frame(tree_frame, bg=BG)
    right_pane.pack(side="left", fill="both", expand=True, padx=(6, 0))
    tk.Label(right_pane, text="Purchasing Power Comparison (INR vs USD)", font=('Segoe UI', 10, 'bold'), fg=SUBTEXT, bg=BG).pack(anchor='w', pady=(0, 4))

    cols_right = ("icon", "label", "inr_held", "usd_held", "usd_benefit")
    tree_right = ttk.Treeview(right_pane, columns=cols_right, show="headings", selectmode="browse")

    tree_right.heading("icon", text="")
    tree_right.heading("label", text="Basket Item")
    tree_right.heading("inr_held", text="INR Held (Buys %)")
    tree_right.heading("usd_held", text="USD Held (Buys %)")
    tree_right.heading("usd_benefit", text="USD PP Change")

    tree_right.column("icon", width=30, minwidth=30, anchor="center")
    tree_right.column("label", width=130, minwidth=80, anchor="w")
    tree_right.column("inr_held", width=110, minwidth=80, anchor="e")
    tree_right.column("usd_held", width=110, minwidth=80, anchor="e")
    tree_right.column("usd_benefit", width=80, minwidth=50, anchor="center")

    scrollbar_right = ttk.Scrollbar(right_pane, orient="vertical", command=tree_right.yview)
    tree_right.configure(yscrollcommand=scrollbar_right.set)
    tree_right.pack(side="left", fill="both", expand=True)
    scrollbar_right.pack(side="right", fill="y")

    # Alternating row tag definitions and color-coding for both tables
    for tree in (tree_left, tree_right):
        tree.tag_configure('even', background=CARD_BG, foreground=TEXT)
        tree.tag_configure('odd', background='#162030', foreground=TEXT)
        tree.tag_configure('even_red_text', background=CARD_BG, foreground='#FF6B6B')
        tree.tag_configure('odd_red_text', background='#162030', foreground='#FF6B6B')
        tree.tag_configure('even_green_text', background=CARD_BG, foreground='#51CF66')
        tree.tag_configure('odd_green_text', background='#162030', foreground='#51CF66')
        tree.tag_configure('even_orange_text', background=CARD_BG, foreground='#FFD166')
        tree.tag_configure('odd_orange_text', background='#162030', foreground='#FFD166')

    summary_frame = tk.Frame(t2, bg=CARD_BG, height=40, bd=0, highlightthickness=1, highlightbackground=BORDER)
    summary_frame.pack(fill='x', padx=14, pady=(6, 12))

    summary_lbl = tk.Label(summary_frame, text="", font=('Segoe UI', 10, 'bold'), fg=TEXT, bg=CARD_BG)
    summary_lbl.pack(pady=8)

    def populate_basket():
        for item in tree_left.get_children():
            tree_left.delete(item)
        for item in tree_right.get_children():
            tree_right.delete(item)
        try:
            yf = int(from_combo.get())
            yt = int(to_combo.get())
        except ValueError:
            return

        rows = basket_comparison(yf, yt)
        total_from = 0.0
        total_to = 0.0

        df = fx_data.get(yf)
        dt = fx_data.get(yt)
        if df and dt:
            rf, rt = df['Rate'], dt['Rate']
        else:
            rf, rt = None, None

        for i, r in enumerate(rows):
            tag = 'even' if i % 2 == 0 else 'odd'
            pf = r['price_from']
            pt = r['price_to']
            chg = r['change_inr']
            pct = r['change_pct']

            # Left Pane values
            if pf == 0.0 or pt == 0.0:
                pf_str = "N/A" if pf == 0.0 else f"₹{pf:,.0f}"
                pt_str = "N/A" if pt == 0.0 else f"₹{pt:,.0f}"
                chg_str = "N/A"
                pct_str = "N/A"
                depr_str = "N/A"
            else:
                pf_str = f"₹{pf:,.2f}" if pf < 100 else f"₹{pf:,.0f}"
                pt_str = f"₹{pt:,.2f}" if pt < 100 else f"₹{pt:,.0f}"
                chg_str = f"₹{chg:,.2f}" if chg == 0 else (f"+₹{chg:,.2f}" if chg > 0 else f"-₹{abs(chg):,.2f}")
                pct_str = f"{pct:.1f}%" if pct == 0 else (f"+{pct:.1f}%" if pct > 0 else f"{pct:.1f}%")
                cash_depr = round((pf - pt) / pt * 100, 1) if pt else 0.0
                depr_str = f"{cash_depr:+.1f}%" if cash_depr else "0.0%"

            # Color-coding for Left Pane (Inflation Basket) based on price % change
            if pf == 0.0 or pt == 0.0:
                color_tag = 'even'
            elif pct < 0:
                color_tag = 'green_text'
            elif pct >= 100:
                color_tag = 'red_text'
            else:
                color_tag = 'orange_text'

            left_tag_name = tag if color_tag == 'even' else f"{tag}_{color_tag}"

            tree_left.insert("", "end", values=(
                r['icon'],
                r['label'],
                r['category'],
                pf_str,
                pt_str,
                chg_str,
                pct_str,
                depr_str
            ), tags=(left_tag_name,))

            # Right Pane values
            if pf == 0.0 or pt == 0.0:
                inr_held_str = "N/A"
                usd_held_str = "N/A"
                benefit_str = "N/A"
                right_color_tag = 'even'
            else:
                inr_buys_pct = (pf / pt * 100) if pt else 0.0
                inr_held_str = f"₹{pf:,.0f} ({inr_buys_pct:.1f}%)" if pf >= 1000 else f"₹{pf:,.2f} ({inr_buys_pct:.1f}%)"

                if rf and rt:
                    usd_held_val = (pf / rf * rt)
                    usd_buys_pct = (usd_held_val / pt * 100) if pt else 0.0
                    usd_held_str = f"₹{usd_held_val:,.0f} ({usd_buys_pct:.1f}%)" if usd_held_val >= 1000 else f"₹{usd_held_val:,.2f} ({usd_buys_pct:.1f}%)"
                    usd_pp_chg = usd_buys_pct - 100
                    benefit_str = f"{usd_pp_chg:+.1f}%"
                    
                    if usd_pp_chg > 0:
                        right_color_tag = 'green_text'
                    elif usd_pp_chg < -50:
                        right_color_tag = 'red_text'
                    else:
                        right_color_tag = 'orange_text'
                else:
                    usd_held_str = "N/A"
                    benefit_str = "0.0%"
                    right_color_tag = 'even'

            right_tag_name = tag if right_color_tag == 'even' else f"{tag}_{right_color_tag}"

            tree_right.insert("", "end", values=(
                r['icon'],
                r['label'],
                inr_held_str,
                usd_held_str,
                benefit_str
            ), tags=(right_tag_name,))

            total_from += pf
            total_to += pt

        tot_chg = total_to - total_from
        tot_pct = (tot_chg / total_from * 100) if total_from else 0.0

        summary_lbl.config(
            text=f"Total Goods Basket Cost:  {from_combo.get()} = ₹{total_from:,.2f}   "
                 f"→   {to_combo.get()} = ₹{total_to:,.2f}   "
                 f"({'+' if tot_chg >= 0 else ''}₹{tot_chg:,.2f} | "
                 f"{'+' if tot_pct >= 0 else ''}{tot_pct:.1f}%)"
        )

    compare_btn = ttk.Button(ctrl, text="Compare Goods Basket", command=populate_basket)
    compare_btn.pack(side='left', padx=12)
    populate_basket()

    # Interactive Data Provenance details display at the bottom of Goods Basket
    details_frame = tk.Frame(t2, bg=CARD_BG, bd=0, highlightthickness=1, highlightbackground=BORDER)
    details_frame.pack(fill='x', padx=14, pady=(0, 12))
    
    details_lbl = tk.Label(details_frame, text="💡 Tip: Select any item in the tables above to inspect its authentic data source and historical notes.",
                           font=('Segoe UI', 9), fg=SUBTEXT, bg=CARD_BG, justify='left', wraplength=950)
    details_lbl.pack(anchor='w', padx=12, pady=8)

    def on_tree_select(event):
        tree = event.widget
        selected = tree.selection()
        if not selected:
            return
        vals = tree.item(selected[0], 'values')
        if len(vals) < 2:
            return
        
        # Strip icon prefix if present (e.g. "🛒 Monthly Food Basket" -> "Monthly Food Basket")
        item_label = vals[1]
        for prefix in ("🪙 ", "🛒 ", "⛽ ", "⚡ ", "🏥 ", "📚 ", "🚗 ", "📱 ", "💻 ", "🏠 ", "🎬 ", "✈️ "):
            if item_label.startswith(prefix):
                item_label = item_label[len(prefix):]
                break

        if item_label in LOADED_MILESTONES:
            info = LOADED_MILESTONES[item_label]
            source_str = info["source"]
            url_str = info.get("source_url", "")
            desc_str = info["description"]
            url_part = f"   |   URL: {url_str}" if url_str else ""
            details_lbl.config(
                text=f"📌 Item: {item_label}   |   Source: {source_str}{url_part}\nDescription: {desc_str}",
                fg=TEXT
            )
        elif item_label == "Gold (per gram)":
            details_lbl.config(
                text="📌 Item: Gold (per gram)   |   Source: London Bullion Market Association (LBMA) via ICE Benchmark Administration   |   URL: https://www.lbma.org.uk\nDescription: Official London gold pricing average, dynamically converted to INR using Frankfurter USD/INR exchange rates.",
                fg=TEXT
            )

    tree_left.bind("<<TreeviewSelect>>", on_tree_select)
    tree_right.bind("<<TreeviewSelect>>", on_tree_select)

    # ════════════════════════════════════════════════════════════════════════════
    # TAB 3 — INFLATION HISTORY CHART
    # ════════════════════════════════════════════════════════════════════════════
    t3 = ttk.Frame(notebook, padding=0)
    notebook.add(t3, text='  Inflation History  ')

    i_fig = Figure(figsize=(9.4, 5.2), dpi=92)
    i_ax  = i_fig.add_subplot(111)

    def update_infl():
        try:
            yf = int(if_e.get()); yt = int(it_e.get())
        except ValueError:
            return
        avg = draw_inflation(i_ax, i_fig, i_canvas, infl_data, yf, yt)
        if avg is not None:
            i_avg_lbl.config(text=f"Average: {avg:.2f}%  |  Range: {yf}–{yt}")
        i_canvas.draw()

    if_e, it_e, i_avg_lbl = ctrl_row(t3, '', ['1960', '2023'], 'Update Chart', update_infl)
    i_canvas = make_canvas(t3, i_fig)
    update_infl()

    # ════════════════════════════════════════════════════════════════════════════
    # TAB 4 — USD/INR HISTORY CHART
    # ════════════════════════════════════════════════════════════════════════════
    t4 = ttk.Frame(notebook, padding=0)
    notebook.add(t4, text='  USD/INR History  ')

    fx_fig = Figure(figsize=(9.4, 5.5), dpi=92)
    ax_top = fx_fig.add_subplot(211)
    ax_bot = fx_fig.add_subplot(212)

    def update_fx():
        try:
            yf = int(ff_e.get()); yt = int(ft_e.get())
        except ValueError:
            return
        res = draw_fx(ax_top, ax_bot, fx_fig, fx_canvas, fx_data, yf, yt)
        if res[0]:
            fx_avg_lbl.config(
                text=f"Avg Rate: INR {res[0]:.2f}  |  Avg YoY Change: {res[1]:+.2f}%  |  {yf}–{yt}")
        fx_canvas.draw()

    ff_e, ft_e, fx_avg_lbl = ctrl_row(t4, '', ['1960', '2024'], 'Update Chart', update_fx)
    fx_canvas = make_canvas(t4, fx_fig)
    update_fx()

    # ════════════════════════════════════════════════════════════════════════════
    # TAB 5 — REAL INTEREST RATE TRACKER
    # ════════════════════════════════════════════════════════════════════════════
    t5 = ttk.Frame(notebook, padding=0)
    notebook.add(t5, text='  Real Rates  ')

    rr_fig = Figure(figsize=(9.4, 5.2), dpi=92)
    rr_ax  = rr_fig.add_subplot(111)

    rr_ctrl = tk.Frame(t5, bg=BG)
    rr_ctrl.pack(fill='x', padx=14, pady=(12, 4))
    tk.Label(rr_ctrl, text='Country:', font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(0,3))
    rr_combo = ttk.Combobox(rr_ctrl, values=["India (IND)", "USA (USA)", "Eurozone (DEU)"], width=15, state="readonly")
    rr_combo.pack(side='left', padx=2)
    rr_combo.set("India (IND)")
    
    tk.Label(rr_ctrl, text='From:', font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(10,3))
    rr_f = tk.Entry(rr_ctrl, width=6, bg=BORDER, fg=TEXT, insertbackground=TEXT, bd=0, relief='flat', highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
    rr_f.pack(side='left', padx=2)
    rr_f.insert(0, '2000')
    
    tk.Label(rr_ctrl, text='To:', font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(10,3))
    rr_t = tk.Entry(rr_ctrl, width=6, bg=BORDER, fg=TEXT, insertbackground=TEXT, bd=0, relief='flat', highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
    rr_t.pack(side='left', padx=2)
    rr_t.insert(0, '2024')
    
    rr_lbl = tk.Label(rr_ctrl, text='', font=('Segoe UI', 9, 'bold'), fg=ACCENT, bg=BG)
    
    def update_rr():
        try:
            yf = int(rr_f.get())
            yt = int(rr_t.get())
        except ValueError:
            return
            
        c_map = {"India (IND)": "IND", "USA (USA)": "USA", "Eurozone (DEU)": "DEU"}
        c_code = c_map.get(rr_combo.get(), "IND")
        
        nom_data = policy_rates.get(c_code, {})
        inf_data = multi_infl.get(c_code, {}) if c_code in multi_infl else infl_data
        
        last_rr = draw_real_rates(rr_ax, rr_fig, rr_canvas, nom_data, inf_data, yf, yt, rr_combo.get())
        if last_rr is not None:
            color = GREEN if last_rr >= 0 else RED
            rr_lbl.config(text=f"Latest Real Rate: {last_rr:+.2f}%", fg=color)
            
    ttk.Button(rr_ctrl, text='Update Chart', command=update_rr, width=14).pack(side='left', padx=12)
    rr_lbl.pack(side='left', padx=10)
    
    rr_canvas = make_canvas(t5, rr_fig)
    update_rr()

    # ════════════════════════════════════════════════════════════════════════════
    # TAB 6 — WEALTH EROSION TIMELINE
    # ════════════════════════════════════════════════════════════════════════════
    t6 = ttk.Frame(notebook, padding=0)
    notebook.add(t6, text='  Wealth Erosion  ')

    we_fig = Figure(figsize=(9.4, 5.2), dpi=92)
    we_ax  = we_fig.add_subplot(111)

    we_ctrl = tk.Frame(t6, bg=BG)
    we_ctrl.pack(fill='x', padx=14, pady=(12, 4))
    
    tk.Label(we_ctrl, text='Amount (₹):', font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(0,3))
    we_amt = tk.Entry(we_ctrl, width=10, bg=BORDER, fg=TEXT, insertbackground=TEXT, bd=0, relief='flat')
    we_amt.pack(side='left', padx=2)
    we_amt.insert(0, '1000000')
    
    tk.Label(we_ctrl, text='Inflation (%):', font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(10,3))
    we_inf = tk.Entry(we_ctrl, width=6, bg=BORDER, fg=TEXT, insertbackground=TEXT, bd=0, relief='flat')
    we_inf.pack(side='left', padx=2)
    we_inf.insert(0, '6.5')
    
    tk.Label(we_ctrl, text='From:', font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(10,3))
    we_f = tk.Entry(we_ctrl, width=6, bg=BORDER, fg=TEXT, insertbackground=TEXT, bd=0, relief='flat')
    we_f.pack(side='left', padx=2)
    we_f.insert(0, '2024')
    
    tk.Label(we_ctrl, text='To:', font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(10,3))
    we_t = tk.Entry(we_ctrl, width=6, bg=BORDER, fg=TEXT, insertbackground=TEXT, bd=0, relief='flat')
    we_t.pack(side='left', padx=2)
    we_t.insert(0, '2050')
    
    we_lbl = tk.Label(we_ctrl, text='', font=('Segoe UI', 9, 'bold'), fg=C_YELLOW, bg=BG)

    def update_we():
        try:
            amt = float(we_amt.get().replace(',', ''))
            rate = float(we_inf.get())
            yf = int(we_f.get())
            yt = int(we_t.get())
        except ValueError:
            return
            
        hy = draw_wealth_erosion(we_ax, we_fig, we_canvas, amt, rate, yf, yt)
        if hy:
            we_lbl.config(text=f"Value halves by {hy}")
            
    ttk.Button(we_ctrl, text='Update Chart', command=update_we, width=14).pack(side='left', padx=12)
    we_lbl.pack(side='left', padx=10)
    
    we_canvas = make_canvas(t6, we_fig)
    update_we()

    # ════════════════════════════════════════════════════════════════════════════
    # TAB 7 — MULTI-COUNTRY INFLATION
    # ════════════════════════════════════════════════════════════════════════════
    t7 = ttk.Frame(notebook, padding=0)
    notebook.add(t7, text='  Global Compare  ')

    mc_fig = Figure(figsize=(9.4, 5.2), dpi=92)
    mc_ax  = mc_fig.add_subplot(111)

    mc_ctrl = tk.Frame(t7, bg=BG)
    mc_ctrl.pack(fill='x', padx=14, pady=(12, 4))
    
    mc_vars = {}
    countries = ["IND", "USA", "CHN", "DEU", "JPN", "GBR"]
    for c in countries:
        var = tk.BooleanVar(value=(c in ["IND", "USA", "CHN"]))
        mc_vars[c] = var
        chk = tk.Checkbutton(mc_ctrl, text=c, variable=var, bg=BG, fg=TEXT, selectcolor=CARD_BG, activebackground=BG, activeforeground=TEXT)
        chk.pack(side='left', padx=4)
        
    tk.Label(mc_ctrl, text='From:', font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(10,3))
    mc_f = tk.Entry(mc_ctrl, width=6, bg=BORDER, fg=TEXT, insertbackground=TEXT, bd=0, relief='flat')
    mc_f.pack(side='left', padx=2)
    mc_f.insert(0, '1990')
    
    tk.Label(mc_ctrl, text='To:', font=('Segoe UI', 9, 'bold'), fg=SUBTEXT, bg=BG).pack(side='left', padx=(10,3))
    mc_t = tk.Entry(mc_ctrl, width=6, bg=BORDER, fg=TEXT, insertbackground=TEXT, bd=0, relief='flat')
    mc_t.pack(side='left', padx=2)
    mc_t.insert(0, '2024')

    def update_mc():
        try:
            yf = int(mc_f.get())
            yt = int(mc_t.get())
        except ValueError:
            return
            
        selected = [c for c, var in mc_vars.items() if var.get()]
        draw_multi_country_inflation(mc_ax, mc_fig, mc_canvas, multi_infl, selected, yf, yt)
        
    ttk.Button(mc_ctrl, text='Update Chart', command=update_mc, width=14).pack(side='left', padx=12)
    
    mc_canvas = make_canvas(t7, mc_fig)
    update_mc()

    # Start background sync automatically on GUI startup

    def run_startup_sync():
        status_lbl.config(text="Status: Syncing cache database in background...", fg=C_YELLOW)
        
        def on_sync_done():
            root.after(0, reload_and_refresh_views)
            
        def reload_and_refresh_views():
            try:
                load_ui_data_from_cache()
                status_lbl.config(
                    text=f"Status: Live (Synced: {datetime.datetime.now().strftime('%H:%M:%S')})",
                    fg=GREEN
                )
                from_combo.config(values=INFL_YEARS)
                to_combo.config(values=INFL_YEARS)
                
                # Refresh UI widgets with synced data
                populate_basket()
                do_calc()
                update_infl()
                update_fx()
            except Exception as e:
                status_lbl.config(text="Status: Sync Error", fg=RED)
                print(f"Error refreshing UI after startup sync: {e}")
                
        start_background_sync(os.path.dirname(DATA_DIR), on_sync_done)

    # Trigger automatic background sync
    run_startup_sync()

    root.mainloop()

# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 8: FASTAPI APP, DATA SYNC, SCHEDULER & RUN EXECUTOR
# ═══════════════════════════════════════════════════════════════════════════════

app = FastAPI(title="Macro Intelligence Observatory Platform")

@app.get("/")
def serve_dashboard():
    return FileResponse(os.path.join(DATA_DIR, "dashboard.html"))

@app.get("/api/metadata")
def get_metadata():
    db = EconomyDatabase(DATA_DIR)
    
    # Fetch available years
    with db.get_connection() as conn:
        cursor = conn.execute("SELECT DISTINCT year FROM validated_series ORDER BY year ASC")
        years = [row["year"] for row in cursor.fetchall()]
        
    if not years:
        years = list(range(1960, 2027))
        
    # Latest Indicators for KPIs
    in_inf = db.get_validated_series("wb_inflation_rate", "IND")
    us_inf = db.get_validated_series("wb_inflation_rate", "USA")
    in_gdp = db.get_validated_series("wb_gdp_growth_annual", "IND")
    in_repo = db.get_validated_series("fred_in_repo_rate", "IND")
    
    # Per-section available year ranges for dual-range sliders
    infl_years_list = sorted([r["Year"] for r in infl_raw if r.get("Year")]) if infl_raw else years
    fx_years_list = sorted([r["Year"] for r in fx_raw if r.get("Year")]) if fx_raw else years
    # Basket years: intersection of inflation + fx data
    basket_years_list = sorted(set(infl_years_list) & set(fx_years_list)) if (infl_years_list and fx_years_list) else years

    # Calculate min/max years per series and country
    indicator_ranges = {}
    with db.get_connection() as conn:
        cursor = conn.execute("""
            SELECT series_id, country, MIN(year) as min_yr, MAX(year) as max_yr
            FROM validated_series
            GROUP BY series_id, country
        """)
        for row in cursor.fetchall():
            sid = row["series_id"]
            cnt = row["country"]
            if sid not in indicator_ranges:
                indicator_ranges[sid] = {}
            indicator_ranges[sid][cnt] = {
                "min": row["min_yr"],
                "max": row["max_yr"]
            }

    # Map country-specific policy rate series into a unified policy_rate indicator
    policy_ranges = {}
    if "fred_in_repo_rate" in indicator_ranges and "IND" in indicator_ranges["fred_in_repo_rate"]:
        policy_ranges["IND"] = indicator_ranges["fred_in_repo_rate"]["IND"]
    if "fred_us_funds_rate" in indicator_ranges and "USA" in indicator_ranges["fred_us_funds_rate"]:
        policy_ranges["USA"] = indicator_ranges["fred_us_funds_rate"]["USA"]
    if "fred_eu_deposit_rate" in indicator_ranges and "DEU" in indicator_ranges["fred_eu_deposit_rate"]:
        policy_ranges["DEU"] = indicator_ranges["fred_eu_deposit_rate"]["DEU"]
    if policy_ranges:
        indicator_ranges["policy_rate"] = policy_ranges

    return {
        "years": years,
        "inflation_years": infl_years_list,
        "fx_years": fx_years_list,
        "basket_years": basket_years_list,
        "indicator_ranges": indicator_ranges,
        "kpis": {
            "in_inflation": in_inf[0] if in_inf else None,
            "us_inflation": us_inf[0] if us_inf else None,
            "in_gdp": in_gdp[0] if in_gdp else None,
            "in_repo": in_repo[0] if in_repo else None
        }
    }

@app.get("/api/series")
def get_series(country: str, indicator: str, start_year: int, end_year: int):
    db = EconomyDatabase(DATA_DIR)
    
    actual_indicator = indicator
    if indicator == "policy_rate":
        if country == "IND":
            actual_indicator = "fred_in_repo_rate"
        elif country == "USA":
            actual_indicator = "fred_us_funds_rate"
        elif country == "DEU":
            actual_indicator = "fred_eu_deposit_rate"
        else:
            return []
            
    with db.get_connection() as conn:
        cursor = conn.execute("""
            SELECT year as Year, value as Value, source
            FROM validated_series
            WHERE series_id = ? AND country = ? AND year BETWEEN ? AND ?
            ORDER BY year ASC
        """, (actual_indicator, country, start_year, end_year))
        return [dict(row) for row in cursor.fetchall()]

@app.get("/api/basket")
def get_basket(from_year: int, to_year: int, amount: float = 10000.0):
    rows = basket_comparison(from_year, to_year)
    db = EconomyDatabase(DATA_DIR)
    
    # Fetch exchange rate to compute USD held value
    rates = db.get_validated_series("usd_inr_rates", "IND")
    rates_by_year = {r["Year"]: r["Value"] for r in rates}
    rf = rates_by_year.get(from_year)
    rt = rates_by_year.get(to_year)
    
    # Fallback to legacy cache
    if not rf or not rt:
        df = fx_data.get(from_year)
        dt = fx_data.get(to_year)
        rf = df['Rate'] if df else rf
        rt = dt['Rate'] if dt else rt
        
    for r in rows:
        pf = r["price_from"]
        if pf > 0 and rf and rt:
            r["usd_held_val"] = round((pf / rf) * rt, 2)
        else:
            r["usd_held_val"] = None
            
    # Calculate overall compounding values for the 3 calculator cards
    inflated = convert_price_based_on_inflation(amount, from_year, to_year)
    factor = round(inflated / amount, 3) if amount > 0 else 1.0
    real_worth = round(amount / factor, 2) if factor > 0 else amount
    depr_pct = round((real_worth - amount) / amount * 100, 2) if amount > 0 else 0.0
    
    summary = {
        "amount": amount,
        "from_year": from_year,
        "to_year": to_year,
        "inflated_needed": inflated,
        "inflation_factor": factor,
        "real_worth": real_worth,
        "depr_pct": depr_pct,
        "rf": rf,
        "rt": rt,
        "rate_diff": None,
        "rate_pct": None,
        "usd_orig": None,
        "usd_real": None,
        "comb_loss": None,
        "usd_inr_now": None,
        "usd_advantage": None
    }
    
    if rf and rt:
        rate_diff = round(rt - rf, 2)
        rate_pct = round(rate_diff / rf * 100, 2)
        usd_orig = round(amount / rf, 2)
        usd_real = round(real_worth / rt, 2)
        comb_loss = round((usd_real - usd_orig) / usd_orig * 100, 2) if usd_orig > 0 else 0.0
        usd_inr_now = round(usd_orig * rt, 2)
        usd_advantage = round(usd_inr_now / real_worth, 2) if real_worth > 0 else 1.0
        
        summary.update({
            "rate_diff": rate_diff,
            "rate_pct": rate_pct,
            "usd_orig": usd_orig,
            "usd_real": usd_real,
            "comb_loss": comb_loss,
            "usd_inr_now": usd_inr_now,
            "usd_advantage": usd_advantage
        })
        
    return {
        "rows": rows,
        "summary": summary
    }

@app.get("/api/inflation-history")
def get_inflation_history(start_year: int, end_year: int):
    res = []
    for r in infl_raw:
        yr = r.get("Year")
        if yr and start_year <= yr <= end_year:
            res.append(r)
    res.sort(key=lambda x: x["Year"])
    return res

@app.get("/api/usd-inr-history")
def get_usd_inr_history(start_year: int, end_year: int):
    res = []
    for r in fx_raw:
        yr = r.get("Year")
        if yr and start_year <= yr <= end_year:
            res.append(r)
    res.sort(key=lambda x: x["Year"])
    return res

@app.get("/api/kpis")
def get_kpis(year: int):
    db = EconomyDatabase(DATA_DIR)
    
    def get_val_for_year(series_id: str, country: str, yr: int):
        with db.get_connection() as conn:
            cursor = conn.execute("""
                SELECT value as Value, source FROM validated_series 
                WHERE series_id = ? AND country = ? AND year = ?
            """, (series_id, country, yr))
            row = cursor.fetchone()
            return dict(row) if row else None

    in_inf = get_val_for_year("wb_inflation_rate", "IND", year)
    us_inf = get_val_for_year("wb_inflation_rate", "USA", year)
    in_gdp = get_val_for_year("wb_gdp_growth_annual", "IND", year)
    in_repo = get_val_for_year("fred_in_repo_rate", "IND", year)
    
    # USD/INR YoY Depreciation % from fx_raw/fx_data in memory
    fx_entry = fx_data.get(year)
    usd_depr = None
    if fx_entry:
        usd_depr = {
            "Value": fx_entry.get("ChangePercent"),
            "source": "Frankfurter API / Frankfurter cache"
        }
        
    return {
        "year": year,
        "in_inflation": in_inf,
        "us_inflation": us_inf,
        "in_gdp": in_gdp,
        "in_repo": in_repo,
        "usd_depr": usd_depr
    }

@app.get("/api/validation")
def get_validation():
    db = EconomyDatabase(DATA_DIR)
    return {
        "manifest": db.get_manifest(),
        "anomalies": db.get_anomalies()
    }

@app.get("/api/real-rates")
def get_real_rates(country: str = "IND"):
    """Returns nominal rate, inflation rate, and real rate for a given country."""
    db = EconomyDatabase(DATA_DIR)
    series_map = {"IND": "fred_in_repo_rate", "USA": "fred_us_funds_rate", "DEU": "fred_eu_deposit_rate"}
    if country not in series_map:
        return {"error": "Unsupported country"}
        
    nominal = db.get_validated_series(series_map[country], country)
    inflation = db.get_validated_series("wb_inflation_rate", country)
    if not nominal or not inflation:
        return {"error": "Data not found"}
        
    nom_dict = {r["Year"]: r["Value"] for r in nominal}
    inf_dict = {r["Year"]: r["Value"] for r in inflation}
    
    years = sorted(set(nom_dict.keys()).intersection(inf_dict.keys()))
    return {
        "country": country,
        "data": [
            {
                "year": y, 
                "nominal_rate": nom_dict[y], 
                "inflation_rate": inf_dict[y],
                "real_rate": round(nom_dict[y] - inf_dict[y], 2)
            } for y in years
        ]
    }

@app.get("/api/wealth-erosion")
def get_wealth_erosion(amount: float = 1000000.0, inflation_rate: float = 6.5, yr_from: int = 2024, yr_to: int = 2050):
    """Calculates purchasing power erosion over time."""
    years = list(range(yr_from, yr_to + 1))
    decay = [amount / ((1 + inflation_rate/100) ** (y - yr_from)) for y in years]
    return {
        "initial_amount": amount,
        "inflation_rate": inflation_rate,
        "data": [{"year": y, "purchasing_power": round(d, 2)} for y, d in zip(years, decay)]
    }

@app.get("/api/inflation-compare")
def get_inflation_compare(countries: str = "IND,USA,CHN"):
    """Returns inflation data for multiple countries for comparison."""
    db = EconomyDatabase(DATA_DIR)
    c_list = [c.strip() for c in countries.split(",")]
    
    result = {}
    for c in c_list:
        data = db.get_validated_series("wb_inflation_rate", c)
        if data:
            result[c] = {r["Year"]: r["Value"] for r in data}
            
    return result


@app.get("/api/nfo/current")
def get_nfo_current():
    records = cache_mgr.get("amfi_nfo")
    return records if records is not None else []

@app.get("/api/nfo/versions")
def get_nfo_versions():
    return cache_mgr.get_version_history("amfi_nfo")

@app.get("/api/nfo/version/{version_file}")
def get_nfo_version(version_file: str):
    safe_name = os.path.basename(version_file)
    if not safe_name.endswith(".json") or ".." in safe_name:
        return {"error": "Invalid file name"}
    path = os.path.join(cache_mgr.versions_dir, "amfi_nfo", safe_name)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"error": "Version file not found"}


@app.get("/api/gov/current/{dataset}")
def get_gov_current(dataset: str):
    if dataset not in DATA_SOURCES or not dataset.startswith("goi_"):
        return {"error": "Invalid dataset"}
    records = cache_mgr.get(dataset)
    return records if records is not None else []

@app.get("/api/gov/versions/{dataset}")
def get_gov_versions(dataset: str):
    if dataset not in DATA_SOURCES or not dataset.startswith("goi_"):
        return {"error": "Invalid dataset"}
    return cache_mgr.get_version_history(dataset)

@app.get("/api/gov/version/{dataset}/{version_file}")
def get_gov_version(dataset: str, version_file: str):
    if dataset not in DATA_SOURCES or not dataset.startswith("goi_"):
        return {"error": "Invalid dataset"}
    safe_name = os.path.basename(version_file)
    if not safe_name.endswith(".json") or ".." in safe_name:
        return {"error": "Invalid file name"}
    path = os.path.join(cache_mgr.versions_dir, dataset, safe_name)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"error": "Version file not found"}

@app.post("/api/gov/sync/{dataset}")
def post_gov_sync(dataset: str):
    if dataset not in DATA_SOURCES or not dataset.startswith("goi_"):
        return {"error": "Invalid dataset"}
    changed = cache_mgr.sync_dataset(dataset)
    return {"status": "success", "changed": changed}


@app.post("/api/sync")
def trigger_api_sync():
    sync_database_and_cache()
    reload_ui_data()
    return {"status": "success"}


def sync_database_and_cache():
    """Sync all macroeconomic series, update legacy cache, and run validation quality checks."""
    print("=" * 60)
    print("STARTING INTEGRATED SYSTEM SYNC...")
    print("=" * 60)
    
    # 1. Sync legacy JSON files (maintains Tkinter backward compatibility)
    try:
        cache_mgr.sync_all()
    except Exception as e:
        print(f"Legacy sync warning: {e}")
        
    # 2. Sync SQLite database
    db = EconomyDatabase(DATA_DIR)
    from data_sources import MACRO_INDICATORS, fetch_source
    
    for name, source in MACRO_INDICATORS.items():
        try:
            print(f"Fetching connector: {name}...")
            records = fetch_source(name)
            if records:
                if source.get("type") == "fred":
                    country = source["country"]
                    db.insert_raw_records(name, country, records, source["attribution"])
                else:
                    # Multi-country
                    by_country = {}
                    for r in records:
                        cc = r["Country"]
                        by_country.setdefault(cc, []).append(r)
                    for cc, cc_recs in by_country.items():
                        db.insert_raw_records(name, cc, cc_recs, source["attribution"])
                        
                db.update_sync_manifest(name, len(records), _data_hash(records), "success")
        except Exception as e:
            print(f"Error fetching indicator '{name}': {e}")
            db.update_sync_manifest(name, 0, "", f"error: {str(e)}")
            
    # 3. Execute data quality validation checks
    try:
        run_validation(db)
    except Exception as e:
        print(f"Validation engine error: {e}")
        
    print("=" * 60)
    print("SYSTEM SYNC COMPLETED.")
    print("=" * 60)


def run_scheduler():
    """Scheduler checking staleness every hour and auto-syncing daily."""
    print("[Scheduler] Starting background synchronization scheduler...")
    while True:
        try:
            db = EconomyDatabase(DATA_DIR)
            manifest = db.get_manifest()
            
            # Find earliest sync timestamp
            needs_sync = True
            if manifest:
                sync_dates = [m["last_synced"] for m in manifest if m["last_synced"]]
                if sync_dates:
                    earliest_sync_str = min(sync_dates)
                    try:
                        last_dt = datetime.datetime.fromisoformat(earliest_sync_str.replace("Z", "+00:00"))
                        age_hours = (datetime.datetime.now(datetime.timezone.utc) - last_dt).total_seconds() / 3600
                        # Auto-sync every 24 hours
                        if age_hours < 24:
                            needs_sync = False
                    except Exception:
                        pass
            
            if needs_sync:
                print("[Scheduler] Data is stale or missing. Executing auto-sync...")
                sync_database_and_cache()
            else:
                print("[Scheduler] Data is fresh. Skipping sync.")
        except Exception as e:
            print(f"[Scheduler] Loop error: {e}")
            
        time.sleep(3600)  # Sleep for 1 hour


@app.on_event("startup")
def startup_event():
    # Start auto-sync scheduler in a daemon thread
    threading.Thread(target=run_scheduler, name="MacroScheduler", daemon=True).start()
    
    # Auto-seed the database if empty on startup
    db = EconomyDatabase(DATA_DIR)
    with db.get_connection() as conn:
        cursor = conn.execute("SELECT COUNT(*) as cnt FROM raw_series")
        if cursor.fetchone()["cnt"] == 0:
            print("[Startup] Database is empty. Running initial background seed sync...")
            threading.Thread(target=sync_database_and_cache, name="InitialSeed", daemon=True).start()


def run_web_server():
    """Launch uvicorn server and open default web browser."""
    import webbrowser
    def open_browser():
        time.sleep(1.5)
        webbrowser.open("http://127.0.0.1:8000")
        
    threading.Thread(target=open_browser, daemon=True).start()
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)


def main():
    parser = argparse.ArgumentParser(
        description="India + Global Macro Economic Observatory & Dashboard"
    )
    subparsers = parser.add_subparsers(dest="command", help="Command to execute")
    
    subparsers.add_parser("web", help="Launch FastAPI server and Web Dashboard (default)")
    subparsers.add_parser("gui", help="Launch the legacy Tkinter desktop GUI app")
    subparsers.add_parser("sync", help="Force database and cache updates from REST APIs")
    
    basket_parser = subparsers.add_parser("basket", help="Compare goods basket prices (CLI)")
    basket_parser.add_argument("from_year", type=int, nargs="?", default=2000)
    basket_parser.add_argument("to_year", type=int, nargs="?", default=2024)
    
    convert_parser = subparsers.add_parser("convert", help="CPI inflation conversion (CLI)")
    convert_parser.add_argument("amount", type=float)
    convert_parser.add_argument("from_year", type=int)
    convert_parser.add_argument("to_year", type=int)
    
    args = parser.parse_args()
    
    if args.command == "sync":
        sync_database_and_cache()
        
    elif args.command == "basket":
        print(f"Basket Price Comparison: {args.from_year} vs {args.to_year}")
        print("=" * 90)
        rows = basket_comparison(args.from_year, args.to_year)
        if not rows:
            print("No data available.")
            sys.exit(1)
        print(f"{'Item':<30} {str(args.from_year):>10} {str(args.to_year):>10} {'Change':>10} {'%':>8}  Method")
        print("-" * 90)
        for r in rows:
            print(f"{r['label']:<30} {r['price_from']:>10,.0f} {r['price_to']:>10,.0f} "
                  f"{r['change_inr']:>+10,.0f} {r['change_pct']:>+7.1f}%  {r['method_to']}")
        print("\nData attribution:")
        for r in rows:
            print(f"  {r['label']}: {r['attribution']}")
            
    elif args.command == "convert":
        print(f"Compounding Inflation for INR {args.amount:,.2f} from {args.from_year} to {args.to_year}...")
        result = convert_price_based_on_inflation(args.amount, args.from_year, args.to_year)
        factor = round(result / args.amount, 2)
        print(f"\nResulting Value: INR {result:,.2f} (Multiplier: {factor}x)")
        
    elif args.command == "gui":
        print("Starting legacy desktop Tkinter GUI...")
        run_gui()
        
    else:
        # Default behavior: Run Web server
        run_web_server()

if __name__ == "__main__":
    main()
