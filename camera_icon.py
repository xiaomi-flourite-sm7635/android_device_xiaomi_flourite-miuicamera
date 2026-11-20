# SPDX-License-Identifier: Apache-2.0
"""Embed the existing lens artwork in the pinned 6.8 APK, without an RRO.

Only three icon file paths in the global resource string pool are changed.
String lengths/indices, package/type/entry chunks, IDs and configurations stay
intact. PNG payloads are the original artwork, not regenerated images.
"""
import copy
import hashlib
from pathlib import Path
import re
import struct
import tempfile
import zipfile

from camera_manifest import chunks, length, strings

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'overlay/MiuiCameraOverlayFlourite/res'
TABLE_SHA256 = 'ccf9f0cca4259a9f64039782d9f834ed406dfe83cfafdad3b2904f29beedab69'
ICONS = (
    ('res/znu.webp', 'res/znu_.png', 'xhdpi',
     '78af96b4b3d77d94a7d991c6676a86e1cc7991cc3a64b3153075530c1a075f9b',
     'ca3744dcbdc7fb076f054e882ee98a59d3665d217bd9bb1e92c4d6a9352ea2ee'),
    ('res/Mc7.webp', 'res/Mc7_.png', 'xxhdpi',
     '563f80e7629f7e22bb910f34063eced8bf3793b81a5540c7d295604d148abfc9',
     'db847a258707429785ae99d8b46d0cd9762f0ef03ed736e4c4c906c5cc620cf0'),
    ('res/9eM.webp', 'res/9eM_.png', 'xxxhdpi',
     '83a6c37988b3040da787182d933249298d0229a14cac88d23b97d78e20d4ca94',
     'e66d373a07336b510cfa6107aa45cc8af1a0bd795ebbe921680645bee7199896'),
)
PATHS = {old: new for old, new, *_ in ICONS}


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def signature_entry(name):
    """Old v1 signing metadata must not survive a new unsigned build input."""
    return re.fullmatch(r'META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))', name, re.I) is not None


def replace_paths(table, paths):
    """Length-preserving edits to selected strings; never rebuild the table."""
    if len(table) < 12 or struct.unpack_from('<HHII', table) != (2, 12, len(table), 1):
        raise ValueError('Expected one complete APK resource package')
    pieces = list(chunks(table, start=12))
    if not pieces or pieces[0][0] != 1 or sum(kind == 1 for kind, _ in pieces) != 1:
        raise ValueError('Expected one leading global resource string pool')
    pool = pieces[0][1]
    kind, header, size, count, styles, flags, start, style_start = struct.unpack_from('<HHIIIIII', pool)
    if header != 28 or size != len(pool) or flags & 1 or not flags & 0x100:
        raise ValueError('Unsupported global resource string pool')
    names = strings(pool)
    patched = bytearray(pool)
    for old, new in paths.items():
        if names.count(old) != 1 or new in names:
            raise ValueError('Unknown or already patched launcher path: ' + old)
        index = names.index(old)
        offset = start + struct.unpack_from('<I', pool, header + 4 * index)[0]
        chars, offset = length(pool, offset, True)
        width, offset = length(pool, offset, True)
        before, after = old.encode('utf-8'), new.encode('utf-8')
        if (chars != len(old) or chars != len(new) or width != len(before)
                or width != len(after) or pool[offset:offset + width] != before
                or pool[offset + width] != 0):
            raise ValueError('Launcher paths must retain their encoded lengths')
        patched[offset:offset + width] = after
    expected = [paths.get(name, name) for name in names]
    if strings(patched) != expected:
        raise ValueError('An unrelated resource string changed')
    if patched[:start] != pool[:start] or (style_start and patched[style_start:] != pool[style_start:]):
        raise ValueError('Resource indices, style data or offsets changed')
    result = table[:12] + bytes(patched) + b''.join(data for _, data in pieces[1:])
    if len(result) != len(table):
        raise ValueError('Resource table size changed')
    return result


def embed_icon(source, output, assets=ASSETS):
    """Publish a new unsigned APK only after all non-icon entries match."""
    source, output, assets = Path(source), Path(output), Path(assets)
    if output.exists():
        raise FileExistsError('Preserve the existing output: ' + str(output))
    with zipfile.ZipFile(source) as original:
        names = original.namelist()
        if len(names) != len(set(names)) or original.testzip():
            raise ValueError('Invalid or duplicate APK entries')
        removed_signatures = [name for name in names if signature_entry(name)]
        table = original.read('resources.arsc')
        if checksum(table) != TABLE_SHA256:
            raise ValueError('Unpinned 6.8 resource table')
        resource_table = replace_paths(table, PATHS)
        payloads = {}
        for old, new, density, original_hash, artwork_hash in ICONS:
            if new in names or checksum(original.read(old)) != original_hash:
                raise ValueError('Unpinned or already changed launcher bitmap: ' + old)
            artwork = (assets / f'mipmap-{density}/flourite_camera_foreground.png').read_bytes()
            if not artwork.startswith(b'\x89PNG\r\n\x1a\n') or checksum(artwork) != artwork_hash:
                raise ValueError('Changed custom lens artwork: ' + density)
            payloads[old] = artwork
        with tempfile.TemporaryDirectory(prefix='.camera-icon-', dir=output.parent) as temporary:
            candidate = Path(temporary) / 'MiuiCamera.apk'
            with zipfile.ZipFile(candidate, 'w') as result:
                for entry in original.infolist():
                    if signature_entry(entry.filename):
                        continue
                    info = copy.copy(entry)
                    info.filename = info.orig_filename = PATHS.get(entry.filename, entry.filename)
                    contents = (resource_table if entry.filename == 'resources.arsc'
                                else payloads.get(entry.filename))
                    if contents is None:
                        contents = original.read(entry)
                    result.writestr(info, contents)
            with zipfile.ZipFile(candidate) as result:
                if result.testzip() or result.namelist() != [PATHS.get(name, name) for name in names
                                                           if not signature_entry(name)]:
                    raise ValueError('Invalid icon-only output archive')
                unchanged = 0
                for name in names:
                    if name not in (*PATHS, 'resources.arsc') and not signature_entry(name):
                        if original.read(name) != result.read(name):
                            raise ValueError('Non-icon payload changed: ' + name)
                        unchanged += 1
            # Hard-link publication cannot overwrite an existing output after validation.
            output.hardlink_to(candidate)
    return {'resource_id': '0x7f110000', 'resource_name': 'mipmap/fja',
            'mode': 'embedded_original_pngs', 'runtime_overlay_required': False,
            'resource_indices_ids_and_configurations': 'unchanged',
            'all_other_entries_unchanged': unchanged,
            'removed_stale_signatures': removed_signatures,
            'resource_table_before_sha256': checksum(table),
            'resource_table_after_sha256': checksum(resource_table),
            'entries': [{'old': old, 'new': new, 'density': density, 'sha256': artwork_hash}
                        for old, new, density, _, artwork_hash in ICONS]}
