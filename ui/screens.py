"""Вход, каталог, заказ, два справочника и отчёты."""
import csv
from datetime import date, datetime
from decimal import Decimal
from PyQt6.QtCore import Qt, QDate, pyqtSignal
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QComboBox, QLineEdit, QLabel, QFrame, QTableWidget, QTableWidgetItem,
    QSpinBox, QInputDialog, QMessageBox, QFileDialog, QDateEdit, QDialog,
    QSplitter, QCheckBox, QHeaderView, QAbstractItemView)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from ui.common import button, label, title, card, table, fill_table, selected_id, PageBar
from store import money, as_page, PAGE_SIZE
from security import ValidationError, AccessDenied
import psycopg2


class LoginPage(QWidget):
    loginRequested = pyqtSignal(str, str)

    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(30, 30, 30, 30)
        root.addStretch(1)
        center = QHBoxLayout()
        center.addStretch(1)
        pane = QVBoxLayout()
        pane.setContentsMargins(32, 32, 32, 32)
        pane.setSpacing(16)
        logo = label('МЕБЕЛЬНЫЙ МАГАЗИН', 'logo')
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pane.addWidget(logo)
        pane.addWidget(label('Авторизация', 'title'))
        pane.addWidget(label('Логин', 'field'))
        self.login = QLineEdit()
        self.login.setPlaceholderText('Введите логин')
        pane.addWidget(self.login)
        pane.addWidget(label('Пароль', 'field'))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText('Введите пароль')
        pane.addWidget(self.password)
        self.enter = button('Войти', 'primary')
        pane.addWidget(self.enter)
        panel = card(pane)
        panel.setFixedWidth(410)
        center.addWidget(panel)
        center.addStretch(1)
        root.addLayout(center)
        root.addStretch(1)
        self.enter.clicked.connect(self.submit)
        self.login.returnPressed.connect(self.submit)
        self.password.returnPressed.connect(self.submit)

    def submit(self):
        if not self.login.text().strip() or not self.password.text():
            QMessageBox.warning(self, 'Проверка данных', 'Заполните логин и пароль.')
            return
        self.loginRequested.emit(self.login.text(), self.password.text())

    def reset(self):
        self.password.clear()
        self.login.setFocus()


