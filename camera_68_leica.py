# SPDX-License-Identifier: Apache-2.0
"""Opt-in, AI-free Essential local-LUT and Fastshot compatibility edition.

No native Legendary capabilities are forged and no HAL is imported. M3/M9/
M10R selectors map to existing local LUTs, not authentic sensor emulation.
"""
import re
from pathlib import Path
from camera_68 import COMMON, NOTE, constant, methods, replace_once

HELPER = 'Lcom/mi/device/FlouriteLeicaCompat;'
LOCAL_STYLES = {
    'M3': ('s0', 'L_DARK_HIGH', 'lut_normal_dark_high', 0x36),
    'M9': ('e4', 'LC_CHR', 'lut_l_chr', 0xf8),
    'M10R': ('q0', 'L_NATURAL', 'lut_normal_natural', 0x34),
}


def validate_consumers(stage):
    """Bind flags and LUT IDs to named consumers of the pinned donor."""
    root = stage / 'smali'
    for file, sig, flag, module in (
        ('com/android/camera/features/mode/legendary/LegendaryEnter.smali', 'support()Z', 'c3()Z', '0x100'),
        ('com/android/camera/features/mode/street/StreetModuleEntry.smali', 'support()Z', 'c2()Z', '0xe1'),
    ):
        api = methods((root / file).read_text())
        if (f'L{COMMON};->{flag}' not in api[sig]
                or f'const/16 p0, {module}' not in api['getModuleId()I']):
            raise ValueError('Re-audit Leica mode entry: ' + file)
    component = methods((root / 'r2/B.smali').read_text())
    if (f'L{COMMON};->b3()Z' not in component['Q(Ljava/lang/Object;)V']
            or any(f'"{style}"' not in component['Q(Ljava/lang/Object;)V'] for style in LOCAL_STYLES)):
        raise ValueError('Re-audit Essential model selector')
    lut_saver = stage / 'smali_classes8/com/xiaomi/camera/mivi/filter/MIVILutSaver.smali'
    if 'saveLutByFilterId(I)V' not in methods(lut_saver.read_text()):
        raise ValueError('Missing existing saved-image LUT exporter')
    enum = (root / 'o3/d.smali').read_text()
    for field, name, resource, ordinal in LOCAL_STYLES.values():
        start = enum.index(f'    const-string v6, "{name}"')
        prefix = enum[max(0, start - 220):start]
        suffix = enum[start:start + 420]
        if (f'"{resource}"' not in prefix
                or f'const/16 v7, 0x{ordinal:x}' not in suffix
                or f'Lo3/d;->{field}:Lo3/d;' not in suffix):
            raise ValueError('Re-audit local LUT enum/resource: ' + name)


