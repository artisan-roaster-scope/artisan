#
# ABOUT
# artisan scope dialogs
#
# COPYRIGHT (C) 2010-2026 The artisan team represented by
#   Marko Luther <marko.luther@gmx.net> (maintainer) and all contributors
#
# LICENSE
# This program or module is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# MAINTAINERline_edit_style
# Marko Luther, 2026
#
# AUTHOR
# Marko Luther, 2023

import os
import textwrap
import platform
import logging
import re
from collections.abc import Callable
from typing import override, Final, cast, TYPE_CHECKING
if TYPE_CHECKING:
    from artisanlib.main import ApplicationWindow # pylint: disable=unused-import
    from PyQt6.QtGui import QCloseEvent, QDragEnterEvent, QDropEvent, QKeyEvent, QShowEvent  # pylint: disable=unused-import
    from PyQt6.QtCore import QTimerEvent, QObject # pylint: disable=unused-import
    from PyQt6.QtWidgets import QTextEdit # pylint: disable=unused-import


from PyQt6.QtCore import Qt, QEvent, QSettings, pyqtSlot, pyqtSignal, QRegularExpression, QSize
from PyQt6.QtWidgets import (QApplication, QWidget, QDialog, QMessageBox, QDialogButtonBox, QAbstractButton,
            QHBoxLayout, QVBoxLayout, QLabel, QLineEdit, QLayout, QTableWidget, QHeaderView, QPushButton, QSpinBox, QCheckBox)
from PyQt6.QtGui import QKeySequence, QAction, QIntValidator, QTextCharFormat, QTextCursor, QColor, QIcon, QPalette

from artisanlib import __version__, __build__, __revision__
from artisanlib.widgets import MyQComboBox, ClickableQLineEdit, ArtisanTextEdit, ArtisanMinorPushButton, MyQSpinBox, MyQDoubleSpinBox
from artisanlib.util import (comma2dot, float2float, float2floatWeightVolume, convertWeight, weight_units, getStyleIconPath,
        getResourcePath, application_viewer_name, appFrozen)
from artisanlib.styles import horizontal_header_style, vertical_header_style, line_edit_style, spin_box_style, table_style, artisan_dialog_button_style


_log: Final[logging.Logger] = logging.getLogger(__name__)

class ArtisanDialog(QDialog):

    __slots__ = ['aw', 'dialogbuttons']

    def __init__(self, parent:QWidget|None, aw:'ApplicationWindow') -> None:

        super().__init__(parent)
        self.aw = aw # the Artisan application window

        # IMPORTANT NOTE: if dialog items have to be access after it has been closed, this Qt.WidgetAttribute.WA_DeleteOnClose attribute
        # has to be set to False explicitly in its initializer (like in comportDlg) to avoid the early GC and one might
        # want to use a dialog.deleteLater() call to explicitly have the dialog and its widgets GCe
        # or rather use sip.delete(dialog) if the GC via .deleteLater() is prevented by a link to a parent object (parent not None)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)


#        if platf == 'Windows':
# setting those Windows flags could be the reason for some instabilities on Windows
#            windowFlags = self.windowFlags()
#        #windowFlags &= ~Qt.WindowType.WindowContextHelpButtonHint # remove help button
#        #windowFlags &= ~Qt.WindowType.WindowMaximizeButtonHint # remove maximise button
#        #windowFlags &= ~Qt.WindowType.WindowMinMaxButtonsHint  # remove min/max combo
#        #windowFlags |= Qt.WindowType.WindowMinimizeButtonHint  # Add minimize  button
#        windowFlags |= Qt.WindowType.WindowSystemMenuHint  # Adds a window system menu, and possibly a close button
#            windowFlags |= Qt.WindowType.WindowMinMaxButtonsHint  # add min/max combo
#            self.setWindowFlags(windowFlags)

        # configure standard dialog buttons
        self.dialogbuttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, Qt.Orientation.Horizontal)

        # style
        palette = self.palette()
        accent_color = palette.color(QPalette.ColorRole.Accent)
        if not accent_color.isValid() or platform.system() != 'darwin':
            accent_color = QColor('#3979ae')  # Fallback artisan button blue if OS provides none (and on Windows/Linux)
        # Generate math-driven lighting variants for the accent button
        accent_name = accent_color.name()
        accent_hover = accent_color.lighter(115).name() if self.aw.app.darkmode else accent_color.darker(115).name()
        accent_pressed = accent_color.darker(110).name() if self.aw.app.darkmode else accent_color.darker(125).name()
        self.dialogbuttons.setStyleSheet(artisan_dialog_button_style(
            self.aw.app.darkmode,
            accent_name,
            accent_hover,
            accent_pressed))

        okButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Ok)
        if okButton is not None:
            okButton.setDefault(True)
            okButton.setAutoDefault(True)
            okButton.setFocusPolicy(Qt.FocusPolicy.StrongFocus) # to add to tab focus switch
        cancelButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancelButton is not None:
            cancelButton.setDefault(False)
            cancelButton.setAutoDefault(False)
            # add additional CMD-. shortcut to close the dialog
            cancelButton.setShortcut(QKeySequence('Ctrl+.'))
            # add additional CMD-W shortcut to close this dialog (ESC on Mac OS X)
    #        cancelAction = QAction(self, triggered=lambda _:self.dialogbuttons.rejected.emit())
            cancelAction = QAction(self)
            cancelAction.triggered.connect(self.cancelDialog)
            try:
                cancelAction.setShortcut(QKeySequence.StandardKey.Cancel)
            except Exception: # pylint: disable=broad-except
                pass
            cancelButton.addActions([cancelAction])
        for btn,txt,trans in [
                (okButton,'OK', QApplication.translate('Button','OK')),
                (cancelButton,'Cancel',QApplication.translate('Button','Cancel'))]:
            self.setButtonTranslations(btn,txt,trans)
            if btn is not None:
                btn.setIcon(QIcon()) # suppress standard button icons on Linux

    # txt: the original source text of the button (in english)
    # trans: the artisan translation to be used if a default Qt translation does not exist
    # NOTE: this also removes icons (often set on the Linux platform) and removes width constraints
    #   thus custom button icons should be set after applying translations with setButtonTranslations()!
    @staticmethod
    def setButtonTranslations(btn: 'QAbstractButton|None', txt:str, trans:str) -> None:
        if btn is not None:
            current_trans = btn.text()
            if txt == current_trans:
                # if standard qtbase translations fail, revert to artisan translations
                current_trans = trans
            if txt != current_trans:
                btn.setText(current_trans)
                btn.setMaximumWidth(16777215)
                btn.setMinimumWidth(0)

    @pyqtSlot()
    def cancelDialog(self) -> None:  # ESC key
#        self.reject() # this does not call any closeEvent in subclasses!
        self.dialogbuttons.rejected.emit()

    @pyqtSlot('QCloseEvent')
    @override
    def closeEvent(self, a0:'QCloseEvent|None') -> None:
        del a0
        self.dialogbuttons.rejected.emit()

    @override
    def keyPressEvent(self, a0: 'QKeyEvent|None') -> None:
        if a0 is not None:
            key = a0.key()
            #uncomment next line to find the integer value of a key
            #print(key)
            #modifiers = QApplication.keyboardModifiers()
            modifiers = a0.modifiers()
            if key == 16777216 or (key == 87 and modifiers == Qt.KeyboardModifier.ControlModifier): #ESCAPE or CMD-W
                self.close()
            else:
                super().keyPressEvent(a0)

class ArtisanResizeablDialog(ArtisanDialog):
    def __init__(self, parent:QWidget|None, aw:'ApplicationWindow') -> None:
        super().__init__(parent, aw)
        if platform.system() == 'Windows':
            windowFlags = self.windowFlags()
#            windowFlags |= Qt.WindowType.CustomizeWindowHint # turn off default window title hints
            windowFlags |= Qt.WindowType.WindowMinMaxButtonsHint  # add min/max combo
            self.setWindowFlags(windowFlags)

