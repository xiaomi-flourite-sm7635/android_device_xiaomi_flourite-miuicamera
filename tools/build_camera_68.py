#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build an isolated 6.8 candidate. Never installs, flashes, or changes vendor.

Both input APKs are pinned. All decoded inputs are made afresh from those APKs.
Only DEX 1/3/8 are assembled. The adaptive launcher wrapper adds one resource
and changes the application icon reference; existing resource values and all
native libs are retained. The ROM uses the staged payload, with6.7 for rollback.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import camera_68 as port
from camera_68_leica import enable_leica_modes
from camera_68_focus import fix_fastshot_focus
from camera_68_night import port_stock_night_session_style
from camera_68_telephoto import port_cn_telephoto
from camera_apk_fixup import append_processing_service, processing_dex_name
from camera_manifest import SERVICE, chunks, strings
from camera_icon import embed_icon, PATHS as ICON_PATHS, signature_entry
from camera_adaptive_icon import embed_adaptive_icon, WRAPPER_PATH


def run(command):
    subprocess.run([str(x) for x in command], check=True)


def smali_inventory(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for folder in root.glob('smali*') for p in folder.rglob('*.smali')}


def verify_jni_abi(stage, reference):
    """Keep the named DTO/JNI interface used by the existing Flourite libraries.

    This is a static compatibility check, NOT a native processing runtime test.
    """
    hosts = ('MiaNodeJNI', 'MiCamAlgoInterfaceJNI', 'FrameData', 'BufferFormat',
             'PreProcessData', 'TaskSession', 'GraphDescriptorBean')
    checked = {}
    for name in hosts:
        old_path, = reference.glob(f'smali*/com/xiaomi/engine/{name}.smali')
        new_path, = stage.glob(f'smali*/com/xiaomi/engine/{name}.smali')
        old = port.methods(old_path.read_text())
        new = port.methods(new_path.read_text())
        # Native-reflected names are retained by R8; synthetic/obfuscated short
        # helpers and static initializers are not JNI ABI requirements.
        named = [sig for sig in old if not sig.startswith(('<clinit>', 'lambda$'))
                 and len(sig.split('(', 1)[0]) > 1]
        missing = set(named) - set(new)
        if missing:
            raise ValueError(f'Changed named JNI/DTO ABI in {name}: {sorted(missing)}')
        checked[name] = len(named)
    return checked


def verify_capture_consumers(stage, reference):
    """Pin the actual MIVI setters and topology consumers behind new overrides."""
    old_wrapper = port.methods((reference / 'smali_classes4/Te/b.smali').read_text())
    new_wrapper = port.methods((stage / 'smali_classes3/Pe/b.smali').read_text())
    old_app = (reference / 'smali/com/android/camera/CameraAppImpl.smali').read_text()
    new_app = (stage / 'smali/com/android/camera/CameraAppImpl.smali').read_text()
    for setter, old_wrap, old_sig, new_wrap, new_sig in (
        ('setSupportMIVI3OutputJpeg', 'k2()Z', 'w8()Z', 'u2()Z', 'y5()Z'),
        ('setSupportInfinityQuickSnapshot', 'h2()Z', 's8()Z', 'r2()Z', 'v5()Z'),
    ):
        for wrapper, app, wrapper_class, common, wrap, sig in (
            (old_wrapper, old_app, 'Te/b', port.OLD_COMMON, old_wrap, old_sig),
            (new_wrapper, new_app, 'Pe/b', port.COMMON, new_wrap, new_sig),
        ):
            if f'L{common};->{sig}' not in wrapper[wrap]:
                raise ValueError(f'Re-audit {setter} profile delegate')
            # The previous call producing the argument must still be this
            # wrapper, with only move-result intervening (not a different flag).
            pattern = (rf'invoke-virtual \{{[^}}]+\}}, L{wrapper_class};->{re.escape(wrap)}'
                       r'\s+move-result [vp]\d+\s+'
                       rf'invoke-virtual \{{[^}}]+\}}, Lcom/xiaomi/camera/mivi/MIVISDKConfig;->{setter}\(Z\)')
            if len(re.findall(pattern, app)) != 1:
                raise ValueError(f'Re-audit application init for {setter}')
    # AIDL is a direct Common delegate, not the obfuscated wrapper's q2().
    # r4 incorrectly forced HIDL although the reference Flourite override and
    # the ROM's existing VINTF manifest both select AIDL BGService.
    for app, common, sig in ((old_app, port.OLD_COMMON, 'Z3()Z'),
                              (new_app, port.COMMON, 'q2()Z')):
        pattern = (rf'invoke-virtual \{{[^}}]+\}}, L{common};->{re.escape(sig)}'
                   r'\s+move-result [vp]\d+\s+'
                   r'invoke-virtual \{[^}]+\}, Lcom/xiaomi/camera/mivi/MIVISDKConfig;->setSupportAidlBGService\(Z\)')
        if len(re.findall(pattern, app)) != 1:
            raise ValueError('Re-audit application init for AIDL BGService')
    for wrapper, common, sig in ((old_wrapper, port.OLD_COMMON, 'N1()I'),
                                  (new_wrapper, port.COMMON, 'b1()I')):
        if f'L{common};->{sig}' not in wrapper['<clinit>()V']:
            raise ValueError('Re-audit rear zoom topology init')
    verify_quickshot_consumers(stage, reference)
    return port.verify_capture_regressions(stage, reference)


