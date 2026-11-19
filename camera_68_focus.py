# SPDX-License-Identifier: Apache-2.0
"""Handle absent Street depth-of-field calibration without faking optics.

This is a nullable display estimate, not an AF/MF driver capability. The
existing focus controls/writers remain intact; all four UI readers must
handle the unavailable estimate. Used only by the opt-in Leica edition.
"""
from camera_68 import methods, replace_once

HELPER = 'Lcom/mi/device/FlouriteLeicaCompat;'
CALL = 'Lr2/b0;->k(F)Landroid/util/Range;'
READERS = {'smali/q4/r.smali': ('s()LCv/a;', 'v0'),
           'smali/q4/p.smali': ('n(Lcom/android/camera/ui/a$a$a;)V', 'v1'),
           'smali/q4/v.smali': ('vk(Ljava/lang/String;Z)V', 'p1'),
           'smali_classes3/com/android/camera/ui/DepthFieldView.smali': ('onDraw(Landroid/graphics/Canvas;)V', 'v3')}


def fix_fastshot_focus(stage):
    consumers = {str(p.relative_to(stage))
                 for folder in stage.glob('smali*') for p in folder.rglob('*.smali')
                 if CALL in p.read_text()}
    if consumers != set(READERS):
        raise ValueError('Re-audit all nullable Street depth-of-field consumers')
    edits = {}
    path = stage / 'smali/r2/b0.smali'
    text = path.read_text()
    api = methods(text)
    body = api['k(F)Landroid/util/Range;']
    anchor = '''    :cond_b
    iget-object v0, v0, Lr2/b0;->c:[F

    array-length v1, v0'''
    if ('Lr2/b0;->m()V' not in body or '.locals 7' not in body
            or 'Lia/w0;->f4:Lia/D0;' not in api['m()V']
            or 'com.xiaomi.sensor.info.depthOfField' not in api['m()V']
            or 'flourite_original_dof_estimate' in body):
        raise ValueError('Re-audit Street depth-of-field metadata reader')
    replacement = f'''    :cond_b
    iget-object v0, v0, Lr2/b0;->c:[F

    invoke-static {{}}, {HELPER}->enabled()Z

    move-result v1

    if-eqz v1, :flourite_original_dof_estimate

    if-eqz v0, :flourite_dof_unavailable

    array-length v1, v0

    if-nez v1, :flourite_original_dof_estimate

    :flourite_dof_unavailable
    const/4 p0, 0x0

    return-object p0

    :flourite_original_dof_estimate
    array-length v1, v0'''
    edits[path] = replace_once(text, body, replace_once(body, anchor, replacement))

    # The modern slider already treats a null highlight range as unavailable.
    draw = (stage / 'smali/q4/r$b.smali').read_text()
    if '    iget-object v0, p0, Lq4/r;->n:LCv/a;\n\n    if-eqz v0, :cond_2' not in draw:
        raise ValueError('Re-audit nullable Street slider highlight consumer')

    for relative, (signature, register) in READERS.items():
        path = stage / relative
        text = path.read_text()
        body = methods(text)[signature]
        anchor = f'    invoke-static {{{register}}}, {CALL}\n\n    move-result-object {register}\n'
        if body.count(CALL) != 1:
            raise ValueError('Re-audit Street focus UI reader: ' + relative)
        if relative == 'smali/q4/r.smali':
            # ART does not narrow the verifier's reference type after if-eqz.
            # v0 is a Range, but this method returns Cv/a: write a literal
            # null before returning, rather than returning the typed Range.
            guard = '''
    if-nez v0, :flourite_dof_display_available

    const/4 v0, 0x0

    return-object v0

    :flourite_dof_display_available
'''
        elif relative == 'smali/q4/p.smali':
            if '    :cond_2\n    const/4 p1, 0x0\n\n    iput-object p1, p0, Lq4/p;->i0:Landroid/util/Range;' not in body:
                raise ValueError('Re-audit legacy nullable focus highlight')
            guard = '\n    if-eqz v1, :cond_2\n'
        elif relative == 'smali/q4/v.smali':
            if '    :goto_2\n    invoke-static {}, LR6/D;->a()Ljava/util/Optional;' not in body:
                raise ValueError('Re-audit legacy Street focus completion')
            guard = '''
    if-nez p1, :flourite_dof_display_available

    iget-object p1, p0, Lq4/v;->c:Landroid/widget/LinearLayout;

    const/4 p2, 0x4

    invoke-virtual {p1, p2}, Landroid/view/View;->setVisibility(I)V

    goto/16 :goto_2

    :flourite_dof_display_available
'''
        else:
            if 'move-object/from16 v0, p0' not in body or 'Lcom/android/camera/ui/DepthFieldView;->f:Landroid/util/Range;' not in body:
                raise ValueError('Re-audit nullable depth-of-field diagram')
            guard = '''
    if-nez v3, :flourite_dof_display_available

    iput-object v3, v0, Lcom/android/camera/ui/DepthFieldView;->f:Landroid/util/Range;

    return-void

    :flourite_dof_display_available
'''
        edits[path] = replace_once(text, body, replace_once(body, anchor, anchor + guard))
    # No partial edits if any consumer/ABI check fails.
    for path, text in edits.items():
        path.write_text(text)
    return {'enabled': True,
            'scope': 'Flourite local Leica edition; missing/empty Street DOF calibration only',
            'behavior': 'Return unavailable estimate, hide only DOF annotation/highlight; retain AF/MF controls',
            'fabricated_optics_or_calibration': False,
            'native_focus_writers_changed': False,
            'nullable_ui_consumers_checked': sorted(READERS),
            'changed_code_files': sorted(str(p.relative_to(stage)) for p in edits),
            'phone_tested': False}
