"""Три формы-экрана; используются для добавления и изменения записей."""
from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame,
    QLabel, QLineEdit, QComboBox, QTextEdit, QDoubleSpinBox, QSpinBox,
    QPushButton, QScrollArea)
from ui.common import card, title, button, label


def field(caption, widget):
    wrap = QWidget()
    layout = QVBoxLayout(wrap)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(5)
    layout.addWidget(label(caption, 'field'))
    layout.addWidget(widget)
    return wrap


def edit(placeholder=''):
    w = QLineEdit()
    w.setPlaceholderText(placeholder)
    return w


def number(decimals=0, maximum=10000000):
    if decimals:
        w = QDoubleSpinBox()
        w.setDecimals(decimals)
        w.setSingleStep(1 if decimals == 1 else 100)
    else:
        w = QSpinBox()
    w.setRange(0, maximum)
    w.setButtonSymbols(w.ButtonSymbols.UpDownArrows)
    return w


class BaseForm(QWidget):
    saved = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.item_id = None
        self.out = QVBoxLayout(self)
        self.out.setContentsMargins(24, 24, 24, 24)
        self.out.setSpacing(18)
        self.title_line = label('', 'title')
        self.out.addWidget(self.title_line)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        self.sections = QVBoxLayout(container)
        self.sections.setContentsMargins(0, 0, 6, 0)
        self.sections.setSpacing(14)
        self.sections.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(container)
        self.out.addWidget(scroll, 1)
        footer = QHBoxLayout()
        footer.addWidget(label('* Обязательные поля', 'muted'))
        footer.addStretch(1)
        self.save_btn = button('Сохранить', 'primary')
        self.cancel_btn = button('Отмена')
        footer.addWidget(self.save_btn)
        footer.addWidget(self.cancel_btn)
        self.out.addLayout(footer)
        self.save_btn.clicked.connect(self.submit)
        self.cancel_btn.clicked.connect(self.cancelled.emit)
        self.save_callback = None

    def add_section(self, heading, grid):
        layout = QVBoxLayout()
        layout.setSpacing(14)
        layout.addWidget(label(heading, 'section'))
        layout.addLayout(grid)
        self.sections.addWidget(card(layout))

    def open_item(self, item=None):
        self.item_id = item['id'] if item else None
        self.title_line.setText(self.header_edit if item else self.header_add)
        self.save_btn.setText(self.save_edit if item else self.save_add)
        self.set_values(item or {})

    def submit(self):
        if self.save_callback:
            self.save_callback(self.get_values(), self.item_id)

    def get_values(self):
        raise NotImplementedError

    def set_values(self, item):
        raise NotImplementedError


class CustomerForm(BaseForm):
    header_add = 'Добавление клиента'
    header_edit = 'Редактирование клиента'
    save_add = 'Сохранить клиента'
    save_edit = 'Сохранить изменения'

    def __init__(self):
        super().__init__()
        self.full_name = edit('Фамилия Имя Отчество')
        self.phone = edit('+7 (999) 123-45-67')
        self.email = edit('name@example.com')
        self.address = edit('Город, улица, дом, квартира')
        self.comment = QTextEdit()
        self.comment.setFixedHeight(100)
        g = QGridLayout(); g.setSpacing(16)
        g.addWidget(field('ФИО *', self.full_name), 0, 0, 1, 2)
        g.addWidget(field('Телефон *', self.phone), 1, 0)
        g.addWidget(field('Электронная почта', self.email), 1, 1)
        g.addWidget(field('Адрес доставки', self.address), 2, 0, 1, 2)
        g.addWidget(field('Комментарий', self.comment), 3, 0, 1, 2)
        self.add_section('Контактная информация', g)

    def get_values(self):
        return dict(full_name=self.full_name.text(), phone=self.phone.text(),
                    email=self.email.text(), address=self.address.text(),
                    comment=self.comment.toPlainText())

    def set_values(self, d):
        for key in ('full_name', 'phone', 'email', 'address'):
            getattr(self, key).setText(d.get(key, ''))
        self.comment.setPlainText(d.get('comment', ''))


