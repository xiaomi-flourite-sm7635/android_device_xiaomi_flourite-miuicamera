# SPDX-License-Identifier: Apache-2.0
"""Version-specific, opt-in MiCamera 6.8 port. Does not modify a ROM or phone.

Only audited Flourite overrides are transferred. Other device-family defaults
remain those of the donor's CommonNote_pro, not Hongkong's flagship profile.
This is an experimental profile, not a claim of full 6.7 feature parity.
"""
import hashlib
import re
from pathlib import Path

VERSION = '6.8.002230.0'
SHA256 = '155d9012a46c980510802fcba88924a5772af228e8e6553633efde54fee49778'
REFERENCE_SHA256 = '259c761925d1be2ce6d5cbbc3986042dbaaf3c5476c88cbc358aab85f70c20e1'
DEX_COUNT = 10
CHANGED_DEX = ('classes.dex', 'classes3.dex', 'classes8.dex')
COMMON = '枕枙枛柘枛枟柘枒枓枀枟枕枓柘枕枙枛枛枙枘柘枵枙枛枛枙枘'
NOTE = '龗龛龙鿚龙龝鿚龐龑龂龝龗龑鿚龆龑龐龙龝鿚龷龛龙龙龛龚龺龛龀龑龫龄龆龛'
OLD_COMMON = '騟験騑驒騑騕驒騘騙騊騕騟騙驒騟験騑騑験騒驒騿験騑騑験騒'

# new ABI -> old ABI. Matched by named consumers/feature annotations, never
# by obfuscated method names or by similarity of constant boolean values.
# Keep this explicit: ambiguous/new feature methods intentionally inherit.
PROFILE_METHODS = {
    'v()I': 'A()I',                         # camera configuration bit mask
    'A()I': 'H()I',                         # burst limit
    'G()[I': 'R()[I',                       # visible mode order
    'O0()L' + COMMON + '$a;': 'B1()L' + OLD_COMMON + '$a;',
    'Q0()Ljava/lang/String;': 'D1()Ljava/lang/String;',  # exposure times
    'S0()I': 'F1()I',                       # photo filter family
    'V0()I': 'I1()I',                       # motion-capture flags
    'X0()Landroid/util/SparseArray;': 'J1()Landroid/util/SparseArray;',
    'c1()Ljava/util/Map;': 'P1()Ljava/util/Map;',
    'd1()Landroid/util/SparseArray;': 'Q1()Landroid/util/SparseArray;',
    'd()Landroid/util/SparseArray;': 'd()Landroid/util/SparseArray;',
    'l0()J': 'M0()J',                       # live-photo duration
    'm0()I': 'R0()I',                       # panorama configuration
    'm1()I': 'g2()I',                       # QCOM stream/output formats
    'v0()Ljava/lang/String;': 'b1()Ljava/lang/String;',  # QCFA dimensions
    'f6()Ljava/lang/String;': 'p9()Ljava/lang/String;', # default encoder
    'h()Ljava/lang/String;': 'n()Ljava/lang/String;',   # MFNR policy
    'j()Ljava/lang/String;': 'p()Ljava/lang/String;',   # ambiguity-safe empty policy
    'L4()I': 'v7()I',                       # stream-size loader limit
    'Y3()Z': 'B6()Z',                       # zoom control
    'Z3()Z': 'C6()Z',                       # zoom ring
    'z1()Z': 'G2()Z',                       # separate focus/metering
    'L2()Z': 'H4()Z',                       # existing screen halo
    'H5()Z': 'I8()Z',                       # existing night path
    'g4()Z': 'K6()Z',                       # video SAT policy (HAL still checked)
    'F1()Z': 'M2()Z',                       # portrait graph consumer
    'X4()Z': 'M7()Z',                       # MIVISDKConfig.setSupportAlgoUp
    'v5()Z': 's8()Z',                       # setSupportInfinityQuickSnapshot
    'y5()Z': 'w8()Z',                       # setSupportMIVI3OutputJpeg (NOT AIDL)
    'b1()I': 'N1()I',                       # rear zoom topology, clinit -> F()
    'Q2()Z': 'O4()Z',                       # existing beauty capabilities
    'h2()Z': 'P3()Z',                       # SAT zoom optimization
    'M5()Z': 'P8()Z',                       # realtime effect path
    'H1()Z': 'Q2()Z',                       # render pipeline policy
    'G3()Z': 'Z5()Z',                       # session replacement
    'q2()Z': 'Z3()Z',                       # setSupportAidlBGService, baseline true
    'p4()Z': 'U6()Z',                       # MFNR/SR quickshot policy + request tag
    'A4()Z': 'g7()Z',                       # no forced new video/HDR pipeline
    'T2()Z': 'S4()Z',                       # image zoom
    'U3()Z': 't6()Z',                       # in-capture night policy
    'Q5()Z': 'U8()Z',                       # movie stabilization policy
    'f5()Z': 'V7()Z',                       # existing JPEG capture flow
    'E4()Z': 'j7()Z',                       # preview thumbnail policy
    'F5()Z': 'G8()Z',                       # mode switch policy
    'h5()Z': 'X7()Z',                       # mode switch policy
    'w4()Z': 'c7()Z',                       # night ultrawide
    'S5()Z': 'Y8()Z',                       # existing super-night scene
    'O3()Z': 'm6()Z',                       # brightness lifecycle
    'd6()Z': 'm9()Z',                       # legacy flash path
    'i3()Z': 'o5()Z',                       # real macro availability
    'U5()Z': 'b9()Z',                       # suspend shutter
    'b()Z': 'b()Z',                         # HEIC (main/pro differ)
    'w3()Z': 'K5()Z',                       # SR (main/pro differ)
    'M3()Z': 'i6()Z',                       # video path (main/pro differ)
    'y4()Z': 'e7()Z',                       # 4K entry, not extra fps/quality
    'Y5()Z': 'g9()Z',                       # QCFA with HAL size checks
    'N1()Z': 'c3()Z',                       # SAT fusion/quickshot policy
    'r1()Z': 'q2()Z',                       # QCOM stream setup
}

