"""Install a narrowly authorized, root-owned HID-BPF helper on first use."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent / "hid_bpf"
SYSTEM = Path("/var/lib/rl-macro/hid-bpf")
RULES = Path("/etc/polkit-1/rules.d")

# Executed only after an explicit administrator authentication. The installed
# executable and policy are never taken from a user-writable path on reuse.
INSTALL = r'''
import json, os, pathlib, pwd, stat, sys, tempfile
uid = int(os.environ["PKEXEC_UID"])
if uid <= 0 or os.geteuid() != 0:
    raise SystemExit("Expected a non-root requesting user and root installer")
user = pwd.getpwuid(uid).pw_name
source, fingerprint = sys.argv[1:]
if len(fingerprint) != 64 or any(c not in "0123456789abcdef" for c in fingerprint):
    raise SystemExit("Invalid helper fingerprint")
def secure_dir(path):
    path = pathlib.Path(path)
    if not path.exists():
        path.mkdir(mode=0o755)
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022:
        raise SystemExit("Unsafe privileged directory: " + str(path))
    return path
for directory in ("/var", "/var/lib", "/var/lib/rl-macro", "/var/lib/rl-macro/hid-bpf"):
    secure_dir(directory)
dest = secure_dir("/var/lib/rl-macro/hid-bpf/" + str(uid))
for directory in ("/etc", "/etc/polkit-1", "/etc/polkit-1/rules.d"):
    secure_dir(directory)
rules = pathlib.Path("/etc/polkit-1/rules.d")
def atomic(path, data, mode):
    fd, tmp = tempfile.mkstemp(prefix=".rl-macro-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
with os.fdopen(fd, "rb") as stream:
    st = os.fstat(stream.fileno())
    if not stat.S_ISREG(st.st_mode) or st.st_uid != uid or st.st_size > 64*1024*1024:
        raise SystemExit("Invalid requesting-user helper binary")
    binary = stream.read(64*1024*1024 + 1)
if not binary.startswith(b"\x7fELF") or len(binary) > 64*1024*1024:
    raise SystemExit("Invalid ELF helper")
helper = dest / "loader"
atomic(helper, binary, 0o755)
# Only this exact root-owned program, for the requesting local active user.
rule = (
    'polkit.addRule(function(action, subject) {\n'
    '    if (action.id === "org.freedesktop.policykit.exec" &&\n'
    '        action.lookup("program") === ' + json.dumps(str(helper)) + ' &&\n'
    '        subject.user === ' + json.dumps(user) + ' && subject.local && subject.active) {\n'
    '        return polkit.Result.YES;\n'
    '    }\n'
    '});\n'
)
atomic(rules / ("49-rl-macro-hid-" + str(uid) + ".rules"), rule.encode(), 0o644)
atomic(dest / "fingerprint", (fingerprint + "\n").encode(), 0o644)
'''

def source_fingerprint():
    digest = hashlib.sha256()
    for name in ("overlay.h", "dualsense.bpf.c", "loader.c", "build.py", "Containerfile"):
        digest.update(name.encode() + b"\0" + (ROOT / name).read_bytes())
    digest.update(os.uname().release.encode())
    return digest.hexdigest()

def root_owned(path, directory=False):
    try:
        st = path.lstat()
        return (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)) and st.st_uid == 0 and not st.st_mode & 0o022
    except OSError:
        return False

def installed_helper(fingerprint):
    dest = SYSTEM / str(os.getuid())
    helper = dest / "loader"
    if not all(root_owned(p, True) for p in (Path("/var"), Path("/var/lib"), SYSTEM.parent, SYSTEM, dest)):
        return None
    marker = dest / "fingerprint"
    if not root_owned(helper) or not root_owned(marker) or not os.access(helper, os.X_OK):
        return None
    try:
        return helper if marker.read_text().strip() == fingerprint else None
    except OSError:
        return None

def prepare_helper(log):
    fingerprint = source_fingerprint()
    if os.geteuid() != 0:
        helper = installed_helper(fingerprint)
        if helper is not None:
            return helper
    # Build as the ordinary user, never as part of the privileged installer.
    with log.open("w") as out:
        rc = subprocess.run([sys.executable, str(ROOT / "build.py")], stdout=out, stderr=subprocess.STDOUT).returncode
    if rc:
        raise RuntimeError(f"HID-BPF build failed; see {log}")
    local = ROOT / "loader"
    if os.geteuid() == 0:
        return local
    pkexec = shutil.which("pkexec")
    if not pkexec:
        raise RuntimeError("pkexec unavailable; controller authorization required")
    result = subprocess.run([pkexec, "/usr/bin/python3", "-I", "-c", INSTALL, str(local), fingerprint])
    if result.returncode:
        raise RuntimeError("HID-BPF authorization installation failed or was canceled")
    helper = installed_helper(fingerprint)
    if helper is None:
        raise RuntimeError("Root-owned HID-BPF helper installation could not be verified")
    # Allow polkit's rules-directory monitor to load the newly installed rule.
    pkcheck = shutil.which("pkcheck")
    if pkcheck:
        for _ in range(20):
            result = subprocess.run([pkcheck, "--action-id", "org.freedesktop.policykit.exec", "--process", str(os.getpid()), "--detail", "program", str(helper)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if result.returncode == 0:
                break
            time.sleep(.1)
    return helper
