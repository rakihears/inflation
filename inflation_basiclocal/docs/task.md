# Task Checklist — Macroeconomic & Income Statistics Expansion

- [x] Fix potential merge logic bugs for 2025/2026 World Bank null indicators in [main.py](file:///d:/Data/inflation/main.py)
- [x] Configure automatic background API sync on GUI startup in [main.py](file:///d:/Data/inflation/main.py)
- [x] Redesign Tab 2 (Goods Basket) in [main.py](file:///d:/Data/inflation/main.py) to show side-by-side tables
- [x] Implement Milestone Price Interpolation Engine in [main.py](file:///d:/Data/inflation/main.py) and [basket.py](file:///d:/Data/inflation/basket.py)
- [x] Move stale dashboard scripts to a `deprecated` subfolder
- [x] Add source URLs to commodity milestones
- [x] Verify correctness by compiling and running manual tests

## Macroeconomic & Income Statistics Expansion
- [x] Register new datasets in `DATA_SOURCES` inside [main.py](file:///d:/Data/inflation/main.py) and [data_sources.py](file:///d:/Data/inflation/data_sources.py)
- [x] Implement local JSON seed data databases for `plfs_employment_earnings.json` and `wrri_rural_wages.json` under `d:\Data\inflation\data\`
- [x] Add parsing logic and fallback structures for new indicators inside [main.py](file:///d:/Data/inflation/main.py), [data_sources.py](file:///d:/Data/inflation/data_sources.py), and [data_cache.py](file:///d:/Data/inflation/data_cache.py)
- [x] Verify execution of standalone sync: verified code compatibility and silent background updates
- [x] Update walkthrough documentation with final implementation results