# Regressions exposed by the first on-device test. These are existing Flourite
# policies, not extra sensor capabilities. Keep the named consumers audited too:
# equal boolean constants alone are not evidence of cross-version ABI mapping.
CAPTURE_REGRESSIONS = {
    'jpeg_output': ('y5()Z', 'w8()Z'),
    'infinity_snapshot': ('v5()Z', 's8()Z'),
    'rear_zoom_topology': ('b1()I', 'N1()I'),
    'aidl_bg_service': ('q2()Z', 'Z3()Z'),
    'mix_quickshot_policy': ('p4()Z', 'U6()Z'),
}


def verify_apk(path, expected):
    with Path(path).open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if digest != expected:
        raise ValueError(f'Unpinned camera APK: {digest}; expected {expected}')


def methods(text):
    result = {}
    for body in re.findall(r'(?m)^\.method .*?^\.end method', text, re.S):
        signature = re.search(r'([^ ]+\([^\n]+)', body)[1]
        if signature in result:
            raise ValueError(f'Duplicate method: {signature}')
        result[signature] = body
    return result


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f'Expected one audited instruction block: {before[:100]!r}')
    return text.replace(before, after, 1)


def constant(signature, value):
    return (f'.method public {signature}\n    .locals 0\n\n'
            f'    const/4 p0, 0x{value:x}\n\n    return p0\n.end method')


def device_profiles(reference):
    """Decode only profile identities; do not import unrelated obfuscated code."""
    result = {}
    for path in reference.glob('smali*/*.smali'):
        name = path.stem
        key = ord(name[0]) ^ ord('c')
        decoded = ''.join(chr(ord(c) ^ key) for c in name)
        if decoded.startswith('com.mi.device.'):
            result[decoded] = path.read_text()
    return result


