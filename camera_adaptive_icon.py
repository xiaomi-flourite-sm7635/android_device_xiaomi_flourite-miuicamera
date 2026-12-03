# SPDX-License-Identifier: Apache-2.0
"""Append a launcher-only adaptive wrapper; never relink the donor resources.

The original PNGs are 108dp adaptive foregrounds, not complete legacy icons.
Keep their bytes and all old resource IDs/configurations. Compile only a tiny
wrapper template, then append its one resource to the pinned existing table.
"""
import copy
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import zipfile

from camera_icon import ASSETS, ICONS, checksum, signature_entry
from camera_manifest import chunks, strings

ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / 'compat/launcher'
FOREGROUND_ID = 0x7f110000
LAUNCHER_ID = 0x7f110001
WRAPPER_PATH = 'res/mipmap-anydpi-v26/flourite_ic_launcher.xml'
PNG_TABLE_SHA256 = '701c2b1d33285833bd0258ec9950297d2817ecb0ea1412007cdde807c7f4be8e'


def append_resource_string(pool, value):
    """Append an unstyled UTF-8 string, preserving every old index and span."""
    kind, header, size, count, styles, flags, start, style_start = struct.unpack_from('<HHIIIIII', pool)
    if (kind != 1 or header != 28 or size != len(pool) or flags != 0x100
            or start < header + (count + styles) * 4
            or bool(styles) != bool(style_start) or value in strings(pool)):
        raise ValueError('Unsupported or already expanded resource string pool')
    encoded = value.encode('utf-8')
    if len(value) >= 128 or len(encoded) >= 128:
        raise ValueError('Unexpected launcher resource string length')
    end = style_start if styles else size
    if end < start or end > size:
        raise ValueError('Invalid resource string/style data boundary')
    text = pool[start:end]
    appended = text + bytes((len(value), len(encoded))) + encoded + b'\0'
    appended += b'\0' * (-len(appended) % 4)
    new_start = start + 4
    new_styles = new_start + len(appended) if styles else 0
    spans = pool[end:] if styles else b''
    output = (struct.pack('<HHIIIIII', kind, header, new_start + len(appended) + len(spans),
                          count + 1, styles, flags, new_start, new_styles)
              + pool[header:header + count * 4] + struct.pack('<I', len(text))
              + pool[header + count * 4:start] + appended + spans)
    if strings(output) != strings(pool) + [value] or (styles and output[new_styles:] != spans):
        raise ValueError('Existing string indices or style spans changed')
    return output


def package_parts(table):
    if struct.unpack_from('<HHII', table) != (2, 12, len(table), 1):
        raise ValueError('Expected one complete app resource package')
    top = list(chunks(table, 12))
    if [kind for kind, _ in top] != [1, 0x200]:
        raise ValueError('Unexpected resource table layout')
    package = top[1][1]
    if struct.unpack_from('<HHII', package) != (0x200, 288, len(package), 0x7f):
        raise ValueError('Unexpected app package header')
    if struct.unpack_from('<I', package, 284)[0]:
        raise ValueError('Unexpected resource type ID offset')
    return top[0][1], package, list(chunks(package, 288))


def simple_entry(chunk, index):
    """Read an audited dense, non-compact ResTable_type entry."""
    kind, header, size = struct.unpack_from('<HHI', chunk)
    count, start = struct.unpack_from('<II', chunk, 12)
    if (kind != 0x201 or size != len(chunk) or chunk[8:12] != b'\x11\0\0\0'
            or count != 2 or start != header + count * 4 or index >= count):
        raise ValueError('Unsupported launcher resource type layout')
    offsets = struct.unpack_from('<II', chunk, header)
    if offsets[0] != 0xffffffff or offsets[1] == 0xffffffff:
        raise ValueError('Wrapper must define only the new entry')
    pos = start + offsets[index]
    if pos + 16 != len(chunk) or struct.unpack_from('<HH', chunk, pos) != (8, 0):
        raise ValueError('Expected one simple non-compact launcher entry')
    if struct.unpack_from('<HBB', chunk, pos + 8) != (8, 0, 3):
        raise ValueError('Launcher value is not a resource file string')
    return pos


