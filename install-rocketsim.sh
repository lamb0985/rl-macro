#!/usr/bin/env bash
# Internal helper invoked by setup-linux.sh. No native compilation.
set -Eeuo pipefail
repo_dir="$(cd "$(dirname "$0")" && pwd)"
root="$repo_dir/rl-simulation"
[[ "$(uname -m)" == x86_64 ]] || { echo "RocketSim requires Linux x86_64."; exit 1; }
mkdir -p "$root"/{tmp,cache,data,state,cache/nvidia}
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
export TMPDIR="$root/tmp" PIP_CACHE_DIR="$root/cache/pip" UV_CACHE_DIR="$root/cache/uv" UV_PYTHON_INSTALL_DIR="$root/cache/uv-python" UV_TOOL_DIR="$root/cache/uv-tools"
# Copy legacy assets and settings without overwriting existing migrated data.
# Recreate the virtualenv at its new path; venv scripts are not relocatable.
python3 "$repo_dir/migrate-rocketsim.py" "$root"
export XDG_CONFIG_HOME="$root" XDG_CACHE_HOME="$root/cache" XDG_DATA_HOME="$root/data" XDG_STATE_HOME="$root/state" __GL_SHADER_DISK_CACHE_PATH="$root/cache/nvidia"
if [[ ! -x "$root/.venv/bin/python" ]]; then
    if command -v uv >/dev/null; then
        uv venv --python 3.12 --seed "$root/.venv"
    else
        python3 -m venv "$root/.venv"
    fi
fi
py="$root/.venv/bin/python"
"$py" -m pip install --only-binary=:all: 'rocketsim==3.0.0a2'
if [[ ! -x "$root/viewer-0.4.2/bin/rocketsim-viewer" ]] || ! "$root/viewer-0.4.2/bin/rocketsim-viewer" --version 2>/dev/null | grep -q '0.4.2'; then
    tmp=$(mktemp -d "$root/.download.XXXXXX")
    trap 'rm -rf -- "$tmp"' EXIT
    url=https://github.com/lamb0985/rl-macro/releases/download/rocketsim-viewer-0.4.2
    curl -fL --retry 3 "$url/rocketsim-viewer-linux-x86_64" -o "$tmp/rocketsim-viewer-linux-x86_64"
    curl -fL --retry 3 "$url/rocketsim-viewer-linux-x86_64.sha256" -o "$tmp/rocketsim-viewer-linux-x86_64.sha256"
    (cd "$tmp" && sha256sum -c rocketsim-viewer-linux-x86_64.sha256)
    chmod +x "$tmp/rocketsim-viewer-linux-x86_64"
    "$tmp/rocketsim-viewer-linux-x86_64" --version
    mkdir -p "$root/viewer-0.4.2/bin"
    install -m 755 "$tmp/rocketsim-viewer-linux-x86_64" "$root/viewer-0.4.2/bin/rocketsim-viewer"
fi
"$py" - "$root" <<'PY'
import io,json,sys,tarfile,urllib.request,hashlib
from pathlib import Path
import rocketsim as rs
from dataclasses import replace
root=Path(sys.argv[1])
mesh=root/"collision_meshes/soccar"
if not list(mesh.glob("*.cmf")):
    with urllib.request.urlopen("https://pypi.org/pypi/rlgym-rocket-league/2.0.1/json",timeout=60) as f:
        meta=json.load(f)
    item=next(x for x in meta["urls"] if x["packagetype"]=="sdist")
    with urllib.request.urlopen(item["url"],timeout=60) as f:
        raw=f.read()
    if hashlib.sha256(raw).hexdigest()!=item["digests"]["sha256"]:
        raise RuntimeError("Mesh source checksum mismatch")
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:gz") as tar:
        members=[m for m in tar.getmembers() if m.isfile() and m.name.endswith(".cmf") and "soccar" in m.name.lower()]
        if len(members)!=16:
            members=[m for m in tar.getmembers() if m.isfile() and m.name.endswith(".cmf")]
        if len(members)!=16 or len({Path(m.name).name for m in members})!=16:
            raise RuntimeError("Unexpected collision mesh set")
        mesh.mkdir(parents=True,exist_ok=True)
        for m in members:
            (mesh/Path(m.name).name).write_bytes(tar.extractfile(m).read())
rs.init(str(root/"collision_meshes"))
arena=rs.Arena(rs.GameMode.SOCCAR,seed=7)
arena.set_mutator_config(replace(arena.config.mutators,boost_used_per_second=0.0,car_spawn_boost_amount=100.0))
car=arena.add_car(rs.Team.BLUE)
arena.set_car_boost(car,100.0)
arena.set_car_controls(car,rs.CarControls(boost=True))
arena.step(120)
assert arena.car_state(car).boost==100.0,"Unlimited boost validation failed"
assert arena.car_state(car).phys.position.z>0,"Soccar floor validation failed"
print("RocketSim physics validated")
PY
install -m 644 "$repo_dir/rocketsim_launch.py" "$root/launch.py"
mkdir -p "$apps"
cat > "$root/rocketsim" <<'SH'
#!/usr/bin/env bash
root="$(cd "$(dirname "$0")" && pwd)"
export TMPDIR="$root/tmp" XDG_CONFIG_HOME="$root" XDG_CACHE_HOME="$root/cache" XDG_DATA_HOME="$root/data" XDG_STATE_HOME="$root/state" __GL_SHADER_DISK_CACHE_PATH="$root/cache/nvidia"
runtime="$root/../rocketsim_launch.py"
[[ -f "$runtime" ]] || runtime="$root/launch.py"
export RL_MACRO_HOME="$(cd "$root/.." && pwd)"
exec "$root/.venv/bin/python" -u "$runtime" >> "$root/launch.log" 2>&1
SH
chmod +x "$root/rocketsim"
escaped=$(printf '%s' "$root" | sed 's/[\\"$`]/\\&/g;s/%/%%/g')
printf '[Desktop Entry]\nType=Application\nName=RocketSim\nExec="%s/rocketsim"\nIcon=applications-games\nTerminal=false\nCategories=Game;Simulation;\nX-RLMacro-Managed=true\n' "$escaped" > "$apps/rocketsim.desktop"
echo "RocketSim installed: $root"
