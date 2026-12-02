"""
UI related code for dialogs used by Mu.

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
import os
import logging
import shutil
import sys
from mu.qt.QtCore import QSize, QProcess, QTimer, Qt

from mu.qt.QtWidgets import (
    QHBoxLayout,
    QVBoxLayout,
    QGridLayout,
    QListWidget,
    QLabel,
    QListWidgetItem,
    QDialog,
    QDialogButtonBox,
    QPlainTextEdit,
    QTabWidget,
    QWidget,
    QCheckBox,
    QLineEdit,
    QPushButton,
    QFileDialog,
    QGroupBox,
    QComboBox,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
)
from mu.qt.QtGui import QTextCursor
from mu.resources import load_icon
from mu.interface.widgets import DeviceSelector
from ..virtual_environment import venv

logger = logging.getLogger(__name__)


class ModeItem(QListWidgetItem):
    """
    Represents an available mode listed for selection.
    """

    def __init__(self, name, description, icon, parent=None):
        super().__init__(parent)
        self.name = name
        self.description = description
        self.icon = icon
        text = "{}\n{}".format(name, description)
        self.setText(text)
        self.setIcon(load_icon(self.icon))


class ModeSelector(QDialog):
    """
    Defines a UI for selecting the mode for Mu.
    """

    def __init__(self, parent=None):
        super().__init__(parent)

    def setup(self, modes, current_mode):
        self.setMinimumSize(600, 400)
        self.setWindowTitle(_("Select Mode"))
        widget_layout = QVBoxLayout()
        label = QLabel(
            _(
                'Please select the desired mode then click "OK". '
                'Otherwise, click "Cancel".'
            )
        )
        label.setWordWrap(True)
        widget_layout.addWidget(label)
        self.setLayout(widget_layout)
        self.mode_list = QListWidget()
        self.mode_list.itemDoubleClicked.connect(self.select_and_accept)
        widget_layout.addWidget(self.mode_list)
        self.mode_list.setIconSize(QSize(48, 48))
        for name, item in modes.items():
            if not item.is_debugger:
                litem = ModeItem(
                    item.name, _(item.description), item.icon, self.mode_list
                )
                if item.icon == current_mode:
                    self.mode_list.setCurrentItem(litem)
        self.mode_list.sortItems()
        instructions = QLabel(
            _(
                "Change mode at any time by clicking "
                'the "Mode" button containing Mu\'s logo.'
            )
        )
        instructions.setWordWrap(True)
        widget_layout.addWidget(instructions)
        button_box = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        widget_layout.addWidget(button_box)

    def select_and_accept(self):
        """
        Handler for when an item is double-clicked.
        """
        self.accept()

    def get_mode(self):
        """
        Return details of the newly selected mode.
        """
        if self.result() == QDialog.Accepted:
            return self.mode_list.currentItem().icon
        else:
            raise RuntimeError("Mode change cancelled.")


class LogWidget(QWidget):
    """
    Used to display Mu's logs.
    """

    def setup(self, log):
        widget_layout = QVBoxLayout()
        self.setLayout(widget_layout)
        label = QLabel(
            _(
                "When reporting a bug, copy and paste the content of "
                "the following log file."
            )
        )
        label.setWordWrap(True)
        widget_layout.addWidget(label)
        self.log_text_area = QPlainTextEdit()
        self.log_text_area.setReadOnly(True)
        self.log_text_area.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.log_text_area.setPlainText(log)
        widget_layout.addWidget(self.log_text_area)


class EnvironmentVariablesWidget(QWidget):
    """
    Used for editing and displaying environment variables used with Python 3
    mode.
    """

    def setup(self, envars):
        widget_layout = QVBoxLayout()
        self.setLayout(widget_layout)
        label = QLabel(
            _(
                "The environment variables shown below will be "
                "set each time you run a Python 3 script.\n\n"
                "Each separate enviroment variable should be on a "
                "new line and of the form:\nNAME=VALUE"
            )
        )
        label.setWordWrap(True)
        widget_layout.addWidget(label)
        self.text_area = QPlainTextEdit()
        self.text_area.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text_area.setPlainText(envars)
        widget_layout.addWidget(self.text_area)


class MicrobitSettingsWidget(QWidget):
    """
    Used for configuring how to interact with the micro:bit:

    * Minification flag.
    * Override runtime version to use.
    """

    def setup(self, minify, custom_runtime_path):
        widget_layout = QVBoxLayout()
        self.setLayout(widget_layout)
        self.minify = QCheckBox(_("Minify Python code before flashing?"))
        self.minify.setChecked(minify)
        widget_layout.addWidget(self.minify)
        label = QLabel(
            _(
                "Override the built-in MicroPython runtime with "
                "the following hex file (empty means use the "
                "default):"
            )
        )
        label.setWordWrap(True)
        widget_layout.addWidget(label)
        self.runtime_path = QLineEdit()
        self.runtime_path.setText(custom_runtime_path)
        widget_layout.addWidget(self.runtime_path)
        widget_layout.addStretch()


class PackagesWidget(QWidget):
    """
    Used for editing and displaying 3rd party packages installed via pip to be
    used with Python 3 mode. Supports individual package upgrading and removal via checkboxes.
    """

    def setup(self, packages):
        self.packages_raw = packages
        widget_layout = QVBoxLayout()
        self.setLayout(widget_layout)

        # Hidden text_area for backward compatibility with tests and callers
        self.text_area = QPlainTextEdit()
        self.text_area.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text_area.setVisible(False)
        self.text_area.setPlainText(packages)
        widget_layout.addWidget(self.text_area)

        label = QLabel(
            _(
                "The packages shown below will be available to "
                "import in Python 3 mode. Check 'Upgrade' to update "
                "to the latest version, or 'Remove' to uninstall. "
                "Add new packages in the box below."
            )
        )
        label.setWordWrap(True)
        widget_layout.addWidget(label)

        # Installed packages list
        self.installed_packages = [
            p.strip() for p in packages.splitlines() if p.strip()
        ]

        self.table_group = QGroupBox(_("Installed Packages"))
        table_layout = QVBoxLayout()
        self.table_group.setLayout(table_layout)

        self.no_packages_label = QLabel(
            _("No third party packages currently installed.")
        )
        self.no_packages_label.setAlignment(Qt.AlignCenter)
        self.no_packages_label.setStyleSheet("color: #888888; font-style: italic; padding: 15px;")
        table_layout.addWidget(self.no_packages_label)

        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(
            [_("Package Name"), _("Upgrade"), _("Remove")]
        )
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch
        )
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeToContents
        )
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeToContents
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        table_layout.addWidget(self.table)

        # Add new packages section
        self.add_group = QGroupBox(_("Install New Packages"))
        add_layout = QVBoxLayout()
        self.add_group.setLayout(add_layout)
        self.new_packages_edit = QPlainTextEdit()
        self.new_packages_edit.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.new_packages_edit.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.new_packages_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.new_packages_edit.setPlaceholderText(
            _("One package per line (e.g. requests, pygame)...")
        )
        self.new_packages_edit.textChanged.connect(self._sync_to_text_area)
        add_layout.addWidget(self.new_packages_edit)

        # Balanced stretch: 3 for installed table, 2 for new packages edit
        widget_layout.addWidget(self.table_group, stretch=3)
        widget_layout.addWidget(self.add_group, stretch=2)

        self.row_controls = []
        self._populate_table()

    def _create_checkbox_widget(self):
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setAlignment(Qt.AlignCenter)
        cb = QCheckBox()
        layout.addWidget(cb)
        return container, cb

    def _populate_table(self):
        self.row_controls.clear()
        if not self.installed_packages:
            self.table.setVisible(False)
            self.no_packages_label.setVisible(True)
            return

        self.table.setVisible(True)
        self.no_packages_label.setVisible(False)
        self.table.setRowCount(len(self.installed_packages))

        for row, pkg in enumerate(self.installed_packages):
            item = QTableWidgetItem(pkg)
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, 0, item)

            up_widget, up_cb = self._create_checkbox_widget()
            rm_widget, rm_cb = self._create_checkbox_widget()

            def on_remove_toggled(checked, r_item=item, u_cb=up_cb):
                font = r_item.font()
                font.setStrikeOut(checked)
                r_item.setFont(font)
                if checked:
                    u_cb.setChecked(False)
                self._sync_to_text_area()

            def on_upgrade_toggled(checked, r_item=item, r_cb=rm_cb):
                if checked:
                    r_cb.setChecked(False)
                    font = r_item.font()
                    font.setStrikeOut(False)
                    r_item.setFont(font)
                self._sync_to_text_area()

            rm_cb.toggled.connect(on_remove_toggled)
            up_cb.toggled.connect(on_upgrade_toggled)

            self.table.setCellWidget(row, 1, up_widget)
            self.table.setCellWidget(row, 2, rm_widget)

            self.row_controls.append(
                {
                    "package": pkg,
                    "item": item,
                    "upgrade_cb": up_cb,
                    "remove_cb": rm_cb,
                }
            )

    def _sync_to_text_area(self):
        active_packages = []
        for ctrl in self.row_controls:
            if not ctrl["remove_cb"].isChecked():
                active_packages.append(ctrl["package"])
        new_text = self.new_packages_edit.toPlainText().strip()
        if new_text:
            for p in new_text.splitlines():
                p_clean = p.strip()
                if p_clean and p_clean not in active_packages:
                    active_packages.append(p_clean)
        self.text_area.setPlainText("\n".join(active_packages))

    def get_packages_to_upgrade(self):
        to_upgrade = []
        for ctrl in self.row_controls:
            if (
                ctrl["upgrade_cb"].isChecked()
                and not ctrl["remove_cb"].isChecked()
            ):
                to_upgrade.append(ctrl["package"])
        return to_upgrade

    def get_packages_to_remove(self):
        to_remove = []
        for ctrl in self.row_controls:
            if ctrl["remove_cb"].isChecked():
                to_remove.append(ctrl["package"])
        return to_remove


class PythonAnywhereWidget(QWidget):
    """
    For configuring the user's username and API token for interacting with
    the PythonAnywhere API to deploy a website from web mode.
    """

    #: Valid server hosting instances for PythonAnywhere.
    valid_instances = [
        "www",
        "eu",
    ]

    def setup(self, username, token, instance="www"):
        widget_layout = QVBoxLayout()
        self.setLayout(widget_layout)
        label = QLabel(
            _(
                "The folks at "
                "<a href='https://www.pythonanywhere.com/'>PythonAnywhere</a> "
                "make it easy for learners and educators to host simple web "
                "projects for free. You'll need to sign up for an account and "
                "provide the following details for Mu to deploy your web "
                "project."
            )
        )
        label.setWordWrap(True)
        label.setOpenExternalLinks(True)
        widget_layout.addWidget(label)
        username_label = QLabel(
            _("\nCopy your username on PythonAnywhere into here:")
        )
        widget_layout.addWidget(username_label)
        self.username_text = QLineEdit()
        self.username_text.setPlaceholderText(_("username"))
        if username:
            self.username_text.setText(username)
        widget_layout.addWidget(self.username_text)
        token_label = QLabel(
            _(
                "Copy your "
                "<a href='https://www.pythonanywhere.com/account/#api_token'>"
                "secret API token from PythonAnywhere</a> into here:"
            )
        )
        token_label.setOpenExternalLinks(True)
        widget_layout.addWidget(token_label)
        self.token_text = QLineEdit()
        self.token_text.setPlaceholderText(_("secret api token"))
        if token:
            self.token_text.setText(token)
        widget_layout.addWidget(self.token_text)
        instance_label = QLabel(
            _("Server location ('www' is a safe default):")
        )
        widget_layout.addWidget(instance_label)
        self.instance_combo = QComboBox()
        selected = 0
        for pos, item in enumerate(self.valid_instances):
            self.instance_combo.addItem(item)
            if instance == item:
                selected = pos
        self.instance_combo.setCurrentIndex(selected)
        widget_layout.addWidget(self.instance_combo)
        widget_layout.addStretch()


class LocaleWidget(QWidget):
    """
    Used for manually setting the locale (and thus the language) used by Mu.
    """

    LANGUAGES = {
        _("Automatically detect"): "",
        "English": "en",
        "Deutsch": "de_DE",
        "Español": "es",
        "Français": "fr",
        "日本語": "ja",
        "Nederlands": "nl",
        "Polski": "pl",
        "Português (Br)": "pt_BR",
        "Português (Pt)": "pt_PT",
        "русский язык": "ru_RU",
        "Slovenský": "sk_SK",
        "Svenska": "sv",
        "tiếng Việt": "vi",
        "中文": "zh_CN",
        "O'zbek": "uz_UZ",
        "한국어": "ko",
    }

    def setup(self, locale):
        widget_layout = QVBoxLayout()
        self.setLayout(widget_layout)
        self.drop_down = QComboBox()
        self.drop_down.setMaxVisibleItems(len(self.LANGUAGES))
        for k, v in self.LANGUAGES.items():
            self.drop_down.addItem(k, v)
        index = self.drop_down.findData(locale)
        if index > -1:
            self.drop_down.setCurrentIndex(index)
        label = QLabel(
            _(
                "Please select the language for Mu's user interface from the "
                "choices listed below. <strong>Restart Mu for these changes "
                "to take effect.</strong>"
            )
        )
        label.setWordWrap(True)
        widget_layout.addWidget(label)
        widget_layout.addWidget(self.drop_down)
        widget_layout.addStretch()

    def get_locale(self):
        """
        Return the user-selected language code.
        """
        return self.LANGUAGES.get(self.drop_down.currentText(), "")


class ESPFirmwareFlasherWidget(QWidget):
    """
    Used for configuring how to interact with the ESP:

    * Override MicroPython.
    """

    def setup(self, mode, device_list):
        self._temp_dirs = []
        widget_layout = QVBoxLayout()
        self.setLayout(widget_layout)

        # Instructions
        grp_instructions = QGroupBox(
            _("How to flash MicroPython to your device")
        )
        grp_instructions_vbox = QVBoxLayout()
        grp_instructions.setLayout(grp_instructions_vbox)
        # Note: we have to specify the link color here, to something
        # that's suitable for both day/night/contrast themes, as the
        # link color is not configurable in the Qt Stylesheets
        instructions = _(
            "&nbsp;1. Determine the type of device (ESP8266 or ESP32 / ESP32-S3)<br />"
            "&nbsp;2. Download firmware from "
            '<a href="https://micropython.org/download" '
            'style="color:#039be5;">'
            "https://micropython.org/download</a> or use a custom TFLite-Micro / "
            "Edge Impulse .bin or .zip package<br/>"
            "&nbsp;3. Connect your device<br/>"
            "&nbsp;4. Load the .bin or .zip file below using the 'Browse' button<br/>"
            "&nbsp;5. Press 'Erase & write firmware'"
        )
        label = QLabel(instructions)
        label.setTextFormat(Qt.RichText)
        label.setTextInteractionFlags(Qt.TextBrowserInteraction)
        label.setOpenExternalLinks(True)
        label.setWordWrap(True)
        grp_instructions_vbox.addWidget(label)
        widget_layout.addWidget(grp_instructions)

        # Device type, flash offset, firmware path, flash button
        device_selector_label = QLabel(_("Device:"))
        self.device_selector = DeviceSelector(show_label=True, icon_first=True)
        self.device_selector.set_device_list(device_list)
        device_type_label = QLabel(_("Choose device type:"))
        self.device_type = QComboBox(self)
        self.device_type.addItem("Auto", "")
        self.device_type.addItem("ESP8266", "esp8266")
        self.device_type.addItem("ESP32", "esp32")
        self.device_type.addItem("ESP32-S2", "esp32s2")
        self.device_type.addItem("ESP32-S3", "esp32s3")
        self.device_type.addItem("ESP32-C3", "esp32c3")
        self.device_type.addItem("ESP32-C6", "esp32c6")
        offset_label = QLabel(_("Offset:"))
        self.offset_combo = QComboBox(self)
        self.offset_combo.setEditable(True)
        self.offset_combo.addItem(_("Auto"), "")
        self.offset_combo.addItem("0x0 (ESP32-S3 / C3 / merged)", "0x0")
        self.offset_combo.addItem("0x1000 (ESP32 / S2)", "0x1000")
        self.offset_combo.addItem("0x10000 (App only)", "0x10000")
        firmware_label = QLabel(_("Firmware (.bin / .zip):"))
        self.txtFolder = QLineEdit()
        self.btnFolder = QPushButton(_("Browse"))
        self.btnExec = QPushButton(_("Erase && write firmware"))
        self.btnExec.setEnabled(False)
        form_set = QGridLayout()
        form_set.addWidget(device_selector_label, 0, 0)
        form_set.addWidget(self.device_selector, 0, 1, 1, 3)
        form_set.addWidget(device_type_label, 1, 0)
        form_set.addWidget(self.device_type, 1, 1)
        form_set.addWidget(offset_label, 1, 2)
        form_set.addWidget(self.offset_combo, 1, 3)
        form_set.addWidget(firmware_label, 2, 0)
        form_set.addWidget(self.txtFolder, 2, 1)
        form_set.addWidget(self.btnFolder, 2, 2)
        form_set.addWidget(self.btnExec, 2, 3)
        widget_layout.addLayout(form_set)

        # Output area
        self.log_text_area = QPlainTextEdit()
        self.log_text_area.setReadOnly(True)
        form_set = QHBoxLayout()
        form_set.addWidget(self.log_text_area)
        widget_layout.addLayout(form_set)

        # Connect events
        self.txtFolder.textChanged.connect(self.firmware_path_changed)
        self.btnFolder.clicked.connect(self.show_folder_dialog)
        self.btnExec.clicked.connect(self.update_firmware)
        self.device_selector.device_changed.connect(self.toggle_exec_button)

        self.mode = mode

    def _selected_flash_offset(self) -> str:
        """Return explicit hex offset or empty string for Auto."""
        idx = self.offset_combo.currentIndex()
        if idx >= 0 and self.offset_combo.currentText() == self.offset_combo.itemText(idx):
            return str(self.offset_combo.currentData() or "")
        return self.offset_combo.currentText().strip()

    def _cleanup_temp_dirs(self):
        """Remove any temporary zip-extraction directories."""
        for temp_dir in self._temp_dirs:
            shutil.rmtree(temp_dir, ignore_errors=True)
        self._temp_dirs = []

    def show_folder_dialog(self):
        # open dialog and set to foldername
        filename = QFileDialog.getOpenFileName(
            self,
            _("Select MicroPython firmware (.bin or .zip)"),
            os.path.expanduser("."),
            _("Firmware (*.bin *.zip)"),
        )
        if filename:
            filename = filename[0].replace("/", os.sep)
            self.txtFolder.setText(filename)

    def update_firmware(self):
        baudrate = 115200

        if self.mode.repl:
            self.mode.toggle_repl(None)
        if self.mode.plotter:
            self.mode.toggle_plotter(None)
        if self.mode.fs is not None:
            self.mode.toggle_files(None)

        device = self.device_selector.selected_device()
        if device is None:
            return

        self._cleanup_temp_dirs()

        try:
            import esptool as _esptool_pkg
            esptool = "-mesptool"
        except ImportError:
            esptool = "-mmu.contrib.esptool"

        chip_arg = self.device_type.currentData()
        chip_opt = "--chip {} ".format(chip_arg) if chip_arg else ""

        erase_command = '"{}" {} {}--port {} erase_flash'.format(
            sys.executable, esptool, chip_opt, device.port
        )

        from mu.interface.esp_flasher.flasher import (
            default_flash_offset,
            resolve_firmware_segments,
        )

        firmware_path = self.txtFolder.text().strip()
        custom_offset = self._selected_flash_offset()

        if firmware_path.lower().endswith(".zip") and os.path.isfile(firmware_path):
            try:
                segments, temp_dirs = resolve_firmware_segments(
                    firmware_path, chip_arg, custom_offset
                )
            except Exception as exc:
                self.log_text_area.appendPlainText(
                    "Error resolving firmware archive: {}\n".format(exc)
                )
                return
            self._temp_dirs = temp_dirs
            summary = ", ".join(
                "{} -> {}".format(addr, os.path.basename(path))
                for addr, path in segments
            )
            self.log_text_area.appendPlainText(
                "Flash segments: {}\n".format(summary)
            )
        else:
            flash_address = custom_offset or default_flash_offset(chip_arg)
            segments = [(flash_address, firmware_path)]

        segment_args = " ".join('{} "{}"'.format(addr, path) for addr, path in segments)

        if chip_arg == "esp8266":
            write_command = (
                '"{}" {} {}--port {} --baud {} '
                'write_flash --flash_size=detect {}'
            ).format(
                sys.executable,
                esptool,
                chip_opt,
                device.port,
                baudrate,
                segment_args,
            )
        else:
            write_command = (
                '"{}" {} {}--port {} --baud {} '
                'write_flash -z {}'
            ).format(
                sys.executable,
                esptool,
                chip_opt,
                device.port,
                baudrate,
                segment_args,
            )

        self.commands = [erase_command, write_command]
        self.run_esptool()

    def run_esptool(self):
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.readyReadStandardError.connect(self.read_process)
        self.process.readyReadStandardOutput.connect(self.read_process)
        self.process.finished.connect(self.esptool_finished)
        self.process.errorOccurred.connect(self.esptool_error)

        command = self.commands.pop(0)
        self.log_text_area.appendPlainText(command + "\n")
        self.process.startCommand(command)

    def esptool_error(self, error_num):
        self.log_text_area.appendPlainText(
            "Error occurred: Error {}\n".format(error_num)
        )
        self.process = None
        self._cleanup_temp_dirs()

    def esptool_finished(self, exitCode, exitStatus):
        """
        Called when the subprocess that executes 'esptool.py is finished.
        """
        # Exit if a command fails
        if exitCode != 0 or exitStatus == QProcess.CrashExit:
            self.log_text_area.appendPlainText("Error on flashing. Aborting.")
            self._cleanup_temp_dirs()
            return
        if self.commands:
            self.process = None
            self.run_esptool()
        else:
            self._cleanup_temp_dirs()

    def read_process(self):
        """
        Read data from the child process and append it to the text area. Try
        to keep reading until there's no more data from the process.
        """
        msg = ""
        data = self.process.readAll()
        if data:
            try:
                msg = data.data().decode("utf-8")
                self.append_data(msg)
            except UnicodeDecodeError:
                pass
            QTimer.singleShot(2, self.read_process)

    def append_data(self, msg):
        """
        Add data to the end of the text area.
        """
        cursor = self.log_text_area.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(msg)
        cursor.movePosition(QTextCursor.End)
        self.log_text_area.setTextCursor(cursor)

    def firmware_path_changed(self):
        self.toggle_exec_button()

    def toggle_exec_button(self):
        if (
            len(self.txtFolder.text()) > 0
            and self.device_selector.selected_device() is not None
        ):
            self.btnExec.setEnabled(True)
        else:
            self.btnExec.setEnabled(False)


class AdminDialog(QDialog):
    """
    Displays administrative related information and settings (logs, environment
    variables, third party packages etc...).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.microbit_widget = None
        self.package_widget = None
        self.envar_widget = None
        self.python_anywhere_widget = None

    def setup(self, log, settings, packages, mode, device_list, default_tab=None):
        self.setMinimumSize(600, 400)
        self.setWindowTitle(_("Mu Administration"))
        widget_layout = QVBoxLayout()
        self.setLayout(widget_layout)
        self.tabs = QTabWidget()
        widget_layout.addWidget(self.tabs)
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        widget_layout.addWidget(self.button_box)
        # Tabs
        self.log_widget = LogWidget(self)
        self.log_widget.setup(log)
        self.tabs.addTab(self.log_widget, _("Current Log"))
        if mode.short_name in ["python", "web", "pygamezero", "neopia"]:
            self.envar_widget = EnvironmentVariablesWidget(self)
            self.envar_widget.setup(settings.get("envars", ""))
            self.tabs.addTab(self.envar_widget, _("Python3 Environment"))
        if mode.short_name == "microbit":
            self.microbit_widget = MicrobitSettingsWidget(self)
            self.microbit_widget.setup(
                settings.get("minify", False),
                settings.get("microbit_runtime", ""),
            )
            self.tabs.addTab(self.microbit_widget, _("BBC micro:bit Settings"))
        if mode.short_name in ["python", "web", "pygamezero", "neopia"]:
            self.package_widget = PackagesWidget(self)
            self.package_widget.setup(packages)
            self.tabs.addTab(self.package_widget, _("Third Party Packages"))
        if mode.short_name == "esp":
            self.esp_widget = ESPFirmwareFlasherWidget(self)
            self.esp_widget.setup(mode, device_list)
            self.tabs.addTab(self.esp_widget, _("ESP Firmware flasher"))
            from mu.interface.esp_flasher.dialog import EspOnlineFlasherWidget
            self.esp_online_widget = EspOnlineFlasherWidget(self)
            self.esp_online_widget.setup(mode, device_list)
            self.tabs.addTab(self.esp_online_widget, _("ESP Online Flasher"))
        if mode.short_name == "pico":
            from mu.interface.pico_flasher.dialog import PicoFirmwareFlasherWidget
            self.pico_flasher_widget = PicoFirmwareFlasherWidget(self)
            self.pico_flasher_widget.setup(mode)
            self.tabs.addTab(self.pico_flasher_widget, _("Pico Firmware Flasher"))
            
        if mode.short_name in ["pico", "esp"]:
            from mu.interface.mip_packages.widget import MicroPythonPackagesWidget
            self.mip_packages_widget = MicroPythonPackagesWidget(mode, self)
            self.tabs.addTab(self.mip_packages_widget, _("MicroPython Packages"))
        if mode.short_name == "web":
            self.python_anywhere_widget = PythonAnywhereWidget(self)
            self.python_anywhere_widget.setup(
                settings.get("pa_username", ""),
                settings.get("pa_token", ""),
                settings.get("pa_instance", "www"),
            )
            self.tabs.addTab(
                self.python_anywhere_widget, _("PythonAnywhere API")
            )
        # Configure local.
        self.locale_widget = LocaleWidget(self)
        self.locale_widget.setup(settings.get("locale"))
        self.tabs.addTab(
            self.locale_widget, load_icon("language.svg"), _("Select Language")
        )
        if default_tab == "packages" and self.package_widget:
            self.tabs.setCurrentWidget(self.package_widget)
        else:
            self.log_widget.log_text_area.setFocus()

    def accept(self):
        if getattr(self, "mip_packages_widget", None) and getattr(self.mip_packages_widget, "is_installing", False):
            from mu.qt.QtWidgets import QMessageBox
            QMessageBox.warning(self, _("Installing"), _("Please wait until the package installation is complete before closing."))
            return
        super().accept()

    def reject(self):
        if getattr(self, "mip_packages_widget", None) and getattr(self.mip_packages_widget, "is_installing", False):
            from mu.qt.QtWidgets import QMessageBox
            QMessageBox.warning(self, _("Installing"), _("Please wait until the package installation is complete before closing."))
            return
        super().reject()

    def set_buttons_enabled(self, enabled):
        """
        Enables or disables the dialog's main buttons (Ok/Cancel).
        """
        if hasattr(self, "button_box"):
            self.button_box.setEnabled(enabled)

    def settings(self):
        """
        Return a dictionary representation of the raw settings information
        generated by this dialog. Such settings will need to be processed /
        checked in the "logic" layer of Mu.
        """
        settings = {}
        if self.envar_widget:
            settings["envars"] = self.envar_widget.text_area.toPlainText()
        if self.microbit_widget:
            settings["minify"] = self.microbit_widget.minify.isChecked()
            settings[
                "microbit_runtime"
            ] = self.microbit_widget.runtime_path.text()
        if self.package_widget:
            settings["packages"] = self.package_widget.text_area.toPlainText()
            settings["packages_to_upgrade"] = (
                self.package_widget.get_packages_to_upgrade()
            )
            settings["packages_to_remove"] = (
                self.package_widget.get_packages_to_remove()
            )
        if self.python_anywhere_widget:
            settings[
                "pa_username"
            ] = self.python_anywhere_widget.username_text.text().strip()
            settings[
                "pa_token"
            ] = self.python_anywhere_widget.token_text.text().strip()
            settings[
                "pa_instance"
            ] = (
                self.python_anywhere_widget.instance_combo.currentText().strip()
            )
        settings["locale"] = self.locale_widget.get_locale()
        return settings


