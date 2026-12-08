// SPDX-License-Identifier: GPL-2.0
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <limits.h>
#include <bpf/libbpf.h>
#include <bpf/bpf.h>
#include "overlay.h"
#include "dualsense.skel.h"

int main(int argc, char **argv)
{
    if (argc != 2) {
        fprintf(stderr, "Expected USB DualSense HID sysfs path\n");
        return 2;
    }
    unsigned bus, vendor, product, id;
    char tail;
    const char *name = strrchr(argv[1], '/');
    if (!name || sscanf(name+1,"%x:%x:%x.%x%c",&bus,&vendor,&product,&id,&tail)!=4 ||
        bus!=3 || vendor!=0x054c || product!=0x0ce6 ||
        strncmp(argv[1],"/sys/bus/hid/devices/",21)) {
        fprintf(stderr,"Refusing unsupported HID device\n");
        return 2;
    }
    char path[PATH_MAX], line[512];
    snprintf(path,sizeof(path),"%s/uevent",argv[1]);
    FILE *f=fopen(path,"r");
    int matched=0;
    if (f) {
        while (fgets(line,sizeof(line),f))
            if (!strcmp(line,"HID_ID=0003:0000054C:00000CE6\n")) matched=1;
        fclose(f);
    }
    if (!matched) {fprintf(stderr,"HID identity verification failed\n");return 2;}
    struct dualsense_bpf *skel=dualsense_bpf__open();
    if (!skel) {fprintf(stderr,"Cannot open BPF skeleton\n");return 1;}
    skel->struct_ops.dualsense_ops->hid_id=id;
    int rc=1, key=0;
    struct bpf_link *link=NULL;
    struct overlay state={0};
    if (dualsense_bpf__load(skel)) goto out;
    int fd=bpf_map__fd(skel->maps.overrides);
    if (bpf_map_update_elem(fd,&key,&state,BPF_ANY)) goto out;
    link=bpf_map__attach_struct_ops(skel->maps.dualsense_ops);
    if (libbpf_get_error(link) || !link) {link=NULL;goto out;}
    puts("READY");fflush(stdout);
    /* Binary fixed-size frames via stdin; EOF detaches, no persistent pins. */
    size_t n;
    while ((n=fread(&state,1,sizeof(state),stdin))==sizeof(state)) {
        if (bpf_map_update_elem(fd,&key,&state,BPF_ANY)) goto out;
        puts("OK");fflush(stdout);
    }
    if (ferror(stdin) || n) goto out;
    rc=0;
out:
    if (link) bpf_link__destroy(link);
    dualsense_bpf__destroy(skel);
    if (rc) fprintf(stderr,"HID-BPF load/update failed: %s\n",strerror(errno));
    return rc;
}
