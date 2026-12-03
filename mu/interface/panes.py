"""
Contains the UI classes used to populate the various panes used by Mu.

Copyright (c) 2015-2017 Nicholas H.Tollervey and others (see the AUTHORS file).

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.
"""
import sys
import os
import re
import platform
import logging
import signal
import string
import bisect
import shutil
import os.path
import codecs
import time

from mu.qt.QtCore import (
    Qt,
    QThread,
    QProcess,
    QProcessEnvironment,
    pyqtSignal,
    QTimer,
    QUrl,
    QEvent,
)
from collections import deque
from mu.qt.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QSizePolicy,
    QLineEdit,
    QPushButton,
    QMessageBox,
    QTextEdit,
    QFrame,
    QListWidget,
    QListWidgetItem,
    QGridLayout,
    QLabel,
    QMenu,
    QTreeView,
    QInputDialog,
    QApplication,
    QAbstractItemView,
)
from mu.qt.QtGui import (
    QImage,
    QPixmap,
    QKeySequence,
    QTextCursor,
    QCursor,
    QPainter,
    QDesktopServices,
    QStandardItem,
    QColor,
    QFont,
    QAction,
    QSyntaxHighlighter,
    QTextCharFormat,
    QPen,
    QBrush,
)
from qtconsole.rich_jupyter_widget import RichJupyterWidget
from ..i18n import language_code
from mu.interface.themes import Font, DEFAULT_FONT_SIZE
from mu.interface.themes import DAY_STYLE, NIGHT_STYLE, CONTRAST_STYLE


logger = logging.getLogger(__name__)


CHARTS = True
try:  # pragma: no cover
    from mu.qt.QtCharts import QChart, QLineSeries, QChartView, QValueAxis
except Exception:  # pragma: no cover
    logger.info("Unable to find QChart. Plotter button will not display.")
    QChartView = object
    CHARTS = False


PANE_ZOOM_SIZES = {
    "xs": 8,
    "s": 10,
    "m": 14,
    "l": 16,
    "xl": 18,
    "xxl": 24,
    "xxxl": 28,
}


class JupyterREPLPane(RichJupyterWidget):
    """
    REPL = Read, Evaluate, Print, Loop.

    Displays a Jupyter iPython session.
    """

    on_append_text = pyqtSignal(bytes)

    def __init__(self, theme="day", parent=None):
        super().__init__(parent)
        self.set_theme(theme)
        self.console_height = 10
        self.highlighter = URLHighlighter(self._control.document())
        self._control.setMouseTracking(True)
        self._control.installEventFilter(self)

    def eventFilter(self, obj, event):
        if obj == self._control:
            if event.type() == QEvent.Type.MouseMove:
                if self.get_url_at_pos(event.pos()):
                    self._control.viewport().setCursor(Qt.PointingHandCursor)
                else:
                    self._control.viewport().setCursor(Qt.IBeamCursor)
            elif event.type() == QEvent.Type.MouseButtonRelease:
                # Only handle left click
                if event.button() == Qt.MouseButton.LeftButton:
                    url = self.get_url_at_pos(event.pos())
                    if url:
                        QDesktopServices.openUrl(QUrl(url))
                        return True
        return super().eventFilter(obj, event)

    def get_url_at_pos(self, pos):
        """
        Returns the URL at the given position, if any.
        """
        cursor = self._control.cursorForPosition(pos)
        line = cursor.block().text()
        pos_in_line = cursor.positionInBlock()
        for match in URLHighlighter.URL_REGEX.finditer(line):
            if match.start() <= pos_in_line <= match.end():
                return match.group(0)
        return None

    def _append_plain_text(self, text, *args, **kwargs):
        """
        Ensures appended text is emitted as a signal with associated bytes.
        """
        super()._append_plain_text(text, *args, **kwargs)
        self.on_append_text.emit(text.encode("utf-8"))

    def set_font_size(self, new_size=DEFAULT_FONT_SIZE):
        """
        Sets the font size for all the textual elements in this pane.
        """
        font = self.font
        font.setPointSize(new_size)
        self._set_font(font)

    def set_zoom(self, size):
        """
        Set the current zoom level given the "t-shirt" size.
        """
        self.set_font_size(PANE_ZOOM_SIZES[size])

    def set_theme(self, theme):
        """
        Sets the theme / look for the REPL pane.
        """
        if theme == "contrast":
            self.style_sheet = CONTRAST_STYLE
            self.syntax_style = "bw"
        elif theme == "night":
            self.style_sheet = NIGHT_STYLE
            self.syntax_style = "monokai"
        else:
            self.style_sheet = DAY_STYLE
            self.syntax_style = "default"

    def setFocus(self):
        """
        Override base setFocus so the focus happens to the embedded _control
        within this widget.
        """
        self._control.setFocus()


VT100_RETURN = b"\r"
VT100_BACKSPACE = b"\b"
VT100_DELETE = b"\x1B[\x33\x7E"
VT100_UP = b"\x1B[A"
VT100_DOWN = b"\x1B[B"
VT100_RIGHT = b"\x1B[C"
VT100_LEFT = b"\x1B[D"
VT100_HOME = b"\x1B[H"
VT100_END = b"\x1B[F"


class URLHighlighter(QSyntaxHighlighter):
    """
    Highlights URLs in the text.
    """

    URL_REGEX = re.compile(r"https?://[^\s\"'()<>\[\]]+")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._format = QTextCharFormat()
        self._format.setForeground(QColor("#0000FF"))
        self._format.setFontUnderline(True)

    def highlightBlock(self, text):
        for match in self.URL_REGEX.finditer(text):
            self.setFormat(
                match.start(), match.end() - match.start(), self._format
            )


class MicroPythonREPLPane(QTextEdit):
    """
    REPL = Read, Evaluate, Print, Loop.
"""
    camera_frame_received = pyqtSignal(bytes)
    wifi_stream_detected = pyqtSignal(str)
    audio_stream_detected = pyqtSignal(str)
    """

    This widget represents a REPL client connected to a device running
    MicroPython.

    The device MUST be flashed with MicroPython for this to work.
    """

    def __init__(self, connection, theme="day", parent=None):
        super().__init__(parent)
        self.connection = connection
        self.setFont(Font().load())
        self.font_size = DEFAULT_FONT_SIZE
        self.setAcceptRichText(False)
        self.setReadOnly(False)
        self.setUndoRedoEnabled(False)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.context_menu)
        self.highlighter = URLHighlighter(self.document())
        self.setMouseTracking(True)
        # The following variable maintains the position where we know
        # the device cursor is placed. It is initialized to the beginning
        # of the QTextEdit (i.e. equal to the Qt cursor position)
        self.device_cursor_position = self.textCursor().position()
        self.setObjectName("replpane")
        self.set_theme(theme)
        self.unprocessed_input = b""  # used by process_bytes
        self.decoder = codecs.getincrementaldecoder("utf8")("replace")
        self.camera_streaming = False
        self._cam_buffer = b""
        self.vt100_regex = re.compile(
            r"\x1B\[(?P<count>[\d]*)(;?[\d]*)*(?P<action>[A-Za-z])"
        )
        self.osc_regex = re.compile(
            r"\x1B\](?P<command>[\d]*);(?P<string>[^\x1B]*)\x1B\\"
        )

    def insertFromMimeData(self, source):
        """
        Insert mime data by sending it to the REPL
        """
        if source and source.text():
            to_paste = source.text().replace("\n", "\r").replace("\r\r", "\r")
            if "\r" in to_paste:
                # Enter MicroPython's paste mode for multi-line pastes so
                # indentation isn't messed up.
                self.connection.write(b"\x05")  # Enter paste mode.
                self.connection.write(bytes(to_paste, "utf8"))  # Paste.
                self.connection.write(b"\x04")  # Exit paste mode.
            else:
                # Only a fragment to paste, so just insert as is.
                self.connection.write(bytes(to_paste, "utf8"))  # Paste.

    def context_menu(self):
        """
        Creates custom context menu with just copy and paste.
        """
        menu = QMenu(self)
        if platform.system() == "Darwin":
            copy_keys = QKeySequence("Ctrl+C")
            paste_keys = QKeySequence("Ctrl+V")
        else:
            copy_keys = QKeySequence("Ctrl+Shift+C")
            paste_keys = QKeySequence("Ctrl+Shift+V")

        copy_action = QAction("Copy", self)
        copy_action.setShortcut(copy_keys)
        copy_action.triggered.connect(self.copy)
        menu.addAction(copy_action)
        paste_action = QAction("Paste", self)
        paste_action.setShortcut(paste_keys)
        paste_action.triggered.connect(self.paste)
        menu.addAction(paste_action)
        menu.exec(QCursor.pos())

    def set_theme(self, theme):
        self.set_font_size(self.font_size)

    def send(self, msg):
        self.connection.write(msg)

    def keyPressEvent(self, data):
        """
        Called when the user types something in the REPL.

        Correctly encodes it and sends it to the connected device.
        """
        tc = self.textCursor()
        key = data.key()
        ctrl_only = data.modifiers() == Qt.ControlModifier
        meta_only = data.modifiers() == Qt.MetaModifier
        ctrl_shift_only = (
            data.modifiers() == Qt.ControlModifier | Qt.ShiftModifier
        )
        shift_down = data.modifiers() & Qt.ShiftModifier
        on_osx = platform.system() == "Darwin"

        if key == Qt.Key_Return:
            # Move cursor to the end of document before sending carriage return
            tc.movePosition(QTextCursor.End, mode=QTextCursor.MoveAnchor)
            self.device_cursor_position = tc.position()
            self.send(VT100_RETURN)
        elif key == Qt.Key_Backspace:
            if not self.delete_selection():
                self.send(VT100_BACKSPACE)
        elif key == Qt.Key_Delete:
            if not self.delete_selection():
                self.send(VT100_DELETE)
        elif key == Qt.Key_Up:
            self.send(VT100_UP)
        elif key == Qt.Key_Down:
            self.send(VT100_DOWN)
        elif key == Qt.Key_Right:
            if shift_down:
                # Text selection - pass down
                super().keyPressEvent(data)
            elif tc.hasSelection():
                self.move_cursor_to(tc.selectionEnd())
            else:
                self.send(VT100_RIGHT)
        elif key == Qt.Key_Left:
            if shift_down:
                # Text selection - pass down
                super().keyPressEvent(data)
            elif tc.hasSelection():
                self.move_cursor_to(tc.selectionStart())
            else:
                self.send(VT100_LEFT)
        elif key == Qt.Key_Home:
            self.send(VT100_HOME)
        elif key == Qt.Key_End:
            self.send(VT100_END)
        elif (on_osx and meta_only) or (not on_osx and ctrl_only):
            # Handle the Control key. On OSX/macOS/Darwin (python calls this
            # platform Darwin), this is handled by Qt.MetaModifier. Other
            # platforms (Linux, Windows) call this Qt.ControlModifier. Go
            # figure. See http://doc.qt.io/qt-5/qt.html#KeyboardModifier-enum
            if Qt.Key_A <= key <= Qt.Key_Z:
                # The microbit treats an input of \x01 as Ctrl+A, etc.
                self.send(bytes([1 + key - Qt.Key_A]))
        elif ctrl_shift_only or (on_osx and ctrl_only):
            # Command-key on Mac, Ctrl-Shift on Win/Lin
            if key == Qt.Key_C:
                self.copy()
            elif key == Qt.Key_V:
                self.delete_selection()
                self.paste()
        else:
            self.delete_selection()
            self.send(bytes(data.text(), "utf8"))

    def set_qtcursor_to_devicecursor(self):
        """
        Resets the Qt TextCursor to where we know the device has the cursor
        placed.
        """
        tc = self.textCursor()
        tc.setPosition(self.device_cursor_position)
        self.setTextCursor(tc)

    def set_devicecursor_to_qtcursor(self):
        """
        Call this whenever the cursor has been moved by the user, to send
        the cursor movement to the device.
        """
        self.move_cursor_to(self.textCursor().position())

    def move_cursor_to(self, new_position):
        """Move the cursor, by sending vt100 left/right signals through
        serial. The Qt cursor is first returned to the known location
        of the device cursor.  Then the appropriate number of move
        left or right signals are send.  The Qt cursor is not moved to
        the new_position here, but will be moved once receiving a
        response (in process_tty_data).
        """
        # Reset Qt cursor position
        self.set_qtcursor_to_devicecursor()
        # Calculate number of steps
        steps = new_position - self.device_cursor_position

        # Limit cursor movement to the last line
        if steps < 0:
            cursor = self.textCursor()
            cursor.setPosition(self.device_cursor_position)
            cursor.movePosition(
                QTextCursor.StartOfLine,
                mode=QTextCursor.KeepAnchor,
            )
            line_start = cursor.selectionStart()
            if line_start > new_position:
                return

        # Send the appropriate right/left moves
        if steps > 0:
            # Move cursor right if positive
            self.send(VT100_RIGHT * steps)
        elif steps < 0:
            # Move cursor left if negative
            self.send(VT100_LEFT * abs(steps))

    def delete_selection(self):
        """
        Returns true if deletion happened, returns false if there was no
        selection to delete.
        """
        tc = self.textCursor()
        if tc.hasSelection():
            # Calculate how much should be deleted (N)
            selectionSize = tc.selectionEnd() - tc.selectionStart()
            # Move cursor to end of selection
            self.move_cursor_to(tc.selectionEnd())
            # Send N backspaces
            self.send(VT100_BACKSPACE * selectionSize)
            return True
        return False

    def mouseReleaseEvent(self, mouseEvent):
        """Called whenever a user have had a mouse button pressed, and
        releases it. We pass it through to the normal way Qt handles
        button pressed, but also sends as cursor movement signal to
        the device (except if a selection is made, for selections we first
        move the cursor on deselection)
        """
        if mouseEvent.button() == Qt.MouseButton.LeftButton:
            url = self.get_url_at_pos(mouseEvent.pos())
            if url:
                QDesktopServices.openUrl(QUrl(url))
                return

        super().mouseReleaseEvent(mouseEvent)

        # If when a user have clicked and not made a selection
        # move the device cursor to where the user clicked
        if not self.textCursor().hasSelection():
            self.set_devicecursor_to_qtcursor()

    def mouseMoveEvent(self, event):
        """
        Change cursor to hand when hovering over a URL.
        """
        if self.get_url_at_pos(event.pos()):
            self.viewport().setCursor(Qt.PointingHandCursor)
        else:
            self.viewport().setCursor(Qt.IBeamCursor)
        super().mouseMoveEvent(event)

    def get_url_at_pos(self, pos):
        """
        Returns the URL at the given position, if any.
        """
        cursor = self.cursorForPosition(pos)
        line = cursor.block().text()
        pos_in_line = cursor.positionInBlock()
        for match in URLHighlighter.URL_REGEX.finditer(line):
            if match.start() <= pos_in_line <= match.end():
                return match.group(0)
        return None

    def process_tty_data(self, data):
        """
        Given some incoming bytes of data, work out how to handle / display
        them in the REPL widget.
        If received input is incomplete, stores remainder in
        self.unprocessed_input.

        Updates the self.device_cursor_position to match that of the device
        for every input received.
        """
        # Check for Wi-Fi camera stream announce from ESP32
        if b"[Vision] Starting WiFi stream at " in data:
            try:
                text_peek = data.decode("latin1", "replace")
                m = re.search(r"\[Vision\] Starting WiFi stream at (http://[^\s]+)", text_peek)
                if m:
                    stream_url = m.group(1).rstrip(".")
                    self.wifi_stream_detected.emit(stream_url)
            except Exception:
                pass

        # Check for Wi-Fi audio stream announce from ESP32
        if b"[Audio] Starting WiFi audio stream at " in data:
            try:
                text_peek = data.decode("latin1", "replace")
                m = re.search(r"\[Audio\] Starting WiFi audio stream at (http://[^\s]+)", text_peek)
                if m:
                    audio_url = m.group(1).rstrip(".")
                    self.audio_stream_detected.emit(audio_url)
            except Exception:
                pass

        # Intercept camera video stream before feeding binary bytes to text decoder
        if not self.camera_streaming:
            if b"[Vision] Starting PC stream" in data or b"\xff\xd8\xff" in data:
                self.camera_streaming = True

        if self.camera_streaming:
            self._cam_buffer += data
            data = b""
            # Check for stream end / exception conditions
            if b"Traceback (most recent call last)" in self._cam_buffer or b"[Vision] Stream stopped" in self._cam_buffer:
                self.camera_streaming = False
                data = self._cam_buffer
                self._cam_buffer = b""
            else:
                while True:
                    soi = self._cam_buffer.find(b"\xff\xd8")
                    if soi == -1:
                        if len(self._cam_buffer) > 4:
                            data += self._cam_buffer[:-2]
                            self._cam_buffer = self._cam_buffer[-2:]
                        break
                    if soi > 0:
                        data += self._cam_buffer[:soi]
                        self._cam_buffer = self._cam_buffer[soi:]

                    # Check for premature next SOI (corrupted/truncated frame from packet loss)
                    next_soi = self._cam_buffer.find(b"\xff\xd8", 2)
                    eoi = self._cam_buffer.find(b"\xff\xd9", 2)

                    if next_soi != -1 and (eoi == -1 or next_soi < eoi):
                        # Frame was cut off mid-transmission. Discard partial frame and advance to next.
                        self._cam_buffer = self._cam_buffer[next_soi:]
                        continue

                    if eoi == -1:
                        break
                    jpg_frame = self._cam_buffer[: eoi + 2]
                    self._cam_buffer = self._cam_buffer[eoi + 2 :]
                    self.camera_frame_received.emit(jpg_frame)

        if not data:
            return

        i = 0
        data = self.decoder.decode(data)
        if len(self.unprocessed_input) > 0:
            # Prepend bytes from last time, that wasn't processed
            data = self.unprocessed_input + data
            self.unprocessed_input = ""

        # Reset cursor. E.g. if doing a selection, the qt cursor and
        # device cursor will not match, we reset it here to make sure
        # they do match (this removes any selections when new input is
        # received)
        self.set_qtcursor_to_devicecursor()
        tc = self.textCursor()

        while i < len(data):
            if data[i] == "\b":
                tc.movePosition(QTextCursor.Left)
                self.device_cursor_position = tc.position()
            elif data[i] == "\r":
                # Carriage return. Do nothing, we handle newlines when
                # reading \n
                pass
            elif data[i] == "\x1b":
                # Escape
                if len(data) > i + 1 and data[i + 1] == "[":
                    # VT100 cursor detected: <Esc>[
                    match = self.vt100_regex.search(data[i:])
                    if match:
                        # move to (almost) after control seq
                        # (will ++ at end of loop)
                        i += match.end() - 1
                        count_string = match.group("count")
                        count = 1 if count_string == "" else int(count_string)
                        action = match.group("action")
                        if action == "A":  # up
                            tc.movePosition(QTextCursor.Up, n=count)
                            self.device_cursor_position = tc.position()
                        elif action == "B":  # down
                            tc.movePosition(QTextCursor.Down, n=count)
                            self.device_cursor_position = tc.position()
                        elif action == "C":  # right
                            tc.movePosition(QTextCursor.Right, n=count)
                            self.device_cursor_position = tc.position()
                        elif action == "D":  # left
                            tc.movePosition(QTextCursor.Left, n=count)
                            self.device_cursor_position = tc.position()
                        elif action == "K":  # delete things
                            if count_string == "":  # delete to end of line
                                tc.movePosition(
                                    QTextCursor.EndOfLine,
                                    mode=QTextCursor.KeepAnchor,
                                )
                                tc.removeSelectedText()
                                self.device_cursor_position = tc.position()
                        else:
                            # Unknown action, log warning and ignore
                            command = match.group(0).replace("\x1B", "<Esc>")
                            msg = "Received unsupported VT100 command: {}"
                            logger.warning(msg.format(command))
                    else:
                        # Cursor detected, but no match, must be
                        # incomplete input
                        self.unprocessed_input = data[i:]
                        break
                elif len(data) > i + 1 and data[i + 1] == "]":
                    # OSC cursor detected: <Esc>]
                    match = self.osc_regex.search(data[i:])
                    if match:
                        # move to (almost) after control seq
                        # (will ++ at end of loop)
                        i += match.end() - 1
                        command = match.group("command")
                        string = match.group("string")
                        if command == "0":  # Set window title and icon name
                            logger.warning("dropped title {}".format(string))
                        else:
                            # Unknown action, log warning and ignore
                            command = match.group(0).replace("\x1B", "<Esc>")
                            msg = "Received unsupported VT100 command: {}"
                            logger.warning(msg.format(command))
                    else:
                        # Cursor detected, but no match, must be
                        # incomplete input
                        self.unprocessed_input = data[i:]
                        break
                elif len(data) == i + 1:
                    # Escape received as end of transmission. Perhaps
                    # the transmission is incomplete, wait until next
                    # bytes are received to determine what to do
                    self.unprocessed_input = data[i:]
                    break
            elif data[i] == "\n":
                tc.movePosition(QTextCursor.End)
                self.device_cursor_position = tc.position() + 1
                self.setTextCursor(tc)
                self.insertPlainText(data[i])
            elif data[i] == "\x04" or (
                ord(data[i]) < 32
                and data[i] not in ("\t", "\n", "\r", "\b", "\x1b")
            ):
                # Non-printable control characters (such as EOT \x04 from raw REPL)
                # should not be inserted into the text widget as broken glyphs.
                pass
            else:
                # Char received, with VT100 that should be interpreted
                # as overwrite the char in front of the cursor
                tc.deleteChar()
                self.device_cursor_position = tc.position() + 1
                self.insertPlainText(data[i])
            self.setTextCursor(tc)
            i += 1
        # Scroll textarea if necessary to see cursor
        self.ensureCursorVisible()

    def clear(self):
        """
        Clears the text of the REPL.
        """
        self.setText("")

    def set_font_size(self, new_size=DEFAULT_FONT_SIZE):
        """
        Sets the font size for all the textual elements in this pane.
        """
        self.font_size = new_size
        font = self.font()
        font.setPointSize(new_size)
        self.setFont(font)

    def set_zoom(self, size):
        """
        Set the current zoom level given the "t-shirt" size.
        """
        self.set_font_size(PANE_ZOOM_SIZES[size])


