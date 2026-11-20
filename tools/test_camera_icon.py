# SPDX-License-Identifier: Apache-2.0
"""Fail-closed icon-only packaging tests; no proprietary APK is required."""
import io
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import camera_icon as icon
from camera_manifest import chunks, strings


def table_fixture():
    names = ['unchanged text', *icon.PATHS, 'unrelated style']
    data, offsets = b'', []
    for name in names:
        encoded = name.encode()
        offsets.append(len(data))
        data += bytes((len(name), len(encoded))) + encoded + b'\0'
    data += b'\0' * (-len(data) % 4)
    start = 28 + len(names) * 4 + 4
    styles = b'style-data-stays-identical'
    style_start = start + len(data)
    pool = (struct.pack('<HHIIIIII', 1, 28, style_start + len(styles),
                        len(names), 1, 0x100, start, style_start)
            + struct.pack('<' + 'I' * len(names), *offsets)
            + struct.pack('<I', 0) + data + styles)
    package_data = b'fixed-entry-ids!!'
    package = struct.pack('<HHI', 0x200, 8, 8 + len(package_data)) + package_data
    return struct.pack('<HHII', 2, 12, 12 + len(pool) + len(package), 1) + pool + package


class CameraIconTest(unittest.TestCase):
    def test_only_three_equal_length_paths_change_even_with_styles(self):
        before = table_fixture()
        after = icon.replace_paths(before, icon.PATHS)
        old, new = list(chunks(before, start=12)), list(chunks(after, start=12))
        self.assertEqual(before[:12], after[:12])
        self.assertEqual(old[1:], new[1:])
        self.assertEqual(len(before), len(after))
        self.assertEqual(strings(new[0][1]),
                         [icon.PATHS.get(name, name) for name in strings(old[0][1])])
        self.assertEqual(old[0][1][-25:], new[0][1][-25:])

    def test_missing_changed_length_repeated_and_sorted_inputs_are_rejected(self):
        before = table_fixture()
        for paths in ({'missing': 'other'}, {'res/znu.webp': 'longer-name.png'},
                      {'unchanged text': 'res/znu.webp'}):
            with self.assertRaises(ValueError):
                icon.replace_paths(before, paths)
        with self.assertRaises(ValueError):
            icon.replace_paths(icon.replace_paths(before, icon.PATHS), icon.PATHS)
        sorted_table = bytearray(before)
        struct.pack_into('<I', sorted_table, 12 + 16, 0x101)
        with self.assertRaisesRegex(ValueError, 'Unsupported'):
            icon.replace_paths(sorted_table, icon.PATHS)
        with self.assertRaises(ValueError):
            icon.replace_paths(before[:-1], icon.PATHS)

    def fixture(self, work):
        table = table_fixture()
        source = work / 'input.apk'
        entries = {'resources.arsc': table, 'classes.dex': b'working code',
                   'classes11.dex': b'working adapter', 'AndroidManifest.xml': b'working manifest',
                   'lib/arm64-v8a/algorithm.so': b'working native code',
                   'assets/calibration': b'unchanged calibration',
                   'META-INF/CERT.RSA': b'old invalid signing metadata',
                   'META-INF/MANIFEST.MF': b'old invalid signing manifest',
                   'META-INF/versions/9/OSGI-INF/MANIFEST.MF': b'unchanged library metadata'}
        icons = []
        for old, new, density, old_hash, art_hash in icon.ICONS:
            entries[old] = ('original bitmap ' + density).encode()
            icons.append((old, new, density, icon.checksum(entries[old]), art_hash))
        with zipfile.ZipFile(source, 'w') as archive:
            for name, data in entries.items():
                archive.writestr(name, data)
        return source, entries, icons

    def test_manifest_all_dex_libraries_and_other_assets_are_identical(self):
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            source, entries, icons = self.fixture(work)
            output = work / 'output.apk'
            with patch.object(icon, 'TABLE_SHA256', icon.checksum(entries['resources.arsc'])), \
                    patch.object(icon, 'ICONS', tuple(icons)):
                report = icon.embed_icon(source, output)
                with self.assertRaises(FileExistsError):
                    icon.embed_icon(source, output)
            self.assertFalse(report['runtime_overlay_required'])
            with zipfile.ZipFile(output) as archive:
                for name, data in entries.items():
                    if name not in (*icon.PATHS, 'resources.arsc') and not icon.signature_entry(name):
                        self.assertEqual(archive.read(name), data)
                for old, new, density, _, _ in icons:
                    self.assertNotIn(old, archive.namelist())
                    self.assertEqual(archive.read(new),
                                     (icon.ASSETS / f'mipmap-{density}/flourite_camera_foreground.png').read_bytes())
                self.assertNotIn('META-INF/CERT.RSA', archive.namelist())
                self.assertNotIn('META-INF/MANIFEST.MF', archive.namelist())
            self.assertEqual(report['all_other_entries_unchanged'], len(entries) - 6)
            self.assertFalse(list(work.glob('.camera-icon-*')))

    def test_unpinned_resources_fail_before_publishing(self):
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            source, _, _ = self.fixture(work)
            output = work / 'must-not-exist.apk'
            with self.assertRaisesRegex(ValueError, 'Unpinned 6.8'):
                icon.embed_icon(source, output)
            self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