# if modal=False the message box is not rendered as native dialog on macOS!
# canvas:showAlarmPopup()
class ArtisanMessageBox(QMessageBox):

    __slots__ = ['timeout', 'currentTime']

    def __init__(self, parent:QWidget|None, aw:'ApplicationWindow', title:str, text:str|None = None, timeout:int = 0, modal:bool = True) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setText(text)
        self.setModal(modal)
        #self.setIcon(QMessageBox.Icon.Information)
        self.setStandardButtons(QMessageBox.StandardButton.Ok)
        self.setDefaultButton(QMessageBox.StandardButton.Ok)

        # translate
        okButton: QAbstractButton|None = self.button(QMessageBox.StandardButton.Ok)
        if okButton is not None:
            ArtisanDialog.setButtonTranslations(okButton,'OK',QApplication.translate('Button','OK'))

        # style
        palette = self.palette()
        accent_color = palette.color(QPalette.ColorRole.Accent)
        if not accent_color.isValid() or platform.system() != 'darwin':
            accent_color = QColor('#3979ae')  # Fallback artisan button blue if OS provides none (and on Windows/Linux)
        # Generate math-driven lighting variants for the accent button
        accent_name = accent_color.name()
        accent_hover = accent_color.lighter(115).name() if aw.app.darkmode else accent_color.darker(115).name()
        accent_pressed = accent_color.darker(110).name() if aw.app.darkmode else accent_color.darker(125).name()
        self.setStyleSheet(artisan_dialog_button_style(
            aw.app.darkmode,
            accent_name,
            accent_hover,
            accent_pressed))

        self.timeout = timeout # configured timeout, defaults to 0 (no timeout)
        self.currentTime = 0 # counts seconds after timer start

    @override
    def showEvent(self, a0:'QShowEvent|None') -> None:
        del a0
        self.currentTime = 0
        if (self.timeout and self.timeout != 0):
            self.startTimer(1000)

    @override
    def timerEvent(self, a0:'QTimerEvent|None') -> None:
        del a0
        self.currentTime = self.currentTime + 1
        if self.currentTime >= self.timeout:
            self.done(0)

class HelpDlg(ArtisanDialog):
    def __init__(self, parent:QWidget, aw:'ApplicationWindow', title:str = '', content:str = '') -> None:
        super().__init__(parent, aw)
        self.setWindowTitle(title)
        self.setModal(False)

        settings = QSettings()
        if settings.contains('HelpGeometry'):
            self.restoreGeometry(settings.value('HelpGeometry'))

        # Load the help content
        self.phelp = ArtisanTextEdit(self.aw.app.darkmode)
        self.phelp.setHtml(content)
        self.phelp.setReadOnly(True)

        # Initialize search state variables
        self.matches: list[QTextCursor] = []
        self.current_match_index = 0
        self.previous_search_term = ''

        # Search bar
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(QApplication.translate('Label', 'Enter text to search'))
        self.search_input.setStyleSheet(line_edit_style(self.aw.app.darkmode))

        # Connect Enter key to search and navigate results
        self.search_input.returnPressed.connect(self.doSearch)

        # Show only the ArtisanDialog standard OK button
        self.dialogbuttons.removeButton(self.dialogbuttons.button(QDialogButtonBox.StandardButton.Cancel))

        # Connect the OK button to handleClose()
        okButton = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Ok)
        if okButton:
            okButton.clicked.connect(self.handleClose)

        # Build the dialog layout
        homeLabel = QLabel()
        homeLabel.setText(f"{QApplication.translate('Label', 'For more details visit')} <a href='https://docs.artisan.tools/'>artisan-scope.org/docs/</a>")
        homeLabel.setOpenExternalLinks(True)
        buttonLayout = QHBoxLayout()
        buttonLayout.addWidget(homeLabel)
        buttonLayout.addStretch()
        buttonLayout.addWidget(self.search_input)
        buttonLayout.addStretch()
        buttonLayout.addWidget(self.dialogbuttons)
        hLayout = QVBoxLayout()
        hLayout.addWidget(self.phelp)
        hLayout.addLayout(buttonLayout)
        self.setLayout(hLayout)

    @override
    def sizeHint(self) -> QSize: # pylint:disable=no-self-use
        # Keeps default height logic but forces a preferred 700px width
#        return QSize(700, super().sizeHint().height())
        return QSize(700, 500)

    @override
    def keyPressEvent(self, a0: 'QKeyEvent|None') -> None:

        if a0 is not None:
            key = a0.key()
            # uncomment next lines to find the integer value and name of a key
            #key_name = QKeySequence(key).toString(QKeySequence.SequenceFormat.PortableText)
            #_log.info(f'{key=}, {key_name=}')

            modifiers = a0.modifiers()
            # Ctrl+F puts focus in the search box
            if key == Qt.Key.Key_F and modifiers == Qt.KeyboardModifier.ControlModifier:
                self.search_input.setFocus()
            # Esc closes dialog
            elif key == Qt.Key.Key_Escape:
                self.handleClose()
            # Enter/Return only when Ok button or self.phelp has focus
            elif key in {Qt.Key.Key_Enter, Qt.Key.Key_Return}:
                focused_widget = self.focusWidget()
                okButton = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Ok)
                if focused_widget is okButton or focused_widget is self.phelp:
                    self.handleClose()
            else:
                super().keyPressEvent(a0)

    @pyqtSlot('QCloseEvent')
    @override
    def closeEvent(self, a0: 'QCloseEvent|None' = None) -> None:
        del a0
        self.handleClose()

    @pyqtSlot()
    def handleClose(self) -> None:
        settings = QSettings()
        # Save window geometry
        settings.setValue('HelpGeometry', self.saveGeometry())
        self.accept()

    def doSearch(self) -> None:
        # Always start by clearing extra selections and any active text selection
        self.phelp.setExtraSelections([])
        tc = self.phelp.textCursor()
        tc.clearSelection()
        self.phelp.setTextCursor(tc)

        search_term = self.search_input.text().strip()

        # Clear highlights and state when search term is empty
        if search_term == '':
            self.matches = []
            self.previous_search_term = ''
            return

        # Do a fresh search when a new search_term is entered
        if self.previous_search_term.lower() != search_term.lower():
            self.previous_search_term = search_term
            self.current_match_index = 0
            self.matches = []

            # Create a case-insensitive regular expression.
            regex = QRegularExpression(re.escape(search_term))
            regex.setPatternOptions(QRegularExpression.PatternOption.CaseInsensitiveOption)

            # Start at the beginning of the document.
            cursor = self.phelp.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.Start)

            # Collect all matches.
            for _ in range(1000):  # arbitrarily large limit, better than while True, should always exit via break
                help_document = self.phelp.document()
                if help_document is not None:
                    found = help_document.find(regex, cursor)
                    if found.isNull():
                        break
                    self.matches.append(found)
                    cursor.setPosition(found.selectionEnd())
        else:
            # For repeated searches with the same search_term, cycle to the next match
            if not self.matches:
                # No matches found, ensure all highlights and selections are cleared
                self.phelp.setExtraSelections([])
                tc = self.phelp.textCursor()
                tc.clearSelection()
                self.phelp.setTextCursor(tc)
                return
            self.current_match_index = (self.current_match_index + 1) % len(self.matches)

        extraSelections:list[QTextEdit.ExtraSelection] = []
        match_text = 'black'
        current_match_highlight = '#A6FF00'
        extra_matches_highlight = 'yellow'

        if self.matches:
            # Highlight all matches, the current match in current_match_highlight and all others in extra_matches_highlight
            for i, matchCursor in enumerate(self.matches):
                selection = self.phelp.ExtraSelection()
                selection.cursor = matchCursor  # pyrefly: ignore[bad-assignment]
                fmt:QTextCharFormat = QTextCharFormat()
                fmt.setForeground(QColor(match_text))
                if i == self.current_match_index:
                    fmt.setBackground(QColor(current_match_highlight))
                else:
                    fmt.setBackground(QColor(extra_matches_highlight))
                if self.aw.app.darkmode:
                    fmt.setForeground(QColor('black'))
                selection.format = fmt # pyrefly: ignore[bad-assignment]
                extraSelections.append(selection)
            # Move the visible cursor to the current match and clear its active selection
            self.phelp.setTextCursor(self.matches[self.current_match_index])
            tc = self.phelp.textCursor()
            tc.clearSelection()
            self.phelp.setTextCursor(tc)
        else:
            # No matches found: ensure extra selections are cleared
            self.phelp.setExtraSelections([])
            # Also clear any active selection
            tc = self.phelp.textCursor()
            tc.clearSelection()
            self.phelp.setTextCursor(tc)
            return

        self.phelp.setExtraSelections(extraSelections)