def verify_quickshot_consumers(stage, reference):
    """Pin the missing policy to both named consumers, not equal constants.

    The working 6.7 rear log writes isQuickSnapshot=false; r5 omits the tag.
    This proves a port discrepancy, not that it caused the native assertion.
    Keep the actual HAL capability check and runtime boolean untouched.
    """
    for root, common, sig, camera, method in (
        (reference, port.OLD_COMMON, 'U6()Z', 'smali_classes4/n9/G0.smali',
         'H1(ILandroid/hardware/camera2/CaptureRequest$Builder;)V'),
        (stage, port.COMMON, 'p4()Z', 'smali_classes3/l9/C0.smali',
         'F1(ILandroid/hardware/camera2/CaptureRequest$Builder;)V'),
    ):
        capture = port.methods((root / camera).read_text())[method]
        module = port.methods((root / 'smali/com/android/camera/module/Camera2Module.smali').read_text())
        delegate = f'L{common};->{sig}'
        if capture.count(delegate) != 1 or delegate not in module['isMfnrNeeded()Z']:
            raise ValueError('Re-audit mix quickshot policy consumers')
        # Pin the local guard-to-tag-write block. Never force its value true,
        # remove the HAL tag availability check, or patch capture algorithms.
        start = capture.index(delegate)
        tail = capture[start:]
        if not re.search(r'move-result ([vp]\d+)\s+if-eqz \1, :cond_\w+', tail):
            raise ValueError('Re-audit mix quickshot policy guard')
        if ('quickshot | applyMixQuickShot -> set isQuickSnapshot tag: ' not in tail
                or 'Ljava/lang/Boolean;->valueOf(Z)' not in tail
                or '->f(Landroid/hardware/camera2/CaptureRequest$Builder;' not in tail):
            raise ValueError('Re-audit isQuickSnapshot request writer')


def verify_aidl_bg_abi(stage, reference):
    """Check the existing BGService wire ABI; never import a donor vendor HAL.

    Named interfaces and parcelable read/write code are identical in these
    pinned APKs. Stub transaction IDs must also match; R8 helper names in the
    stub implementation can legitimately differ between APK versions.
    """
    checked = {}
    for name in ('IBGService', 'IEventCallback', 'CallbackData', 'Image'):
        relative = f'vendor/xiaomi/hardware/aidlbgservice/{name}.smali'
        old_path, = reference.glob('smali*/' + relative)
        new_path, = stage.glob('smali*/' + relative)
        if old_path.read_bytes() != new_path.read_bytes():
            raise ValueError(f'Re-audit AIDL BGService wire ABI: {name}')
        checked[name] = 'identical interface/parcelable code'
    for name in ('IBGService', 'IEventCallback'):
        relative = f'vendor/xiaomi/hardware/aidlbgservice/{name}$Stub.smali'
        old_path, = reference.glob('smali*/' + relative)
        new_path, = stage.glob('smali*/' + relative)
        fields = r'(?m)^\.field static final TRANSACTION_([^\n]+)$'
        before = sorted(re.findall(fields, old_path.read_text()))
        after = sorted(re.findall(fields, new_path.read_text()))
        if not before or before != after:
            raise ValueError(f'Re-audit AIDL BGService transactions: {name}')
        checked[name + ' transactions'] = len(after)
    return checked


