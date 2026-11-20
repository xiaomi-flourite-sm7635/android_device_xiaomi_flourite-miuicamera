# Local Leica camera

The default ROM camera is MiCamera6.8.002230.0 with the Flourite r14 changes.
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
The coherent native baseline is Global OS3.0.308.0.WPRMIXM with the pinned
CN318 additions selected by the main device extractor.

## Reproduce the APK

Inputs are unmodified, hash-pinned APKs:

- Donor6.8.002230.0, Xiaomi18 Pro OS4.0.29.0.XFRCNXM:
  `155d9012a46c980510802fcba88924a5772af228e8e6553633efde54fee49778`.
- Reference6.7.000070.0:
  `259c761925d1be2ce6d5cbbc3986042dbaaf3c5476c88cbc358aab85f70c20e1`.

```sh
python3 tools/build_camera_68.py --enable-leica-modes \
    --donor /path/to/original-6.8.apk --reference /path/to/original-6.7.apk \
    --android-root /path/to/lineage --work /path/to/new-empty-work-directory
```

The builder checks named JNI/AIDL interfaces and code scope and adds the bounded
AOSP processing adapter. The only resource changes are three launcher bitmap
paths and their original custom PNG payloads; all resource IDs/configurations,
other assets and bundled libraries are retained. It does not install an APK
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

## Icon and updates

The 6.8 APK embeds the original lens PNGs at `mipmap/fja`, preserving the
resource ID `0x7f110000`. Only three equal-length file paths in the global
resource string pool are replaced; no resource package is recompiled. A
runtime overlay cannot change this donor resource under Android's normal
overlayable checks. Do not lower the overlay target SDK or relax the policy.

MiuiCameraOverlayFlourite is selected only with the 6.7 fallback and targets
its `etk_ic_launcher`/round names. Keep a previous ROM for rollback and account
for any newer `/data/app` camera update masking the system APK. The icon-only
refresh keeps all working r14 DEX, manifest, algorithms and libraries intact.
