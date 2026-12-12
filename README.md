# RL Macro

![RL Macro — Controller + KBM Macro Editor](assets/rl-macro-banner.svg)

RL Macro is a Linux and Windows input sequence editor with a Dracula-themed dashboard, controller and keyboard/mouse bindings, custom macros, systemwide turbo assignments, and input timing analysis.

**Development preview:** Linux keyboard/mouse playback has been user-tested on Bazzite. Windows gameplay and broader controller compatibility remain unverified. Use automation only where permitted.

> [!CAUTION]
> **ACCOUNT BAN WARNING:** Running RL Macro with Rocket League while Easy Anti-Cheat (EAC) is enabled WILL get your account banned. Treat this as a strict usage warning, not a guarantee of any particular enforcement outcome or duration. Do not use RL Macro with EAC enabled. This project is intended for offline testing in RocketSim or permitted offline Rocket League sessions with EAC disabled. Disabling EAC does not guarantee immunity from enforcement or authorize online automation. Use only where permitted.

## Installation

| Platform | Installer | Default installation directory |
| --- | --- | --- |
| Linux (x86_64) | [Download setup-linux.sh](https://raw.githubusercontent.com/lamb0985/rl-macro/main/setup-linux.sh) | `~/.local/share/rl-macro` |
| Windows | [Download setup-windows.cmd](https://raw.githubusercontent.com/lamb0985/rl-macro/main/setup-windows.cmd) | `%LOCALAPPDATA%\RL-Macro` |

### Linux

1. Install Git, curl, Python 3 (3.12 recommended) and the Python venv support provided by your distribution. An existing uv installation can create the Python 3.12 virtual environment. Python 3 is also needed by the RocketSim migration script.
2. Download the Linux setup script using the link above and save it as `setup-linux.sh`.
3. Open its containing folder in your file manager. If necessary, enable execution in the file properties and launch it in a terminal using Bash.
4. The installer clones or updates the repository, creates the isolated Python environment, installs dependencies and RocketSim, checks Python syntax, creates the RL Macro application-menu shortcut with its icon, and launches RL Macro.
5. For subsequent launches, open **RL Macro** from your application menu.

Linux setup requires a compatible graphics runtime and network access. The included RocketSim installer currently requires x86_64 Linux, compatible Python wheels and the published viewer release. Keyboard/mouse output requires access to readable input devices and `/dev/uinput`. The setup script does not change device permissions or automatically elevate privileges.

### Windows

1. Install [Git for Windows](https://git-scm.com/download/win) and [Python 3](https://www.python.org/downloads/windows/) (including the Python launcher or PATH support).
2. Download `setup-windows.cmd` using the link above.
3. Double-click the downloaded file. It clones or updates the repository, creates the Python environment, installs dependencies, checks syntax, creates a Start Menu shortcut and launches the program.
4. For subsequent launches, open **RL Macro** from the Start Menu.

Windows keyboard/mouse output is implemented but has not been verified in gameplay. Controller macro output through the dashboard is currently Linux-only. RocketSim is not installed by the Windows setup script.

### Updating, launching and building

Close the application before running the latest installer again to update it. The installers use fast-forward Git updates and preserve private macro files. Linux setup restores tracked bundled presets, so do not edit those files directly; use the pencil button to create a custom copy instead.

The setup scripts accept an optional positional mode:

| Mode | Purpose |
| --- | --- |
| `setup` (default) | Install or update, then launch |
| `launch` | Launch an existing installation |
| `build` | Create a native PyInstaller folder distribution |

Builds are platform-specific and stored under `dist/RL-Macro/`. No standalone Windows executable is currently published. Set the `RL_MACRO_HOME` environment variable before setup to choose a different installation directory.

Both installers retain setup logs and attempt to copy their output to the clipboard. Linux runtime output is written to `launch.log` in the installation directory.

## First-time configuration

1. Select your desired output device from the dashboard dropdown: **Keyboard / Mouse** or a connected controller.
2. Open **Rocket League Bindings** and match each logical action to the corresponding input in your game settings.
3. Select Save. Logical macro actions resolve to these configured outputs at playback time.
4. Assign a physical trigger to a macro and enable its checkbox. Trigger dropdowns include keyboard, mouse and controller inputs; controller labels follow the selected or detected controller family.
5. Use the waveform test icon for offline simulation or timing analysis before relying on a sequence. Use **Stop** to cancel active playback.

The bindings editor provides interactive controller or keyboard/mouse artwork and live input detection for a selected supported controller. Controller discovery is separate from controller output support.

## Dashboard controls

| Control | Purpose |
| --- | --- |
| Enabled checkbox | Enable or disable the row's assigned trigger |
| Trigger dropdown | Choose the physical input that activates the row |
| Pencil icon | Edit a custom macro or turbo delay; copy a preset into custom macros |
| Red X icon | Delete a custom macro or turbo entry after confirmation |
| Waveform icon | Open the corresponding test dialog |
| Stop | Cancel current playback |

Preset deletion is not supported by the application; its delete icon is disabled. The dashboard displays presets for the selected output type.

## Bundled presets

| Keyboard / mouse | Controller |
| --- | --- |
| Horse Dash 100% | Horse Dash 100% |
| Speed Flip Left | Speed Flip Left |
| Speed Flip Right | Speed Flip Right |

## Custom macros

Select **Create custom macro** to open the sequence editor, or use **Import macro** to load a JSON profile. The pencil icon on a bundled preset creates an editable custom copy without modifying the original preset.

The editor supports an initial delay, individual command delays with three decimal places, row insertion and deletion, and reordering by dragging row numbers.

- **Press:** Activate the selected input and keep it active until explicitly released or playback cleanup.
- **Release:** Deactivate the selected input.
- **Delay:** Wait without changing active inputs.

A delay on a press or release command is the wait before the next command, not an automatic release timer. Multiple inputs can remain active simultaneously.

The activation modes are **Fire Once**, **Fire While Held**, and **Toggle**. Toggle mode supports an optional repeat range. Use the editor's Repeat From and Repeat To controls to configure it. Review your sequence before saving.

**Convert AMC** imports supported Keyran AMC commands through a source-key-to-logical-action mapping dialog. Confirm the mapping, then export JSON or convert and import into the custom macro list. Some loop patterns require explicit conversion and do not preserve exact finite-loop semantics.

## Turbo

Turbo assignments are stored systemwide across output-device selections rather than separately for every controller.

1. Click **Add Turbo** below the Turbo section, choose an action and delay in the dialog, and click Save.
2. Choose its physical trigger and enable its checkbox.
3. Click the pencil icon to edit its delay. New entries default to **8.333 ms**, with three decimal places.
4. Hold the assigned trigger to repeat the action; release it to stop. The configured delay applies to each press/release edge, not the entire cycle.
5. Use the waveform icon to open the offline RocketSim turbo test, or the red X to remove the entry.

Output still follows the selected dashboard device and its configured action bindings. The current playback worker handles one active macro or turbo sequence at a time. Turbo is not a universal remapping of every OS key. Ball Camera cannot be tested as a RocketSim physics action.

## Execution settings and testing

**Execution Settings** provides an optional global override for zero-millisecond macro command delays (disabled by default, configured value initially 1 ms). Nonzero delays and the separate initial delay are unaffected. **Preserve Physically Held Inputs** can skip a complete macro press/release pair when the corresponding keyboard/mouse input is already physically held, retaining programmed delays.

The macro waveform icon opens the **Macro Execution Analyzer**. It reports programmed and effective delays, expected and submitted timestamps, measured holds and timing error. Linux keyboard/mouse tests independently observe virtual-device events through evdev; other backends may provide submission timestamps only. OS-output tests send real inputs, so use an appropriate test environment. Repeating macros are analyzed for one pass.

### RocketSim (Linux)

Open **RocketSim** from the application menu or click **Launch RocketSim** in RL Macro. The standalone viewer runs independently and reads saved bindings at startup; restart the viewer after changing bindings.

Use **Run Test** in the macro analyzer for offline simulation and **Test OS Output** for the separate operating-system output test. Turbo tests report physical trigger state, simulated press/release state, completed cycles and actual physics interval. The simulator operates at 120 Hz, so simulated transitions are quantized to physics ticks. Simulation is not a guarantee of in-game timing.

Linux setup installs RocketSim 3.0.0a2, Soccar meshes from RLGym 2.0.1 and the prebuilt viewer 0.4.2 from GitHub Releases. It requires a compatible Python wheel and graphics runtime; Rust and Cargo are only used by CI.

## Platform compatibility

| Capability | Linux | Windows |
| --- | --- | --- |
| Keyboard/mouse macro output | Persistent evdev/uinput devices | Native input APIs; gameplay unverified |
| Controller discovery | SDL | SDL |
| Physical controller macro output | Standard USB DualSense only (HID-BPF) | Not supported by current dashboard |
| Offline RocketSim viewer | x86_64 | Not installed |

Linux physical controller output currently supports Sony USB DualSense VID/PID `054c:0ce6`. Bluetooth and other controller models are not supported by this backend. A compatible kernel and helper build/runtime dependencies are required. Controller input detection does not guarantee output support.

On first USB DualSense selection, RL Macro builds the HID-BPF helper as the ordinary user (requires Podman and kernel BTF), then requests administrator authentication through Polkit (`pkexec`) to install a root-owned copy and a narrowly scoped authorization rule. Subsequent controller selections, application restarts, and reboots reuse that authorization for the same active local user. A helper-source or kernel-release change may require rebuilding and authorizing the replacement; missing or revoked permissions may also require authentication. If authorization fails, reselect the controller to retry. The helper lives under `/var/lib/rl-macro/hid-bpf/<uid>/loader`; the per-user rule lives at `/etc/polkit-1/rules.d/49-rl-macro-hid-<uid>.rules`. The rule authorizes only the exact installed helper, not arbitrary commands. The application remains unprivileged and closes its BPF link on exit. An administrator can revoke persistent authorization by removing the matching rule. Keyboard/mouse playback does not use this backend. On immutable Linux distributions such as Bazzite, use the isolated environment rather than modifying the system image.

## Configuration and logs

All paths below are relative to the installation directory.

| Path | Contents |
| --- | --- |
| `dashboard.json` | Device selection, action mappings, macro triggers, turbo assignments and execution settings |
| `macros/` | Private custom macro JSON files |
| `presets/` | Repository-managed bundled macros |
| `converted/` | Exported AMC conversions |
| `playback.log` | Playback timing and input trace |
| `launch.log` | Linux application runtime log |
| `rl-simulation/` | Linux RocketSim environment, viewer, configuration, caches and logs |

Back up private configuration and macros before troubleshooting or reinstalling. Linux setup migrates legacy standalone RocketSim assets without deleting originals or overwriting existing destination files.

## Project structure

| File | Purpose |
| --- | --- |
| `rl_macro.py` | Dashboard, sequence editor, turbo, analysis and playback |
| `mapping.py`, `blueprint.py` | Controller naming, input mapping and interactive diagrams |
| `action_bindings.py` | Logical action definitions and binding editor |
| `kbm_output.py`, `trigger_input.py` | Keyboard/mouse output and global input polling |
| `hid_bpf_output.py`, `hid_bpf/` | Linux USB DualSense output backend |
| `amc_converter.py` | AMC conversion |
| `rocketsim_launch.py` | Standalone simulator integration |
| `assets/` | Branding, checkbox and blueprint artwork |
| `setup-linux.sh`, `setup-windows.cmd` | Installation, updates, launching and native builds |

## Development status

The historical [stable-amc-2026-12-08 branch](https://github.com/lamb0985/rl-macro/tree/stable-amc-2026-12-08) preserves the user-tested Linux KBM baseline at [252dac8](https://github.com/lamb0985/rl-macro/commit/252dac899b6df8e9ba60cc610c7a64bc13017cc9). It is a rollback reference, not a compatibility guarantee.

Broader hardware testing, full physical mapping integration, Windows gameplay and controller output, and additional timing validation remain outstanding. Controller illustrations are schematic and layouts can vary by model. No anti-cheat bypass is provided or supported.

## Credits and third-party licenses

RL Macro uses Python, Qt/PySide6, pygame-ce, SDL, evdev, vgamepad, RocketSim, RLGym, the Dracula palette and other development and build tools. See [Third-party acknowledgments and licensing](THIRD_PARTY_NOTICES.md) for upstream credits, license references and redistribution considerations. RL Macro is an independent project and is not endorsed by the game or controller manufacturers.
