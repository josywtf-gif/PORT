# Legacy SDK startup hardening

Evidence: PORT 0.1.108, Little Nightmares, SDK 3.5.1. Both isolated launches reach presentation and then fault at sdk+0x2ae738, address zero, with subsdk0 frames. The sparse retry suppresses the non-contiguous mapping rejection but does not fix that fault. The legacy audio command header and 0x130-byte sink are distinct layouts that can legitimately coexist. Neither the crash's faulting instruction nor the exact constructor binding is known from the original log.

Changes: validate command-list bounds and sink shape before reading it; prevent partially publishing a rejected contiguous alias batch; retain strict startup failure even after a present when mappings are rejected; log checked PC instruction words and actual movie constructor/driver hook hits during discovery. Existing SDK selection, sparse page-table implementation, shader receipts and export gate remain in place. No fake-success path, blanket old-SDK override or per-title binary patch.

Limitations: no claim of full GPU sparse mapping, playback compatibility, audio latency improvement or a fixed SDK null dereference. The next device probe must establish the actual instruction and constructor evidence. CI checks the materialized source and builds PORT; a real game launch is a separate device test.
