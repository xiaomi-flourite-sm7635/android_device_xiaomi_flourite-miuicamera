# SPDX-FileCopyrightText: 2026 The LineageOS Project
# SPDX-License-Identifier: Apache-2.0

FLOURITE_MIUI_CAMERA_PATH := device/xiaomi/flourite-miuicamera

FLOURITE_MIUI_CAMERA_EXPERIMENTAL_AI ?= false
ifneq ($(FLOURITE_MIUI_CAMERA_EXPERIMENTAL_AI),false)
$(error AI camera experiment retired; unset FLOURITE_MIUI_CAMERA_EXPERIMENTAL_AI and use FLOURITE_MIUI_CAMERA_EXPERIMENTAL_LEICA=true for the AI-free edition)
endif
# 6.8 r18 retains r14 capture fixes and adds r17 CN routing/adaptive artwork.
# CN telephoto AF remains unverified. Explicit false retains6.7 for rollback.
FLOURITE_MIUI_CAMERA_EXPERIMENTAL_LEICA ?= true
ifneq ($(FLOURITE_MIUI_CAMERA_EXPERIMENTAL_LEICA),true)
ifneq ($(FLOURITE_MIUI_CAMERA_EXPERIMENTAL_LEICA),false)
$(error FLOURITE_MIUI_CAMERA_EXPERIMENTAL_LEICA must be true or false)
endif
endif
$(call soong_config_set,flourite_miuicamera,experimental_leica,$(FLOURITE_MIUI_CAMERA_EXPERIMENTAL_LEICA))
# The old private AI payload is retained only as a backup, never selected.
$(call soong_config_set,flourite_miuicamera,experimental_ai,false)

$(call inherit-product, vendor/xiaomi/flourite-miuicamera/flourite-miuicamera-vendor.mk)

PRODUCT_SOONG_NAMESPACES += $(FLOURITE_MIUI_CAMERA_PATH)

PRODUCT_PACKAGES += \
    MiuiCamera \
    manifest_flourite_mivi.xml

# The 6.8 icon is embedded: its donor resource is not overlayable. Retain the
# old overlay only for the separate 6.7 fallback, never weaken RRO policy.
ifeq ($(FLOURITE_MIUI_CAMERA_EXPERIMENTAL_LEICA),false)
PRODUCT_PACKAGES += MiuiCameraOverlayFlourite
endif

PRODUCT_COPY_FILES += \
    $(FLOURITE_MIUI_CAMERA_PATH)/configs/hypsys-camera.rc:$(TARGET_COPY_OUT_VENDOR)/etc/init/hypsys-camera.rc \
    $(FLOURITE_MIUI_CAMERA_PATH)/configs/default-permissions-miuicamera.xml:$(TARGET_COPY_OUT_SYSTEM)/etc/default-permissions/default-permissions-miuicamera.xml \
    $(FLOURITE_MIUI_CAMERA_PATH)/configs/privapp-permissions-miuicamera.xml:$(TARGET_COPY_OUT_SYSTEM)/etc/permissions/privapp-permissions-miuicamera.xml \
    $(FLOURITE_MIUI_CAMERA_PATH)/configs/miuicamera-hiddenapi-package-whitelist.xml:$(TARGET_COPY_OUT_SYSTEM)/etc/sysconfig/miuicamera-hiddenapi-package-whitelist.xml \
    $(FLOURITE_MIUI_CAMERA_PATH)/configs/public.libraries-xiaomi.txt:$(TARGET_COPY_OUT_SYSTEM)/etc/public.libraries-xiaomi.txt

PRODUCT_VENDOR_PROPERTIES += \
    persist.vendor.camera.privapp.list=com.android.camera,org.lineageos.aperture,org.codeaurora.snapcam

PRODUCT_SYSTEM_PROPERTIES += \
    ro.com.google.lens.oem_camera_package=com.android.camera
