import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Panel {
  id: root

  moduleName: "tedwester.legion"
  ipcTarget: "tedwester.legion"
  manageIpc: false

  property var anchorItem: null
  property var hostWidget: null
  readonly property var barIdentity: hostWidget || root

  readonly property color foreground: Commons.Color.popups.text
  readonly property color urgent: Commons.Color.urgent
  readonly property color dim: Qt.darker(foreground, 1.45)
  readonly property string fontFamily: bar ? bar.fontFamily : Style.font.family
  readonly property string enginePath: Qt.resolvedUrl("scripts/legion_engine.py").toString().replace(/^file:\/\//, "")

  property var currentData: null
  property bool isUpdating: false
  property bool refreshQueued: false
  property string activeTab: "overview"
  property string notice: ""
  property bool noticeIsError: false

  readonly property var tabList: [
    { label: "Overview", key: "overview" },
    { label: "Power", key: "power" },
    { label: "GPU", key: "gpu" },
    { label: "Battery", key: "battery" },
    { label: "Cooling", key: "cooling" },
    { label: "Input", key: "input" },
    { label: "Tuning", key: "tuning" },
    { label: "Lighting", key: "lighting" },
    { label: "Misc.", key: "misc" }
  ]

  readonly property bool monochromeBarIcon: setting("monochromeBarIcon", false) === true

  function persistPluginSetting(name, value) {
    if (!root.bar || !root.bar.shell || typeof root.bar.shell.updateEntryInline !== "function") return
    var entry = { id: root.moduleName }
    for (var key in settings) if (key !== "id" && key !== name) entry[key] = settings[key]
    entry[name] = value
    root.bar.shell.updateEntryInline(root.moduleName, entry)
  }

  function toggleMonochromeBarIcon() {
    persistPluginSetting("monochromeBarIcon", !root.monochromeBarIcon)
  }

  function switchPanel(direction) {
    var keys = []
    for (var i = 0; i < root.tabList.length; i++) keys.push(root.tabList[i].key)
    var idx = keys.indexOf(root.activeTab)
    if (idx < 0) idx = direction < 0 ? 0 : -1
    idx = (idx + direction + keys.length) % keys.length
    root.activeTab = keys[idx]
  }

  function refresh(force) {
    if (pollProc.running) {
      if (force === true) root.refreshQueued = true
      return
    }
    root.refreshQueued = false
    root.isUpdating = true
    pollProc.running = true
  }

  property bool silentControl: false

  function execSilentCommand(args) {
    root.execCommand(args, true)
  }

  function execCommand(args, silent) {
    if (controlProc.running) {
      if (silent !== true)
        root.flash("A setting is still being applied. Please try again when it finishes.", true)
      return
    }
    root.silentControl = silent === true
    var tail = []
    // NOTE: do not gate on Array.isArray() — arrays crossing the QML signal
    // boundary can arrive as QVariantList-likes where Array.isArray is false,
    // and String(array) would collapse to "--set-power,balanced".
    if (args !== undefined && args !== null && typeof args !== "string" && typeof args.length === "number") {
      for (var i = 0; i < args.length; i++)
        tail.push(String(args[i]))
    } else if (args !== undefined && args !== null) {
      tail.push(String(args))
    }
    controlProc.command = ["python3", root.enginePath].concat(tail)
    controlProc.running = true
  }

  function parseOutput(text) {
    root.isUpdating = false
    if (root.refreshQueued) {
      root.refreshQueued = false
      Qt.callLater(root.refresh)
    }
    if (!text || text.trim() === "") {
      root.flash("Hardware refresh returned no data.", true)
      return
    }
    try {
      root.currentData = JSON.parse(text)
    } catch (e) {
      console.log("legion JSON parse error:", e)
      root.flash("Hardware refresh returned invalid data.", true)
    }
  }

  function flash(text, isError) {
    root.notice = text
    root.noticeIsError = isError === true
    noticeTimer.interval = 2500
    noticeTimer.restart()
  }

  function copyToClipboard(text) {
    if (!text) return
    Quickshell.execDetached(["wl-copy", "--", text])
    root.notice = "Copied to clipboard"
    root.noticeIsError = false
    noticeTimer.interval = 1200
    noticeTimer.restart()
  }

  Timer {
    id: liveTimer
    interval: 10000
    running: root.opened
    repeat: true
    onTriggered: root.refresh()
  }

  Timer {
    id: refreshDebounce
    interval: 400
    running: false
    repeat: false
    onTriggered: root.refresh()
  }

  Timer {
    id: noticeTimer
    interval: 2500
    running: false
    repeat: false
    onTriggered: root.notice = ""
  }

  Process {
    id: audioWatch
    running: root.opened
    command: ["pactl", "subscribe"]
    stdout: SplitParser {
      onRead: refreshDebounce.restart()
    }
  }

  Process {
    id: powerWatch
    running: root.opened
    command: ["udevadm", "monitor", "-u", "-s", "power_supply", "-s", "drm"]
    stdout: SplitParser {
      onRead: refreshDebounce.restart()
    }
  }

  Process {
    id: pollProc
    command: ["python3", root.enginePath]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: root.parseOutput(text)
    }
    stderr: StdioCollector {
      waitForEnd: true
      onStreamFinished: if (text) console.log("legion stderr:", text)
    }
    onExited: function() {
      root.isUpdating = false
      if (root.refreshQueued) {
        root.refreshQueued = false
        Qt.callLater(root.refresh)
      }
    }
  }

  Process {
    id: controlProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        if (!text || text.trim() === "") return
        try {
          var res = JSON.parse(text)
          if (res.status === "success") {
            if (!root.silentControl) {
              root.flash(res.message
                || res.mode || res.battery_mode
                || (res.overnight !== undefined ? (res.overnight ? "Overnight charging on" : "Overnight charging off")
                : res.usb_charging !== undefined ? (res.usb_charging ? "Always On USB on" : "Always On USB off")
                : res.fn_lock !== undefined ? (res.fn_lock ? "Fn Lock on" : "Fn Lock off")
                : res.gpu_oc !== undefined ? (res.gpu_oc ? "GPU overclock on" : "GPU overclock off")
                : res.dgpu ? "dGPU suspend requested"
                : res.watts !== undefined ? res.watts + " W"
                : res.percent !== undefined ? "Fan " + res.percent + "%"
                : "Applied")
              )
            }
            Qt.callLater(function() { root.refresh(true) })
          } else if (res.status === "error") {
            root.flash(res.message || "Unable to apply", true)
            Qt.callLater(function() { root.refresh(true) })
          }
        } catch (e) {
          console.log("legion control parse error:", e)
        }
      }
    }
    stderr: StdioCollector {
      waitForEnd: true
      onStreamFinished: if (text) console.log("legion control stderr:", text)
    }
  }

  onOpenedChanged: {
    if (opened) {
      root.refresh()
      Qt.callLater(function() {
        if (keyCatcher) keyCatcher.forceActiveFocus()
      })
    }
  }

  Component.onCompleted: root.refresh()
  onActiveTabChanged: if (contentScroll) contentScroll.contentY = 0

  KeyboardPanel {
    id: panel
    anchorItem: root.anchorItem
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: keyCatcher
    yielding: controlProc.running
    // Nine tabs plus the tuning/lighting grids need a wider strip; fit to
    // the available screen so small displays still get a usable panel.
    contentWidth: panel.fittedContentWidth(
      root.activeTab === "lighting" ? Style.space(760)
      : root.activeTab === "tuning" ? Style.space(660)
      : Style.space(600)
    )
    contentHeight: panel.fittedContentHeight(mainLayout.implicitHeight)

    PanelKeyCatcher {
      id: keyCatcher
      anchors.fill: parent
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.switchPanel(direction) }
      onTextKey: function(t) {
        if (t === "r" || t === "R") root.refresh(true)
      }

      Flickable {
        id: contentScroll
        anchors.fill: parent
        contentWidth: width
        contentHeight: mainLayout.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.VerticalFlick

      Column {
        id: mainLayout
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        spacing: Style.space(10)

        Item {
          width: parent.width
          implicitHeight: Math.max(heroIcon.implicitHeight, heroLabels.implicitHeight)

          LegionIcon {
            id: heroIcon
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            iconSize: Style.space(24)
            showStatusBadge: false
          }

          Column {
            id: heroLabels
            anchors.left: heroIcon.right
            anchors.leftMargin: Style.space(12)
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: Style.space(2)

            Row {
              spacing: Style.space(8)
              Text {
                textFormat: Text.PlainText
                text: (root.currentData && root.currentData.system && (root.currentData.system.family || root.currentData.system.product)) || "Legion Toolkit"
                color: root.foreground
                font.family: root.fontFamily
                font.pixelSize: Style.font.title
                font.bold: true
                elide: Text.ElideRight
                width: Math.min(implicitWidth, Style.space(260))
              }

              BorderSurface {
                visible: !!(root.currentData && root.currentData.power && root.currentData.power.current_label)
                implicitWidth: modeBadge.implicitWidth + Style.space(8)
                implicitHeight: modeBadge.implicitHeight + Style.space(4)
                anchors.verticalCenter: parent.verticalCenter
                color: "transparent"
                borderSpec: Border.controlSpec("normal", root.foreground, Commons.Color.accent)
                radius: Style.cornerRadius

                Text {
                  id: modeBadge
                  textFormat: Text.PlainText
                  anchors.centerIn: parent
                  text: root.currentData && root.currentData.power ? (root.currentData.power.current_label || "") : ""
                  color: Commons.Color.accent
                  font.family: root.fontFamily
                  font.pixelSize: Style.font.caption
                  font.bold: true
                }
              }
            }

            Text {
              textFormat: Text.PlainText
              text: (root.currentData && root.currentData.system && root.currentData.system.product) || "Loading hardware…"
              color: root.dim
              font.family: root.fontFamily
              font.pixelSize: Style.font.caption
              elide: Text.ElideRight
            }
          }
        }

        BorderSurface {
          visible: root.notice !== ""
          width: parent.width
          implicitHeight: noticeText.implicitHeight + Style.space(12)
          color: "transparent"
          borderSpec: Border.controlSpec("focus", root.noticeIsError ? root.urgent : Commons.Color.accent, root.noticeIsError ? root.urgent : Commons.Color.accent)
          radius: Style.cornerRadius

          Text {
            id: noticeText
            textFormat: Text.PlainText
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(6)
            width: parent.width - Style.space(12)
            text: root.notice
            color: root.noticeIsError ? root.urgent : Commons.Color.accent
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
            font.bold: true
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
          }

          MouseArea {
            anchors.fill: parent
            enabled: root.noticeIsError
            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
            onClicked: root.copyToClipboard(root.notice)
          }
        }

        Flow {
          width: parent.width
          spacing: Style.space(6)

          Repeater {
            model: root.tabList
            delegate: BorderSurface {
              readonly property bool isSelected: root.activeTab === modelData.key
              implicitWidth: tabText.implicitWidth + Style.space(14)
              implicitHeight: tabText.implicitHeight + Style.space(8)
              radius: Style.cornerRadius
              color: isSelected ? Style.selectedFillFor(root.foreground, root.foreground) : "transparent"
              borderSpec: isSelected
                ? Border.controlSpec("selected", Commons.Color.accent, Commons.Color.accent)
                : Border.controlSpec("normal", root.dim, Commons.Color.accent)

              Text {
                id: tabText
                textFormat: Text.PlainText
                anchors.centerIn: parent
                text: modelData.label
                color: isSelected ? root.foreground : root.dim
                font.family: root.fontFamily
                font.pixelSize: Style.font.caption
                font.bold: isSelected
              }

              MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: root.activeTab = modelData.key
              }
            }
          }
        }

        PanelSeparator {
          width: parent.width
        }

        OverviewTab {
          visible: root.activeTab === "overview"
          height: visible ? implicitHeight : 0
          width: parent.width
          d: root.currentData
          foreground: root.foreground
          dim: root.dim
          urgent: root.urgent
          fontFamily: root.fontFamily
          onSelectTab: function(tab) { root.activeTab = tab }
        }

        PowerTab {
          visible: root.activeTab === "power"
          height: visible ? implicitHeight : 0
          width: parent.width
          d: root.currentData
          foreground: root.foreground
          dim: root.dim
          urgent: root.urgent
          fontFamily: root.fontFamily
          run: root.execCommand
        }

        GpuTab {
          visible: root.activeTab === "gpu"
          height: visible ? implicitHeight : 0
          width: parent.width
          d: root.currentData
          foreground: root.foreground
          dim: root.dim
          urgent: root.urgent
          fontFamily: root.fontFamily
          run: root.execCommand
        }

        BatteryTab {
          visible: root.activeTab === "battery"
          height: visible ? implicitHeight : 0
          width: parent.width
          d: root.currentData
          foreground: root.foreground
          dim: root.dim
          urgent: root.urgent
          fontFamily: root.fontFamily
          run: root.execCommand
        }

        CoolingTab {
          visible: root.activeTab === "cooling"
          height: visible ? implicitHeight : 0
          width: parent.width
          d: root.currentData
          foreground: root.foreground
          dim: root.dim
          urgent: root.urgent
          fontFamily: root.fontFamily
          run: root.execCommand
        }

        InputTab {
          visible: root.activeTab === "input"
          height: visible ? implicitHeight : 0
          width: parent.width
          d: root.currentData
          foreground: root.foreground
          dim: root.dim
          urgent: root.urgent
          fontFamily: root.fontFamily
          run: root.execCommand
        }

        TuningTab {
          visible: root.activeTab === "tuning"
          height: visible ? implicitHeight : 0
          width: parent.width
          d: root.currentData
          foreground: root.foreground
          dim: root.dim
          urgent: root.urgent
          fontFamily: root.fontFamily
          run: root.execCommand
        }

        LightingTab {
          visible: root.activeTab === "lighting"
          height: visible ? implicitHeight : 0
          width: parent.width
          d: root.currentData
          foreground: root.foreground
          dim: root.dim
          urgent: root.urgent
          fontFamily: root.fontFamily
          run: root.execSilentCommand
        }

        MiscTab {
          visible: root.activeTab === "misc"
          height: visible ? implicitHeight : 0
          width: parent.width
          d: root.currentData
          monochromeBarIcon: root.monochromeBarIcon
          foreground: root.foreground
          dim: root.dim
          fontFamily: root.fontFamily
          run: root.execCommand
          onMonochromeBarIconToggled: root.toggleMonochromeBarIcon()
        }

        Text {
          textFormat: Text.PlainText
          width: parent.width
          text: "Press R to refresh · Tab switches panels"
          color: Qt.darker(root.dim, 1.3)
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
          horizontalAlignment: Text.AlignHCenter
          wrapMode: Text.Wrap
        }
      }
      }
    }
  }
}
