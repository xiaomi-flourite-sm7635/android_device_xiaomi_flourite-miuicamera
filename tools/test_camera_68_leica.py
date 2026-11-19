# SPDX-License-Identifier: Apache-2.0
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import camera_68 as port
from camera_68_leica import HELPER, LOCAL_STYLES, enable_leica_modes


class LeicaLocalTest(unittest.TestCase):
    def fixture(self, root):
        sources = {
            'smali/com/android/camera/features/mode/legendary/LegendaryEnter.smali': f'''.method public support()Z
    invoke-virtual {{p0}}, L{port.COMMON};->c3()Z
.end method
.method public getModuleId()I
    const/16 p0, 0x100
    return p0
.end method''',
            'smali/com/android/camera/features/mode/street/StreetModuleEntry.smali': f'''.method public support()Z
    invoke-virtual {{p0}}, L{port.COMMON};->c2()Z
.end method
.method public getModuleId()I
    const/16 p0, 0xe1
    return p0
.end method''',
            'smali/r2/B.smali': f'''.method public Q(Ljava/lang/Object;)V
    invoke-virtual {{p0}}, L{port.COMMON};->b3()Z
    const-string p0, "M3"
    const-string p0, "M9"
    const-string p0, "M10R"
.end method''',
            'smali_classes8/com/xiaomi/camera/mivi/filter/MIVILutSaver.smali': '''.method public static saveLutByFilterId(I)V
    .locals 0
    return-void
.end method''',
            'smali/com/android/camera/features/mode/street/c.smali': '''.method public final p(Lk6/l;)V
    .locals 1
    sget-object p1, Lia/y0;->Y:Lia/D0;
    const/16 v0, 0xe1
    invoke-static {v0}, Ljava/lang/Integer;->valueOf(I)Ljava/lang/Integer;
    return-void
.end method''',
            'smali/o3/d.smali': '\n'.join(f'''    const-string v1, "{resource}"
    const-string v6, "{name}"
    const/16 v7, 0x{ordinal:x}
    sput-object v5, Lo3/d;->{field}:Lo3/d;
''' for field, name, resource, ordinal in LOCAL_STYLES.values()),
            'smali_classes3/com/mi/device/Flourite_pro.smali': '''.class public Lcom/mi/device/Flourite_pro;
.method public G()[I
    .locals 0
    const/4 p0, 0x7
    new-array p0, p0, [I
    fill-array-data p0, :order
    return-object p0
    :order
    .array-data 4
        0xaf
        0xa2
        0xa3
        0xab
        0xa7
        0xad
        0xfe
    .end array-data
.end method
''' + '\n'.join(port.constant(sig, val) for sig, val in (
                ('c3()Z', 0), ('y5()Z', 1), ('q2()Z', 1))),
            f'smali_classes3/{port.NOTE}.smali': '.class public Ltest/Parent;\n',
            f'smali_classes3/{port.COMMON}.smali': '\n'.join(port.constant(sig, 0) for sig in ('c2()Z', 'b3()Z', 'o2()Z')),
            'smali/B2/c.smali': '''.method public static declared-synchronized c(IIZ)I
    .locals 21
    const/16 v13, 0x100

    if-eq v1, v13, :cond_48
    const/16 v12, 0xe1

    if-eq v1, v12, :cond_36
    :cond_36
    :pswitch_9
    invoke-static {}, Lv6/e;->R()Lv6/e;

    move-result-object v2

    invoke-virtual {v2}, Lv6/e;->m()I

    move-result v6

    goto/16 :goto_10
    :cond_48
    invoke-static {v2}, Ll9/h;->m2(Ll9/g;)Z
    invoke-virtual {v2}, Lv6/e;->x()I
    :cond_4a
    :goto_10
    invoke-static {v0, v6, v1}, LB2/c;->a(III)I
    return v6
.end method
.method public static g(II)I
    .locals 2
    invoke-static {p1}, Lcom/android/camera/data/data/g;->O(I)F
    invoke-virtual {p1}, Lv6/e;->j()I
    invoke-static {p0}, LB2/c;->e(I)I
    return p0
.end method''',
            'smali/T3/c.smali': '''.method public final B()I
    .locals 0
    invoke-static {}, Lcom/android/camera/data/data/D;->a0()Z
    return p0
.end method
.method public final E(Ly3/h;)I
    .locals 1
    const p0, 0x9000
    invoke-virtual {p0, p1}, Ly3/a;->A(Ly3/h;)I
    return p0
.end method
.method public final d(Lk6/l;)V
    .locals 6
    invoke-super {p0, p1}, Ly3/f;->d(Lk6/l;)V
    invoke-static {p1}, Ly3/f;->y(Lk6/l;)V
    invoke-virtual {p0, p1}, Ly3/f;->x(Lk6/l;)V
    sget-object v3, Lia/y0;->f0:Lia/D0;
    return-void
.end method''',
            'smali/com/android/camera/module/Camera2Module.smali': '''.method public updateFilter(II)V
    .locals 3
    invoke-virtual {v0, p1, p2}, Lcom/xiaomi/camera/effect/EffectController;->e0(II)V
    invoke-interface {p0, p1}, Lk6/h;->c(I)V
    return-void
.end method''',
            # Untouched capture/AI paths are explicit fixtures, not inferred
            # from a false flag or absence of the new mode in an array.
            'smali/y3/a.smali': '# r7 main RAW/style negotiation stays intact\n',
            'smali_classes3/Pe/b.smali': '# original CN/cloud AI entry gate\n',
            'smali/com/android/camera/features/mode/ai/AiModuleEntry.smali': '# original native device gate\n',
        }
        for relative, text in sources.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        return {relative: (root / relative).read_bytes() for relative in sources}

    def test_scoped_modes_and_explicit_ai_off_preserve_capture(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            before = self.fixture(root)
            result = enable_leica_modes(root)
            self.assertFalse(result['cloud_ai_enabled'])
            self.assertFalse(result['phone_tested'])
            profile = port.methods((root / 'smali_classes3/com/mi/device/Flourite_pro.smali').read_text())
            for sig, val in (('c3()Z', 1), ('c2()Z', 1), ('b3()Z', 1), ('o2()Z', 0)):
                self.assertEqual(profile[sig], port.constant(sig, val))
            self.assertEqual(re.findall(r'(?m)^        (0x[0-9a-f]+)$', profile['G()[I']),
                             ['0xaf', '0xa2', '0xa3', '0xab', '0xa7', '0xad', '0x100', '0xe1', '0xfe'])
            self.assertNotIn('0xa8', profile['G()[I'])
            self.assertIn('const/16 p0, 0x9', profile['G()[I'])
            changed = {name for name, data in before.items() if (root / name).read_bytes() != data}
            self.assertEqual(changed, {'smali_classes3/com/mi/device/Flourite_pro.smali',
                                      'smali/B2/c.smali', 'smali/T3/c.smali', 'smali/com/android/camera/module/Camera2Module.smali',
                                      'smali/com/android/camera/features/mode/street/c.smali'})
            for name in ('smali/T3/c.smali', 'smali/com/android/camera/features/mode/street/c.smali'):
                native = port.methods((root / name).read_text())['p(Lk6/l;)V']
                self.assertIn('const/16 v1, 0xa3' if name == 'smali/T3/c.smali' else 'const/16 v0, 0xa3', native)
                self.assertIn('Lia/y0;->Y:Lia/D0;', native)
            old = port.methods(before['smali/com/android/camera/module/Camera2Module.smali'].decode())['updateFilter(II)V']
            new = port.methods((root / 'smali/com/android/camera/module/Camera2Module.smali').read_text())['updateFilter(II)V']
            self.assertTrue(old.endswith(new.split('    :flourite_original_filter\n', 1)[1]))
            self.assertIn('if-ne v0, v1, :flourite_original_filter', new)
            self.assertIn('if-ltz v0, :flourite_original_filter', new)
            helper = (root / 'smali_classes3/com/mi/device/FlouriteLeicaCompat.smali').read_text()
            self.assertNotIn('LCOMMON_PROFILE;', helper)
            self.assertIn('instance-of v0, v0, Lcom/mi/device/Flourite_pro;', helper)
            self.assertNotIn('SystemProperties', helper)
            self.assertNotIn('http', helper)
            with self.assertRaises(ValueError):
                enable_leica_modes(root)

    def test_essential_routes_before_donor_bokeh_without_changing_other_modes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            before = self.fixture(root)
            enable_leica_modes(root)
            old = before['smali/B2/c.smali'].decode()
            new = (root / 'smali/B2/c.smali').read_text()
            prefix = new.split('    :cond_48\n', 1)[1].split(
                '    :flourite_original_legend_camera\n', 1)[0]
            self.assertIn(f'{HELPER}->enabled()Z', prefix)
            self.assertIn('if-eqz v2, :flourite_original_legend_camera', prefix)
            self.assertIn('invoke-static/range {p0 .. p1}, LB2/c;->g(II)I', prefix)
            self.assertIn('move-result v6', prefix)
            self.assertIn('goto/16 :goto_10', prefix)
            self.assertNotIn('Lv6/e;->x()I', prefix)
            street_prefix = new.split('    :cond_36\n', 1)[1].split(
                '    :flourite_original_street_camera\n', 1)[0]
            # Removing the two scoped guards restores the entire class.
            restored = new.replace(prefix + '    :flourite_original_legend_camera\n', '', 1)
            restored = restored.replace(street_prefix + '    :flourite_original_street_camera\n', '', 1)
            self.assertEqual(restored, old)
            self.assertEqual(port.methods(new)['g(II)I'], port.methods(old)['g(II)I'])
            self.assertNotIn('const/4 v6, 0x0', prefix)

    def test_fastshot_routes_without_aliasing_shared_auxiliary_switch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            before = self.fixture(root)
            report = enable_leica_modes(root)
            self.assertIn('shared switch users unchanged', report['fastshot_camera_routing'])
            old = port.methods(before['smali/B2/c.smali'].decode())['c(IIZ)I']
            new = port.methods((root / 'smali/B2/c.smali').read_text())['c(IIZ)I']
            dispatch = 'const/16 v12, 0xe1\n\n    if-eq v1, v12, :cond_36'
            self.assertIn(dispatch, new)
            prefix = new.split('    :cond_36\n', 1)[1].split(
                '    :flourite_original_street_camera\n', 1)[0]
            self.assertIn(f'{HELPER}->enabled()Z', prefix)
            self.assertIn('if-eqz v2, :flourite_original_street_camera', prefix)
            self.assertIn('invoke-static/range {p0 .. p1}, LB2/c;->g(II)I', prefix)
            self.assertIn('move-result v6', prefix)
            self.assertIn('goto/16 :goto_10', prefix)
            self.assertNotIn('Lv6/e;->m()I', prefix)
            self.assertNotIn('const/4 v6, 0x0', prefix)
            # Other switch users jump past our guard, not through it. Their
            # auxiliary branch is identical, not globally aliased to camera0.
            old_aux = old.split('    :pswitch_9\n', 1)[1].split('    :cond_48\n', 1)[0]
            new_aux = new.split('    :pswitch_9\n', 1)[1].split('    :cond_48\n', 1)[0]
            self.assertEqual(new_aux, old_aux)

    def test_model_selectors_have_distinct_local_luts(self):
        self.assertEqual({key: (10 << 16) | data[3] for key, data in LOCAL_STYLES.items()},
                         {'M3': 0xa0036, 'M9': 0xa00f8, 'M10R': 0xa0034})
        template = (ROOT / 'compat/FlouriteLeicaCompat.smali').read_text()
        for field, _, _, _ in LOCAL_STYLES.values():
            self.assertEqual(template.count(f'Lo3/d;->{field}:Lo3/d;'), 1)
        self.assertIn(':unknown_style\n    const/4 p0, -0x1', template)
        self.assertIn('Lcom/xiaomi/camera/mivi/filter/MIVILutSaver;->saveLutByFilterId(I)V', template)
        self.assertIn('invoke-virtual {v1}, LPe/b;->u2()Z', template)

    def test_unknown_abi_refuses_before_editing(self):
        for relative, old, new in (
            ('smali/o3/d.smali', '0x36', '0x99'),
            ('smali/r2/B.smali', '->b3()Z', '->wrong()Z'),
            ('smali_classes8/com/xiaomi/camera/mivi/filter/MIVILutSaver.smali', 'saveLutByFilterId(I)V', 'missing(I)V'),
            ('smali/T3/c.smali', '->f0:Lia/D0;', '->unknown:Lia/D0;'),
            ('smali/B2/c.smali', '->x()I', '->wrong()I'),
            ('smali/B2/c.smali', '->O(I)F', '->wrong(I)F'),
            ('smali/B2/c.smali', 'const/16 v13, 0x100', 'const/16 v13, 0xab'),
            ('smali/B2/c.smali', 'const/16 v12, 0xe1', 'const/16 v12, 0xe5'),
            ('smali/B2/c.smali', '->m()I', '->wrong()I'),
            ('smali/com/android/camera/features/mode/street/c.smali', '->Y:Lia/D0;', '->unknown:Lia/D0;'),
            ('smali/com/android/camera/module/Camera2Module.smali', '->c(I)V', '->wrong(I)V'),
            ('smali_classes3/com/mi/device/Flourite_pro.smali', 'const/4 p0, 0x7', 'const/4 p0, 0x6'),
        ):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                self.fixture(root)
                path = root / relative
                path.write_text(path.read_text().replace(old, new))
                before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*.smali')}
                with self.assertRaises(ValueError):
                    enable_leica_modes(root)
                self.assertEqual(before, {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*.smali')})

    def test_cli_cannot_mix_local_leica_and_cloud_ai(self):
        result = subprocess.run([sys.executable, str(ROOT / 'tools/build_camera_68.py'),
                                 '--donor', 'unused', '--reference', 'unused',
                                 '--android-root', 'unused', '--work', 'unused',
                                 '--enable-ai', '--enable-leica-modes'], text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('unrecognized arguments: --enable-ai', result.stderr)


if __name__ == '__main__':
    unittest.main()
