# Third-party acknowledgments and licensing

RL Macro uses and interoperates with the following independent projects. Credit belongs to their respective authors and contributors. Links lead to upstream projects or licensing information; the terms accompanying the exact installed version govern its use.

## Runtime and interface

| Project | Contribution | License / terms |
| --- | --- | --- |
| [Python](https://www.python.org/) / Python Software Foundation | Language and runtime | [PSF license and bundled notices](https://docs.python.org/3/license.html) |
| [Qt for Python / PySide6](https://doc.qt.io/qtforpython-6/) / The Qt Company and contributors | GUI toolkit | [Qt licensing](https://doc.qt.io/qt-6/licensing.html), including applicable LGPL/GPL or commercial terms; [third-party notices](https://doc.qt.io/qtforpython-6/licenses.html) |
| [pygame Community Edition](https://github.com/pygame-community/pygame-ce) | Controller discovery and input polling | LGPL-2.1-or-later |
| [SDL](https://www.libsdl.org/) | Underlying controller and multimedia support | [zlib license for SDL 2 and newer](https://www.libsdl.org/license.php) |
| [python-evdev](https://github.com/gvalkov/python-evdev) / Georgi Valkov and contributors | Linux input capture and virtual input devices | [Upstream license](https://github.com/gvalkov/python-evdev/blob/main/LICENSE) |
| [vgamepad](https://github.com/yannbouteiller/vgamepad) / Yann Bouteiller and contributors | Virtual gamepad adapter dependency | [MIT](https://github.com/yannbouteiller/vgamepad/blob/main/LICENSE); underlying driver components have separate terms |
| [ViGEmBus](https://github.com/nefarius/ViGEmBus) / Nefarius and contributors | Windows virtual controller driver used by vgamepad where applicable | Upstream driver license; not an assertion of supported Windows controller playback |
| [Dracula Theme](https://github.com/dracula/dracula-theme) / Zeno Rocha and contributors | Color palette inspiration | MIT |

## Offline simulation

| Project | Contribution | License / terms |
| --- | --- | --- |
| [RocketSim](https://github.com/ZealanL/RocketSim) / ZealanL and contributors | Physics simulation | [MIT](https://github.com/ZealanL/RocketSim/blob/main/LICENSE); see upstream usage and legal notices |
| [rocketsim-py](https://github.com/VirxEC/rocketsim-py) / VirxEC and contributors | Python bindings (rocketsim 3.0.0a2) | Upstream MIT license; [package release](https://pypi.org/project/rocketsim/3.0.0a2/) |
| [rocketsim_viewer](https://crates.io/crates/rocketsim_viewer/0.4.2) / upstream authors and contributors | Standalone viewer, built from pinned 0.4.2 crate | Exact crate license and bundled dependency notices must be checked for redistribution |
| [RLGym](https://github.com/RLGym/RLGym) / RLGym contributors | Soccar mesh files obtained from rlgym-rocket-league 2.0.1 | Apache-2.0 for the package; separate rights in game-derived assets must be assessed |

RocketSim is used for offline simulation. The upstream author's usage and legal notices should be respected. Attribution to the package supplying arena meshes does not establish permission to redistribute underlying game assets.

## Development, build and integration tools

- [Linux kernel / HID-BPF / uinput](https://www.kernel.org/), [libbpf](https://github.com/libbpf/libbpf), [bpftool](https://github.com/libbpf/bpftool), [LLVM/Clang](https://llvm.org/), [GCC](https://gcc.gnu.org/), [elfutils](https://sourceware.org/elfutils/), [zlib](https://zlib.net/) and [Fedora](https://fedoraproject.org/): native helper build and runtime infrastructure. Each has its own licensing terms. The repository's existing HID-BPF C sources bear GPL-2.0 SPDX identifiers.
- [PyInstaller](https://pyinstaller.org/): optional application packaging, subject to its [GPL exception and other applicable terms](https://pyinstaller.org/en/stable/license.html).
- [Rust](https://www.rust-lang.org/) and [Cargo](https://doc.rust-lang.org/cargo/): viewer compilation in CI.
- [Git](https://git-scm.com/), [GitHub Actions](https://github.com/features/actions), [GitHub CLI](https://cli.github.com/), [pip](https://pip.pypa.io/), [uv](https://docs.astral.sh/uv/), [curl](https://curl.se/), Bash and standard operating-system utilities: setup, version control, packaging and release automation.
- [Keyran](https://keyran.net/): AMC input format interoperability. This does not imply that Keyran software is bundled or that its macro library is licensed for redistribution.
- [OpenAI ChatGPT](https://openai.com/chatgpt/): AI-assisted development and branding design.

## Trademarks and artwork

Rocket League, Psyonix, Epic Games, PlayStation, DualSense, DualShock, Xbox, Windows and 8BitDo are names or marks of their respective owners. RL Macro is an independent project and is not affiliated with, sponsored by, or endorsed by these companies or third-party projects. Names are used for compatibility and identification. Controller diagrams and branding are illustrative; no claim is made to third-party trademarks or game assets. The original authors and redistribution permissions for imported macro sequences and any reference artwork must be confirmed separately where applicable.

## Redistribution checklist

This acknowledgment is not a complete software bill of materials or a substitute for required license texts, copyright notices, source offers, relinking rights or other redistribution conditions. Before distributing native packages or the prebuilt viewer, inventory the exact dependency versions (including transitive dependencies), retain their applicable notices and license texts, and satisfy the relevant licenses. Review the rights to game-derived assets separately. This document does not assign a license to RL Macro or change existing source-file license identifiers.