class SnekREPLPane(MicroPythonREPLPane):
    """
    REPL = Read, Evaluate, Print, Loop.

    This widget represents a REPL client connected to a device running
    Snek.

    The device MUST be flashed with Snek for this to work.
    """

    def __init__(self, connection, theme="day", parent=None):
        super().__init__(connection, theme, parent)
        self.getting_text = False
        self.text = b""
        self.text_recv = None

    def keyPressEvent(self, data):
        """
        Called when the user types something in the REPL.

        Correctly encodes it and sends it to the connected device.
        """
        tc = self.textCursor()
        key = data.key()
        mod = data.modifiers().value
        if not mod:
            mod = 0
        ctrl_only = mod == Qt.ControlModifier.value
        meta_only = mod == Qt.MetaModifier.value
        ctrl_shift_only = (
            mod == Qt.ControlModifier.value | Qt.ShiftModifier.value
        )
        shift_down = mod & Qt.ShiftModifier.value
        on_osx = platform.system() == "Darwin"

        if key == Qt.Key_Return:
            # Move cursor to the end of document before sending carriage return
            tc.movePosition(QTextCursor.End, mode=QTextCursor.MoveAnchor)
            self.device_cursor_position = tc.position()
            self.send(VT100_RETURN)
        elif key == Qt.Key_Backspace:
            if not self.delete_selection():
                self.send(VT100_BACKSPACE)
        elif key == Qt.Key_Delete:
            if not self.delete_selection():
                self.send(VT100_DELETE)
        elif key == Qt.Key_Right:
            if shift_down:
                # Text selection - pass down
                super().keyPressEvent(data)
            elif tc.hasSelection():
                self.move_cursor_to(tc.selectionEnd())
        elif key == Qt.Key_Left:
            if shift_down:
                # Text selection - pass down
                super().keyPressEvent(data)
            elif tc.hasSelection():
                self.move_cursor_to(tc.selectionStart())
        elif (on_osx and meta_only) or (not on_osx and ctrl_only):
            # Handle the Control key. On OSX/macOS/Darwin (python calls this
            # platform Darwin), this is handled by Qt.MetaModifier. Other
            # platforms (Linux, Windows) call this Qt.ControlModifier. Go
            # figure. See http://doc.qt.io/qt-5/qt.html#KeyboardModifier-enum
            if Qt.Key_A <= key <= Qt.Key_Z:
                # The microbit treats an input of \x01 as Ctrl+A, etc.
                self.send(bytes([1 + key - Qt.Key_A]))
        elif ctrl_shift_only or (on_osx and ctrl_only):
            # Command-key on Mac, Ctrl-Shift on Win/Lin
            if key == Qt.Key_C:
                self.copy()
            elif key == Qt.Key_V:
                self.delete_selection()
                self.paste()
        else:
            self.delete_selection()
            self.send(bytes(data.text(), "utf8"))

    def insertFromMimeData(self, source):
        """
        Insert mime data by sending it to the REPL
        """
        if source and source.text():
            text = source.text().replace("\r\n", "\n").replace("\r", "\n")
            self.connection.write(bytes(text, "utf8"))

    def set_devicecursor_to_qtcursor(self):
        # Move cursor to the end of document
        tc = self.textCursor()
        tc.movePosition(QTextCursor.End, mode=QTextCursor.MoveAnchor)
        self.device_cursor_position = tc.position()

    def send_commands(self, commands):
        """
        Send commands to the REPL via raw mode.
        """
        raw_on = [  # Sequence of commands to get into raw mode.
            b"\x0e\x03",
        ]
        commands = [c.encode("utf-8") for c in commands]
        raw_off = [
            b"\x0f",
        ]
        command_sequence = raw_on + commands + raw_off
        logger.info(command_sequence)
        self.execute(command_sequence)

    def execute(self, commands):
        """
        Execute a series of commands over a period of time (scheduling
        remaining commands to be run in the next iteration of the event loop).
        """
        if commands:
            command = commands[0]
            logger.info("Sending command {}".format(command))
            self.connection.write(command)
            remainder = commands[1:]
            remaining_task = lambda commands=remainder: self.execute(commands)
            QTimer.singleShot(1000, remaining_task)

    def process_bytes(self, data):
        """
        Given some incoming bytes of data, work out how to handle / display
        them in the REPL widget.
        """
        tc = self.textCursor()
        # The text cursor must be on the last line of the document. If it isn't
        # then move it there.
        while tc.movePosition(QTextCursor.Down):
            pass
        i = 0
        while i < len(data):
            if data[i] == 2:  # ctrl-b
                self.getting_text = True
                self.text = b""
            elif data[i] == 3:  # ctrl-c
                if self.text_recv:
                    s = self.text.decode("utf-8", "replace")
                    self.text_recv.recv_text(s)
                    self.text = b""
                self.getting_text = False
            elif data[i] == 17 or data[i] == 19:  # XON/XOFF
                pass
            else:
                if self.getting_text:
                    if data[i] != 13:
                        self.text += bytes([data[i]])
                else:
                    if data[i] == 8:  # \b
                        tc.movePosition(QTextCursor.Left)
                        self.setTextCursor(tc)
                    elif data[i] == 13:  # \r
                        pass
                    elif data[i] == 10:  # \n
                        tc.movePosition(QTextCursor.End)
                        self.setTextCursor(tc)
                        self.insertPlainText(chr(data[i]))
                    else:
                        tc.deleteChar()
                        self.setTextCursor(tc)
                        self.insertPlainText(chr(data[i]))
            i += 1
        self.ensureCursorVisible()


HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),        # Thumb
    (0, 5), (5, 6), (6, 7), (7, 8),        # Index
    (5, 9), (9, 10), (10, 11), (11, 12),   # Middle
    (9, 13), (13, 14), (14, 15), (15, 16), # Ring
    (13, 17), (17, 18), (18, 19), (19, 20),# Pinky
    (0, 17)                                # Palm base
]

