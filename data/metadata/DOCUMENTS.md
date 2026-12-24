# The MTA documents behind the metadata

Each data.ny.gov dataset used here comes with two PDFs, an overview and a data dictionary. Their extracted text
was committed here until 2026-12-23. It was removed because the portal's terms do not settle whether documents
that may hold third-party material can be republished. No code reads them.
Two things rest on facts a person took from them: what the columns mean (stated in `data/README.md`), and the list
of route labels that share a street (`VIOLATION_LABELS` in `src/nbc/stretches.py`), which the stretch check uses.

To read one, use its link, or `PYTHONPATH=src python -m nbc.fetch metadata`, which saves the PDFs and their text
under `data/raw/attachments/` (not committed).

The SHA-256 is of the text that `pdftotext -layout` made from the PDF (UTF-8, LF line ends), not of the PDF: the
PDFs were not kept or hashed. The links are built from the file ids in `<id>.json`; they were not opened again on
2026-12-23. The MTA may have replaced a file since the date fetched.

| Document | Link | Fetched (UTC) | SHA-256 of the extracted text |
|---|---|---|---|
| Data dictionary: MTA Bus Route Segment Speeds: 2023 - 2024 (`58t6-89vi`) | [MTA_BusRouteSegmentSpeeds_DataDictionary.pdf](https://data.ny.gov/api/views/58t6-89vi/files/beb22e83-3ee2-40b1-a91c-885c7ff5c232?download=true&filename=MTA_BusRouteSegmentSpeeds_DataDictionary.pdf) | 2026-12-15 | `9a51c43a339475728403af19bd97341a6f02f9bcbce4f2f25d08ab7f62328cb0` |
| Overview: MTA Bus Route Segment Speeds: 2023 - 2024 (`58t6-89vi`) | [MTA_BusRouteSegmentSpeeds_Overview.pdf](https://data.ny.gov/api/views/58t6-89vi/files/a7442c1e-8d29-4232-958b-977686141dd1?download=true&filename=MTA_BusRouteSegmentSpeeds_Overview.pdf) | 2026-12-15 | `49993ff995e0f0431294983ea173a382d4342fdd0a02e0564cc002ddf1bfcd73` |
| Data dictionary: MTA Bus Speeds: Beginning 2015 (`cudb-vcni`) | [MTA_BusSpeeds_DataDictionary.pdf](https://data.ny.gov/api/views/cudb-vcni/files/7afa8cab-4acb-493d-98a9-5b831ad7f703?download=true&filename=MTA_BusSpeeds_DataDictionary.pdf) | 2026-12-15 | `969ef8888bf1bfcb3eca5ac1bd6b0e902645cd6b488a5d74b527aa1f89115e0a` |
| Overview: MTA Bus Speeds: Beginning 2015 (`cudb-vcni`) | [MTA_BusSpeeds_Overview.pdf](https://data.ny.gov/api/views/cudb-vcni/files/4651b2dd-ba2f-42fd-af22-9e359c33c458?download=true&filename=MTA_BusSpeeds_Overview.pdf) | 2026-12-15 | `a57fe9210c2c06042379634261cc8f40f71e247a90642188e432110e4079c50e` |
| Data dictionary: MTA Bus Automated Camera Enforcement Violations: Beginning October 2019 (`kh8p-hcbm`) | [MTA_ACEViolations_DataDictionary.pdf](https://data.ny.gov/api/views/kh8p-hcbm/files/7e5d97fd-315d-4ced-9ed2-878f0cc5cdc9?download=true&filename=MTA_ACEViolations_DataDictionary.pdf) | 2026-12-15 | `b5fed695377b485ea22eb5cafb4fd7802aea8238f85f0db9b988a1a1fbf665d2` |
| Overview: MTA Bus Automated Camera Enforcement Violations: Beginning October 2019 (`kh8p-hcbm`) | [MTA_ACEViolations_Overview.pdf](https://data.ny.gov/api/views/kh8p-hcbm/files/97705606-28f8-4869-8d12-f51724514016?download=true&filename=MTA_ACEViolations_Overview.pdf) | 2026-12-15 | `db6266ef368d5e6028229bfa6244da39f4b9881a47e0d79217384295c2025465` |
| Data dictionary: MTA Bus Automated Camera Enforced Routes: Beginning October 2019 (`ki2b-sg5y`) | [MTA_BusAutomatedCameraEnforcedRoutes_DataDictionary.pdf](https://data.ny.gov/api/views/ki2b-sg5y/files/289eb28c-3d89-48b8-b944-4a6091637431?download=true&filename=MTA_BusAutomatedCameraEnforcedRoutes_DataDictionary.pdf) | 2026-12-15 | `cf97275a96aec139a5335bbc89cdc1a759053502818fc3c8df76896cea964346` |
| Overview: MTA Bus Automated Camera Enforced Routes: Beginning October 2019 (`ki2b-sg5y`) | [MTA_BusAutomatedCameraEnforcedRoutes_Overview.pdf](https://data.ny.gov/api/views/ki2b-sg5y/files/96290c52-c43c-46bb-af20-48ccfdaf0a10?download=true&filename=MTA_BusAutomatedCameraEnforcedRoutes_Overview.pdf) | 2026-12-15 | `94929e7c58abd7a4a912ae4327eb1cb23026be30f48184d5bc3463080fd05919` |
| Data dictionary: MTA Bus Route Segment Speeds: Beginning 2025 (`kufs-yh3x`) | [MTA_BusRouteSegmentSpeeds_DataDictionary.pdf](https://data.ny.gov/api/views/kufs-yh3x/files/bd874ac3-8c5e-4fa7-8eec-eb06eb645613?download=true&filename=MTA_BusRouteSegmentSpeeds_DataDictionary.pdf) | 2026-12-15 | `9a51c43a339475728403af19bd97341a6f02f9bcbce4f2f25d08ab7f62328cb0` |
| Overview: MTA Bus Route Segment Speeds: Beginning 2025 (`kufs-yh3x`) | [MTA_BusRouteSegmentSpeeds_Overview.pdf](https://data.ny.gov/api/views/kufs-yh3x/files/40a05f94-c74b-464c-a5f9-96205ac2c6f8?download=true&filename=MTA_BusRouteSegmentSpeeds_Overview.pdf) | 2026-12-15 | `49993ff995e0f0431294983ea173a382d4342fdd0a02e0564cc002ddf1bfcd73` |
| Data dictionary: MTA Central Business District Bus Speeds: Beginning 2023 (`r6db-kkzj`) | [MTA_CBDBusSpeeds_DataDictionary.pdf](https://data.ny.gov/api/views/r6db-kkzj/files/d4da7c7a-2bc7-4360-a7ed-f371524fd03d?download=true&filename=MTA_CBDBusSpeeds_DataDictionary.pdf) | 2026-12-15 | `f1639f0483ccf41f96dc868204229f9722f7fa98f52f71ac058bb1e56347861a` |
| Overview: MTA Central Business District Bus Speeds: Beginning 2023 (`r6db-kkzj`) | [MTA_CBDBusSpeeds_Overview.pdf](https://data.ny.gov/api/views/r6db-kkzj/files/417c5fb7-336c-44e1-a014-13e6d6a6e242?download=true&filename=MTA_CBDBusSpeeds_Overview.pdf) | 2026-12-15 | `a5edea3ecf6fd0f14888416a2d4028b6e83ff3a9867b2e3efcd52e53a59e59f6` |
