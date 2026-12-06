# Little Nightmares — image correctness A/B baseline

Title ID: 01002FC00412C000. Analysis version 1.0.3. All 12338 shader records passed the available structural checks; the audit does not certify shader semantics. The conflict TSV contains a comment and a column header, no actual conflict rows. Runtime shows six color attachments with depth/stencil, synchronous pipeline builds and active descriptor/pass reuse. No evidence proves that reuse causes the reported artifacts.

New standalone packages for this title default to existing graphics mode 2 (no descriptor/pass state reuse). All other titles retain their ordinary default. This is a conservative A/B experiment, not a confirmed visual fix. Mode 0 remains available in the in-game image diagnostics menu. Test with frame generation disabled, identical driver and scene, and compare the two modes. Preserve the shader translation, audio, FPS and game resources. A lower FPS in mode 2 is possible.

Acceptance: identical scenes with correct shadows, materials, geometry and postprocessing; no missing draws or corrupted textures. Collect screenshots and runtime logs in both modes. If both modes exhibit the artifacts, investigate exact shader/binding/attachment behavior rather than disabling more optimizations globally.