class FindReplaceDialog(QDialog):
    """
    Display a dialog for getting:

    * A term to find,
    * An optional value to replace the search term,
    * A flag to indicate if the user wishes to replace all.
    """

    def __init__(self, parent=None):
        super().__init__(parent)

    def setup(self, find=None, replace=None, replace_flag=False):
        self.setMinimumSize(600, 200)
        self.setWindowTitle(_("Find / Replace"))
        widget_layout = QVBoxLayout()
        self.setLayout(widget_layout)
        # Find.
        find_label = QLabel(_("Find:"))
        self.find_term = QLineEdit()
        self.find_term.setText(find)
        self.find_term.selectAll()
        widget_layout.addWidget(find_label)
        widget_layout.addWidget(self.find_term)
        # Replace
        replace_label = QLabel(_("Replace (optional):"))
        self.replace_term = QLineEdit()
        self.replace_term.setText(replace)
        widget_layout.addWidget(replace_label)
        widget_layout.addWidget(self.replace_term)
        # Global replace.
        self.replace_all_flag = QCheckBox(_("Replace all?"))
        self.replace_all_flag.setChecked(replace_flag)
        widget_layout.addWidget(self.replace_all_flag)
        button_box = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        widget_layout.addWidget(button_box)

    def find(self):
        """
        Return the value the user entered to find.
        """
        return self.find_term.text()

    def replace(self):
        """
        Return the value the user entered for replace.
        """
        return self.replace_term.text()

    def replace_flag(self):
        """
        Return the value of the global replace flag.
        """
        return self.replace_all_flag.isChecked()


