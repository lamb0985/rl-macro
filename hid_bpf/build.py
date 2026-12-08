"""Build the helper in a rootless Podman container; no host package layering."""
import pathlib, shutil, subprocess, tempfile, os
ROOT=pathlib.Path(__file__).resolve().parent
def build():
    with tempfile.TemporaryDirectory(prefix="rl-hid-build-") as tmp:
        p=pathlib.Path(tmp)
        for name in ("overlay.h","dualsense.bpf.c","loader.c"):
            shutil.copy2(ROOT/name,p/name)
        shutil.copyfile("/sys/kernel/btf/vmlinux",p/"kernel.btf")
        subprocess.run(["podman","build","-t","rl-macro-hid-build","-f",str(ROOT/"Containerfile"),str(ROOT)],check=True)
        subprocess.run(["podman","run","--rm","--userns=keep-id","-v",f"{p}:/build:Z","rl-macro-hid-build","sh","-ec",
          "bpftool btf dump file kernel.btf format c > vmlinux.h; clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -c dualsense.bpf.c -o dualsense.bpf.o; bpftool gen skeleton dualsense.bpf.o > dualsense.skel.h; gcc -O2 -Wall loader.c -lbpf -lelf -lz -o loader"],check=True)
        dest=ROOT/"loader"
        shutil.copyfile(p/"loader",dest)
        dest.chmod(0o755)
        print("Built",dest)
if __name__=="__main__":build()
