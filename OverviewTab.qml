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

  signal selectTab(string tab)

  readonly property var system: d && d.system ? d.system : ({})
  readonly property var power: d && d.power ? d.power : ({})
  readonly property var thermals: d && d.thermals ? d.thermals : ({})
  readonly property var fans: d && d.fans ? d.fans : ({})
  readonly property var gpu: d && d.gpu ? d.gpu : ({})
  readonly property var battery: d && d.battery ? d.battery : ({})

  readonly property string fanSummary: {
    var list = fans.fans || []
    var legionFans = []
    for (var i = 0; i < list.length; i++) {
      if (list[i].hwmon_name === "legion" && list[i].rpm !== undefined && list[i].rpm !== null)
        legionFans.push(list[i].rpm)
    }
    if (legionFans.length >= 2) return "F1 " + legionFans[0] + " · F2 " + legionFans[1]
    if (legionFans.length === 1) return legionFans[0] + " RPM"
    if (fans.rpm !== undefined && fans.rpm !== null) return fans.rpm + " RPM"
    return "--"
  }

  readonly property bool fullspeedActive: !!(fans.fullspeed && fans.fullspeed.active === true)

  readonly property string fanSubtitle: {
    var parts = []
    if (root.fullspeedActive) parts.push("Full-speed")
    else if (fans.mode) parts.push(fans.mode.charAt(0).toUpperCase() + fans.mode.slice(1))
    parts.push("RPM")
    return parts.join(" · ")
  }

  readonly property string cpuSubtitle: {
    var parts = []
    if (system.cpu_freq_ghz) parts.push(system.cpu_freq_ghz.toFixed(2) + " GHz")
    if (system.cpu_model) parts.push(system.cpu_model.replace("Intel(R) Core(TM) ", ""))
    return parts.join(" · ")
  }

  readonly property string gpuSubtitle: {
    var parts = []
    if (gpu.working_label) parts.push(gpu.working_label)
    if (gpu.power_draw_w !== undefined && gpu.power_draw_w !== null) parts.push(gpu.power_draw_w.toFixed(1) + " W")
    if (gpu.name) parts.push(gpu.name.replace("NVIDIA GeForce ", "").replace(" Laptop GPU", ""))
    return parts.join(" · ")
  }

  readonly property string batteryEta: {
    var pwr = battery.power_now_w
    if (!pwr || pwr < 0.5) return ""
    var cap = battery.capacity_wh
    var full = battery.full_wh
    if (!cap || !full) return ""
    var hours = battery.status === "Charging" ? Math.max(0, (full - cap) / pwr)
      : (battery.status === "Discharging" ? cap / pwr : 0)
    if (hours <= 0 || hours > 48) return ""
    var h = Math.floor(hours)
    var m = Math.round((hours - h) * 60)
    var span = h > 0 ? (h + "h " + m + "m") : (m + "m")
    return battery.status === "Charging" ? (span + " to full") : (span + " left")
  }

  readonly property string systemFooter: {
    var parts = []
    if (system.load_1m !== undefined && system.load_1m !== null)
      parts.push("Load " + system.load_1m.toFixed(2))
    if (system.uptime_label)
      parts.push("Up " + system.uptime_label)
    if (system.bios_version)
      parts.push("BIOS " + system.bios_version)
    if (system.kernel)
      parts.push("Kernel " + system.kernel.split("-")[0])
    return parts.join("  ·  ")
  }

  width: parent ? parent.width : implicitWidth
  spacing: Style.space(10)

  GridLayout {
    columns: 2
    width: parent.width
    columnSpacing: Style.space(8)
    rowSpacing: Style.space(8)

    StatusCard {
      Layout.fillWidth: true
      Layout.fillHeight: true
      foreground: root.foreground
      dim: root.dim
      accentColor: root.accentColor
      fontFamily: root.fontFamily
      label: "Power Mode"
      value: power.current_label || "--"
      subtitle: power.ppd_label ? ("Omarchy · " + power.ppd_label) : (power.ppd ? ("Omarchy · " + power.ppd) : (power.source || ""))
      MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: root.selectTab("power")
      }
    }

    StatusCard {
      Layout.fillWidth: true
      Layout.fillHeight: true
      foreground: root.foreground
      dim: root.dim
      accentColor: root.accentColor
      fontFamily: root.fontFamily
      label: "CPU"
      value: thermals.cpu_package ? Math.round(thermals.cpu_package) + "°C" : "--"
      valueColor: (thermals.cpu_package || 0) >= 90 ? root.urgent : ((thermals.cpu_package || 0) >= 80 ? root.accentColor : root.foreground)
      subtitle: root.cpuSubtitle
      MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: root.selectTab("cooling")
      }
    }

    StatusCard {
      Layout.fillWidth: true
      Layout.fillHeight: true
      foreground: root.foreground
      dim: root.dim
      accentColor: root.accentColor
      fontFamily: root.fontFamily
      label: "Fans"
      value: root.fanSummary
      valueColor: root.fullspeedActive ? root.accentColor : root.foreground
      subtitle: root.fanSubtitle
      MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: root.selectTab("cooling")
      }
    }

    StatusCard {
      Layout.fillWidth: true
      Layout.fillHeight: true
      foreground: root.foreground
      dim: root.dim
      accentColor: root.accentColor
      fontFamily: root.fontFamily
      label: "GPU"
      value: gpu.temp ? Math.round(gpu.temp) + "°C" : (gpu.status || "--")
      subtitle: root.gpuSubtitle
      MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: root.selectTab("gpu")
      }
    }

    StatusCard {
      Layout.fillWidth: true
      Layout.fillHeight: true
      visible: system.ram_used_gb !== undefined && system.ram_used_gb !== null
      foreground: root.foreground
      dim: root.dim
      accentColor: root.accentColor
      fontFamily: root.fontFamily
      label: "Memory"
      value: (system.ram_used_gb !== undefined && system.ram_used_gb !== null)
        ? system.ram_used_gb.toFixed(1) + " / " + (system.ram_total_gb || system.ram_gb || "--") + " GB"
        : "--"
      valueColor: (system.ram_percent || 0) >= 90 ? root.urgent : ((system.ram_percent || 0) >= 80 ? root.accentColor : root.foreground)
      subtitle: (system.ram_percent !== undefined && system.ram_percent !== null) ? (system.ram_percent + "% used") : ""
    }

    StatusCard {
      Layout.fillWidth: true
      Layout.fillHeight: true
      visible: system.disk_used_gb !== undefined && system.disk_used_gb !== null
      foreground: root.foreground
      dim: root.dim
      accentColor: root.accentColor
      fontFamily: root.fontFamily
      label: "Storage"
      value: (system.disk_used_gb !== undefined && system.disk_used_gb !== null)
        ? system.disk_used_gb + " / " + (system.disk_total_gb || "--") + " GB"
        : "--"
      valueColor: (system.disk_percent || 0) >= 90 ? root.urgent : ((system.disk_percent || 0) >= 80 ? root.accentColor : root.foreground)
      subtitle: ((system.disk_percent !== undefined && system.disk_percent !== null) ? (system.disk_percent + "% used") : "")
        + (thermals.nvme_temp ? (" · NVMe " + Math.round(thermals.nvme_temp) + "°C") : "")
    }
  }

  BorderSurface {
    width: parent.width
    implicitHeight: batCol.implicitHeight + Style.space(16)
    color: Style.hoverFillFor(root.foreground, root.foreground)
    borderSpec: Border.controlSpec("normal", root.dim, root.accentColor)
    radius: Style.cornerRadius

    MouseArea {
      anchors.fill: parent
      cursorShape: Qt.PointingHandCursor
      onClicked: root.selectTab("battery")
    }

    Column {
      id: batCol
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.top: parent.top
      anchors.margins: Style.space(8)
      spacing: Style.space(6)

      Item {
        width: parent.width
        implicitHeight: batLabel.implicitHeight

        Text {
          id: batLabel
          textFormat: Text.PlainText
          text: "Battery"
          color: root.dim
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
        }

        Text {
          anchors.right: parent.right
          anchors.left: batLabel.right
          anchors.leftMargin: Style.space(8)
          anchors.verticalCenter: parent.verticalCenter
          textFormat: Text.PlainText
          horizontalAlignment: Text.AlignRight
          text: (battery.ac_connected ? "Plugged in · " : "On battery · ")
            + (battery.mode_label || "")
            + (root.batteryEta ? (" · " + root.batteryEta) : "")
            + " · " + (battery.percent !== undefined && battery.percent !== null ? battery.percent + "%" : "--")
          color: root.foreground
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
          font.bold: true
          wrapMode: Text.Wrap
          elide: Text.ElideRight
          maximumLineCount: 2
        }
      }

      Rectangle {
        width: parent.width
        height: Style.space(6)
        radius: Style.cornerRadius
        color: Qt.darker(root.dim, 2.0)

        Rectangle {
          width: parent.width * Math.min(1.0, (battery.percent || 0) / 100.0)
          height: parent.height
          radius: Style.cornerRadius
          color: (battery.percent || 100) <= 15 ? root.urgent : ((battery.percent || 100) <= 30 ? root.accentColor : "#87c095")
        }
      }
    }
  }

  Text {
    visible: root.systemFooter !== ""
    textFormat: Text.PlainText
    width: parent.width
    text: root.systemFooter
    color: root.dim
    font.family: root.fontFamily
    font.pixelSize: Style.font.caption
    elide: Text.ElideRight
    maximumLineCount: 1
  }
}
