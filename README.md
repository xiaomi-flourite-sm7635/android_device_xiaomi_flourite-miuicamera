# Xiaomi Camera for flourite

LineageOS24 integration for MiCamera **6.8.002230.0**, with the local Leica
port and native components from **OS3.0.308.0.WPRMIXM**.

Place this repository at `device/xiaomi/flourite-miuicamera` and the matching
vendor repository at `vendor/xiaomi/flourite-miuicamera`. The main device tree
includes this companion when present. MiuiCamera replaces Aperture.

The default r18 payload retains the Flourite r14 capture fixes, Essential local
LUTs and Fastshot, and includes r17's CN-only telephoto selection plus the
restored adaptive custom lens icon. Cloud AI Capture Assist remains disabled.
CN focus at2.5x/3x remains under investigation; this is not an AF fix.
See [LEICA.md](LEICA.md) for pinned APK inputs, reproduction and limitations.

## ROM build

Build the product normally. Unset/true
`FLOURITE_MIUI_CAMERA_EXPERIMENTAL_LEICA` selects the6.8 payload; explicit
false selects the retained6.7 rollback payload. The retired
`FLOURITE_MIUI_CAMERA_EXPERIMENTAL_AI=true` setting is rejected.

The APK is platform-signed during the ROM build. The 6.8 custom lens artwork
is embedded directly: the donor icon resource does not allow runtime overlays.
The 6.7 fallback alone retains `MiuiCameraOverlayFlourite`. Artwork attribution
is in the overlay's `NOTICE`; the source PNGs are reused without pixel edits.
The6.8 adaptive wrapper matches the6.7 white background/foreground structure,
avoiding the undersized legacy rendering of the padded foreground alone.

## Native extraction and6.7 rollback

Run `extract-files.py` against the Global308 stock dump to refresh the
companion native files. Set `FLOURITE_MIUI_CAMERA_APK` to the original pinned
6.7 APK: the extractor applies `patches-6.7`, adds the processing service and
retains this result as the fallback payload. The6.8 payload is prepared with
the separate builder described in [LEICA.md](LEICA.md).

The6.7 reference comes from the Rodin camera vendor at commit
`d92111308ba4bf74ad6cf332372add6399b8800b`; use its APK only, never Rodin native
libraries. The older `patches` directory targets6.4, not current extraction.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tools -p 'test_*.py'
```