def adapt_body(body, new_signature):
    body = re.sub(r'(?m)^\.method[^\n]+', '.method public ' + new_signature, body, count=1)
    body = body.replace('L' + OLD_COMMON, 'L' + COMMON)
    body = body.replace('LEv/a;->j(', 'LEu/q4;->l(')  # same explicit-key XOR ABI
    body = body.replace('LH3/j;->b(', 'Lcom/mi/device/FlouriteHelpers;->mapPut(')
    body = body.replace('LAa/i;->a(', 'Lcom/mi/device/FlouriteHelpers;->sparsePut(')
    # Only three nonconstant per-device methods depend on the old class name.
    body = re.sub(r'L[^;]+;(?=\n\n    xor-int/lit8 p0, p0, 0x1)',
                  'Lcom/mi/device/Flourite;', body)
    # No stale implementation/library classes may leak across the ABI boundary.
    for target in re.findall(r'L([^;]+);->', body):
        if not target.startswith(('java/', 'android/', COMMON, 'Eu/q4',
                                  'com/mi/device/FlouriteHelpers')):
            raise ValueError(f'Unmapped 6.7 dependency: {target}')
    return body


def write_profiles(stage, reference):
    profiles = device_profiles(reference)
    common_api = methods((stage / f'smali_classes3/{COMMON}.smali').read_text())
    parent_path = stage / f'smali_classes3/{NOTE}.smali'
    parent_text = parent_path.read_text()
    parent_api = methods(parent_text)
    # Inherit the donor's same Redmi Note family, NOT Hongkong. R8 made its
    # class/methods final because the shipped donor did not have Flourite.
    parent_text = replace_once(parent_text, '.class public final ', '.class public ')
    old_parent = methods(profiles['com.mi.device.redmi.CommonNote_pro'])
    old_pro = {**old_parent, **methods(profiles['com.mi.device.Flourite_pro'])}
    generated = {}
    for name in ('Flourite_pro', 'Flourite', 'Flourite_pre'):
        old = old_pro if name == 'Flourite_pro' else methods(profiles['com.mi.device.' + name])
        parent = NOTE if name == 'Flourite_pro' else 'com/mi/device/Flourite_pro'
        bodies = []
        for new_sig, old_sig in PROFILE_METHODS.items():
            if new_sig not in common_api:
                raise ValueError(f'Missing donor Common ABI: {new_sig}')
            if old_sig in old:
                body = adapt_body(old[old_sig], new_sig)
            else:
                continue
            if new_sig == 'G()[I':
                body = replace_once(body, 'const/4 p0, 0x6', 'const/4 p0, 0x7')
                body = replace_once(body, '        0xa7\n', '        0xa7\n        0xad\n')
            bodies.append(body)
        if name == 'Flourite_pro':
            # CV UI/filter selection. Main 0x9005 session negotiation has a
            # separate stock-compatibility guard below; saved Leica fidelity
            # must be tested, not inferred from this flag or the menu.
            bodies.extend([constant('D2()Z', 1), constant('u4()Z', 1),
                           constant('c3()Z', 0)])  # Essential deliberately OFF
        signatures = [next(iter(methods(b))) for b in bodies]
        if len(signatures) != len(set(signatures)):
            raise ValueError('Duplicate generated profile method')
        generated[name] = signatures
        for sig in signatures:
            if sig in parent_api:
                parent_text = parent_text.replace(parent_api[sig],
                    parent_api[sig].replace('.method public final ', '.method public '))
        dest = stage / f'smali_classes3/com/mi/device/{name}.smali'
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(f'.class public Lcom/mi/device/{name};\n.super L{parent};\n'
                        '.source "FlouriteCamera68"\n\n'
                        '.method public constructor <init>()V\n    .locals 0\n\n'
                        f'    invoke-direct {{p0}}, L{parent};-><init>()V\n\n'
                        '    return-void\n.end method\n\n' + '\n\n'.join(bodies) + '\n')
    parent_path.write_text(parent_text)
    return generated


