"""Quick live test of all API endpoints."""
import urllib.request, json, datetime, sys

def test_worldbank():
    print("=" * 60)
    print("1. WORLD BANK — India CPI Inflation")
    print("=" * 60)
    url = "https://api.worldbank.org/v2/country/IN/indicator/FP.CPI.TOTL.ZG?format=json&per_page=5"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        r = urllib.request.urlopen(req, timeout=15)
        status = r.getcode()
        data = json.loads(r.read())
        print(f"  Status: {status}")
        print(f"  Total records: {data[0]['total']}")
        print(f"  Last updated: {data[0]['lastupdated']}")
        print(f"  Latest entries:")
        for e in data[1][:5]:
            print(f"    {e['date']}: {e['value']}")
        return True
    except Exception as e:
        print(f"  FAILED: {e}")
        return False

def test_frankfurter():
    print("\n" + "=" * 60)
    print("2. FRANKFURTER — USD/INR Exchange Rate")
    print("=" * 60)
    safe_date = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
    url = f"https://api.frankfurter.app/2024-01-01..{safe_date}?from=USD&to=INR"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        r = urllib.request.urlopen(req, timeout=15)
        status = r.getcode()
        data = json.loads(r.read())
        dates = sorted(data.get("rates", {}).keys())
        print(f"  Status: {status}")
        print(f"  Date range: {data.get('start_date')} to {data.get('end_date')}")
        print(f"  Total data points: {len(dates)}")
        if dates:
            first_rate = data["rates"][dates[0]]["INR"]
            last_rate = data["rates"][dates[-1]]["INR"]
            print(f"  First: {dates[0]} = INR {first_rate}")
            print(f"  Last:  {dates[-1]} = INR {last_rate}")
        return True
    except Exception as e:
        print(f"  FAILED: {e}")
        return False

def test_frankfurter_latest():
    print("\n" + "=" * 60)
    print("3. FRANKFURTER — Latest Rate (single day)")
    print("=" * 60)
    url = "https://api.frankfurter.app/latest?from=USD&to=INR"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        r = urllib.request.urlopen(req, timeout=10)
        status = r.getcode()
        data = json.loads(r.read())
        print(f"  Status: {status}")
        print(f"  Date: {data.get('date')}")
        print(f"  1 USD = INR {data.get('rates', {}).get('INR')}")
        return True
    except Exception as e:
        print(f"  FAILED: {e}")
        return False

def test_imf():
    print("\n" + "=" * 60)
    print("4. IMF — India CPI Inflation (alternative source)")
    print("=" * 60)
    url = "https://www.imf.org/external/datamapper/api/v1/PCPIPCH/IND?periods=2020,2021,2022,2023,2024,2025,2026"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        r = urllib.request.urlopen(req, timeout=15)
        status = r.getcode()
        data = json.loads(r.read())
        print(f"  Status: {status}")
        vals = data.get("values", {}).get("PCPIPCH", {}).get("IND", {})
        if vals:
            for yr in sorted(vals.keys()):
                print(f"    {yr}: {vals[yr]}%")
        return True
    except Exception as e:
        print(f"  FAILED: {e}")
        return False

def test_rbi_ref():
    print("\n" + "=" * 60)
    print("5. RBI REFERENCE — FBIL Reference Rate (public page)")
    print("=" * 60)
    url = "https://www.fbil.org.in/api/referencerate"
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json"
        })
        r = urllib.request.urlopen(req, timeout=10)
        status = r.getcode()
        body = r.read().decode("utf-8")[:500]
        print(f"  Status: {status}")
        print(f"  Response preview: {body[:300]}")
        return True
    except Exception as e:
        print(f"  FAILED: {e}")
        return False

if __name__ == "__main__":
    results = {}
    results["World Bank CPI"] = test_worldbank()
    results["Frankfurter FX (range)"] = test_frankfurter()
    results["Frankfurter FX (latest)"] = test_frankfurter_latest()
    results["IMF DataMapper"] = test_imf()
    results["FBIL Reference Rate"] = test_rbi_ref()

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    for name, ok in results.items():
        icon = "PASS" if ok else "FAIL"
        print(f"  [{icon}] {name}")
