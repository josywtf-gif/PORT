# PORT shader pipeline integrity

The NVN translator must use the hash of the actual split record, not a profile's old ordinal. PORT scans the split package one record at a time, verifies boundaries and control magic, recovers moved keys, includes unlisted records and rejects missing declared keys. The hash rule follows shader_split.py. Both build paths invalidate old bundle caches after this change.

The phone pack now includes the translation inventory. Standalone Vulkan APK export compares every bundle key and stage against it and refuses known failed translations or missing reports; old packs need recompilation. This is not a guarantee of runtime coverage: a shader generated only after entering a scene cannot be inferred from a static package. Existing automatic GLSLC boot capture and optional build-side capture import remain; the player-facing shader export action is removed. OpenGL ES is unchanged.

References examined: shirai91/nx2android docs/SHADER_BUNDLE_VALIDATION.md (DMSV validation); igawa6/peanuts-native android/SHADERS.md (offline SPIR-V, content-key lookup, semantic validation and resumable compilation). Their different formats and ABI must not be mixed into PORT's current renderer. Further work: improve static readers for game-specific resources and controlled build-side runtime capture; full semantic SPIR-V validation and real-device coverage testing.

## Automatic build-time startup discovery

For untested or derived NVN profiles on Android, PORT builds the existing null-renderer host and starts the rewritten game for up to 35 seconds in an isolated temporary directory (no player saves, no window). The native SetShaders callback writes bounded DMSC records while their guest code is still available. PORT hashes the captured contents and adds only additional keys before offline Vulkan translation. At most 8192 files / 256 MiB are captured in a run. A headless crash or failure is reported and static compilation continues. This is a startup sample, not a proof of whole-game coverage: the null renderer cannot reproduce actual GPU-dependent gameplay and cannot discover arbitrary later stages. It does not change installed game rendering.

## Offline compiler upgrades

Additional NSO modules and bounded nested ZIP/gzip containers are scanned. The raw translator results are cached by complete job options, code digest and translator/toolchain identity, including integer-input and geometry retries; final lowering/reflection and semantic validation still execute. Each final module is checked with spirv-val for Vulkan 1.1. PORT ships the ARM64 Debian validator. Known invalid modules prevent standalone export. No new runtime compiler or game menus.

Selected Vulkan RomFS overlays now go through the split and offline translation before export. The original workspace and pack must match; a temporary union of base and mod records is translated and checked against the base inventory, then only the APK's shader payload is replaced. Known decoder-dependent mod archives are refused rather than silently exported. The extended static readers are enabled for derived/generated profiles and mod scans; registered profiles keep their tested extraction tables. This is not support for arbitrary engine formats, shader-generating mods or ExeFS patch compilation.

## Shader quality and checkpoints

Additional NSO modules are inspected alongside main using the existing shader readers. ARM64 spirv-val is included in the phone toolchain; every final module is checked against Vulkan 1.1 after the existing parity and remap passes, and a failed validator stops standalone export. Checkpoints store only structurally valid raw translator SPIR-V and reflection, keyed by translator contents, code contents and full job arguments (including retry variants). Translation proceeds in bounded 32-shader batches and resumes successful batches; the final passes, semantic validation and packing run again. Checkpoints are not a guarantee of correct driver behavior.

The selected RomFS mod overlay is scanned before standalone export with the same resource readers. Every detected shader key and stage must exist in the compiled base bundle; new shader keys block export. Automatic compilation of newly introduced mod shaders is not implemented yet; archive formats requiring an external decoder may also be rejected. This audit does not claim complete coverage of opaque resources or shaders generated during gameplay.
