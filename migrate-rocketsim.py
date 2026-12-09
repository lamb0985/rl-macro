"""Non-destructive, repeatable migration of legacy RocketSim data."""
import shutil
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
home = Path.home()
legacy = home / ".local/share/rl-simulation"
root.mkdir(parents=True, exist_ok=True)
marker = root / ".legacy-migration-v1"

def copy_missing(source, target):
    if source.is_symlink():
        print("Skipped legacy symlink:", source)
        return
    if source.is_dir():
        if target.exists() and not target.is_dir():
            raise RuntimeError(f"Migration conflict: {target}")
        target.mkdir(parents=True, exist_ok=True)
        for child in source.iterdir():
            copy_missing(child, target / child.name)
    elif source.is_file() and not target.exists():
        shutil.copy2(source, target)

if not marker.exists():
    excluded = {".venv", ".session.lock", "launch.py", "rocketsim",
                "rl-macro-path.txt", "macro-test.json", "macro-test-status.json",
                "macro-test.claimed", "macro-test-status.tmp", "tmp", "__pycache__"}
    if legacy.is_dir() and legacy.resolve() != root:
        for item in legacy.iterdir():
            if item.name in excluded or item.name.startswith(".download."):
                continue
            copy_missing(item, root / item.name)
        print("Copied legacy RocketSim assets, settings and logs:", legacy)
    import os
    legacy_config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "rocketsim-vis"
    if legacy_config.is_dir() and legacy_config.resolve() != (root / "rocketsim-vis").resolve():
        copy_missing(legacy_config, root / "rocketsim-vis")
        print("Imported missing legacy viewer settings:", legacy_config)
    marker.write_text("Legacy assets copied without overwriting existing data.\n")
else:
    print("Legacy migration already completed.")
