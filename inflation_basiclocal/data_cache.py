"""
data_cache.py — Versioned data cache manager with change detection.

Responsibilities:
  1. Local-first: always load from cache files instantly
  2. Background sync: fetch from APIs periodically
  3. Change detection: SHA-256 hash comparison
  4. Version tracking: snapshot + manifest on every data change
  5. Retry + fallback: exponential backoff, graceful degradation
"""

import json
import os
import hashlib
import datetime
import time
import threading
import shutil
import logging

from data_sources import DATA_SOURCES, fetch_source, _gold_to_yearly_avg

# ── Logging ───────────────────────────────────────────────────────────────────
logger = logging.getLogger("data_cache")
_log_handler = logging.StreamHandler()
_log_handler.setFormatter(logging.Formatter(
    "[%(asctime)s] %(levelname)s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
))
logger.addHandler(_log_handler)
logger.setLevel(logging.INFO)

# Also log to file
_BASE = os.path.dirname(os.path.abspath(__file__))
_file_handler = logging.FileHandler(
    os.path.join(_BASE, "api_sync.log"), encoding="utf-8"
)
_file_handler.setFormatter(logging.Formatter(
    "[%(asctime)s] %(levelname)s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
))
logger.addHandler(_file_handler)


# ═══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _data_hash(data) -> str:
    """Deterministic SHA-256 of JSON-serialisable data."""
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H%M%S")


def _now_iso_full() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


# ═══════════════════════════════════════════════════════════════════════════════
# DERIVED DATASETS — computed from fetched data
# ═══════════════════════════════════════════════════════════════════════════════

def _derive_gold_inr(cache_dir: str) -> list[dict]:
    """Derive gold INR/gram from gold USD/oz + USD/INR rates."""
    # Load gold USD prices
    gold_path = os.path.join(cache_dir, "gold_prices_usd.json")
    fx_path = os.path.join(cache_dir, "usd_inr_rates.json")

    if not os.path.exists(gold_path) or not os.path.exists(fx_path):
        return []

    with open(gold_path, "r", encoding="utf-8") as f:
        gold_monthly = json.load(f)
    with open(fx_path, "r", encoding="utf-8") as f:
        fx_data = json.load(f)

    # Aggregate gold to yearly
    gold_yearly = _gold_to_yearly_avg(gold_monthly)
    gold_by_year = {r["Year"]: r["AvgPriceUSD_oz"] for r in gold_yearly}

    # Build FX lookup (handle both old and new format)
    fx_by_year = {}
    if isinstance(fx_data, list):
        for entry in fx_data:
            fx_by_year[entry["Year"]] = entry["Rate"]
    elif isinstance(fx_data, dict) and "data" in fx_data:
        for entry in fx_data["data"]:
            fx_by_year[entry["Year"]] = entry["Rate"]

    # Convert: USD/troy oz → INR/gram
    # 1 troy oz = 31.1035 grams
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