class ArtisanInputDialog(ArtisanDialog):

    __slots__ = ['text', 'inputLine']

    def __init__(self, parent:QWidget, aw:'ApplicationWindow', title:str = '', label:str = '', text:str = '') -> None:
        super().__init__(parent, aw)

        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)

        self.text = text

        self.setWindowTitle(title)
        self.setModal(True)
        self.setAcceptDrops(True)
        self.inputLine = QLineEdit(self.text)
        self.inputLine.setStyleSheet(line_edit_style(self.aw.app.darkmode))
        layout = QVBoxLayout()
        layout.addWidget(QLabel(label))
        layout.addWidget(self.inputLine)
        layout.addSpacing(10)
        layout.addWidget(self.dialogbuttons)
        self.setLayout(layout)
        self.setFixedHeight(self.sizeHint().height())
        # connect the ArtisanDialog standard OK/Cancel buttons
        self.dialogbuttons.rejected.connect(self.reject)
        self.dialogbuttons.accepted.connect(self.accept)
        okButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Ok)
        if okButton is not None:
            okButton.setFocus()

    @pyqtSlot()
    @override
    def accept(self) -> None:
        self.text = self.inputLine.text()
        super().accept()

    @override
    def dragEnterEvent(self, a0:'QDragEnterEvent|None') -> None:  # pylint: disable=no-self-use # overloaded method
        if a0 is not None:
            mimeData = a0.mimeData()
            if mimeData is not None:
                if mimeData.hasUrls():
                    a0.accept()
                else:
                    a0.ignore()

    @override
    def dropEvent(self, a0:'QDropEvent|None') -> None:
        if a0 is not None:
            mimeData = a0.mimeData()
            if mimeData is not None and mimeData.hasUrls():
                urls = mimeData.urls()
                if urls and len(urls)>0:
                    self.inputLine.setText(urls[0].toString())


class ArtisanFloatDialog(ArtisanDialog):

    __slots__ = [ 'value', 'spinBox' ]

    def __init__(self, parent:QWidget, aw:'ApplicationWindow', title:str = '', text:str = '', value:float = 0, minimum:float=-9999, maximum:float=9999, decimals:int=1) -> None:
        super().__init__(parent, aw)
        self.value:float|None = value
        self.setWindowTitle(title)
        self.setModal(True)
        self.spinBox = MyQDoubleSpinBox()
        self.spinBox.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.spinBox.setRange(minimum,maximum)
        self.spinBox.setDecimals(decimals)
        self.spinBox.setStyleSheet(spin_box_style(self.aw.app.darkmode))
        self.spinBox.setValue(value)
        spinBoxLayout = QHBoxLayout()
        spinBoxLayout.addStretch()
        spinBoxLayout.addWidget(self.spinBox)
        spinBoxLayout.addStretch()
        layout = QVBoxLayout()
        layout.addWidget(QLabel(text))
        layout.addSpacing(5)
        layout.addLayout(spinBoxLayout)
        layout.addSpacing(15)
        layout.addWidget(self.dialogbuttons)
        self.setLayout(layout)
        self.setFixedHeight(self.sizeHint().height())
        # connect the ArtisanDialog standard OK/Cancel buttons
        self.dialogbuttons.rejected.connect(self.reject)
        self.dialogbuttons.accepted.connect(self.accept)
        okButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Ok)
        if okButton is not None:
            okButton.setFocus()

    @pyqtSlot()
    @override
    def accept(self) -> None:
        self.value = self.spinBox.value()
        QDialog.accept(self)

    @pyqtSlot()
    @override
    def reject(self) -> None:
        self.value = None
        QDialog.accept(self)


class ArtisanIntegerDialog(ArtisanDialog):

    __slots__ = [ 'value', 'spinBox' ]

    def __init__(self, parent:QWidget, aw:'ApplicationWindow', title:str = '', text:str = '', value:int = 0, minimum:int=-9999, maximum:int=9999) -> None:
        super().__init__(parent, aw)
        self.value:int|None = value
        self.setWindowTitle(title)
        self.setModal(True)
        self.spinBox = MyQSpinBox()
        self.spinBox.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.spinBox.setRange(minimum,maximum)
        self.spinBox.setStyleSheet(spin_box_style(self.aw.app.darkmode))
        self.spinBox.setValue(value)
        spinBoxLayout = QHBoxLayout()
        spinBoxLayout.addStretch()
        spinBoxLayout.addWidget(self.spinBox)
        spinBoxLayout.addStretch()
        layout = QVBoxLayout()
        layout.addWidget(QLabel(text))
        layout.addSpacing(5)
        layout.addLayout(spinBoxLayout)
        layout.addSpacing(15)
        layout.addWidget(self.dialogbuttons)
        self.setLayout(layout)
        self.setFixedHeight(self.sizeHint().height())
        # connect the ArtisanDialog standard OK/Cancel buttons
        self.dialogbuttons.rejected.connect(self.reject)
        self.dialogbuttons.accepted.connect(self.accept)
        okButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Ok)
        if okButton is not None:
            okButton.setFocus()

    @pyqtSlot()
    @override
    def accept(self) -> None:
        self.value = self.spinBox.value()
        QDialog.accept(self)

    @pyqtSlot()
    @override
    def reject(self) -> None:
        self.value = None
        QDialog.accept(self)


class ArtisanConfirmationDialog(ArtisanDialog):

    __slots__ = [ 'res' ]

    # title should not be empty!
    def __init__(self, parent:QWidget, aw:'ApplicationWindow', title:str = '', text:str = '', info:bool = False, default_cancel:bool = False) -> None:
        super().__init__(parent, aw)
        self.res:bool = False
#        self.setWindowTitle(title) # we set the title within the dialog instead
        self.setModal(True)
        labelLayout = QHBoxLayout()
        labelLayout.addStretch()
        text_lines = text.splitlines()
        wrapped_text = '\n'.join(['\n'.join(textwrap.wrap(line, width=60)) for line in text_lines])
        textLabel = QLabel(wrapped_text)
        textLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
#        textLabel.setWordWrap(True)
        textLabel.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        labelLayout.addWidget(textLabel)
        labelLayout.addStretch()
        titleLabel = QLabel(title)
        font = titleLabel.font()
        font.setBold(True)
        titleLabel.setFont(font)
        titleLayout = QHBoxLayout()
        titleLayout.addStretch()
        titleLayout.addWidget(titleLabel)
        titleLayout.addStretch()
        buttonLayout = QHBoxLayout()
        buttonLayout.addStretch()
        buttonLayout.addWidget(self.dialogbuttons)
        buttonLayout.addStretch()
        layout = QVBoxLayout()
        layout.addLayout(titleLayout)
        if wrapped_text != '':
            layout.addLayout(labelLayout)
        layout.addSpacing(15)
        layout.addLayout(buttonLayout)
        self.setLayout(layout)
#        self.setFixedWidth(max(400,self.sizeHint().width()))
        self.setMinimumWidth(200)
        self.setMaximumWidth(400)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        self.setFixedHeight(self.sizeHint().height())
        okButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Ok)
        if okButton is not None:
            okButton.setFocus()
            self.setButtonTranslations(okButton,'OK',QApplication.translate('Button','OK'))
        if info:
            # on info dialogs, only show the OK button
            self.dialogbuttons.removeButton(self.dialogbuttons.button(QDialogButtonBox.StandardButton.Cancel))
        else:
            cancelButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Cancel)
            if cancelButton is not None:
                if default_cancel:
                    cancelButton.setAutoDefault(True)
                    cancelButton.setDefault(True)
                    cancelButton.setFocus()
                self.setButtonTranslations(cancelButton,'Cancel',QApplication.translate('Button','Cancel'))
        # connect the ArtisanDialog standard OK/Cancel buttons
        self.dialogbuttons.rejected.connect(self.reject)
        self.dialogbuttons.accepted.connect(self.accept)
        self.setWindowFlags(Qt.WindowType.Dialog |
            Qt.WindowType.MSWindowsFixedSizeDialogHint | Qt.WindowType.WindowTitleHint |
            Qt.WindowType.WindowCloseButtonHint)
