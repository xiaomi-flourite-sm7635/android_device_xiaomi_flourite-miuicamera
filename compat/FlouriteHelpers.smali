# SPDX-License-Identifier: Apache-2.0
# App-only collection helpers used by the ported Flourite zoom/label profiles.
.class public final Lcom/mi/device/FlouriteHelpers;
.super Ljava/lang/Object;

.method public static mapPut(ILjava/util/HashMap;Landroid/util/SparseArray;)Landroid/util/SparseArray;
    .locals 0
    invoke-static {p0}, Ljava/lang/Integer;->valueOf(I)Ljava/lang/Integer;
    move-result-object p0
    invoke-virtual {p1, p0, p2}, Ljava/util/HashMap;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;
    new-instance p0, Landroid/util/SparseArray;
    invoke-direct {p0}, Landroid/util/SparseArray;-><init>()V
    return-object p0
.end method

.method public static sparsePut(Landroid/util/SparseArray;ILandroid/util/SparseArray;)Landroid/util/SparseArray;
    .locals 0
    invoke-virtual {p0, p1, p2}, Landroid/util/SparseArray;->put(ILjava/lang/Object;)V
    new-instance p0, Landroid/util/SparseArray;
    invoke-direct {p0}, Landroid/util/SparseArray;-><init>()V
    return-object p0
.end method
