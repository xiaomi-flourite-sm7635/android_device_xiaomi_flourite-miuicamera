#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Stage a verified unsigned experimental candidate in the MiCamera vendor.

Never installs, builds a ROM, modifies its product selection or touches main
vendor/HAL files. Existing different payloads are never overwritten.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile

PART_SIZE = 64 * 1024 * 1024


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def stage(apk, report_path, vendor, edition='ai'):
    if edition not in ('ai', 'leica'):
        raise ValueError('Unknown experimental camera edition')
    folder = 'experimental' if edition == 'ai' else 'experimental-leica'
    stem = f'MiuiCamera-{edition}.apk'
    vendor = vendor.resolve()
    if (vendor.name != 'flourite-miuicamera' or vendor.parent.name != 'xiaomi'
            or vendor.parent.parent.name != 'vendor'
            or not (vendor / folder / 'Android.bp').is_file()):
        raise ValueError('Target must be the prepared vendor/xiaomi/flourite-miuicamera')
    report = json.loads(report_path.read_text())
    checksum = digest(apk)
    if (report.get('output_sha256') != checksum
            or report.get('version') != '6.8.002230.0'
            or report.get(f'experimental_{edition}', {}).get('enabled') is not True
            or report.get(f'experimental_{edition}', {}).get('native_libraries_hal_and_capabilities') != 'unchanged'):
        raise ValueError('Expected a hash-matched opt-in experimental build report')
    if edition == 'leica' and (report.get('experimental_ai', {}).get('enabled') is not False
            or report.get('experimental_leica', {}).get('cloud_ai_enabled') is not False):
        raise ValueError('The local Leica edition must explicitly disable cloud AI')
    icon = report.get('launcher_icon', {})
    legacy_icon = (icon.get('mode') == 'embedded_original_pngs'
                   and icon.get('resource_id') == '0x7f110000'
                   and icon.get('resource_indices_ids_and_configurations') == 'unchanged')
    adaptive_icon = (icon.get('mode') == 'embedded_adaptive_icon'
                     and icon.get('resource_id') == '0x7f110001'
                     and icon.get('foreground_resource_id') == '0x7f110000'
                     and icon.get('original_foreground_pngs_unchanged') is True
                     and icon.get('resource_indices_ids_and_configurations') ==
                         'existing_unchanged_one_adaptive_entry_added'
                     and icon.get('manifest_change') == 'application icon reference only'
                     and icon.get('wrapper_path') == 'res/mipmap-anydpi-v26/flourite_ic_launcher.xml')
    if edition == 'leica' and (not (legacy_icon or adaptive_icon)
                              or icon.get('runtime_overlay_required') is not False):
        raise ValueError('The local Leica edition requires the embedded custom icon')
    with zipfile.ZipFile(apk) as archive:
        if archive.testzip() or 'classes11.dex' not in archive.namelist():
            raise ValueError('Invalid candidate ZIP or missing processing adapter')
        if adaptive_icon and icon['wrapper_path'] not in archive.namelist():
            raise ValueError('Missing embedded adaptive icon wrapper')
    if not 2 * PART_SIZE < apk.stat().st_size <= 3 * PART_SIZE:
        raise ValueError('Re-audit candidate size/three-part build rule')
    destination = vendor / folder / 'proprietary'
    if destination.exists():
        previous = json.loads((destination / 'provenance.json').read_text())
        parts = [destination / f'{stem}.part{i:02d}' for i in range(3)]
        whole = hashlib.sha256()
        for part in parts:
            with part.open('rb') as stream:
                while data := stream.read(1024 * 1024):
                    whole.update(data)
        if previous.get('apk_sha256') != checksum or whole.hexdigest() != checksum:
            raise FileExistsError('Different existing experimental payload; preserve it before staging a new one')
        return previous
    # Build binary payload in a fresh directory; publish only after every hash
    # passes. Temporary cleanup is limited to our own newly created directory.
    with tempfile.TemporaryDirectory(prefix='.stage-', dir=vendor / folder) as temporary:
        work = Path(temporary)
        parts = []
        whole = hashlib.sha256()
        with apk.open('rb') as source:
            for index in range(3):
                data = source.read(PART_SIZE)
                if not data:
                    raise ValueError('Unexpected empty APK part')
                name = f'{stem}.part{index:02d}'
                (work / name).write_bytes(data)
                whole.update(data)
                parts.append({'file': name, 'size': len(data),
                              'sha256': hashlib.sha256(data).hexdigest()})
            if source.read(1) or whole.hexdigest() != checksum:
                raise ValueError('Candidate changed while staging')
        provenance = {'version': report['version'], 'apk_sha256': checksum,
                      'parts': parts, f'experimental_{edition}': report[f'experimental_{edition}'],
                      'external_native_baseline': report['native_baseline'],
                      'donor_sha256': report['donor_sha256'],
                      'phone_tested': False, 'hal_blobs_imported': [],
                      'source_report': str(report_path.resolve())}
        if edition == 'leica':
            provenance['launcher_icon'] = icon
            for name in ('revision', 'base_camera_revision', 'known_issues', 'cn_telephoto_routing'):
                if name in report:
                    provenance[name] = report[name]
        (work / 'provenance.json').write_text(json.dumps(provenance, indent=2) + '\n')
        work.rename(destination)
    return provenance


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apk', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--vendor', type=Path, required=True)
    parser.add_argument('--edition', choices=('ai', 'leica'), default='ai')
    args = parser.parse_args()
    print(json.dumps(stage(args.apk, args.report, args.vendor, args.edition), indent=2))