#        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.MSWindowsFixedSizeDialogHint | Qt.WindowType.FramelessWindowHint)

    @pyqtSlot()
    @override
    def accept(self) -> None:
        self.res = True
        QDialog.accept(self)

    @pyqtSlot()
    @override
    def reject(self) -> None:
        self.res = False
        QDialog.accept(self)

# text should be a simple text without html formatting (\n characters are fine) to show as native dialog on macOS
# on all other platforms the dialog with use the standard Artisan styling
# if info is True, only a OK button is presented
# title should not be empty!
# if yes_no, Yes and No buttons are used instead of OK and Cancel
def artisan_confirmation_dialog(parent:QWidget, aw:'ApplicationWindow', title:str, text:str, info:bool = False, default_cancel:bool = False) -> bool:
    if platform.system() == 'Darwin':
        mbox = QMessageBox()
        mbox.setText(title)
        mbox.setInformativeText(text)
        from plus.util import setPlusIcon
        setPlusIcon(mbox, aw.app.darkmode)
        mbox.setStandardButtons(QMessageBox.StandardButton.Ok if info else QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
        # apply translations
        okButton = mbox.button(QMessageBox.StandardButton.Ok)
        cancelButton = mbox.button(QMessageBox.StandardButton.Cancel)
        for btn,txt,trans in [
                (okButton,'OK', QApplication.translate('Button','OK')),
                (cancelButton,'Cancel',QApplication.translate('Button','Cancel'))]:
            ArtisanDialog.setButtonTranslations(btn,txt,trans)
        # set default
        if default_cancel:
            mbox.setDefaultButton(QMessageBox.StandardButton.Cancel)
        else:
            mbox.setDefaultButton(QMessageBox.StandardButton.Ok)
        return mbox.exec() == QMessageBox.StandardButton.Ok
    dialog = ArtisanConfirmationDialog(parent, aw, title=title, text=text, info=info, default_cancel=default_cancel)
    return dialog.res if dialog.exec() else False


# warning dialog (styled replacement for QMessageBox.warning)
def artisan_warning(parent:QWidget, aw:'ApplicationWindow', text:str, title:str|None=None) -> None:
    if title is None:
        title = QApplication.translate('Message', 'Warning')
    artisan_confirmation_dialog(parent, aw, title, text, True)

# information dialog (styled replacement for QMessageBox.information)
def artisan_information(parent:QWidget, aw:'ApplicationWindow', text:str, title:str|None=None) -> None:
    if title is None:
        title = QApplication.translate('Message', 'Information')
    artisan_confirmation_dialog(parent, aw, title, text, True)


# question dialog (styled replacement for QMessageBox.warning)
def artisan_question(parent:QWidget, aw:'ApplicationWindow', text:str, title:str|None=None, default_cancel:bool = False) -> bool:
    if title is None:
        title = text #QApplication.translate('Message', 'Question')
        text = ''
    return artisan_confirmation_dialog(parent, aw, title, text, False, default_cancel)




class ArtisanConfirmSaveDialog(ArtisanDialog):

    Discarded = 2

    __slots__ = [ 'res' ]

    # title should not be empty!
    def __init__(self, parent:QWidget, aw:'ApplicationWindow', title:str, text:str, allow_discard:bool) -> None:
        super().__init__(parent, aw)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False) # keep the dialog alive on closing it
        self.res:bool|None = None # defaults to 'Cancel' (Save: True; Discard: False; Cancel: None)
        self.setWindowTitle(title)
        self.setModal(True)

        self.dialogbuttons = QDialogButtonBox(
            (QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Discard | QDialogButtonBox.StandardButton.Cancel if allow_discard else
                QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel),
            Qt.Orientation.Horizontal)

        labelLayout = QHBoxLayout()
        labelLayout.addStretch()
        text_lines = text.splitlines()
        wrapped_text = '\n'.join(['\n'.join(textwrap.wrap(line, width=60)) for line in text_lines])
        textLabel = QLabel(wrapped_text)
        textLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
#        textLabel.setWordWrap(True)
        textLabel.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        font = textLabel.font()
        font.setBold(True)
        textLabel.setFont(font)
        labelLayout.addWidget(textLabel)
        labelLayout.addStretch()

#        titleLabel = QLabel(title)
#        font = titleLabel.font()
#        font.setBold(True)
#        titleLabel.setFont(font)
#        titleLayout = QHBoxLayout()
#        titleLayout.addStretch()
#        titleLayout.addWidget(titleLabel)
#        titleLayout.addStretch()

        buttonLayout = QHBoxLayout()
        buttonLayout.addStretch()
        buttonLayout.addWidget(self.dialogbuttons)
        buttonLayout.addStretch()
        layout = QVBoxLayout()
#        layout.addLayout(titleLayout)
        layout.addLayout(labelLayout)
        layout.addSpacing(15)
        layout.addLayout(buttonLayout)
        self.setLayout(layout)
#        self.setFixedWidth(max(400,self.sizeHint().width()))
        self.setMinimumWidth(200)
        self.setMaximumWidth(400)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        self.setFixedHeight(self.sizeHint().height())

        # translations
        saveButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Save)
        if saveButton is not None:
            saveButton.setFocus()
            self.setButtonTranslations(saveButton,'Save',QApplication.translate('Button','Save'))
            saveButton.setIcon(QIcon()) # suppress standard button icons on Linux
        discardButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Discard)
        if discardButton is not None:
            self.setButtonTranslations(discardButton,'Discard',QApplication.translate('Button','Discard'))
            discardButton.setIcon(QIcon()) # suppress standard button icons on Linux
        cancelButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancelButton is not None:
            self.setButtonTranslations(cancelButton,'Cancel',QApplication.translate('Button','Cancel'))
            cancelButton.setIcon(QIcon()) # suppress standard button icons on Linux

        # style
        palette = self.palette()
        accent_color = palette.color(QPalette.ColorRole.Accent)
        if not accent_color.isValid() or platform.system() != 'darwin':
            accent_color = QColor('#3979ae')  # Fallback artisan button blue if OS provides none (and on Windows/Linux)
        # Generate math-driven lighting variants for the accent button
        accent_name = accent_color.name()
        accent_hover = accent_color.lighter(115).name() if aw.app.darkmode else accent_color.darker(115).name()
        accent_pressed = accent_color.darker(110).name() if aw.app.darkmode else accent_color.darker(125).name()
        self.setStyleSheet(artisan_dialog_button_style(
            aw.app.darkmode,
            accent_name,
            accent_hover,
            accent_pressed))

        # connect the standard buttons
        self.dialogbuttons.clicked.connect(self.handle_clicks)

        self.setWindowFlags(Qt.WindowType.Dialog |
            Qt.WindowType.MSWindowsFixedSizeDialogHint | Qt.WindowType.WindowTitleHint)

# no window decorations (no close box)
#        self.setWindowFlags(
#            Qt.WindowType.Window |
#            Qt.WindowType.CustomizeWindowHint |
#            Qt.WindowType.WindowTitleHint)

#        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.MSWindowsFixedSizeDialogHint | Qt.WindowType.FramelessWindowHint)


    def handle_clicks(self, button:QAbstractButton) -> None:
        std_btn = self.dialogbuttons.standardButton(button)
        if std_btn == QDialogButtonBox.StandardButton.Save:
            self.res = True
            self.done(QDialog.DialogCode.Accepted) # Returns 1
        elif std_btn == QDialogButtonBox.StandardButton.Discard:
            self.res = False
            self.done(ArtisanConfirmSaveDialog.Discarded)  # Returns 2
        elif std_btn == QDialogButtonBox.StandardButton.Cancel:
            self.res = None
            self.done(QDialog.DialogCode.Rejected) # Returns 0