def verify_capture_regressions(stage, reference):
    """Check effective inherited values against 6.7, not just method presence."""
    old_profiles = device_profiles(reference)
    old_base = {**methods(old_profiles['com.mi.device.redmi.CommonNote_pro']),
                **methods(old_profiles['com.mi.device.Flourite_pro'])}
    new_base = methods((stage / 'smali_classes3/com/mi/device/Flourite_pro.smali').read_text())

    def value(body):
        match = re.fullmatch(r'\.method[^\n]+\n\s*\.locals 0\s*'
                             r'const(?:/4|/16)? p0, (-?0x[\da-f]+)\s*'
                             r'return p0\s*\.end method', body)
        if not match:
            raise ValueError('Re-audit nonconstant capture profile policy')
        return int(match[1], 0)

    checked = {}
    for name in ('Flourite_pro', 'Flourite', 'Flourite_pre'):
        old = {**old_base, **methods(old_profiles['com.mi.device.' + name])}
        new = {**new_base, **methods((stage / f'smali_classes3/com/mi/device/{name}.smali').read_text())}
        checked[name] = {}
        for label, (new_sig, old_sig) in CAPTURE_REGRESSIONS.items():
            before, after = value(old[old_sig]), value(new[new_sig])
            if before != after:
                raise ValueError(f'Capture profile regression: {name}.{label}: {before} -> {after}')
            checked[name][label] = after
    return checked


def port_aosp(stage):
    caps = stage / 'smali_classes3/l9/g.smali'
    caps.write_text(replace_once(caps.read_text(),
        '    invoke-static {}, LGv/f0;->i()Z\n\n    move-result p2\n\n'
        '    if-eqz p2, :cond_1\n\n'
        '    invoke-static {p1}, LTp/b;->c(Landroid/hardware/camera2/CameraCharacteristics;)',
        '    invoke-static {p1}, LTp/b;->c(Landroid/hardware/camera2/CameraCharacteristics;)'))
    normal = stage / 'smali/E1/D3.smali'
    normal.write_text(replace_once(normal.read_text(),
        '    iput v0, p0, LE1/D3;->g:F\n\n    invoke-static {v1, v0}, LVp/a;',
        '    iput v0, p0, LE1/D3;->g:F\n\n'
        '    const/high16 v0, 0x7fc00000    # Float.NaN: release AOSP adjustment\n\n'
        '    invoke-static {v1, v0}, LVp/a;'))
    cleanup = stage / 'smali/E1/N3.smali'
    cleanup.write_text(replace_once(cleanup.read_text(),
        '    const/4 v5, 0x0\n\n    invoke-static {v0, v5}, LVp/a;',
        '    const/high16 v5, 0x7fc00000    # Float.NaN\n\n'
        '    invoke-static {v0, v5}, LVp/a;'))
    manager = stage / 'smali_classes8/com/xiaomi/camera/mivi/MIVICaptureManager.smali'
    text = manager.read_text()
    call = '->addAll(JLjava/lang/String;LSh/t;Lcom/xiaomi/camera/mivi/MIVICaptureManager$FinalPictureListener;Ljava/lang/String;)V\n'
    text = replace_once(text, call, call + '\n'
        '    invoke-static {}, Lcom/xiaomi/camera/mivi/MIVISDKConfig;->getInstance()Lcom/xiaomi/camera/mivi/MIVISDKConfig;\n\n'
        '    move-result-object v0\n\n'
        '    invoke-virtual {v0}, Lcom/xiaomi/camera/mivi/MIVISDKConfig;->getContext()Landroid/content/Context;\n\n'
        '    move-result-object v0\n\n'
        '    invoke-static {v0}, Lcom/xiaomi/camera/mivi/FlouriteProcessingService;->start(Landroid/content/Context;)V\n')
    manager.write_text(text)
    receiver = stage / 'smali_classes8/com/xiaomi/camera/mivi/qcom/MockCameraImageReceiver.smali'
    text = receiver.read_text()
    body = methods(text)['lambda$createCaptureSession$0(ILandroid/media/ImageReader;)V']
    guard = '''
    iget v0, p0, Lcom/xiaomi/camera/mivi/qcom/MockCameraImageReceiver;->mState:I
    const/4 v1, 0x4
    if-lt v0, v1, :flourite_no_image
    iget-object v0, p0, Lcom/xiaomi/camera/mivi/qcom/MockCameraImageReceiver;->mImageReaderList:Ljava/util/List;
    invoke-interface {v0, p2}, Ljava/util/List;->contains(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :flourite_no_image
    :flourite_acquire_start
'''
    new = replace_once(body, '    .locals 8\n', '    .locals 8\n' + guard)
    new = replace_once(new, '    move-result-object v0\n',
        '    move-result-object v0\n    :flourite_acquire_end\n'
        '    .catch Ljava/lang/IllegalStateException; {:flourite_acquire_start .. :flourite_acquire_end} :flourite_closed_reader\n'
        '    if-eqz v0, :flourite_no_image\n')
    new = new.replace('.end method', '''    :flourite_closed_reader
    move-exception v0
    iget-object v1, p0, Lcom/xiaomi/camera/mivi/qcom/MockCameraImageReceiver;->TAG:Ljava/lang/String;
    const-string v2, "Ignoring callback from a closed image reader"
    invoke-static {v1, v2, v0}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I
    :flourite_no_image
    return-void
.end method''')
    receiver.write_text(replace_once(text, body, new))