class CatalogPage(QWidget):
    addRequested = pyqtSignal()
    editRequested = pyqtSignal(int)
    deleteRequested = pyqtSignal(int)

    def __init__(self, store):
        super().__init__()
        self.store = store
        self.page = 1
        self.user = None
        self.records = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(14)
        root.addLayout(title('Каталог товаров', 'Поиск, характеристики и остатки мебели'))
        filters = QHBoxLayout(); filters.setSpacing(9)
        self.category = QComboBox(); self.category.setMinimumWidth(165)
        self.availability = QComboBox(); self.availability.addItem('Все товары', '')
        self.availability.addItem('В наличии', 'available')
        self.availability.addItem('Нет в наличии', 'empty')
        self.filter_btn = button('Применить', 'primary')
        self.query = QLineEdit(); self.query.setPlaceholderText('Наименование или артикул')
        self.query.setMinimumWidth(200)
        self.find_btn = button('Найти')
        filters.addWidget(label('Категория:', 'field'))
        filters.addWidget(self.category)
        filters.addWidget(label('Наличие:', 'field'))
        filters.addWidget(self.availability)
        filters.addWidget(self.filter_btn)
        filters.addStretch(1)
        filters.addWidget(self.query, 1)
        filters.addWidget(self.find_btn)
        root.addWidget(card(filters))
        buttons = QHBoxLayout(); buttons.setSpacing(9)
        self.add_btn = button('Добавить товар', 'primary')
        self.edit_btn = button('Редактировать товар')
        self.delete_btn = button('Удалить товар', 'danger')
        buttons.addWidget(self.add_btn)
        buttons.addWidget(self.edit_btn)
        buttons.addWidget(self.delete_btn)
        buttons.addStretch(1)
        root.addLayout(buttons)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        table_box = QVBoxLayout()
        table_box.addWidget(label('Таблица товаров', 'section'))
        self.tbl = table(['Артикул', 'Наименование', 'Категория', 'Цена, ₽', 'Остаток'])
        table_box.addWidget(self.tbl, 1)
        self.empty = label('Товары пока не добавлены. Нажмите «Добавить товар».', 'muted')
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        table_box.addWidget(self.empty)
        self.pager = PageBar()
        table_box.addWidget(self.pager)
        left = card(table_box)
        self.detail = QVBoxLayout()
        self.detail.setSpacing(14)
        self.detail.addWidget(label('Карточка товара', 'section'))
        self.detail_rows = {}
        for field_name in ('Артикул', 'Наименование', 'Категория', 'Материал',
                           'Размеры, см', 'Цена', 'Остаток'):
            line = QVBoxLayout()
            line.setSpacing(2)
            line.addWidget(label(field_name, 'muted'))
            value = label('—')
            value.setWordWrap(True)
            line.addWidget(value)
            self.detail.addLayout(line)
            self.detail_rows[field_name] = value
        self.detail.addStretch(1)
        right = card(self.detail)
        splitter.addWidget(left); splitter.addWidget(right)
        splitter.setStretchFactor(0, 3); splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)
        self.filter_btn.clicked.connect(self.start_search)
        self.find_btn.clicked.connect(self.start_search)
        self.query.returnPressed.connect(self.start_search)
        self.pager.pageChanged.connect(self.set_page)
        self.tbl.itemSelectionChanged.connect(self.selection_changed)
        self.add_btn.clicked.connect(self.addRequested.emit)
        self.edit_btn.clicked.connect(lambda: self.emit_selected(self.editRequested))
        self.delete_btn.clicked.connect(lambda: self.emit_selected(self.deleteRequested))
        self.set_role(None)

    def set_role(self, user):
        self.user = user
        admin = bool(user and user['role'] == 'admin')
        self.add_btn.setVisible(admin)
        self.edit_btn.setVisible(admin)
        self.delete_btn.setVisible(admin)
        self.selection_changed()

    def start_search(self):
        self.page = 1
        self.refresh()

    def set_page(self, page):
        self.page = page
        self.refresh()

    def refresh(self):
        current = self.category.currentText()
        self.category.blockSignals(True)
        self.category.clear(); self.category.addItem('Все категории')
        self.category.addItems(self.store.categories())
        self.category.setCurrentText(current if current in [self.category.itemText(i) for i in range(self.category.count())] else 'Все категории')
        self.category.blockSignals(False)
        cat = '' if self.category.currentIndex() == 0 else self.category.currentText()
        rows, total = self.store.products(cat, self.availability.currentData(), self.query.text(), self.page)
        pages = as_page(total, PAGE_SIZE)
        if self.page > pages:
            self.page = pages
            rows, total = self.store.products(cat, self.availability.currentData(), self.query.text(), self.page)
        self.records = {r['id']: r for r in rows}
        fill_table(self.tbl, rows, lambda r: (r['article'], r['name'], r['category'], money(r['price']), r['stock']))
        self.empty.setVisible(not rows)
        self.tbl.setVisible(bool(rows))
        self.pager.update_status(total, self.page, pages)
        self.selection_changed()

    def emit_selected(self, signal):
        value = selected_id(self.tbl)
        if value:
            signal.emit(value)

    def selection_changed(self):
        selected = selected_id(self.tbl)
        admin = bool(self.user and self.user['role'] == 'admin')
        self.edit_btn.setEnabled(admin and bool(selected))
        self.delete_btn.setEnabled(admin and bool(selected))
        row = self.records.get(selected)
        if not row:
            for value in self.detail_rows.values():
                value.setText('—')
            return
        w, d, h = (row[k] for k in ('width_cm', 'depth_cm', 'height_cm'))
        dims = f'{w:g} × {d:g} × {h:g}' if all((w,d,h)) else 'Не указаны'
        values = {'Артикул': row['article'], 'Наименование': row['name'],
                  'Категория': row['category'], 'Материал': row['material'] or '—',
                  'Размеры, см': dims, 'Цена': money(row['price']),
                  'Остаток': f'{row["stock"]} шт.'}
        for key, value in values.items():
            self.detail_rows[key].setText(str(value))