class WifiCameraWorker(QThread):
    """
    Background worker thread that receives MJPEG video stream over HTTP Wi-Fi.
    Extracts JPEG frames and emits frame_received(bytes).
    """
    frame_received = pyqtSignal(bytes)
    connection_status = pyqtSignal(bool, str)

    def __init__(self, url):
        super().__init__()
        self.url = url.strip()
        if not self.url.startswith("http://") and not self.url.startswith("https://"):
            self.url = "http://" + self.url
        self._running = True

    def stop(self):
        self._running = False
        self.wait(1000)

    def run(self):
        import requests
        try:
            self.connection_status.emit(True, "Connecting…")
            with requests.get(self.url, stream=True, timeout=8) as response:
                if response.status_code != 200:
                    self.connection_status.emit(False, f"HTTP Error {response.status_code}")
                    return
                self.connection_status.emit(True, "Connected")
                buf = b""
                for chunk in response.iter_content(chunk_size=4096):
                    if not self._running:
                        break
                    if not chunk:
                        continue
                    buf += chunk
                    while True:
                        soi = buf.find(b"\xff\xd8")
                        if soi == -1:
                            if len(buf) > 4:
                                buf = buf[-2:]
                            break
                        if soi > 0:
                            buf = buf[soi:]
                        eoi = buf.find(b"\xff\xd9", 2)
                        if eoi == -1:
                            break
                        jpg = buf[: eoi + 2]
                        buf = buf[eoi + 2 :]
                        self.frame_received.emit(jpg)
        except Exception as e:
            if self._running:
                self.connection_status.emit(False, str(e))