# text should be a simple text without html formatting (\n characters are fine) to show as native dialog on macOS
# on all other platforms the dialog with use the standard Artisan styling
# if info is True, only a OK button is presented
# title should not be empty!
# if yes_no, Yes and No buttons are used instead of OK and Cancel
def artisan_confirm_save_dialog(parent:QWidget, aw:'ApplicationWindow', title:str, text:str, allow_discard:bool) -> QMessageBox.StandardButton:
    if platform.system() == 'Darwin':
        mbox = QMessageBox()
        mbox.setText(title)
        mbox.setInformativeText(text)
        from plus.util import setPlusIcon
        setPlusIcon(mbox, aw.app.darkmode)
        mbox.setStandardButtons(QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Cancel
            if allow_discard else QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Cancel)
        # apply translations
        discardButton = mbox.button(QMessageBox.StandardButton.Discard)
        saveButton = mbox.button(QMessageBox.StandardButton.Save)
        cancelButton = mbox.button(QMessageBox.StandardButton.Cancel)
        for btn,txt,trans in [
                (discardButton, 'Discard', QApplication.translate('Button','Discard')),
                (saveButton, 'Save', QApplication.translate('Button','Save')),
                (cancelButton, 'Cancel',QApplication.translate('Button','Cancel'))]:
            ArtisanDialog.setButtonTranslations(btn,txt,trans)
        # set default
        mbox.setDefaultButton(QMessageBox.StandardButton.Ok)
        return cast(QMessageBox.StandardButton, mbox.exec())
    dialog = ArtisanConfirmSaveDialog(parent, aw, title=title, text=text, allow_discard=allow_discard)
    dialog.exec()
    res = dialog.res
    dialog.deleteLater()
#    try: # sip not supported on older PyQt versions (RPi!); could crash if events/signals are pending
#        sip.delete(dialog)
#        #print(sip.isdeleted(dialog))
#    except Exception:  # pylint: disable=broad-except
#        pass
    del dialog
    return (QMessageBox.StandardButton.Cancel if res is None else (QMessageBox.StandardButton.Save if res else QMessageBox.StandardButton.Discard))





class ArtisanYesNoCancelDialog(ArtisanDialog):

    Discarded = 2

    __slots__ = [ 'res' ]

    # title should not be empty!
    def __init__(self, parent:QWidget, aw:'ApplicationWindow', title:str, text:str) -> None:
        super().__init__(parent, aw)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False) # keep the dialog alive on closing it
        self.res:bool|None = None # defaults to Cancel (Yes: True; No: False; Cancel: None)
        self.setWindowTitle(title)
        self.setModal(True)

        self.dialogbuttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Yes | QDialogButtonBox.StandardButton.No | QDialogButtonBox.StandardButton.Cancel,
                Qt.Orientation.Horizontal)

        labelLayout = QHBoxLayout()
        labelLayout.addStretch()
        text_lines = text.splitlines()
        wrapped_text = '\n'.join(['\n'.join(textwrap.wrap(line, width=60)) for line in text_lines])
        textLabel = QLabel(wrapped_text)
        textLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
#        textLabel.setWordWrap(True)
        textLabel.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        font = textLabel.font()
        font.setBold(True)
        textLabel.setFont(font)
        labelLayout.addWidget(textLabel)
        labelLayout.addStretch()

#        titleLabel = QLabel(title)
#        font = titleLabel.font()
#        font.setBold(True)
#        titleLabel.setFont(font)
#        titleLayout = QHBoxLayout()
#        titleLayout.addStretch()
#        titleLayout.addWidget(titleLabel)
#        titleLayout.addStretch()

        buttonLayout = QHBoxLayout()
        buttonLayout.addStretch()
        buttonLayout.addWidget(self.dialogbuttons)
        buttonLayout.addStretch()
        layout = QVBoxLayout()
#        layout.addLayout(titleLayout)
        layout.addLayout(labelLayout)
        layout.addSpacing(15)
        layout.addLayout(buttonLayout)
        self.setLayout(layout)
#        self.setFixedWidth(max(400,self.sizeHint().width()))
        self.setMinimumWidth(200)
        self.setMaximumWidth(400)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        self.setFixedHeight(self.sizeHint().height())

        # translations
        yesButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Yes)
        if yesButton is not None:
            yesButton.setFocus()
            self.setButtonTranslations(yesButton,'Yes',QApplication.translate('Button','Yes'))
            yesButton.setIcon(QIcon()) # suppress standard button icons on Linux
        noButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.No)
        if noButton is not None:
            self.setButtonTranslations(noButton,'No',QApplication.translate('Button','No'))
            noButton.setIcon(QIcon()) # suppress standard button icons on Linux
        cancelButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancelButton is not None:
            self.setButtonTranslations(cancelButton,'Cancel',QApplication.translate('Button','Cancel'))
            cancelButton.setIcon(QIcon()) # suppress standard button icons on Linux

        # style
        palette = self.palette()
        accent_color = palette.color(QPalette.ColorRole.Accent)
        if not accent_color.isValid() or platform.system() != 'darwin':
            accent_color = QColor('#3979ae')  # Fallback artisan button blue if OS provides none (and on Windows/Linux)
        # Generate math-driven lighting variants for the accent button
        accent_name = accent_color.name()
        accent_hover = accent_color.lighter(115).name() if aw.app.darkmode else accent_color.darker(115).name()
        accent_pressed = accent_color.darker(110).name() if aw.app.darkmode else accent_color.darker(125).name()
        self.setStyleSheet(artisan_dialog_button_style(
            aw.app.darkmode,
            accent_name,
            accent_hover,
            accent_pressed))

        # connect the standard buttons
        self.dialogbuttons.clicked.connect(self.handle_clicks)

        self.setWindowFlags(Qt.WindowType.Dialog |
            Qt.WindowType.MSWindowsFixedSizeDialogHint | Qt.WindowType.WindowTitleHint)

# no window decorations (no close box)
#        self.setWindowFlags(
#            Qt.WindowType.Window |
#            Qt.WindowType.CustomizeWindowHint |
#            Qt.WindowType.WindowTitleHint)

#        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.MSWindowsFixedSizeDialogHint | Qt.WindowType.FramelessWindowHint)


    def handle_clicks(self, button:QAbstractButton) -> None:
        std_btn = self.dialogbuttons.standardButton(button)
        if std_btn == QDialogButtonBox.StandardButton.Yes:
            self.res = True
            self.done(QDialog.DialogCode.Accepted) # Returns 1
        elif std_btn == QDialogButtonBox.StandardButton.No:
            self.res = False
            self.done(ArtisanConfirmSaveDialog.Discarded)  # Returns 2
        elif std_btn == QDialogButtonBox.StandardButton.Cancel:
            self.res = None
            self.done(QDialog.DialogCode.Rejected) # Returns 0

# text should be a simple text without html formatting (\n characters are fine) to show as native dialog on macOS
# on all other platforms the dialog with use the standard Artisan styling
# if info is True, only a OK button is presented
# title should not be empty!
# if yes_no, Yes and No buttons are used instead of OK and Cancel
def artisan_yes_no_cancel_dialog(parent:QWidget, aw:'ApplicationWindow', title:str, text:str) -> QMessageBox.StandardButton:
    if platform.system() == 'Darwin':
        mbox = QMessageBox()
        mbox.setText(title)
        mbox.setInformativeText(text)
        from plus.util import setPlusIcon
        setPlusIcon(mbox, aw.app.darkmode)
        mbox.setStandardButtons(QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No|QMessageBox.StandardButton.Cancel)
        # apply translations
        yesButton = mbox.button(QMessageBox.StandardButton.Yes)
        noButton = mbox.button(QMessageBox.StandardButton.No)
        cancelButton = mbox.button(QMessageBox.StandardButton.Cancel)
        for btn,txt,trans in [
                (yesButton, 'Yes', QApplication.translate('Button','Yes')),
                (noButton, 'Discard', QApplication.translate('Button','No')),
                (cancelButton, 'Cancel',QApplication.translate('Button','Cancel'))]:
            ArtisanDialog.setButtonTranslations(btn,txt,trans)
        # set default
        mbox.setDefaultButton(QMessageBox.StandardButton.Yes)
        return cast(QMessageBox.StandardButton, mbox.exec())
    dialog = ArtisanYesNoCancelDialog(parent, aw, title=title, text=text)
    dialog.exec()
    res = dialog.res
    dialog.deleteLater()
#    try: # sip not supported on older PyQt versions (RPi!); could crash if events/signals are pending
#        sip.delete(dialog)
#        #print(sip.isdeleted(dialog))
#    except Exception:  # pylint: disable=broad-except
#        pass
    del dialog
    return (QMessageBox.StandardButton.Cancel if res is None else (QMessageBox.StandardButton.Yes if res else QMessageBox.StandardButton.No))







