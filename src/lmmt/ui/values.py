"""One compact slider and read-only numeric display; one history entry per drag."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget,QHBoxLayout,QSlider,QLabel


class ValueSlider(QWidget):
    valueChanged = Signal(float)

    def __init__(self, low, high, value, suffix="", step=1, tooltip="", parent=None):
        super().__init__(parent)
        self.setObjectName("contextGroup")
        self.suffix = suffix
        self.limits = (low, high)
        self.step = round(step*10)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(round(low*10),round(high*10))
        self.slider.setSingleStep(round(step*10))
        self.slider.setPageStep(round(step*100))
        self.slider.setTracking(False)
        self.slider.setFixedWidth(64)
        self.slider.setAccessibleName(tooltip)
        self.display = QLabel()
        self.display.setObjectName("valueDisplay")
        self.display.setMinimumWidth(38)
        self.display.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
        self.display.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(4)
        layout.addWidget(self.slider)
        layout.addWidget(self.display)
        self.setFocusProxy(self.slider)
        self.setToolTip(tooltip)
        self.slider.valueChanged.connect(self._changed)
        self.slider.actionTriggered.connect(self._snap)
        self.setValue(value)
        self._changed(self.slider.value())

    def _changed(self, raw):
        value = raw/10
        self.display.setText(f"{value:g}{self.suffix}")
        self.slider.setAccessibleDescription(self.display.text())
        self.valueChanged.emit(value)

    def _snap(self, _action):
        """Drags and clicks land on whole steps; exact stored values stay as they are."""
        self.slider.setSliderPosition(round(self.slider.sliderPosition()/self.step)*self.step)

    def setValue(self, value):
        # A value set elsewhere may lie outside the everyday range; never clamp it.
        low, high = self.limits
        self.slider.setRange(round(min(low, value)*10), round(max(high, value)*10))
        self.slider.setValue(round(value*10))

    def value(self):
        return self.slider.value()/10
