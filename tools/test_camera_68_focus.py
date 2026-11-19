# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from camera_68_focus import CALL, READERS, fix_fastshot_focus


class StreetFocusTest(unittest.TestCase):
    def fixture(self, root):
        source = {
            'smali/r2/b0.smali': '''.method public static k(F)Landroid/util/Range;
    .locals 7
    invoke-virtual {v0}, Lr2/b0;->m()V
    :cond_b
    iget-object v0, v0, Lr2/b0;->c:[F

    array-length v1, v0
    return-object v0
.end method
.method public final m()V
    .locals 1
    sget-object v0, Lia/w0;->f4:Lia/D0;
    const-string v0, "com.xiaomi.sensor.info.depthOfField invalid"
    return-void
.end method''',
            'smali/q4/r$b.smali': '''    iget-object v0, p0, Lq4/r;->n:LCv/a;

    if-eqz v0, :cond_2
''',
            'smali/q4/r.smali': f'''.method public final s()LCv/a;
    .locals 7
    invoke-static {{v0}}, {CALL}

    move-result-object v0
    new-instance v1, LCv/a;
    invoke-direct {{v1, v2, v3}}, LCv/a;-><init>(FF)V
    return-object v1
.end method''',
            'smali/q4/p.smali': f'''.method public final n(Lcom/android/camera/ui/a$a$a;)V
    .locals 7
    invoke-static {{v1}}, {CALL}

    move-result-object v1
    return-void
    :cond_2
    const/4 p1, 0x0

    iput-object p1, p0, Lq4/p;->i0:Landroid/util/Range;
    return-void
.end method''',
            'smali/q4/v.smali': f'''.method public final vk(Ljava/lang/String;Z)V
    .locals 8
    invoke-static {{p1}}, {CALL}

    move-result-object p1
    :goto_2
    invoke-static {{}}, LR6/D;->a()Ljava/util/Optional;
    return-void
.end method''',
            'smali_classes3/com/android/camera/ui/DepthFieldView.smali': f'''.method public final onDraw(Landroid/graphics/Canvas;)V
    .locals 18
    move-object/from16 v0, p0
    invoke-static {{v3}}, {CALL}

    move-result-object v3
    iput-object v3, v0, Lcom/android/camera/ui/DepthFieldView;->f:Landroid/util/Range;
    return-void
.end method''',
        }
        for name, text in source.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        return {name: (root / name).read_text() for name in source}

    def test_nullable_estimate_does_not_invent_optics_or_disable_focus(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            old = self.fixture(root)
            report = fix_fastshot_focus(root)
            self.assertFalse(report['fabricated_optics_or_calibration'])
            self.assertFalse(report['native_focus_writers_changed'])
            self.assertEqual(set(report['changed_code_files']), set(READERS) | {'smali/r2/b0.smali'})
            for name in old:
                new = (root / name).read_text()
                self.assertNotIn('LENS_FOCUS_DISTANCE', new)
                self.assertNotIn('new-array', new)
                if name == 'smali/r2/b0.smali':
                    self.assertIn('->enabled()Z', new)
                    self.assertIn('if-eqz v0, :flourite_dof_unavailable', new)
                    self.assertIn('if-nez v1, :flourite_original_dof_estimate', new)
                    self.assertIn('return-object p0', new)
                elif name == 'smali/q4/r.smali':
                    self.assertIn('if-nez v0, :flourite_dof_display_available', new)
                    self.assertIn('const/4 v0, 0x0\n\n    return-object v0', new)
                elif name == 'smali/q4/p.smali':
                    self.assertIn('if-eqz v1, :cond_2', new)
                elif name == 'smali/q4/v.smali':
                    self.assertIn('goto/16 :goto_2', new)
                    self.assertIn('->setVisibility(I)V', new)
                elif name == 'smali_classes3/com/android/camera/ui/DepthFieldView.smali':
                    self.assertIn('if-nez v3, :flourite_dof_display_available', new)
                    self.assertIn('iput-object v3, v0, Lcom/android/camera/ui/DepthFieldView;->f:', new)
                else:
                    self.assertEqual(new, old[name])

    def test_unknown_readers_or_nullable_contract_fail_before_writing(self):
        for name, old, new in (
                ('smali/r2/b0.smali', '->c:[F', '->unknown:[F'),
                ('smali/q4/r.smali', CALL, 'Lmissing;->k(F)Landroid/util/Range;'),
                ('smali/q4/r$b.smali', 'if-eqz v0, :cond_2', 'if-nez v0, :cond_2'),
                ('smali/q4/p.smali', '->i0:Landroid/util/Range;', '->unknown:Landroid/util/Range;'),
                ('smali_classes3/com/android/camera/ui/DepthFieldView.smali', 'move-object/from16 v0, p0', 'move-object/from16 v1, p0'),
                ('smali/q4/v.smali', 'LR6/D;->a()', 'Lmissing;->a()')):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                self.fixture(root)
                path = root / name
                path.write_text(path.read_text().replace(old, new))
                before = {str(p): p.read_bytes() for p in root.rglob('*.smali')}
                with self.assertRaises(ValueError):
                    fix_fastshot_focus(root)
                self.assertEqual(before, {str(p): p.read_bytes() for p in root.rglob('*.smali')})

    def test_modern_slider_returns_literal_null_not_a_range_as_cv_a(self):
        # ART rejects this class even before execution because a null check
        # does not change v0's static Range type into the declared Cv/a type.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.fixture(root)
            fix_fastshot_focus(root)
            text = (root / 'smali/q4/r.smali').read_text()
            null_branch = text.split('if-nez v0, :flourite_dof_display_available', 1)[1].split(
                ':flourite_dof_display_available', 1)[0]
            instructions = [line.strip() for line in null_branch.splitlines() if line.strip()]
            self.assertEqual(instructions, ['const/4 v0, 0x0', 'return-object v0'])
            # The available-data path still returns the constructed Cv/a.
            self.assertIn('new-instance v1, LCv/a;', text)
            self.assertIn('return-object v1', text)


if __name__ == '__main__':
    unittest.main()
