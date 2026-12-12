# v0.4.1 Findings → v0.4.2 Remediation Map

Baseline commit: `9c2f192f507575c3a82cdc2eedd077ee814d9197`

| Finding | Historical severity | Status after Phase 0–3 | Fix evidence |
|---|---|---|---|
| 1 Provider network connectivity | HIGH | RESOLVED (architecture) | `services/egress-proxy/`, compose `provider_egress`, Phase 1 report |
| 2 Provider response size | HIGH/MEDIUM | RESOLVED | `provider_http.read_bounded`, Phase 1–2 tests |
| 3 Broad `/v1/` allowlist | MEDIUM | RESOLVED | `tool_client.match_enterprise_route` + `ENTERPRISE_IT_ROUTES` |
| 4 Secret scanner coverage | MEDIUM | PARTIALLY RESOLVED | Added OpenAI/Anthropic/github_pat_/bearer patterns |
| 5 Version provenance | MEDIUM | RESOLVED | `VERSION`=0.4.2, `ANTEX_GIT_SHA`, removed `0.4.0-phase5` |
| 6 Historical report status | MEDIUM | RESOLVED | HISTORICAL banners + this map + Phase 0 v0.4.2 report |
| NEW Dockerfile missing tool_client | HIGH | RESOLVED | Phase 1 Dockerfile COPY |
| NEW Redirect forwards API key | MEDIUM | RESOLVED | Provider helper rejects redirects |