class DirectoryPage(QWidget):
    addRequested = pyqtSignal()
    editRequested = pyqtSignal(int)
    deleteRequested = pyqtSignal(int)

    def __init__(self, store, kind):
        super().__init__()
        self.store = store
        self.kind = kind
        self.page = 1
        self.user = None
        customer = kind == 'customers'
        headers = (['Код', 'ФИО', 'Телефон', 'Электронная почта', 'Заказов'] if customer else
                   ['Код', 'ФИО', 'Должность', 'Телефон', 'Логин'])
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(16)
        root.addLayout(title('Клиенты' if customer else 'Сотрудники',
            'Справочник покупателей мебельного магазина' if customer else
            'Список сотрудников мебельного магазина и их прав доступа'))
        buttons = QHBoxLayout()
        self.add_btn = button('Добавить', 'primary')
        self.edit_btn = button('Изменить' if customer else 'Редактировать')
        self.delete_btn = button('Удалить', 'danger')
        buttons.addWidget(self.add_btn); buttons.addWidget(self.edit_btn)
        buttons.addWidget(self.delete_btn); buttons.addStretch(1)
        self.query = QLineEdit()
        self.query.setPlaceholderText('ФИО или телефон' if customer else 'ФИО, должность или телефон')
        buttons.addWidget(self.query, 1)
        self.find_btn = button('Найти')
        buttons.addWidget(self.find_btn)
        root.addLayout(buttons)
        content = QVBoxLayout()
        content.addWidget(label('Таблица клиентов' if customer else 'Таблица сотрудников', 'section'))
        self.tbl = table(headers)
        content.addWidget(self.tbl, 1)
        self.empty = label(('Клиенты пока не добавлены.' if customer else 'Сотрудники пока не добавлены.'), 'muted')
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content.addWidget(self.empty)
        self.pager = PageBar()
        content.addWidget(self.pager)
        root.addWidget(card(content), 1)
        self.tbl.itemSelectionChanged.connect(self.selection_changed)
        self.pager.pageChanged.connect(self.set_page)
        self.find_btn.clicked.connect(self.start_search)
        self.query.returnPressed.connect(self.start_search)
        self.add_btn.clicked.connect(self.addRequested.emit)
        self.edit_btn.clicked.connect(lambda: self.emit_selected(self.editRequested))
        self.delete_btn.clicked.connect(lambda: self.emit_selected(self.deleteRequested))
        self.set_role(None)

    def set_role(self, user):
        self.user = user
        admin = bool(user and user['role'] == 'admin')
        for b in (self.add_btn, self.edit_btn, self.delete_btn):
            b.setVisible(admin)
        self.selection_changed()

    def start_search(self):
        self.page = 1; self.refresh()

    def set_page(self, page):
        self.page = page; self.refresh()

    def emit_selected(self, signal):
        value = selected_id(self.tbl)
        if value:
            signal.emit(value)

    def selection_changed(self):
        enabled = bool(selected_id(self.tbl) and self.user and self.user['role'] == 'admin')
        self.edit_btn.setEnabled(enabled)
        self.delete_btn.setEnabled(enabled)

    def refresh(self):
        if self.kind == 'employees':
            getter = lambda query, page: self.store.employees(self.user, query, page)
        else:
            getter = self.store.customers
        rows, total = getter(self.query.text(), self.page)
        pages = as_page(total, PAGE_SIZE)
        if self.page > pages:
            self.page = pages
            rows, total = getter(self.query.text(), self.page)
        if self.kind == 'customers':
            vals = lambda r: (r['id'], r['full_name'], r['phone'], r['email'], r['orders_count'])
        else:
            vals = lambda r: (r['id'], r['full_name'], r['position'], r['phone'], r['login'])
        fill_table(self.tbl, rows, vals)
        self.tbl.setVisible(bool(rows))
        self.empty.setVisible(not rows)
        self.pager.update_status(total, self.page, pages)
        self.selection_changed()