# Map of derived dataset name → derivation function
DERIVED_DATASETS = {
    "gold_prices_inr": _derive_gold_inr,
}


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class DataCacheManager:
    """Manages local cache of API-sourced datasets with versioning."""

    DEFAULT_SYNC_INTERVAL_HOURS = 24
    MAX_RETRIES = 3

    def __init__(self, data_dir: str = None):
        if data_dir is None:
            data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

        self.data_dir = data_dir
        self.cache_dir = os.path.join(data_dir, "cache")
        self.versions_dir = os.path.join(data_dir, "versions")
        self.manifest_path = os.path.join(data_dir, "manifest.json")

        # Ensure directories exist
        os.makedirs(self.cache_dir, exist_ok=True)
        os.makedirs(self.versions_dir, exist_ok=True)

        # Load or create manifest
        self.manifest = self._load_manifest()

    # ── Manifest ──────────────────────────────────────────────────────────────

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

    # ── Read (local-first) ────────────────────────────────────────────────────

    def get(self, dataset_name: str) -> list[dict] | None:
        """Load dataset from local cache. Returns None if not cached."""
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

    def get_as_dict(self, dataset_name: str, key_field: str = "Year") -> dict:
        """Load dataset and return as {key_field: record} dict."""
        data = self.get(dataset_name)
        if data is None:
            return {}
        return {rec[key_field]: rec for rec in data if key_field in rec}

    # ── Write + Version ───────────────────────────────────────────────────────

    def _save_to_cache(self, dataset_name: str, records: list[dict],
                       source_info: dict = None) -> bool:
        """
        Save records to cache. If data changed, create a version snapshot.
        Returns True if data was new or changed.
        """
        cache_file = os.path.join(self.cache_dir, f"{dataset_name}.json")
        new_hash = _data_hash(records)

        # Check existing
        ds_meta = self.manifest["datasets"].get(dataset_name, {})
        old_hash = ds_meta.get("data_hash")

        changed = (old_hash != new_hash)

        if changed:
            # Save to cache
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(records, f, indent=4, ensure_ascii=False)

            # Save version snapshot
            version_num = ds_meta.get("current_version", 0) + 1
            version_dir = os.path.join(self.versions_dir, dataset_name)
            os.makedirs(version_dir, exist_ok=True)
            version_file = os.path.join(
                version_dir, f"v{version_num}_{_now_iso()}.json"
            )
            shutil.copy2(cache_file, version_file)

            # Update manifest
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
            logger.info(
                f"[{dataset_name}] DATA CHANGED → v{version_num} "
                f"({len(records)} records, hash={new_hash[:12]}…)"
            )
        else:
            # Data unchanged — just update last_synced
            if dataset_name in self.manifest["datasets"]:
                self.manifest["datasets"][dataset_name]["last_synced"] = _now_iso_full()
            logger.info(f"[{dataset_name}] unchanged (hash={new_hash[:12]}…)")

        self._save_manifest()
        return changed

    # ── Sync (single dataset) ─────────────────────────────────────────────────

    def sync_dataset(self, name: str) -> bool:
        """
        Fetch a single dataset from its API source with retries.
        Returns True if data changed.
        """
        if name not in DATA_SOURCES:
            logger.warning(f"[{name}] not in DATA_SOURCES registry, skipping")
            return False

        source = DATA_SOURCES[name]
        url = source.get("url") or source["url_fn"]()

        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                logger.info(
                    f"[{name}] Fetching from {url[:80]}… (attempt {attempt})"
                )
                records = fetch_source(name)

                if not records:
                    logger.warning(f"[{name}] API returned empty data")
                    return False

                return self._save_to_cache(name, records, source)

            except Exception as e:
                wait = 2 ** (attempt - 1)
                logger.error(
                    f"[{name}] Attempt {attempt}/{self.MAX_RETRIES} failed: {e}"
                )
                if attempt < self.MAX_RETRIES:
                    logger.info(f"[{name}] Retrying in {wait}s…")
                    time.sleep(wait)

        # All retries exhausted — fall back to cache
        cached = self.get(name)
        if cached:
            logger.warning(
                f"[{name}] All retries failed. Using cached data "
                f"({len(cached)} records)"
            )
        else:
            logger.error(f"[{name}] All retries failed and NO cached data exists!")
        return False

    # ── Sync (derived datasets) ───────────────────────────────────────────────

    def sync_derived(self, name: str) -> bool:
        """Compute a derived dataset from already-cached data."""
        if name not in DERIVED_DATASETS:
            logger.warning(f"[{name}] not in DERIVED_DATASETS, skipping")
            return False
        try:
            records = DERIVED_DATASETS[name](self.cache_dir)
            if records:
                return self._save_to_cache(name, records, {
                    "attribution": "Derived from cached API data",
                    "description": f"Derived dataset: {name}",
                })
            else:
                logger.warning(f"[{name}] derivation returned empty")
                return False
        except Exception as e:
            logger.error(f"[{name}] derivation failed: {e}")
            return False

    # ── Sync All ──────────────────────────────────────────────────────────────

    def sync_all(self) -> dict[str, bool]:
        """Sync all registered data sources + derived datasets."""
        results = {}
        logger.info("=" * 60)
        logger.info("STARTING FULL DATA SYNC")
        logger.info("=" * 60)

        # 1. Fetch primary API sources
        for name in DATA_SOURCES:
            results[name] = self.sync_dataset(name)

        # 2. Compute derived datasets (depend on primary data)
        for name in DERIVED_DATASETS:
            results[name] = self.sync_derived(name)

        # 3. Update sync timestamp
        self.manifest["sync_config"]["last_full_sync"] = _now_iso_full()
        self._save_manifest()

        changed = [k for k, v in results.items() if v]
        logger.info("=" * 60)
        logger.info(
            f"SYNC COMPLETE — {len(changed)}/{len(results)} datasets changed"
        )
        if changed:
            logger.info(f"  Changed: {', '.join(changed)}")
        logger.info("=" * 60)

        return results

    # ── Staleness Check ───────────────────────────────────────────────────────

    def needs_sync(self) -> bool:
        """Check if data is stale based on configured interval."""
        last_sync = self.manifest["sync_config"].get("last_full_sync")
        if not last_sync:
            return True
        interval = self.manifest["sync_config"].get(
            "interval_hours", self.DEFAULT_SYNC_INTERVAL_HOURS
        )
        try:
            last_dt = datetime.datetime.fromisoformat(last_sync.replace("Z", "+00:00"))
            age_hours = (datetime.datetime.now(datetime.timezone.utc) - last_dt).total_seconds() / 3600
            return age_hours >= interval
        except (ValueError, TypeError):
            return True

    # ── Version History ───────────────────────────────────────────────────────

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

    def rollback(self, dataset_name: str, version_file: str) -> bool:
        """Restore a previous version to the active cache."""
        version_path = os.path.join(self.versions_dir, dataset_name, version_file)
        cache_path = os.path.join(self.cache_dir, f"{dataset_name}.json")
        if not os.path.exists(version_path):
            logger.error(f"Version file not found: {version_path}")
            return False

        shutil.copy2(version_path, cache_path)
        # Update hash in manifest
        with open(cache_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.manifest["datasets"].setdefault(dataset_name, {})
        self.manifest["datasets"][dataset_name]["data_hash"] = _data_hash(data)
        self.manifest["datasets"][dataset_name]["last_synced"] = _now_iso_full()
        self._save_manifest()
        logger.info(f"[{dataset_name}] Rolled back to {version_file}")
        return True


# ═══════════════════════════════════════════════════════════════════════════════
# BACKGROUND SYNC THREAD
# ═══════════════════════════════════════════════════════════════════════════════

def start_cache_sync(data_dir: str = None, on_complete=None):
    """
    Start a background thread that syncs all data if stale.
    Calls on_complete() when finished (for UI refresh).
    """
    def run():
        mgr = DataCacheManager(data_dir)
        if mgr.needs_sync():
            logger.info("Data is stale — starting background sync…")
            mgr.sync_all()
        else:
            logger.info("Data is fresh — skipping sync.")
        if on_complete:
            on_complete()

    t = threading.Thread(target=run, name="DataCacheSync", daemon=True)
    t.start()
    return t


# ═══════════════════════════════════════════════════════════════════════════════
# CLI for manual testing
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    mgr = DataCacheManager()
    print(f"Data dir: {mgr.data_dir}")
    print(f"Needs sync: {mgr.needs_sync()}")
    print()

    results = mgr.sync_all()
    print("\nResults:")
    for name, changed in results.items():
        status = "CHANGED" if changed else "unchanged"
        cached = mgr.get(name)
        count = len(cached) if cached else 0
        print(f"  {name}: {status} ({count} records)")

    print(f"\nManifest saved to: {mgr.manifest_path}")
