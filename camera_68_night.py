# SPDX-License-Identifier: Apache-2.0
"""Restore stock session-style negotiation for the real Flourite Night graph.

The Night CamX trace exposes RAW10 in the internal pipeline while the wrapper
still describes RAW12. Explicit donor stylizationType=0 is suspect for the
same stock dual-style policy as Photo. This is a scoped test, not a forced
stream format or proof that Night capture has been repaired on the phone.
"""
from camera_68 import methods, replace_once


def port_stock_night_session_style(stage):
    path = stage / 'smali/y3/a.smali'
    text = path.read_text()
    body = methods(text)['r(Lk6/l;)V']
    night = (stage / 'smali/b4/c.smali').read_text()
    if ('.class public final Lb4/c;' not in night
            or '.super Ly3/a;' not in night
            or '    .locals 7\n' not in body
            or body.count('Lia/y0;->M:Lia/D0;') != 1
            or 'Flourite: keep stock main Photo sensor style' not in body
            or ':flourite_night_original_style' in body):
        raise ValueError('Re-audit Night device/session-style ABI')
    anchor = '    if-nez v1, :cond_0\n\n    iget-object v1, v0, LPe/b;->e:'
    guard = '''    if-nez v1, :cond_0

    instance-of v1, p0, Lb4/c;

    if-eqz v1, :flourite_night_original_style

    invoke-static {}, Lcom/mi/device/FlouriteLeicaCompat;->enabled()Z

    move-result v1

    if-eqz v1, :flourite_night_original_style

    invoke-interface {p0}, Ly3/s;->getModuleId()I

    move-result v1

    const/16 v4, 0xad

    if-ne v1, v4, :flourite_night_original_style

    invoke-interface {p1}, Lk6/l;->c()Ll9/g;

    move-result-object v1

    invoke-virtual {v1}, Ll9/g;->G()I

    move-result v1

    const v4, 0x800a

    if-ne v1, v4, :flourite_night_original_style

    invoke-interface {p1}, Lk6/l;->S()Ll9/a;

    move-result-object v1

    invoke-virtual {v1}, Ll9/a;->D()I

    move-result v1

    if-nez v1, :flourite_night_original_style

    const-string v1, "r13: Flourite Night main stock session style; keep opmode0x800a"

    new-array v4, v2, [Ljava/lang/Object;

    invoke-static {v3, v1, v4}, Lcom/android/camera/log/Log;->d(Ljava/lang/String;Ljava/lang/String;[Ljava/lang/Object;)V

    goto/16 :cond_0

    :flourite_night_original_style
    iget-object v1, v0, LPe/b;->e:'''
    patched = replace_once(body, anchor, guard)
    path.write_text(replace_once(text, body, patched))
    return {
        'enabled': True,
        'scope': 'Flourite local Leica edition, Night device b4/c, module173, camera0, opmode0x800a only',
        'action': 'Omit donor stylizationType session key; retain stock default negotiation',
        'validation': 'Night capture requires on-device verification',
        'night_operation_mode_or_capture_algorithm_changed': False,
        'raw_formats_or_native_libraries_changed': False,
        'changed_code_files': ['smali/y3/a.smali'],
        'phone_tested': False,
    }
