"""Главное окно, маршрутизация 9 экранов и связь UI с PostgreSQL."""
from pathlib import Path
import psycopg2
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QFrame, QStackedWidget, QMessageBox, QCheckBox,
    QDialog, QFormLayout, QLineEdit, QDialogButtonBox)
from ui.common import label, button
from ui.screens import LoginPage, CatalogPage, DirectoryPage, OrderPage, ReportsPage
from ui.forms import CustomerForm, EmployeeForm, ProductForm
from db import transaction, audit
from security import login_user, change_password, ValidationError, AccessDenied, require


class PasswordDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Смена временного пароля')
        self.setMinimumWidth(390)
        layout = QVBoxLayout(self)
        intro = label('Необходимо изменить временный пароль перед началом работы.', 'muted')
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QFormLayout()
        self.old = QLineEdit(); self.new = QLineEdit(); self.confirm = QLineEdit()
        for w in (self.old, self.new, self.confirm):
            w.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow('Временный пароль:', self.old)
        form.addRow('Новый пароль:', self.new)
        form.addRow('Повтор нового пароля:', self.confirm)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Сменить пароль')
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('Отмена')
        layout.addWidget(buttons)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)


class MainWindow(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.user = None
        self.setWindowTitle('Мебельный магазин — информационная система')
        self.resize(1440, 900)
        self.setMinimumSize(980, 650)
        self.root = QStackedWidget()
        self.setCentralWidget(self.root)
        self.login_page = LoginPage()
        self.login_page.loginRequested.connect(lambda login, passwd:
                                              self.safe(lambda: self.sign_in(login, passwd)))
        self.root.addWidget(self.login_page)
        self.shell = QWidget()
        self.root.addWidget(self.shell)
        outside = QVBoxLayout(self.shell)
        outside.setContentsMargins(0, 0, 0, 0)
        outside.setSpacing(0)
        top = QFrame(); top.setObjectName('topbar')
        top_row = QHBoxLayout(top)
        top_row.setContentsMargins(20, 10, 20, 10)
        top_row.setSpacing(20)
        top_row.addWidget(label('Мебельный магазин', 'logo'))
        top_row.addStretch(1)
        top_row.addWidget(label('Информационная система мебельного магазина', 'section'))
        top_row.addStretch(1)
        self.username = label('', 'muted')
        top_row.addWidget(self.username)
        logout_btn = button('Выход')
        logout_btn.clicked.connect(lambda: self.safe(self.sign_out))
        top_row.addWidget(logout_btn)
        outside.addWidget(top)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        side = QFrame(); side.setObjectName('sidebar')
        side.setFixedWidth(225)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 20, 14, 20)
        sl.setSpacing(9)
        sl.addWidget(label('Разделы', 'sideTitle'))
        self.nav_buttons = []
        names = ('Каталог товаров', 'Оформление заказа', 'Клиенты', 'Сотрудники', 'Отчеты')
        for index, name in enumerate(names):
            btn = button(name)
            btn.setProperty('navIndex', index)
            btn.clicked.connect(lambda checked=False, n=index:
                                self.safe(lambda: self.navigate(n)))
            self.nav_buttons.append(btn)
            sl.addWidget(btn)
        sl.addStretch(1)
        self.demo_checkbox = QCheckBox('Демонстрационные данные')
        self.demo_checkbox.setToolTip('Добавить или удалить только демонстрационные записи')
        self.demo_checkbox.toggled.connect(lambda checked:
                                           self.safe(lambda: self.toggle_demo(checked)))
        sl.addWidget(self.demo_checkbox)
        body.addWidget(side)
        self.pages = QStackedWidget()
        self.catalog = CatalogPage(store)
        self.order = OrderPage(store)
        self.clients = DirectoryPage(store, 'customers')
        self.staff = DirectoryPage(store, 'employees')
        self.reports = ReportsPage(store)
        self.client_form = CustomerForm()
        self.employee_form = EmployeeForm()
        self.product_form = ProductForm()
        self.views = [self.catalog, self.order, self.clients, self.staff, self.reports,
                      self.client_form, self.employee_form, self.product_form]
        for view in self.views:
            self.pages.addWidget(view)
        body.addWidget(self.pages, 1)
        outside.addLayout(body, 1)
        self.statusBar().showMessage('Система готова к авторизации')
        self.catalog.addRequested.connect(lambda: self.safe(lambda: self.open_form('products')))
        self.catalog.editRequested.connect(lambda item_id:
                                           self.safe(lambda: self.open_form('products', item_id)))
        self.catalog.deleteRequested.connect(lambda item_id:
                                             self.safe(lambda: self.delete_item('products', item_id)))
        self.clients.addRequested.connect(lambda: self.safe(lambda: self.open_form('customers')))
        self.clients.editRequested.connect(lambda item_id:
                                           self.safe(lambda: self.open_form('customers', item_id)))
        self.clients.deleteRequested.connect(lambda item_id:
                                             self.safe(lambda: self.delete_item('customers', item_id)))
        self.staff.addRequested.connect(lambda: self.safe(lambda: self.open_form('employees')))
        self.staff.editRequested.connect(lambda item_id:
                                         self.safe(lambda: self.open_form('employees', item_id)))
        self.staff.deleteRequested.connect(lambda item_id:
                                           self.safe(lambda: self.delete_item('employees', item_id)))
        self.order.saved.connect(lambda order_id: self.safe(lambda: self.order_saved(order_id)))
        self.order.cancelled.connect(lambda: self.safe(lambda: self.navigate(0)))
        self.client_form.cancelled.connect(lambda: self.safe(lambda: self.navigate(2)))
        self.employee_form.cancelled.connect(lambda: self.safe(lambda: self.navigate(3)))
        self.product_form.cancelled.connect(lambda: self.safe(lambda: self.navigate(0)))
        self.client_form.save_callback = (
            lambda data, item_id: self.safe(lambda: self.save_form('customers', data, item_id)))
        self.employee_form.save_callback = (
            lambda data, item_id: self.safe(lambda: self.save_form('employees', data, item_id)))
        self.product_form.save_callback = (
            lambda data, item_id: self.safe(lambda: self.save_form('products', data, item_id)))

    def safe(self, fn):
        try:
            return fn()
        except (ValidationError, AccessDenied) as exc:
            QMessageBox.warning(self, 'Проверка данных', str(exc))
        except psycopg2.Error as exc:
            QMessageBox.critical(self, 'Ошибка PostgreSQL',
                f'Не удалось выполнить операцию с базой данных.\n{exc.diag.message_primary or str(exc)}')
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, 'Ошибка', str(exc))

    def sign_in(self, login, password):
        user = login_user(login, password)
        if not user:
            self.login_page.password.clear()
            QMessageBox.warning(self, 'Авторизация', 'Неверный логин или пароль.')
            return
        if user['must_change_password']:
            if not self.force_password_change(user, password):
                self.login_page.reset()
                return
        self.user = user
        role_name = 'Администратор' if user['role'] == 'admin' else 'Менеджер'
        self.username.setText(f'{user["name"]} · {role_name}')
        for view in (self.catalog, self.clients, self.staff):
            view.set_role(user)
        self.nav_buttons[3].setVisible(user['role'] == 'admin')
        self.nav_buttons[3].setEnabled(user['role'] == 'admin')
        self.nav_buttons[4].setEnabled(user['role'] == 'admin')
        self.reports.user = user
        self.demo_checkbox.setVisible(user['role'] == 'admin')
        self.demo_checkbox.blockSignals(True)
        self.demo_checkbox.setChecked(self.store.demo_enabled())
        self.demo_checkbox.blockSignals(False)
        self.root.setCurrentIndex(1)
        self.navigate(0)
        self.statusBar().showMessage(f'Выполнен вход: {user["login"]}')
        self.login_page.reset()

    def force_password_change(self, user, temporary_password):
        dialog = PasswordDialog(self)
        while True:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False
            new = dialog.new.text()
            if new != dialog.confirm.text():
                QMessageBox.warning(dialog, 'Пароль', 'Новые пароли не совпадают.')
                continue
            try:
                change_password(user, dialog.old.text(), new)
                QMessageBox.information(dialog, 'Пароль изменён',
                                        'Новый пароль сохранён. Теперь можно работать.')
                return True
            except ValidationError as exc:
                QMessageBox.warning(dialog, 'Пароль', str(exc))

    def sign_out(self):
        if not self.user:
            return
        with transaction() as cur:
            audit(cur, self.user['login'], 'LOGOUT', 'Выход из приложения')
        self.user = None
        # При смене аккаунта не оставляем данные сотрудников от прошлой сессии.
        self.staff.tbl.setRowCount(0)
        self.staff.set_role(None)
        self.root.setCurrentIndex(0)
        self.login_page.reset()
        self.statusBar().showMessage('Выход выполнен')

    def set_nav(self, section):
        for n, btn in enumerate(self.nav_buttons):
            btn.setProperty('active', 'true' if n == section else 'false')
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.update()

    def navigate(self, section):
        if not self.user:
            return
        if section == 3:
            require(self.user, 'admin', 'Просмотр раздела сотрудников')
        if section == 4 and self.user['role'] != 'admin':
            raise AccessDenied('Отчёты доступны только администратору.')
        self.set_nav(section)
        if section == 0:
            self.catalog.refresh()
        elif section == 1:
            self.order.start_new(self.user)
        elif section == 2:
            self.clients.refresh()
        elif section == 3:
            self.staff.refresh()
        elif section == 4 and self.reports.rows is None:
            self.reports.reset()
        self.pages.setCurrentIndex(section)
        self.statusBar().showMessage('Раздел: ' + self.nav_buttons[section].text())

    def open_form(self, kind, item_id=None):
        if not self.user or self.user['role'] != 'admin':
            raise AccessDenied('Изменять справочники может только администратор.')
        entries = {
            'products': (self.product_form, self.store.product, 7, 0),
            'customers': (self.client_form, self.store.customer, 5, 2),
            'employees': (self.employee_form,
                          lambda item_id: self.store.employee(self.user, item_id), 6, 3),
        }
        form, getter, screen, menu = entries[kind]
        item = getter(item_id) if item_id is not None else None
        if item_id is not None and not item:
            raise ValidationError('Запись уже удалена.')
        form.open_item(item)
        self.pages.setCurrentIndex(screen)
        self.set_nav(menu)
        self.statusBar().showMessage('Редактирование записи' if item_id else 'Создание записи')

    def save_form(self, kind, values, item_id):
        actions = {'products': (self.store.save_product, 0),
                   'customers': (self.store.save_customer, 2),
                   'employees': (self.store.save_employee, 3)}
        method, section = actions[kind]
        method(self.user, values, item_id)
        self.navigate(section)
        self.statusBar().showMessage('Изменения сохранены в PostgreSQL')

    def delete_item(self, kind, item_id):
        if QMessageBox.question(self, 'Подтверждение удаления',
                'Удалить выбранную запись? Это действие нельзя отменить.',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        actions = {'products': (self.store.delete_product, 0),
                   'customers': (self.store.delete_customer, 2),
                   'employees': (self.store.delete_employee, 3)}
        method, section = actions[kind]
        method(self.user, item_id)
        self.navigate(section)
        self.statusBar().showMessage('Запись удалена')

    def order_saved(self, order_id):
        self.navigate(0)
        self.statusBar().showMessage(f'Заказ № {order_id} сохранён; остатки обновлены')

    def toggle_demo(self, checked):
        if not self.user:
            return
        if not checked:
            ok = QMessageBox.question(self, 'Удаление демонстрационных данных',
                'Удалить демонстрационные товары, клиентов и демонстрационные продажи?\n'
                'Обычные записи не затрагиваются.',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if ok != QMessageBox.StandardButton.Yes:
                self.demo_checkbox.blockSignals(True)
                self.demo_checkbox.setChecked(True)
                self.demo_checkbox.blockSignals(False)
                return
        try:
            self.store.set_demo(self.user, checked)
        except Exception:
            self.demo_checkbox.blockSignals(True)
            self.demo_checkbox.setChecked(self.store.demo_enabled())
            self.demo_checkbox.blockSignals(False)
            raise
        self.catalog.refresh()
        self.clients.refresh()
        self.staff.refresh()
        self.reports.reset()
        self.statusBar().showMessage('Демонстрационные данные включены' if checked else
                                     'Демонстрационные данные удалены')
