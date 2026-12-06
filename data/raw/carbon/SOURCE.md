# Grid carbon intensity, 2025, hourly (GB national)

- **Source:** NESO Data Portal, "Historic generation mix and carbon intensity" — resource "Historic GB Generation Mix" (`df_fuel_ckan.csv`), column `CARBON_INTENSITY`, half-hourly, UTC.
  Page: https://www.neso.energy/data-portal/historic-generation-mix
  File: https://api.neso.energy/dataset/88313ae5-94e4-4ddc-a790-593554d8c6b9/resource/f93d1835-75bc-43e5-84ad-12472b180a98/download/df_fuel_ckan.csv
- **Licence:** NESO Open Data Licence. Attribution: "Contains data from the National Energy System Operator (NESO)".
- **Retrieved:** 2026-12-06, 314,323 half-hourly rows (2009-01-01 to 2026-12-06 09:00 UTC, 63.4 MB).
- **Processing (in the browser, on the NESO page, because the workspace proxy blocks api.neso.energy):**
  rows with DATETIME in 2025 (17,520 half-hours, every hour has exactly 2) → mean per UTC hour → rounded to the nearest g/kWh.
- **Integrity check:** values carried across verified on both sides — count 8,760, sum 1,113,416, min 22, max 295,
  order-sensitive hash (h = h*31 + v mod 1e9+7) 97,041,533. All matched.
- **Cross-check against the brief:** NESO 2025 annual mean of the half-hourly series = 126.9 g/kWh; the brief's
  base value is "about 126–127 g/kWh". Consistent.
- **Annual means from the same file (half-hourly, g/kWh):** 2019 189.2 · 2020 168.0 · 2021 183.3 · 2022 181.1 ·
  2023 149.0 · 2024 124.0 · 2025 126.9 · 2026 (to 6 Dec) 147.0.
