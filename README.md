# PORT

Experimental ARM64 game-porting workbench for Android. It materializes the pinned GPL-3.0 nx2Arm upstream, applies PORT's source changes, and builds on GitHub Actions. Upstream code and third-party notices remain credited.

## Development features
- Local game porting with the upstream runtime and profiles; import NSP/NSZ/XCI/XCZ, updates and DLC from a game folder.
- ZIP and folder RomFS mods, including title-specific Atmosphère layouts. Executable patches/cheats are not supported. Multiple selected resource mods are merged in selection order (last enabled wins) and included in each exported game.
- Independent PORT identity, green icon, public fixed debug signing, GitHub release updater with progress and Android installer confirmation.
- Experimental self-contained APK exporter with streaming signing, embedded game data and combined active RomFS overlay, first-start extraction into the game's own external files directory. No separate cache or ADB required for this export path.
- Native Back menu: aspect fill/fit, super resolution, FPS steps, handheld/docked mode and bundled/system driver choice on restart. Arbitrary internal render resolutions and FPS unlocking depend on game profiles; not universal.
- Single APK ceiling currently 1800 MiB (uncompressed payload and final APK), deliberately conservative. Larger games are rejected; no fake external-data APK.
 
## Build
GitHub Actions runs scripts/build_android.sh. Android 9+ main app, ARM64; exported game min API 29. Only the user's authorized game files and console keys may be imported; none are included in this repository or release.

The public debug key is intentionally not secret and is unsafe for production. Game APKs use a separate locally generated signing key.

Status: initial experimental implementation; CI and physical-device verification are required. No claim that all Switch games work. [Design](docs/UPSTREAM_AND_APK.md) · [Import details](docs/IMPORTS.md).

Upstream: https://github.com/zFitness/nx2arm (pinned in upstream.lock, GPL-3.0); nx2android and nxnative are original upstream projects. See upstream licenses and source notices.