def build(args):
    port.verify_apk(args.donor, port.SHA256)
    port.verify_apk(args.reference, port.REFERENCE_SHA256)
    # Refuse to overwrite a prior candidate, backup, or existing checkout.
    args.work.mkdir(parents=True, exist_ok=False)
    android = args.android_root.resolve()
    java = android / 'prebuilts/jdk/jdk21/linux-x86/bin/java'
    extract_tools = android / 'prebuilts/extract-tools/common'
    apktool = extract_tools / 'apktool/apktool.jar'
    smali = extract_tools / 'smali/smali.jar'
    stage, reference = args.work / 'app68', args.work / 'reference67'
    for apk, decoded in ((args.donor, stage), (args.reference, reference)):
        run([java, '-jar', apktool, 'd', '-r', apk, '-o', decoded])
    jni_abi = verify_jni_abi(stage, reference)
    aidl_abi = verify_aidl_bg_abi(stage, reference)
    before = smali_inventory(stage)
    signatures = port.write_profiles(stage, reference)
    shutil.copyfile(ROOT / 'compat/FlouriteHelpers.smali',
                    stage / 'smali_classes3/com/mi/device/FlouriteHelpers.smali')
    port.select_flourite(stage)
    port.port_aosp(stage)
    port.port_leica_ui(stage)
    port.port_id_photo_hdr_ui(stage)
    port.port_stock_main_session_style(stage)
    ai_report = {'enabled': False}
    leica_report = enable_leica_modes(stage) if args.enable_leica_modes else {'enabled': False}
    if args.enable_leica_modes:
        signatures['Flourite_pro'] += leica_report['profile_flags_added']
    focus_report = fix_fastshot_focus(stage) if args.enable_leica_modes else {'enabled': False}
    night_report = port_stock_night_session_style(stage) if args.enable_leica_modes else {'enabled': False}
    telephoto_report = port_cn_telephoto(stage) if args.enable_cn_telephoto else {'enabled': False}
    capture_regressions = verify_capture_consumers(stage, reference)
    after = smali_inventory(stage)
    modified = sorted(name for name in before.keys() | after.keys()
                      if before.get(name) != after.get(name))
    expected = ['smali/E1/D3.smali', 'smali/E1/N3.smali', 'smali/u2/u.smali',
                'smali/y3/a.smali',
                f'smali_classes3/{port.NOTE}.smali', 'smali_classes3/Pe/d.smali',
                'smali_classes3/Pe/b.smali', 'smali_classes3/l9/g.smali',
                'smali_classes8/com/xiaomi/camera/mivi/MIVICaptureManager.smali',
                'smali_classes8/com/xiaomi/camera/mivi/qcom/MockCameraImageReceiver.smali']
    expected += [f'smali_classes3/com/mi/device/{name}.smali'
                 for name in ('Flourite', 'Flourite_pro', 'Flourite_pre', 'FlouriteHelpers')]
    if args.enable_leica_modes:
        expected += ['smali/B2/c.smali', 'smali/T3/c.smali', 'smali/com/android/camera/module/Camera2Module.smali',
                     'smali/com/android/camera/features/mode/street/c.smali',
                     'smali_classes3/com/mi/device/FlouriteLeicaCompat.smali']
        expected += focus_report['changed_code_files']
    if args.enable_cn_telephoto:
        expected += telephoto_report['changed_code_files']
    if modified != sorted(set(expected)):
        raise ValueError(f'Unexpected changed code files: {set(modified) ^ set(expected)}')

    # Assert inheritance/access validity against the actual donor ABI.
    parent = port.methods((stage / f'smali_classes3/{port.NOTE}.smali').read_text())
    common = port.methods((stage / f'smali_classes3/{port.COMMON}.smali').read_text())
    for name, methods in signatures.items():
        for signature in methods:
            if signature not in common:
                raise ValueError('Unknown profile ABI: ' + signature)
            if signature in parent and '.method public final ' in parent[signature]:
                raise ValueError('Cannot override final profile method: ' + signature)

    def assemble(name):
        folder = 'smali' if name == 'classes.dex' else 'smali_' + name[:-4]
        run([java, '-Xmx2G', '-jar', smali, 'assemble', '--api', '36',
             '--jobs', '4', stage / folder, '-o', args.work / name])
    with ThreadPoolExecutor(max_workers=3) as executor:
        list(executor.map(assemble, port.CHANGED_DEX))

    candidate = args.work / 'MiuiCamera-6.8-flourite-leica-experimental-unsigned.apk'
    with zipfile.ZipFile(args.donor) as source, zipfile.ZipFile(candidate, 'w') as output:
        processing_dex_name(source.namelist(), port.DEX_COUNT)
        for entry in source.infolist():
            payload = ((args.work / entry.filename).read_bytes()
                       if entry.filename in port.CHANGED_DEX else source.read(entry))
            output.writestr(entry, payload)
    append_processing_service(candidate, android, java,
                              ROOT / 'compat/FlouriteProcessingService.java',
                              dex_count=port.DEX_COUNT)
    icon_candidate = args.work / 'MiuiCamera-6.8-flourite-leica-icon-unsigned.apk'
    foreground_report = embed_icon(candidate, icon_candidate)
    candidate = args.work / 'MiuiCamera-6.8-flourite-leica-adaptive-unsigned.apk'
    icon_report = embed_adaptive_icon(icon_candidate, candidate, android, args.work / 'launcher')
    icon_report['foreground_entries'] = foreground_report['entries']
    checked = 0
    with zipfile.ZipFile(args.donor) as original, zipfile.ZipFile(candidate) as result:
        if result.testzip():
            raise ValueError('Corrupt output archive')
        expected = [ICON_PATHS.get(name, name) for name in original.namelist()
                    if not signature_entry(name)] + ['classes11.dex', WRAPPER_PATH]
        if sorted(expected) != sorted(result.namelist()):
            raise ValueError('Unexpected candidate entries')
        for name in original.namelist():
            if (name not in (*port.CHANGED_DEX, 'AndroidManifest.xml', 'resources.arsc', *ICON_PATHS)
                    and not signature_entry(name)):
                if original.read(name) != result.read(name):
                    raise ValueError('Unexpected payload change: ' + name)
                checked += 1
        manifest = result.read('AndroidManifest.xml')
        pool = next(data for kind, data in chunks(manifest) if kind == 1)
        if strings(pool).count(SERVICE) != 1:
            raise ValueError('Missing/duplicate processing adapter')
    report = {
        'version': port.VERSION, 'status': 'EXPERIMENTAL_HOST_VERIFIED_NOT_DEVICE_TESTED',
        'revision': 'r18' if args.enable_cn_telephoto else 'adaptive-icon',
        'base_camera_revision': 'r17' if args.enable_cn_telephoto else 'r14',
        'known_issues': (['CN telephoto focus at 2.5x/3x reported; AF log pending; AF unchanged']
                         if args.enable_cn_telephoto else []),
        'donor_sha256': port.SHA256, 'reference_sha256': port.REFERENCE_SHA256,
        'output_sha256': hashlib.file_digest(candidate.open('rb'), 'sha256').hexdigest(),
        'output': str(candidate), 'unchanged_entries_verified': checked,
        'changed_dex': port.CHANGED_DEX, 'processing_service_dex': 'classes11.dex',
        'changed_code_files': modified, 'named_jni_abi_checked': jni_abi,
        'capture_profile_regressions_checked': capture_regressions,
        'aidl_bg_wire_abi_checked': aidl_abi,
        'experimental_ai': ai_report,
        'launcher_icon': icon_report,
        'experimental_leica': leica_report,
        'street_focus_dof_compatibility': focus_report,
        'night_session_style_compatibility': night_report,
        'cn_telephoto_routing': telephoto_report,
        'session_style_compatibility': {
            'scope': 'Flourite profile family, camera0, opmode0x9005 only',
            'action': 'omit donor stylizationType session key, matching stable 6.7',
            'other_parameters_and_filters': 'unchanged',
            'native_libraries_and_formats': 'unchanged',
            'device_tested': False,
        },
        'device_validation_required': ['Capture quality and resolution', 'Night capture',
                                       'Optional downloadable modes'],
        'profiles': signatures,
        'enabled': ['CV style UI selection (Authentic/Vibrant); saved fidelity unverified', 'Night module entry',
                    'Leica/Leitz UI availability (user opt-in, disable flag retained)']
                   + (['Essential M3/M9/M10R local visual LUT compatibility (not genuine sensor emulation)',
                       'Fastshot entry with existing sensor/capability checks'] if args.enable_leica_modes else []),
        'not_enabled': ['forced HDR/Dolby/extra video fps',
                        'forced ProCut/SmartComposition HAL capability']
                       + ([] if args.enable_leica_modes else ['Leica Essential/M3/M10R/M9'])
                       + ['AI Capture Assist'],
        'native_baseline': 'Flourite OS4.0.1.0.XPRMIXM external JNI and HAL; pinned OS4.0.1.0.XPRCNXM additions',
    }
    (args.work / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--donor', type=Path, required=True)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--android-root', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    edition = parser.add_mutually_exclusive_group()
    edition.add_argument('--enable-leica-modes', action='store_true',
                        help='AI-free local Essential LUT compatibility and Fastshot; no new HAL capabilities')
    parser.add_argument('--enable-cn-telephoto', action='store_true',
                        help='Experimental CN-only physical telephoto routing in rear Photo; no HAL changes')
    build(parser.parse_args())