class ReceiptDialog(QDialog):
    """Окно сохранённого чека продажи."""

    def __init__(self, receipt, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f'Сохранённый чек · Ч-{receipt["id"]:04d}')
        self.setMinimumSize(760, 560)
        self.resize(850, 620)
        self.setStyleSheet('''
            QDialog { background: #f5f6f8; }
            QFrame#receipt { background: white; border: 1px solid #dfe3e8; border-radius: 8px; }
            QLabel#receiptTitle { font-size: 22px; font-weight: 700; color: #202936; }
            QLabel#receiptTotal { font-size: 25px; font-weight: 700; color: #202936; }
            QLabel#receiptMuted { color: #667085; }
            QTableWidget { background: white; border: 1px solid #e2e6eb; gridline-color: #e2e6eb; }
            QHeaderView::section { background: #f1f3f5; padding: 10px; border: none; font-weight: 600; }
        ''')

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        panel = QFrame()
        panel.setObjectName('receipt')
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(26, 24, 26, 24)
        layout.setSpacing(13)

        heading = QLabel('Мебельный магазин · Чек продажи')
        heading.setObjectName('receiptTitle')
        layout.addWidget(heading)
        number = QLabel(f'Номер чека: Ч-{receipt["id"]:04d}')
        layout.addWidget(number)
        created = receipt['created_at'].astimezone().strftime('%d.%m.%Y, %H:%M')
        date_label = QLabel(f'Дата и время: {created}')
        layout.addWidget(date_label)
        sale = QLabel(
            f'Заказ: З-{receipt["id"]:04d} · Клиент: {receipt["customer"]}\n'
            f'Продавец: {receipt["seller"]}'
        )
        sale.setObjectName('receiptMuted')
        sale.setWordWrap(True)
        layout.addWidget(sale)

        items_table = QTableWidget(len(receipt['items']), 4)
        items_table.setHorizontalHeaderLabels(['Товар / артикул', 'Цена за ед.', 'Кол-во, шт.', 'Стоимость'])
        items_table.verticalHeader().setVisible(False)
        items_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        items_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        items_table.setAlternatingRowColors(True)
        items_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        items_table.setMinimumHeight(190)
        for row, item in enumerate(receipt['items']):
            values = [f'{item["name"]} · {item["article"]}', money(item['unit_price']),
                      str(item['quantity']), money(item['line_total'])]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column in (1, 2, 3):
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                items_table.setItem(row, column, cell)
        layout.addWidget(items_table)

        quantity = sum(item['quantity'] for item in receipt['items'])
        footer = QHBoxLayout()
        footer.addWidget(QLabel(f'Итого · {quantity} шт.'))
        footer.addStretch(1)
        total = QLabel(money(receipt['total']))
        total.setObjectName('receiptTotal')
        footer.addWidget(total)
        layout.addLayout(footer)
        calculation = QLabel('Сумма рассчитана по сохранённым позициям заказа.')
        calculation.setObjectName('receiptMuted')
        layout.addWidget(calculation)

        root.addWidget(panel, 1)
        buttons = QHBoxLayout()
        export_btn = button('Экспорт в Excel')
        export_btn.clicked.connect(lambda: self.export_excel(receipt))
        buttons.addWidget(export_btn)
        buttons.addStretch(1)
        close_btn = button('Закрыть', 'primary')
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        root.addLayout(buttons)

    def export_excel(self, receipt):
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
        from openpyxl.utils import get_column_letter

        default_name = f'Чек_Ч-{receipt["id"]:04d}.xlsx'
        path, _ = QFileDialog.getSaveFileName(
            self, 'Сохранить чек в Excel', default_name,
            'Книга Excel (*.xlsx)'
        )
        if not path:
            return
        if not path.lower().endswith('.xlsx'):
            path += '.xlsx'

        try:
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = 'Чек продажи'
            sheet.merge_cells('A1:D1')
            sheet['A1'] = 'Мебельный магазин · Чек продажи'
            sheet['A1'].font = Font(size=16, bold=True)
            sheet['A1'].alignment = Alignment(horizontal='center')
            sheet.merge_cells('A2:D2')
            sheet['A2'] = f'Номер чека: Ч-{receipt["id"]:04d}'
            created = receipt['created_at'].astimezone().strftime('%d.%m.%Y, %H:%M')
            sheet.merge_cells('A3:D3')
            sheet['A3'] = f'Дата и время: {created}'
            sheet.merge_cells('A4:D4')
            sheet['A4'] = f'Заказ: З-{receipt["id"]:04d} · Клиент: {receipt["customer"]}'
            sheet.merge_cells('A5:D5')
            sheet['A5'] = f'Продавец: {receipt["seller"]}'

            headers = ['Товар / артикул', 'Цена за ед.', 'Кол-во, шт.', 'Стоимость']
            for column, value in enumerate(headers, 1):
                cell = sheet.cell(row=7, column=column, value=value)
                cell.font = Font(bold=True, color='FFFFFF')
                cell.fill = PatternFill('solid', fgColor='344054')
                cell.alignment = Alignment(horizontal='center')

            for row, item in enumerate(receipt['items'], 8):
                sheet.cell(row, 1, f'{item["name"]} · {item["article"]}')
                sheet.cell(row, 2, float(item['unit_price']))
                sheet.cell(row, 3, item['quantity'])
                sheet.cell(row, 4, float(item['line_total']))
                sheet.cell(row, 2).number_format = '#,##0.00 "₽"'
                sheet.cell(row, 4).number_format = '#,##0.00 "₽"'

            last_row = 7 + len(receipt['items'])
            total_row = last_row + 2
            quantity = sum(item['quantity'] for item in receipt['items'])
            sheet.cell(total_row, 1, f'Итого · {quantity} шт.')
            sheet.cell(total_row, 4, float(receipt['total']))
            sheet.cell(total_row, 1).font = Font(bold=True, size=12)
            sheet.cell(total_row, 4).font = Font(bold=True, size=12)
            sheet.cell(total_row, 4).number_format = '#,##0.00 "₽"'

            thin_gray = Side(style='thin', color='D9DEE7')
            for row in sheet.iter_rows(min_row=7, max_row=last_row, min_col=1, max_col=4):
                for cell in row:
                    cell.border = Border(bottom=thin_gray)
                    if cell.row > 7:
                        cell.alignment = Alignment(vertical='center')
            widths = [42, 18, 15, 20]
            for column, width in enumerate(widths, 1):
                sheet.column_dimensions[get_column_letter(column)].width = width
            sheet.freeze_panes = 'A8'
            sheet.sheet_view.showGridLines = False
            workbook.save(path)
        except Exception as exc:
            QMessageBox.critical(self, 'Экспорт чека', f'Не удалось сохранить файл.\n{exc}')
            return

        QMessageBox.information(self, 'Экспорт чека', f'Чек сохранён в Excel:\n{path}')


