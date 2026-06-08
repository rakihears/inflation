import json
import os

INPUT_FILE = os.path.join(os.path.dirname(__file__), "usd_inr_rates.json")
OUTPUT_FILE = os.path.join(os.path.dirname(__file__), "usd_inr_rates.json")

with open(INPUT_FILE, "r") as f:
    payload = json.load(f)

data = payload["data"]

# Sort ascending by year to ensure correct ordering
data.sort(key=lambda x: x["Year"])

# Compute YoY % change, absolute INR change, and previous year rate
for i, entry in enumerate(data):
    if i == 0:
        entry["PrevRate"]      = None
        entry["ChangeINR"]     = None
        entry["ChangePercent"] = None
        entry["Trend"]         = "baseline"
    else:
        prev_rate  = data[i - 1]["Rate"]
        curr_rate  = entry["Rate"]
        change_inr = round(curr_rate - prev_rate, 2)
        change_pct = round(((curr_rate - prev_rate) / prev_rate) * 100, 2)
        entry["PrevRate"]      = prev_rate
        entry["ChangeINR"]     = change_inr        # absolute INR difference vs previous year
        entry["ChangePercent"] = change_pct
        entry["Trend"]         = "depreciation" if change_pct > 0 else ("appreciation" if change_pct < 0 else "stable")

payload["data"] = data
payload["_metadata"]["fields"] = {
    "Year":          "Calendar year",
    "Rate":          "Annual average INR per 1 USD (this year)",
    "PrevRate":      "Annual average INR per 1 USD (previous year)",
    "ChangeINR":     "Absolute change in INR vs previous year (positive = INR weakened, negative = INR strengthened)",
    "ChangePercent": "Year-over-year percentage change (positive = depreciation, negative = appreciation)",
    "Trend":         "Direction: 'depreciation', 'appreciation', 'stable', or 'baseline'"
}

with open(OUTPUT_FILE, "w") as f:
    json.dump(payload, f, indent=4)

print(f"Updated {OUTPUT_FILE} with YoY % change for {len(data)} years.\n")
print(f"{'Year':<6} {'Prev(INR/$)':>11} {'Rate(INR/$)':>11} {'Change INR':>11} {'Change %':>10} {'Trend':<14}")
print("-" * 67)
for entry in data:
    prev  = f"{entry['PrevRate']:>10.2f}"  if entry["PrevRate"]      is not None else "         -"
    chg_r = f"{entry['ChangeINR']:>+10.2f}" if entry["ChangeINR"]    is not None else "         -"
    chg_p = f"{entry['ChangePercent']:>+.2f}%" if entry["ChangePercent"] is not None else "  baseline"
    print(f"{entry['Year']:<6} {prev:>11} {entry['Rate']:>11.2f} {chg_r:>11} {chg_p:>10}  {entry['Trend']:<14}")