def enable_leica_modes(stage):
    validate_consumers(stage)
    edits = {}
    profile = stage / 'smali_classes3/com/mi/device/Flourite_pro.smali'
    text = profile.read_text()
    api = methods(text)
    parent = methods((stage / f'smali_classes3/{NOTE}.smali').read_text())
    common = methods((stage / f'smali_classes3/{COMMON}.smali').read_text())
    for flag in ('c2()Z', 'b3()Z', 'o2()Z'):
        if (flag in api or flag not in common
                or '.method public final ' in parent.get(flag, '')):
            raise ValueError('Re-audit Leica profile flag: ' + flag)
    if api['c3()Z'] != constant('c3()Z', 0):
        raise ValueError('Expected non-AI r7 Essential-disabled profile')
    order = api['G()[I']
    if re.findall(r'(?m)^        (0x[0-9a-f]+)$', order) != [
            '0xaf', '0xa2', '0xa3', '0xab', '0xa7', '0xad', '0xfe']:
        raise ValueError('Expected non-AI r7 mode order')
    new_order = replace_once(order, 'const/4 p0, 0x7', 'const/16 p0, 0x9')
    new_order = replace_once(new_order, '        0xfe\n', '        0x100\n        0xe1\n        0xfe\n')
    text = replace_once(text, order, new_order)
    text = replace_once(text, api['c3()Z'], constant('c3()Z', 1))
    # Local UI/model flags only; explicitly keep the unwanted cloud AI off.
    text += '\n\n' + '\n\n'.join(constant(sig, val) for sig, val in (
        ('c2()Z', 1), ('b3()Z', 1), ('o2()Z', 0))) + '\n'
    edits[profile] = text

    # The donor selects the bokeh logical camera for Essential even when its
    # Legendary capabilities are absent. Normal opmode0x9005 cannot configure
    # that role on Flourite (r10 log: camera3, role60, provider SIGABRT).
    # Reuse the existing non-bokeh lens resolver with Essential's own zoom
    # preferences. Keep the shared initialization, immunity, cache and monitor
    # handling, and every other mode/profile's routing, byte-identical.
    routing = stage / 'smali/B2/c.smali'
    text = routing.read_text()
    api = methods(text)
    resolver = api['g(II)I']
    if any(consumer not in resolver for consumer in (
            'Lcom/android/camera/data/data/g;->O(I)F',
            'Lv6/e;->j()I', 'LB2/c;->e(I)I')):
        raise ValueError('Re-audit existing non-bokeh lens resolver')
    body = api['c(IIZ)I']
    anchor = '    :cond_48\n'
    essential = body.split(anchor, 1)[1].split('    :cond_4a\n', 1)[0]
    if ('    const/16 v13, 0x100\n\n    if-eq v1, v13, :cond_48' not in body
            or 'Ll9/h;->m2(Ll9/g;)Z' not in essential
            or 'Lv6/e;->x()I' not in essential
            or '    :goto_10\n    invoke-static {v0, v6, v1}, LB2/c;->a(III)I' not in body):
        raise ValueError('Re-audit Essential bokeh camera routing')
    prefix = f'''    invoke-static {{}}, {HELPER}->enabled()Z

    move-result v2

    if-eqz v2, :flourite_original_legend_camera

    invoke-static/range {{p0 .. p1}}, LB2/c;->g(II)I

    move-result v6

    const-string v2, "FlouriteLeica"

    const-string v3, "r11: Essential local Photo lens routing; no bokeh logical camera"

    invoke-static {{v2, v3}}, Lcom/android/camera/log/LogK;->i(Ljava/lang/String;Ljava/lang/String;)V

    goto/16 :goto_10

    :flourite_original_legend_camera
'''
    routed = replace_once(body, anchor, anchor + prefix)
    # Street's donor branch unconditionally requests auxiliary role65, which
    # does not exist on Flourite; resolve Street through the real lens topology.
    # Insert before the shared packed-switch label: other modes that target
    # pswitch_9 must still enter the untouched original auxiliary-camera code.
    anchor = '    :cond_36\n    :pswitch_9\n'
    original_aux = '''    :pswitch_9
    invoke-static {}, Lv6/e;->R()Lv6/e;

    move-result-object v2

    invoke-virtual {v2}, Lv6/e;->m()I

    move-result v6

    goto/16 :goto_10'''
    if ('    const/16 v12, 0xe1\n\n    if-eq v1, v12, :cond_36' not in body
            or original_aux not in body):
        raise ValueError('Re-audit Fastshot auxiliary-camera routing')
    prefix = f'''    :cond_36
    invoke-static {{}}, {HELPER}->enabled()Z

    move-result v2

    if-eqz v2, :flourite_original_street_camera

    invoke-static/range {{p0 .. p1}}, LB2/c;->g(II)I

    move-result v6

    const-string v2, "FlouriteLeica"

    const-string v3, "r12: Fastshot local Photo lens routing; no missing auxiliary role65"

    invoke-static {{v2, v3}}, Lcom/android/camera/log/LogK;->i(Ljava/lang/String;Ljava/lang/String;)V

    goto/16 :goto_10

    :flourite_original_street_camera
    :pswitch_9
'''
    routed = replace_once(routed, anchor, prefix)
    edits[routing] = replace_once(text, body, routed)

    device = stage / 'smali/T3/c.smali'
    text = device.read_text()
    api = methods(text)
    body = api['B()I']
    if 'Lcom/android/camera/data/data/D;->a0()Z' not in body:
        raise ValueError('Re-audit Essential session type')
    prefix = f'''
    invoke-static {{}}, {HELPER}->enabled()Z

    move-result p0

    if-eqz p0, :flourite_original_legend_type

    const/4 p0, 0x0

    return p0

    :flourite_original_legend_type
'''
    text = replace_once(text, body, replace_once(body, '    .locals 0\n', '    .locals 0\n' + prefix))
    body = api['E(Ly3/h;)I']
    if 'const p0, 0x9000' not in body or 'Ly3/a;->A(Ly3/h;)I' not in body:
        raise ValueError('Re-audit Essential normal versus bokeh operation mode')
    prefix = f'''
    invoke-static {{}}, {HELPER}->enabled()Z

    move-result v0

    if-eqz v0, :flourite_original_legend_opmode

    invoke-virtual {{p0, p1}}, Ly3/a;->A(Ly3/h;)I

    move-result p0

    return p0

    :flourite_original_legend_opmode
'''
    text = replace_once(text, body, replace_once(body, '    .locals 1\n', '    .locals 1\n' + prefix))
    body = api['d(Lk6/l;)V']
    anchor = '    invoke-virtual {p0, p1}, Ly3/f;->x(Lk6/l;)V\n'
    if (body.count('Lia/y0;->f0:Lia/D0;') != 1
            or 'Ly3/f;->d(Lk6/l;)V' not in body
            or 'Ly3/f;->y(Lk6/l;)V' not in body):
        raise ValueError('Re-audit Essential base setup and legendMode writer')
    prefix = f'''
    invoke-static {{}}, {HELPER}->enabled()Z

    move-result v0

    if-eqz v0, :flourite_original_legend_params

    return-void

    :flourite_original_legend_params
'''
    text = replace_once(text, body, replace_once(body, anchor, anchor + prefix))
    if 'p(Lk6/l;)V' in api:
        raise ValueError('Re-audit existing Essential session module writer')
    # Keep the UI/entry mode256, but identify the local visual fallback as
    # ordinary Photo to the stock processing service, not a flagship graph.
    text += f'''
.method public p(Lk6/l;)V
    .locals 3

    invoke-static {{}}, {HELPER}->enabled()Z

    move-result v0

    if-eqz v0, :original_legend_session_module

    invoke-interface {{p1}}, Lk6/l;->K0()Ll9/l0;

    move-result-object v0

    iget-object v0, v0, Ll9/l0;->b:Ll9/D1;

    const/16 v1, 0xa3

    invoke-static {{v1}}, Ljava/lang/Integer;->valueOf(I)Ljava/lang/Integer;

    move-result-object v1

    sget-object v2, Lia/y0;->Y:Lia/D0;

    invoke-virtual {{v0, v2, v1}}, Ll9/D1;->a(Lia/D0;Ljava/lang/Object;)V

    return-void

    :original_legend_session_module
    invoke-super {{p0, p1}}, Ly3/f;->p(Lk6/l;)V

    return-void
.end method
'''
    edits[device] = text

    street = stage / 'smali/com/android/camera/features/mode/street/c.smali'
    text = street.read_text()
    body = methods(text)['p(Lk6/l;)V']
    if 'Lia/y0;->Y:Lia/D0;' not in body:
        raise ValueError('Re-audit Fastshot native session module writer')
    replacement = f'''    invoke-static {{}}, {HELPER}->enabled()Z

    move-result v0

    if-eqz v0, :original_street_session_module

    const/16 v0, 0xa3

    goto :street_session_module_ready

    :original_street_session_module
    const/16 v0, 0xe1

    :street_session_module_ready'''
    edits[street] = replace_once(text, body, replace_once(body, '    const/16 v0, 0xe1', replacement))

    module = stage / 'smali/com/android/camera/module/Camera2Module.smali'
    text = module.read_text()
    body = methods(text)['updateFilter(II)V']
    if ('Lcom/xiaomi/camera/effect/EffectController;->e0(II)V' not in body
            or 'Lk6/h;->c(I)V' not in body):
        raise ValueError('Re-audit preview and saved capture filter-state consumers')
    prefix = f'''
    iget v0, p0, Lcom/android/camera/module/v;->mModuleIndex:I

    const/16 v1, 0x100

    if-ne v0, v1, :flourite_original_filter

    invoke-static {{}}, {HELPER}->essentialFilter()I

    move-result v0

    if-ltz v0, :flourite_original_filter

    move p1, v0

    const/16 p2, 0x64

    :flourite_original_filter
'''
    edits[module] = replace_once(text, body, replace_once(body, '    .locals 3\n', '    .locals 3\n' + prefix))

    helper = stage / 'smali_classes3/com/mi/device/FlouriteLeicaCompat.smali'
    if helper.exists():
        raise ValueError('Local Leica compatibility already present')
    template = Path(__file__).resolve().parent / 'compat/FlouriteLeicaCompat.smali'
    source = template.read_text()
    if source.count('LCOMMON_PROFILE;') != 1:
        raise ValueError('Invalid local Leica helper template')
    edits[helper] = source.replace('LCOMMON_PROFILE;', f'L{COMMON};')
    # All source/consumer checks precede edits. Native capability checks and
    # the r7 main-session negotiation fix remain byte-identical.
    for path, text in edits.items():
        path.write_text(text)
    return {
        'enabled': True,
        'modes': {'Essential': 256, 'Fastshot': 225},
        'profile_flags_added': ['c2()Z', 'b3()Z', 'o2()Z'],
        'cloud_ai_enabled': False,
        'essential_processing': 'Local visual LUT compatibility; not genuine model/sensor emulation',
        'local_styles': {name: {'enum': data[1], 'resource': data[2],
                               'filter_id': (10 << 16) | data[3]}
                         for name, data in LOCAL_STYLES.items()},
        'native_legendMode_and_dual_bokeh': 'Not requested for Flourite Essential; original other-device code retained',
        'native_session_module': 'Photo163 for Flourite Essential/Fastshot; UI IDs256/225 unchanged',
        'essential_camera_routing': 'Existing non-bokeh lens resolver g(II)I, only Flourite Essential; main/ultrawide IDs not hardcoded',
        'fastshot_camera_routing': 'Existing non-bokeh lens resolver g(II)I, only Flourite Street225; no missing auxiliary role65; shared switch users unchanged',
        'native_libraries_hal_and_capabilities': 'unchanged',
        'main_photo_session_fix': 'unchanged r7',
        'phone_tested': False,
    }
