# RL Macro

![RL Macro — Controller + KBM Macro Editor](assets/rl-macro-banner.svg)

Cross-platform Rocket League input sequence editor for Linux and Windows, with a Dracula interface and interactive blueprint-style input diagrams.

> **Development preview:** Source code is available. Linux keyboard/mouse preset playback has been user-tested successfully on Bazzite; broader hardware compatibility and Windows gameplay validation remain outstanding. Use macros only in environments where automation is permitted.

## Features

- SDL-based controller discovery and live input monitoring.
- Automatic controller-family selection with manual override: DualSense, DualShock 4, Xbox, 8BitDo and generic gamepads.
- Approved blueprint artwork for DualSense, Xbox, 8BitDo and keyboard/mouse, with clickable input regions and captured-input highlighting; schematic fallbacks for DualShock 4 and generic controllers.
- Separate physical input mapping and Rocket League action binding editors.
- Configurable global keyboard, mouse and controller triggers, with per-device macro assignments.
- Multi-macro dashboard with separate preset and custom sections, enable controls and individual execution tests.
- Editable press/release commands with millisecond delays and support for legacy analog values.
- Macro Execution Analyzer with expected and submitted timing, independent Linux KBM event capture, measured input holds and playback logs.
- Optional global zero-delay override; disabled by default.
- JSON profile import, custom macro editing, repeat playback and stop control.
- Linux persistent, separate virtual keyboard and mouse devices via evdev/uinput.
- Linux physical controller output through HID-BPF for standard USB DualSense only.
- Windows keyboard/mouse output implementation (gameplay validation pending).
- Persistent mapping configuration inside the installation directory.

## Blueprint mapping

Select Keyboard / Mouse or a discovered controller in the dashboard. Open **Rocket League Bindings** to configure logical actions such as Jump, Boost, Powerslide, Air Roll Left/Right, steering and pitch to match the game's settings. Logical action steps resolve to the configured controller or keyboard/mouse outputs at playback time. Controller discovery and blueprint layouts do not imply that every detected controller supports playback; see platform limitations below.

## Macro profiles

Six presets are bundled with RL Macro:

| Keyboard / mouse | Controller |
| --- | --- |
| Horse Dash | Speed Flip Left |
| Horse Dash 100% | Speed Flip Right |
| Speed Flip Left | |
| Speed Flip Right | |

The dashboard displays presets compatible with the selected output device. Custom macros can also be created or imported as JSON profiles through the dashboard. Custom macro files are stored separately from bundled presets in `~/.local/share/rl-macro/macros/`. Editing a preset creates a custom copy. Linux setup restores tracked bundled preset files during updates without overwriting private macro files.

### Sequence execution: PRESS, RELEASE and DELAY

- **PRESS:** Activates an input and keeps it active, until a RELEASE command for that input.
- **RELEASE:** Deactivates a PRESS input.
- **DELAY:** Determines how long to wait before executing the next command, without changing any active inputs.

This already allows multiple simultaneous inputs with independently controlled durations.

The delay is a field on each PRESS or RELEASE command, not a separate input action or an automatic release timer. An active input remains pressed until its explicit release (or playback cleanup when the macro finishes or is stopped).

### Execution settings and analyzer

**Execution Settings** offers an optional global override for all zero-millisecond command delays, including omitted delay fields in older macros. It is disabled by default. The editor displays one zero-delay value (0.000 ms). Nonzero delays and the separate initial delay are unchanged. The dashboard, editor and analyzer display the override status; changed delays are highlighted in the analyzer.

Use the waveform icon to open the Macro Execution Analyzer. It reports per-command programmed and effective delays, cumulative expected timestamps, submitted input events, measured hold durations and timing error. Linux keyboard/mouse tests independently observe OS input events via evdev; other backends may provide submission timestamps only. OS-level detection does not establish that a game received an event. Tests send actual inputs and repeating macros run one pass in the analyzer. The playback trace is saved to `~/.local/share/rl-macro/playback.log`.

### Known working baseline

