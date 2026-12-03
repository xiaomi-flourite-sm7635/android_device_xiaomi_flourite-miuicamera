# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from camera_68 import COMMON, methods
from camera_68_telephoto import HELPER, ROUTER, ZOOM, port_cn_telephoto


class CnTelephotoTest(unittest.TestCase):
    def fixture(self, root):
        router = root / ROUTER
        zoom = root / ZOOM
        router.parent.mkdir(parents=True)
        zoom.parent.mkdir(parents=True)
        router.write_text('''.method public static declared-synchronized c(IIZ)I
    .locals 21
    :pswitch_6
    invoke-static {v1}, Lcom/android/camera/data/data/l;->m0(I)Z
    move-result v2
    if-eqz v2, :cond_17
    invoke-static {v1}, LB2/c;->l(I)I
    move-result v6
    goto/16 :goto_10
    :cond_17
    const/16 v2, 0xe7
    :goto_10
    invoke-static {v0, v6, v1}, LB2/c;->a(III)I
    monitor-exit v17
    return v6
    .packed-switch 0xa1
        :pswitch_8
        :pswitch_7
        :pswitch_6
    .end packed-switch
.end method
.method public static g(II)I
    .locals 2
    invoke-static {p1}, Lcom/android/camera/data/data/g;->M0(I)Z
    invoke-static {p0}, LB2/c;->e(I)I
    return p0
.end method
''')
        zoom.write_text('''.method public Z0()Ljava/util/List;
    .locals 6
    invoke-static {}, LKr/i;->e()Ljava/util/List;
    move-result-object v0
    return-object v0
.end method
.method public final P3(F)F
    .locals 4
    invoke-virtual {v0}, Lv6/e;->q()I
    invoke-static {}, LKr/i;->h()F
    invoke-virtual {p0, p1, v0, v2}, Li9/g;->W3(FLk6/l;F)F
    return p1
.end method
.method public final W3(FLk6/l;F)F
    .locals 2
    div-float/2addr p1, p3
    invoke-static {p1, p2, p0}, LEu/w4;->f(FFF)F
    return p0
.end method
.method public G7(FFLcom/android/camera/module/X;)Z
    .locals 10
    invoke-virtual {p0}, Li9/g;->Z0()Ljava/util/List;
    const-string v0, "switchCameraLens(): w->t"
    const-string v0, "switchCameraLens(): t->w"
    return p0
.end method
''')
        return router, zoom

    def test_scoped_prefixes_keep_all_original_instructions(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            router, zoom = self.fixture(root)
            before_route, before_zoom = router.read_text(), zoom.read_text()
            report = port_cn_telephoto(root)
            for path, before, start, end in (
                (router, before_route, '    invoke-static {p0, p1}, L' + HELPER,
                 '    :flourite_cn_original_route\n'),
                (zoom, before_zoom, '    iget-object v0, p0, Li9/g;->b:',
                 '    :flourite_cn_original_bounds\n'),
            ):
                after = path.read_text()
                first = after.index(start)
                last = after.index(end, first) + len(end)
                if path == router:
                    photo_start = after.index('    invoke-static {v0, v1}, L' + HELPER)
                    photo_label = '    :flourite_cn_original_photo_route\n'
                    photo_stop = after.index(photo_label, photo_start) + len(photo_label)
                    after = after[:photo_start] + after[photo_stop:]
                    first = after.index(start)
                    last = after.index(end, first) + len(end)
                self.assertEqual(after[:first] + after[last:], before)
            self.assertFalse(report['phone_tested'])
            self.assertFalse(report['native_libraries_processing_session_keys_changed'])
            photo = methods(router.read_text())['c(IIZ)I']
            self.assertLess(photo.index('LB2/c;->l(I)I'),
                            photo.index('L' + HELPER + ';->route(II)I'))
            start = photo.index('    invoke-static {v0, v1}, L' + HELPER)
            end = photo.index('    :flourite_cn_original_photo_route\n')
            guard = photo[start:end]
            self.assertIn('if-ltz v2, :flourite_cn_original_photo_route', guard)
            self.assertIn('move v6, v2\n\n    goto/16 :goto_10', guard)
            for forbidden in ('return', 'monitor-exit', 'const/4 v6, 0x3'):
                self.assertNotIn(forbidden, guard)
            helper = (root / f'smali_classes3/{HELPER}.smali').read_text()
            self.assertIn('L' + COMMON + ';', helper)
            self.assertNotIn('COMMON_PROFILE', helper)
            with self.assertRaises(ValueError):
                port_cn_telephoto(root)

    def test_abi_change_refused_without_partial_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            router, zoom = self.fixture(root)
            zoom.write_text(zoom.read_text().replace('div-float/2addr', 'mul-float/2addr'))
            before = router.read_bytes(), zoom.read_bytes()
            with self.assertRaises(ValueError):
                port_cn_telephoto(root)
            self.assertEqual(before, (router.read_bytes(), zoom.read_bytes()))
            self.assertFalse((root / f'smali_classes3/{HELPER}.smali').exists())

    def test_helper_guards_real_hardware_without_cached_defaults(self):
        helper = (Path(__file__).resolve().parents[1] /
                  'compat/FlouriteCnTelephoto.smali').read_text()
        bodies = methods(helper)
        ratio = bodies['ratio()F']
        for token in ('instance-of v0, v0, Lcom/mi/device/Flourite_pro;',
                      '"ro.boot.hwc"', '"CN"', '->isInitialized()Z', '->q()I',
                      '->M(I)Ll9/g;', '->E()Ljava/lang/Float;', '->isNaN(F)Z',
                      '->isInfinite(F)Z', 'if-lez v1, :unavailable'):
            self.assertIn(token, ratio)
        # No absent-capability default of 2.0x or hard-coded sensor ID3.
        self.assertNotIn('0x40000000', ratio)
        self.assertNotIn('.field ', helper)
        self.assertNotIn('const/4 v0, 0x3', helper)
        route = bodies['route(II)I']
        for token in ('if-nez p0, :original', '0xa3', 'if-ne p1, v0, :original',
                      '->ratio()F', '->O(I)F', 'if-ltz v2, :original'):
            self.assertIn(token, route)
        bounds = bodies['bounds(Lcom/android/camera/module/X;)Ljava/util/List;']
        for token in ('if-eqz p0, :original', '->getModuleIndex()I', '0xa3',
                      '->getActualCameraId()I', 'if-ltz v1, :original',
                      '->e()I', '->j()I', '->q()I', 'if-ne v1, v3, :original',
                      'ArrayList;-><init>(Ljava/util/Collection;)V',
                      '->contains(Ljava/lang/Object;)Z', '->sort(Ljava/util/List;)V'):
            self.assertIn(token, bounds)
        # The cached global Qg/c lens list and processing/HAL API are untouched.
        for token in ('LQg/c;', 'CaptureRequest', 'MiaNode', 'stylization', 'loadLibrary'):
            self.assertNotIn(token, helper)

    def test_normal_photo_dispatch_change_is_rejected_before_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            router, zoom = self.fixture(root)
            router.write_text(router.read_text().replace('.packed-switch 0xa1', '.packed-switch 0xa0'))
            before = router.read_bytes(), zoom.read_bytes()
            with self.assertRaises(ValueError):
                port_cn_telephoto(root)
            self.assertEqual(before, (router.read_bytes(), zoom.read_bytes()))
            self.assertFalse((root / f'smali_classes3/{HELPER}.smali').exists())


if __name__ == '__main__':
    unittest.main()
