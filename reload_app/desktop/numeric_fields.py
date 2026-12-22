"""Editable numeric controls with hidden step buttons.

Up/Down and the mouse wheel retain Qt's native stepping and range validation.
"""

from PySide6.QtWidgets import (
    QAbstractSpinBox,
)
from PySide6.QtWidgets import (
    QDoubleSpinBox as _DoubleSpinBox,
)
from PySide6.QtWidgets import (
    QSpinBox as _SpinBox,
)


class _EditableNumber:
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.setAccelerated(True)
        self.setToolTip(
            "Введите число, вставьте его через Ctrl+V или используйте ↑, ↓ и колёсико мыши"
        )


class QSpinBox(_EditableNumber, _SpinBox):
    pass


class QDoubleSpinBox(_EditableNumber, _DoubleSpinBox):
    pass
