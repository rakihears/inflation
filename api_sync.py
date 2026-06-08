"""
api_sync.py — Fetch and cache inflation & FX rates from REST APIs.
Delegates all operations to DataCacheManager.
"""
import os
import threading
from data_cache import DataCacheManager

def sync_data_from_apis(base_dir=None):
    """Sync all datasets from APIs via DataCacheManager."""
    if base_dir is None:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(base_dir, "data")
    mgr = DataCacheManager(data_dir)
    # Full versioned cache sync
    mgr.sync_all()

def start_background_sync(base_dir=None, on_success_callback=None):
    """Start the sync process in a background thread so it doesn't block GUI startup."""
    def run():
        sync_data_from_apis(base_dir)
        if on_success_callback:
            on_success_callback()
            
    t = threading.Thread(target=run, name="DataCacheSync", daemon=True)
    t.start()
    return t

if __name__ == "__main__":
    import sys
    print("=" * 70)
    print("RUNNING STANDALONE PREPARE STEP — DATA OBSERVATORY API SYNC")
    print("=" * 70)
    
    base_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(base_dir, "data")
    mgr = DataCacheManager(data_dir)
    
    print(f"Data Directory:  {mgr.data_dir}")
    print(f"Manifest Path:   {mgr.manifest_path}")
    print(f"Needs Sync:      {mgr.needs_sync()}")
    print("-" * 70)
    print("Starting full cache database sync from authentic REST API seeds...")
    
    results = mgr.sync_all()
    
    print("\nSync Results:")
    for name, changed in results.items():
        status = "CHANGED (New Version Created)" if changed else "unchanged"
        cached = mgr.get(name)
        count = len(cached) if cached else 0
        print(f"  {name:20} : {status} ({count} records)")
        
    print("=" * 70)
    print("Prepare step complete. Local cache files and version snapshots updated.")
    print("=" * 70)
