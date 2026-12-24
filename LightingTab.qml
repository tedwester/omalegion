import QtQuick
import QtQuick.Layouts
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

  property var selectedKeys: []
  property var keyRows: []

  readonly property var lighting: d && d.lighting ? d.lighting : ({})
  readonly property var kbd: lighting.keyboard || ({})
  readonly property var kbdLast: root.kbd.last || ({})
  readonly property var keymap: kbd.keymap || ({})
  readonly property var keyColors: kbd.key_colors || ({})
  readonly property var colorHex: kbd.color_hex || ({})
  readonly property bool auroraRunning: !!(root.lighting.aurora && root.lighting.aurora.running === true)

  readonly property string activeEffect: root.auroraRunning ? "" : (root.kbdLast.effect || "")
  readonly property string activeColor: root.kbdLast.color || ""
  readonly property bool hasCustomKeys: !root.auroraRunning && root.kbdLast.custom_keys === true
  readonly property var colorEffects: root.kbd.color_effects || []
  readonly property var speedEffects: root.kbd.speed_effects || []
  readonly property var directionEffects: root.kbd.direction_effects || []
  readonly property bool effectSupportsColor: !root.auroraRunning && root.colorEffects.indexOf(root.activeEffect) >= 0
  readonly property bool effectSupportsSpeed: !root.auroraRunning && root.speedEffects.indexOf(root.activeEffect) >= 0
  readonly property bool effectSupportsDirection: !root.auroraRunning && !root.oneZone && root.directionEffects.indexOf(root.activeEffect) >= 0

  readonly property var effectLabels: ({
    "static": "Static",
    "rainbow-wave": "Rainbow Wave",
    "screw-rainbow": "Color Wheel",
    "color-wave": "Color Wave",
    "wave": "Wave",
    "color-pulse": "Color Pulse",
    "color-change": "Color Change",
    "breath": "Breath",
    "smooth": "Smooth",
    "rain": "Rain",
    "ripple": "Ripple",
    "type": "Type",
    "horse-race": "Horse Race"
  })

  function effectLabel(id) {
    return root.effectLabels[id] || id
  }

  function colorLabel(id) {
    if (!id) return ""
    return id.charAt(0).toUpperCase() + id.slice(1)
  }

  function keyFill(kc) {
    var hex = root.keyColors[String(kc)]
    if (!hex) return "transparent"
    var c = Qt.color(hex)
    return Qt.rgba(c.r, c.g, c.b, 0.24)
  }

  function keyBorderColor(kc, isSelected) {
    if (isSelected) return root.accentColor
    var hex = root.keyColors[String(kc)]
    if (hex) return Qt.color(hex)
    return root.dim
  }

  readonly property string activeSummary: {
    if (root.kbd.on !== true) return "Off"
    var parts = ["Brightness " + (root.kbd.brightness !== undefined ? root.kbd.brightness : "--")]
    if (root.kbd.profile !== undefined && root.kbd.profile !== null)
      parts.push("Slot " + root.kbd.profile)
    if (root.auroraRunning) {
      parts.push("Aurora Sync")
    } else if (root.activeEffect) {
      var desc = root.effectLabel(root.activeEffect)
      if (root.hasCustomKeys) desc += " (custom keys)"
      else if (root.activeColor) desc += " · " + root.colorLabel(root.activeColor)
      parts.push(desc)
    }
    return parts.join(" · ")
  }

  // Codes per the Lenovo Spectrum protocol key map.
  readonly property var keyLabels: ({
    1: "Esc", 2: "F1", 3: "F2", 4: "F3", 5: "F4", 6: "F5", 7: "F6",
    8: "F7", 9: "F8", 10: "F9", 11: "F10", 12: "F11", 13: "F12",
    14: "Ins", 15: "PrtSc", 16: "Del", 17: "Home", 18: "End", 19: "PgUp", 20: "PgDn",
    22: "`", 23: "1", 24: "2", 25: "3", 26: "4", 27: "5", 28: "6",
    29: "7", 30: "8", 31: "9", 32: "0", 33: "-", 34: "=",
    56: "Bksp", 64: "Tab", 66: "Q", 67: "W", 68: "E", 69: "R",
    70: "T", 71: "Y", 72: "U", 73: "I", 74: "O", 75: "P",
    76: "[", 77: "]", 78: "\\", 96: "@",
    85: "Caps", 109: "A", 110: "S", 88: "D", 89: "F", 90: "G",
    113: "H", 114: "J", 91: "K", 92: "L", 93: ";", 95: "'", 168: "#",
    119: "Enter",
    106: "Shift", 130: "Z", 131: "X", 111: "C", 112: "V", 135: "B",
    136: "N", 115: "M", 116: ",", 117: ".", 118: "/",
    141: "Shift", 127: "Ctrl", 128: "Fn", 150: "Win", 151: "Alt", 152: "Space",
    // 0x9B is the Right-Ctrl position; on Gen-9 Legions (e.g. 16IRX9) the
    // cap is the Copilot key. 0x9D is Up, sitting above Down (0x9F).
    154: "Alt", 155: "Copilot", 157: "▲", 156: "◀", 159: "▼", 161: "▶",
    169: "無", 170: "変換", 171: "カタカナ"
  })

  readonly property var kbdLayout: root.kbd.layout || ({})
  // LLT renders the detected control unconditionally; the backend picks
  // it from the device's reported matrix size + key codes.
  readonly property bool useLayout: (root.kbdLayout.rows || []).length > 0
  readonly property var layoutName: root.kbdLayout.name || "unknown"
  readonly property var kbdZones: root.kbdLayout.zones || []
  readonly property bool oneZone: root.kbd.one_zone === true

  // Every code this firmware actually reports (matrix + secondary page).
  readonly property var deviceCodes: {
    var m = ({})
    var rows = root.keymap.rows || []
    for (var r = 0; r < rows.length; r++)
      for (var c = 0; c < rows[r].length; c++)
        if (rows[r][c] > 0) m[rows[r][c]] = true
    var extra = root.keymap.additional || []
    for (var e = 0; e < extra.length; e++)
      if (extra[e] > 0) m[extra[e]] = true
    return m
  }

  // LLT hides any zone whose code the device does not report
  // (SpectrumDeviceControl.SetLayout), except on 24-zone keyboards.
  function codePresent(code) {
    return code <= 0 || root.layoutName === "24zone" || root.deviceCodes[code] === true
  }

  function zonesFor(area) {
    return root.kbdZones.filter(function (z) { return z.area === area })
  }

  component ZoneCell: Item {
    required property int keycode
    required property string label
    readonly property bool isSelected: root.selectedKeys.indexOf(keycode) >= 0
    implicitWidth: Math.max(Style.space(20), zoneText.implicitWidth + Style.space(10))
    implicitHeight: Style.space(22)

    Rectangle {
      anchors.fill: parent
      radius: Style.space(4)
      color: root.keyFill(parent.keycode)
      border.width: parent.isSelected ? 2 : 1
      border.color: root.keyBorderColor(parent.keycode, parent.isSelected)
    }

    Text {
      id: zoneText
      anchors.centerIn: parent
      textFormat: Text.PlainText
      text: parent.label
      color: parent.isSelected ? root.accentColor : root.foreground
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
      font.bold: parent.isSelected
      elide: Text.ElideRight
    }

    MouseArea {
      anchors.fill: parent
      cursorShape: Qt.PointingHandCursor
      onClicked: root.toggleKey(parent.keycode)
    }
  }

  readonly property var keyWidths: ({
    1: 0.9, 2: 0.9, 3: 0.9, 4: 0.9, 5: 0.9, 6: 0.9, 7: 0.9,
    8: 0.9, 9: 0.9, 10: 0.9, 11: 0.9, 12: 0.9, 13: 0.9,
    14: 0.9, 15: 0.9, 16: 0.9, 17: 0.9, 18: 0.9, 19: 0.9, 20: 0.9,
    22: 0.75, 56: 1.6, 64: 1.4, 76: 1.1, 77: 1.1,
    85: 1.75, 119: 2.0, 106: 2.4, 141: 2.3, 127: 1.2,
    128: 1.0, 150: 1.0, 152: 5.5, 154: 1.0, 155: 1.0, 157: 1.0, 163: 2.0
  })

  function unitWidth(code) {
    return root.keyWidths[code] || 1.0
  }

  readonly property var islandLabels: ({
    38: "Num", 39: "/", 40: "*", 41: "-",
    79: "7", 80: "8", 81: "9", 104: "+",
    121: "4", 123: "5", 124: "6",
    142: "1", 144: "2", 146: "3", 167: "Enter",
    163: "0", 165: "."
  })

  function labelFor(code) {
    if (root.layoutName === "24zone") return String(code)
    var numpad = root.islandLabels[code]
    if (numpad !== undefined) return numpad
    var label = root.keyLabels[code]
    return label !== undefined ? label : ""
  }

  property string gridSignature: ""

  function syncGrid() {
    var signature = root.useLayout ? "L:" + JSON.stringify(root.kbdLayout.rows || [])
      : "K:" + JSON.stringify((root.keymap && root.keymap.rows) || [])
    if (signature === root.gridSignature && root.keyRows.length) return
    root.gridSignature = signature
    if (root.useLayout) {
      var display = []
      var rows = root.kbdLayout.rows || []
      for (var r = 0; r < rows.length; r++) {
        var out = []
        for (var c = 0; c < rows[r].length; c++) {
          var code = rows[r][c][1]
          out.push({ code: code, units: rows[r][c][0] / 32.0 })
        }
        display.push(out)
      }
      root.keyRows = display
      return
    }
    var live = (root.keymap && root.keymap.rows) || []
    var fallback = []
    for (var i = 0; i < live.length; i++) {
      var row = []
      var j = 0
      while (j < live[i].length) {
        var cd = live[i][j]
        if (cd <= 0) {
          row.push({ code: 0, units: 0.5 })
          j++
          continue
        }
        row.push({ code: cd, units: root.unitWidth(cd) })
        while (j + 1 < live[i].length && live[i][j + 1] === cd) j++
        j++
      }
      while (row.length && row[row.length - 1].code <= 0) row.pop()
      if (row.length) fallback.push(row)
    }
    root.keyRows = fallback
  }

  onDChanged: root.syncGrid()

  function allKeycodes() {
    var out = []
    var seen = ({})
    function add(code) {
      if (code > 0 && !seen[code]) { seen[code] = true; out.push(code) }
    }
    var rows = root.keymap.rows || []
    for (var r = 0; r < rows.length; r++)
      for (var c = 0; c < rows[r].length; c++)
        add(rows[r][c])
    for (var z = 0; z < root.kbdZones.length; z++) add(root.kbdZones[z].code)
    return out
  }

  function toggleKey(kc) {
    var next = root.selectedKeys.slice()
    var i = next.indexOf(kc)
    if (i >= 0) next.splice(i, 1)
    else next.push(kc)
    root.selectedKeys = next
  }

  function applyWholeEffect(effectId) {
    root.selectedKeys = []
    if (effectId === "static") {
      root.run(["--set-kbd-effect", "static", root.activeColor || "white"])
    } else {
      root.run(["--set-kbd-effect", effectId])
    }
  }

  function applyEffectColor(colorId) {
    root.selectedKeys = []
    var target = root.activeEffect || "static"
    root.run(["--set-kbd-effect", target, colorId])
  }

  function paintSelectedKeys(colorId) {
    if (!root.selectedKeys.length) return
    var keys = root.selectedKeys.slice()
    root.selectedKeys = []
    root.run(["--set-kbd-keys", keys.join(","), colorId])
  }

  width: parent ? parent.width : implicitWidth
  spacing: Style.space(10)

  Text {
    textFormat: Text.PlainText
    text: "Lighting"
    color: root.foreground
    font.family: root.fontFamily
    font.pixelSize: Style.font.body
    font.bold: true
  }

  Text {
    textFormat: Text.PlainText
    width: parent.width
    visible: root.kbd.available !== true && !(root.lighting.legacy && root.lighting.legacy.available)
    text: "No controllable keyboard lighting on this machine."
    color: root.dim
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }

  Column {
    visible: !!(root.kbd.available === true)
    width: parent.width
    spacing: Style.space(8)

    Text {
      textFormat: Text.PlainText
      width: parent.width
      text: "Keyboard · " + root.activeSummary
      color: root.foreground
      font.family: root.fontFamily
      font.pixelSize: Style.font.body
      font.bold: true
      elide: Text.ElideRight
      maximumLineCount: 1
    }

    ToggleRow {
      foreground: root.foreground
      dim: root.dim
      accentColor: root.accentColor
      fontFamily: root.fontFamily
      title: "Keyboard lighting"
      description: root.kbd.on === true ? "On" : "Off"
      checked: root.kbd.on === true
      onToggled: root.run(["--set-kbd-power", root.kbd.on ? "0" : "1"])
    }

    Text {
      textFormat: Text.PlainText
      width: parent.width
      text: "Brightness"
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }

    Flow {
      width: parent.width
      spacing: Style.space(6)

      Repeater {
        model: [1, 2, 3, 4, 5, 6, 7, 8, 9]
        delegate: ChipButton {
          required property var modelData
          label: String(modelData)
          selected: (root.kbd.brightness === modelData)
          foreground: root.foreground
          dim: root.dim
          accentColor: root.accentColor
          fontFamily: root.fontFamily
          onClicked: root.run(["--set-kbd-brightness", String(modelData)])
        }
      }
    }

    Text {
      textFormat: Text.PlainText
      width: parent.width
      text: "Profile slot (same as Fn+Space)"
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }

    Flow {
      width: parent.width
      spacing: Style.space(6)

      Repeater {
        model: (root.kbd.slots || [1, 2, 3, 4, 5, 6])
        delegate: ChipButton {
          required property var modelData
          label: String(modelData)
          selected: (root.kbd.profile === modelData)
          foreground: root.foreground
          dim: root.dim
          accentColor: root.accentColor
          fontFamily: root.fontFamily
          onClicked: {
            root.selectedKeys = []
            root.run(["--set-kbd-slot", String(modelData)])
          }
        }
      }
    }

    Text {
      textFormat: Text.PlainText
      width: parent.width
      text: root.auroraRunning
        ? "Effect · Aurora Sync is active (picking an effect stops Aurora Sync)"
        : "Effect"
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
      wrapMode: Text.Wrap
    }

    Flow {
      width: parent.width
      spacing: Style.space(6)

      Repeater {
        model: (root.kbd.effects || [])
        delegate: ChipButton {
          required property var modelData
          label: root.effectLabel(String(modelData))
          selected: (root.activeEffect === modelData)
          foreground: root.foreground
          dim: root.dim
          accentColor: root.accentColor
          fontFamily: root.fontFamily
          onClicked: root.applyWholeEffect(String(modelData))
        }
      }
    }

    Text {
      visible: root.effectSupportsColor
      textFormat: Text.PlainText
      width: parent.width
      text: root.activeEffect === "static"
        ? (root.hasCustomKeys ? "Solid color (replaces custom per-key colors)" : "Color")
        : "Effect color"
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }

    Flow {
      visible: root.effectSupportsColor
      width: parent.width
      spacing: Style.space(6)

      ChipButton {
        visible: root.activeEffect !== "static"
        label: "Random"
        selected: !root.hasCustomKeys && !root.activeColor
        foreground: root.foreground
        dim: root.dim
        accentColor: root.accentColor
        fontFamily: root.fontFamily
        onClicked: root.applyEffectColor("random")
      }

      Repeater {
        model: (root.kbd.colors || [])
        delegate: ChipButton {
          required property var modelData
          label: root.colorLabel(String(modelData))
          swatchColor: root.colorHex[modelData] || ""
          selected: !root.hasCustomKeys && root.activeColor === modelData
          foreground: root.foreground
          dim: root.dim
          accentColor: root.accentColor
          fontFamily: root.fontFamily
          onClicked: root.applyEffectColor(String(modelData))
        }
      }
    }

    Text {
      visible: root.effectSupportsSpeed
      textFormat: Text.PlainText
      width: parent.width
      text: "Speed"
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }

    Flow {
      visible: root.effectSupportsSpeed
      width: parent.width
      spacing: Style.space(6)

      Repeater {
        model: [
          { label: "Slow", value: 1 },
          { label: "Medium", value: 2 },
          { label: "Fast", value: 3 }
        ]
        delegate: ChipButton {
          required property var modelData
          label: modelData.label
          selected: (root.kbdLast.speed === modelData.value)
          foreground: root.foreground
          dim: root.dim
          accentColor: root.accentColor
          fontFamily: root.fontFamily
          onClicked: root.run(["--set-kbd-speed", String(modelData.value)])
        }
      }
    }

    Text {
      visible: root.effectSupportsDirection
      textFormat: Text.PlainText
      width: parent.width
      text: "Direction"
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }

    Flow {
      visible: root.effectSupportsDirection
      width: parent.width
      spacing: Style.space(6)

      Repeater {
        model: [
          { label: "Left", value: 3 },
          { label: "Right", value: 4 },
          { label: "Up", value: 1 },
          { label: "Down", value: 2 }
        ]
        delegate: ChipButton {
          required property var modelData
          label: modelData.label
          selected: (root.kbdLast.direction === modelData.value)
          foreground: root.foreground
          dim: root.dim
          accentColor: root.accentColor
          fontFamily: root.fontFamily
          onClicked: root.run(["--set-kbd-direction", String(modelData.value)])
        }
      }
    }

    Text {
      visible: !root.oneZone
      textFormat: Text.PlainText
      width: parent.width
      text: root.selectedKeys.length
        ? "Per-key paint · " + root.selectedKeys.length + " selected — pick a color below"
        : "Per-key paint · tap keys below to select, then pick a color"
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
      wrapMode: Text.Wrap
    }

    Flow {
      visible: !root.oneZone && zonesFor("logo").length + zonesFor("rear").length > 0
      width: parent.width
      spacing: Style.space(6)

      Repeater {
        model: zonesFor("logo").concat(zonesFor("rear"))
        delegate: ZoneCell {
          keycode: modelData.code || 0
          label: modelData.label || ""
        }
      }
    }

    Row {
      visible: !root.oneZone
      width: parent.width
      spacing: Style.space(12)

      Column {
        visible: zonesFor("left").length > 0
        spacing: Style.space(4)

        Repeater {
          model: zonesFor("left")
          delegate: ZoneCell {
            keycode: modelData.code || 0
            label: modelData.label || ""
          }
        }
      }

      Column {
        spacing: Style.space(4)

        Repeater {
          model: root.keyRows
          delegate: Row {
            required property var modelData
            property var keyRow: modelData
            spacing: Style.space(4)

            Repeater {
              model: parent.keyRow
              delegate: Item {
                required property var modelData
                property int keycode: modelData.code || 0
                property bool present: root.codePresent(keycode)
                property bool isSelected: root.selectedKeys.indexOf(keycode) >= 0
                property real units: modelData.units || 0.5
                width: units * Style.space(20)
                height: Style.space(22)

                Rectangle {
                  anchors.fill: parent
                  visible: parent.keycode > 0 && parent.present
                  radius: Style.space(4)
                  color: root.keyFill(parent.keycode)
                  border.width: parent.isSelected ? 2 : 1
                  border.color: root.keyBorderColor(parent.keycode, parent.isSelected)
                }

                Text {
                  anchors.centerIn: parent
                  visible: parent.keycode > 0 && parent.present
                  textFormat: Text.PlainText
                  text: root.labelFor(parent.keycode)
                  color: parent.isSelected ? root.accentColor : (root.keyColors[String(parent.keycode)] ? root.foreground : root.dim)
                  font.family: root.fontFamily
                  font.pixelSize: Style.font.caption
                  font.bold: parent.isSelected
                  elide: Text.ElideRight
                }

                MouseArea {
                  anchors.fill: parent
                  enabled: parent.keycode > 0 && parent.present
                  cursorShape: Qt.PointingHandCursor
                  onClicked: root.toggleKey(parent.keycode)
                }
              }
            }
          }
        }
      }

      Column {
        spacing: Style.space(4)

        // No spacer: island row 0 (Home/End/PgUp/PgDn) is level with the
        // F-row, and the numpad rows line up with main rows 1-5.
        GridLayout {
          visible: root.useLayout
          columns: 4
          rowSpacing: Style.space(4)
          columnSpacing: Style.space(4)

          Repeater {
            model: (root.kbdLayout && root.kbdLayout.island) || []
            delegate: Item {
              required property var modelData
              property int keycode: modelData.code || 0
              property bool present: root.codePresent(keycode)
              property bool isSelected: root.selectedKeys.indexOf(keycode) >= 0
              Layout.row: modelData.row || 0
              Layout.column: modelData.col || 0
              Layout.rowSpan: modelData.rowspan || 1
              Layout.columnSpan: modelData.colspan || 1
              Layout.preferredWidth: Style.space(20)
              Layout.preferredHeight: Style.space(22)
              Layout.fillWidth: (modelData.colspan || 1) <= 1
              Layout.fillHeight: (modelData.rowspan || 1) <= 1

              Rectangle {
                anchors.fill: parent
                visible: parent.present
                radius: Style.space(4)
                color: root.keyFill(parent.keycode)
                border.width: parent.isSelected ? 2 : 1
                border.color: root.keyBorderColor(parent.keycode, parent.isSelected)
              }

              Text {
                anchors.centerIn: parent
                visible: parent.present
                textFormat: Text.PlainText
                text: root.labelFor(parent.keycode)
                color: parent.isSelected ? root.accentColor : (root.keyColors[String(parent.keycode)] ? root.foreground : root.dim)
                font.family: root.fontFamily
                font.pixelSize: Style.font.caption
                font.bold: parent.isSelected
                elide: Text.ElideRight
              }

              MouseArea {
                anchors.fill: parent
                enabled: parent.present
                cursorShape: Qt.PointingHandCursor
                onClicked: root.toggleKey(parent.keycode)
              }
            }
          }
        }
      }

      Column {
        visible: zonesFor("right").length > 0
        spacing: Style.space(4)

        Repeater {
          model: zonesFor("right")
          delegate: ZoneCell {
            keycode: modelData.code || 0
            label: modelData.label || ""
          }
        }
      }
    }

    Flow {
      visible: !root.oneZone && zonesFor("front").length > 0
      width: parent.width
      spacing: Style.space(6)

      Repeater {
        model: zonesFor("front")
        delegate: ZoneCell {
          keycode: modelData.code || 0
          label: modelData.label || ""
        }
      }
    }

    Row {
      visible: !root.oneZone
      spacing: Style.space(6)

      ChipButton {
        label: "Select all"
        foreground: root.foreground
        dim: root.dim
        accentColor: root.accentColor
        fontFamily: root.fontFamily
        onClicked: root.selectedKeys = root.allKeycodes()
      }

      ChipButton {
        label: "Clear"
        enabled: root.selectedKeys.length > 0
        foreground: root.foreground
        dim: root.dim
        accentColor: root.accentColor
        fontFamily: root.fontFamily
        onClicked: root.selectedKeys = []
      }
    }

    Flow {
      visible: !root.oneZone
      width: parent.width
      spacing: Style.space(6)

      Repeater {
        model: (root.kbd.colors || [])
        delegate: ChipButton {
          required property var modelData
          label: root.colorLabel(String(modelData))
          swatchColor: root.colorHex[modelData] || ""
          selected: false
          enabled: root.selectedKeys.length > 0
          foreground: root.foreground
          dim: root.dim
          accentColor: root.accentColor
          fontFamily: root.fontFamily
          onClicked: root.paintSelectedKeys(String(modelData))
        }
      }
    }
  }

  Column {
    width: parent.width
    spacing: Style.space(6)
    visible: !!((root.lighting.logo && root.lighting.logo.available)
      || root.kbd.available || (root.lighting.legacy && root.lighting.legacy.available))

    Text {
      textFormat: Text.PlainText
      width: parent.width
      text: "Other lighting"
      color: root.foreground
      font.family: root.fontFamily
      font.pixelSize: Style.font.body
      font.bold: true
    }

    ToggleRow {
      visible: !!(root.lighting.logo && root.lighting.logo.available === true)
      foreground: root.foreground
      dim: root.dim
      accentColor: root.accentColor
      fontFamily: root.fontFamily
      title: "Logo backlight"
      description: "Backlight of the Lenovo logo on the lid."
      checked: !!(root.lighting.logo && root.lighting.logo.on === true)
      onToggled: root.run(["--set-logo", root.lighting.logo.on ? "0" : "1"])
    }

    ToggleRow {
      visible: !!(root.kbd.available === true)
      enabled: !!(root.lighting.aurora && root.lighting.aurora.available === true)
      foreground: root.foreground
      dim: root.dim
      accentColor: root.accentColor
      fontFamily: root.fontFamily
      title: "Aurora Sync"
      description: root.lighting.aurora && root.lighting.aurora.running === true
        ? "Sampling the screen and projecting colors onto the keyboard."
        : (root.lighting.aurora && root.lighting.aurora.available === true
          ? "Project screen colors onto the keyboard in real time."
          : "Requires grim and Python Pillow (not supported on 1-zone, 24-zone, or Gen 10+).")
      checked: !!(root.lighting.aurora && root.lighting.aurora.running === true)
      onToggled: root.run([root.lighting.aurora.running ? "--aurora-stop" : "--aurora-start"])
    }

    Text {
      visible: !!(root.lighting.legacy && root.lighting.legacy.available === true && root.lighting.legacy.kind === "rgb")
      textFormat: Text.PlainText
      width: parent.width
      text: "4-zone RGB presets"
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }

    Flow {
      visible: !!(root.lighting.legacy && root.lighting.legacy.available === true && root.lighting.legacy.kind === "rgb")
      width: parent.width
      spacing: Style.space(6)

      Repeater {
        model: (root.lighting.legacy && root.lighting.legacy.presets) || []
        delegate: ChipButton {
          required property var modelData
          label: String(modelData)
          selected: !!(root.lighting.legacy && root.lighting.legacy.preset === modelData)
          foreground: root.foreground
          dim: root.dim
          accentColor: root.accentColor
          fontFamily: root.fontFamily
          onClicked: root.run(["--set-legacy-preset", modelData])
        }
      }
    }

    Text {
      visible: !!(root.lighting.legacy && root.lighting.legacy.available === true && root.lighting.legacy.kind === "white")
      textFormat: Text.PlainText
      width: parent.width
      text: "Keyboard backlight · level " + (root.lighting.legacy && root.lighting.legacy.level !== undefined ? root.lighting.legacy.level : 0)
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
    }

    Flow {
      visible: !!(root.lighting.legacy && root.lighting.legacy.available === true && root.lighting.legacy.kind === "white")
      width: parent.width
      spacing: Style.space(6)

      Repeater {
        model: root.lighting.legacy ? Math.min(9, (root.lighting.legacy.max || 1) + 1) : 0
        delegate: ChipButton {
          required property var modelData
          label: String(modelData)
          selected: !!(root.lighting.legacy && root.lighting.legacy.level === modelData)
          foreground: root.foreground
          dim: root.dim
          accentColor: root.accentColor
          fontFamily: root.fontFamily
          onClicked: root.run(["--set-legacy-level", String(modelData)])
        }
      }
    }
  }
}
