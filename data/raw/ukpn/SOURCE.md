# UKPN Open Data Portal extract

- **Portal:** https://ukpowernetworks.opendatasoft.com (Explore API v2.1), signed-in account
- **Retrieved:** 2026-12-07
- **File:** `ukpn_extract_2026-12-07.json`. It holds only rows relevant to Harlow West Grid and the campus circuits, plus site-level aggregates of the data-centre demand profiles. API responses were copied by hand-written aggregation queries (`select`, `where`, `group_by`). No values were edited.

| Block in JSON | Dataset id | Notes |
|---|---|---|
| `harlow_west_grid_33kv.ltds_3a_observed` | `ukpn-ltds-table-3a-load-data-observed` | LTDS published 29 May 2026 |
| `harlow_west_grid_33kv.ltds_3b_true` | `ukpn-ltds-table-3b-load-data-true` | |
| `grid_transformers_132_33kv` | `ukpn-ltds-table-2a-transformer-2w` | |
| `campus_circuits_33kv`, `infeed_132kv` | `ukpn-ltds-table-1-circuit-data` | The match to Kao is **inferred** (3 × 33 kV, 5 km), not stated by UKPN |
| `interest_connections_*` | `ukpn-ltds-table-6-interest-connections` | |
| `infrastructure_projects_rye_house_gsp` | `ukpn-ltds-infrastructure-projects` | |
| `data_centres_by_local_authority` | `ukpn-data-centres-by-local-authority` | |
| `data_centre_demand_profiles` | `ukpn-data-centre-demand-profiles` | 6,168,270 rows; CC BY 4.0; sites anonymised by UKPN. Do not attempt to identify them |

The aggregation method for the profile shapes is stored in the JSON (`_shape_method`).
