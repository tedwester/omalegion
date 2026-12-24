import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Column {
  id: root

  property var d: ({})
  property color foreground
  property color dim
  property color urgent
  property color accentColor: Commons.Color.accent
  property string fontFamily
  property var run

  readonly property var input: d && d.input ? d.input : ({})

  width: parent ? parent.width : implicitWidth
  spacing: Style.space(10)

  Text {
    textFormat: Text.PlainText
    text: "Firmware Tuning"
    color: root.foreground
    font.family: root.fontFamily
    font.pixelSize: Style.font.body
    font.bold: true
  }

  Text {
    textFormat: Text.PlainText
    width: parent.width
    visible: !!(root.input.tuning && root.input.tuning.available === true)
    text: "Firmware values exposed by the Legion driver. Numeric controls are read-only until model-specific limits are verified."
    color: root.dim
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }

  Repeater {
    model: ["cpu_oc"]
    delegate: ToggleRow {
      required property var modelData
      property var control: input.tuning && input.tuning.controls
        ? input.tuning.controls[modelData] : null
      visible: control && control.available === true
      enabled: control && control.writable === true
      foreground: root.foreground
      dim: root.dim
      accentColor: root.accentColor
      fontFamily: root.fontFamily
      title: control ? control.label : ""
      description: "Firmware CPU overclock switch."
      checked: control && control.value === 1
      onToggled: root.run(["--set-tuning", modelData, control.value === 1 ? "0" : "1"])
    }
  }

  Repeater {
    model: ["cpu_longterm_powerlimit", "cpu_shortterm_powerlimit",
            "gpu_ctgp_powerlimit", "gpu_ppab_powerlimit", "gpu_temperature_limit"]
    delegate: Column {
      id: tuneRow
      required property var modelData
      property var control: input.tuning && input.tuning.controls
        ? input.tuning.controls[modelData] : null
      visible: control && control.available === true
      spacing: Style.space(4)
      width: parent.width

      Text {
        textFormat: Text.PlainText
        text: control ? (control.label + " · " + (control.value === null ? "Unknown" : control.value)) : ""
        color: root.dim
        font.family: root.fontFamily
        font.pixelSize: Style.font.caption
      }

      Text {
        textFormat: Text.PlainText
        width: parent.width
        text: tuneRow.control ? tuneRow.control.reason : ""
        color: root.dim
        font.family: root.fontFamily
        font.pixelSize: Style.font.caption
        wrapMode: Text.Wrap
      }
    }
  }
}