class OrderPage(QWidget):
    saved = pyqtSignal(int)
    cancelled = pyqtSignal()

    def __init__(self, store):
        super().__init__()
        self.store = store
        self.user = None
        self.order_id = None
        self.basket = {}
        self.customer_id = None
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(16)
        root.addLayout(title('Оформление заказа', 'Новый заказ на продажу мебели'))
        self.number_label = label('Заказ № —', 'muted')
        root.addWidget(self.number_label)
        customer_box = QHBoxLayout()
        customer_box.addWidget(label('Клиент:', 'field'))
        self.customer_display = QLineEdit()
        self.customer_display.setReadOnly(True)
        customer_box.addWidget(self.customer_display, 3)
        self.pick_customer_btn = button('Выбрать клиента', 'primary')
        customer_box.addWidget(self.pick_customer_btn)
        self.phone = label('Телефон: —', 'muted')
        customer_box.addWidget(self.phone, 2)
        root.addWidget(card(customer_box))
        buttons = QHBoxLayout()
        buttons.addWidget(label('Список товаров', 'section'))
        buttons.addStretch(1)
        self.add_product_btn = button('Добавить товар', 'primary')
        self.remove_product_btn = button('Удалить товар', 'danger')
        self.history_btn = button('История заказов')
        buttons.addWidget(self.add_product_btn)
        buttons.addWidget(self.remove_product_btn)
        buttons.addWidget(self.history_btn)
        root.addLayout(buttons)
        body = QVBoxLayout()
        self.tbl = table(['Артикул', 'Наименование', 'Цена, ₽', 'Количество, шт.', 'Сумма, ₽'])
        body.addWidget(self.tbl, 1)
        self.empty = label('Добавьте товары в заказ.', 'muted')
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(self.empty)
        root.addWidget(card(body), 1)
        total_bar = QHBoxLayout()
        self.count = label('Количество позиций: 0')
        self.total = label('Итого: 0,00 ₽', 'section')
        total_bar.addWidget(self.count); total_bar.addStretch(1); total_bar.addWidget(self.total)
        root.addWidget(card(total_bar))
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.save_btn = button('Сохранить', 'primary')
        self.cancel_btn = button('Отмена')
        bottom.addWidget(self.save_btn); bottom.addWidget(self.cancel_btn)
        root.addLayout(bottom)
        self.pick_customer_btn.clicked.connect(self.pick_customer)
        self.add_product_btn.clicked.connect(self.pick_product)
        self.remove_product_btn.clicked.connect(self.remove_product)
        self.history_btn.clicked.connect(self.show_history)
        self.save_btn.clicked.connect(self.save)
        self.cancel_btn.clicked.connect(self.cancel)
        self.tbl.itemSelectionChanged.connect(self.update_buttons)

    def start_new(self, user):
        self.user = user
        self.customer_id = None
        self.basket = {}
        self.customer_display.clear()
        self.phone.setText('Телефон: —')
        self.order_id = self.store.next_order_number()
        self.number_label.setText(f'Заказ № {self.order_id} · {datetime.now():%d.%m.%Y}')
        self.refresh_items()

    def pick_customer(self):
        rows = self.store.all_customers()
        if not rows:
            QMessageBox.information(self, 'Клиенты', 'Сначала добавьте клиента в справочник.')
            return
        labels = [f'{r["full_name"]} · {r["phone"]} (код {r["id"]})' for r in rows]
        text, ok = QInputDialog.getItem(self, 'Выбор клиента', 'Клиент:', labels, 0, False)
        if ok and text:
            row = rows[labels.index(text)]
            self.customer_id = row['id']
            self.customer_display.setText(row['full_name'])
            self.phone.setText('Телефон: ' + row['phone'])

    def pick_product(self):
        rows = self.store.available_products()
        rows = [r for r in rows if r['id'] not in self.basket]
        if not rows:
            QMessageBox.information(self, 'Товары', 'Нет доступных товаров для добавления.')
            return
        labels = [f'{r["article"]} · {r["name"]} · {money(r["price"])} (остаток {r["stock"]})' for r in rows]
        text, ok = QInputDialog.getItem(self, 'Выбор товара', 'Товар:', labels, 0, False)
        if ok and text:
            row = rows[labels.index(text)]
            self.basket[row['id']] = 1
            self.refresh_items()

    def remove_product(self):
        pid = selected_id(self.tbl)
        if pid in self.basket:
            del self.basket[pid]
            self.refresh_items()

    def refresh_items(self):
        self.tbl.setRowCount(0)
        missing = []
        for pid, qty in self.basket.items():
            product = self.store.product(pid)
            if not product:
                missing.append(pid)
                continue
            row = self.tbl.rowCount()
            self.tbl.insertRow(row)
            values = [product['article'], product['name'], money(product['price']),
                      '', money(Decimal(str(product['price'])) * qty)]
            for col, value in enumerate(values):
                it = QTableWidgetItem(str(value))
                if col == 0:
                    it.setData(Qt.ItemDataRole.UserRole, pid)
                self.tbl.setItem(row, col, it)
            spin = QSpinBox()
            spin.setRange(1, max(1, product['stock']))
            spin.setValue(min(qty, max(1, product['stock'])))
            spin.setToolTip(f'Доступно на складе: {product["stock"]} шт.')
            spin.valueChanged.connect(lambda v, code=pid: self.change_quantity(code, v))
            self.tbl.setCellWidget(row, 3, spin)
        for pid in missing:
            del self.basket[pid]
        self.empty.setVisible(not self.basket)
        self.tbl.setVisible(bool(self.basket))
        self.recalculate()
        self.update_buttons()

    def change_quantity(self, pid, value):
        self.basket[pid] = value
        self.recalculate()

    def recalculate(self):
        total = Decimal('0')
        for row in range(self.tbl.rowCount()):
            it = self.tbl.item(row, 0)
            if not it:
                continue
            pid = it.data(Qt.ItemDataRole.UserRole)
            product = self.store.product(pid)
            if product:
                quantity = self.basket[pid]
                price = Decimal(str(product['price']))
                amount = price * quantity
                total += amount
                self.tbl.item(row, 4).setText(money(amount))
        self.count.setText(f'Количество позиций: {len(self.basket)}')
        self.total.setText('Итого: ' + money(total))

    def update_buttons(self):
        self.remove_product_btn.setEnabled(bool(selected_id(self.tbl)))

    def save(self):
        if self.order_id is None:
            return
        try:
            total = self.store.save_order(self.user, self.customer_id, self.basket, self.order_id)
        except (ValidationError, AccessDenied) as exc:
            QMessageBox.warning(self, 'Проверка заказа', str(exc))
            return
        except psycopg2.Error as exc:
            QMessageBox.critical(self, 'Ошибка PostgreSQL', str(exc))
            return
        saved_id = self.order_id
        self.order_id = None
        try:
            receipt = self.store.receipt(self.user, saved_id)
        except (ValidationError, AccessDenied, psycopg2.Error) as exc:
            QMessageBox.warning(self, 'Чек продажи',
                f'Заказ сохранён, но чек не удалось открыть.\n{exc}')
        else:
            ReceiptDialog(receipt, self).exec()
        self.saved.emit(saved_id)

    def cancel(self):
        if self.basket and QMessageBox.question(self, 'Отмена заказа',
                 'Отменить заказ без сохранения?') != QMessageBox.StandardButton.Yes:
            return
        self.cancelled.emit()

    def show_history(self):
        try:
            rows = self.store.history(self.user)
        except (ValidationError, AccessDenied, psycopg2.Error) as exc:
            QMessageBox.warning(self, 'История заказов', str(exc))
            return
        d = QDialog(self)
        d.setWindowTitle('История заказов')
        d.resize(960, 440)
        layout = QVBoxLayout(d)
        layout.addWidget(label('Последние 100 сохранённых заказов', 'section'))
        tbl = table(['Номер', 'Дата', 'Клиент', 'Товаров, шт.', 'Сумма', 'Оформил'])
        fill_table(tbl, rows, lambda r: (
            r['id'], r['created_at'].astimezone().strftime('%d.%m.%Y %H:%M'),
            r['customer'], r['quantity'], money(r['total']), r['created_by_login']))
        layout.addWidget(tbl)
        d.exec()