def select_flourite(stage):
    factory = stage / 'smali_classes3/Pe/d.smali'
    instructions = []
    for name in ('Flourite', 'Flourite_pro', 'Flourite_pre'):
        instructions.extend([f'    const-string v1, "{name.lower()}"',
            '    invoke-virtual {v1, v0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z',
            '    move-result v1', f'    if-eqz v1, :flourite_next_{name}',
            f'    new-instance v1, Lcom/mi/device/{name};',
            f'    invoke-direct {{v1}}, Lcom/mi/device/{name};-><init>()V',
            f'    sput-object v1, LPe/d;->b:L{COMMON};',
            '    sget-object v0, Ljava/lang/Boolean;->FALSE:Ljava/lang/Boolean;',
            '    sput-object v0, LPe/d;->a:Ljava/lang/Boolean;',
            '    return-object v1', f'    :flourite_next_{name}'])
    anchor = '    sput-object v0, LPe/d;->c:Ljava/lang/String;\n'
    factory.write_text(replace_once(factory.read_text(), anchor,
                                  anchor + '\n' + '\n\n'.join(instructions) + '\n'))


def port_leica_ui(stage):
    """Allow the existing LCC UI on Flourite only; keep user choice/disable flag.

    This is the donor's product-theme gate, not a HAL capability or lens gate.
    Do not change the actual product/theme properties or global build identity.
    """
    path = stage / 'smali_classes3/Pe/b.smali'
    text = path.read_text()
    body = methods(text)['Y()Z']
    if ':flourite_cv_family' in body:
        raise ValueError('Leica UI gate already ported')
    prefix = '''
    sget-object v0, Landroid/os/Build;->DEVICE:Ljava/lang/String;
    const-string v1, "flourite"
    invoke-virtual {v1, v0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v1
    if-nez v1, :flourite_cv_family
    const-string v1, "flourite_pro"
    invoke-virtual {v1, v0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v1
    if-nez v1, :flourite_cv_family
    const-string v1, "flourite_pre"
    invoke-virtual {v1, v0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v1
    if-nez v1, :flourite_cv_family
'''
    new = replace_once(body, '    .locals 2\n', '    .locals 2\n' + prefix)
    new = replace_once(new, '    sget-boolean v0, LSa/c;->r:Z',
                       '    :flourite_cv_family\n    sget-boolean v0, LSa/c;->r:Z')
    path.write_text(replace_once(text, body, new))


