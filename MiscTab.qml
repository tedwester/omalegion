import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Column {
  id: root

  property var d: ({})
  property bool monochromeBarIcon: false
  property color foreground
  property color dim
  property color accentColor: Commons.Color.accent
  property string fontFamily
  property var run

  signal monochromeBarIconToggled()

  readonly property var system: d && d.system ? d.system : ({})
  readonly property var caps: d && d.caps ? d.caps : ({})
  readonly property var modules: caps.modules || ({})

  width: parent ? parent.width : implicitWidth
  spacing: Style.space(10)

  Text {
    textFormat: Text.PlainText
    text: "Appearance"
    color: root.dim
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
  }

  ToggleRow {
    width: parent.width
    title: "Monochrome bar icon"
    description: "Tint the bar logo to match other shell icons. The power-mode indicator dot stays colored."
    checked: root.monochromeBarIcon
    foreground: root.foreground
    dim: root.dim
    accentColor: root.accentColor
    fontFamily: root.fontFamily
    onToggled: root.monochromeBarIconToggled()
  }

  ToggleRow {
    width: parent.width
    title: root.system.privileged_outdated === true
      ? "Update passwordless hardware control"
      : "Passwordless hardware control"
    description: root.system.privileged === true
      ? "All hardware settings apply without password prompts."
      : (root.system.privileged_outdated === true
        ? "An older root helper is installed with broader permissions. Tap to replace it with the current restricted helper (one password prompt)."
        : "One-time setup with one password prompt. Installs a restricted rule so the plugin can write its own hardware settings.")
    checked: root.system.privileged === true
    enabled: root.system.privileged !== true || root.system.privileged_outdated === true
    foreground: root.foreground
    dim: root.dim
    accentColor: root.accentColor
    fontFamily: root.fontFamily
    onToggled: root.run(["--install-privileged"])
  }

  Text {
    textFormat: Text.PlainText
    text: "Requirements"
    color: root.foreground
    font.family: root.fontFamily
    font.pixelSize: Style.font.body
    font.bold: true
  }

  Text {
    textFormat: Text.PlainText
    width: parent.width
    text: "Kernel interfaces vary by model and kernel version. These drivers are alternatives for different features; not every laptop needs all of them."
    color: root.dim
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }

  Repeater {
    model: [
      { name: "legion_laptop", label: "Legion driver", hint: "Power modes, fans, tuning, GPU mode, LEDs" },
      { name: "ideapad_laptop", label: "Ideapad driver", hint: "Fn lock, USB charging, camera power" },
      { name: "lenovo_wmi_gamezone", label: "Gamezone WMI", hint: "Power modes and GPU capability data" },
      { name: "lenovo_wmi_other", label: "Other WMI", hint: "Capability flags and instant boot" }
    ]
    delegate: Text {
      required property var modelData
      textFormat: Text.PlainText
      width: parent.width
      text: (modules[modelData.name] === true ? "● " : "○ ") + modelData.label
        + " — " + (modules[modelData.name] === true ? "loaded" : "not detected")
        + " · " + modelData.hint
      color: modules[modelData.name] === true ? root.foreground : root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
      wrapMode: Text.Wrap
    }
  }
}