class ArtisanComboBoxDialog(ArtisanDialog):

    __slots__ = [ 'idx', 'comboBox' ]

    def __init__(self, parent:QWidget, aw:'ApplicationWindow', title:str = '', label:str='', choices:list[str]|None = None, default:int = -1) -> None:
        super().__init__(parent, aw)

        self.idx:int|None = None

        self.setWindowTitle(title)
        self.setModal(True)
        self.comboBox = MyQComboBox()
        if choices is not None:
            self.comboBox.addItems(choices)
        self.comboBox.setCurrentIndex(default)
        layout = QVBoxLayout()
        layout.addWidget(QLabel(label))
        layout.addWidget(self.comboBox)
        layout.addSpacing(15)
        layout.addWidget(self.dialogbuttons)
        self.setLayout(layout)
        self.setFixedHeight(self.sizeHint().height())
        # connect the ArtisanDialog standard OK/Cancel buttons
        self.dialogbuttons.rejected.connect(self.reject)
        self.dialogbuttons.accepted.connect(self.accept)
        okButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Ok)
        if okButton is not None:
            okButton.setFocus()

    @pyqtSlot()
    @override
    def accept(self) -> None:
        self.idx = self.comboBox.currentIndex()
        QDialog.accept(self)


class PortComboBox(MyQComboBox):  # pyright: ignore [reportGeneralTypeIssues] # Argument to class must be a base class

    __slots__ = ['selection', 'select_device_name', 'ports','edited'] # save some memory by using slots

    # the given select_device_name is preferred (if a corresponding port is found) over the given selection port name
    def __init__(self, parent:QWidget|None = None, selection:str|None = None, select_device_name:str|None = None) -> None:
        super().__init__(parent)
        self.installEventFilter(self)
        self.selection:str|None = selection # just the port name (first element of one of the triples in self.ports)
        self.select_device_name:str|None = select_device_name # device name (second element of one of the triples in self.ports)

        self.setEditable(True)

        # a list of triples as returned by serial.tools.list_ports
        self.ports:list[tuple[str, str|None, str]] = []  # list of tuples (port, desc, hwid)
        self.updateMenu()
        self.edited:str|None = None
        if self.selection is not None:
            self.setCurrentText(self.selection)
        self.currentIndexChanged.connect(self.setSelection)

        # we prefer the device name if available over the selection port
        try:
            if self.select_device_name is not None:
                pos = [p[1] for p in self.ports].index(self.select_device_name)
                self.setCurrentIndex(pos)
        except Exception: # pylint: disable=broad-except
            pass
        self.editTextChanged.connect(self.textEdited) # this has to be done after the setCurrentIndex above to avoid setting the self.edited to the currents ports name

    @pyqtSlot(str)
    def textEdited(self, txt:str) -> None:
        self.edited = txt

    def getSelection(self) -> str|None:
        return self.edited or self.selection

    @pyqtSlot(int)
    def setSelection(self, i:int) -> None:
        if i >= 0:
            try:
                self.edited = None # reset the user text editing
                self.selection = self.ports[i][0]
            except Exception: # pylint: disable=broad-except
                pass

    @override
    def eventFilter(self, a0:'QObject|None', a1:'QEvent|None') -> bool:
# the next prevents correct setSelection on Windows
#        if a1.type() == QEvent.Type.FocusIn:
#            self.setSelection(self.currentIndex())
        if a1 is not None and a1.type() == QEvent.Type.MouseButtonPress:
            self.updateMenu()
        return super().eventFilter(a0, a1)

    def updateMenu(self) -> None:
        self.blockSignals(True)
        try:
            import serial.tools.list_ports
            # on older versions of pyserial list_ports.comports() returned a list of tuples (port, desc, hwid), current versions return a list of ListPortInfo objects
            comports = [(cp.device, cp.product, 'n/a') for cp in serial.tools.list_ports.comports()]
            if platform.system() == 'Darwin':
                self.ports = [p for p in comports if (p[0] not in ['/dev/cu.Bluetooth-PDA-Sync', '/dev/cu.debug-console', '/dev/cu.wlan-debug',
                    '/dev/cu.Bluetooth-Modem','/dev/tty.Bluetooth-PDA-Sync','/dev/tty.Bluetooth-Modem',
                    '/dev/cu.Bluetooth-Incoming-Port', '/dev/tty.Bluetooth-Incoming-Port'
                    ])]
            else:
                self.ports = list(comports)
            if self.selection is not None and self.selection not in [p[0] for p in self.ports]:
                self.ports.append((self.selection,'',''))
            self.ports = sorted(self.ports,key=lambda p: p[0])
            self.clear()
            self.addItems([(p[1] if (p[1] is not None and p[1]!='n/a') else p[0]) for p in self.ports])
            try:
                if self.selection is not None:
                    pos = [p[0] for p in self.ports].index(self.selection)
                    self.setCurrentIndex(pos)
            except Exception: # pylint: disable=broad-except
                pass
        except Exception as e: # pylint: disable=broad-except
            _log.exception(e)
        self.blockSignals(False)


class ArtisanPortsDialog(ArtisanDialog):

    __slots__ = [ 'idx', 'comboBox' ]

    def __init__(self, parent:QWidget, aw:'ApplicationWindow', title:str|None = None,
            label:str|None = None,
            selection:str|None = None,
            select_device_name:str|None = None) -> None:
        super().__init__(parent, aw)
        self.idx:int|None = None
        self.comboBox = PortComboBox(parent, selection, select_device_name)

        self.setWindowTitle(QApplication.translate('Message', 'Port Configuration') if title is None else title)
        self.setModal(True)
        layout = QVBoxLayout()
        layout.addWidget(QLabel(QApplication.translate('Message', 'Comm Port') if label is None else label))
        layout.addWidget(self.comboBox)
        layout.addSpacing(15)
        layout.addWidget(self.dialogbuttons)
        self.setLayout(layout)
        self.setFixedHeight(self.sizeHint().height())
        # connect the ArtisanDialog standard OK/Cancel buttons
        self.dialogbuttons.rejected.connect(self.reject)
        self.dialogbuttons.accepted.connect(self.accept)
        okButton: QPushButton|None = self.dialogbuttons.button(QDialogButtonBox.StandardButton.Ok)
        if okButton is not None:
            okButton.setFocus()

    def getSelection(self) -> str|None:
        return self.comboBox.getSelection()

    @pyqtSlot()
    @override
    def accept(self) -> None:
        self.idx = self.comboBox.currentIndex()
        QDialog.accept(self)

class ArtisanSliderLCDinputDlg(ArtisanDialog):

    def __init__(self, parent:QWidget, aw:'ApplicationWindow', value:int, value_min:int, value_max:int, title:str|None = None) -> None:
        super().__init__(parent, aw)
        self.value:int|None = None
        if title is None:
            title = ''
        self.setWindowTitle(title)

        # connect the ArtisanDialog standard OK/Cancel buttons
        self.dialogbuttons.accepted.connect(self.accept)
        self.dialogbuttons.rejected.connect(self.reject)

        self.label = QLabel(title)

        self.valueEdit = QLineEdit(str(value))
        self.valueEdit.setStyleSheet(line_edit_style(self.aw.app.darkmode))
        self.valueEdit.setFixedWidth(50)
        self.valueEdit.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.valueEdit.setValidator(QIntValidator(value_min, value_max, self.valueEdit))
        self.valueEdit.selectAll()
        self.valueEdit.setFocus()

        valueLayout = QHBoxLayout()
        valueLayout.addStretch()
        valueLayout.addWidget(self.label)
        valueLayout.addWidget(self.valueEdit)
        valueLayout.addStretch()

        buttonsLayout = QHBoxLayout()
        buttonsLayout.addStretch()
        buttonsLayout.addWidget(self.dialogbuttons)

        mainLayout = QVBoxLayout()
        mainLayout.addStretch()
        mainLayout.addLayout(valueLayout)
        mainLayout.addStretch()
        mainLayout.addLayout(buttonsLayout)
        mainLayout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        self.setLayout(mainLayout)

    @pyqtSlot()
    @override
    def accept(self) -> None:
        self.value = int(self.valueEdit.text())
        super().accept()


##########################################################################
#####################  VIEW Tare  ########################################
##########################################################################


