import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BorderSurface {
  id: root

  property string label: ""
  property string value: "--"
  property string subtitle: ""
  property color foreground: Commons.Color.foreground
  property color dim: Qt.darker(foreground, 1.45)
  property color valueColor: foreground
  property color accentColor: Commons.Color.accent
  property string fontFamily: Style.font.family

  color: Style.hoverFillFor(foreground, foreground)
  borderSpec: Border.controlSpec("normal", dim, accentColor)
  radius: Style.cornerRadius
  implicitHeight: col.implicitHeight + Style.space(16)

  Column {
    id: col
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.top: parent.top
    anchors.bottom: parent.bottom
    anchors.margins: Style.space(8)
    spacing: Style.space(4)

    Text {
      textFormat: Text.PlainText
      width: parent.width
      text: root.label
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
      elide: Text.ElideRight
      maximumLineCount: 1
    }

    Text {
      textFormat: Text.PlainText
      width: parent.width
      text: root.value
      color: root.valueColor
      font.family: root.fontFamily
      font.pixelSize: Style.font.title
      font.bold: true
      elide: Text.ElideRight
      maximumLineCount: 1
    }

    Text {
      visible: root.subtitle !== ""
      textFormat: Text.PlainText
      width: parent.width
      text: root.subtitle
      color: root.dim
      font.family: root.fontFamily
      font.pixelSize: Style.font.caption
      wrapMode: Text.Wrap
      elide: Text.ElideRight
      maximumLineCount: 2
    }
  }
}
