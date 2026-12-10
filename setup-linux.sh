#!/usr/bin/env bash
# Keep the entire installer isolated, including when accidentally pasted or sourced.
(
    if [ -z "${BASH_VERSION:-}" ]; then
        printf '%s\n' 'ERROR: Save setup-linux.sh as a file and run it using Bash; do not paste its source into the shell.' >&2
        exit 2
    fi
    case $- in
        *i*) printf '%s\n' 'ERROR: Run the saved setup script as a separate Bash process, not inside the interactive shell.' >&2; exit 2 ;;
    esac
    if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then
        printf '%s\n' 'ERROR: Execute setup-linux.sh instead of sourcing it.' >&2
        exit 2
    fi
    # The internal flag prevents recursive terminal launches.
    if [[ "${1:-}" == --in-terminal ]]; then
        shift
    elif [[ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" && -z "${SSH_CONNECTION:-}${SSH_TTY:-}" ]]; then
        script=$(realpath -- "${BASH_SOURCE[0]}") || exit 1
        bash_path=$(command -v bash) || exit 1
        # Use a separate Bash process, with an explicit interpreter and no
        # interactive startup files. Keep the output visible after setup.
        runner='
            "$@"
            rc=$?
            printf "\nRL Macro setup exit status: %s\n" "$rc"
            printf "Press Enter to close this terminal..."
            IFS= read -r _ || :
            exit "$rc"
        '
        if command -v konsole >/dev/null; then
            exec konsole --separate -e "$bash_path" --noprofile --norc -c "$runner" rl-macro-setup "$bash_path" --noprofile --norc "$script" --in-terminal "$@"
        elif command -v gnome-terminal >/dev/null; then
            exec gnome-terminal --wait -- "$bash_path" --noprofile --norc -c "$runner" rl-macro-setup "$bash_path" --noprofile --norc "$script" --in-terminal "$@"
        elif command -v xfce4-terminal >/dev/null; then
            exec xfce4-terminal --disable-server --execute "$bash_path" --noprofile --norc -c "$runner" rl-macro-setup "$bash_path" --noprofile --norc "$script" --in-terminal "$@"
        elif command -v xterm >/dev/null; then
            exec xterm -T 'RL Macro Setup' -e "$bash_path" --noprofile --norc -c "$runner" rl-macro-setup "$bash_path" --noprofile --norc "$script" --in-terminal "$@"
        else
            printf '%s\n' 'No supported graphical terminal found; continuing in the isolated Bash process.'
        fi
    fi

set -Eeuo pipefail
dest="${RL_MACRO_HOME:-$HOME/.local/share/rl-macro}"
repo=https://github.com/lamb0985/rl-macro.git
# Bootstrap before allocating the setup log; git clone requires an empty target.
bootstrap=""
if [[ ! -e "$dest" ]]; then
    mkdir -p "$(dirname "$dest")"
    bootstrap=$(git clone "$repo" "$dest" 2>&1) || { printf '%s\n' "$bootstrap" >&2; exit 1; }
fi
mkdir -p "$dest/tmp" "$dest/cache"
export TMPDIR="$dest/tmp" UV_PYTHON_INSTALL_DIR="$dest/cache/uv-python" UV_TOOL_DIR="$dest/cache/uv-tools"
log=$(mktemp "$dest/tmp/setup.XXXXXX") || exit 1
if [[ -n "$bootstrap" ]]; then printf '%s\n' "$bootstrap" | tee -a "$log"; fi
finish() {
    status=$?
    trap - EXIT
    if [[ -n ${WAYLAND_DISPLAY:-} ]] && command -v wl-copy >/dev/null && wl-copy < "$log"; then
        echo "Clipboard: copied."
    elif [[ -n ${DISPLAY:-} ]] && command -v xclip >/dev/null && xclip -selection clipboard < "$log"; then
        echo "Clipboard: copied."
    elif [[ -n ${DISPLAY:-} ]] && command -v xsel >/dev/null && xsel --clipboard --input < "$log"; then
        echo "Clipboard: copied."
    elif command -v pbcopy >/dev/null && pbcopy < "$log"; then
        echo "Clipboard: copied."
    elif [[ -t 1 ]] && command -v base64 >/dev/null && printf '\033]52;c;%s\a' "$(base64 < "$log" | tr -d '\n')" > /dev/tty; then
        echo "Clipboard: OSC52 attempted; success unverified."
    else
        echo "ERROR: Clipboard unavailable. Log retained at $log"
        exit "$status"
    fi
    echo "Log: $log"
    exit "$status"
}
trap finish EXIT
setup() {
    export PATH="$HOME/.local/bin:$PATH"
    mode=${1:-setup}
    case "$mode" in setup|build|launch) ;; *) echo "Invalid mode: $mode"; return 1;; esac
    repo=https://github.com/lamb0985/rl-macro.git
    dest="${RL_MACRO_HOME:-$HOME/.local/share/rl-macro}"
    command -v git >/dev/null || { echo "ERROR: Git is required."; return 1; }
    if [[ ! -e "$dest" ]]; then
        mkdir -p "$(dirname "$dest")"
        git clone "$repo" "$dest"
    elif [[ ! -d "$dest/.git" ]] || [[ "$(git -C "$dest" remote get-url origin)" != "$repo" ]]; then
        echo "ERROR: Existing directory is not the expected checkout: $dest"; return 1
    fi
    cd "$dest"
    export PIP_CACHE_DIR="$dest/cache/pip" UV_CACHE_DIR="$dest/cache/uv"
    if [[ "$mode" != launch ]]; then
        # Bundled presets are repository-managed; private macros are not.
        git restore --source=HEAD --staged --worktree -- presets/
        git pull --ff-only
        git restore --source=HEAD --staged --worktree -- presets/
        echo "Bundled presets synchronized:"
        git ls-files presets/
        if command -v uv >/dev/null; then
            [[ -x .venv/bin/python ]] || uv venv --python 3.12 --seed .venv
            uv pip install --python .venv/bin/python -r requirements.txt
        else
            command -v python3 >/dev/null || { echo "ERROR: Python or uv required."; return 1; }
            [[ -x .venv/bin/python ]] || python3 -m venv .venv
            .venv/bin/python -m pip install -r requirements.txt
        fi
    fi
    if [[ "$mode" != launch ]]; then
        bash "$dest/install-rocketsim.sh"
    fi
    .venv/bin/python -m compileall -q rl_macro.py mapping.py action_bindings.py blueprint.py
    if [[ "$mode" == build ]]; then
        .venv/bin/python -m pip install 'pyinstaller>=6,<7'
        .venv/bin/python -m PyInstaller --noconfirm --onedir --name RL-Macro --add-data 'presets:presets' --add-data "assets:assets" rl_macro.py
        echo "Build: $dest/dist/RL-Macro/RL-Macro"
        return
    fi
    [[ -w /dev/uinput ]] || echo "WARNING: /dev/uinput is not writable; controller playback may fail. No permissions changed."
    apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
    mkdir -p "$apps"
    launcher="$apps/rl-macro.desktop"
    if [[ ! -e "$launcher" ]] || grep -qx 'X-RLMacro-Managed=true' "$launcher"; then
        # Escape desktop-entry Exec double-quoted arguments.
        escaped=$(printf '%s' "$dest" | sed 's/[\\\"$`]/\\&/g;s/%/%%/g')
        # Icon is a desktop-entry string, not an Exec argument.
        icon_path=$(printf '%s' "$dest" | sed 's/\\/\\\\/g')
        printf '[Desktop Entry]\nType=Application\nName=RL Macro\nExec="%s/.venv/bin/python" "%s/rl_macro.py"\nIcon=%s/assets/rl-macro-icon.svg\nTerminal=false\nCategories=Game;Utility;\nX-RLMacro-Managed=true\n' "$escaped" "$escaped" "$icon_path" > "$launcher"
    else
        echo "Existing unrelated launcher retained: $launcher"
    fi
    # Keep the physical desktop shortcut synchronized with the managed menu entry.
    desktop=""
    if command -v xdg-user-dir >/dev/null; then
        desktop=$(xdg-user-dir DESKTOP) || desktop=""
    fi
    desktop="${desktop:-$HOME/Desktop}"
    if [[ "$desktop" != "$HOME" && "$desktop" == /* && -f "$launcher" && ! -L "$launcher" ]] && grep -qx 'X-RLMacro-Managed=true' "$launcher"; then
        mkdir -p "$desktop"
        desktop_launcher="$desktop/rl-macro.desktop"
        if [[ ! -L "$desktop_launcher" ]] && { [[ ! -e "$desktop_launcher" ]] || grep -qx 'X-RLMacro-Managed=true' "$desktop_launcher"; }; then
            cp -- "$launcher" "$desktop_launcher"
            chmod u+x "$desktop_launcher"
            echo "Desktop shortcut: $desktop_launcher"
        else
            echo "Existing unrelated desktop shortcut retained: $desktop_launcher"
        fi
    fi
    if [[ "${XDG_CURRENT_DESKTOP:-}" == *KDE* ]]; then
        if command -v kbuildsycoca6 >/dev/null; then
            kbuildsycoca6 --noincremental || echo "WARNING: KDE application cache refresh failed."
        elif command -v kbuildsycoca5 >/dev/null; then
            kbuildsycoca5 --noincremental || echo "WARNING: KDE application cache refresh failed."
        fi
    fi
    echo "Installed: $dest"
    echo "Application menu: RL Macro"
    echo "USB DualSense HID-BPF: first controller selection authorizes a root-owned helper for the current local user."
    nohup .venv/bin/python "$dest/rl_macro.py" > "$dest/launch.log" 2>&1 < /dev/null &
    echo "Launch requested. Runtime log: $dest/launch.log"
}
# Keep the setup exit status, including failures inside pipelines.
setup "${1:-setup}" > >(tee -a "$log") 2> >(tee -a "$log" >&2)
wait

)