class tareDlg(ArtisanDialog):
    tare_updated_signal = pyqtSignal()  # signalled after tare data table got updated

    def __init__(self, parent:ArtisanDialog, aw:'ApplicationWindow', get_scale_weight: Callable[[], float|None]) -> None:
        super().__init__(parent, aw)
        self.parent_dialog = parent
        self.get_scale_weight = get_scale_weight
        self.setModal(True)
        self.setWindowTitle(QApplication.translate('Form Caption','Containers'))

        self.taretable = QTableWidget()
        self.taretable.setStyleSheet(table_style(self.aw.app.darkmode))
        self.taretable.setShowGrid(False)
        self.taretable.setTabKeyNavigation(True)
        self.createTareTable()

        self.taretable.itemSelectionChanged.connect(self.selectionChanged)

        addButton = ArtisanMinorPushButton(QApplication.translate('Button','Add'),
            'add-01-stroke-rounded-white.svg',
            'add-01-stroke-rounded-dark.svg',
            self.aw.app.darkmode)
        addButton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.delButton = ArtisanMinorPushButton(QApplication.translate('Button','Delete'),
            'delete-02-stroke-rounded-light.svg',
            'delete-02-stroke-rounded-dark.svg',
            self.aw.app.darkmode)
        self.delButton.setEnabled(False)
        self.delButton.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        addButton.clicked.connect(self.addTare)
        self.delButton.clicked.connect(self.delTare)

        okButton = QPushButton(QApplication.translate('Button','OK'))
        cancelButton = QPushButton(QApplication.translate('Button','Cancel'))
        cancelButton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        okButton.clicked.connect(self.accept)
        cancelButton.clicked.connect(self.reject)

        # connect the ArtisanDialog standard OK/Cancel buttons
        self.dialogbuttons.accepted.connect(self.accept)
        self.dialogbuttons.rejected.connect(self.reject)

        contentbuttonLayout = QHBoxLayout()
        contentbuttonLayout.addStretch()
        contentbuttonLayout.addWidget(addButton)
        contentbuttonLayout.addWidget(self.delButton)
        contentbuttonLayout.addStretch()

        buttonLayout = QHBoxLayout()
        buttonLayout.addStretch()
        buttonLayout.addWidget(self.dialogbuttons)
        buttonLayout.addStretch()
        layout = QVBoxLayout()
        layout.addWidget(self.taretable)
        layout.addLayout(contentbuttonLayout)
        layout.addSpacing(10)
        layout.addLayout(buttonLayout)
        self.setLayout(layout)
        self.setMinimumWidth(230)
        self.setMinimumHeight(250)

    def updateDelButtonState(self) -> None:
        if len(self.taretable.selectedRanges()) > 0:
            self.delButton.setEnabled(True)
            self.delButton.setIcon(QIcon(getStyleIconPath('delete-02-stroke-rounded-white.svg')))
        else:
            self.delButton.setEnabled(False)
            self.delButton.setIcon(QIcon(getStyleIconPath('delete-02-stroke-rounded-dark.svg' if self.aw.app.darkmode else 'delete-02-stroke-rounded.svg')))

    @pyqtSlot()
    def selectionChanged(self) -> None:
        self.updateDelButtonState()

    @pyqtSlot()
    @override
    def accept(self) -> None:
        self.saveTareTable()
        self.tare_updated_signal.emit()
        self.close()
        super().accept()

    # weight is always in g
    def setTableRow(self, row:int, name:str, weight:float) -> None:
        name_widget = QLineEdit()
        name_widget.setStyleSheet(line_edit_style(self.aw.app.darkmode))
        name_widget.setAlignment(Qt.AlignmentFlag.AlignRight)
        name_widget.setText(name)
        weight_widget = ClickableQLineEdit()
        weight_widget.setStyleSheet(line_edit_style(self.aw.app.darkmode))
        weight_widget.setAlignment(Qt.AlignmentFlag.AlignRight)
        # NOTE: we support container weights up to 5kg (11,023lb)
        if self.aw.qmc.weight[2] == 'g':
            weight_widget.setText(str(round(weight)))
            weight_widget.setValidator(QIntValidator(0,9999, weight_widget))
        elif self.aw.qmc.weight[2] == 'Kg':
            w = convertWeight(weight,0,weight_units.index(self.aw.qmc.weight[2]))
            weight_widget.setText(f'{float2floatWeightVolume(w):g}')
            weight_widget.setValidator(self.aw.createCLocaleDoubleValidator(0., 9999999., 4, weight_widget)) # the max limit has to be high enough otherwise the connected signals are not send!

        else:
            w = convertWeight(weight,0,weight_units.index(self.aw.qmc.weight[2]))
            weight_widget.setText(f'{float2floatWeightVolume(w):g}')
            weight_widget.setValidator(self.aw.createCLocaleDoubleValidator(0., 9999999., 4, weight_widget))
        weight_widget.editingFinished.connect(self.weightEdited)
        self.taretable.setCellWidget(row, 0, name_widget)
        self.taretable.setCellWidget(row, 1, weight_widget)

    @pyqtSlot(bool)
    def addTare(self, _:bool = False) -> None:
        rows = self.taretable.rowCount()
        self.taretable.setRowCount(rows + 1)
        weight = self.get_scale_weight() # read value from scale in 'g' (or None)
        if weight is None or weight < 0:
            weight = 0
        #add widgets to the table
        self.setTableRow(rows, QApplication.translate('Label', 'container'), weight)
#        self.updateDelButtonState()

    @pyqtSlot(bool)
    def delTare(self, _:bool = False) -> None:
        selected = self.taretable.selectedRanges()
        if len(selected) > 0:
            bindex = selected[0].topRow()
            if bindex >= 0:
                self.taretable.removeRow(bindex)
                self.updateDelButtonState()

    def saveTareTable(self) -> None:
        tars = self.taretable.rowCount()
        names:list[str] = []
        weights:list[float] = []
        for i in range(tars):
            nameWidget = cast(QLineEdit, self.taretable.cellWidget(i,0))
            name = nameWidget.text()
            weightWidget = cast(QLineEdit, self.taretable.cellWidget(i,1))
            weight:float = 0
            try:
                w = convertWeight(float(comma2dot(weightWidget.text())),weight_units.index(self.aw.qmc.weight[2]),0)
                weight = float2float(w) # stored in g as floats with one decimals
            except Exception: # pylint: disable=broad-except
                pass
            names.append(name)
            weights.append(weight)
        self.aw.qmc.container_names = names
        self.aw.qmc.container_weights = weights

    @pyqtSlot()
    def weightEdited(self) -> None:
        sender = self.sender()
        if sender and isinstance(sender, QLineEdit):
            text = sender.text().strip()
            if text == '':
                w:float|None = self.get_scale_weight() # read value from scale in 'g'
                sender.setText(str(w if w is not None and w > 0 else 0))
            elif self.aw.qmc.weight[2] == 'Kg':
                # if container weight in kg, but input value > 10, we interpret it as in g
                w = float(comma2dot(text))
                if w > 10:
                    w = convertWeight(w,0,weight_units.index(self.aw.qmc.weight[2]))
                    sender.setText(f'{float2floatWeightVolume(w):g}')

    def createTareTable(self) -> None:
        self.taretable.clear()
        self.taretable.setRowCount(len(self.aw.qmc.container_names))
        self.taretable.setColumnCount(2)
        unit:str = self.aw.qmc.weight[2].lower()
        self.taretable.setHorizontalHeaderLabels([QApplication.translate('Table','Name'),
                                                         f"{QApplication.translate('Table','Weight')} ({unit})"])
        self.taretable.setAlternatingRowColors(True)
        self.taretable.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.taretable.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.taretable.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.taretable.setShowGrid(True)
        vheader: QHeaderView|None = self.taretable.verticalHeader()
        if vheader is not None:
            vheader.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
            vheader.setStyleSheet(vertical_header_style(self.aw.app.darkmode))
            vheader.setDefaultAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
        for i, cn in enumerate(self.aw.qmc.container_names):
            #add widgets to the table
            self.setTableRow(i, cn, self.aw.qmc.container_weights[i])

        header: QHeaderView|None = self.taretable.horizontalHeader()
        if header is not None:
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
            header.setStyleSheet(horizontal_header_style(self.aw.app.darkmode))

        self.taretable.setColumnWidth(1,80)

