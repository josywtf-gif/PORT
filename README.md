# PORT

Android ARM64 workbench for local game compilation and standalone APK export.

## Features
- Import NSP, NSZ, XCI and XCZ files, updates and DLC.
- Select and combine RomFS mods, including Atmosphère layouts.
- Build a self-contained APK with embedded game data and first-start extraction into the game's own storage. No separate cache, PORT installation or ADB required on the recipient device.
- In-game menu: stretch or fit picture, super resolution, frame rate settings, handheld/docked mode and Vulkan driver selection, including ZIP import.
- Settings → Updates: check official [PORT releases](https://github.com/josywtf-gif/PORT/releases), download the APK in the app, verify its package, version and signing certificate, then confirm installation in Android.

## Current limitations
Experimental compilation and game compatibility; not every game can run. Internal resolution and FPS support depend on the title. Single APK export is limited to 1800 MiB. Android 9+ compiler, ARM64; exported games require Android 10+. The public compiler test signing key is not a production security boundary. Only import game content and keys you are authorized to use.

## Source and licenses
PORT is distributed under the applicable GPL-3.0-or-later terms of its incorporated code. Original copyright and license notices are retained. The corresponding source is provided through the pinned source revision in `upstream.lock`, the build preparation script and PORT's patches and overlays. See [source provenance and technical design](docs/UPSTREAM_AND_APK.md).
