"""
validation.py — Data quality validation engine for macroeconomic time series.

Performs schema verification, outlier detection, data completeness audits,
and cross-source divergence checks (comparing World Bank and IMF sources).
Logs active anomalies directly to the SQLite database.
"""

import math
import datetime
from typing import List, Dict, Any
from database import EconomyDatabase

def run_validation(db: EconomyDatabase):
    """Run data quality validation rules on raw_series and populate validated_series."""
    print("[Validation] Starting database validation and promotion pipeline...")
    
    # 1. Fetch all unique raw series identifiers
    with db.get_connection() as conn:
        cursor = conn.execute("SELECT DISTINCT series_id, country FROM raw_series")
        series_keys = [dict(row) for row in cursor.fetchall()]
        
    for key in series_keys:
        series_id = key["series_id"]
        country = key["country"]
        
        # Clear existing anomalies for this series/country before re-running
        db.clear_anomalies(series_id, country)
        
        raw_records = db.get_raw_series(series_id, country)
        if not raw_records:
            continue
            
        # Run validations
        validated_records = []
        anomalies_found = []
        
        # Sort ascending by year to run YoY checks
        raw_sorted = sorted(raw_records, key=lambda x: x["Year"])
        
        # Compute YoY standard deviation for outlier check
        yoy_changes = []
        for i in range(1, len(raw_sorted)):
            val_prev = raw_sorted[i-1]["Value"]
            val_curr = raw_sorted[i]["Value"]
            yoy_changes.append(val_curr - val_prev)
            
        if len(yoy_changes) >= 3:
            mean_yoy = sum(yoy_changes) / len(yoy_changes)
            variance = sum((x - mean_yoy) ** 2 for x in yoy_changes) / len(yoy_changes)
            std_yoy = math.sqrt(variance)
        else:
            std_yoy = None
            
        # Check years completeness
        all_years = {r["Year"] for r in raw_sorted}
        min_year = min(all_years)
        max_year = max(all_years)
        for y in range(min_year, max_year + 1):
            if y not in all_years:
                db.add_anomaly(
                    series_id, country, y, 0.0,
                    "missing_data",
                    f"Data gap detected. Year {y} is missing in series '{series_id}'."
                )
                
        # Validate individual records
        for i, rec in enumerate(raw_sorted):
            year = rec["Year"]
            val = rec["Value"]
            source = rec["source"]
            status = "valid"
            
            # Rule 1: Schema / bounds checks
            current_year = datetime.date.today().year
            if not (1960 <= year <= current_year + 1):
                status = "anomaly"
                db.add_anomaly(
                    series_id, country, year, val,
                    "out_of_bounds",
                    f"Year {year} is out of allowable range [1960, {current_year + 1}]."
                )
                
            if math.isnan(val) or math.isinf(val):
                status = "anomaly"
                db.add_anomaly(
                    series_id, country, year, val,
                    "invalid_number",
                    f"Value is NaN or infinite."
                )
                
            # Rule 2: Outlier detection
            if std_yoy is not None and std_yoy > 0.01 and i > 0:
                prev_val = raw_sorted[i-1]["Value"]
                change = val - prev_val
                # Flag if YoY change is greater than 3.5 standard deviations (Z-score check)
                z_score = abs(change - mean_yoy) / std_yoy
                # Add a threshold of absolute change to avoid flags on minor fluctuations
                is_high_variance = z_score > 3.5 and abs(change) > 3.0
                
                # Exclude expected high-fluctuation series (like GDP in current USD)
                # which can grow quickly, or index values. Flag mostly rates/percentages.
                is_rate_series = "%" in rec["source"] or "inflation" in series_id or "growth" in series_id
                
                if is_high_variance and is_rate_series:
                    db.add_anomaly(
                        series_id, country, year, val,
                        "outlier",
                        f"Significant YoY shift ({change:+.2f} percentage points, Z-score={z_score:.1f})."
                    )
            
            validated_records.append({
                "Year": year,
                "Value": val,
                "source": source,
                "status": status
            })
            
        # Promote validated records to the Analytics DB (validated_series)
        db.insert_validated_records(series_id, country, validated_records, raw_sorted[0]["source"])

    # 5. Cross-Source consistency validation: World Bank vs IMF WEO
    # Check Inflation Rates
    _check_cross_source_divergence(
        db, "wb_inflation_rate", "imf_inflation_rate", 
        max_diff=2.0, label="Inflation"
    )
    
    # Check GDP Growth
    _check_cross_source_divergence(
        db, "wb_gdp_growth_annual", "imf_gdp_growth_annual", 
        max_diff=1.5, label="GDP Growth"
    )
    
    print("[Validation] Validation run completed.")

def _check_cross_source_divergence(db: EconomyDatabase, wb_id: str, imf_id: str, max_diff: float, label: str):
    """Compare World Bank and IMF values. Log anomaly if they diverge beyond max_diff."""
    target_countries = ["IND", "USA", "CHN", "JPN", "DEU", "GBR"]
    for country in target_countries:
        wb_data = {r["Year"]: r["Value"] for r in db.get_raw_series(wb_id, country)}
        imf_data = {r["Year"]: r["Value"] for r in db.get_raw_series(imf_id, country)}
        
        shared_years = set(wb_data.keys()) & set(imf_data.keys())
        for y in shared_years:
            wb_val = wb_data[y]
            imf_val = imf_data[y]
            diff = abs(wb_val - imf_val)
            if diff > max_diff:
                db.add_anomaly(
                    wb_id, country, y, wb_val,
                    "divergence",
                    f"Cross-source divergence: World Bank={wb_val:.2f}%, IMF={imf_val:.2f}% (Diff={diff:.2f}% > {max_diff}%)"
                )

if __name__ == "__main__":
    db = EconomyDatabase()
    run_validation(db)