class DesignerSplineNodesDlg(ArtisanDialog):
    """Dialog for selecting number of spline nodes when fitting a profile to designer."""

    __slots__ = ['nodes_spinbox', 'num_nodes', 'legacy_checkbox', 'nodes_label']

    def __init__(self, parent:QWidget|None, aw:'ApplicationWindow', default_nodes:int = 10) -> None:
        super().__init__(parent, aw)
        self.setWindowTitle(QApplication.translate('Dialog','Designer Spline Fit'))
        self.setModal(True)
        self.num_nodes = default_nodes

        # Info label
        info_label = QLabel(QApplication.translate('Label',
            'Choose how to convert the profile'))
        info_label.setWordWrap(True)

        # Spline info label
        self.spline_info_label = QLabel(QApplication.translate('Label',
            'More nodes: better fit but harder to edit\n'
            'Fewer nodes: simpler curve but may lose detail'))
        self.spline_info_label.setWordWrap(True)

        # Legacy mode checkbox
        self.legacy_checkbox = QCheckBox(QApplication.translate('CheckBox','Use landmarks only'))
        self.legacy_checkbox.setToolTip(QApplication.translate('Tooltip',
            'Legacy mode extracts only key points (CHARGE, DRY, FC, SC, DROP).\n'
            'Unchecked: Fits a smooth spline to preserve curve shape.'))
        self.legacy_checkbox.stateChanged.connect(self.on_legacy_changed)

        # Create the spinbox for selecting number of nodes
        self.nodes_label = QLabel(QApplication.translate('Label','Number of spline nodes'))
        self.nodes_spinbox = QSpinBox()
        self.nodes_spinbox.setStyleSheet(spin_box_style(self.aw.app.darkmode))
        self.nodes_spinbox.setMinimum(3)
        self.nodes_spinbox.setMaximum(100)
        self.nodes_spinbox.setValue(default_nodes)
        self.nodes_spinbox.setSingleStep(1)
        self.nodes_spinbox.setToolTip(QApplication.translate('Tooltip','Number of control points for spline fitting'))

        # Layout for spline nodes input
        input_layout = QHBoxLayout()
        input_layout.addWidget(self.nodes_label)
        input_layout.addWidget(self.nodes_spinbox)
        input_layout.addStretch()

        buttonsLayout = QHBoxLayout()
        buttonsLayout.addStretch()
        buttonsLayout.addWidget(self.dialogbuttons)
        buttonsLayout.addStretch()

        mainLayout = QVBoxLayout()
        mainLayout.addWidget(info_label)
        mainLayout.addWidget(self.legacy_checkbox)
        mainLayout.addSpacing(10)
        mainLayout.addLayout(input_layout)
        mainLayout.addWidget(self.spline_info_label)
        mainLayout.addSpacing(15)
        mainLayout.addLayout(buttonsLayout)

        self.setLayout(mainLayout)
        mainLayout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        # Connect signals
        self.dialogbuttons.accepted.connect(self.accept_dialog)
        self.dialogbuttons.rejected.connect(self.reject)

    @pyqtSlot(int)
    def on_legacy_changed(self, state: int) -> None:
        """Enable/disable spinbox based on legacy checkbox state."""
        is_legacy:bool = state == cast(int, Qt.CheckState.Checked.value)
        self.nodes_spinbox.setEnabled(not is_legacy)
        self.nodes_label.setEnabled(not is_legacy)
        self.spline_info_label.setEnabled(not is_legacy)

    @pyqtSlot()
    def accept_dialog(self) -> None:
        """Store the selected number of nodes and accept the dialog."""
        if self.legacy_checkbox.isChecked():
            self.num_nodes = 0  # 0 indicates legacy mode
        else:
            self.num_nodes = self.nodes_spinbox.value()
        self.accept()

    def get_num_nodes(self) -> int:
        """Return the selected number of nodes (0 = legacy mode)."""
        return self.num_nodes


# click and drag on background to move dialog
class RoundedArtisanDialog(ArtisanDialog):
    def __init__(self, parent:QWidget|None, aw:'ApplicationWindow') -> None:
        super().__init__(parent,aw)

        # Initialize drag position tracker
#        self._drag_position = QPoint()

        self.setStyleSheet('QDialog { border: none; background: transparent; }')

        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(15, 15, 15, 15)

        self.container = QWidget()
        self.container.setObjectName('ContainerWidget')

        # style
        self.container.setStyleSheet("""
            QWidget#ContainerWidget {
                background-color: #4D97C3;
                border: none;
                border-radius: 30px;
            }
            QLabel {
                color: #ffffff;
                font-size: 12px;
            }
            QPushButton {
                background-color: transparent;
                color: white;
                outline: none;
                border: 1px solid white;
                border-radius: 12px;
                padding: 3px 16px;
                font-size: 13px;
                min-width: 60px;
                height: 20px;
            }
            QPushButton:hover {
                background-color: white;
                color: #4D97C3;
            }
            QPushButton:pressed {
                background-color: #F0F0F0;
                color: #4D97C3;
            }

        """)
        main_layout.addWidget(self.container)

#    # --- Window Dragging Logic ---
#
#    @override
#    def mousePressEvent(self, event):
#        # Capture the initial click position if it's the left mouse button
#        if event.button() == Qt.MouseButton.LeftButton:
#            # globalPosition() returns a QPointF, convert it to a standard QPoint for move()
#            self._drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
#            event.accept()
#
#    @override
#    def mouseMoveEvent(self, event):
#        # Move the window tracking the difference from the initial click
#        if event.buttons() == Qt.MouseButton.LeftButton:
#            self.move(event.globalPosition().toPoint() - self._drag_position)
#            event.accept()


def about_dialog(parent:QWidget, aw:'ApplicationWindow') -> None:
    dialog = RoundedArtisanDialog(parent, aw)
    dialog.setModal(True)

    close_btn = QPushButton('OK')
    close_btn.clicked.connect(dialog.accept)
    dialog.setButtonTranslations(close_btn,'OK',QApplication.translate('Button','OK'))

    from PyQt6.QtSvgWidgets import QSvgWidget
    logo = QSvgWidget(os.path.join(getResourcePath(), 'artisan-combo-mark-white.svg'))
    svg_renderer = logo.renderer()
    if svg_renderer is not None:
        svg_renderer.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
    logo.setFixedWidth(200)
    logoLayout = QHBoxLayout()
    logoLayout.addSpacing(20)
    logoLayout.addWidget(logo)
    logoLayout.addSpacing(20)

    version = f'v{__version__} {(__build__ if __build__ != '0' else '')}{(f' ({__revision__})' if __revision__ != '' else '')}' # type:ignore[reportUnnecessaryComparison, unused-ignore]
    version_label = QLabel(f'{application_viewer_name} version' if aw.app.artisanviewerMode else version)
    version_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    version_label.setStyleSheet('QLabel { color: #ffffff; font-size: 16px; }')

    unofficial_build_label = QLabel(QApplication.translate('Message', 'unoffical build'))
    if not appFrozen() or aw.official_build:
        unofficial_build_label.setVisible(False)

    dev_label = QLabel(QApplication.translate('About', 'Core Developers'))
    font = dev_label.font()
    font.setBold(True)
    dev_label.setFont(font)
    core_developers = QLabel('Rafael Cobo, Marko Luther & Dave Baxter')
    license_label = QLabel(QApplication.translate('About', 'License'))
    font = dev_label.font()
    font.setBold(True)
    license_label.setFont(font)
    artisan_license = QLabel('<a href="https://www.gnu.org/licenses/agpl-3.0.html" style="color: white">GNU Affero General Public License (AGPLv3.0)</a>')
    artisan_license.setTextFormat(Qt.TextFormat.RichText)
    artisan_license.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    artisan_license.setOpenExternalLinks(True)

    layout = QVBoxLayout()
    layout.addLayout(logoLayout)
    layout.addWidget(version_label, alignment=Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(unofficial_build_label, alignment=Qt.AlignmentFlag.AlignCenter)
    layout.addSpacing(20)
    layout.addWidget(dev_label)
    layout.addSpacing(3)
    layout.addWidget(core_developers)
    layout.addSpacing(10)
    layout.addWidget(license_label)
    layout.addSpacing(3)
    layout.addWidget(artisan_license)
    layout.addSpacing(35)
    layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignCenter)
    layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
    layout.setContentsMargins(30, 5, 30, 20)
    layout.setSpacing(0)
    dialog.container.setLayout(layout)

    dialog.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)

    dialog.show()
