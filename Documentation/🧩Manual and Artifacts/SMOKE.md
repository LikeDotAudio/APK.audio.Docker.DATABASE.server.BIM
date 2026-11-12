# Smoke test — DATABASE.server.BIM

Is `DATABASE.server.BIM` deployed? Written by `.apk.scripts/smoke.py` from the module's own shape; what each check means is in that script's header.

← [Wiki home](../README.md)

**✅ PASS** — 3/3 checks, since 2026-11-12 00:15 EST

| Check | Target | Result | Detail |
|---|---|---|---|
| pushed | [APK.audio.Docker.DATABASE.server.BIM](https://github.com/LikeDotAudio/APK.audio.Docker.DATABASE.server.BIM.git) | ✅ | HEAD is on origin |
| container | `Storage-BIM` | ✅ | running, healthy |
| container | `Storage-BIM-ifcfm` | ✅ | running, healthy |

Re-run: `python3 .apk.scripts/smoke.py PODS/POD.database/DATABASE.server.BIM`

<!-- smoke:sig 0cc6fde9c483 since 2026-11-12 00:15 EST -->
