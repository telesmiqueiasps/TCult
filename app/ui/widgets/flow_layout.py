"""Layout responsivo com quebra automática de linha (FlowLayout) para barras de ferramentas."""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLayout, QLayoutItem, QSizePolicy, QWidget


class FlowLayout(QLayout):
    """Organiza widgets horizontalmente e quebra para novas linhas quando a largura é reduzida."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        margin: int = 0,
        h_spacing: int = 8,
        v_spacing: int = 6,
    ):
        super().__init__(parent)
        self._items: List[QLayoutItem] = []
        self._h_spacing = h_spacing
        self._v_spacing = v_spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def __del__(self) -> None:
        while self.count():
            self.takeAt(0)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def horizontalSpacing(self) -> int:
        return self._h_spacing

    def verticalSpacing(self) -> int:
        return self._v_spacing

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> Optional[QLayoutItem]:
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> Optional[QLayoutItem]:
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientations:
        return Qt.Orientations(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            widget = item.widget()
            if widget is not None and widget.isHidden():
                continue
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        left, top, right, bottom = self.getContentsMargins()
        effective = rect.adjusted(+left, +top, -right, -bottom)
        avail_width = max(1, effective.width())

        rows: List[List[tuple[QLayoutItem, QSize]]] = []
        current_row: List[tuple[QLayoutItem, QSize]] = []
        current_x = 0

        for item in self._items:
            widget = item.widget()
            if widget is not None and widget.isHidden():
                continue

            item_size = item.sizeHint()
            item_w = min(item_size.width(), avail_width)
            item_h = item_size.height()
            clamped_size = QSize(item_w, item_h)

            next_x = current_x + item_w if not current_row else current_x + self._h_spacing + item_w
            if current_row and next_x > avail_width:
                rows.append(current_row)
                current_row = [(item, clamped_size)]
                current_x = item_w
            else:
                current_row.append((item, clamped_size))
                current_x = next_x

        if current_row:
            rows.append(current_row)

        y = effective.y()
        for row_idx, row in enumerate(rows):
            row_height = max(sz.height() for _, sz in row)
            x = effective.x()
            for item, sz in row:
                if not test_only:
                    y_offset = (row_height - sz.height()) // 2
                    item.setGeometry(QRect(QPoint(x, y + y_offset), sz))
                x += sz.width() + self._h_spacing
            y += row_height
            if row_idx < len(rows) - 1:
                y += self._v_spacing

        return y - rect.y() + bottom


def create_toolbar_group(
    *widgets: QWidget,
    spacing: int = 6,
    parent: Optional[QWidget] = None,
) -> QWidget:
    """Agrupa widgets relacionados (ex: label + campo) para não separarem na quebra de linha."""
    group = QWidget(parent)
    group.setObjectName("toolbar_group")
    group.setStyleSheet("#toolbar_group { background: transparent; border: none; }")
    group.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    layout = QHBoxLayout(group)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    for widget in widgets:
        layout.addWidget(widget)
    return group
