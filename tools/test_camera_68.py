# SPDX-License-Identifier: Apache-2.0
"""6.8 boundary tests using synthetic instructions, without proprietary APKs."""
import io
from pathlib import Path
import tempfile
import unittest
import zipfile
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import camera_68 as port
from camera_apk_fixup import processing_dex_name, preserve_base_payload
from build_camera_68 import verify_aidl_bg_abi, verify_quickshot_consumers


class Camera68Test(unittest.TestCase):
    def test_pin_rejects_modified_apk(self):
        with tempfile.NamedTemporaryFile() as apk:
            apk.write(b'changed donor')
            apk.flush()
            with self.assertRaisesRegex(ValueError, 'Unpinned'):
                port.verify_apk(apk.name, port.SHA256)

    def test_68_has_ten_original_dex_and_one_adapter(self):
        names = ['classes.dex'] + [f'classes{i}.dex' for i in range(2, 11)]
        self.assertEqual(processing_dex_name(names, port.DEX_COUNT), 'classes11.dex')
        for invalid in (names[:-1], names + ['classes11.dex'], names + ['classes2.dex']):
            with self.assertRaises(ValueError):
                processing_dex_name(invalid, port.DEX_COUNT)
        # The stable 6.7 default must remain fail-closed to a 6.8 layout.
        with self.assertRaises(ValueError):
            processing_dex_name(names)

    def test_only_audited_68_dex_change(self):
        def apk(changed=False):
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, 'w') as apk:
                for i in range(1, 11):
                    apk.writestr('classes.dex' if i == 1 else f'classes{i}.dex',
                                 b'new' if changed else b'old')
                apk.writestr('resources.arsc', b'original')
                apk.writestr('lib/arm64-v8a/libfilter.so', b'original')
            stream.seek(0)
            return zipfile.ZipFile(stream)
        stream = io.BytesIO()
        with apk() as original, apk(True) as assembled, zipfile.ZipFile(stream, 'w') as output:
            preserve_base_payload(original, assembled, output, dex_count=10,
                                  changed_dex=port.CHANGED_DEX)
        with zipfile.ZipFile(stream) as result:
            for name in result.namelist():
                expected = b'new' if name in port.CHANGED_DEX else b'old'
                if not name.endswith('.dex'):
                    expected = b'original'
                self.assertEqual(result.read(name), expected)

    def test_unknown_method_or_repeat_block_fails_closed(self):
        with self.assertRaises(ValueError):
            port.replace_once('aa', 'a', 'b')
        with self.assertRaises(ValueError):
            port.replace_once('no match', 'zzz', 'b')
        with self.assertRaises(ValueError):
            port.methods((port.constant('a()Z', 0) + '\n') * 2)

    def test_old_native_implementation_is_not_imported(self):
        body = ('.method public old()Z\n    .locals 0\n'
                '    invoke-static {}, Lold/vendor/Helper;->danger()Z\n'
                '    return p0\n.end method')
        with self.assertRaisesRegex(ValueError, 'Unmapped 6.7 dependency'):
            port.adapt_body(body, 'new()Z')

    def test_port_restores_baseline_aidl_and_no_flagship_profile(self):
        self.assertEqual(port.PROFILE_METHODS['q2()Z'], 'Z3()Z')
        self.assertEqual(port.PROFILE_METHODS['X4()Z'], 'M7()Z')
        self.assertEqual(port.PROFILE_METHODS['m1()I'], 'g2()I')
        self.assertEqual(port.PROFILE_METHODS['b()Z'], 'b()Z')
        self.assertEqual(port.PROFILE_METHODS['w3()Z'], 'K5()Z')
        self.assertEqual(port.PROFILE_METHODS['p4()Z'], 'U6()Z')
        source = (ROOT / 'camera_68.py').read_text()
        self.assertIn("constant('c3()Z', 0)", source)  # Essential not advertised
        self.assertNotIn("constant('c3()Z', 1)", source)

    def test_missing_capture_and_zoom_policies_match_baseline(self):
        self.assertEqual(port.PROFILE_METHODS['y5()Z'], 'w8()Z')
        self.assertEqual(port.PROFILE_METHODS['v5()Z'], 's8()Z')
        self.assertEqual(port.PROFILE_METHODS['b1()I'], 'N1()I')
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            old = root / 'old/smali_classes4'
            new = root / 'new/smali_classes3/com/mi/device'
            old.mkdir(parents=True)
            new.mkdir(parents=True)
            # Unencrypted dotted stems are valid input to the identity decoder
            # (XOR key zero). These fixtures contain no proprietary code.
            (old / 'com.mi.device.redmi.CommonNote_pro.smali').write_text('')
            old_body = '\n'.join(port.constant(sig, val) for sig, val in (
                ('w8()Z', 1), ('s8()Z', 1), ('N1()I', 3), ('Z3()Z', 1), ('U6()Z', 1)))
            new_body = '\n'.join(port.constant(sig, val) for sig, val in (
                ('y5()Z', 1), ('v5()Z', 1), ('b1()I', 3), ('q2()Z', 1), ('p4()Z', 1)))
            for name in ('Flourite_pro', 'Flourite', 'Flourite_pre'):
                (old / f'com.mi.device.{name}.smali').write_text(
                    old_body if name == 'Flourite_pro' else '')
                (new / f'{name}.smali').write_text(
                    new_body if name == 'Flourite_pro' else '')
            checked = port.verify_capture_regressions(root / 'new', root / 'old')
            self.assertEqual(checked['Flourite_pre']['jpeg_output'], 1)
            self.assertEqual(checked['Flourite']['rear_zoom_topology'], 3)
            self.assertEqual(checked['Flourite_pre']['aidl_bg_service'], 1)
            self.assertEqual(checked['Flourite']['mix_quickshot_policy'], 1)
            (new / 'Flourite_pre.smali').write_text(port.constant('p4()Z', 0))
            with self.assertRaisesRegex(ValueError, 'Flourite_pre.mix_quickshot_policy'):
                port.verify_capture_regressions(root / 'new', root / 'old')
            # Explicit HIDL forcing was the r4 regression. Reject it too.
            (new / 'Flourite_pre.smali').write_text(port.constant('q2()Z', 0))
            with self.assertRaisesRegex(ValueError, 'Flourite_pre.aidl_bg_service'):
                port.verify_capture_regressions(root / 'new', root / 'old')
            # A subclass override must not silently undo the inherited fix.
            (new / 'Flourite_pre.smali').write_text(port.constant('y5()Z', 0))
            with self.assertRaisesRegex(ValueError, 'Flourite_pre.jpeg_output'):
                port.verify_capture_regressions(root / 'new', root / 'old')

    def test_quickshot_mapping_requires_both_named_consumers(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = []
            for version, common, sig, camera, method in (
                ('old', port.OLD_COMMON, 'U6()Z', 'smali_classes4/n9/G0.smali',
                 'H1(ILandroid/hardware/camera2/CaptureRequest$Builder;)V'),
                ('new', port.COMMON, 'p4()Z', 'smali_classes3/l9/C0.smali',
                 'F1(ILandroid/hardware/camera2/CaptureRequest$Builder;)V'),
            ):
                camera_path = root / version / camera
                camera_path.parent.mkdir(parents=True)
                delegate = f'    invoke-virtual {{v4}}, L{common};->{sig}\n'
                camera_path.write_text(f'.method public {method}\n    .locals 5\n' + delegate + '''
    move-result v4
    if-eqz v4, :cond_15
    invoke-static {v1}, Ljava/lang/Boolean;->valueOf(Z)Ljava/lang/Boolean;
    move-result-object v4
    invoke-static {v2, v8, v4}, Ltest/Writer;->f(Landroid/hardware/camera2/CaptureRequest$Builder;Ltest/Tag;Ljava/lang/Object;)V
    const-string v8, "quickshot | applyMixQuickShot -> set isQuickSnapshot tag: "
    :cond_15
    return-void
.end method''')
                module = root / version / 'smali/com/android/camera/module/Camera2Module.smali'
                module.parent.mkdir(parents=True)
                module.write_text('.method public isMfnrNeeded()Z\n    .locals 5\n' + delegate +
                                  '    move-result v4\n    return v4\n.end method')
                paths.append((camera_path, module))
            verify_quickshot_consumers(root / 'new', root / 'old')
            camera_path, module = paths[1]
            original = module.read_text()
            module.write_text(original.replace('->p4()Z', '->different()Z'))
            with self.assertRaisesRegex(ValueError, 'policy consumers'):
                verify_quickshot_consumers(root / 'new', root / 'old')
            module.write_text(original)
            camera_path.write_text(camera_path.read_text().replace('if-eqz v4', 'if-nez v4'))
            with self.assertRaisesRegex(ValueError, 'policy guard'):
                verify_quickshot_consumers(root / 'new', root / 'old')

    def test_aidl_bg_wire_code_and_transaction_ids_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            relative = 'vendor/xiaomi/hardware/aidlbgservice'
            old = root / 'old/smali_classes3' / relative
            new = root / 'new/smali_classes7' / relative
            old.mkdir(parents=True)
            new.mkdir(parents=True)
            for name in ('IBGService', 'IEventCallback', 'CallbackData', 'Image'):
                text = f'.class public L{relative}/{name};\n'
                (old / f'{name}.smali').write_text(text)
                (new / f'{name}.smali').write_text(text)
            for name in ('IBGService', 'IEventCallback'):
                field = '.field static final TRANSACTION_callback:I = 0x1\n'
                (old / f'{name}$Stub.smali').write_text(field + '# old helper\n')
                (new / f'{name}$Stub.smali').write_text(field + '# new helper\n')
            checked = verify_aidl_bg_abi(root / 'new', root / 'old')
            self.assertEqual(checked['IBGService transactions'], 1)
            (new / 'IBGService$Stub.smali').write_text(field.replace('0x1', '0x2'))
            with self.assertRaisesRegex(ValueError, 'transactions: IBGService'):
                verify_aidl_bg_abi(root / 'new', root / 'old')
            (new / 'IBGService$Stub.smali').write_text(field)
            (new / 'CallbackData.smali').write_text('changed parcel format')
            with self.assertRaisesRegex(ValueError, 'wire ABI: CallbackData'):
                verify_aidl_bg_abi(root / 'new', root / 'old')

    def test_id_photo_omits_hdr_item_without_forcing_capture(self):
        original = '''.method public static F(Lu2/u;Ljava/util/List;Lr2/A;)Lgv/z;
    .locals 4
    iget v0, p0, Lcom/android/camera/data/data/c;->mCurrentMode:I

    invoke-virtual {p2, v0}, Lr2/A;->getComponentValue(I)Ljava/lang/String;
    move-result-object v0
    invoke-virtual {p2, v0}, Lcom/android/camera/data/data/c;->getValueSelectedDrawable(I)I
    sget-object p0, Lgv/z;->a:Lgv/z;
    return-object p0
.end method'''
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'smali/u2/u.smali'
            path.parent.mkdir(parents=True)
            path.write_text(original)
            port.port_id_photo_hdr_ui(root)
            patched = path.read_text()
            self.assertIn('const/16 v1, 0xe8', patched)
            self.assertIn('if-ne v0, v1, :flourite_hdr_toolbar', patched)
            self.assertIn('return-object v0\n\n    :flourite_hdr_toolbar', patched)
            suffix = original[original.index('    invoke-virtual {p2, v0}'):]
            self.assertTrue(patched.endswith(suffix))
            self.assertNotIn('setComponentValue', patched)
            self.assertNotIn('.catch', patched)
            with self.assertRaises(ValueError):
                port.port_id_photo_hdr_ui(root)

    def test_ui_gate_is_flourite_only_and_keeps_disable_flag(self):
        original = '''.method public static Y()Z
    .locals 2
    sget-object v0, LSa/c;->q:Ljava/lang/String;
    const-string v1, "LCC"
    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :cond_0
    sget-boolean v0, LSa/c;->r:Z
    if-nez v0, :cond_0
    const/4 v0, 0x1
    return v0
    :cond_0
    const/4 v0, 0x0
    return v0
.end method'''
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'smali_classes3/Pe/b.smali'
            path.parent.mkdir(parents=True)
            path.write_text(original)
            port.port_leica_ui(root)
            result = path.read_text()
            for model in ('flourite', 'flourite_pro', 'flourite_pre'):
                self.assertIn('"' + model + '"', result)
            self.assertIn('"LCC"', result)
            self.assertIn('if-nez v0, :cond_0', result)
            self.assertIn(':flourite_cv_family\n    sget-boolean v0, LSa/c;->r:Z', result)
            self.assertNotIn('sput', result)  # never overwrite build/theme props
            with self.assertRaises(ValueError):
                port.port_leica_ui(root)

    def test_main_session_style_guard_is_narrow_and_preserves_donor_code(self):
        original = f'''.class public Ly3/a;
.method public final r(Lk6/l;)V
    .locals 7
    invoke-super {{p0, p1}}, Ly3/f;->r(Lk6/l;)V
    invoke-virtual {{v1}}, L{port.COMMON};->D2()Z
    move-result v1
    if-eqz v1, :cond_0
    invoke-virtual {{v1}}, Ll9/a;->R()Z
    move-result v1
    if-nez v1, :cond_0

    invoke-static {{}}, Lg2/a;->a()Lr2/l1;
    iget v1, v1, Ll9/m0;->F3:I
    sget-object v5, Lia/y0;->M:Lia/D0;
    int-to-byte v1, v1
    invoke-static {{v1}}, Ljava/lang/Byte;->valueOf(B)Ljava/lang/Byte;
    move-result-object v1
    invoke-virtual {{v4, v5, v1}}, Ll9/D1;->a(Lia/D0;Ljava/lang/Object;)V
    :cond_0
    invoke-virtual {{p0, p1}}, Ly3/a;->H(Lk6/l;)V
    return-void
.end method
.method public unrelated()V
    .locals 0
    return-void
.end method
'''
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'smali/y3/a.smali'
            path.parent.mkdir(parents=True)
            path.write_text(original)
            port.port_stock_main_session_style(root)
            patched = path.read_text()
            # Remove only the inserted guard: every donor instruction and
            # every other method must be byte-identical, including the writer.
            start = patched.index('    iget-object v1, v0, LPe/b;->e:')
            end = patched.index('    invoke-static {}, Lg2/a;->a()Lr2/l1;', start)
            self.assertEqual(patched[:start] + patched[end:], original)
            guard = patched[start:end]
            self.assertIn('instance-of v1, v1, Lcom/mi/device/Flourite_pro;', guard)
            self.assertIn('if-eqz v1, :flourite_donor_session_style', guard)
            self.assertIn('const v4, 0x9005', guard)
            self.assertIn('if-ne v1, v4, :flourite_donor_session_style', guard)
            self.assertIn('Ll9/a;->D()I', guard)
            self.assertIn('if-nez v1, :flourite_donor_session_style', guard)
            self.assertIn('goto :cond_0', guard)
            self.assertNotIn('return-void', guard)  # other session params run
            self.assertNotIn('->a(Lia/D0;', guard)  # no forced key/value
            self.assertNotIn('0x25', guard)  # no forced RAW10/12
            with self.assertRaises(ValueError):
                port.port_stock_main_session_style(root)
            for changed in (original.replace('->F3:I', '->unknown:I'),
                            original.replace('->M:Lia/D0;', '->unknown:Lia/D0;'),
                            original.replace('.locals 7', '.locals 6'),
                            original.replace('->R()Z', '->wrong()Z')):
                path.write_text(changed)
                with self.assertRaisesRegex(ValueError, 'session-style consumer'):
                    port.port_stock_main_session_style(root)


if __name__ == '__main__':
    unittest.main()
