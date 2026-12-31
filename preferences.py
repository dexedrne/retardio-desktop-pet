"""Local speech and behavior settings for one desktop pet."""
import random
import sys

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout,
                               QLabel, QMessageBox, QPlainTextEdit, QTabWidget,
                               QVBoxLayout, QWidget)


class Preferences:
    effects = ("Hearts", "Auto dances", "Auto naps", "Dance to music")

    def __init__(self, pet, live, idle, pokes, drops):
        self.pet = pet
        self.defaults = {"Idle": idle, "Click": pokes, "Landing": drops,
                         "Startup": [pokes[0]], "Wake": ["oh, you're back!"]}
        self.enabled = dict.fromkeys((*self.defaults, *self.effects), True)
        self.enabled["Dance to music"] = sys.platform != "darwin"
        self.lines = self.defaults.copy()
        if live:
            settings = QSettings("DesktopPets", pet.windowTitle())
            for key in self.enabled:
                default = self.enabled[key]
                if key == "Dance to music":
                    default = default and self.enabled["Auto dances"]
                self.enabled[key] = settings.value("Enable/" + key, default, type=bool)
            for key in self.lines:
                if settings.contains("Lines/" + key):
                    self.lines[key] = settings.value("Lines/" + key, type=str).splitlines()

    def speak(self, key, seconds):
        if self.enabled[key] and self.lines[key]:
            line = random.choice(self.lines[key])
            self.pet.say(line, max(seconds, 1.5 + len(line) * .06))

    def edit(self):
        dialog = QDialog(self.pet)
        dialog.setWindowTitle(self.pet.windowTitle() + " preferences")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("One phrase per line. Blank lists stay silent. Up to 60 characters per line."))
        tabs = QTabWidget()
        layout.addWidget(tabs)
        row = QHBoxLayout()
        layout.addLayout(row)
        checks, editors = {}, {}
        for key, on in self.enabled.items():
            check = checks[key] = QCheckBox(key)
            check.setChecked(on)
            if key in self.lines:
                page = QWidget()
                column = QVBoxLayout(page)
                check.setText("Enable " + key.lower() + " phrases")
                column.addWidget(check)
                box = editors[key] = QPlainTextEdit("\n".join(self.lines[key]))
                box.setTabChangesFocus(True)
                column.addWidget(box)
                tabs.addTab(page, key)
            else:
                row.addWidget(check)

        def reset():
            for key, box in editors.items():
                box.setPlainText("\n".join(self.defaults[key]))
            for key, check in checks.items():
                check.setChecked(key != "Dance to music" or sys.platform != "darwin")

        def save():
            lines = {}
            for key, box in editors.items():
                lines[key] = [s.strip() for s in box.toPlainText().splitlines() if s.strip()]
                if any(len(s) > 60 or "\0" in s for s in lines[key]):
                    QMessageBox.warning(dialog, key, f"Check {key} phrases. Use up to 60 characters per line.")
                    return
            settings = QSettings("DesktopPets", self.pet.windowTitle())
            for key, values in lines.items():
                settings.setValue("Lines/" + key, "\n".join(values))
            for key, check in checks.items():
                settings.setValue("Enable/" + key, check.isChecked())
            settings.sync()
            if settings.status() != QSettings.NoError:
                QMessageBox.warning(dialog, "Preferences", "Could not save preferences.")
                return
            self.lines = lines
            self.enabled = {key: check.isChecked() for key, check in checks.items()}
            if not self.enabled["Auto naps"] and not self.pet.manual:
                self.pet.asleep = False
            dialog.accept()

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel | QDialogButtonBox.RestoreDefaults)
        buttons.button(QDialogButtonBox.RestoreDefaults).clicked.connect(reset)
        buttons.accepted.connect(save)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()
        dialog.deleteLater()
