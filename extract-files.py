#!/usr/bin/env -S PYTHONPATH=../../../tools/extract-utils python3
# SPDX-FileCopyrightText: 2026 The LineageOS Project
# SPDX-License-Identifier: Apache-2.0

import hashlib
import os
from pathlib import Path

from extract_utils.fixups_blob import blob_fixup
from extract_utils.main import ExtractUtils, ExtractUtilsModule
from camera_apk_fixup import add_processing_service, restore_unchanged_dex
from camera_apk_source import select_camera_apk

# extract-utils consumes git's changed-file list when applying APK patches.
# MiCAM profile filenames contain Unicode: disable quoted paths only for
# this process and its children, never via the user's global Git config.
_git_config_count = int(os.environ.get('GIT_CONFIG_COUNT', '0'))
os.environ[f'GIT_CONFIG_KEY_{_git_config_count}'] = 'core.quotepath'
os.environ[f'GIT_CONFIG_VALUE_{_git_config_count}'] = 'false'
os.environ['GIT_CONFIG_COUNT'] = str(_git_config_count + 1)

# OS4.0.1.0.XPRMIXM only. Both arm64 callers pass false in w5 for Xiaomi's
# trailing bool. Lineage's libmedia_jni_utils takes the same first five arguments.
CAMERA_JNI_SHA256 = {
    'system/lib64/libcamera_algoup_jni.xiaomi.so':
        'f88381ea9b18a6dc2d60dae4a1bea167b97c00877b50c3633dfeb7d202773ec9',
    'system/lib64/libcamera_mianode_jni.xiaomi.so':
        '68238fe78862a1fa70f8dd672e3f639d6a018d6ca323c3988ffdc114e4fa5720',
}


def fix_lock_image_import(ctx, file, file_path, *args, **kwargs):
    symbol = (b'_ZN7android19lockImageFromBufferENS_2spINS_13GraphicBufferEEE'
              b'jRKNS_4RectEiPNS_11CpuConsumer12LockedBufferE')
    stock, lineage = symbol + b'b\0', symbol + b'\0\0'
    path = Path(file_path)
    data = path.read_bytes()
    # Normalize a previous fixup before checking the audited input.
    original = data.replace(lineage, stock)
    digest = hashlib.sha256(original).hexdigest()
    if original.count(stock) != 1 or digest != CAMERA_JNI_SHA256[file.dst]:
        raise ValueError(f'{file.dst} changed, recheck the lockImageFromBuffer ABI')
    if data == original:
        # Terminate the imported name one byte earlier without moving .dynstr.
        path.write_bytes(data.replace(stock, lineage))


module = ExtractUtilsModule(
    'flourite-miuicamera',
    'xiaomi',
    blob_fixups={
        tuple(CAMERA_JNI_SHA256): blob_fixup().call(fix_lock_image_import),
        'system/priv-app/MiuiCamera/MiuiCamera.apk': blob_fixup()
            .call(select_camera_apk)
            .apktool_patch('patches-6.7')
            .call(restore_unchanged_dex)
            .call(add_processing_service)
            .stripzip(),
    },
    namespace_imports=[
        'device/xiaomi/flourite-miuicamera',
        'vendor/xiaomi/flourite',
    ],
)

if __name__ == '__main__':
    ExtractUtils.device(module).run()
