# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from camera_68_night import port_stock_night_session_style


class NightStyleTest(unittest.TestCase):
    def fixture(self, root):
        path = root / 'smali/y3/a.smali'
        path.parent.mkdir(parents=True)
        text = '''.class public abstract Ly3/a;
.method public final r(Lk6/l;)V
    .locals 7
    if-nez v1, :cond_0

    iget-object v1, v0, LPe/b;->e:LCommon;
    const-string v1, "Flourite: keep stock main Photo sensor style"
    :flourite_donor_session_style
    sget-object v5, Lia/y0;->M:Lia/D0;
    :cond_0
    invoke-virtual {p0, p1}, Ly3/a;->H(Lk6/l;)V
    return-void
.end method
.method public other()V
    .locals 0
    return-void
.end method
'''
        path.write_text(text)
        night = root / 'smali/b4/c.smali'
        night.parent.mkdir()
        night.write_text('.class public final Lb4/c;\n.super Ly3/a;\n')
        return path, text

    def test_guard_is_night_main_only_and_preserves_all_existing_code(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path, old = self.fixture(root)
            report = port_stock_night_session_style(root)
            new = path.read_text()
            start = new.index('    instance-of v1, p0, Lb4/c;')
            end = new.index('    iget-object v1, v0, LPe/b;->e:', start)
            guard = new[start:end]
            self.assertEqual(new[:start] + new[end:], old)
            for value in ('->enabled()Z', '->getModuleId()I', '0xad',
                          '->G()I', '0x800a', '->D()I',
                          'if-nez v1, :flourite_night_original_style',
                          'goto/16 :cond_0'):
                self.assertIn(value, guard)
            self.assertNotIn('->a(Lia/D0;', guard)
            self.assertNotIn('return-void', guard)
            self.assertNotIn('0x9005', guard)
            self.assertFalse(report['night_operation_mode_or_capture_algorithm_changed'])
            self.assertFalse(report['phone_tested'])
            with self.assertRaises(ValueError):
                port_stock_night_session_style(root)

    def test_changed_device_abi_fails_before_edit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path, old = self.fixture(root)
            (root / 'smali/b4/c.smali').write_text('.super Ly3/f;\n')
            with self.assertRaises(ValueError):
                port_stock_night_session_style(root)
            self.assertEqual(path.read_text(), old)


if __name__ == '__main__':
    unittest.main()
