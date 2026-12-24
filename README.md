# Legion Toolkit

An [Omarchy](https://omarchy.org/) bar widget that adds a Lenovo Legion control
center to the shell. Click the bar icon to open a panel with overview, power,
GPU, battery, cooling, input, tuning, lighting, and misc controls synced with
your laptop firmware and Omarchy's battery profile.

License: [MIT](LICENSE).

The bar and panel logo is from
[LenovoLegionToolkit](https://github.com/LenovoLegionToolkit-Team/LenovoLegionToolkit)
(`assets/logo.png`).

## Features

### Bar widget

- Compact Legion icon on the bar with live tooltip (power mode, battery
  profile, CPU temperature).
- Icon badge reflects the power mode (blue = quiet, white =
  balanced, red = performance, purple = extreme/custom). Optional monochrome
  bar icon in the Misc tab.
- Click to open or close the control panel.

### Overview

- Power mode, CPU temperature and average clock, dual Legion fan RPM (with
  Full-speed indicator), GPU temperature/mode/wattage, memory usage, root
  storage usage with NVMe temperature, and battery bar with charge/discharge
  time estimate.
- System footer showing load average, uptime, BIOS version, and kernel version.
- Click the Power Mode, CPU, Fans, GPU, or Battery cards to jump straight to
  their tab.

### Input

- Fn Lock and touchpad on/off. With the `legion-laptop` module the
  touchpad switches in firmware; without it, the toggle applies to the
  Hyprland session instead.
- Microphone and speaker mute, plus speaker volume presets (via PipeWire).
- Flip to Start: boot the laptop by opening the lid (UEFI setting).

Every control checks what your machine supports and
only shows what is available.

### Power

- Legion thermal modes (Quiet, Balanced, Performance, Custom) via
  `platform_profile`, synced with Omarchy's power-profiles-daemon battery
  panel.
- Custom mode PPT (power limit) tuning when supported. Entering Custom mode
  needs the `legion-laptop` kernel module (see Requirements). With the
  module loaded, Extreme is not offered because the module does not expose
  it.

### GPU

- Hybrid / iGPU-only / Hybrid-auto / Discrete GPU working modes with the
  `legion-laptop` module and firmware support (detection only without it;
  switching modes may need a reboot).
- G-Sync toggle, dGPU deactivate, capability-gated **Firmware GPU overclock**
  switch (no core/memory clock offsets; requires GPU OC enabled in BIOS), and
  active GPU process list.

### Battery

- Charge modes (normal, conservation, rapid charge, overnight).
- Charge thresholds (`charge_control_start_threshold` /
  `charge_control_end_threshold` presets, or stop-only when start is absent).
- Always-on USB charging toggle.

### Cooling

- Silent / Balanced / Maximum fan presets. With the `legion-laptop`
  module they program the firmware fan curve (your previous curve is
  restored when you switch back to Automatic); without it, fans are
  read-only on most kernels.
- Adjustable firmware fan curve (point count read from the driver; editable on
  the `level` backend only), same model as Legion Toolkit (speeds only; the
  temperature steps are fixed in firmware). Drag points directly on the graph.
- Full-speed fans toggle (Custom power mode required to turn on; can be turned
  off in any mode).
- Live thermal sensors and short temperature/fan history charts.

### Tuning

- Capability-gated firmware `cpu_oc` switch (shown only when firmware reports
  support and a readable status).
- Read-only display of numeric WMI tuning limits (`PL1`, `PL2`, GPU CTGP/PPAB,
  and GPU temperature limit) until model-specific bounds are verified.

### Lighting

- Spectrum (per-key RGB) keyboards detected automatically with live key layout
  and state read from firmware: on/off, brightness (1–9), profile slots (same
  slots `Fn+Space` cycles), firmware effects with friendly names and
  contextual color/speed/direction controls, live per-key paint preview, and
  per-key painting on an annotated layout grid (with 1-zone and 24-zone layout
  handling).
- 4-zone RGB preset support and white keyboard backlight level controls on
  non-Spectrum Lenovo keyboards.
- Lid logo backlight toggle when supported by hardware.
- Optional **Aurora Sync** to sample the Wayland screen and project colors onto
  the keyboard (requires `grim` and Python `Pillow`; hidden on unsupported
  keyboards).
- Lighting tab changes apply silently without flashing the top notification
  banner.

### Misc

- Monochrome bar icon toggle.
- **Requirements** diagnostic showing which Linux kernel drivers are loaded
  (`legion_laptop`, `ideapad_laptop`, `lenovo_wmi_gamezone`,
  `lenovo_wmi_other`).
- Passwordless hardware control: one-time setup (one password prompt) that
  installs a restricted sudo rule so every hardware setting applies without
  further prompts. The sudo rule is per-user and limited to the bundled
  helper's subcommands; keyboard lighting access follows your login session
  (systemd `uaccess`), so other local accounts get no raw keyboard access
  from this setup. To remove it later, delete `/etc/sudoers.d/omalegion`,
  `/usr/local/bin/omalegion-write`, and
  `/etc/udev/rules.d/60-omalegion-rgb.rules`.

## Requirements

- Omarchy 4 (Quattro) or newer with the current shell plugin API.
- A Lenovo Legion or LOQ laptop with Linux sysfs support
  (`lenovo-wmi-gamezone` or equivalent `platform_profile` interface).
  Other Lenovo laptops (Yoga, IdeaPad) work with graceful degradation:
  monitoring, battery, and input controls function while Legion-only
  firmware features hide themselves.
- `python3` on `PATH` (used by the bundled hardware engine).
- `pkexec` (PolicyKit) for system writes when direct writes are not
  permitted, and `sudo` for the optional passwordless setup in Misc.

Lenovo Energy Management and Lenovo Vantage Gaming Feature Driver are
Windows-only LLT dependencies; they are not required on Linux. Linux feature
availability is determined by the kernel interfaces shown in Misc >
Requirements.

Optional:

- [`legion-laptop`](https://github.com/johnfanv2/LenovoLegionLinux) kernel
  module for Custom power mode and firmware fan curves. Without it, fan RPM
  is read-only on many kernels and the firmware rejects entering Custom
  mode. On Arch-based systems the panel offers a one-tap installer for the
  `lenovolegionlinux-dkms-git` AUR package wherever the module is needed.
- `grim` and Python `Pillow` for Aurora Sync. These are not needed for normal
  keyboard lighting; Aurora stays unavailable without them.

## Installation

```bash
omarchy plugin add https://github.com/tedwester/omalegion.git --enable --yes
```

Omarchy clones the repository into
`~/.config/omarchy/plugins/tedwester.legion/` and enables the widget on the
right bar section by default.

If the icon does not appear after install:

```bash
omarchy bar put tedwester.legion --section right --after omarchy.tray
```

### Manual installation

Copy the complete plugin directory to
`~/.config/omarchy/plugins/tedwester.legion/`, then run:

```bash
omarchy-shell shell rescanPlugins
omarchy plugin enable tedwester.legion --section right
```

## Usage

- Click the Legion icon on the bar to open or close the panel.
- Switch tabs: Overview, Power, GPU, Battery, Cooling, Input, Tuning,
  Lighting, Misc (`Tab` and `Shift+Tab` cycle through them).
- The panel updates live on audio and power-supply events and re-checks
  sensors every 10 seconds. Press `R` to refresh immediately.
- Without the passwordless setup in Misc, changes that write to system
  settings may prompt for your password via PolicyKit.
- Press `Escape` to close the panel.

## Uninstalling

```bash
omarchy plugin remove tedwester.legion --yes
```

This disables the plugin and removes it from the shell. The plugin also stores
rolling thermal history at `~/.config/omarchy/legion_history.json` and toggle
state at `~/.config/omarchy/legion_state.json`. Delete those files manually
if you no longer want the stored data.

## What the plugin writes

- Sysfs and UEFI nodes under `/sys/` (power profile, GPU mode, battery
  settings, fan controls, Flip to Start) only when you change a setting in
  the panel.
- Audio and touchpad changes apply at runtime via PipeWire and Hyprland and
  are not persisted to disk (a Hyprland reload re-enables the touchpad).
- `~/.config/omarchy/legion_history.json` for short in-panel temperature and
  fan charts.
- `~/.config/omarchy/legion_state.json` for panel state (for example
  overnight charging, touchpad and fan settings, the saved fan curve, and
  keyboard/logo lighting state), plus lock files in the same directory
  (`legion_engine.lock`, `legion_state.lock`, `legion_history.lock`).
- `~/.local/state/omarchy/legion_aurora.pid` and `legion_aurora.log` when
  Aurora Sync is running.
- `~/.local/state/omarchy/powerprofiles/ac` and `.../battery` to remember
  the chosen battery profile per power source, like Omarchy's own panel.
- Only via the optional passwordless setup in Misc (one password prompt):
  `/usr/local/bin/omalegion-write` (root-owned helper),
  `/etc/sudoers.d/omalegion` (per-user, helper subcommands only), and
  `/etc/udev/rules.d/60-omalegion-rgb.rules` (keyboard access scoped to
  your login session). Re-run the setup after updates so the installed
  helper matches this repository; remove the three files above to fully
  undo the setup.

Enabling or disabling the plugin does not modify your bar layout beyond what
Omarchy's plugin enable flow already manages.
