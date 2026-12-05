# PORT: upstream and self-contained APK design
Status: research and acceptance criteria, not an implemented runtime.
 
## Sources
- nx2android (MIT per README; third-party licenses preserved): https://github.com/shirai91/nx2android/tree/8154e7142de2f76745a8c3e9255e24934fe8bfea
- nx2android v0.4.0, published 2026-11-18: https://github.com/shirai91/nx2android/releases/tag/v0.4.0
- nx2Arm (GPL-3.0): https://github.com/zFitness/nx2arm/tree/8eefab270d94e4b746d7a3f560674a550796dcd5
- doom-port (GPL-3.0): https://github.com/Desm0nt/doom-port
 
Use nx2Arm as candidate on-device pipeline; compare nx2android upstream before importing fixes. Preserve licenses, notices, source provenance and corresponding source for distributed binaries. Do not copy game content, console keys or proprietary SDKs into PORT or releases.
 
## Findings
nx2android is a desktop porter, not a phone compiler. Its porter/pipeline.py coordinates game preparation and native host build, porter/romfs_pack.py supports block-compressed RomFS, porter/install.py transfers game data separately, and porter/driver.py changes the driver by repacking an APK. nxnative/dm/android/apk/mkapk.py generates binary manifest and packages native libraries and assets; apksign.py builds a stored ZIP and v2 signature entirely in memory. That implementation is not suitable unchanged for gigabyte-scale assets.
nx2Arm adds on-device tooling and an Android library, foreground build service and standalone export (porter/export_apk.py, GameApkExportServiceImpl.kt). Its existing export uses ADB to install and transfer data separately. This does not meet PORT's full APK requirement. Its native front already handles Back to open/close a menu, aspect stretch, super resolution, handheld/docked mode and FPS controls. Driver selection and independent render scale require explicit integration and capability checks.
 
## Required export contract
- Export one installable ARM64 APK containing the runtime, rewritten modules, shaders, game data, metadata, overlay and any selected compatible redistributable drivers.
- Never require PORT, ADB, separate OBB/cache or a network download on the recipient device. Use only locally supplied game files the user is authorized to port.
- Use an Android bootstrap activity, before NativeActivity, to stream embedded assets into getExternalFilesDir(null) (Android/data/<game package>/files), with byte progress, storage checks, safe relative paths, bounded extraction, integrity verification and a completion marker written last. Preserve saves and user settings on update; stage changed assets and recover cleanly from interruption. App-specific files are normally removed on uninstall.
- Rebase all pack-relative paths; do not carry absolute source-device paths or private keys in game assets.
- Replace in-memory ZIP/signing with bounded streaming or a vetted on-device packager; enforce ZIP and Android installer size limits before producing an APK. For oversized games report unsupported single-APK export, never silently emit external data or a stub. Installed APK plus extracted data require additional storage.
- Stable per-game application ID and private export signing identity; allow backups of that identity. PORT's own public test signing identity is separate and must not be used for production or exported games.
 
## Native overlay contract
Back opens/closes a real overlay over the game, consumes input while open, and never exits accidentally. Controls: aspect-fit/fill/stretch, supported upscaling, internal render resolution (distinct from output scaling), 30/60 FPS or original game cap if supported, Vulkan system/compatible bundled driver selection, save settings, resume and explicit exit. Driver changes apply on restart; render resolution and FPS must respect profile capabilities and game timing; unsupported settings disabled rather than fake. Include the same native overlay in standalone APK, not a dependency on PORT.
 
## PORT app distribution
Use a distinct application ID and stable debug signing identity across CI releases as requested. Public signing keys are test-only and anyone with the key can sign updates; do not treat signature alone as proof of authenticity. Updater checks PORT GitHub Releases, shows byte progress, validates package name/version/signature and uses Android installer confirmation. No custom GitHub secrets for debug builds. Publish only tested artifacts.
 
## Acceptance gates
1. Build on CI with pinned upstream and license notices.
2. On ARM64 device import a lawful supported NSP; prepare and run a test title offline.
3. Export APK; install on a clean device without PORT or ADB; extract data with progress; launch.
4. Interrupt extraction and retry; reject corrupt/oversize payloads; check settings and saves survive updates.
5. Verify Back overlay, scaling, resolution, FPS and driver fallback on physical hardware.
6. Uninstall game and verify its app-specific data removed.
7. Upgrade PORT and the same exported game without uninstalling; verify signer and version checks.
 
No APK, runtime integration or device tests have been completed at the time of this document.
