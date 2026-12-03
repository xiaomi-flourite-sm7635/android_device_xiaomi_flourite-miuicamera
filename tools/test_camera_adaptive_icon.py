# SPDX-License-Identifier: Apache-2.0
"""Synthetic ARSC/AXML guards: no proprietary APK or Android build needed."""
from pathlib import Path
import struct
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import camera_adaptive_icon as adaptive
from camera_manifest import chunks, strings


def pool(names, styled=False):
    data, offsets = b'', []
    for name in names:
        encoded = name.encode()
        offsets.append(len(data))
        data += bytes((len(name), len(encoded))) + encoded + b'\0'
    data += b'\0' * (-len(data) % 4)
    count = len(names)
    start = 28 + count * 4 + (4 if styled else 0)
    style_data = b'unchanged-style-spans' if styled else b''
    return (struct.pack('<HHIIIIII', 1, 28, start + len(data) + len(style_data), count,
                        int(styled), 0x100, start, start + len(data) if styled else 0)
            + struct.pack('<' + 'I' * count, *offsets) + (struct.pack('<I', 0) if styled else b'')
            + data + style_data)


def spec(entries, configurations):
    return struct.pack('<HHIBBHI', 0x202, 16, 16 + 4 * entries, 17, 0,
                       configurations, entries) + struct.pack('<' + 'I' * entries, *([0x100] * entries))


def resource(density, value, key=0, wrapper=False):
    count = 2 if wrapper else 1
    start = 84 + 4 * count
    config = bytearray(64)
    struct.pack_into('<I', config, 0, 64)
    struct.pack_into('<H', config, 14, density)
    struct.pack_into('<H', config, 24, 26 if wrapper else 0)
    offsets = struct.pack('<II', 0xffffffff, 0) if wrapper else struct.pack('<I', 0)
    return (struct.pack('<HHIBBHII', 0x201, 84, start + 16, 17, 0, 0, count, start)
            + bytes(config) + offsets + struct.pack('<HHIHBBI', 8, 0, key, 8, 0, 3, value))


def table(tiny=False):
    global_pool = pool([adaptive.WRAPPER_PATH] if tiny else ['res/a.png', 'res/b.png', 'res/c.png'], styled=not tiny)
    types = pool(['mipmap'])
    keys = pool(['fja', 'flourite_ic_launcher'] if tiny else ['fja', 'existing_key', 'another_key'])
    resources = ([spec(2, 1), resource(0xfffe, 0, key=1, wrapper=True)] if tiny else
                 [spec(1, 3), *(resource(d, i) for i, d in enumerate((320, 480, 640)))])
    header = bytearray(288)
    body = types + keys + b''.join(resources)
    struct.pack_into('<HHII', header, 0, 0x200, 288, 288 + len(body), 0x7f)
    struct.pack_into('<I', header, 268, 288)
    struct.pack_into('<I', header, 276, 288 + len(types))
    package = bytes(header) + body
    return struct.pack('<HHII', 2, 12, 12 + len(global_pool) + len(package), 1) + global_pool + package


def manifest(icon=adaptive.FOREGROUND_ID, round_icon=False):
    names = ['http://schemas.android.com/apk/res/android', 'application', 'icon', 'roundIcon']
    attrs = [struct.pack('<IIIHBBI', 0, 2, 0xffffffff, 8, 0, 1, icon)]
    if round_icon:
        attrs.append(struct.pack('<IIIHBBI', 0, 3, 0xffffffff, 8, 0, 1, icon))
    node = (struct.pack('<HHIII', 0x102, 16, 36 + 20 * len(attrs), 1, 0xffffffff)
            + struct.pack('<IIHHHHHH', 0xffffffff, 1, 20, 20, len(attrs), 0, 0, 0) + b''.join(attrs))
    end = struct.pack('<HHIIIII', 0x103, 16, 24, 1, 0xffffffff, 0xffffffff, 1)
    body = pool(names) + node + end
    return struct.pack('<HHI', 3, 8, 8 + len(body)) + body


