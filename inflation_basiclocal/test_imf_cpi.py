"""Test IMF CPI dataflow and OECD for 2025 India data."""
import urllib.request, json

headers = {"User-Agent": "Mozilla/5.0 (InflationDashboard/2.0)"}

# 1. IMF CPI dataflow — Annual CPI Index for India
print("=" * 70)
print("1. IMF CPI — Annual Index (PCPI_IX)")
print("=" * 70)
try:
    url = "http://dataservices.imf.org/REST/SDMX_JSON.svc/CompactData/CPI/A.IN.PCPI_IX?startPeriod=2015&endPeriod=2026"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read())
    series = data.get("CompactData", {}).get("DataSet", {}).get("Series", {})
    if isinstance(series, dict):
        obs = series.get("Obs", [])
        if not isinstance(obs, list):
            obs = [obs]
        for o in obs:
            print(f"  {o.get('@TIME_PERIOD')}: {o.get('@OBS_VALUE')}")
    elif isinstance(series, list):
        for s in series[:2]:
            print(f"  Indicator: {s.get('@INDICATOR')}")
            obs = s.get("Obs", [])
            if not isinstance(obs, list):
                obs = [obs]
            for o in obs:
                print(f"    {o.get('@TIME_PERIOD')}: {o.get('@OBS_VALUE')}")
except Exception as e:
    print(f"  ERROR: {e}")

# 2. IMF CPI — Annual % Change (PCPI_PC_CP_A_PT) for inflation rate
print("\n" + "=" * 70)
print("2. IMF CPI — Annual % Change (inflation rate)")
print("=" * 70)
try:
    url = "http://dataservices.imf.org/REST/SDMX_JSON.svc/CompactData/CPI/A.IN.PCPI_PC_CP_A_PT?startPeriod=2015&endPeriod=2026"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read())
    series = data.get("CompactData", {}).get("DataSet", {}).get("Series", {})
    if isinstance(series, dict):
        obs = series.get("Obs", [])
        if not isinstance(obs, list):
            obs = [obs]
        for o in obs:
            print(f"  {o.get('@TIME_PERIOD')}: {o.get('@OBS_VALUE')}%")
    elif isinstance(series, list):
        for s in series[:2]:
            print(f"  Indicator: {s.get('@INDICATOR')}")
            obs = s.get("Obs", [])
            if not isinstance(obs, list):
                obs = [obs]
            for o in obs:
                print(f"    {o.get('@TIME_PERIOD')}: {o.get('@OBS_VALUE')}%")
except Exception as e:
    print(f"  ERROR: {e}")

# 3. IMF CPI — List available indicators for India
print("\n" + "=" * 70)
print("3. IMF CPI — All available India indicators")
print("=" * 70)
try:
    url = "http://dataservices.imf.org/REST/SDMX_JSON.svc/CompactData/CPI/A.IN.?startPeriod=2024&endPeriod=2026"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read())
    series = data.get("CompactData", {}).get("DataSet", {}).get("Series", [])
    if isinstance(series, dict):
        series = [series]
    print(f"  Found {len(series)} indicator series")
    for s in series:
        indicator = s.get("@INDICATOR", "?")
        obs = s.get("Obs", [])
        if not isinstance(obs, list):
            obs = [obs]
        years = [o.get("@TIME_PERIOD") for o in obs]
        latest_val = obs[-1].get("@OBS_VALUE", "?") if obs else "?"
        print(f"  {indicator}: years={years}, latest={latest_val}")
except Exception as e:
    print(f"  ERROR: {e}")

# 4. IMF WEO — retry with different approach
print("\n" + "=" * 70)
print("4. IMF WEO DataMapper (PCPIPCH = CPI % change)")
print("=" * 70)
try:
    url = "https://www.imf.org/external/datamapper/api/v1/PCPIPCH/IND"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as r:
        data = json.loads(r.read())
    vals = data.get("values", {}).get("PCPIPCH", {}).get("IND", {})
    for yr in sorted(vals.keys())[-10:]:
        label = " <-- PROJECTED" if int(yr) >= 2026 else ""
        print(f"  {yr}: {vals[yr]}%{label}")
except Exception as e:
    print(f"  ERROR: {e}")
