# SPDX-License-Identifier: Apache-2.0
"""CN-only physical Photo routing; no SAT, native or processing changes."""
from pathlib import Path

from camera_68 import COMMON, methods, replace_once

HELPER = 'com/mi/device/FlouriteCnTelephoto'
ROUTER = 'smali/B2/c.smali'
ZOOM = 'smali_classes3/i9/g.smali'


def port_cn_telephoto(stage):
    router = stage / ROUTER
    zoom = stage / ZOOM
    router_text, zoom_text = router.read_text(), zoom.read_text()
    router_methods = methods(router_text)
    route = router_methods['g(II)I']
    photo = router_methods['c(IIZ)I']
    zoom_methods = methods(zoom_text)
    bounds = zoom_methods['Z0()Ljava/util/List;']
    # Pin the physical-to-device conversion that already handles telephoto.
    # It divides the global ratio by Kr/i.h() exactly once in W3(), with the
    # existing sensor maximum clamp. Do not patch sh(), P3(), W3() or R7().
    conversion = zoom_methods['P3(F)F']
    normalization = zoom_methods['W3(FLk6/l;F)F']
    lens_switch = zoom_methods['G7(FFLcom/android/camera/module/X;)Z']
    if (HELPER in router_text or HELPER in zoom_text
            or '    .locals 2\n' not in route
            or route.count('Lcom/android/camera/data/data/g;->M0(I)Z') != 1
            or route.count('LB2/c;->e(I)I') != 1
            or '    .locals 21\n' not in photo
            or '    .packed-switch 0xa1\n        :pswitch_8\n        :pswitch_7\n        :pswitch_6\n' not in photo
            or photo.count('\n    :pswitch_6\n') != 1
            or photo.count('    :cond_17\n') != 1
            or '    invoke-static {v0, v6, v1}, LB2/c;->a(III)I' not in photo
            or photo.index('    :cond_17\n') < photo.index('    :pswitch_6\n')
            or bounds.count('LKr/i;->e()Ljava/util/List;') != 1
            or '    .locals 6\n' not in bounds
            or 'Lv6/e;->q()I' not in conversion
            or 'LKr/i;->h()F' not in conversion
            or 'Li9/g;->W3(FLk6/l;F)F' not in conversion
            or 'div-float/2addr p1, p3' not in normalization
            or 'LEu/w4;->f(FFF)F' not in normalization
            or 'Li9/g;->Z0()Ljava/util/List;' not in lens_switch
            or 'switchCameraLens(): w->t' not in lens_switch
            or 'switchCameraLens(): t->w' not in lens_switch):
        raise ValueError('Re-audit CN physical Photo routing and zoom ABI')
    route_anchor = '    invoke-static {p1}, Lcom/android/camera/data/data/g;->M0(I)Z'
    route_guard = f'''    invoke-static {{p0, p1}}, L{HELPER};->route(II)I

    move-result v0

    if-ltz v0, :flourite_cn_original_route

    return v0

    :flourite_cn_original_route
{route_anchor}'''
    # r16 only patched g(), which is not used by the normal Photo branch
    # observed in telephoto_live (2): 44 w->t transitions all reopened ID0.
    # Hook the actual Photo branch after its existing macro/special-lens
    # priority. Keep the shared validator, cache update and monitor release.
    photo_anchor = '    :cond_17\n    const/16 v2, 0xe7'
    photo_guard = f'''    :cond_17
    invoke-static {{v0, v1}}, L{HELPER};->route(II)I

    move-result v2

    if-ltz v2, :flourite_cn_original_photo_route

    move v6, v2

    goto/16 :goto_10

    :flourite_cn_original_photo_route
    const/16 v2, 0xe7'''
    bounds_anchor = '    invoke-static {}, LKr/i;->e()Ljava/util/List;'
    bounds_guard = f'''    iget-object v0, p0, Li9/g;->b:Ljava/lang/ref/WeakReference;

    invoke-virtual {{v0}}, Ljava/lang/ref/Reference;->get()Ljava/lang/Object;

    move-result-object v0

    check-cast v0, Lcom/android/camera/module/X;

    invoke-static {{v0}}, L{HELPER};->bounds(Lcom/android/camera/module/X;)Ljava/util/List;

    move-result-object v0

    if-eqz v0, :flourite_cn_original_bounds

    return-object v0

    :flourite_cn_original_bounds
{bounds_anchor}'''
    patched_route = replace_once(route, route_anchor, route_guard)
    patched_photo = replace_once(photo, photo_anchor, photo_guard)
    patched_bounds = replace_once(bounds, bounds_anchor, bounds_guard)
    helper_path = stage / f'smali_classes3/{HELPER}.smali'
    if helper_path.exists():
        raise ValueError('Refusing to overwrite CN telephoto helper')
    helper_text = (Path(__file__).parent / 'compat/FlouriteCnTelephoto.smali').read_text()
    helper_text = helper_text.replace('COMMON_PROFILE', COMMON)
    if 'COMMON_PROFILE' in helper_text:
        raise ValueError('Unresolved profile ABI')
    helper_path.parent.mkdir(parents=True, exist_ok=True)
    helper_path.write_text(helper_text)
    router.write_text(replace_once(replace_once(router_text, route, patched_route),
                                   photo, patched_photo))
    zoom.write_text(replace_once(zoom_text, bounds, patched_bounds))
    return {
        'enabled': True,
        'scope': 'Flourite profile family, ro.boot.hwc=CN, rear Photo module163 only',
        'action': 'Use discovered tele ID and optical ratio for non-SAT routing and lens-switch bounds',
        'route_entry_points': ['g(II)I non-aux fallback',
                               'c(IIZ)I normal Photo branch after existing macro priority'],
        'shared_validator_cache_and_monitor': 'Original common path retained; no early return in c(IIZ)I',
        'missing_sensor_or_ratio': 'Fall through to unmodified original routing',
        'global_front_and_other_modes': 'Unmodified original routing',
        'zoom_normalization': 'Existing P3/W3/sh and sensor maximum clamp retained byte-for-byte',
        'native_libraries_processing_session_keys_changed': False,
        'changed_code_files': [ROUTER, ZOOM, f'smali_classes3/{HELPER}.smali'],
        'phone_tested': False,
    }
