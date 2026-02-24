This context file prototype demonstrates a **single LLM-readable context pack** approach:
- A stable **glossary + rules**
- **Schema snapshots** for two raw metrics formats
- A worked example of **release-to-release diff** (land_cover)

---

## 1) Glossary & QA rules (draft)

### metrics folder (raw metrics)
- Raw metrics are **grouped by unique values** in relevant columns (theme-dependent).
- Example (addresses): grouped by `country`, `datasets`, `address_level_1/2/3`, and `change_type`.
- Remaining columns are mostly counts (`*_count`, `total_count`) for that grouping.

**QA rule:** For accurate counts for a release, exclude rows where `change_type = 'removed'`.

### theme_column_summary_stats
- Aggregates raw metrics into **total column counts per release**
- Used for at-a-glance QA against previous releases

### theme_class_summary_stats
- Aggregates coverage for values like `subtype`, `class`, `subclass` (theme/type dependent)
- Compared to previous releases to view change

---

## 2) Ingest report 

| name                      | path                                                               |   rows |   cols |   skipped_lines |
|:--------------------------|:-------------------------------------------------------------------|-------:|-------:|----------------:|
| metrics_addresses_like    | /mnt/data/part-00000-a6ae7f2e-7464-4ae1-b770-e53ab6b017b5-c000.csv | 573708 |     23 |              -1 |
| metrics_subtypeclass_like | /mnt/data/part-00000-779d451b-154f-4303-ab2e-e8078901f001-c000.csv |   5436 |     30 |               0 |
| land_cover_2025_07_23     | /mnt/data/2025-07-23.0.theme=base.type=land_cover.csv              |      1 |     11 |               0 |
| land_cover_2024_11_13     | /mnt/data/2024-11-13.0.theme=base.type=land_cover.csv              |      1 |     11 |               0 |

---

## 3) Raw metrics schema snapshots

### A) “addresses-style” raw metrics (sample file)
- File: `/mnt/data/part-00000-a6ae7f2e-7464-4ae1-b770-e53ab6b017b5-c000.csv`
- Rows: 573708  
- Columns: 23

| column | type |
|---|---|
| country | string |
| datasets | string |
| address_level_1 | string |
| address_level_2 | string |
| address_level_3 | string |
| change_type | string |
| average_geometry_length_km | number |
| total_geometry_length_km | number |
| average_geometry_area_km2 | number |
| total_geometry_area_km2 | number |
| id_count | number |
| geometry_count | number |
| bbox_count | number |
| country_count | number |
| postcode_count | number |
| street_count | number |
| number_count | number |
| unit_count | number |
| address_levels_count | number |
| postal_city_count | number |
| version_count | number |
| sources_count | number |
| total_count | number |

### B) “subtype/class-style” raw metrics (sample file)
- File: `/mnt/data/part-00000-779d451b-154f-4303-ab2e-e8078901f001-c000.csv`
- Rows: 5436  
- Columns: 30

| column | type |
|---|---|
| subtype | string |
| class | string |
| country | string |
| datasets | string |
| change_type | string |
| average_geometry_length_km | number |
| total_geometry_length_km | number |
| average_geometry_area_km2 | number |
| total_geometry_area_km2 | number |
| id_count | number |
| geometry_count | number |
| bbox_count | number |
| country_count | number |
| version_count | number |
| sources_count | number |
| cartography_count | number |
| subtype_count | number |
| class_count | number |
| names_count | number |
| wikidata_count | number |
| perspectives_count | number |
| local_type_count | number |
| region_count | number |
| hierarchies_count | number |
| parent_division_id_count | number |
| norms_count | number |
| population_count | number |
| capital_division_ids_count | number |
| capital_of_divisions_count | number |
| total_count | number |

---

## 4) Worked example: land_cover summary stats diff (2025-07-23 vs 2024-11-13)

Source files:
- Current: `/mnt/data/2025-07-23.0.theme=base.type=land_cover.csv`
- Previous: `/mnt/data/2024-11-13.0.theme=base.type=land_cover.csv`

### 4.1 At-a-glance diff table

| metric      |   current |   previous |      delta |   pct_change |
|:------------|----------:|-----------:|-----------:|-------------:|
| id          | 123302114 |  476216071 | -352913957 |    -0.741079 |
| total_count | 123302114 |  476216071 | -352913957 |    -0.741079 |
| geometry    | 123302114 |  240946950 | -117644836 |    -0.48826  |
| bbox        | 123302114 |  240946950 | -117644836 |    -0.48826  |
| version     | 123302114 |  240946950 | -117644836 |    -0.48826  |
| sources     | 123302114 |  240946950 | -117644836 |    -0.48826  |
| subtype     | 123302114 |  240946950 | -117644836 |    -0.48826  |
| cartography | 123302114 |  240946950 | -117644836 |    -0.48826  |

Interpretation:
- `delta = current - previous`
- `pct_change` shown only when `previous != 0`

---

## 5) Pre-injected prompt pack

1) **Never invent numbers.** Use only values in this file.
2) For “accurate counts,” always exclude `change_type='removed'` unless explicitly requested otherwise.
3) For “what changed,” answer in this order:
   - Biggest absolute deltas
   - Biggest % changes (use a baseline threshold, e.g. previous ≥ 100)
   - New keys / vanished keys (if computed)
   - Suggested drilldown questions
4) If something can’t be answered from this pack:
   - say what’s missing and propose a drilldown query template (future tool mode).
