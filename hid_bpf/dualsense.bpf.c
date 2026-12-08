// SPDX-License-Identifier: GPL-2.0
#include "vmlinux.h"
#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>
#include "overlay.h"

extern __u8 *hid_bpf_get_data(struct hid_bpf_ctx *ctx,
                             unsigned int offset, const size_t size) __ksym;
struct {
    __uint(type, BPF_MAP_TYPE_HASH);
    __uint(max_entries, 1);
    __type(key, __u32);
    __type(value, struct overlay);
} overrides SEC(".maps");

SEC("struct_ops/hid_device_event")
int BPF_PROG(overlay_report, struct hid_bpf_ctx *hctx)
{
    if (hctx->size != 64)
        return 0;
    __u8 *data = hid_bpf_get_data(hctx, 0, 10);
    if (!data || data[0] != 1)
        return 0;
    __u32 key = 0;
    struct overlay *s = bpf_map_lookup_elem(&overrides, &key);
    if (!s)
        return 0;
#pragma unroll
    for (int i = 1; i < 10; ++i)
        data[i] = (data[i] & ~s->mask[i]) | (s->value[i] & s->mask[i]);
    return 0;
}
SEC(".struct_ops.link")
struct hid_bpf_ops dualsense_ops = {
    .hid_device_event = (void *)overlay_report,
};
char LICENSE[] SEC("license") = "GPL";
