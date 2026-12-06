# Runtime follow-up: Little Nightmares

Baseline: 12338 shader entries verified, compute warm-up 250, no graphics recipes at first start; frame p50 16.75 ms, p95 33.56 ms, max 1733.96 ms; GPU p50 11.51 ms. Repeated long frames have zero new pipelines and texture uploads, so shader compilation is not the only cause. FG target 0 does not prove a broken switch without the selected mode. One shader conflict row is reported but its contents were not provided. Audio underrun absence is not AV-sync evidence.

This change preserves the existing recipe database during compaction, reports writer failures and queue saturation, avoids marking a dropped record as saved, and exports bounded snapshots of graphics and compute recipes. Unknown states still compile on demand for correct rendering. Driver cache remains device-specific. A snapshot can be partial; never treat it as a complete recipe inventory.

Remaining device acceptance: cold/warm runs on identical scenes; check recipe counts and warm-up duration, frame p95, real/generated output at x2/x3/60, video/audio timestamps and memory peak; inspect the actual conflict row before choosing a mapping. Do not remove GPU synchronization or override audio clocks without measured evidence. Standalone APK installation and gameplay require device validation.
