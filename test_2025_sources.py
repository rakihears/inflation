"""Probe APIs that might have 2025 India CPI/inflation data."""
import urllib.request, json

headers = {"User-Agent": "Mozilla/5.0 (InflationDashboard/2.0)"}

def fetch_json(url, timeout=15):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.getcode(), json.loads(r.read())

def fetch_text(url, timeout=15):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.getcode(), r.read().decode("utf-8")

# 1. IMF IFS (International Financial Statistics) — REST API
print("=" * 70)
print("1. IMF IFS API — India CPI")
print("=" * 70)
try:
    # CPI All items index for India (IFS code)
    url = "https://dataservices.imf.org/REST/SDMX_JSON.svc/CompactData/IFS/A.IN.PCPI_IX..?startPeriod=2020&endPeriod=2026"
    status, data = fetch_json(url, 20)
    print(f"  Status: {status}")
    series = data.get("CompactData", {}).get("DataSet", {}).get("Series", {})
    if isinstance(series, dict):
        obs = series.get("Obs", [])
        if isinstance(obs, list):
            for o in obs:
                print(f"  {o.get('@TIME_PERIOD')}: {o.get('@OBS_VALUE')}")
        elif isinstance(obs, dict):
            print(f"  {obs.get('@TIME_PERIOD')}: {obs.get('@OBS_VALUE')}")
    elif isinstance(series, list):
        for s in series:
            print(f"  Series: {s.get('@INDICATOR', 'unknown')}")
            obs = s.get("Obs", [])
            if isinstance(obs, list):
                for o in obs[-5:]:
                    print(f"    {o.get('@TIME_PERIOD')}: {o.get('@OBS_VALUE')}")
except Exception as e:
    print(f"  ERROR: {e}")

# 2. IMF WEO (World Economic Outlook) — try the SDMX endpoint
print("\n" + "=" * 70)
print("2. IMF WEO — India inflation estimate")
print("=" * 70)
try:
    url = "https://www.imf.org/external/datamapper/api/v1/PCPIPCH/IND"
    status, data = fetch_json(url, 15)
    print(f"  Status: {status}")
    vals = data.get("values", {}).get("PCPIPCH", {}).get("IND", {})
    for yr in sorted(vals.keys())[-8:]:
        print(f"  {yr}: {vals[yr]}%")
except Exception as e:
    print(f"  ERROR: {e}")

# 3. OECD API — India CPI
print("\n" + "=" * 70)
print("3. OECD SDMX API — India CPI")
print("=" * 70)
try:
    url = "https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,/IND.A.N.CPI.PA._T.N.GY.?startPeriod=2020&endPeriod=2026&dimensionAtObservation=AllDimensions"
    req = urllib.request.Request(url, headers={**headers, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = json.loads(r.read())
        obs = data.get("data", {}).get("dataSets", [{}])[0].get("observations", {})
        dims = data.get("data", {}).get("structures", [{}])[0].get("dimensions", {}).get("observation", [])
        time_dim = next((d for d in dims if d["id"] == "TIME_PERIOD"), None)
        if time_dim:
            for key, val in obs.items():
                idx = int(key.split(":")[dims.index(time_dim)])
                yr = time_dim["values"][idx]["id"]
                print(f"  {yr}: {val[0]}")
        else:
            print(f"  Raw obs keys: {list(obs.keys())[:5]}")
            print(f"  Dim IDs: {[d['id'] for d in dims]}")
except Exception as e:
    print(f"  ERROR: {e}")

# 4. Try simpler OECD endpoint
print("\n" + "=" * 70)
print("4. OECD Simpler API — CPI growth")
print("=" * 70)
try:
    url = "https://stats.oecd.org/SDMX-JSON/data/PRICES_CPI/IND.CPALTT01.GY.A/all?startTime=2020&endTime=2026"
    status, data = fetch_json(url, 15)
    print(f"  Status: {status}")
    obs = data.get("dataSets", [{}])[0].get("series", {})
    for key, series in obs.items():
        observations = series.get("observations", {})
        time_vals = data.get("structure", {}).get("dimensions", {}).get("observation", [{}])[0].get("values", [])
        for idx, val in observations.items():
            yr = time_vals[int(idx)]["id"] if int(idx) < len(time_vals) else idx
            print(f"  {yr}: {val[0]}%")
except Exception as e:
    print(f"  ERROR: {e}")

# 5. RBI SDMX endpoint
print("\n" + "=" * 70)
print("5. RBI DBIE — attempt SDMX query")
print("=" * 70)
try:
    url = "https://ckan.dbie.rbi.org.in/api/3/action/package_search?q=CPI+inflation&rows=5"
    status, data = fetch_json(url, 15)
    print(f"  Status: {status}")
    results = data.get("result", {}).get("results", [])
    for r in results[:3]:
        print(f"  Dataset: {r.get('title', 'N/A')}")
        print(f"    ID: {r.get('id', 'N/A')}")
        resources = r.get("resources", [])
        for res in resources[:2]:
            print(f"    Resource: {res.get('name', 'N/A')} ({res.get('format', 'N/A')})")
            print(f"    URL: {res.get('url', 'N/A')[:100]}")
except Exception as e:
    print(f"  ERROR: {e}")

# 6. data.gov.in search
print("\n" + "=" * 70)
print("6. data.gov.in — CPI search")
print("=" * 70)
try:
    url = "https://data.gov.in/backend/api3/action/package_search?q=CPI+inflation+India&rows=5"
    status, data = fetch_json(url, 15)
    print(f"  Status: {status}")
    results = data.get("result", {}).get("results", [])
    for r in results[:3]:
        print(f"  Dataset: {r.get('title', 'N/A')[:80]}")
except Exception as e:
    print(f"  ERROR: {e}")
