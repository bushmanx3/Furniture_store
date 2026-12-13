"""Общие визуальные элементы: карточки, таблицы, кнопки и пагинация."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QFrame, QLabel, QPushButton, QTableWidget,
    QAbstractItemView, QHeaderView, QVBoxLayout, QHBoxLayout, QWidget)


def button(title, kind='secondary'):
    b = QPushButton(title)
    b.setProperty('kind', kind)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def label(text, kind='normal'):
    w = QLabel(text)
    w.setProperty('kind', kind)
    return w


def title(text, subtitle=None):
    outer = QVBoxLayout()
    outer.setSpacing(4)
    outer.addWidget(label(text, 'title'))
    if subtitle:
        outer.addWidget(label(subtitle, 'muted'))
    return outer


def card(layout=None):
    frame = QFrame()
    frame.setObjectName('card')
    frame.setLayout(layout if layout is not None else QVBoxLayout())
    return frame


def table(headers):
    tbl = QTableWidget(0, len(headers))
    tbl.setHorizontalHeaderLabels(headers)
    tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    tbl.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    tbl.setAlternatingRowColors(True)
    tbl.setShowGrid(False)
    tbl.verticalHeader().setVisible(False)
    tbl.verticalHeader().setDefaultSectionSize(38)
    tbl.horizontalHeader().setStretchLastSection(True)
    tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    tbl.setMinimumHeight(210)
    return tbl


def fill_table(tbl, rows, values, ids_key='id'):
    from PyQt6.QtWidgets import QTableWidgetItem
    tbl.blockSignals(True)
    tbl.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, value in enumerate(values(row)):
            item = QTableWidgetItem(str(value))
            if j == 0:
                item.setData(Qt.ItemDataRole.UserRole, row[ids_key])
            tbl.setItem(i, j, item)
    tbl.clearSelection()
    tbl.setCurrentCell(-1, -1)
    tbl.blockSignals(False)


def selected_id(tbl):
    row = tbl.currentRow()
    if row < 0 or not tbl.item(row, 0) or not tbl.selectionModel().hasSelection():
        return None
    return tbl.item(row, 0).data(Qt.ItemDataRole.UserRole)


class PageBar(QWidget):
    pageChanged = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.page = 1
        self.total_pages = 1
        bar = QHBoxLayout(self)
        bar.setContentsMargins(0, 8, 0, 0)
        self.count_label = label('Количество записей: 0', 'muted')
        self.prev = button('Назад')
        self.page_label = label('Страница 1')
        self.next = button('Далее')
        bar.addWidget(self.count_label)
        bar.addStretch(1)
        bar.addWidget(self.prev)
        bar.addWidget(self.page_label)
        bar.addWidget(self.next)
        self.prev.clicked.connect(lambda: self.go(-1))
        self.next.clicked.connect(lambda: self.go(1))
        self.update_status(0, 1, 1)

    def update_status(self, total, page, pages):
        self.page, self.total_pages = page, pages
        self.count_label.setText(f'Количество записей: {total}')
        self.page_label.setText(f'Страница {page} из {pages}')
        self.prev.setEnabled(page > 1)
        self.next.setEnabled(page < pages)

    def go(self, step):
        page = self.page + step
        if 1 <= page <= self.total_pages:
            self.pageChanged.emit(page)
