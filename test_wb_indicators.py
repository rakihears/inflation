"""Probe World Bank API for all India CPI-related indicators."""
import urllib.request, json

BASE = "https://api.worldbank.org/v2"
headers = {"User-Agent": "Mozilla/5.0"}

# 1. Search for India CPI-related indicators
print("=" * 70)
print("WORLD BANK: Searching India CPI-related indicators")
print("=" * 70)

# These are known WB indicator codes for CPI sub-components
indicators = {
    "FP.CPI.TOTL":       "CPI Total (index 2010=100)",
    "FP.CPI.TOTL.ZG":    "CPI Inflation (annual %)",
    # Food
    "AG.PRD.FOOD.XD":    "Food production index",
    # Energy / Fuel
    "EG.USE.PCAP.KG.OE": "Energy use per capita",
    "EP.PMP.SGAS.CD":    "Pump price gasoline (USD/liter)",
    "EP.PMP.DESL.CD":    "Pump price diesel (USD/liter)",
    # Education
    "SE.XPD.TOTL.GD.ZS": "Education expenditure (% GDP)",
    "SE.XPD.PRIM.PC.ZS": "Primary education spending per student",
    # Health
    "SH.XPD.CHEX.GD.ZS": "Health expenditure (% GDP)",
    "SH.XPD.CHEX.PC.CD": "Health expenditure per capita (USD)",
    # Housing
    "FR.INR.RINR":       "Real interest rate (%)",
}

for code, name in indicators.items():
    url = f"{BASE}/country/IN/indicator/{code}?format=json&per_page=5&date=2018:2024"
    try:
        req = urllib.request.Request(url, headers=headers)
        r = urllib.request.urlopen(req, timeout=10)
        data = json.loads(r.read())
        if len(data) > 1 and data[1]:
            latest = [(e["date"], e["value"]) for e in data[1] if e["value"] is not None]
            if latest:
                print(f"\n  [{code}] {name}")
                for yr, val in latest[:3]:
                    print(f"    {yr}: {val}")
            else:
                print(f"\n  [{code}] {name} — all null values")
        else:
            print(f"\n  [{code}] {name} — NO DATA")
    except Exception as e:
        print(f"\n  [{code}] {name} — ERROR: {e}")

# 2. Test DataHub gold prices
print("\n\n" + "=" * 70)
print("DATAHUB.IO: Gold price data")
print("=" * 70)
try:
    url = "https://datahub.io/core/gold-prices/r/annual.json"
    req = urllib.request.Request(url, headers=headers)
    r = urllib.request.urlopen(req, timeout=10)
    data = json.loads(r.read())
    print(f"  Records: {len(data)}")
    for entry in data[-5:]:
        print(f"  {entry}")
except Exception as e:
    print(f"  ERROR: {e}")