The [stable-amc-2026-12-08 branch](https://github.com/lamb0985/rl-macro/tree/stable-amc-2026-12-08) preserves commit [`252dac8`](https://github.com/lamb0985/rl-macro/commit/252dac899b6df8e9ba60cc610c7a64bc13017cc9), the user-confirmed working Linux KBM baseline for AMC-converted presets as of December 8, 2026. It is a rollback reference, not a guarantee of compatibility with every system or controller.

## Getting started

### Automated setup

| Platform | Setup script | Default installation |
| --- | --- | --- |
| Linux | [Download setup-linux.sh](https://raw.githubusercontent.com/lamb0985/rl-macro/main/setup-linux.sh) | ~/.local/share/rl-macro |
| Windows | [Download setup-windows.cmd](https://raw.githubusercontent.com/lamb0985/rl-macro/main/setup-windows.cmd) | %LOCALAPPDATA%\\RL-Macro |

On Windows, save the CMD file and double-click it. On Linux, save the shell script and run it with Bash (or enable execution in your file manager and launch it in a terminal). Git and Python are prerequisites. Linux RocketSim requires a compatible binary wheel; Python 3.12 is recommended. Linux can use an existing uv installation to provision Python 3.12.

The default setup mode clones the project, fast-forward updates an existing checkout, creates an isolated environment, installs dependencies, checks Python syntax, creates a desktop application-menu or Start Menu entry, and requests application launch. The optional positional mode **build** creates a native PyInstaller folder distribution instead of launching; **launch** starts an existing installation. Builds are platform-specific, not cross-compiled. The destination can be overridden using the RL_MACRO_HOME environment variable.

Both setup scripts retain a diagnostic log and attempt to copy setup output to the clipboard. The setup scripts do not automatically elevate privileges or change input device permissions. Linux setup restores tracked files under `presets/` before and after a fast-forward update; local edits to those bundled files are discarded. Private macro files are stored separately. Driver setup and native build dependencies may still be required.

For manual installation, clone the repository, create an isolated Python environment, install [requirements.txt](requirements.txt), and launch [rl_macro.py](rl_macro.py) using that environment.

### RocketSim (Linux x86_64)

The main Linux setup installs both RL Macro and RocketSim. RocketSim uses Python binary wheels (3.0.0a2), Soccar meshes from RLGym 2.0.1, and the prebuilt 0.4.2 viewer from GitHub Releases. Rust and Cargo are used only by CI. Fresh installations require the published release asset, a compatible Python wheel (Python 3.12 recommended), network access, Git, curl and a working graphics runtime. Existing compatible viewers are reused.

Open **RocketSim** from the application menu or click **Launch RocketSim** in RL Macro. Each new simulator process reads the latest saved bindings; close and reopen it after changing assignments. Both applications run independently. Run Test in the analyzer opens the standalone viewer and sends logical macro inputs to its 120 Hz physics loop. Test OS Output remains separate. RocketSim is an offline physics approximation, not a guarantee of in-game timing.

RL Macro saves dashboard.json, macros and playback.log within its installation directory. RocketSim is installed entirely under the RL Macro installation directory (default: ~/.local/share/rl-macro/rl-simulation/). Its settings, renderer, Python environment, meshes, caches, logs and macro test messages remain there. Linux setup migrates legacy standalone assets and settings without overwriting existing files or deleting originals; the virtual environment is recreated at its new location. Desktop menu entries remain in the standard OS application directory.

### Linux

Keyboard/mouse playback uses separate persistent evdev/uinput devices, initialized at application startup and kept until shutdown. It requires access to the kernel's virtual input interface and readable input devices. Configure permissions according to your distribution's documentation.

Physical controller playback uses the HID-BPF backend and currently supports only a standard USB DualSense (Sony VID/PID `054c:0ce6`). Bluetooth and other controller models are not supported for this backend. A compatible Linux kernel and the helper's build/runtime dependencies are required. On immutable distributions such as Bazzite, prefer an isolated Python environment rather than modifying the system image. No automatic permission changes are performed by the application.

**HID-BPF authentication:** When initializing the physical controller backend, RL Macro may prompt for your system password through Polkit (`pkexec`). Elevated privileges are required to load and attach the HID-BPF helper to the supported physical controller. Authentication is normally required once per application session, not for every macro. Keyboard/mouse playback does not use the HID-BPF backend.

### Windows

Windows keyboard/mouse output is implemented through native Windows input APIs but remains unverified in gameplay. The repository contains virtual gamepad adapter code, but the current dashboard playback path does not support controller macro output on Windows. A standalone Windows executable is not currently published.

## Project structure

| File | Purpose |
| --- | --- |
| rl_macro.py | Main window, controller polling, sequence editor and playback |
| mapping.py | Physical controller mapping and input capture |
| action_bindings.py | Rocket League logical action binding editor |
| kbm_output.py | Persistent keyboard/mouse output adapter |
| trigger_input.py | Global keyboard/mouse input polling |
| hid_bpf_output.py | Linux physical DualSense output helper interface |
| hid_bpf/ | Native HID-BPF helper and build sources |
| presets/ | Bundled keyboard/mouse and controller macro profiles |
| blueprint.py | Approved artwork and Qt-rendered interactive hit regions |
| assets/ | Approved blueprint artwork, embedded in builds |
| tools/render_mapping.py | Offscreen Qt screenshot verification |
| requirements.txt | Python dependencies |
| setup-linux.sh | Linux setup, launcher and native build |
| setup-windows.cmd | Windows double-click setup and native build |

## Development status

- [x] Initial sequence editor and profile persistence
- [x] Controller discovery and family-specific blueprint layouts
- [x] Physical input capture and logical action configuration
- [ ] Full physical mapping integration into triggering
- [x] Keyboard/mouse playback and global triggers
- [x] Persistent Linux virtual keyboard/mouse devices
- [x] Physical controller playback for standard USB DualSense via HID-BPF
- [x] Multi-macro dashboard
- [x] Macro Execution Analyzer and global zero-delay settings
- [x] User-confirmed Linux KBM preset playback on Bazzite
- [ ] Broader controller support and Windows controller playback
- [ ] Additional mechanics and timing validation
- [ ] Broader Linux hardware testing, Windows gameplay validation and release packaging

The controller illustrations are schematic, not exact hardware drawings; 8BitDo models and generic controllers vary in physical layout. Virtual-device compatibility with games and other input software is not guaranteed. No anti-cheat bypass is provided or supported. Check the game's rules before using automated inputs.

