# Implementation status
Source patches and overlay files are applied to a pinned upstream, not an independent clean-room engine. Native rendering and per-game compatibility are inherited. Full APK export is bounded to 1800 MiB; it stores the combined selected RomFS overlays; executable patches remain unsupported. Built-in menu uses handheld/docked resolution modes, not a universal numeric internal render-size slider. Driver selection is system or the one driver bundled at export; restart required.
 
GitHub Actions runs synthetic cache and APK signing/alignment checks and upstream JVM mod tests. Device tests are still required (import/build/play/export/install/relaunch/update/uninstall). Publishing a CI test build does not prove runtime compatibility.
