# Local Leica camera

The default ROM camera is MiCamera6.8.002230.0, local r18: r14 capture fixes,
r17 CN telephoto routing, and the adaptive-icon correction.
Cloud AI Capture Assist is disabled. The retained6.7 payload can be selected
with `FLOURITE_MIUI_CAMERA_EXPERIMENTAL_LEICA=false` before building.

## Compatibility

The port selects only Flourite profiles and retains the real sensor/zoom
topology, AIDL processing service, JPEG output and camera capability checks.
Photo and Night session-style exceptions are scoped to the main sensor and
their respective operation modes. Fastshot handles missing depth-of-field
calibration without fabricating optics or disabling its AF/MF controls.

Essential uses local built-in LUTs, not flagship sensor emulation:

| Selector | Built-in LUT | Filter ID |
| --- | --- | --- |
| M3 | L_DARK_HIGH | 0xa0036 |
| M9 | LC_CHR | 0xa00f8 |
| M10R | L_NATURAL | 0xa0034 |

No extra physical lens, RAW format, HDR/Dolby mode or frame rate is forced.
Night capture and optional downloadable modes still need device validation.
The coherent native baseline is Global OS4.0.1.0.XPRMIXM with the pinned
OS4.0.1.0.XPRCNXM additions selected by the main device extractor.

## Reproduce the APK

Inputs are unmodified, hash-pinned APKs:

- Donor6.8.002230.0, Xiaomi18 Pro OS4.0.29.0.XFRCNXM:
  `155d9012a46c980510802fcba88924a5772af228e8e6553633efde54fee49778`.
- Reference6.7.000070.0:
  `259c761925d1be2ce6d5cbbc3986042dbaaf3c5476c88cbc358aab85f70c20e1`.

```sh
python3 tools/build_camera_68.py --enable-leica-modes --enable-cn-telephoto \
    --donor /path/to/original-6.8.apk --reference /path/to/original-6.7.apk \
    --android-root /path/to/lineage --work /path/to/new-empty-work-directory
```

The builder checks named JNI/AIDL interfaces and code scope and adds the bounded
AOSP processing adapter. Three launcher bitmap paths use the original custom
PNGs. A new adaptive wrapper at0x7f110001 points to their existing0x7f110000
foreground; all existing resource IDs, values and configurations are retained.
Only the application icon reference changes in the existing manifest.
Other assets and bundled libraries are retained. It does not install an APK
or build/flash a ROM. Assembly alone is not an ART verifier or hardware test.

Stage the unsigned result and matching report in the companion vendor:

```sh
python3 tools/stage_camera_ai.py --edition leica \
    --apk /path/to/candidate.apk --report /path/to/verification.json \
    --vendor /path/to/vendor/xiaomi/flourite-miuicamera
```

The historical staging/selector names are retained for compatibility. Binary
parts are required vendor build inputs; staging provenance stays local.
Platform signing is applied by the ROM build.

## CN telephoto routing and known limitation

The staged r18 includes `--enable-cn-telephoto`, as explicitly requested.
Running the builder does not replace a vendor payload; staging is separate.
The tester reports that lens switching now works, but focus at2.5x/3x has
problems. This remains unresolved pending a current AF log. The r18 icon
refresh preserves all eleven DEX from r17 byte for byte and makes no AF,
processing or HAL changes. Keep the previous ROM for rollback and validate
both capture quality and autofocus before distributing a release.

On Flourite profiles with `ro.boot.hwc=CN`, rear Photo (module163) can select
the discovered telephoto camera at its reported optical zoom boundary. The
same boundary is added to Photo's physical lens-switch list, without changing
the cached global lens inventory. An absent camera, missing capabilities or
invalid optical ratio falls through to the original resolver. Global, front
camera, Portrait, Video, Night and Leica modes retain their original routes.

The r17 candidate covers both the non-aux fallback and the normal Photo
dispatch branch. The r16 phone trace showed that adding a switch boundary
alone repeatedly requested `w->t` while normal Photo still reopened ID0.
The normal-Photo hook follows the existing macro/special-lens priority and
continues through the original validator, cache update and monitor release.

The existing device-zoom conversion and sensor maximum clamp are retained:
global zoom is divided by the active telephoto's optical ratio, not applied
twice. No SAT capability, processing algorithm, session key, RAW format or
native library is enabled or imported by this option. Host assembly/tests do
not establish capture quality or runtime compatibility on the phone.

For validation, record rear Photo at 1x, 2x, the reported tele boundary (2.5x
on the tested CN model), 3x, then back to 1x; also test 0.6x, front and
Portrait. A successful test must show the physical telephoto starting in
Photo and full-resolution JPEGs being saved, not merely a 2.5x UI button.

## Icon and updates

The6.8 APK embeds the original108dp foreground PNGs at `mipmap/fja`, preserving
resource ID `0x7f110000`. Used alone as a legacy icon, their transparent padding
made the lens too small. The r18 wrapper restores the old adaptive white
background and original foreground without editing/rescaling any PNG pixels.
Only the tiny wrapper is compiled by aapt2. Its resource at0x7f110001 is appended
to the pinned table, not by relinking the whole donor package. Existing string
indices, styled spans, resource IDs, values and configurations are preserved;
the new mipmap configuration is anydpi-v26. aapt2 dumps verify the old values.
A
runtime overlay cannot change this donor resource under Android's normal
overlayable checks. Do not lower the overlay target SDK or relax the policy.

MiuiCameraOverlayFlourite is selected only with the 6.7 fallback and targets
its `etk_ic_launcher`/round names. Keep a previous ROM for rollback and account
for any newer `/data/app` camera update masking the system APK. The icon-only
refresh keeps all r17 DEX, algorithms and libraries intact. The binary manifest
diff is limited to the application icon reference. A same-version APK update
under `/data/app` can still mask the ROM's system APK: update that APK too or
remove only its app update through Settings before judging the new system icon.
