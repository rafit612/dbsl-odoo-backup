"""Lightweight Qt donut + bar charts drawn with QPainter (no extra deps)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

CHART_COLORS = [
    (107, 79, 163), (51, 153, 219), (230, 126, 34), (46, 204, 113),
    (242, 196, 15), (231, 76, 60), (26, 188, 156), (155, 89, 182),
    (52, 73, 94), (211, 84, 0), (41, 128, 185), (142, 68, 173),
    (115, 140, 33), (189, 51, 164), (39, 174, 96),
]


def _qcolor(i):
    r, g, b = CHART_COLORS[i % len(CHART_COLORS)]
    return QColor(r, g, b)


class DonutChart(QWidget):
    def __init__(self, segments, size=160):
        super().__init__()
        self.segments = [(label, float(value or 0)) for label, value in segments if (value or 0)]
        self.setFixedSize(size, size)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(4, 4, -4, -4)
        total = sum(v for _, v in self.segments)
        painter.setPen(Qt.NoPen)
        if total <= 0:
            painter.setBrush(QColor(220, 220, 220))
            painter.drawEllipse(rect)
        else:
            angle = 90.0  # start at 12 o'clock
            for i, (_label, value) in enumerate(self.segments):
                span = 360.0 * value / total
                painter.setBrush(_qcolor(i))
                painter.drawPie(rect, int(round(angle * 16)), int(round(-span * 16)))
                angle -= span
        # Punch the donut hole using the surrounding background colour.
        hole = rect.adjusted(int(rect.width() * 0.21), int(rect.height() * 0.21),
                             -int(rect.width() * 0.21), -int(rect.height() * 0.21))
        painter.setBrush(self.palette().color(QPalette.Window))
        painter.drawEllipse(hole)
        painter.end()


def _swatch(i):
    box = QLabel()
    box.setFixedSize(13, 13)
    r, g, b = CHART_COLORS[i % len(CHART_COLORS)]
    box.setStyleSheet(f"background:rgb({r},{g},{b}); border-radius:2px;")
    return box


def chart_card(title, segments, value_fmt=None, kind="donut", note=None):
    value_fmt = value_fmt or (lambda v: str(int(v)) if float(v or 0).is_integer() else f"{v:.2f}")
    segments = [(label, float(value or 0)) for label, value in segments if (value or 0)]
    segments.sort(key=lambda kv: kv[1], reverse=True)

    card = QFrame()
    card.setObjectName("card")
    outer = QVBoxLayout(card)
    heading = QLabel(title)
    heading.setStyleSheet("font-weight:600; font-size:13px;")
    outer.addWidget(heading)

    if not segments:
        outer.addWidget(QLabel("No data for this filter."))
        return card

    if kind == "bar":
        max_value = max(v for _, v in segments) or 1
        for _i, (label, value) in enumerate(segments):
            row = QHBoxLayout()
            name = QLabel(label)
            name.setFixedWidth(170)
            row.addWidget(name)
            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setValue(int(1000 * value / max_value))
            bar.setTextVisible(False)
            row.addWidget(bar, 1)
            amount = QLabel(value_fmt(value))
            amount.setFixedWidth(90)
            amount.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row.addWidget(amount)
            outer.addLayout(row)
        if note:
            outer.addWidget(QLabel(note))
        return card

    body = QHBoxLayout()
    body.addWidget(DonutChart(segments))
    legend = QVBoxLayout()
    legend.addStretch(1)
    for i, (label, value) in enumerate(segments):
        item = QHBoxLayout()
        item.addWidget(_swatch(i))
        item.addWidget(QLabel(f"{label}: {value_fmt(value)}"))
        item.addStretch(1)
        legend.addLayout(item)
    legend.addStretch(1)
    body.addLayout(legend, 1)
    outer.addLayout(body)
    if note:
        outer.addWidget(QLabel(note))
    return card
