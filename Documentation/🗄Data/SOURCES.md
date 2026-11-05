# Sources — what the library was folded from

| Source | Parts | Status |
|---|---:|---|
| `OS/BIM/parts.json` + `OS/BIM/library/` | 12 | **retired** (deleted 2026-11-04) — lives only in the library |
| EDITORS.Device built-in list | 5 | **retired** — the tests keep a fixture |
| EDITORS.BlockBuddy `BUILTIN_DEVICES` | 13 | **retired** — the tests keep a fixture |
| PanelBuddy / PatchPanel `data/vendors` | 2,174 | **retired** — row-for-row identical (0 differences) |
| Symbols seed corpus (enriched) | 7,433 | imported through the allowlist (`--symbols <Seeds>`) |
| Symbols seed corpus (raw) | 7,409 | imported as stubs |
| DATABASE.Microphones.Like.audio brands | 2,064 | live source (that site keeps its own data) |
| the bench (instance registry) | 3+ | stub parts for models discovery found and nothing described (`sources: discovered`) |
| skipped | 1,152 | project builds / quote items (1,145), internal maker (5), charge lines (2) |

After folding 33 spellings: **18,383 parts, 1,184 makers**. A retired source's files are deleted; its parts
survive because the importer reads the existing library as a layer ranked as each part's best source.
Departments come from description words (`CLASS_RULES`), then — for a part no word classifies — its maker's
leading department, labelled "(by maker)" (`by_maker_fallback`). "Other" went 2,733 → 442 on 2026-11-04, and every
model on the bench is declared (ROAD-3510, closed).