class EmployeeForm(BaseForm):
    header_add = 'Добавление сотрудника'
    header_edit = 'Редактирование сотрудника'
    save_add = 'Сохранить сотрудника'
    save_edit = 'Сохранить изменения'

    def __init__(self):
        super().__init__()
        self.full_name = edit('Фамилия Имя Отчество')
        self.position = edit('Например: менеджер по продажам')
        self.phone = edit('+7 (999) 123-45-67')
        self.email = edit('name@example.com')
        g = QGridLayout(); g.setSpacing(16)
        g.addWidget(field('ФИО *', self.full_name), 0, 0, 1, 2)
        g.addWidget(field('Должность *', self.position), 1, 0)
        g.addWidget(field('Телефон *', self.phone), 1, 1)
        g.addWidget(field('Электронная почта', self.email), 2, 0, 1, 2)
        self.add_section('Личные данные', g)
        self.login = edit('Логин латиницей')
        self.password = edit('Не менее 8 символов')
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.role = QComboBox()
        self.role.addItem('Менеджер по продажам', 'manager')
        self.role.addItem('Администратор', 'admin')
        a = QGridLayout(); a.setSpacing(16)
        a.addWidget(field('Логин *', self.login), 0, 0)
        a.addWidget(field('Роль в системе *', self.role), 0, 1)
        a.addWidget(field('Временный пароль *', self.password), 1, 0, 1, 2)
        a.addWidget(label('При первом входе сотрудник обязан сменить временный пароль.\n'
                          'При редактировании оставьте поле пустым, чтобы не менять пароль.', 'muted'), 2, 0, 1, 2)
        self.add_section('Доступ к системе', a)

    def get_values(self):
        return dict(full_name=self.full_name.text(), position=self.position.text(),
                    phone=self.phone.text(), email=self.email.text(),
                    login=self.login.text(), password=self.password.text(), role=self.role.currentData())

    def set_values(self, d):
        for k in ('full_name', 'position', 'phone', 'email', 'login'):
            getattr(self, k).setText(d.get(k, ''))
        self.password.clear()
        index = self.role.findData(d.get('role', 'manager'))
        self.role.setCurrentIndex(max(index, 0))


class ProductForm(BaseForm):
    header_add = 'Добавление товара'
    header_edit = 'Редактирование товара'
    save_add = 'Сохранить товар'
    save_edit = 'Сохранить изменения'

    def __init__(self):
        super().__init__()
        self.name = edit('Наименование мебели')
        self.article = edit('Артикул')
        self.category = QComboBox()
        self.category.setEditable(True)
        self.category.addItems(['Диваны', 'Столы', 'Шкафы', 'Кресла', 'Кровати', 'Стулья', 'Комоды', 'Другое'])
        self.material = edit('Материал')
        self.width_cm = number(1, 10000)
        self.depth_cm = number(1, 10000)
        self.height_cm = number(1, 10000)
        self.price = number(2, 1000000000)
        self.price.setSuffix(' ₽')
        self.stock = number(0, 1000000)
        self.description = QTextEdit()
        self.description.setFixedHeight(105)
        g = QGridLayout(); g.setSpacing(16)
        g.addWidget(field('Наименование *', self.name), 0, 0)
        g.addWidget(field('Артикул *', self.article), 0, 1)
        g.addWidget(field('Категория *', self.category), 1, 0)
        g.addWidget(field('Материал', self.material), 1, 1)
        size = QHBoxLayout(); size.setSpacing(16)
        size.addWidget(field('Ширина, см', self.width_cm))
        size.addWidget(field('Глубина, см', self.depth_cm))
        size.addWidget(field('Высота, см', self.height_cm))
        g.addLayout(size, 2, 0, 1, 2)
        g.addWidget(field('Цена, ₽ *', self.price), 3, 0)
        g.addWidget(field('Остаток, шт. *', self.stock), 3, 1)
        g.addWidget(field('Описание', self.description), 4, 0, 1, 2)
        self.add_section('Основные сведения', g)

    def get_values(self):
        return dict(name=self.name.text(), article=self.article.text(),
                    category=self.category.currentText(), material=self.material.text(),
                    width_cm=self.width_cm.value(), depth_cm=self.depth_cm.value(),
                    height_cm=self.height_cm.value(), price=self.price.value(),
                    stock=self.stock.value(), description=self.description.toPlainText())

    def set_values(self, d):
        self.name.setText(d.get('name', ''))
        self.article.setText(d.get('article', ''))
        self.category.setCurrentText(d.get('category', 'Диваны'))
        self.material.setText(d.get('material', ''))

        for k in ('width_cm', 'depth_cm', 'height_cm', 'price'):
            getattr(self, k).setValue(float(d.get(k, 0)))

        self.stock.setValue(int(d.get('stock', 0)))

        self.description.setPlainText(d.get('description', ''))
