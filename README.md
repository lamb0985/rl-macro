# RL Macro

Cross-platform Rocket League input sequence editor for Linux and Windows, with a Dracula interface and interactive blueprint-style input diagrams.

> **Development preview:** Source code is available. Neither platform has completed hardware or gameplay validation. Use macros only in environments where automation is permitted.

## Features

- SDL-based controller discovery and live input monitoring.
- Automatic controller-family selection with manual override: DualSense, DualShock 4, Xbox, 8BitDo and generic gamepads.
- Approved blueprint artwork for DualSense, Xbox, 8BitDo and keyboard/mouse, with clickable input regions and captured-input highlighting; schematic fallbacks for DualShock 4 and generic controllers.
- Separate physical input mapping and Rocket League action binding editors.
- Configurable controller button or two-button triggers.
- Editable press/release, analog values and millisecond delays.
- JSON profile import/export, repeat playback and stop control.
- Linux virtual gamepad output via evdev/uinput; Windows output via vgamepad.
- Persistent mapping configuration in the user's home directory.

## Blueprint mapping

Open **Controller mapping** to select a device family and capture physical inputs. Open **Rocket League bindings** to configure logical actions such as Jump, Boost, Powerslide, Air Roll Left/Right, steering and pitch to match the game's settings. The keyboard/mouse diagram and binding fields are available for configuration, but global KBM triggering and KBM playback are not implemented yet.

Logical action steps resolve to configured controller outputs at playback time. Physical mapping capture is not yet wired into the raw-index macro trigger system.

## Macro profiles

Six presets are bundled with RL Macro:

| Keyboard / mouse | Controller |
| --- | --- |
| Horse Dash | Speed Flip Left |
| Horse Dash 100 | Speed Flip Right |
| Speed Flip Left | |
| Speed Flip Right | |

The dashboard displays presets compatible with the selected output device. Custom macros can also be created or imported as JSON profiles through the dashboard. Custom macro files are stored separately from bundled presets.

### Sequence execution: PRESS, RELEASE and DELAY

- **PRESS:** Activates an input and keeps it active, until a RELEASE command for that input.
- **RELEASE:** Deactivates a PRESS input.
- **DELAY:** Determines how long to wait before executing the next command, without changing any active inputs.

This already allows multiple simultaneous inputs with independently controlled durations.

The delay is a field on each PRESS or RELEASE command, not a separate input action or an automatic release timer. An active input remains pressed until its explicit release (or playback cleanup when the macro finishes or is stopped).

## Getting started

### Automated setup

| Platform | Setup script | Default installation |
| --- | --- | --- |
| Linux | [Download setup-linux.sh](https://raw.githubusercontent.com/lamb0985/rl-macro/main/setup-linux.sh) | ~/.local/share/rl-macro |
| Windows | [Download setup-windows.cmd](https://raw.githubusercontent.com/lamb0985/rl-macro/main/setup-windows.cmd) | %LOCALAPPDATA%\\RL-Macro |

On Windows, save the CMD file and double-click it. On Linux, save the shell script and run it with Bash (or enable execution in your file manager and launch it in a terminal). Git and Python 3.10+ are prerequisites; Linux can use an existing uv installation to provision Python 3.12.

The default setup mode clones the project, fast-forward updates an existing checkout, creates an isolated environment, installs dependencies, checks Python syntax, creates a desktop application-menu or Start Menu entry, and requests application launch. The optional positional mode **build** creates a native PyInstaller folder distribution instead of launching; **launch** starts an existing installation. Builds are platform-specific, not cross-compiled. The destination can be overridden using the RL_MACRO_HOME environment variable.

Both setup scripts retain a diagnostic log and attempt to copy setup output to the clipboard. They do not automatically elevate privileges, change input device permissions, or reset Git checkouts. Driver setup and native build dependencies may still be required.

For manual installation, clone the repository, create an isolated Python environment, install [requirements.txt](requirements.txt), and launch [rl_macro.py](rl_macro.py) using that environment.

### Linux

The current backend uses evdev/uinput and requires access to the kernel's virtual input interface. Configure permissions according to your distribution's documentation. On immutable distributions such as Bazzite, prefer an isolated Python environment rather than modifying the system image. No automatic permission changes are performed by the application.

**HID-BPF authentication:** When initializing the physical controller backend, RL Macro may prompt for your system password through Polkit (`pkexec`). Elevated privileges are required to load and attach the HID-BPF helper to the supported physical controller. Authentication is normally required once per application session, not for every macro. Keyboard/mouse playback does not use the HID-BPF backend.

### Windows

The current backend uses vgamepad and its supported virtual Xbox controller driver. Follow the driver installation requirements from the vgamepad project. A standalone Windows executable is not currently published.

## Project structure

| File | Purpose |
| --- | --- |
| rl_macro.py | Main window, controller polling, sequence editor and playback |
| mapping.py | Physical controller mapping and input capture |
| action_bindings.py | Rocket League logical action binding editor |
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
- [ ] Keyboard/mouse playback and global triggers
- [ ] Persistent virtual controller and physical-controller passthrough
- [ ] Multi-macro dashboard
- [ ] Additional mechanics and timing validation
- [ ] Windows and Linux hardware testing and release packaging

The controller illustrations are schematic, not exact hardware drawings; 8BitDo models and generic controllers vary in physical layout. Virtual-device compatibility with games and other input software is not guaranteed. No anti-cheat bypass is provided or supported. Check the game's rules before using automated inputs.