class RevenueCanvas(FigureCanvasQTAgg):
    def __init__(self):
        self.figure = Figure(figsize=(7, 2.4), dpi=90)
        super().__init__(self.figure)
        self.figure.patch.set_facecolor('white')
        self.ax = self.figure.add_subplot(111)
        self.setMinimumHeight(190)

    def show_rows(self, rows):
        self.ax.clear()
        self.ax.set_facecolor('white')
        if rows:
            dates = [r['day'].strftime('%d.%m') for r in rows]
            amounts = [float(r['revenue']) for r in rows]
            self.ax.plot(range(len(rows)), amounts, color='#09aeb5', marker='o', linewidth=2)
            step = max(1, (len(rows)+9)//10)
            positions = list(range(0, len(rows), step))
            self.ax.set_xticks(positions, [dates[i] for i in positions])
            self.ax.set_ylabel('Выручка, ₽')
            self.ax.grid(axis='y', color='#e9eef2')
        else:
            self.ax.text(0.5, 0.5, 'За выбранный период продаж нет',
                         ha='center', va='center', transform=self.ax.transAxes,
                         color='#8090a0')
            self.ax.set_xticks([]); self.ax.set_yticks([])
        self.figure.tight_layout(pad=1.4)
        self.draw()


class ReportsPage(QWidget):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.rows = None
        self.user = None
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(15)
        root.addLayout(title('Отчеты', 'Отчёты о продажах мебельного магазина'))
        filters = QHBoxLayout(); filters.setSpacing(12)
        self.from_date = QDateEdit(QDate.currentDate().addMonths(-1))
        self.to_date = QDateEdit(QDate.currentDate())
        for w in (self.from_date, self.to_date):
            w.setCalendarPopup(True)
            w.setDisplayFormat('dd.MM.yyyy')
        self.apply_btn = button('Применить', 'primary')
        self.export_btn = button('Экспорт')
        self.export_btn.setEnabled(False)
        filters.addWidget(label('Дата с:', 'field'))
        filters.addWidget(self.from_date)
        filters.addWidget(label('Дата по:', 'field'))
        filters.addWidget(self.to_date)
        filters.addWidget(self.apply_btn)
        filters.addStretch(1)
        filters.addWidget(self.export_btn)
        root.addWidget(card(filters))
        t_layout = QVBoxLayout()
        t_layout.addWidget(label('Таблица отчёта', 'section'))
        self.notice = label('Выберите период и нажмите «Применить», чтобы сформировать отчёт.', 'muted')
        t_layout.addWidget(self.notice)
        self.tbl = table(['Дата', 'Количество заказов', 'Количество товаров', 'Выручка'])
        t_layout.addWidget(self.tbl, 1)
        root.addWidget(card(t_layout), 3)
        chart_layout = QVBoxLayout()
        chart_layout.addWidget(label('Динамика выручки', 'section'))
        self.canvas = RevenueCanvas()
        chart_layout.addWidget(self.canvas, 1)
        root.addWidget(card(chart_layout), 2)
        self.canvas.show_rows([])
        self.apply_btn.clicked.connect(self.apply)
        self.export_btn.clicked.connect(self.export_csv)

    def reset(self):
        self.rows = None
        self.tbl.setRowCount(0)
        self.export_btn.setEnabled(False)
        self.notice.setText('Выберите период и нажмите «Применить», чтобы сформировать отчёт.')
        self.canvas.show_rows([])

    def apply(self):
        start = self.from_date.date().toPyDate()
        end = self.to_date.date().toPyDate()
        try:
            self.rows = self.store.report(self.user, start, end)
        except (ValidationError, AccessDenied) as exc:
            QMessageBox.warning(self, 'Неверный период', str(exc))
            return
        except psycopg2.Error as exc:
            QMessageBox.critical(self, 'Ошибка PostgreSQL', str(exc))
            return
        self.notice.setText('За выбранный период заказов нет.' if not self.rows else
                            f'Сформировано строк: {len(self.rows)}')
        fill_table(self.tbl, self.rows, lambda r: (
            r['day'].strftime('%d.%m.%Y'), r['orders'], r['products'], money(r['revenue'])), 'day')
        self.canvas.show_rows(self.rows)
        self.export_btn.setEnabled(True)

    def export_csv(self):
        if self.rows is None:
            QMessageBox.information(self, 'Отчёт', 'Сначала сформируйте отчёт.')
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Сохранить отчёт', 'otchet_prodazh.csv',
                                              'CSV-файлы (*.csv)')
        if not path:
            return
        try:
            with open(path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f, delimiter=';')
                writer.writerow(['Дата', 'Количество заказов', 'Количество товаров', 'Выручка, ₽'])
                for r in self.rows:
                    writer.writerow([r['day'].strftime('%d.%m.%Y'), r['orders'], r['products'],
                                     f'{r["revenue"]:.2f}'.replace('.', ',')])
        except OSError as exc:
            QMessageBox.critical(self, 'Ошибка экспорта', str(exc))
            return
        QMessageBox.information(self, 'Экспорт', 'Отчёт сохранён в CSV-файл.')