class AdaptiveIconTest(unittest.TestCase):
    def test_append_retains_old_strings_offsets_and_style_spans(self):
        for styled in (False, True):
            before = pool(['old', 'another'], styled)
            after = adaptive.append_resource_string(before, 'new')
            self.assertEqual(strings(after), ['old', 'another', 'new'])
            self.assertEqual(after[28:36], before[28:36])
            if styled:
                self.assertTrue(after.endswith(b'unchanged-style-spans'))
            for value in ('old', 'x' * 128):
                with self.assertRaises(ValueError):
                    adaptive.append_resource_string(before, value)

    def test_table_only_appends_one_mipmap_and_keeps_old_configurations(self):
        before, tiny = table(), table(True)
        after = adaptive.wrap_resource_table(before, tiny)
        old_pool, old_package, old_parts = adaptive.package_parts(before)
        new_pool, new_package, new_parts = adaptive.package_parts(after)
        self.assertEqual(strings(new_pool), strings(old_pool) + [adaptive.WRAPPER_PATH])
        old_types = [c for k, c in old_parts if k == 0x201]
        new_types = [c for k, c in new_parts if k == 0x201]
        self.assertEqual(new_types[:3], old_types)
        self.assertEqual(len(new_types), 4)
        new_spec, = [c for k, c in new_parts if k == 0x202]
        old_spec, = [c for k, c in old_parts if k == 0x202]
        self.assertEqual(new_spec[16:20], old_spec[16:20])
        self.assertEqual(struct.unpack_from('<H', new_spec, 10)[0], 4)
        self.assertEqual(struct.unpack_from('<I', new_spec, 12)[0], 2)
        entry = adaptive.simple_entry(new_types[-1], 1)
        self.assertEqual(struct.unpack_from('<I', new_types[-1], entry + 4)[0], 3)
        self.assertEqual(struct.unpack_from('<I', new_types[-1], entry + 12)[0], 3)
        key_offset = struct.unpack_from('<I', new_package, 276)[0]
        key_size = struct.unpack_from('<I', new_package, key_offset + 4)[0]
        self.assertEqual(strings(new_package[key_offset:key_offset + key_size]),
                         ['fja', 'existing_key', 'another_key', 'flourite_ic_launcher'])
        with self.assertRaises(ValueError):
            adaptive.wrap_resource_table(after, tiny)

    def test_manifest_changes_only_the_existing_application_icon_reference(self):
        before = manifest()
        after = adaptive.wrap_manifest(before)
        self.assertEqual(len(before), len(after))
        self.assertEqual(sum(a != b for a, b in zip(before, after)), 1)
        self.assertIn(struct.pack('<I', adaptive.LAUNCHER_ID), after)
        for invalid in (after, manifest(icon=0x7f080001), manifest(round_icon=True), before[:-1]):
            with self.assertRaises(ValueError):
                adaptive.wrap_manifest(invalid)

    def test_changed_type_layout_package_and_qualifier_are_rejected(self):
        for offset, value in ((8, 2),):
            bad = bytearray(table())
            struct.pack_into('<I', bad, offset, value)
            with self.assertRaises(ValueError):
                adaptive.wrap_resource_table(bad, table(True))
        tiny = table(True)
        wrapper = [c for k, c in adaptive.package_parts(tiny)[2] if k == 0x201][0]
        bad_wrapper = bytearray(wrapper)
        bad_wrapper[20 + 8] = 1  # Unexpected locale/configuration field.
        with self.assertRaises(ValueError):
            adaptive.wrap_resource_table(table(), tiny.replace(wrapper, bytes(bad_wrapper)))
        bad_wrapper = bytearray(wrapper)
        bad_wrapper[9] = 1  # Sparse encoding is not audited here.
        with self.assertRaises(ValueError):
            adaptive.wrap_resource_table(table(), tiny.replace(wrapper, bytes(bad_wrapper)))

    def test_xml_matches_old_adaptive_structure_and_original_artwork(self):
        new = ET.parse(adaptive.TEMPLATE / 'res/mipmap-anydpi-v26/flourite_ic_launcher.xml').getroot()
        old = ET.parse(adaptive.ROOT / 'overlay/MiuiCameraOverlayFlourite/res/mipmap-anydpi-v26/etk_ic_launcher.xml').getroot()
        attr = '{http://schemas.android.com/apk/res/android}drawable'
        self.assertEqual(new.tag, 'adaptive-icon')
        self.assertEqual([x.tag for x in new], [x.tag for x in old])
        self.assertEqual(new.find('background').get(attr), old.find('background').get(attr))
        self.assertEqual(new.find('foreground').get(attr), '@mipmap/fja')
        for _, _, density, _, expected in adaptive.ICONS:
            path = adaptive.ASSETS / f'mipmap-{density}/flourite_camera_foreground.png'
            self.assertEqual(adaptive.checksum(path.read_bytes()), expected)


if __name__ == '__main__':
    unittest.main()
