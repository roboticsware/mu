"""
A mode for working with ESP8266 and ESP32 boards running MicroPython.

Copyright (c) 2015-2019 Nicholas H.Tollervey and others (see the AUTHORS file).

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
import logging
from mu.modes.base import MicroPythonMode, FileManager
from mu.modes.api import ESP_APIS, SHARED_APIS
from mu.interface.panes import CHARTS
from mu.qt.QtCore import QThread
import os
from mu.resources import load_icon


logger = logging.getLogger(__name__)


class ESPMode(MicroPythonMode):
    """
    Represents the functionality required for running MicroPython on ESP8266
    """

    name = _("ESP MicroPython")
    short_name = "esp"
    board_name = "ESP8266/ESP32"
    description = _("Write MicroPython on ESP8266/ESP32 boards.")
    icon = "esp"
    fs = None
    camera_pane = None
    audio_pane = None
    running = False
    dtr = False
    rts = False

    def reset_board_to_normal(self, port):
        """
        Hard reset the ESP board out of download mode into normal MicroPython run mode
        by pulsing RTS (EN=Low->High) while DTR=False (IO0=High). (Thonny style)
        """
        try:
            from serial import Serial
            import time
            with Serial(port, 115200, rtscts=False, dsrdtr=False) as s:
                s.dtr = False
                s.rts = True
                time.sleep(0.1)
                s.rts = False
                time.sleep(0.1)
            logger.info("Pulsed RTS to reset ESP board on %s to normal mode.", port)
        except Exception as ex:
            logger.warning("Could not pulse reset on %s: %s", port, ex)

    def add_repl(self):
        """
        Ensure board is out of bootloader mode before connecting REPL.
        """
        device = self.editor.current_device
        if device and not self.connection:
            self.reset_board_to_normal(device.port)
        super().add_repl()
        if hasattr(self.view, "repl_pane") and self.view.repl_pane:
            try:
                self.view.repl_pane.camera_frame_received.disconnect(self.on_camera_frame)
            except Exception:
                pass
            self.view.repl_pane.camera_frame_received.connect(self.on_camera_frame)
            try:
                self.view.repl_pane.wifi_stream_detected.disconnect(self.on_wifi_stream_detected)
            except Exception:
                pass
            self.view.repl_pane.wifi_stream_detected.connect(self.on_wifi_stream_detected)
            try:
                self.view.repl_pane.audio_stream_detected.disconnect(self.on_audio_stream_detected)
            except Exception:
                pass
            self.view.repl_pane.audio_stream_detected.connect(self.on_audio_stream_detected)

    def on_audio_stream_detected(self, url):
        """
        Called when [Audio] Starting WiFi audio stream at http://... is detected in REPL.
        Automatically opens the AudioPane waveform monitor and connects to the URL.
        """
        if self.audio_pane is None:
            from mu.interface.panes import AudioPane
            self.audio_pane = AudioPane(theme=self.view.theme)
            self.view.add_audio(self.audio_pane, _("INMP441 Audio Waveform (Wi-Fi)"))
        self.audio_pane.connect_wifi(url)

    def on_wifi_stream_detected(self, url):
        """
        Called when [Vision] Starting WiFi stream at http://... is detected in REPL.
        Automatically opens the CameraPane in Wi-Fi mode and connects to the URL.
        """
        if self.camera_pane is None:
            from mu.interface.panes import CameraPane
            self.camera_pane = CameraPane(theme=self.view.theme)
            self.camera_pane.ai_feedback_ready.connect(self.on_ai_feedback)
            self.view.add_camera(self.camera_pane, _("Camera / AI Vision (Wi-Fi)"))
        self.camera_pane.connect_wifi(url)

    def on_camera_frame(self, jpg_frame):
        """
        Called when a complete JPEG frame is extracted from the serial stream.
        Automatically opens the CameraPane on the first frame received.
        """
        if self.camera_pane is None:
            from mu.interface.panes import CameraPane
            self.camera_pane = CameraPane(theme=self.view.theme)
            self.camera_pane.ai_feedback_ready.connect(self.on_ai_feedback)
            self.view.add_camera(self.camera_pane, _("Camera / AI Vision"))
        self.camera_pane.display_frame(jpg_frame)

    def on_ai_feedback(self, ai_data):
        """
        Injects real-time AI coordinates into the running ESP32 MicroPython session
        via serial ([AI]:x,y,det\n).
        """
        if self.running and self.connection and getattr(self.connection, "serial", None):
            try:
                hx = ai_data.get("hand_x", 0)
                hy = ai_data.get("hand_y", 0)
                det = 1 if ai_data.get("hand_detected", False) else 0
                cmd = f"[AI]:{hx},{hy},{det}\n".encode("utf-8")
                self.connection.write(cmd)
            except Exception as e:
                logger.debug("Failed to inject AI feedback to ESP32: %s", e)

    def remove_camera(self):
        """
        Closes and cleans up the camera and audio monitor panes if open.
        """
        if self.camera_pane is not None:
            self.view.remove_camera()
            self.camera_pane = None
        if self.audio_pane is not None:
            self.view.remove_audio()
            self.audio_pane = None
        if hasattr(self.view, "repl_pane") and self.view.repl_pane:
            self.view.repl_pane.camera_streaming = False
            self.view.repl_pane._cam_buffer = b""

    # The below list defines the supported devices, however, many
    # devices are using the exact same FTDI USB-interface, with vendor
    # ID 0x403 without reporting their own VID/PID

    # In some instances we can recognize the device not on VID/PID,
    # but on manufacturer ID, that's what the third column is for.
    # These more specific device specifications, should be listed
    # before the generic FTDI VID/PID's
    valid_boards = [
        # VID  , PID,    Manufacturer string, Device name
        (0x1A86, 0x7523, None, "HL-340"),
        (0x1A86, 0x55D3, None, "CH343"),
        # Because the mode detection order is fixed by alphabetical ordering rule
        # there is no chance to get early device detection of Neopia Mode so that this line is commented.
        # (0x10C4, 0xEA60, None, "CP210x"),
        (0x0403, 0x6001, "M5STACK Inc.", "M5Stack ESP32 device"),
        (0x0403, 0x6001, None, None),  # FT232/FT245 (XinaBox CW01, CW02)
        (0x0403, 0x6010, None, None),  # FT2232C/D/L/HL/Q (ESP-WROVER-KIT)
        (0x0403, 0x6011, None, None),  # FT4232
        (0x0403, 0x6014, None, None),  # FT232H
        (0x0403, 0x6015, None, None),  # FT X-Series (Sparkfun ESP32)
        (0x0403, 0x601C, None, None),  # FT4222H
        (
            0x303A,
            0x80D1,
            "Unexpected Maker",
            "TinyS3",
        ),  # Unexpected Maker tinys3
    ]

    def actions(self):
        """
        Return an ordered list of actions provided by this module. An action
        is a name (also used to identify the icon) , description, and handler.
        """
        buttons = [
            {
                "name": "run",
                "display_name": _("Run"),
                "description": _(
                    "Run your code directly on the {board_name}"
                    " via the REPL."
                ).format(board_name=self.board_name),
                "handler": self.run,
                "shortcut": "F5",
            },
            {
                "name": "files",
                "display_name": _("Files"),
                "description": _(
                    "Access the file system on {board_name}."
                ).format(board_name=self.board_name),
                "handler": self.toggle_files,
                "shortcut": "F4",
            },
            {
                "name": "repl",
                "display_name": _("REPL"),
                "description": _(
                    "Use the REPL to live-code on the {board_name}."
                ).format(board_name=self.board_name),
                "handler": self.toggle_repl,
                "shortcut": "Ctrl+Shift+I",
            },
        ]
        if CHARTS:
            buttons.append(
                {
                    "name": "plotter",
                    "display_name": _("Plotter"),
                    "description": _("Plot incoming REPL data."),
                    "handler": self.toggle_plotter,
                    "shortcut": "CTRL+Shift+P",
                }
            )
        return buttons

    def api(self):
        """
        Return a list of API specifications to be used by auto-suggest and call
        tips.
        """
        return SHARED_APIS + ESP_APIS

    def toggle_repl(self, event):
        if self.fs is None:
            if self.repl:
                # Remove REPL
                super().toggle_repl(event)
            elif not (self.repl):
                # Add REPL
                super().toggle_repl(event)
        else:
            message = _("REPL and file system cannot work at the same time.")
            information = _(
                "The REPL and file system both use the same USB "
                "serial connection. Only one can be active "
                "at any time. Toggle the file system off and "
                "try again."
            )
            self.view.show_message(message, information)

    def toggle_plotter(self, event):
        """
        Check for the existence of the file pane before toggling plotter.
        """
        if self.fs is None:
            super().toggle_plotter(event)
            if self.plotter:
                self.set_buttons(files=False)
            elif not self.running:
                self.set_buttons(files=True)
        else:
            message = _(
                "The plotter and file system cannot work at the same " "time."
            )
            information = _(
                "The plotter and file system both use the same "
                "USB serial connection. Only one can be active "
                "at any time. Toggle the file system off and "
                "try again."
            )
            self.view.show_message(message, information)

    def run(self):
        """
        Takes the currently active tab, compiles the Python script therein into
        a hex file and flashes it all onto the connected device.
        """
        """
        if self.repl:
            message = _("Flashing cannot be performed at the same time as the "
                        "REPL is active.")
            information = _("File transfers use the same "
                            "USB serial connection as the REPL. Toggle the "
                            "REPL off and try again.")
            self.view.show_message(message, information)
            return
        """
        logger.info("Running script.")
        run_slot = self.view.button_bar.slots["run"]
        if not self.running:
            # Grab the Python script.
            tab = self.view.current_tab
            if tab is None:
                # There is no active text editor.
                message = _("Cannot run anything without any active editor tabs.")
                information = _(
                    "Running transfers the content of the current tab"
                    " onto the device. It seems like you don't have "
                    " any tabs open."
                )
                self.view.show_message(message, information)
                return
            run_slot.setIcon(load_icon("stop"))
            run_slot.setText(_("Stop"))
            self.remove_camera()
            self.set_buttons(files=False)
            self.set_buttons(repl=False)
            python_script = tab.text().split("\n")
            just_opened = False
            if not self.repl:
                self.toggle_repl(None) # On
                just_opened = True
            if self.repl and self.connection:
                if just_opened:
                    # Allow ESP32 hardware to settle and finish rebooting after port open before sending code
                    # (ESP32-S3 with Octal SPIRAM requires ~1.2s to initialize PSRAM before REPL is ready)
                    from mu.qt.QtCore import QTimer
                    QTimer.singleShot(1500, lambda: self.connection.send_commands(python_script) if self.connection else None)
                else:
                    self.connection.send_commands(python_script)
            self.running =  True
        else:
            run_slot.setIcon(load_icon("run"))
            run_slot.setText(_("Run"))
            self.set_buttons(files=True)
            self.set_buttons(repl=True)
            self.remove_camera()
            if self.repl:
                self.toggle_repl(None) # Off
            if self.editor.current_device:
                self.reset_board_to_normal(self.editor.current_device.port)
            self.running = False

    def toggle_files(self, event):
        """
        Check for the existence of the REPL or plotter before toggling the file
        system navigator for the MicroPython device on or off.
        """
        if self.plotter:
            message = _(
                "File system cannot work at the same time as the "
                "REPL or plotter."
            )
            information = _(
                "The file system and the REPL and plotter "
                "use the same USB serial connection. Toggle the "
                "REPL and plotter off and try again."
            )
            self.view.show_message(message, information)
        else:
            if self.repl:
                self.toggle_repl(None) # Off
            if self.fs is None:
                self.add_fs()
                if self.fs:
                    logger.info("Toggle filesystem on.")
                    self.set_buttons(run=False, repl=False, plotter=False)
            else:
                self.remove_fs()
                logger.info("Toggle filesystem off.")
                self.set_buttons(run=True, repl=True, plotter=True, files=True)
                
    def on_device_disconnected(self, device):
        """
        Handle a device disconnection event.
        """
        logger.info("ESPMode received device disconnection event: device.port %r", device.port)
        file_manager = getattr(self, "file_manager", None)
        if self.fs and file_manager:
            # fs is open, close it
            logger.info("File system open, closing due to device removal.")
            self.toggle_files(None)
        elif self.fs is None and not file_manager:
            # fs was already closed (e.g. by fatal_error signal), but button may still be highlighted
            logger.info("File system already closed, resetting buttons.")
            self.set_buttons(run=True, repl=True, plotter=True, files=True)

        # Also clean up the REPL/Plotter connection if it matches
        if self.connection and getattr(self.connection, "port", None) == device.port:
            logger.info("Cleaning up REPL/Plotter connection due to device removal.")
            if self.repl:
                self.remove_repl()
            if self.plotter:
                self.remove_plotter()

    def add_fs(self):
        """
        Add the file system navigator to the UI.
        """

        # Find serial port the ESP8266/ESP32 is connected to
        device = self.editor.current_device

        # Check for MicroPython device
        if not device:
            message = _("Could not find an attached {board_name}").format(
                board_name=self.board_name
            )
            information = _(
                "Please make sure the device is plugged "
                "into this computer.\n\nThe device must "
                "have MicroPython flashed onto it before "
                "the file system will work.\n\n"
                "Finally, press the device's reset button "
                "and wait a few seconds before trying "
                "again."
            )
            self.view.show_message(message, information)
            return
        self.reset_board_to_normal(device.port)
        self.file_manager_thread = QThread(self)
        self.file_manager = FileManager(device.port, boot_delay=1.5, dtr=False, rts=False)
        self.file_manager.moveToThread(self.file_manager_thread)
        self.file_manager_thread.started.connect(self.file_manager.on_start)

        # Show directory of the current file in the left pane, if any,
        # otherwise show the default workspace_dir. Never use the internal
        # .device_files temp cache directory of a device-backed tab.
        if (
            self.view.current_tab
            and self.view.current_tab.path
            and not getattr(self.view.current_tab, "device_path", None)
        ):
            candidate = os.path.dirname(os.path.abspath(self.view.current_tab.path))
            path = candidate if os.path.isdir(candidate) else self.workspace_dir()
        else:
            path = self.workspace_dir()
        self.fs = self.view.add_filesystem(
            path,
            self.file_manager,
            _("{board_name} board").format(board_name=self.board_name),
        )
        self.fs.set_message.connect(self.editor.show_status_message)
        self.fs.set_warning.connect(self.view.show_message)
        self.fs.set_pbar_update.connect(self.editor.show_progressbar_update)
        
        @self.fs.fatal_error.connect
        def on_fatal_error():
            logger.info("Received fatal_error signal from filesystem pane.")
            if self.fs:
                self.toggle_files(None)
                
        self.file_manager_thread.start()

    def remove_fs(self):
        """
        Remove the file system navigator from the UI.
        """
        self.view.remove_filesystem()
        
        if getattr(self, "file_manager", None):
            self.file_manager.close()

        file_manager_thread = getattr(self, "file_manager_thread", None)
        if file_manager_thread:
            file_manager_thread.quit()
            file_manager_thread.wait()
            
        self.file_manager = None
        self.file_manager_thread = None
        self.fs = None

    def on_data_flood(self):
        """
        Ensure the Files button is active before the REPL is killed off when
        a data flood of the plotter is detected.
        """
        self.set_buttons(files=True)
        super().on_data_flood()

    def deactivate(self):
        """
        Invoked whenever the mode is deactivated.
        """
        super().deactivate()
        self.remove_camera()
        if self.fs:
            self.remove_fs()

    def stop(self):
        """
        Invoked whenever the application quits.
        """
        super().stop()
        self.remove_camera()
        if getattr(self, "fs", None):
            self.remove_fs()

    def device_changed(self, new_device):
        """
        Invoked when the user changes device.
        """
        super().device_changed(new_device)
        if self.fs:
            self.remove_fs()
            self.add_fs()
