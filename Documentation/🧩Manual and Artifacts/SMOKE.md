# Smoke test — DATABASE.server.BIM

Is `DATABASE.server.BIM` deployed? Written by `.apk.scripts/smoke.py` from the module's own shape; what each check means is in that script's header.

← [Wiki home](../README.md)

**✅ PASS** — 2/2 checks, since 2026-11-04 21:31 EST

| Check | Target | Result | Detail |
|---|---|---|---|
| pushed | [APK.audio.Docker.DATABASE.server.BIM](https://github.com/LikeDotAudio/APK.audio.Docker.DATABASE.server.BIM.git) | ✅ | HEAD is on origin |
| container | `Storage-BIM` | ✅ | running, healthy |

Re-run: `python3 .apk.scripts/smoke.py PODS/POD.database/DATABASE.server.BIM`

<!-- smoke:sig 80d43b082c91 since 2026-11-04 21:31 EST -->
