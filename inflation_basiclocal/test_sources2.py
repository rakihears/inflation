"""Test more data sources for basket items."""
import urllib.request, json

headers = {"User-Agent": "Mozilla/5.0"}

# 1. World Bank - Petrol (try broader range)
print("=" * 60)
print("1. World Bank - Petrol pump price (all years)")
print("=" * 60)
try:
    url = "https://api.worldbank.org/v2/country/IN/indicator/EP.PMP.SGAS.CD?format=json&per_page=100"
    req = urllib.request.Request(url, headers=headers)
    r = urllib.request.urlopen(req, timeout=10)
    data = json.loads(r.read())
    if len(data) > 1 and data[1]:
        vals = [(e["date"], e["value"]) for e in data[1] if e["value"] is not None]
        if vals:
            for y, v in vals[:10]:
                print(f"  {y}: ${v}/liter")
        else:
            print("  No non-null values found")
            print(f"  Total entries: {len(data[1])}")
    else:
        print("  No data returned")
except Exception as e:
    print(f"  ERROR: {e}")

# 2. DataHub gold prices (try different URL)
print("\n" + "=" * 60)
print("2. DataHub.io - Gold prices (alternative URLs)")
print("=" * 60)
for url in [
    "https://datahub.io/core/gold-prices/r/monthly.json",
    "https://pkgstore.datahub.io/core/gold-prices/monthly_json/data/monthly.json",
    "https://raw.githubusercontent.com/datasets/gold-prices/main/data/monthly.csv",
]:
    try:
        req = urllib.request.Request(url, headers=headers)
        r = urllib.request.urlopen(req, timeout=10)
        body = r.read().decode("utf-8")
        if url.endswith(".csv"):
            lines = body.strip().split("\n")
            print(f"  CSV from GitHub: {len(lines)} rows")
            print(f"  Header: {lines[0]}")
            print(f"  Last 3: {lines[-3:]}")
        else:
            data = json.loads(body)
            print(f"  JSON: {len(data)} records")
            print(f"  Last 3: {data[-3:]}")
        break
    except Exception as e:
        print(f"  {url[-40:]}: {e}")

# 3. World Bank - CPI sub-group food (try known codes)
print("\n" + "=" * 60)
print("3. World Bank - Food CPI and other sub-indices")
print("=" * 60)
food_codes = [
    ("FP.CPI.TOTL", "CPI Total Index (2010=100)"),
    ("AG.PRD.FOOD.XD", "Food Production Index"),
    ("AG.PRD.CROP.XD", "Crop Production Index"),
    ("AG.PRD.LVSK.XD", "Livestock Production Index"),
]
for code, name in food_codes:
    try:
        url = f"https://api.worldbank.org/v2/country/IN/indicator/{code}?format=json&per_page=100"
        req = urllib.request.Request(url, headers=headers)
        r = urllib.request.urlopen(req, timeout=10)
        data = json.loads(r.read())
        if len(data) > 1 and data[1]:
            vals = [(e["date"], round(e["value"], 2)) for e in data[1] if e["value"] is not None]
            if vals:
                print(f"\n  [{code}] {name}")
                print(f"  Range: {vals[-1][0]} to {vals[0][0]} ({len(vals)} years)")
                for y, v in vals[:3]:
                    print(f"    {y}: {v}")
    except Exception as e:
        print(f"  [{code}] ERROR: {e}")

# 4. Check Frankfurter latest
print("\n" + "=" * 60)
print("4. Frankfurter - Latest USD/INR")
print("=" * 60)
try:
    url = "https://api.frankfurter.app/latest?from=USD&to=INR"
    req = urllib.request.Request(url, headers=headers)
    r = urllib.request.urlopen(req, timeout=10)
    data = json.loads(r.read())
    print(f"  Date: {data['date']}")
    print(f"  1 USD = INR {data['rates']['INR']}")
except Exception as e:
    print(f"  ERROR: {e}")