class CameraPane(QWidget):
    """
    Live Camera / AI Vision Docking Pane with built-in MediaPipe Hand Tracking.
    1. Real-time JPEG video rendering (Qt native) over USB Serial OR Wi-Fi
    2. MediaPipe hand skeleton & landmark overlay (QPainter)
    3. Emits ai_feedback_ready signal with index fingertip coords for REPL injection.
    4. Supports wireless Wi-Fi AI coordinate feedback directly to ESP32 HTTP endpoint.
    """
    ai_feedback_ready = pyqtSignal(dict)

    def __init__(self, parent=None, theme="day"):
        super().__init__(parent)
        self.setObjectName("camerapane")
        self.total_frames = 0
        self.frame_count = 0
        self.last_fps_time = time.time()
        self.current_fps = 0.0

        # Wi-Fi streaming components
        self.wifi_worker = None
        self.wifi_url = None
        self.flip_image = False

        # MediaPipe Hands detector
        self.hands_detector = None
        self._init_mediapipe()

        # Throttling AI feedback to serial to avoid UART congestion (max 15 times/sec)
        self.last_feedback_time = 0.0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        # Header status bar
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        self.lbl_status = QLabel(_("● LIVE (USB) | AI ACTIVE"))
        self.lbl_status.setStyleSheet("font-weight: bold; color: #2e7d32; font-size: 11px;")
        self.btn_flip = QPushButton(_("Flip 180°"))
        self.btn_flip.setCheckable(True)
        self.btn_flip.setStyleSheet("font-size: 11px; padding: 1px 6px;")
        self.btn_flip.toggled.connect(self._toggle_flip)

        self.btn_install_ai = QPushButton(_("Install AI Engine"))
        self.btn_install_ai.setStyleSheet("font-size: 11px; padding: 1px 8px; font-weight: bold; background-color: #e3f2fd; color: #1565c0; border: 1px solid #90caf9; border-radius: 3px;")
        self.btn_install_ai.clicked.connect(self._install_ai_packages)
        self.btn_install_ai.setVisible(self.hands_detector is None)

        self.lbl_resolution = QLabel("320x240")
        self.lbl_resolution.setStyleSheet("color: #777; font-size: 11px;")
        self.lbl_ai_info = QLabel("")
        self.lbl_ai_info.setStyleSheet("color: #d32f2f; font-weight: bold; font-size: 11px;")
        self.lbl_fps = QLabel("0.0 FPS")
        self.lbl_fps.setStyleSheet("font-weight: bold; color: #1976d2; font-size: 11px;")

        header.addWidget(self.lbl_status)
        header.addSpacing(6)
        header.addWidget(self.btn_flip)
        header.addSpacing(6)
        header.addWidget(self.btn_install_ai)
        header.addSpacing(8)
        header.addWidget(self.lbl_ai_info)
        header.addStretch()
        header.addWidget(self.lbl_resolution)
        header.addSpacing(8)
        header.addWidget(self.lbl_fps)
        layout.addLayout(header)

        # Wi-Fi connection bar
        wifi_bar = QHBoxLayout()
        wifi_bar.setContentsMargins(0, 0, 0, 0)
        wifi_bar.setSpacing(4)

        lbl_wifi = QLabel(_("Wi-Fi:"))
        lbl_wifi.setStyleSheet("font-size: 11px; font-weight: bold; color: #555;")
        self.txt_wifi_url = QLineEdit()
        self.txt_wifi_url.setPlaceholderText("http://192.168.x.x:8080/")
        self.txt_wifi_url.setStyleSheet("font-size: 11px; padding: 2px 4px; border: 1px solid #ccc; border-radius: 3px;")
        self.txt_wifi_url.returnPressed.connect(self._toggle_wifi_connection)

        self.btn_wifi_connect = QPushButton(_("Connect"))
        self.btn_wifi_connect.setStyleSheet("font-size: 11px; padding: 2px 8px; font-weight: bold;")
        self.btn_wifi_connect.clicked.connect(self._toggle_wifi_connection)

        wifi_bar.addWidget(lbl_wifi)
        wifi_bar.addWidget(self.txt_wifi_url)
        wifi_bar.addWidget(self.btn_wifi_connect)
        layout.addLayout(wifi_bar)

        # Wi-Fi error message label (wrapped cleanly below Wi-Fi bar)
        self.lbl_wifi_error = QLabel("")
        self.lbl_wifi_error.setWordWrap(True)
        self.lbl_wifi_error.setStyleSheet(
            "color: #ef5350; font-size: 11px; padding: 3px 6px; "
            "background: rgba(239, 83, 80, 0.12); border: 1px solid rgba(239, 83, 80, 0.3); border-radius: 3px;"
        )
        self.lbl_wifi_error.setVisible(False)
        layout.addWidget(self.lbl_wifi_error)

        # Video viewport
        self.video_label = QLabel()
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setMinimumSize(320, 240)
        self.video_label.setWordWrap(True)
        self.video_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.video_label.setStyleSheet("background-color: #1a1a1a; border-radius: 4px;")
        self.video_label.setText(_("Waiting for camera stream…"))
        layout.addWidget(self.video_label)

        self.set_theme(theme)

    def _toggle_flip(self, checked):
        self.flip_image = checked

    def _init_mediapipe(self):
        try:
            import numpy as np
            import mediapipe as mp
            self.hands_detector = mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=1,
                min_detection_confidence=0.35,
                min_tracking_confidence=0.3
            )
            logger.info("MediaPipe Hands initialized in CameraPane.")
            if hasattr(self, "lbl_status"):
                self.lbl_status.setText(_("● LIVE (USB) | AI ACTIVE"))
        except Exception as e:
            logger.info("MediaPipe/numpy not available (%s). Operating in pure video viewer mode.", e)
            self.hands_detector = None
            if hasattr(self, "lbl_status"):
                self.lbl_status.setText(_("● LIVE (USB) | VIEWER"))
                self.lbl_status.setStyleSheet("font-weight: bold; color: #1565c0; font-size: 11px;")

    def _install_ai_packages(self):
        """Install vision/MediaPipe packages in background if missing."""
        import subprocess
        import sys
        import threading
        if hasattr(self, "btn_install_ai"):
            self.btn_install_ai.setEnabled(False)
            self.btn_install_ai.setText(_("Installing AI..."))

        def worker():
            try:
                cmd = [sys.executable, "-m", "pip", "install", "numpy", "opencv-python", "mediapipe<=0.10.11"]
                subprocess.check_call(cmd)
                self._init_mediapipe()
                if self.hands_detector and hasattr(self, "btn_install_ai"):
                    self.btn_install_ai.setVisible(False)
                elif hasattr(self, "btn_install_ai"):
                    self.btn_install_ai.setText(_("Install Failed"))
                    self.btn_install_ai.setEnabled(True)
            except Exception as e:
                logger.error("AI package install error: %s", e)
                if hasattr(self, "btn_install_ai"):
                    self.btn_install_ai.setText(_("Install Failed"))
                    self.btn_install_ai.setEnabled(True)

        t = threading.Thread(target=worker, daemon=True)
        t.start()

    def display_frame(self, jpg_bytes):
        """
        Decode JPEG, run MediaPipe Hand Landmark detection if available,
        draw skeleton overlay, and emit AI feedback coordinates for serial REPL injection.
        """
        image = QImage.fromData(jpg_bytes, "JPG")
        if image.isNull():
            return

        if self.flip_image:
            image = image.mirrored(True, True)

        w, h = image.width(), image.height()
        self.total_frames += 1
        self.frame_count += 1
        now = time.time()
        dt = now - self.last_fps_time
        if dt >= 1.0:
            self.current_fps = self.frame_count / dt
            self.lbl_fps.setText(f"{self.current_fps:.1f} FPS")
            self.frame_count = 0
            self.last_fps_time = now

        self.lbl_resolution.setText(f"{w}x{h}")

        landmarks = None
        if self.hands_detector:
            try:
                import numpy as np
                try:
                    import cv2
                    nparr = np.frombuffer(jpg_bytes, np.uint8)
                    img_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
                    if self.flip_image:
                        img_rgb = cv2.flip(img_rgb, -1)
                except Exception:
                    rgb_img = image.convertToFormat(QImage.Format_RGB888)
                    ptr = rgb_img.bits()
                    ptr.setsize(rgb_img.byteCount())
                    img_rgb = np.array(ptr, copy=True).reshape(h, w, 3)

                results = self.hands_detector.process(img_rgb)
                if results and results.multi_hand_landmarks:
                    landmarks = results.multi_hand_landmarks[0]
            except Exception as e:
                logger.debug("MediaPipe detection error: %s", e)

        # Draw skeleton overlay on QImage using QPainter if landmarks detected
        if landmarks:
            painter = QPainter(image)
            painter.setRenderHint(QPainter.Antialiasing)

            # Draw skeleton connection lines
            pen_line = QPen(QColor(0, 255, 0), 2)
            painter.setPen(pen_line)
            pts = [(int(lm.x * w), int(lm.y * h)) for lm in landmarks.landmark]
            for p1, p2 in HAND_CONNECTIONS:
                if p1 < len(pts) and p2 < len(pts):
                    painter.drawLine(pts[p1][0], pts[p1][1], pts[p2][0], pts[p2][1])

            # Draw joint landmark circles
            pen_dot = QPen(QColor(255, 0, 0), 1)
            painter.setPen(pen_dot)
            painter.setBrush(QColor(255, 255, 0))
            for idx, (px, py) in enumerate(pts):
                r = 4 if idx in (4, 8, 12, 16, 20) else 2
                painter.drawEllipse(px - r, py - r, r * 2, r * 2)

            # Highlight index fingertip (Landmark 8)
            if len(pts) > 8:
                ix, iy = pts[8]
                painter.setPen(QPen(QColor(255, 0, 0), 2))
                painter.setBrush(QColor(255, 50, 50))
                painter.drawEllipse(ix - 5, iy - 5, 10, 10)
                self.lbl_ai_info.setText(f"Hand: ({ix}, {iy})")

                # Emit feedback to ESP32 (throttled to ~15Hz)
                if now - self.last_feedback_time >= 0.066:
                    self.last_feedback_time = now
                    fb_payload = {
                        "hand_x": ix,
                        "hand_y": iy,
                        "hand_detected": True
                    }
                    self.ai_feedback_ready.emit(fb_payload)
                    if self.wifi_url:
                        self._send_wifi_ai_feedback(fb_payload)
            painter.end()
        else:
            self.lbl_ai_info.setText("")
            if now - self.last_feedback_time >= 0.3:
                self.last_feedback_time = now
                fb_payload = {"hand_x": 0, "hand_y": 0, "hand_detected": False}
                self.ai_feedback_ready.emit(fb_payload)
                if self.wifi_url:
                    self._send_wifi_ai_feedback(fb_payload)

        pixmap = QPixmap.fromImage(image)
        lbl_size = self.video_label.size()
        if lbl_size.width() > 10 and lbl_size.height() > 10:
            scaled = pixmap.scaled(lbl_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.video_label.setPixmap(scaled)
        else:
            self.video_label.setPixmap(pixmap)

    def _toggle_wifi_connection(self):
        if self.wifi_worker and self.wifi_worker.isRunning():
            self.disconnect_wifi()
        else:
            url = self.txt_wifi_url.text().strip()
            if url:
                self.connect_wifi(url)

    def connect_wifi(self, url):
        """
        Connects to an ESP32 MJPEG HTTP video stream over Wi-Fi.
        """
        self.disconnect_wifi()
        self.wifi_url = url
        self.txt_wifi_url.setText(url)
        self.lbl_status.setText(_("● CONNECTING (Wi-Fi)…"))
        self.lbl_status.setStyleSheet("font-weight: bold; color: #1565c0; font-size: 11px;")
        self.lbl_status.setToolTip("")
        if hasattr(self, "lbl_wifi_error"):
            self.lbl_wifi_error.setVisible(False)
        self.btn_wifi_connect.setText(_("Disconnect"))

        self.wifi_worker = WifiCameraWorker(url)
        self.wifi_worker.frame_received.connect(self.display_frame)
        self.wifi_worker.connection_status.connect(self._on_wifi_status)
        self.wifi_worker.start()

    def disconnect_wifi(self):
        """
        Disconnects the Wi-Fi streaming thread.
        """
        if self.wifi_worker:
            self.wifi_worker.stop()
            self.wifi_worker = None
        self.wifi_url = None
        self.btn_wifi_connect.setText(_("Connect"))
        self.lbl_status.setText(_("● LIVE (USB) | AI ACTIVE"))
        self.lbl_status.setStyleSheet("font-weight: bold; color: #2e7d32; font-size: 11px;")
        self.lbl_status.setToolTip("")
        if hasattr(self, "lbl_wifi_error"):
            self.lbl_wifi_error.setVisible(False)

    def _on_wifi_status(self, connected, message):
        if connected:
            self.lbl_status.setText(_("● LIVE (Wi-Fi) | AI ACTIVE"))
            self.lbl_status.setStyleSheet("font-weight: bold; color: #1b5e20; font-size: 11px;")
            self.lbl_status.setToolTip("")
            if hasattr(self, "lbl_wifi_error"):
                self.lbl_wifi_error.setVisible(False)
        else:
            self.lbl_status.setText(_("● Wi-Fi: Disconnected"))
            self.lbl_status.setStyleSheet("font-weight: bold; color: #c62828; font-size: 11px;")
            self.lbl_status.setToolTip(str(message))
            self.btn_wifi_connect.setText(_("Connect"))

            # Human-friendly, nicely wrapped error message below the input bar
            msg_str = str(message)
            msg_lower = msg_str.lower()
            if "timeout" in msg_lower or "timed out" in msg_lower:
                human_err = "⚠️ " + _("Connection timed out: Check if start_wifi_stream() is running on the board and IP/port (8080) is correct.")
            elif "refused" in msg_lower:
                human_err = "⚠️ " + _("Connection refused: The camera streaming server has not started on the board yet.")
            else:
                prefix = _("Wi-Fi connection error")
                err_detail = msg_str[:120] + "…" if len(msg_str) > 120 else msg_str
                human_err = f"⚠️ {prefix}: {err_detail}"

            if hasattr(self, "lbl_wifi_error"):
                self.lbl_wifi_error.setText(human_err)
                self.lbl_wifi_error.setVisible(True)

    def _send_wifi_ai_feedback(self, data):
        """
        Asynchronously sends MediaPipe AI coordinates over Wi-Fi to the ESP32 HTTP endpoint.
        """
        if not self.wifi_url:
            return

        def _worker():
            try:
                import requests
                from urllib.parse import urlparse
                parsed = urlparse(self.wifi_url)
                base = f"{parsed.scheme}://{parsed.netloc}"
                hx = data.get("hand_x", 0)
                hy = data.get("hand_y", 0)
                det = 1 if data.get("hand_detected", False) else 0
                requests.get(f"{base}/ai?x={hx}&y={hy}&det={det}", timeout=0.3)
            except Exception:
                pass

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    def closeEvent(self, event):
        self.disconnect_wifi()
        if self.hands_detector:
            try:
                self.hands_detector.close()
            except Exception:
                pass
            self.hands_detector = None
        super().closeEvent(event)

    def set_theme(self, theme):
        if theme == "night":
            self.setStyleSheet("background-color: #2b2b2b; color: #ffffff;")
            self.video_label.setStyleSheet("background-color: #141414; border-radius: 4px; color: #888;")
        else:
            self.setStyleSheet("background-color: #f7f7f7; color: #222222;")
            self.video_label.setStyleSheet("background-color: #000000; border-radius: 4px; color: #aaa;")


class WifiAudioWorker(QThread):
    """
    Background worker thread that receives continuous 16-bit mono WAV PCM audio
    from an ESP32 INMP441 HTTP stream (default port 8081) in pure monitor mode.
    """

    pcm_received = pyqtSignal(bytes)
    connection_status = pyqtSignal(bool, str)

    def __init__(self, url):
        super().__init__()
        self.url = url.strip()
        if not self.url.startswith("http://") and not self.url.startswith("https://"):
            self.url = "http://" + self.url
        self._running = True
        self._response = None

    def stop(self):
        self._running = False
        resp = self._response
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass
        self.wait(1000)

    def run(self):
        import requests
        try:
            self.connection_status.emit(True, "Connecting…")
            with requests.get(self.url, stream=True, timeout=8) as response:
                self._response = response
                if response.status_code != 200:
                    self.connection_status.emit(False, f"HTTP Error {response.status_code}")
                    return
                self.connection_status.emit(True, "Connected")

                # Skip 44-byte RIFF/WAVE header if present
                header_skipped = False
                pending = b""
                for chunk in response.iter_content(chunk_size=1024):
                    if not self._running:
                        break
                    if not chunk:
                        continue
                    pending += chunk
                    if not header_skipped:
                        if len(pending) < 44:
                            continue
                        if pending.startswith(b"RIFF"):
                            pending = pending[44:]
                        header_skipped = True

                    # Emit even-length 16-bit PCM frames
                    even_len = len(pending) & ~1
                    if even_len >= 256:
                        self.pcm_received.emit(pending[:even_len])
                        pending = pending[even_len:]
        except Exception as e:
            if self._running:
                self.connection_status.emit(False, str(e))
        finally:
            self._response = None


class _WaveformCanvas(QWidget):
    """
    Lightweight pure-Qt oscilloscope canvas rendering real-time PCM waveforms
    and a smoothed RMS level meter for INMP441 microphone monitoring.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(280, 110)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._samples = deque([0.0] * 512, maxlen=512)
        self._rms = 0.0
        self._has_signal = False
        self._bg_color = QColor("#12161c")
        self._grid_color = QColor("#26303d")
        self._wave_color = QColor("#26c6da")
        self._text_color = QColor("#8899aa")

    def set_theme(self, theme):
        if theme == "night":
            self._bg_color = QColor("#12161c")
            self._grid_color = QColor("#26303d")
            self._wave_color = QColor("#26c6da")
            self._text_color = QColor("#8899aa")
        else:
            self._bg_color = QColor("#161b22")
            self._grid_color = QColor("#2b3440")
            self._wave_color = QColor("#00e5ff")
            self._text_color = QColor("#9aa8b8")
        self.update()

    def push_samples(self, normalized_samples, rms):
        self._has_signal = True
        self._samples.extend(normalized_samples)
        self._rms = self._rms * 0.6 + rms * 0.4
        self.update()

    def reset(self):
        self._has_signal = False
        self._samples = deque([0.0] * 512, maxlen=512)
        self._rms = 0.0
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        h = self.height()

        # Rounded dark oscilloscope background
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._bg_color)
        painter.drawRoundedRect(0, 0, w, h, 4, 4)

        meter_h = 8
        wave_h = max(20, h - meter_h - 8)
        mid_y = wave_h / 2.0

        # Subtle grid lines
        painter.setPen(QPen(self._grid_color, 1))
        painter.drawLine(4, int(mid_y), w - 4, int(mid_y))
        painter.drawLine(4, int(wave_h * 0.25), w - 4, int(wave_h * 0.25))
        painter.drawLine(4, int(wave_h * 0.75), w - 4, int(wave_h * 0.75))

        if not self._has_signal:
            painter.setPen(self._text_color)
            painter.drawText(
                self.rect(),
                Qt.AlignCenter,
                _("Waiting for audio stream…"),
            )
            painter.end()
            return

        # Draw waveform polyline
        samples = list(self._samples)
        n = len(samples)
        if n >= 2:
            painter.setPen(QPen(self._wave_color, 1.5))
            usable_w = max(1, w - 8)
            amp = (wave_h * 0.44)
            step = max(1, n // usable_w)
            prev_x = 4
            prev_y = int(mid_y - max(-1.0, min(1.0, samples[0])) * amp)
            for idx in range(step, n, step):
                x = 4 + int((idx / float(n - 1)) * usable_w)
                val = max(-1.0, min(1.0, samples[idx]))
                y = int(mid_y - val * amp)
                painter.drawLine(prev_x, prev_y, x, y)
                prev_x, prev_y = x, y

        # Bottom RMS volume meter bar
        bar_y = h - meter_h - 3
        bar_w = max(1, w - 8)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#222b36"))
        painter.drawRoundedRect(4, bar_y, bar_w, meter_h, 3, 3)

        level = min(1.0, self._rms * 2.5)
        fill_w = int(bar_w * level)
        if fill_w > 0:
            if level > 0.8:
                bar_col = QColor("#ef5350")
            elif level > 0.45:
                bar_col = QColor("#ffca28")
            else:
                bar_col = QColor("#26a69a")
            painter.setBrush(bar_col)
            painter.drawRoundedRect(4, bar_y, fill_w, meter_h, 3, 3)

        painter.end()


class AudioPane(QWidget):
    """
    Live INMP441 Audio Waveform Monitor Docking Pane (pure read-only visualizer).
    Displays real-time PCM oscilloscope waveform and dB volume meter from an
    ESP32 Wi-Fi WAV stream (:8081) while student Python 3 code runs its own AI brain.
    """

    def __init__(self, parent=None, theme="day"):
        super().__init__(parent)
        self.setObjectName("audiopane")
        self.wifi_worker = None
        self.wifi_url = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        # Header status bar
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        self.lbl_status = QLabel(_("● Audio: Idle"))
        self.lbl_status.setStyleSheet("font-weight: bold; color: #1565c0; font-size: 11px;")
        self.lbl_level = QLabel("16 kHz | -- dB")
        self.lbl_level.setStyleSheet("color: #777; font-size: 11px; font-weight: bold;")

        header.addWidget(self.lbl_status)
        header.addStretch()
        header.addWidget(self.lbl_level)
        layout.addLayout(header)

        # Wi-Fi connection bar
        wifi_bar = QHBoxLayout()
        wifi_bar.setContentsMargins(0, 0, 0, 0)
        wifi_bar.setSpacing(4)

        lbl_wifi = QLabel(_("Audio:"))
        lbl_wifi.setStyleSheet("font-size: 11px; font-weight: bold; color: #555;")
        self.txt_wifi_url = QLineEdit()
        self.txt_wifi_url.setPlaceholderText("http://192.168.x.x:8081/")
        self.txt_wifi_url.setStyleSheet("font-size: 11px; padding: 2px 4px; border: 1px solid #ccc; border-radius: 3px;")
        self.txt_wifi_url.returnPressed.connect(self._toggle_wifi_connection)

        self.btn_wifi_connect = QPushButton(_("Connect"))
        self.btn_wifi_connect.setStyleSheet("font-size: 11px; padding: 2px 8px; font-weight: bold;")
        self.btn_wifi_connect.clicked.connect(self._toggle_wifi_connection)

        wifi_bar.addWidget(lbl_wifi)
        wifi_bar.addWidget(self.txt_wifi_url)
        wifi_bar.addWidget(self.btn_wifi_connect)
        layout.addLayout(wifi_bar)

        # Wrapped Wi-Fi error label
        self.lbl_wifi_error = QLabel("")
        self.lbl_wifi_error.setWordWrap(True)
        self.lbl_wifi_error.setStyleSheet(
            "color: #ef5350; font-size: 11px; padding: 3px 6px; "
            "background: rgba(239, 83, 80, 0.12); border: 1px solid rgba(239, 83, 80, 0.3); border-radius: 3px;"
        )
        self.lbl_wifi_error.setVisible(False)
        layout.addWidget(self.lbl_wifi_error)

        # Oscilloscope waveform canvas
        self.waveform = _WaveformCanvas(self)
        layout.addWidget(self.waveform)

        self.set_theme(theme)

    def _toggle_wifi_connection(self):
        if self.wifi_worker and self.wifi_worker.isRunning():
            self.disconnect_wifi()
        else:
            url = self.txt_wifi_url.text().strip()
            if url:
                self.connect_wifi(url)

    def connect_wifi(self, url):
        """Connects to an ESP32 INMP441 WAV HTTP stream over Wi-Fi."""
        self.disconnect_wifi()
        self.wifi_url = url
        self.txt_wifi_url.setText(url)
        self.lbl_status.setText(_("● CONNECTING (Wi-Fi)…"))
        self.lbl_status.setStyleSheet("font-weight: bold; color: #1565c0; font-size: 11px;")
        self.lbl_status.setToolTip("")
        self.lbl_wifi_error.setVisible(False)
        self.btn_wifi_connect.setText(_("Disconnect"))

        self.wifi_worker = WifiAudioWorker(url)
        self.wifi_worker.pcm_received.connect(self.feed_pcm)
        self.wifi_worker.connection_status.connect(self._on_wifi_status)
        self.wifi_worker.start()

    def disconnect_wifi(self):
        """Disconnects the Wi-Fi audio streaming thread."""
        if self.wifi_worker:
            self.wifi_worker.stop()
            self.wifi_worker = None
        self.wifi_url = None
        self.btn_wifi_connect.setText(_("Connect"))
        self.lbl_status.setText(_("● Audio: Idle"))
        self.lbl_status.setStyleSheet("font-weight: bold; color: #1565c0; font-size: 11px;")
        self.lbl_status.setToolTip("")
        self.lbl_wifi_error.setVisible(False)
        self.lbl_level.setText("16 kHz | -- dB")
        self.waveform.reset()

    def _on_wifi_status(self, connected, message):
        if connected:
            if message == "Connected":
                self.lbl_status.setText(_("● LIVE (Wi-Fi) | Audio Monitor"))
                self.lbl_status.setStyleSheet("font-weight: bold; color: #1b5e20; font-size: 11px;")
            else:
                self.lbl_status.setText(_("● CONNECTING (Wi-Fi)…"))
                self.lbl_status.setStyleSheet("font-weight: bold; color: #1565c0; font-size: 11px;")
            self.lbl_status.setToolTip("")
            self.lbl_wifi_error.setVisible(False)
        else:
            self.lbl_status.setText(_("● Audio: Disconnected"))
            self.lbl_status.setStyleSheet("font-weight: bold; color: #c62828; font-size: 11px;")
            self.lbl_status.setToolTip(str(message))
            self.btn_wifi_connect.setText(_("Connect"))

            msg_str = str(message)
            msg_lower = msg_str.lower()
            if "timeout" in msg_lower or "timed out" in msg_lower:
                human_err = "⚠️ " + _("Audio connection timed out: Check if audio.start_wifi_stream() is running on the board and IP/port (8081) is correct.")
            elif "refused" in msg_lower:
                human_err = "⚠️ " + _("Audio connection refused: The audio streaming server has not started on the board yet.")
            else:
                prefix = _("Wi-Fi connection error")
                err_detail = msg_str[:120] + "…" if len(msg_str) > 120 else msg_str
                human_err = f"⚠️ {prefix}: {err_detail}"

            self.lbl_wifi_error.setText(human_err)
            self.lbl_wifi_error.setVisible(True)

    def feed_pcm(self, pcm_bytes):
        """Decode 16-bit signed LE PCM bytes and update waveform & dB meter."""
        import math
        import struct

        n_samples = len(pcm_bytes) // 2
        if n_samples == 0:
            return
        samples = struct.unpack(f"<{n_samples}h", pcm_bytes[: n_samples * 2])
        # Downsample slightly for crisp oscilloscope rendering
        step = max(1, n_samples // 128)
        norm = [samples[i] / 32768.0 for i in range(0, n_samples, step)]
        sq_sum = sum(v * v for v in norm)
        rms = math.sqrt(sq_sum / len(norm)) if norm else 0.0
        db = 20.0 * math.log10(max(rms, 1e-5))
        self.lbl_level.setText(f"16 kHz | {db:5.1f} dB")
        self.waveform.push_samples(norm, rms)

    def closeEvent(self, event):
        self.disconnect_wifi()
        super().closeEvent(event)

    def set_theme(self, theme):
        if theme == "night":
            self.setStyleSheet("background-color: #2b2b2b; color: #ffffff;")
        else:
            self.setStyleSheet("background-color: #f7f7f7; color: #222222;")
        self.waveform.set_theme(theme)


class MuFileList(QListWidget):
    """
    Contains shared methods for the two types of file listing used in Mu.
    """

    disable = pyqtSignal()
    enable = pyqtSignal()
    list_files = pyqtSignal(str)
    list_sub_files = pyqtSignal(list, str)
    set_message = pyqtSignal(str)
    pbar_update = pyqtSignal(int)
    transfers_added = pyqtSignal(int)
    cur_home_dir = ''

    def set_cur_home_dir(self, path):
        self.cur_home_dir = path

    def show_confirm_overwrite_dialog(self):
        """
        Display a dialog to check if an existing file should be overwritten.

        Returns a boolean indication of the user's decision.
        """
        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Information)
        msg.setText(_("File already exists; overwrite it?"))
        msg.setWindowTitle(_("File already exists"))
        msg.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        return msg.exec() == QMessageBox.Ok

    def clean_name(self, item):
        """
        Returns the filename without the directory indicator (trailing slash).
        """
        name = item.text()
        if name != '..' and name.endswith('/'):
            return name[:-1]
        return name

    def join_device_path(self, *parts):
        """
        Join path parts using forward slash (for device-side paths).
        """
        if not parts:
            return ""
        # Convert all to string and replace backslashes
        clean_parts = [str(p).replace("\\", "/") for p in parts if p]
        # Join with / but handle leading / correctly
        res = "/".join(p.strip("/") for p in clean_parts)
        if clean_parts[0].startswith("/"):
            return "/" + res
        return res


class MicroPythonDeviceFileList(MuFileList):
    """
    Represents a list of files on a MicroPython device.
    """

    put = pyqtSignal(str, str)
    delete = pyqtSignal(str)
    rename = pyqtSignal(str, str)   # (old_path, new_path)
    mkdir = pyqtSignal(str)         # (dir_path)
    is_dir = pyqtSignal(str)
    open_file = pyqtSignal(str)
    copy_to_local = pyqtSignal(list)

    def __init__(self, home):
        super().__init__()
        self.home = home
        self.cur_home_dir = home
        self._dir_names = frozenset()  # names of dirs in the current listing
        self.setDragDropMode(QListWidget.DragDropMode.DragDrop)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

    def copy_from_local(self, selected_items, local_base_dir, target_dir=None):
        """
        Copy selected local items (files or directories) to the device.
        """
        valid_items = [
            item for item in selected_items if self.clean_name(item) != '..'
        ]
        if not valid_items:
            return

        device_base_dir = target_dir if target_dir is not None else self.cur_home_dir

        if device_base_dir == self.cur_home_dir:
            any_exists = False
            for current_item in valid_items:
                if self.findItems(current_item.text(), Qt.MatchExactly):
                    any_exists = True
                    break

            if any_exists and not self.show_confirm_overwrite_dialog():
                return

        ops = []

        def gather_files(item_text, local_base, device_base):
            # Strip directory indicator if present
            clean_item = item_text[:-1] if item_text.endswith('/') else item_text
            local_path = os.path.join(local_base, clean_item)
            device_path = self.join_device_path(device_base, clean_item)
            if os.path.isdir(local_path):
                ops.append(('mkdir', device_path))
                try:
                    for child in os.listdir(local_path):
                        gather_files(child, local_path, device_path)
                except Exception as e:
                    logger.error(e)
            else:
                ops.append(('put', local_path, device_path))

        for current_item in valid_items:
            gather_files(current_item.text(), local_base_dir, device_base_dir)

        if not ops:
            return

        self.disable.emit()
        self.transfers_added.emit(len(ops))
        for op in ops:
            if op[0] == 'mkdir':
                self.mkdir.emit(op[1])
            elif op[0] == 'put':
                msg = _("Copying '{}' to device.").format(op[1])
                logger.info(msg)
                self.set_message.emit(msg)
                self.put.emit(op[1], op[2])

    def dropEvent(self, event):
        source = event.source()
        if isinstance(source, LocalFileList):
            selected_items = source.selectedItems()
            if not selected_items:
                return

            target_item = self.itemAt(event.position().toPoint())
            target_name = self.clean_name(target_item) if target_item else None
            if target_item and target_name != '..' and target_name in self._dir_names:
                device_base_dir = self.join_device_path(self.cur_home_dir, target_name)
            else:
                device_base_dir = self.cur_home_dir

            self.copy_from_local(selected_items, source.cur_home_dir, device_base_dir)

        elif source is self:
            # Device intra-list drag: move file into a directory or parent (..)
            dragged_item = self.currentItem()
            if dragged_item is None or dragged_item.text() == '..':
                return
            target_item = self.itemAt(event.position().toPoint())
            if target_item is None or target_item is dragged_item:
                return  # Drop onto empty space or itself - ignore

            filename = dragged_item.text()
            old_path = os.path.join(self.cur_home_dir, filename)

            if target_item.text() == '..':
                # Resolve parent without '..' in the path
                normalized = os.path.normpath(self.cur_home_dir.rstrip('/'))
                parent = os.path.dirname(normalized)
                target_dir = './' if (not parent or parent == '.') else parent + '/'
                target_label = '..'
            elif target_item.text() in self._dir_names:
                target_dir = os.path.join(self.cur_home_dir, target_item.text()) + '/'
                target_label = target_item.text()
            else:
                return  # Not a directory - ignore

            new_path = os.path.join(target_dir, filename)
            self.disable.emit()
            msg = _("'{}' moved into '{}'.").format(filename, target_label)
            self.set_message.emit(msg)
            self.rename.emit(old_path, new_path)

    def on_put(self, microbit_file):
        """
        Fired when the put event is completed for the given filename.
        """
        msg = _("'{}' successfully copied to device.").format(microbit_file)
        self.set_message.emit(msg)
        self.pbar_update.emit(-1)  # To remove the pbar UI
        if hasattr(self.parent(), 'finish_transfer'):
            self.parent().finish_transfer()
        else:
            self.list_files.emit(self.cur_home_dir)
            self.enable.emit()

    def on_put_update(self, amount):
        self.pbar_update.emit(amount)

    def contextMenuEvent(self, event):
        menu = QMenu(self)

        copy_to_local_action = None
        delete_action = None
        rename_action = None

        selected_items = self.selectedItems()
        valid_items = [item for item in selected_items if self.clean_name(item) != '..']
        file_items = [
            item for item in valid_items if self.clean_name(item) not in self._dir_names
        ]

        if valid_items:
            if file_items:
                copy_to_local_action = menu.addAction(_("Copy to computer"))
            delete_action = menu.addAction(_("Delete (cannot be undone)"))
            rename_action = menu.addAction(_("Rename")) if len(valid_items) == 1 else None
            menu.addSeparator()

        mkdir_action = menu.addAction(_("New directory"))

        action = menu.exec(self.mapToGlobal(event.pos()))

        if action is None:
            return

        if action == copy_to_local_action and file_items:
            self.copy_to_local.emit(file_items)

        elif action == delete_action and valid_items:
            valid_names = [self.clean_name(item) for item in valid_items]
            self.disable.emit()
            self.transfers_added.emit(len(valid_names))
            for clean_filename in valid_names:
                microbit_filename = self.join_device_path(self.cur_home_dir, clean_filename)
                logger.info("Deleting {}".format(microbit_filename))
                msg = _("Deleting '{}' from device.").format(clean_filename)
                logger.info(msg)
                self.set_message.emit(msg)
                self.delete.emit(microbit_filename)

        elif action == rename_action and valid_items:
            old_name = self.clean_name(valid_items[0])
            old_path = self.join_device_path(self.cur_home_dir, old_name)
            new_name, ok = QInputDialog.getText(
                self,
                _("Rename"),
                _("New name for '{}':").format(old_name),
                text=old_name,
            )
            if ok and new_name and new_name != old_name:
                new_path = self.join_device_path(self.cur_home_dir, new_name)
                self.disable.emit()
                self.transfers_added.emit(1)
                msg = _("Renaming '{}' to '{}'.").format(old_name, new_name)
                logger.info(msg)
                self.set_message.emit(msg)
                self.rename.emit(old_path, new_path)

        elif action == mkdir_action:
            dir_name, ok = QInputDialog.getText(
                self,
                _("New directory"),
                _("Directory name:"),
            )
            if ok and dir_name:
                dir_path = os.path.join(self.cur_home_dir, dir_name)
                self.disable.emit()
                msg = _("Creating directory '{}'.").format(dir_name)
                self.set_message.emit(msg)
                self.mkdir.emit(dir_path)

    def on_delete(self, microbit_file):
        """
        Fired when the delete event is completed for the given filename.
        """
        msg = _("'{}' successfully deleted.").format(microbit_file)
        self.set_message.emit(msg)
        if hasattr(self.parent(), 'finish_transfer'):
            self.parent().finish_transfer()
        else:
            self.enable.emit()
            self.list_files.emit(self.cur_home_dir)

    def on_rename(self, old_path):
        """
        Fired when the rename event is completed.
        """
        old_name = os.path.basename(old_path)
        msg = _("'{}' successfully renamed.").format(old_name)
        self.set_message.emit(msg)
        if hasattr(self.parent(), 'finish_transfer'):
            self.parent().finish_transfer()
        else:
            self.enable.emit()
            self.list_files.emit(self.cur_home_dir)

    def on_mkdir(self, dir_path):
        """
        Fired when the mkdir event is completed.
        """
        dir_name = os.path.basename(dir_path)
        msg = _("Directory '{}' created.").format(dir_name)
        self.set_message.emit(msg)
        if hasattr(self.parent(), 'finish_transfer'):
            self.parent().finish_transfer()
        else:
            self.enable.emit()
            self.list_files.emit(self.cur_home_dir)

    def on_item_double_clicked(self, item):
        name = self.clean_name(item)
        if name == '..':
            # Navigate up without any serial round-trip
            parent = os.path.normpath(self.cur_home_dir)
            parent = os.path.dirname(parent)
            if not parent or parent == '.':
                parent = './'
            elif not parent.endswith('/'):
                parent = parent + '/'
            self.set_cur_home_dir(parent)
            self.disable.emit()
            self.list_files.emit(self.cur_home_dir)
        elif name in self._dir_names:
            # Navigate into known directory immediately
            new_dir = self.cur_home_dir.rstrip('/') + '/' + name + '/'
            self.set_cur_home_dir(new_dir)
            self.disable.emit()
            self.list_files.emit(self.cur_home_dir)
        else:
            # Unknown type – use serial is_dir check (file → open, dir → navigate)
            path = self.join_device_path(self.cur_home_dir, name)
            # Strip './' prefix: MicroPython may not support it in os.stat()
            if path.startswith('./'):
                path = path[2:] or '/'
            logger.debug("Device double-click: is_dir check for '{}'".format(path))
            self.disable.emit()
            self.is_dir.emit(path)

    def on_is_dir(self, path):
        # Normalise path so e.g. '/lib/..' resolves to '/'
        normalized = os.path.normpath(path)
        if not normalized or normalized == '.':
            normalized = './'
        elif not normalized.endswith('/'):
            normalized = normalized + '/'
        self.set_cur_home_dir(normalized)
        self.list_files.emit(self.cur_home_dir)  # Go to sub directory

class LocalFileList(MuFileList):
    """
    Represents a list of files in the Mu directory on the local machine.
    """

    get = pyqtSignal(str, str)
    put = pyqtSignal(str, str)
    open_file = pyqtSignal(str)
    local_delete = pyqtSignal(str)
    copy_to_device = pyqtSignal(list)

    def __init__(self, home):
        super().__init__()
        self.home = home
        self.cur_home_dir = home
        self.setDragDropMode(QListWidget.DragDropMode.DragDrop)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

    def copy_from_device(self, selected_items, device_base_dir):
        """
        Copy selected device items (files) to the local directory.
        """
        valid_items = [
            item for item in selected_items if self.clean_name(item) != '..'
        ]
        if not valid_items:
            return

        any_exists = False
        for current_item in valid_items:
            if self.findItems(current_item.text(), Qt.MatchExactly):
                any_exists = True
                break

        if any_exists and not self.show_confirm_overwrite_dialog():
            return

        ops = []

        def gather_files(item_text, device_base, local_base):
            # For now, device-to-local only supports single files or multiple files.
            # Recursive GET is not natively supported yet unless we do is_dir checks over serial.
            # Since is_dir over serial is slow, we assume selected items are files or we skip folders.
            clean_item = item_text[:-1] if item_text.endswith('/') else item_text
            local_path = os.path.join(local_base, clean_item)
            device_path = self.join_device_path(device_base, clean_item)
            ops.append(('get', device_path, local_path))

        for current_item in valid_items:
            gather_files(self.clean_name(current_item), device_base_dir, self.cur_home_dir)

        if not ops:
            return

        self.disable.emit()
        self.transfers_added.emit(len(ops))
        for op in ops:
            if op[0] == 'get':
                msg = _("Getting '{}' from device. Copying to '{}'.").format(op[1], op[2])
                logger.info(msg)
                self.set_message.emit(msg)
                self.get.emit(op[1], op[2])

    def dropEvent(self, event):
        source = event.source()
        if isinstance(source, MicroPythonDeviceFileList):
            # Device → PC copy
            self.copy_from_device(source.selectedItems(), source.cur_home_dir)

        elif source is self:
            # PC intra-list drag: move file into a directory item or parent (..)
            dragged_item = self.currentItem()
            if dragged_item is None or dragged_item.text() == '..':
                return
            target_item = self.itemAt(event.position().toPoint())
            if target_item is None or target_item is dragged_item:
                return  # Drop onto empty space or itself – ignore

            if target_item.text() == '..':
                # Drop onto '..' → move to parent directory
                target_path = os.path.normpath(
                    os.path.join(self.cur_home_dir, '..')
                )
                target_label = '..'
            else:
                target_path = os.path.join(self.cur_home_dir, target_item.text())
                if not os.path.isdir(target_path):
                    return  # Target is not a directory – ignore
                target_label = target_item.text()

            src_path = os.path.join(self.cur_home_dir, dragged_item.text())
            dst_path = os.path.join(target_path, dragged_item.text())
            try:
                shutil.move(src_path, dst_path)
                msg = _("'{}' moved into '{}'.").format(
                    dragged_item.text(), target_label
                )
                self.set_message.emit(msg)
                self.list_sub_files.emit([], self.cur_home_dir)
            except OSError as ex:
                logger.error(ex)
                self.set_message.emit(
                    _("There was a problem moving '{}'. "
                      "Please check Mu's logs for more information."
                      ).format(dragged_item.text())
                )

    def on_get(self, microbit_file):
        """
        Fired when the get event is completed for the given filename.
        """
        msg = _(
            "Successfully copied '{}' " "from the device to your computer."
        ).format(microbit_file)
        self.set_message.emit(msg)
        self.list_sub_files.emit([], self.cur_home_dir)
        self.pbar_update.emit(-1)  # To remove the pbar UI
        if hasattr(self.parent(), 'finish_transfer'):
            self.parent().finish_transfer(refresh_device=False)
        else:
            self.enable.emit()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu_current_item = self.currentItem()

        open_internal_action = None
        write_to_main_action = None
        open_action = None
        copy_to_device_action = None
        delete_action = None
        rename_action = None

        selected_items = self.selectedItems()
        valid_items = [item for item in selected_items if self.clean_name(item) != '..']

        if valid_items:
            local_filename = self.clean_name(valid_items[0])
            ext = os.path.splitext(local_filename)[1].lower()
            if len(valid_items) == 1:
                if ext == ".py" or ext == ".hex":
                    open_internal_action = menu.addAction(_("Open in Mu"))
                if ext == ".py":
                    write_to_main_action = menu.addAction(_("Write to main.py on device"))
                open_action = menu.addAction(_("Open"))

            copy_to_device_action = menu.addAction(_("Copy to device"))
            delete_action = menu.addAction(_("Delete (cannot be undone)"))
            rename_action = menu.addAction(_("Rename")) if len(valid_items) == 1 else None
            menu.addSeparator()

        mkdir_action = menu.addAction(_("New directory"))

        action = menu.exec(self.mapToGlobal(event.pos()))
        if action is None:
            return

        if valid_items:
            if action == open_action:
                local_filename = self.clean_name(valid_items[0])
                path = os.path.abspath(os.path.join(self.cur_home_dir, local_filename))
                logger.info("Opening {}".format(path))
                msg = _("Opening '{}'").format(local_filename)
                logger.info(msg)
                self.set_message.emit(msg)
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))

            elif action == delete_action:
                valid_names = [self.clean_name(item) for item in valid_items]
                self.disable.emit()
                # For local delete, we can probably do it faster, but let's 
                # keep it consistent with the signal pattern.
                for clean_filename in valid_names:
                    full_path = os.path.join(self.cur_home_dir, clean_filename)
                    logger.info("Deleting {}".format(full_path))
                    msg = _("Deleting '{}' from computer.").format(clean_filename)
                    logger.info(msg)
                    self.set_message.emit(msg)
                    self.local_delete.emit(full_path)

            elif action == rename_action:
                new_name, ok = QInputDialog.getText(
                    self,
                    _("Rename"),
                    _("New name for '{}':" ).format(local_filename),
                    text=local_filename,
                )
                if ok and new_name and new_name != local_filename:
                    old_path = os.path.join(self.cur_home_dir, local_filename)
                    new_path = os.path.join(self.cur_home_dir, new_name)
                    try:
                        os.rename(old_path, new_path)
                        msg = _("'{}' successfully renamed.").format(local_filename)
                        self.set_message.emit(msg)
                        self.list_sub_files.emit([], self.cur_home_dir)
                    except OSError as ex:
                        logger.error(ex)
                        self.set_message.emit(
                            _("There was a problem renaming '{}' on the "
                              "device. Please check Mu's logs for "
                              "more information.").format(local_filename)
                        )

            elif action == open_internal_action:
                logger.info("Open {} internally".format(local_filename))
                path = os.path.join(self.home, local_filename)
                self.open_file.emit(path)

            elif action == write_to_main_action:
                path = os.path.join(self.cur_home_dir, local_filename)
                self.put.emit(path, "main.py")

            elif action == copy_to_device_action:
                self.copy_to_device.emit(valid_items)

        if action == mkdir_action:
            dir_name, ok = QInputDialog.getText(
                self,
                _("New directory"),
                _("Directory name:"),
            )
            if ok and dir_name:
                new_dir = os.path.join(self.cur_home_dir, dir_name)
                try:
                    os.makedirs(new_dir, exist_ok=True)
                    msg = _("Directory '{}' created.").format(dir_name)
                    self.set_message.emit(msg)
                    self.list_sub_files.emit([], self.cur_home_dir)
                except OSError as ex:
                    logger.error(ex)
                    self.set_message.emit(
                        _("There was a problem creating directory '{}' on the "
                          "device. Please check Mu's logs for "
                          "more information.").format(dir_name)
                    )

    def on_delete(self, local_file):
        """
        Fired when the delete event is completed for the given filename.
        """
        msg = _("'{}' successfully deleted from device.").format(local_file)
        self.set_message.emit(msg)
        self.list_sub_files.emit([], self.cur_home_dir)

    def on_item_double_clicked(self, item):
        # Get the path
        local_name = item.text()
        path = os.path.join(self.cur_home_dir, local_name)
        # Check the name is directory or file
        if os.path.isfile(path):
            logger.info("Open {} internally".format(local_name))
            # Send the signal bubbling up the tree
            self.open_file.emit(path)
        elif os.path.isdir(path):
            # Normalise so '..' is resolved immediately (prevents accumulation
            # of e.g. '/mu_code/test/../../' across multiple navigations)
            normalized = os.path.normpath(path) + os.sep
            self.set_cur_home_dir(normalized)
            self.list_sub_files.emit([], self.cur_home_dir)  # Go to sub directory


class FileSystemPane(QFrame):
    """
    Contains two QListWidgets representing the micro:bit and the user's code
    directory. Users transfer files by dragging and dropping. Highlighted files
    can be selected for deletion.
    """

    set_message = pyqtSignal(str)
    set_warning = pyqtSignal(str)
    list_files = pyqtSignal()
    open_file = pyqtSignal(str)
    set_pbar_update = pyqtSignal(int)
    fatal_error = pyqtSignal()

    def __init__(self, home):
        super().__init__()
        if not os.path.isdir(home):
            home = os.path.expanduser("~")
        self.home = home  # the home will be a default mu_code directory
        self.default_home = home
        self.font = Font().load()
        microbit_fs = MicroPythonDeviceFileList('./')
        local_fs = LocalFileList(home)
        self.pending_transfers = 0
        
        local_fs.transfers_added.connect(self.on_transfers_added)
        microbit_fs.transfers_added.connect(self.on_transfers_added)

        @local_fs.open_file.connect
        def on_open_file(file):
            # Bubble the signal up
            self.open_file.emit(file)

        layout = QGridLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setLayout(layout)
        self._wait_cursor_active = False
        microbit_label = QLabel()
        microbit_label.setText(_("Files on your device:"))
        local_label = QLabel()
        local_label.setText(_("Files on your computer:"))
        self.microbit_label = microbit_label
        self.local_label = local_label
        self.microbit_fs = microbit_fs 
        self.local_fs = local_fs
        self.set_font_size()
        
        self.divider = QFrame()
        self.divider.setFrameShape(QFrame.Shape.VLine)
        self.divider.setFrameShadow(QFrame.Shadow.Plain)
        self.divider.setLineWidth(1)
        
        layout.addWidget(microbit_label, 0, 0)
        layout.addWidget(self.divider, 0, 1, 2, 1)
        layout.addWidget(local_label, 0, 2)
        layout.addWidget(microbit_fs, 1, 0)
        layout.addWidget(local_fs, 1, 2)
        
        # Set column stretch so the file lists expand but the divider stays thin
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 0)
        layout.setColumnStretch(2, 1)

        self.microbit_fs.disable.connect(self.disable)
        self.microbit_fs.enable.connect(self.enable)
        self.microbit_fs.set_message.connect(self.show_message)
        self.microbit_fs.pbar_update.connect(self.show_progressbar_update)
        self.microbit_fs.list_sub_files.connect(self.on_ls)
        self.local_fs.disable.connect(self.disable)
        self.local_fs.enable.connect(self.enable)
        self.local_fs.set_message.connect(self.show_message)
        self.local_fs.list_sub_files.connect(self.on_ls)
        self.local_fs.copy_to_device.connect(self.on_copy_to_device)
        self.microbit_fs.copy_to_local.connect(self.on_copy_to_local)

    def on_copy_to_device(self, items):
        self.microbit_fs.copy_from_local(items, self.local_fs.cur_home_dir)

    def on_copy_to_local(self, items):
        self.local_fs.copy_from_device(items, self.microbit_fs.cur_home_dir)

    def on_transfers_added(self, count):
        self.pending_transfers += count

    def finish_transfer(self, refresh_device=True):
        self.pending_transfers -= 1
        if self.pending_transfers <= 0:
            self.pending_transfers = 0
            self.enable()
            if refresh_device:
                self.microbit_fs.list_files.emit(self.microbit_fs.cur_home_dir)

    def disable(self):
        """
        Stops interaction with the list widgets.
        """
        try:
            self.microbit_fs.setDisabled(True)
            self.local_fs.setDisabled(True)
            self.microbit_fs.setAcceptDrops(False)
            self.local_fs.setAcceptDrops(False)
        except RuntimeError:
            pass
        if not self._wait_cursor_active:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            self._wait_cursor_active = True

    def enable(self):
        """
        Allows interaction with the list widgets.
        """
        if self.pending_transfers > 0:
            return
        try:
            self.microbit_fs.setDisabled(False)
            self.local_fs.setDisabled(False)
            self.microbit_fs.setAcceptDrops(True)
            self.local_fs.setAcceptDrops(True)
        except RuntimeError:
            pass
        if self._wait_cursor_active:
            QApplication.restoreOverrideCursor()
            self._wait_cursor_active = False

    def show_message(self, message):
        """
        Emits the set_message signal.
        """
        self.set_message.emit(message)

    def show_warning(self, message):
        """
        Emits the set_warning signal.
        """
        self.set_warning.emit(message)

    def show_progressbar_update(self, amount):
        """
        Emits the set_pbar_update signal.
        """
        self.set_pbar_update.emit(amount)

    def on_ls(self, microbit_files, dir_names=None, cwd=None, m_cwd=None):
        """
        Displays a list of the files on the micro:bit and the local computer.

        dir_names is a frozenset of names (within m_cwd) that are directories.

        NOTE: list_sub_files emits pyqtSignal(list, str) with only 2 args, so
        the path string arrives in the dir_names slot positionally.  Detect
        that case and redirect it to cwd so local directory navigation works.
        """
        if isinstance(dir_names, str):
            # Called from list_sub_files (local navigation) – str is the path
            cwd = dir_names
            dir_names = None
        if not cwd:
            cwd = self.home
        try:
            if m_cwd is not None:  # Device listing: update even for empty directories
                self.microbit_fs.clear()
                self.microbit_fs._dir_names = dir_names if dir_names is not None else frozenset()
                if os.path.normpath(m_cwd) != '.':
                    _item = QListWidgetItem('..')
                    _item.setForeground(QColor('#7EB8F7'))
                    _f = _item.font(); _f.setBold(True); _item.setFont(_f)
                    self.microbit_fs.addItem(_item)
                for f in microbit_files:
                    display_name = f + '/' if dir_names and f in dir_names else f
                    _item = QListWidgetItem(display_name)
                    if dir_names and f in dir_names:
                        _item.setForeground(QColor('#4A90D9'))
                        _f = _item.font(); _f.setBold(True); _item.setFont(_f)
                    self.microbit_fs.addItem(_item)
            self.local_fs.clear()
            if not os.path.isdir(cwd):
                # The directory has disappeared (e.g. device cache dir removed after
                # disconnect).  Fall back to a valid directory so the UI remains
                # usable instead of crashing with FileNotFoundError.
                fallback = (
                    self.home if os.path.isdir(self.home) else self.default_home
                )
                if not os.path.isdir(fallback):
                    fallback = os.path.expanduser("~")
                logger.warning(
                    "on_ls: directory '{}' not found, falling back to '{}'.".format(
                        cwd, fallback
                    )
                )
                cwd = fallback
            self.home = cwd
            self.local_fs.set_cur_home_dir(cwd)
            local_files = [f for f in os.listdir(cwd)]
            # We're not in a root directory
            if os.path.normpath(cwd) != '/':
                local_files.insert(0, '..')  # Add an item to go to upper directory
            local_files.sort()
            for f in local_files:
                is_dir = os.path.isdir(os.path.join(cwd, f))
                display_name = f + '/' if is_dir and f != '..' else f
                _item = QListWidgetItem(display_name)
                if is_dir:
                    _item.setForeground(QColor('#4A90D9'))
                    _f = _item.font(); _f.setBold(True); _item.setFont(_f)
                self.local_fs.addItem(_item)
        except OSError as ex:
            logger.error("on_ls: error listing local directory '%s': %s", cwd, ex)
        finally:
            self.enable()

    def on_ls_fail(self):
        """
        Fired when listing files fails.
        """
        self.disable()
        # Restore the cursor immediately since this is a fatal error and 
        # the pane will be closed, so enable() won't be called.
        if self._wait_cursor_active:
            QApplication.restoreOverrideCursor()
            self._wait_cursor_active = False
            
        self.show_warning(
            _(
                "There was a problem getting the list of files on "
                "the device. Please check Mu's logs for "
                "technical information. Alternatively, try "
                "unplugging/plugging-in your device and/or "
                "restarting Mu."
            )
        )
        logger.info("Listing files failed. Emitting fatal_error signal.")
        self.fatal_error.emit()

    def on_is_dir_fail(self):
        """
        Fired when the is_dir event fails.
        """
        self.show_warning(
            _("The file open in device file system, Currently not supported.")
        )
        self.enable()

    def on_put_fail(self, filename):
        """
        Fired when the referenced file cannot be copied onto the device.
        """
        self.finish_transfer()
        self.show_warning(
            _(
                "There was a problem copying the file '{}' onto "
                "the device. Please check Mu's logs for "
                "more information."
            ).format(filename)
        )
        self.enable()

    def on_delete_fail(self, filename):
        """
        Fired when a deletion on the device for the given file failed.
        """
        self.finish_transfer()
        self.show_warning(
            _(
                "There was a problem deleting '{}' from the "
                "device. Please check Mu's logs for "
                "more information."
            ).format(filename)
        )
        self.enable()

    def on_get_fail(self, filename):
        """
        Fired when getting the referenced file on the device failed.
        """
        self.finish_transfer()
        self.show_warning(
            _(
                "There was a problem getting '{}' from the "
                "device. Please check Mu's logs for "
                "more information."
            ).format(filename)
        )
        self.enable()

    def on_rename_fail(self, old_path):
        """
        Fired when renaming a file on the device failed.
        """
        self.finish_transfer()
        self.show_warning(
            _(
                "There was a problem renaming '{}' on the "
                "device. Please check Mu's logs for "
                "more information."
            ).format(os.path.basename(old_path))
        )
        self.enable()

    def on_mkdir_fail(self, dir_path):
        """
        Fired when creating a directory on the device failed.
        """
        self.finish_transfer()
        self.show_warning(
            _(
                "There was a problem creating directory '{}' on the "
                "device. Please check Mu's logs for "
                "more information."
            ).format(os.path.basename(dir_path))
        )
        self.enable()

    def set_theme(self, theme):
        if theme in ("night", "contrast"):
            self.divider.setStyleSheet("color: #6b6b6b;")
            label_style = (
                "background-color: #474747; color: white; padding: 6px; "
                "font-weight: bold; border: 1px solid #6b6b6b;"
            )
        else:
            self.divider.setStyleSheet("color: #b4b4b4;")
            label_style = (
                "background-color: #dcdcdc; color: black; padding: 6px; "
                "font-weight: bold; border: 1px solid #b4b4b4;"
            )
        self.microbit_label.setStyleSheet(label_style)
        self.local_label.setStyleSheet(label_style)

    def set_font_size(self, new_size=DEFAULT_FONT_SIZE):
        """
        Sets the font size for all the textual elements in this pane.
        """
        self.font.setPointSize(new_size)
        self.microbit_label.setFont(self.font)
        self.local_label.setFont(self.font)
        self.microbit_fs.setFont(self.font)
        self.local_fs.setFont(self.font)

    def set_zoom(self, size):
        """
        Set the current zoom level given the "t-shirt" size.
        """
        self.set_font_size(PANE_ZOOM_SIZES[size])


class PythonProcessPane(QTextEdit):
    """
    Handles / displays a Python process's stdin/out with working command
    history and simple buffer editing.
    """

    on_append_text = pyqtSignal(bytes)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(Font().load())
        self.font_size = DEFAULT_FONT_SIZE
        self.setAcceptRichText(False)
        self.setReadOnly(False)
        self.setUndoRedoEnabled(False)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.context_menu)
        self.running = False  # Flag to show the child process is running.
        self.setObjectName("PythonRunner")
        self.process = None  # Will eventually reference the running process.
        self.input_history = []  # history of inputs entered in this session.
        self.start_of_current_line = 0  # start position of the input line.
        self.history_position = 0  # current position when navigation history.
        self.stdout_buffer = b""  # contains non-decoded bytes from stdout.
        self.reading_stdout = False  # flag showing if already reading stdout.
        self.is_interactive = False  # flag if the process is interactive mode.

    def start_process(
        self,
        interpreter,
        script_name,
        working_directory,
        interactive=True,
        debugger=False,
        command_args=None,
        envars=None,
        python_args=None,
    ):
        """
        Start the child Python process.

        Will use the referenced interpreter to run the Python
        script_name within the context of the working directory.

        If interactive is True (the default) the Python process will run in
        interactive mode (dropping the user into the REPL when the script
        completes).

        If debugger is True (the default is False) then the script will run
        within a debug runner session.

        If there is a list of command_args (the default is None), then these
        will be passed as further arguments into the script to be run.

        If there is a list of environment variables, these will be part of the
        context of the new child process.

        If python_args is given, these are passed as arguments to the Python
        interpreter used to launch the child process.
        """
        self.is_interactive = interactive
        if not envars:  # Envars must be a dict if not passed a value.
            envars = {}
        envars = {
            name: v for (name, v) in envars.items() if name != "PYTHONPATH"
        }
        self.script = ""
        if script_name:
            self.script = os.path.abspath(os.path.normcase(script_name))
        logger.info("Running script: {}".format(self.script))
        logger.info("Using interpreter: {}".format(interpreter))
        if interactive:
            logger.info("Running with interactive mode.")
        if command_args is None:
            command_args = []
        logger.info("Command args: {}".format(command_args))
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        # Force buffers to flush immediately.
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONUNBUFFERED", "1")
        env.insert("PYTHONIOENCODING", "utf-8")
        if sys.platform == "darwin":
            # Ensure the correct encoding is set for the environment. If the
            # following two lines are not set, then Flask will complain about
            # Python 3 being misconfigured to use ASCII encoding.
            # See: https://click.palletsprojects.com/en/7.x/python3/
            encoding = "{}.utf-8".format(language_code)
            env.insert("LC_ALL", encoding)
            env.insert("LANG", encoding)
        # Manage environment variables that may have been set by the user.
        if envars:
            logger.info(
                "Running with environment variables: " "{}".format(envars)
            )
            for name, value in envars.items():
                env.insert(name, value)
        logger.info("Working directory: {}".format(working_directory))
        self.process.setWorkingDirectory(working_directory)
        self.process.readyRead.connect(self.try_read_from_stdout)
        self.process.finished.connect(self.finished)
        logger.info("Python path: {}".format(sys.path))
        if debugger:
            # Start the mu_debug runner for the script.
            parent_dir = os.path.join(os.path.dirname(__file__), "..")
            mu_dir = os.path.abspath(parent_dir)
            logger.info("mu_dir: %s", mu_dir)
            runner = os.path.join(mu_dir, "mu_debug.py")
            args = [runner, self.script] + command_args
            #
            # The runtime virtualenvironment doesn't include Mu
            # itself (by design). But the debugger needs mu in
            # order to run, so we temporarily set the PYTHONPATH
            # to point to Mu's own directory
            #
            env.insert(
                "PYTHONPATH", os.path.abspath(os.path.join(mu_dir, ".."))
            )
            self.process.setProcessEnvironment(env)
            self.process.start(interpreter, args)
        else:
            args = []
            if self.script:
                if interactive:
                    # Start the script in interactive Python mode.
                    args = ["-i", self.script] + command_args
                else:
                    # Just run the command with no additional flags.
                    args = [self.script] + command_args
            if python_args:
                args = python_args + args
            logger.info("Args: {}".format(args))
            self.process.setProcessEnvironment(env)
            self.process.start(interpreter, args)
            self.running = True

    def stop_process(self):
        if self.process:
            self.process.terminate()
            terminated = self.process.waitForFinished(10)
            if not terminated:
                self.process.kill()
                self.process.waitForFinished()
            self.running = False

    def _del_(self):
        self.stop_process()

    def finished(self, code, status):
        """
        Handle when the child process finishes.
        """
        self.running = False
        cursor = self.textCursor()
        cursor.movePosition(cursor.End)
        cursor.insertText("\n\n---------- FINISHED ----------\n")
        msg = "exit code: {} status: {}".format(code, status)
        cursor.insertText(msg)
        cursor.movePosition(QTextCursor.End)
        self.setTextCursor(cursor)
        self.setReadOnly(True)

    def context_menu(self):
        """
        Creates custom context menu with just copy and paste.
        """
        menu = QMenu(self)
        if platform.system() == "Darwin":
            copy_keys = QKeySequence("Ctrl+C")
            paste_keys = QKeySequence("Ctrl+V")
        else:
            copy_keys = QKeySequence("Ctrl+Shift+C")
            paste_keys = QKeySequence("Ctrl+Shift+V")

        copy_action = QAction("Copy", self)
        copy_action.setShortcut(copy_keys)
        copy_action.triggered.connect(self.copy)
        menu.addAction(copy_action)
        paste_action = QAction("Paste", self)
        paste_action.setShortcut(paste_keys)
        paste_action.triggered.connect(self.paste)
        menu.addAction(paste_action)
        menu.exec(QCursor.pos())

    def insertFromMimeData(self, source):
        """
        Insert mime data by sending it to the REPL
        """
        if source and source.text():
            # normalize for Windows line-ends.
            text = "\n".join(source.text().splitlines())
            if text:
                self.parse_paste(text)

    def parse_paste(self, text):
        """
        Recursively takes characters from text to be parsed as input. We do
        this so the event loop has time to respond to output from the process
        to which the characters are sent (for example, when a newline is sent).

        Yes, this is a quick and dirty hack, but ensures the pasted input is
        also evaluated in an interactive manner rather than as a single-shot
        splurge of data. Essentially, it's simulating someone typing in the
        characters of the pasted text *really fast* but in such a way that the
        event loop cycles.
        """
        character = text[0]  # the current character to process.
        remainder = text[1:]  # remaining characters to process in the future.
        if character.isprintable() or character in string.printable:
            if character == "\n" or character == "\r":
                self.parse_input(Qt.Key_Enter, character, None)
            else:
                self.parse_input(None, character, None)
        if remainder:
            # Schedule a recursive call of parse_paste with the remaining text
            # to process. This allows the event loop to cycle and handle any
            # output from the child process as a result of the text pasted so
            # far (especially useful for handling responses from newlines).
            QTimer.singleShot(2, lambda text=remainder: self.parse_paste(text))

    def keyPressEvent(self, data):
        """
        Called when the user types something in the REPL.
        """
        key = data.key()
        text = data.text()
        modifiers = data.modifiers()
        self.parse_input(key, text, modifiers)

    def on_process_halt(self):
        """
        Called when the the user has manually halted a running process. Ensures
        that the remaining data from the halted process's stdout is handled
        properly.

        When the process is halted the user is dropped into the Python prompt
        and this method ensures the UI is updated in a clean, non-blocking
        way.
        """
        data = self.process.readAll().data()
        if data:
            while True:
                try:
                    self.append(data)
                    self.on_append_text.emit(data)
                    self.set_start_of_current_line()
                    break
                except UnicodeDecodeError:
                    # Discard problematic start byte and try again.
                    # (This may be caused by a split in multi-byte characters).
                    data = data[1:]

    def parse_input(self, key, text, modifiers):
        """
        Correctly encodes user input and sends it to the connected process.

        The key is a Qt.Key_Something value, text is the textual representation
        of the input, and modifiers are the control keys (shift, CTRL, META,
        etc) also used.
        """
        msg = b""  # Eventually to be inserted into the pane at the cursor.
        if key == Qt.Key_Enter or key == Qt.Key_Return:
            msg = b"\n"
        elif (
            platform.system() == "Darwin" and modifiers == Qt.MetaModifier
        ) or (
            platform.system() != "Darwin" and modifiers == Qt.ControlModifier
        ):
            # Handle CTRL-C and CTRL-D
            if self.process and self.running:
                pid = self.process.processId()
                # NOTE: Windows related constraints don't allow us to send a
                # CTRL-C, rather, the process will just terminate.
                halt_flag = False
                if key == Qt.Key_C:
                    halt_flag = True
                    os.kill(pid, signal.SIGINT)
                if key == Qt.Key_D:
                    halt_flag = True
                    self.process.kill()
                if halt_flag:
                    # Clean up from kill signal.
                    self.process.readAll()  # Discard queued output.
                    self.stdout_buffer = b""
                    # Schedule update of the UI after the process halts (in
                    # next iteration of the event loop).
                    QTimer.singleShot(1, self.on_process_halt)
                    return
        elif key == Qt.Key_Up:
            self.history_back()
        elif key == Qt.Key_Down:
            self.history_forward()
        elif key == Qt.Key_Right:
            cursor = self.textCursor()
            cursor.movePosition(QTextCursor.Right)
            self.setTextCursor(cursor)
        elif key == Qt.Key_Left:
            cursor = self.textCursor()
            if cursor.position() > self.start_of_current_line:
                cursor.movePosition(QTextCursor.Left)
                self.setTextCursor(cursor)
        elif key == Qt.Key_Home:
            cursor = self.textCursor()
            cursor.movePosition(QTextCursor.End)
            buffer_len = len(self.toPlainText()) - self.start_of_current_line
            for i in range(buffer_len):
                cursor.movePosition(QTextCursor.Left)
            self.setTextCursor(cursor)
        elif key == Qt.Key_End:
            cursor = self.textCursor()
            cursor.movePosition(QTextCursor.End)
            self.setTextCursor(cursor)
        elif (modifiers == Qt.ControlModifier | Qt.ShiftModifier) or (
            platform.system() == "Darwin" and modifiers == Qt.ControlModifier
        ):
            # Command-key on Mac, Ctrl-Shift on Win/Lin
            if key == Qt.Key_C:
                self.copy()
            elif key == Qt.Key_V:
                self.paste()
        elif text.isprintable():
            # If the key is for a printable character then add it to the
            # active buffer and display it.
            msg = bytes(text, "utf8")
        if key == Qt.Key_Backspace:
            self.backspace()
        if key == Qt.Key_Delete:
            self.delete()
        if key == Qt.Key_Enter or key == Qt.Key_Return:
            # First move cursor to the end of the line and insert newline in
            # case return/enter is pressed while the cursor is in the
            # middle of the line
            cursor = self.textCursor()
            cursor.movePosition(QTextCursor.End)
            self.setTextCursor(cursor)
            self.insert(msg)
            # Then write line to std_in and add to history
            content = self.toPlainText()
            line = content[self.start_of_current_line :].encode("utf-8")
            self.write_to_stdin(line)
            if line.strip():
                self.input_history.append(line.replace(b"\n", b""))
            self.history_position = 0
            self.set_start_of_current_line()
        elif not self.isReadOnly() and msg:
            self.insert(msg)

    def set_start_of_current_line(self):
        """
        Set the flag to indicate the start of the current line (used before
        waiting for input).

        This flag is used to discard the preceeding text in the text entry
        field when Mu parses new input from the user (i.e. any text beyond the
        self.start_of_current_line).
        """
        self.start_of_current_line = len(self.toPlainText())

    def history_back(self):
        """
        Replace the current input line with the next item BACK from the
        current history position.
        """
        if self.input_history:
            self.history_position -= 1
            history_pos = len(self.input_history) + self.history_position
            if history_pos < 0:
                self.history_position += 1
                history_pos = 0
            history_item = self.input_history[history_pos]
            self.replace_input_line(history_item)

    def history_forward(self):
        """
        Replace the current input line with the next item FORWARD from the
        current history position.
        """
        if self.input_history:
            self.history_position += 1
            history_pos = len(self.input_history) + self.history_position
            if history_pos >= len(self.input_history):
                # At the most recent command.
                self.history_position = 0
                self.clear_input_line()
                return
            history_item = self.input_history[history_pos]
            self.replace_input_line(history_item)

    def try_read_from_stdout(self):
        """
        Ensure reading from stdout only happens if there is NOT already current
        attempts to read from stdout.
        """
        if not self.reading_stdout:
            self.reading_stdout = True
            self.read_from_stdout()

    def read_from_stdout(self):
        """
        Process incoming data from the process's stdout.
        """
        data = self.process.read(256)
        if data:
            data = self.stdout_buffer + data
            try:
                self.append(data)
                self.on_append_text.emit(data)
                self.set_start_of_current_line()
                self.stdout_buffer = b""
            except UnicodeDecodeError:
                self.stdout_buffer = data
            QTimer.singleShot(2, self.read_from_stdout)
        else:
            self.reading_stdout = False

    def write_to_stdin(self, data):
        """
        Writes data from the Qt application to the child process's stdin.
        """
        if self.process:
            self.process.write(data)

    def append(self, msg):
        """
        Append text to the text area.
        """
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(msg.decode("utf-8"))
        cursor.movePosition(QTextCursor.End)
        self.setTextCursor(cursor)

    def insert(self, msg):
        """
        Insert text to the text area at the current cursor position.
        """
        cursor = self.textCursor()
        if cursor.position() < self.start_of_current_line:
            cursor.movePosition(QTextCursor.End)
        cursor.insertText(msg.decode("utf-8"))
        self.setTextCursor(cursor)

    def backspace(self):
        """
        Removes a character from the current buffer -- to the left of cursor.
        """
        cursor = self.textCursor()
        if cursor.position() > self.start_of_current_line:
            cursor = self.textCursor()
            cursor.deletePreviousChar()
            self.setTextCursor(cursor)

    def delete(self):
        """
        Removes a character from the current buffer -- to the right of cursor.
        """
        cursor = self.textCursor()
        if cursor.position() >= self.start_of_current_line:
            cursor.deleteChar()
            self.setTextCursor(cursor)

    def clear_input_line(self):
        """
        Remove all the characters currently in the input buffer line.
        """
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.End)
        buffer_len = len(self.toPlainText()) - self.start_of_current_line
        for i in range(buffer_len):
            cursor.deletePreviousChar()
        self.setTextCursor(cursor)

    def replace_input_line(self, text):
        """
        Replace the current input line with the passed in text.
        """
        self.clear_input_line()
        self.append(text)

    def set_font_size(self, new_size=DEFAULT_FONT_SIZE):
        """
        Sets the font size for all the textual elements in this pane.
        """
        self.font_size = new_size
        f = self.font()
        f.setPointSize(new_size)
        self.setFont(f)

    def set_zoom(self, size):
        """
        Set the current zoom level given the "t-shirt" size.
        """
        self.set_font_size(PANE_ZOOM_SIZES[size])

    def set_theme(self, theme):
        self.set_font_size(self.font_size)


class DebugInspectorItem(QStandardItem):
    def __init__(self, *args):
        super().__init__(*args)
        self.setEditable(False)


class DebugInspector(QTreeView):
    """
    Presents a tree like representation of the current state of the call stack
    to the user.
    """

    def __init__(self):
        super().__init__()
        self.setUniformRowHeights(True)
        self.setSelectionBehavior(QTreeView.SelectRows)
        # Record row expansion/collapse to keep dicts expanded on update
        self.expanded.connect(self.record_expanded)
        self.collapsed.connect(self.record_collapsed)
        self.expanded_dicts = set()

    def record_expanded(self, index):
        """
        Keep track of expanded dicts for displaying in debugger.
        """
        expanded = self.model().itemFromIndex(index).text()
        self.expanded_dicts.add(expanded)

    def record_collapsed(self, index):
        """
        Remove collapsed dicts from set, so they render collapsed.
        """
        collapsed = self.model().itemFromIndex(index).text()
        if collapsed in self.expanded_dicts:
            self.expanded_dicts.remove(collapsed)

    def set_font_size(self, new_size=DEFAULT_FONT_SIZE):
        """
        Sets the font size for all the textual elements in this pane.
        """
        stylesheet = (
            "QWidget{font-size: "
            + str(new_size)
            + "pt; font-family: Monospace;}"
        )
        self.setStyleSheet(stylesheet)

    def set_zoom(self, size):
        """
        Set the current zoom level given the "t-shirt" size.
        """
        self.set_font_size(PANE_ZOOM_SIZES[size])

    def set_theme(self, theme):
        pass


class PlotterPane(QChartView):
    """
    This plotter widget makes viewing sensor data easy!

    This widget represents a chart that will look for tuple data from
    the MicroPython REPL, Python 3 REPL or Python 3 code runner and will
    auto-generate a graph.
    """

    data_flood = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        # Holds the raw input to be checked for actionable data to display.
        self.input_buffer = []
        # Holds the raw actionable data detected while plotting.
        self.raw_data = []
        self.setObjectName("plotterpane")
        # Number of datapoints to show (caps at self.max_x)
        self.num_datapoints = 0
        self.lookback = 500
        self.max_x = 100  # Maximum value along x axis
        self.max_y = 1000  # Maximum value +/- along y axis
        self.min_y = -1000
        self.flooded = False  # Flag to indicate if data flooding is happening.

        # Holds deques for each slot of incoming data (assumes 1 to start with)
        self.data = [deque([0] * self.lookback)]
        # Holds line series for each slot of incoming data (assumes 1 to start
        # with).
        self.series = [QLineSeries()]

        # Ranges used for the Y axis (up to 1000, after which we just double
        # the range).
        self.y_ranges = [0, 1, 5, 10, 25, 50, 100, 250, 500, 1000]

        # Set up the chart with sensible defaults.
        self.chart = QChart()
        self.chart.legend().hide()
        self.chart.addSeries(self.series[0])
        self.axis_x = QValueAxis()
        self.axis_y = QValueAxis()
        self.axis_x.setRange(0, self.max_x)
        self.axis_y.setRange(self.min_y, self.max_y)
        self.axis_x.setLabelFormat("time")
        self.axis_y.setLabelFormat("%d")
        self.chart.addAxis(self.axis_x, Qt.AlignmentFlag.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignmentFlag.AlignLeft)
        self.series[0].attachAxis(self.axis_x)
        self.series[0].attachAxis(self.axis_y)

        self.setChart(self.chart)
        self.setRenderHint(QPainter.Antialiasing)

    def process_tty_data(self, data):
        """
        Takes raw bytes and, if a valid tuple is detected, adds the data to
        the plotter.

        The the length of the bytes data > 1024 then a data_flood signal is
        emitted to ensure Mu can take action to remain responsive.
        """
        # Data flooding guards.
        if self.flooded:
            return
        if len(data) > 1024:
            self.flooded = True
            self.data_flood.emit()
            return
        data = data.replace(b"\r\n", b"\n")
        self.input_buffer.append(data)
        # Check if the data contains a Python tuple, containing numbers, on a
        # single line (i.e. ends with \n).
        input_bytes = b"".join(self.input_buffer)
        lines = input_bytes.split(b"\n")
        for line in lines:
            if line.startswith(b"(") and line.endswith(b")"):
                # Candidate tuple. Extract the raw bytes into a numeric tuple.
                raw_values = [val.strip() for val in line[1:-1].split(b",")]
                numeric_values = []
                for raw in raw_values:
                    try:
                        numeric_values.append(int(raw))
                        # It worked, so move onto the next value.
                        continue
                    except ValueError:
                        # Try again as a float.
                        pass
                    try:
                        numeric_values.append(float(raw))
                    except ValueError:
                        # Not an int or float, so ignore this value.
                        continue
                if numeric_values:
                    # There were numeric values in the tuple, so use them!
                    self.add_data(tuple(numeric_values))
        # Reset the input buffer.
        self.input_buffer = []
        if lines[-1]:
            # Append any bytes that are not yet at the end of a line, for
            # processing next time we read data from self.connection.
            self.input_buffer.append(lines[-1])

    def add_data(self, values):
        """
        Given a tuple of values, ensures there are the required number of line
        series, add the data to the line series, update the range of the chart
        so the chart displays nicely.
        """
        # Store incoming data to dump as CSV at the end of the session.
        self.raw_data.append(values)
        # Check the number of incoming values.
        if len(values) != len(self.series):
            # Adjust the number of line series.
            value_len = len(values)
            series_len = len(self.series)
            if value_len > series_len:
                # Add new line series.
                for i in range(value_len - series_len):
                    new_series = QLineSeries()
                    self.chart.addSeries(new_series)
                    new_series.attachAxis(self.axis_x)
                    new_series.attachAxis(self.axis_y)
                    # self.chart.addAxis(self.axis_x, Qt.AlignmentFlag.AlignBottom)
                    # self.chart.addAxis(self.axis_y, Qt.AlignmentFlag.AlignLeft)
                    self.series.append(new_series)
                    self.data.append(deque([0] * self.lookback))
            else:
                # Remove old line series.
                for old_series in self.series[value_len:]:
                    self.chart.removeSeries(old_series)
                self.series = self.series[:value_len]
                self.data = self.data[:value_len]

        # Add the incoming values to the data to be displayed, and compute
        # max range.
        max_ranges = []
        min_ranges = []
        for i, value in enumerate(values):
            self.data[i].appendleft(value)
            max_ranges.append(max(self.data[i]))
            min_ranges.append(min(self.data[i]))
            if len(self.data[i]) > self.lookback:
                self.data[i].pop()
            self.num_datapoints = min(self.num_datapoints + 1, self.max_x)

        # Re-scale y-axis.
        max_y_range = max(max_ranges)
        y_range = bisect.bisect_left(self.y_ranges, max_y_range)
        if y_range < len(self.y_ranges):
            self.max_y = self.y_ranges[y_range]
        elif max_y_range > self.max_y:
            self.max_y += self.max_y
        elif max_y_range < self.max_y / 2:
            self.max_y = self.max_y / 2

        min_y_range = min(min_ranges)
        y_range = bisect.bisect_left(self.y_ranges, abs(min_y_range))
        if y_range < len(self.y_ranges):
            self.min_y = -self.y_ranges[y_range]
        elif min_y_range < self.min_y:
            self.min_y += self.min_y
        elif min_y_range > self.min_y / 2:
            self.min_y = self.min_y / 2

        self.axis_y.setRange(self.min_y, self.max_y)

        # Ensure floats are used to label y axis if the range is small.
        if self.max_y - self.min_y <= 10:
            self.axis_y.setLabelFormat("%2.2f")
        else:
            self.axis_y.setLabelFormat("%d")

        # Update the line series with the data.
        for i, line_series in enumerate(self.series):
            line_series.clear()
            xy_vals = []
            for j in range(self.num_datapoints):
                val = self.data[i][self.num_datapoints - 1 - j]
                xy_vals.append((j, val))
            for point in xy_vals:
                line_series.append(*point)

    def set_theme(self, theme):
        """
        Sets the theme / look for the plotter pane.
        """
        if theme == "day":
            self.chart.setTheme(QChart.ChartTheme.ChartThemeLight)
        elif theme == "night":
            self.chart.setTheme(QChart.ChartTheme.ChartThemeDark)
        else:
            self.chart.setTheme(QChart.ChartTheme.ChartThemeHighContrast)