class PackageDialog(QDialog):
    """
    Display the output of the pip commands needed to remove or install
    packages.

    Because the QProcess mechanism we're using is asynchronous, we have to
    manage the pip requests via `pip_queue`. When one request is signalled
    as finished we start the next.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pip_queue = []
        self.cancelled = False

    def setup(self, to_remove, to_add):
        """
        Create the UI for the dialog.
        """
        # Basic layout.
        self.setMinimumSize(600, 400)
        self.setWindowTitle(_("Third Party Package Status"))
        widget_layout = QVBoxLayout()
        self.setLayout(widget_layout)
        # Text area for pip output.
        self.text_area = QPlainTextEdit()
        self.text_area.setReadOnly(True)
        self.text_area.setLineWrapMode(QPlainTextEdit.NoWrap)
        widget_layout.addWidget(self.text_area)
        # Buttons.
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        self.button_box.button(QDialogButtonBox.Ok).setEnabled(False)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.cancel)
        widget_layout.addWidget(self.button_box)

        #
        # Set up the commands to be issues to pip. Since we'll be popping
        # from the list (as LIFO) we'll add the installs first so the
        # removes are the first to happen
        #
        if to_add:
            self.pip_queue.append(("install", to_add))
        if to_remove:
            self.pip_queue.append(("remove", to_remove))
        QTimer.singleShot(2, self.next_pip_command)

    def next_pip_command(self):
        """
        Run the next pip command, finishing if there is none.
        """
        if self.cancelled:
            return
        if self.pip_queue:
            command, packages = self.pip_queue.pop()
            self.run_pip(command, packages)
        else:
            self.finish()

    def finish(self):
        """
        Set the UI to a valid end state.
        """
        self.text_area.appendPlainText("\nFINISHED")
        self.button_box.button(QDialogButtonBox.Ok).setEnabled(True)
        self.button_box.button(QDialogButtonBox.Cancel).setEnabled(False)

    def cancel(self):
        """
        Cancel any running or queued pip commands.
        """
        if self.cancelled:
            return
        self.cancelled = True
        self.pip_queue.clear()
        if getattr(venv, "pip", None) and getattr(venv.pip, "process", None):
            venv.pip.process.kill()
        self.text_area.appendPlainText("\nCANCELLED")
        self.button_box.button(QDialogButtonBox.Cancel).setEnabled(False)
        self.button_box.button(QDialogButtonBox.Ok).setEnabled(True)

    def closeEvent(self, event):
        if not self.button_box.button(QDialogButtonBox.Ok).isEnabled():
            self.cancel()
        super().closeEvent(event)

    def run_pip(self, command, packages):
        """
        Run a pip command in a subprocess and pipe the output to the dialog's
        text area.
        """
        if command == "remove":
            pip_fn = venv.remove_user_packages
        elif command == "install":
            pip_fn = venv.install_user_packages
        else:
            raise RuntimeError(
                "Invalid pip command: %s %s" % (command, packages)
            )
        pip_fn(
            packages,
            slots=venv.Slots(
                output=self.text_area.appendPlainText,
                finished=self.next_pip_command,
            ),
        )