def wrap_resource_table(table, template):
    pool, package, parts = package_parts(table)
    tiny_pool, tiny_package, tiny_parts = package_parts(template)
    keys_offset = struct.unpack_from('<I', package, 276)[0]
    type_offset = struct.unpack_from('<I', package, 268)[0]
    tiny_keys_offset = struct.unpack_from('<I', tiny_package, 276)[0]
    offsets, offset = {}, 288
    for i, (_, chunk) in enumerate(parts):
        offsets[offset] = i
        offset += len(chunk)
    if keys_offset not in offsets or type_offset not in offsets:
        raise ValueError('Invalid original package string pool offsets')
    key_index, type_index = offsets[keys_offset], offsets[type_offset]
    if key_index == type_index or parts[key_index][0] != 1 or parts[type_index][0] != 1:
        raise ValueError('Invalid original key/type pools')
    keys = parts[key_index][1]
    tiny_keys = tiny_package[tiny_keys_offset:]
    tiny_keys = tiny_keys[:struct.unpack_from('<I', tiny_keys, 4)[0]]
    if 'flourite_ic_launcher' in strings(keys):
        raise ValueError('Adaptive launcher already added')
    specs = [i for i, (k, c) in enumerate(parts) if k == 0x202 and c[8] == 17]
    originals = [i for i, (k, c) in enumerate(parts) if k == 0x201 and c[8] == 17]
    wrappers = [c for k, c in tiny_parts if k == 0x201 and c[8] == 17
                and struct.unpack_from('<H', c, 34)[0] == 0xfffe]
    tiny_specs = [c for k, c in tiny_parts if k == 0x202 and c[8] == 17]
    if len(specs) != 1 or len(originals) != 3 or len(wrappers) != 1 or len(tiny_specs) != 1:
        raise ValueError('Unexpected mipmap resource topology')
    original_spec, tiny_spec = parts[specs[0]][1], tiny_specs[0]
    if (len(original_spec) != 20 or struct.unpack_from('<I', original_spec, 12)[0] != 1
            or len(tiny_spec) != 24 or struct.unpack_from('<I', tiny_spec, 12)[0] != 2):
        raise ValueError('Expected exactly one old and one new mipmap entry')
    wrapped = bytearray(wrappers[0])
    pos = simple_entry(wrapped, 1)
    if strings(tiny_keys)[struct.unpack_from('<I', wrapped, pos + 4)[0]] != 'flourite_ic_launcher':
        raise ValueError('Wrong wrapper resource key')
    if strings(tiny_pool)[struct.unpack_from('<I', wrapped, pos + 12)[0]] != WRAPPER_PATH:
        raise ValueError('Wrong compiled wrapper file path')
    # Configuration is anydpi-v26, with no unexpected product/locale qualifiers.
    config = wrapped[20:struct.unpack_from('<H', wrapped, 2)[0]]
    expected_config = bytearray(64)
    struct.pack_into('<I', expected_config, 0, 64)
    struct.pack_into('<H', expected_config, 14, 0xfffe)
    struct.pack_into('<H', expected_config, 24, 26)
    if config != expected_config:
        raise ValueError('Wrapper is not an anydpi-v26 resource')
    struct.pack_into('<I', wrapped, pos + 4, len(strings(keys)))
    struct.pack_into('<I', wrapped, pos + 12, len(strings(pool)))
    spec = bytearray(original_spec)
    struct.pack_into('<I', spec, 4, 24)
    struct.pack_into('<H', spec, 10, len(originals) + 1)
    struct.pack_into('<I', spec, 12, 2)
    spec.extend(tiny_spec[20:24])
    replacements = {
        key_index: append_resource_string(keys, 'flourite_ic_launcher'),
        specs[0]: bytes(spec),
    }
    header = bytearray(package[:288])
    body, offset = [], 288
    for i, (_, old) in enumerate(parts):
        if i == key_index:
            struct.pack_into('<I', header, 276, offset)
        if i == type_index:
            struct.pack_into('<I', header, 268, offset)
        new = replacements.get(i, old)
        body.append(new)
        offset += len(new)
        if i == originals[-1]:
            body.append(bytes(wrapped))
            offset += len(wrapped)
    struct.pack_into('<I', header, 4, offset)
    new_package = bytes(header) + b''.join(body)
    new_pool = append_resource_string(pool, WRAPPER_PATH)
    return struct.pack('<HHII', 2, 12, 12 + len(new_pool) + len(new_package), 1) + new_pool + new_package


def wrap_manifest(manifest):
    if struct.unpack_from('<HHI', manifest) != (3, 8, len(manifest)):
        raise ValueError('Expected a complete Android binary manifest')
    parts = list(chunks(manifest))
    pools = [c for k, c in parts if k == 1]
    if len(pools) != 1:
        raise ValueError('Expected one manifest string pool')
    names = strings(pools[0])
    patched, count = [], 0
    for kind, original in parts:
        chunk = bytearray(original)
        if kind == 0x102 and names[struct.unpack_from('<I', chunk, 20)[0]] == 'application':
            start, width, entries = struct.unpack_from('<HHH', chunk, 24)
            if width != 20 or 16 + start + width * entries != len(chunk):
                raise ValueError('Unsupported application attribute layout')
            for i in range(entries):
                pos = 16 + start + width * i
                ns, name, raw, size, zero, value_type, value = struct.unpack_from('<IIIHBBI', chunk, pos)
                if names[name] == 'icon':
                    if (names[ns] != 'http://schemas.android.com/apk/res/android'
                            or size != 8 or zero or value_type != 1 or value != FOREGROUND_ID):
                        raise ValueError('Unexpected application icon reference')
                    struct.pack_into('<I', chunk, pos + 16, LAUNCHER_ID)
                    count += 1
                elif names[name] == 'roundIcon':
                    raise ValueError('Re-audit the unexpected round icon override')
        patched.append(bytes(chunk))
    if count != 1:
        raise ValueError('Expected one application launcher icon')
    return manifest[:8] + b''.join(patched)


