# SPDX-License-Identifier: Apache-2.0
# Local visual compatibility, not genuine flagship Legendary sensor processing.
.class public final Lcom/mi/device/FlouriteLeicaCompat;
.super Ljava/lang/Object;

.method public static enabled()Z
    .locals 1

    sget-object v0, LPe/b$b;->a:LPe/b;

    iget-object v0, v0, LPe/b;->e:LCOMMON_PROFILE;

    instance-of v0, v0, Lcom/mi/device/Flourite_pro;

    return v0
.end method

.method public static styleFilter(Ljava/lang/String;)I
    .locals 2

    const-string v0, "M3"

    invoke-virtual {v0, p0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v0

    if-eqz v0, :not_m3

    sget-object p0, Lo3/d;->s0:Lo3/d;

    goto :filter_id

    :not_m3
    const-string v0, "M9"

    invoke-virtual {v0, p0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v0

    if-eqz v0, :not_m9

    sget-object p0, Lo3/d;->e4:Lo3/d;

    goto :filter_id

    :not_m9
    const-string v0, "M10R"

    invoke-virtual {v0, p0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v0

    if-eqz v0, :unknown_style

    sget-object p0, Lo3/d;->q0:Lo3/d;

    :filter_id
    invoke-virtual {p0}, Ljava/lang/Enum;->ordinal()I

    move-result p0

    const/16 v0, 0xa

    invoke-static {v0, p0}, Li3/b;->c(II)I

    move-result p0

    return p0

    :unknown_style
    const/4 p0, -0x1

    return p0
.end method

.method public static essentialFilter()I
    .locals 3

    invoke-static {}, Lcom/mi/device/FlouriteLeicaCompat;->enabled()Z

    move-result v0

    if-eqz v0, :not_available

    invoke-static {}, Lg2/a;->a()Lr2/l1;

    move-result-object v0

    const-class v1, Lr2/B;

    invoke-virtual {v0, v1}, LXh/b;->x(Ljava/lang/Class;)Ljava/lang/Object;

    move-result-object v0

    check-cast v0, Lr2/B;

    if-eqz v0, :not_available

    const/16 v1, 0x100

    invoke-virtual {v0, v1}, Lcom/android/camera/data/data/c;->getComponentValue(I)Ljava/lang/String;

    move-result-object v0

    const-string v1, "FlouriteLeica"

    const-string v2, "r11: Essential local LUT style=%s; no native legendMode"

    filled-new-array {v0}, [Ljava/lang/Object;

    move-result-object v0

    invoke-static {v1, v2, v0}, Lcom/android/camera/log/Log;->d(Ljava/lang/String;Ljava/lang/String;[Ljava/lang/Object;)V

    const/4 v1, 0x0

    aget-object v0, v0, v1

    check-cast v0, Ljava/lang/String;

    invoke-static {v0}, Lcom/mi/device/FlouriteLeicaCompat;->styleFilter(Ljava/lang/String;)I

    move-result v0

    if-ltz v0, :filter_ready

    sget-object v1, LPe/b$b;->a:LPe/b;

    invoke-virtual {v1}, LPe/b;->u2()Z

    move-result v1

    if-eqz v1, :filter_ready

    # Same export used by ordinary filter selection: preview alone is not a
    # saved-image effect. No dump/debug flag or new native dependency.
    invoke-static {v0}, Lcom/xiaomi/camera/mivi/filter/MIVILutSaver;->saveLutByFilterId(I)V

    :filter_ready
    return v0

    :not_available
    const/4 v0, -0x1

    return v0
.end method