def port_id_photo_hdr_ui(stage):
    """Omit an invalid HDR toolbar item in ID Photo, without changing capture.

    On the stock Flourite front camera, ID Photo can force HDR off while the
    component only contains an auto item. Looking up the drawable then throws.
    Do not change getComponentValue(), force auto, or swallow other exceptions.
    This method only builds the toolbar; the ID capture policy stays intact.
    """
    path = stage / 'smali/u2/u.smali'
    text = path.read_text()
    signature = 'F(Lu2/u;Ljava/util/List;Lr2/A;)Lgv/z;'
    body = methods(text)[signature]
    anchor = ('    iget v0, p0, Lcom/android/camera/data/data/c;->mCurrentMode:I\n\n'
              '    invoke-virtual {p2, v0}, Lr2/A;->getComponentValue(I)Ljava/lang/String;')
    replacement = '''    iget v0, p0, Lcom/android/camera/data/data/c;->mCurrentMode:I

    const/16 v1, 0xe8

    if-ne v0, v1, :flourite_hdr_toolbar

    sget-object v0, Lgv/z;->a:Lgv/z;

    return-object v0

    :flourite_hdr_toolbar
    invoke-virtual {p2, v0}, Lr2/A;->getComponentValue(I)Ljava/lang/String;'''
    path.write_text(replace_once(text, body, replace_once(body, anchor, replacement)))


def port_stock_main_session_style(stage):
    """Keep the working stock sensor-style negotiation for main Photo only.

    Offline traces show RAW38 requested but overridden to RAW37 with the
    donor's stylizationType=0 session, followed by a RAW38 lookup/assertion.
    The working 6.7 omits that session key. The stock CHI override's
    SensorCapabilityXiaomi::CheckNewStyleType defaults to 1 when the key is
    absent (0x4e8d78..0x4e8da0), but reads an explicit zero literally.

    Restore key absence, NOT a forced RAW format or a global CV disable.
    Restrict the exception to our Flourite profile, camera 0, opmode 0x9005.
    Keep all other session parameters and donor UI/filter code unchanged.
    The causal hypothesis and saved-image fidelity still need a device test.
    """
    path = stage / 'smali/y3/a.smali'
    text = path.read_text()
    body = methods(text)['r(Lk6/l;)V']
    anchor = '''    if-nez v1, :cond_0

    invoke-static {}, Lg2/a;->a()Lr2/l1;'''
    if (body.count('Lia/y0;->M:Lia/D0;') != 1
            or body.count('Ll9/m0;->F3:I') != 1
            or f'L{COMMON};->D2()Z' not in body
            or 'invoke-virtual {v1}, Ll9/a;->R()Z' not in body
            or body.count('    :cond_0\n') != 1
            or '    .locals 7\n' not in body
            or ':flourite_donor_session_style' in body):
        raise ValueError('Re-audit main Photo session-style consumer')
    guard = f'''    if-nez v1, :cond_0

    iget-object v1, v0, LPe/b;->e:L{COMMON};

    instance-of v1, v1, Lcom/mi/device/Flourite_pro;

    if-eqz v1, :flourite_donor_session_style

    invoke-interface {{p1}}, Lk6/l;->c()Ll9/g;

    move-result-object v1

    invoke-virtual {{v1}}, Ll9/g;->G()I

    move-result v1

    const v4, 0x9005

    if-ne v1, v4, :flourite_donor_session_style

    invoke-interface {{p1}}, Lk6/l;->S()Ll9/a;

    move-result-object v1

    invoke-virtual {{v1}}, Ll9/a;->D()I

    move-result v1

    if-nez v1, :flourite_donor_session_style

    const-string v1, "Flourite: keep stock main Photo sensor style"

    new-array v4, v2, [Ljava/lang/Object;

    invoke-static {{v3, v1, v4}}, Lcom/android/camera/log/Log;->d(Ljava/lang/String;Ljava/lang/String;[Ljava/lang/Object;)V

    goto :cond_0

    :flourite_donor_session_style
    invoke-static {{}}, Lg2/a;->a()Lr2/l1;'''
    patched = replace_once(body, anchor, guard)
    path.write_text(replace_once(text, body, patched))
