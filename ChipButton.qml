import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Shared choice chip used across the panel tabs. Keeps the repeated
// BorderSurface + Text + MouseArea pattern in one place.
BorderSurface {
  id: root

  property string label: ""
  property bool selected: false
  property string swatchColor: ""
  property color foreground: Commons.Color.foreground
  property color dim: Qt.darker(foreground, 1.45)
  property color accentColor: Commons.Color.accent
  property string fontFamily: Style.font.family

  signal clicked

  implicitWidth: chipRow.implicitWidth + Style.space(14)
  implicitHeight: chipRow.implicitHeight + Style.space(8)
  radius: Style.cornerRadius
  opacity: root.enabled ? 1.0 : 0.45
  color: root.selected ? Style.selectedFillFor(root.foreground, root.foreground) : "transparent"
  borderSpec: root.selected
    ? Border.controlSpec("selected", root.accentColor, root.accentColor)
    : Border.controlSpec("normal", root.dim, root.accentColor)

  Row {
    id: chipRow
    anchors.centerIn: parent
    spacing: Style.space(5)

    Rectangle {
      visible: root.swatchColor !== ""
      width: Style.space(8)
      height: Style.space(8)
      radius: Style.space(4)
      anchors.verticalCenter: parent.verticalCenter
      color: root.swatchColor !== "" ? root.swatchColor : "transparent"
      border.width: 1
      border.color: Qt.rgba(1, 1, 1, 0.35)
    }

    Text {
      id: chipText
      anchors.verticalCenter: parent.verticalCenter
      textFormat: Text.PlainText
      text: root.label
      color: root.foreground
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
      font.bold: true
    }
  }

  MouseArea {
    anchors.fill: parent
    enabled: root.enabled
    cursorShape: root.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
    onClicked: root.clicked()
  }
}
