# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import zipfile

import stage_camera_ai as staging

ROOT = Path(__file__).resolve().parents[1]


class CameraAiIntegrationTest(unittest.TestCase):
    def test_rom_selection_defaults_leica_and_rejects_ambiguous_values(self):
        makefile = f'''soong_config_set = $(info $(1).$(2)=$(3))
include {ROOT}/device.mk
$(info packages=$(PRODUCT_PACKAGES))
all:;@:
'''
        for value in (None, 'false', 'true', '', 'true false', '../vendor', 'TRUE'):
            command = ['make', '--no-print-directory', '-f', '-',
                       'FLOURITE_MIUI_CAMERA_EXPERIMENTAL_AI=false']
            if value is not None:
                command.append('FLOURITE_MIUI_CAMERA_EXPERIMENTAL_LEICA=' + value)
            result = subprocess.run(command, input=makefile, text=True, capture_output=True)
            if value in (None, 'false', 'true'):
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('flourite_miuicamera.experimental_leica=' + (value if value is not None else 'true'), result.stdout)
                self.assertIn('flourite_miuicamera.experimental_ai=false', result.stdout)
                self.assertEqual('MiuiCameraOverlayFlourite' in result.stdout, value == 'false')
            else:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('must be true or false', result.stderr)
        bp = (ROOT / 'Android.bp').read_text()
        self.assertIn('conditions_default: {\n                apk: ":MiuiCamera-flourite-apk"', bp)
        self.assertIn('//vendor/xiaomi/flourite-miuicamera:MiuiCamera-flourite-leica-apk', bp)
        rejected = subprocess.run(['make', '--no-print-directory', '-f', '-',
                                   'FLOURITE_MIUI_CAMERA_EXPERIMENTAL_AI=true'],
                                  input=makefile, text=True, capture_output=True)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn('AI camera experiment retired', rejected.stderr)

    def fixture(self, root):
        vendor = root / 'vendor/xiaomi/flourite-miuicamera'
        (vendor / 'experimental').mkdir(parents=True)
        (vendor / 'experimental/Android.bp').write_text('// fixture\n')
        apk = root / 'candidate.apk'
        with zipfile.ZipFile(apk, 'w') as archive:
            archive.writestr('classes11.dex', b'processing adapter')
            archive.writestr('payload', b'unchanged library' * 20)
        report = root / 'verification.json'
        report.write_text(json.dumps({
            'output_sha256': staging.digest(apk), 'version': '6.8.002230.0',
            'experimental_ai': {'enabled': True, 'native_libraries_hal_and_capabilities': 'unchanged'},
            'native_baseline': 'stock', 'donor_sha256': 'fixture',
        }))
        return apk, report, vendor

    def test_payload_staging_is_hash_checked_idempotent_and_non_destructive(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            apk, report, vendor = self.fixture(root)
            with patch.object(staging, 'PART_SIZE', (apk.stat().st_size + 2) // 3):
                result = staging.stage(apk, report, vendor)
                self.assertEqual(result['hal_blobs_imported'], [])
                self.assertFalse(result['phone_tested'])
                self.assertEqual(staging.stage(apk, report, vendor), result)
                destination = vendor / 'experimental/proprietary'
                parts = sorted(destination.glob('*.part*'))
                self.assertEqual(len(parts), 3)
                self.assertEqual(b''.join(p.read_bytes() for p in parts), apk.read_bytes())
                self.assertEqual(hashlib.sha256(b''.join(p.read_bytes() for p in parts)).hexdigest(),
                                 result['apk_sha256'])
                parts[0].write_bytes(b'preserve this existing payload')
                with self.assertRaises(FileExistsError):
                    staging.stage(apk, report, vendor)
                self.assertEqual(parts[0].read_bytes(), b'preserve this existing payload')
                self.assertFalse(list((vendor / 'experimental').glob('.stage-*')))

    def test_main_vendor_and_unverified_candidate_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            apk, report, vendor = self.fixture(root)
            with self.assertRaisesRegex(ValueError, 'vendor/xiaomi/flourite-miuicamera'):
                staging.stage(apk, report, vendor.parent / 'flourite')
            metadata = json.loads(report.read_text())
            metadata['experimental_ai']['enabled'] = False
            report.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, 'hash-matched'):
                staging.stage(apk, report, vendor)
            self.assertFalse((vendor / 'experimental/proprietary').exists())

    def test_leica_payload_is_separate_and_rejects_cloud_ai(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            apk, report, vendor = self.fixture(root)
            (vendor / 'experimental-leica').mkdir()
            (vendor / 'experimental-leica/Android.bp').write_text('// fixture\n')
            metadata = json.loads(report.read_text())
            metadata['experimental_leica'] = {
                'enabled': True, 'cloud_ai_enabled': False,
                'native_libraries_hal_and_capabilities': 'unchanged'}
            report.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, 'explicitly disable cloud AI'):
                staging.stage(apk, report, vendor, 'leica')
            metadata['experimental_ai']['enabled'] = False
            report.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, 'embedded custom icon'):
                staging.stage(apk, report, vendor, 'leica')
            metadata['launcher_icon'] = {
                'mode': 'embedded_original_pngs', 'resource_id': '0x7f110000',
                'runtime_overlay_required': False,
                'resource_indices_ids_and_configurations': 'unchanged'}
            report.write_text(json.dumps(metadata))
            with patch.object(staging, 'PART_SIZE', (apk.stat().st_size + 2) // 3):
                result = staging.stage(apk, report, vendor, 'leica')
                self.assertFalse(result['experimental_leica']['cloud_ai_enabled'])
                self.assertFalse(result['launcher_icon']['runtime_overlay_required'])
                self.assertFalse((vendor / 'experimental/proprietary').exists())
                parts = sorted((vendor / 'experimental-leica/proprietary').glob('*.part*'))
                self.assertEqual([p.name for p in parts],
                                 [f'MiuiCamera-leica.apk.part{i:02d}' for i in range(3)])
                self.assertEqual(b''.join(p.read_bytes() for p in parts), apk.read_bytes())
                self.assertEqual(staging.stage(apk, report, vendor, 'leica'), result)

    def test_adaptive_icon_report_is_strict_and_keeps_cn_known_issues(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            apk, report, vendor = self.fixture(root)
            (vendor / 'experimental-leica').mkdir()
            (vendor / 'experimental-leica/Android.bp').write_text('// fixture\n')
            metadata = json.loads(report.read_text())
            metadata.update(
                revision='r18', base_camera_revision='r17', known_issues=['CN telephoto AF pending'],
                cn_telephoto_routing={'enabled': True, 'native_libraries_processing_session_keys_changed': False},
                experimental_ai={'enabled': False},
                experimental_leica={'enabled': True, 'cloud_ai_enabled': False,
                                    'native_libraries_hal_and_capabilities': 'unchanged'},
                launcher_icon={
                    'mode': 'embedded_adaptive_icon', 'resource_id': '0x7f110001',
                    'foreground_resource_id': '0x7f110000', 'runtime_overlay_required': False,
                    'original_foreground_pngs_unchanged': True,
                    'resource_indices_ids_and_configurations': 'existing_unchanged_one_adaptive_entry_added',
                    'manifest_change': 'application icon reference only',
                    'wrapper_path': 'res/mipmap-anydpi-v26/flourite_ic_launcher.xml'},
            )
            report.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, 'Missing embedded adaptive'):
                staging.stage(apk, report, vendor, 'leica')
            with zipfile.ZipFile(apk, 'a') as archive:
                archive.writestr(metadata['launcher_icon']['wrapper_path'], b'fixture XML')
            metadata['output_sha256'] = staging.digest(apk)
            report.write_text(json.dumps(metadata))
            with patch.object(staging, 'PART_SIZE', (apk.stat().st_size + 2) // 3):
                result = staging.stage(apk, report, vendor, 'leica')
            self.assertEqual(result['revision'], 'r18')
            self.assertEqual(result['base_camera_revision'], 'r17')
            self.assertEqual(result['known_issues'], metadata['known_issues'])
            self.assertTrue(result['cn_telephoto_routing']['enabled'])
            metadata['launcher_icon']['foreground_resource_id'] = '0x7f110001'
            report.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, 'embedded custom icon'):
                staging.stage(apk, report, vendor, 'leica')


if __name__ == '__main__':
    unittest.main()
