# PORT shader pipeline integrity

The NVN translator must use the hash of the actual split record, not a profile's old ordinal. PORT scans the split package one record at a time, verifies boundaries and control magic, recovers moved keys, includes unlisted records and rejects missing declared keys. The hash rule follows shader_split.py. Both build paths invalidate old bundle caches after this change.

The phone pack now includes the translation inventory. Standalone Vulkan APK export compares every bundle key and stage against it and refuses known failed translations or missing reports; old packs need recompilation. This is not a guarantee of runtime coverage: a shader generated only after entering a scene cannot be inferred from a static package. Existing automatic GLSLC boot capture and optional build-side capture import remain; the player-facing shader export action is removed. OpenGL ES is unchanged.

References examined: shirai91/nx2android docs/SHADER_BUNDLE_VALIDATION.md (DMSV validation); igawa6/peanuts-native android/SHADERS.md (offline SPIR-V, content-key lookup, semantic validation and resumable compilation). Their different formats and ABI must not be mixed into PORT's current renderer. Further work: improve static readers for game-specific resources and controlled build-side runtime capture; full semantic SPIR-V validation and real-device coverage testing.
