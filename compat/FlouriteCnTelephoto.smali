# SPDX-License-Identifier: Apache-2.0
# Physical Photo lens routing only. Never advertises a missing sensor or SAT.
.class public final Lcom/mi/device/FlouriteCnTelephoto;
.super Ljava/lang/Object;

.method public static ratio()F
    .locals 4

    sget-object v0, LPe/b$b;->a:LPe/b;

    iget-object v0, v0, LPe/b;->e:LCOMMON_PROFILE;

    instance-of v0, v0, Lcom/mi/device/Flourite_pro;

    if-eqz v0, :unavailable

    const-string v0, "ro.boot.hwc"

    const-string v1, ""

    invoke-static {v0, v1}, Landroid/os/SystemProperties;->get(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;

    move-result-object v0

    const-string v1, "CN"

    invoke-virtual {v1, v0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v0

    if-eqz v0, :unavailable

    invoke-static {}, Lv6/e;->R()Lv6/e;

    move-result-object v0

    invoke-virtual {v0}, Lv6/e;->isInitialized()Z

    move-result v1

    if-eqz v1, :unavailable

    invoke-virtual {v0}, Lv6/e;->q()I

    move-result v1

    if-ltz v1, :unavailable

    invoke-virtual {v0}, Lv6/e;->e()I

    move-result v2

    if-eq v1, v2, :unavailable

    invoke-virtual {v0}, Lv6/e;->j()I

    move-result v2

    if-eq v1, v2, :unavailable

    invoke-virtual {v0, v1}, Lv6/e;->M(I)Ll9/g;

    move-result-object v0

    if-eqz v0, :unavailable

    invoke-virtual {v0}, Ll9/g;->E()Ljava/lang/Float;

    move-result-object v0

    if-eqz v0, :unavailable

    invoke-virtual {v0}, Ljava/lang/Float;->floatValue()F

    move-result v0

    invoke-static {v0}, Ljava/lang/Float;->isNaN(F)Z

    move-result v1

    if-nez v1, :unavailable

    invoke-static {v0}, Ljava/lang/Float;->isInfinite(F)Z

    move-result v1

    if-nez v1, :unavailable

    const/high16 v1, 0x3f800000    # 1.0f

    cmpl-float v1, v0, v1

    if-lez v1, :unavailable

    return v0

    :unavailable
    const/high16 v0, -0x40800000    # -1.0f

    return v0
.end method

.method public static route(II)I
    .locals 3

    if-nez p0, :original

    const/16 v0, 0xa3

    if-ne p1, v0, :original

    invoke-static {}, Lcom/mi/device/FlouriteCnTelephoto;->ratio()F

    move-result v0

    const/high16 v1, 0x3f800000    # 1.0f

    cmpg-float v1, v0, v1

    if-lez v1, :original

    invoke-static {p1}, Lcom/android/camera/data/data/g;->O(I)F

    move-result v1

    cmpg-float v2, v1, v0

    if-ltz v2, :original

    invoke-static {}, Lv6/e;->R()Lv6/e;

    move-result-object v0

    invoke-virtual {v0}, Lv6/e;->q()I

    move-result v0

    return v0

    :original
    const/4 v0, -0x1

    return v0
.end method

.method public static bounds(Lcom/android/camera/module/X;)Ljava/util/List;
    .locals 4

    if-eqz p0, :original

    invoke-interface {p0}, Lcom/android/camera/module/X;->getModuleIndex()I

    move-result v0

    const/16 v1, 0xa3

    if-ne v0, v1, :original

    invoke-static {}, Lcom/mi/device/FlouriteCnTelephoto;->ratio()F

    move-result v0

    const/high16 v1, 0x3f800000    # 1.0f

    cmpg-float v1, v0, v1

    if-lez v1, :original

    invoke-interface {p0}, Lcom/android/camera/module/X;->getActualCameraId()I

    move-result v1

    if-ltz v1, :original

    invoke-static {}, Lv6/e;->R()Lv6/e;

    move-result-object v2

    invoke-virtual {v2}, Lv6/e;->e()I

    move-result v3

    if-eq v1, v3, :back

    invoke-virtual {v2}, Lv6/e;->j()I

    move-result v3

    if-eq v1, v3, :back

    invoke-virtual {v2}, Lv6/e;->q()I

    move-result v3

    if-ne v1, v3, :original

    :back
    invoke-static {}, LKr/i;->e()Ljava/util/List;

    move-result-object v1

    if-eqz v1, :original

    new-instance v2, Ljava/util/ArrayList;

    invoke-direct {v2, v1}, Ljava/util/ArrayList;-><init>(Ljava/util/Collection;)V

    invoke-static {v0}, Ljava/lang/Float;->valueOf(F)Ljava/lang/Float;

    move-result-object v0

    invoke-virtual {v2, v0}, Ljava/util/ArrayList;->contains(Ljava/lang/Object;)Z

    move-result v1

    if-nez v1, :ready

    invoke-virtual {v2, v0}, Ljava/util/ArrayList;->add(Ljava/lang/Object;)Z

    :ready
    invoke-static {v2}, Ljava/util/Collections;->sort(Ljava/util/List;)V

    return-object v2

    :original
    const/4 v0, 0x0

    return-object v0
.end method