def compile_wrapper(android, work):
    android, work = Path(android), Path(work)
    work.mkdir()  # Fresh output only; never overwrite another build.
    aapt = android / 'out/host/linux-x86/bin/aapt2'
    sdk = android / 'prebuilts/sdk/36/public/android.jar'
    shutil.copytree(TEMPLATE / 'res', work / 'res')
    for _, _, density, _, expected in ICONS:
        source = ASSETS / f'mipmap-{density}/flourite_camera_foreground.png'
        if checksum(source.read_bytes()) != expected:
            raise ValueError('Original adaptive foreground artwork changed')
        target = work / f'res/mipmap-{density}/fja.png'
        target.parent.mkdir()
        shutil.copyfile(source, target)
    for args in (
        [aapt, 'compile', '--dir', work / 'res', '-o', work / 'compiled.zip'],
        [aapt, 'link', '-o', work / 'wrapper.apk', '--manifest', TEMPLATE / 'AndroidManifest.xml',
         '-I', sdk, '--stable-ids', TEMPLATE / 'stable-ids.txt', '--no-auto-version',
         '--no-resource-deduping', work / 'compiled.zip'],
    ):
        subprocess.run([str(x) for x in args], check=True)
    return work / 'wrapper.apk'


def embed_adaptive_icon(source, output, android, work):
    source, output = Path(source), Path(output)
    if output.exists():
        raise FileExistsError('Preserve the existing output: ' + str(output))
    wrapper = compile_wrapper(android, work)
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(wrapper) as tiny:
        if old.testzip() or tiny.testzip() or len(old.namelist()) != len(set(old.namelist())):
            raise ValueError('Invalid input APK')
        if checksum(old.read('resources.arsc')) != PNG_TABLE_SHA256 or WRAPPER_PATH in old.namelist():
            raise ValueError('Expected the pinned embedded-PNG resource table')
        for _, name, _, _, expected in ICONS:
            if checksum(old.read(name)) != expected:
                raise ValueError('Embedded adaptive foreground artwork changed')
        table = wrap_resource_table(old.read('resources.arsc'), tiny.read('resources.arsc'))
        manifest = wrap_manifest(old.read('AndroidManifest.xml'))
        with tempfile.TemporaryDirectory(prefix='.adaptive-icon-', dir=output.parent) as temp:
            candidate = Path(temp) / 'camera.apk'
            with zipfile.ZipFile(candidate, 'w') as new:
                for entry in old.infolist():
                    if signature_entry(entry.filename):
                        continue
                    data = (table if entry.filename == 'resources.arsc' else
                            manifest if entry.filename == 'AndroidManifest.xml' else old.read(entry))
                    new.writestr(copy.copy(entry), data)
                new.writestr(WRAPPER_PATH, tiny.read(WRAPPER_PATH), compress_type=zipfile.ZIP_DEFLATED)
            with zipfile.ZipFile(candidate) as new:
                if new.testzip() or set(new.namelist()) != (
                        {n for n in old.namelist() if not signature_entry(n)} | {WRAPPER_PATH}):
                    raise ValueError('Unexpected adaptive icon APK entries')
                for name in old.namelist():
                    if name not in ('resources.arsc', 'AndroidManifest.xml') and not signature_entry(name):
                        if old.read(name) != new.read(name):
                            raise ValueError('Non-launcher payload changed: ' + name)
            output.hardlink_to(candidate)
    return {
        'mode': 'embedded_adaptive_icon', 'resource_id': hex(LAUNCHER_ID),
        'resource_name': 'mipmap/flourite_ic_launcher', 'foreground_resource_id': hex(FOREGROUND_ID),
        'runtime_overlay_required': False,
        'resource_indices_ids_and_configurations': 'existing_unchanged_one_adaptive_entry_added',
        'original_foreground_pngs_unchanged': True, 'background': '@android:color/white',
        'wrapper_path': WRAPPER_PATH, 'manifest_change': 'application icon reference only',
        'all_dex_native_libraries_and_other_entries_unchanged': True,
        'input_sha256': checksum(source.read_bytes()), 'output_sha256': checksum(output.read_bytes()),
    }
