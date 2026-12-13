"""Все операции с таблицами мебельного магазина и проверки на уровне приложения."""
from datetime import datetime, timedelta
from decimal import Decimal
from db import transaction, one, read, audit
from security import ValidationError, require, require_any, check_text, check_email, check_phone, password_hash

PAGE_SIZE = 12


def money(value):
    return f'{Decimal(str(value)):,.2f}'.replace(',', ' ').replace('.', ',') + ' ₽'


def as_page(rows, page, per_page=PAGE_SIZE):
    return max(1, (rows + per_page - 1) // per_page)


def lookup_id(cur, table, name):
    """Возвращает ID значения из справочника, добавляя его при необходимости."""
    allowed = {'categories', 'materials', 'positions'}
    if table not in allowed:
        raise ValueError('Недопустимый справочник.')
    name = name.strip()
    if not name:
        name = 'Не указан'
    cur.execute(
        f'INSERT INTO {table}(name) VALUES (%s) '
        'ON CONFLICT (name) DO UPDATE SET name=EXCLUDED.name RETURNING id',
        (name,)
    )
    return cur.fetchone()['id']


PRODUCT_FROM = """ FROM products p
    JOIN categories c ON c.id=p.category_id
    JOIN materials m ON m.id=p.material_id """
PRODUCT_FIELDS = "p.*, c.name AS category, m.name AS material"
CUSTOMER_NAME = 'c.full_name'


class Store:
    def __init__(self):
        with transaction() as cur:
            cur.execute('SELECT 1 FROM employees LIMIT 1')

    def categories(self):
        return [r['category'] for r in read('SELECT name AS category FROM categories ORDER BY name')]

    def products(self, category='', availability='', query='', page=1, limit=PAGE_SIZE):
        sql = PRODUCT_FROM + ' WHERE TRUE'
        args = []
        if category:
            sql += ' AND c.name = %s'; args.append(category)
        if availability == 'available':
            sql += ' AND p.stock > 0'
        elif availability == 'empty':
            sql += ' AND p.stock = 0'
        if query.strip():
            sql += ' AND (p.name ILIKE %s OR p.article ILIKE %s)'
            args += [f'%{query.strip()}%', f'%{query.strip()}%']
        with transaction() as cur:
            cur.execute('SELECT count(*) AS total' + sql, args)
            total = cur.fetchone()['total']
            cur.execute('SELECT ' + PRODUCT_FIELDS + sql +
                        ' ORDER BY p.id DESC LIMIT %s OFFSET %s',
                        args + [limit, (max(page, 1) - 1) * limit])
            return [dict(r) for r in cur.fetchall()], total

    def available_products(self):
        return read('SELECT ' + PRODUCT_FIELDS + PRODUCT_FROM +
                    ' WHERE p.stock > 0 ORDER BY p.name, p.id')

    def product(self, item_id):
        return one('SELECT ' + PRODUCT_FIELDS + PRODUCT_FROM +
                   ' WHERE p.id = %s', (item_id,))

    def save_product(self, user, data, item_id=None):
        require(user, 'admin', 'Сохранение товара')
        article = check_text(data['article'], 'Артикул')
        name = check_text(data['name'], 'Наименование')
        category = check_text(data['category'], 'Категория')
        material = data['material'].strip() or 'Не указан'
        price = Decimal(str(data['price']))
        if not price.is_finite() or price <= 0 or price > Decimal('9999999999.99'):
            raise ValidationError('Цена должна быть больше нуля.')
        stock = int(data['stock'])
        if stock < 0:
            raise ValidationError('Остаток не может быть отрицательным.')
        sizes = [Decimal(str(data[k])) for k in ('width_cm', 'depth_cm', 'height_cm')]
        if any(not x.is_finite() or x < 0 for x in sizes):
            raise ValidationError('Размеры не могут быть отрицательными.')
        description = data['description'].strip()
        with transaction() as cur:
            cur.execute('SELECT id FROM products WHERE lower(article)=lower(%s) AND id IS DISTINCT FROM %s',
                        (article, item_id))
            if cur.fetchone():
                raise ValidationError('Товар с таким артикулом уже существует.')
            category_id = lookup_id(cur, 'categories', category)
            material_id = lookup_id(cur, 'materials', material)
            if item_id:
                cur.execute('''UPDATE products SET article=%s, name=%s, category_id=%s,
                    material_id=%s, width_cm=%s, depth_cm=%s, height_cm=%s, price=%s,
                    stock=%s, description=%s WHERE id=%s RETURNING id''',
                    (article, name, category_id, material_id, *sizes, price, stock, description, item_id))
                if not cur.fetchone():
                    raise ValidationError('Товар не найден.')
                action = 'PRODUCT_UPDATED'
            else:
                cur.execute('''INSERT INTO products(article, name, category_id, material_id,
                    width_cm, depth_cm, height_cm, price, stock, description)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id''',
                    (article, name, category_id, material_id, *sizes, price, stock, description))
                item_id = cur.fetchone()['id']
                action = 'PRODUCT_CREATED'
            audit(cur, user['login'], action, f'id={item_id}; артикул={article}')
        return item_id

    def delete_product(self, user, item_id):
        require(user, 'admin', 'Удаление товара')
        with transaction() as cur:
            cur.execute('SELECT article FROM products WHERE id=%s', (item_id,))
            row = cur.fetchone()
            if not row:
                return
            cur.execute('SELECT 1 FROM order_items WHERE product_id=%s LIMIT 1', (item_id,))
            if cur.fetchone():
                raise ValidationError('Нельзя удалить товар, который присутствует в сохранённых заказах.')
            cur.execute('DELETE FROM products WHERE id=%s', (item_id,))
            audit(cur, user['login'], 'PRODUCT_DELETED', f'id={item_id}; артикул={row["article"]}')

    def customers(self, query='', page=1, limit=PAGE_SIZE):
        clause = ''
        args = []
        if query.strip():
            clause = ' WHERE c.full_name ILIKE %s OR c.phone ILIKE %s'
            args = [f'%{query.strip()}%'] * 2
        with transaction() as cur:
            cur.execute('SELECT count(*) AS total FROM customers c' + clause, args)
            total = cur.fetchone()['total']
            cur.execute('''SELECT c.*, count(o.id) AS orders_count FROM customers c
                LEFT JOIN orders o ON o.customer_id = c.id''' + clause + '''
                GROUP BY c.id ORDER BY c.id DESC LIMIT %s OFFSET %s''',
                args + [limit, (max(page, 1)-1)*limit])
            return [dict(r) for r in cur.fetchall()], total

    def all_customers(self):
        return read('''SELECT id, full_name, phone
            FROM customers ORDER BY full_name, id''')

    def customer(self, item_id):
        return one('SELECT * FROM customers WHERE id=%s', (item_id,))

    def save_customer(self, user, data, item_id=None):
        require(user, 'admin', 'Сохранение клиента')
        full_name = check_text(data['full_name'], 'ФИО')
        phone = check_phone(data['phone'])
        email = check_email(data['email'])
        vals = (full_name, phone, email, data['address'].strip(), data['comment'].strip())
        with transaction() as cur:
            if item_id:
                cur.execute('''UPDATE customers SET full_name=%s, phone=%s, email=%s,
                    address=%s, comment=%s WHERE id=%s RETURNING id''', vals + (item_id,))
                if not cur.fetchone():
                    raise ValidationError('Клиент не найден.')
                action = 'CUSTOMER_UPDATED'
            else:
                cur.execute('''INSERT INTO customers(full_name, phone, email, address, comment)
                    VALUES (%s,%s,%s,%s,%s) RETURNING id''', vals)
                item_id = cur.fetchone()['id']; action = 'CUSTOMER_CREATED'
            audit(cur, user['login'], action, f'id={item_id}; {full_name}')
        return item_id

    def delete_customer(self, user, item_id):
        require(user, 'admin', 'Удаление клиента')
        with transaction() as cur:
            cur.execute('SELECT 1 FROM orders WHERE customer_id=%s LIMIT 1', (item_id,))
            if cur.fetchone():
                raise ValidationError('Нельзя удалить клиента, у которого есть сохранённые заказы.')
            cur.execute('DELETE FROM customers WHERE id=%s', (item_id,))
            if cur.rowcount:
                audit(cur, user['login'], 'CUSTOMER_DELETED', f'id={item_id}')

    def employees(self, user, query='', page=1, limit=PAGE_SIZE):
        require(user, 'admin', 'Просмотр списка сотрудников')
        clause = ' WHERE TRUE'; args = []
        if query.strip():
            clause += ' AND (e.full_name ILIKE %s OR p.name ILIKE %s OR e.phone ILIKE %s)'
            args.extend([f'%{query.strip()}%']*3)
        with transaction() as cur:
            base = ''' FROM employees e JOIN positions p ON p.id=e.position_id
                JOIN roles r ON r.id=e.role_id '''
            cur.execute('SELECT count(*) AS total' + base + clause, args)
            total = cur.fetchone()['total']
            cur.execute('''SELECT e.id, e.full_name, p.name AS position, e.phone, e.email,
                e.login, r.code AS role, e.must_change_password, e.active''' + base + clause +
                ' ORDER BY e.id DESC LIMIT %s OFFSET %s', args + [limit, (max(page, 1)-1)*limit])
            return [dict(r) for r in cur.fetchall()], total

    def employee(self, user, item_id):
        require(user, 'admin', 'Просмотр данных сотрудника')
        return one('''SELECT e.id, e.full_name, p.name AS position, e.phone, e.email,
            e.login, r.code AS role, e.active, e.must_change_password
            FROM employees e JOIN positions p ON p.id=e.position_id
            JOIN roles r ON r.id=e.role_id WHERE e.id=%s''', (item_id,))

    def save_employee(self, user, data, item_id=None):
        require(user, 'admin', 'Сохранение сотрудника')
        full_name = check_text(data['full_name'], 'ФИО')
        position = check_text(data['position'], 'Должность')
        phone = check_phone(data['phone'])
        email = check_email(data['email'])
        login = check_text(data['login'], 'Логин')
        if len(login) > 80 or not login.isascii() or not __import__('re').fullmatch(r'[a-zA-Z0-9_.-]+', login):
            raise ValidationError('Логин: латинские буквы, цифры, точка, дефис или подчёркивание.')
        role = data['role']
        if role not in ('admin', 'manager'):
            raise ValidationError('Выберите роль сотрудника.')
        if item_id == user['id'] and role != 'admin':
            raise ValidationError('Нельзя снять с себя роль администратора.')
        pwd = data.get('password', '')
        if not item_id and not pwd:
            raise ValidationError('Заполните временный пароль.')
        hashed = password_hash(pwd) if pwd else None
        with transaction() as cur:
            position_id = lookup_id(cur, 'positions', position)
            cur.execute('SELECT id FROM roles WHERE code=%s', (role,))
            role_row = cur.fetchone()
            if not role_row:
                raise ValidationError('Выбранная роль не найдена в справочнике.')
            role_id = role_row['id']
            cur.execute('''SELECT id FROM employees WHERE lower(login)=lower(%s)
                AND id IS DISTINCT FROM %s''', (login, item_id))
            if cur.fetchone():
                raise ValidationError('Такой логин уже занят.')
            if item_id:
                if hashed:
                    cur.execute('''UPDATE employees SET full_name=%s, position_id=%s, phone=%s,
                        email=%s, login=%s, role_id=%s, password_hash=%s,
                        must_change_password=TRUE WHERE id=%s RETURNING id''',
                        (full_name, position_id, phone, email, login, role_id, hashed, item_id))
                else:
                    cur.execute('''UPDATE employees SET full_name=%s, position_id=%s, phone=%s,
                        email=%s, login=%s, role_id=%s WHERE id=%s RETURNING id''',
                        (full_name, position_id, phone, email, login, role_id, item_id))
                if not cur.fetchone():
                    raise ValidationError('Сотрудник не найден.')
                action = 'EMPLOYEE_UPDATED'
            else:
                cur.execute('''INSERT INTO employees(full_name, position_id, phone, email,
                    login, role_id, password_hash, must_change_password)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,TRUE) RETURNING id''',
                    (full_name, position_id, phone, email, login, role_id, hashed))
                item_id = cur.fetchone()['id']; action = 'EMPLOYEE_CREATED'
            audit(cur, user['login'], action, f'id={item_id}; логин={login}; роль={role}')
        return item_id

    def delete_employee(self, user, item_id):
        require(user, 'admin', 'Удаление сотрудника')
        if user['id'] == item_id:
            raise ValidationError('Нельзя удалить собственную учётную запись.')
        with transaction() as cur:
            cur.execute('''SELECT r.code AS role FROM employees e
                JOIN roles r ON r.id=e.role_id WHERE e.id=%s''', (item_id,))
            row = cur.fetchone()
            if not row:
                return
            if row['role'] == 'admin':
                cur.execute('''SELECT count(*) AS n FROM employees e
                    JOIN roles r ON r.id=e.role_id WHERE r.code='admin' AND e.active=TRUE''')
                if cur.fetchone()['n'] <= 1:
                    raise ValidationError('Нельзя удалить последнего администратора.')
            cur.execute('DELETE FROM employees WHERE id=%s', (item_id,))
            audit(cur, user['login'], 'EMPLOYEE_DELETED', f'id={item_id}')

    def next_order_number(self):
        with transaction() as cur:
            cur.execute("SELECT nextval(pg_get_serial_sequence('orders', 'id')) AS n")
            return cur.fetchone()['n']

    def save_order(self, user, customer_id, basket, order_id):
        require_any(user, ('admin', 'manager'), 'Оформление заказа')
        if not customer_id:
            raise ValidationError('Выберите клиента.')
        if not basket:
            raise ValidationError('Добавьте хотя бы один товар.')
        try:
            quantities = {int(pid): int(qty) for pid, qty in basket.items()}
        except (ValueError, TypeError):
            raise ValidationError('Количество товаров задано неверно.')
        if any(q <= 0 for q in quantities.values()):
            raise ValidationError('Количество каждого товара должно быть больше нуля.')
        with transaction() as cur:
            cur.execute('SELECT id FROM customers WHERE id=%s', (customer_id,))
            if not cur.fetchone():
                raise ValidationError('Выбранный клиент не найден.')
            cur.execute('SELECT id FROM orders WHERE id=%s', (order_id,))
            if cur.fetchone():
                raise ValidationError('Этот номер заказа уже использован.')
            prices = {}
            for pid in sorted(quantities):
                cur.execute('''SELECT p.id, p.name, p.stock, p.price
                    FROM products p WHERE p.id=%s FOR UPDATE''', (pid,))
                product = cur.fetchone()
                if not product:
                    raise ValidationError(f'Товар с кодом {pid} больше не существует.')
                if product['stock'] < quantities[pid]:
                    raise ValidationError(f'Недостаточно товара «{product["name"]}»: доступно {product["stock"]} шт.')
                prices[pid] = product['price']
            total = sum((prices[pid] * qty for pid, qty in quantities.items()), Decimal('0.00'))
            cur.execute('INSERT INTO orders(id, customer_id, employee_id) VALUES (%s,%s,%s)',
                        (order_id, customer_id, user['id']))
            for pid, qty in quantities.items():
                cur.execute('''INSERT INTO order_items(order_id, product_id, quantity, unit_price)
                    VALUES (%s,%s,%s,%s)''', (order_id, pid, qty, prices[pid]))
                cur.execute('UPDATE products SET stock=stock-%s WHERE id=%s', (qty, pid))
            audit(cur, user['login'], 'ORDER_CREATED',
                  f'№{order_id}; сумма {total}; позиций {len(quantities)}',
                  employee_id=user['id'], order_id=order_id)
        return total

    def receipt(self, user, order_id):
        require_any(user, ('admin', 'manager'), 'Просмотр чека')
        order = one(f'''SELECT o.id, o.created_at,
            COALESCE(SUM(oi.quantity * oi.unit_price), 0)::NUMERIC(14,2) AS total,
            creator.username AS created_by_login,
            {CUSTOMER_NAME} AS customer, c.phone AS customer_phone,
            COALESCE(e.full_name, creator.username, e.login, 'Неизвестно') AS seller
            FROM orders o JOIN customers c ON c.id=o.customer_id
            LEFT JOIN employees e ON e.id=o.employee_id
            LEFT JOIN LATERAL (
                SELECT al.username FROM audit_log al
                WHERE al.order_id=o.id AND al.action='ORDER_CREATED'
                ORDER BY al.event_time LIMIT 1
            ) creator ON TRUE
            LEFT JOIN order_items oi ON oi.order_id=o.id
            WHERE o.id=%s
            GROUP BY o.id, c.full_name, c.phone,
                e.full_name, e.login, creator.username''', (order_id,))
        if not order:
            raise ValidationError('Сохранённый заказ не найден.')
        items = read('''SELECT p.article, p.name, oi.quantity, oi.unit_price,
            (oi.quantity * oi.unit_price)::NUMERIC(14,2) AS line_total
            FROM order_items oi JOIN products p ON p.id=oi.product_id
            WHERE oi.order_id=%s ORDER BY oi.id''', (order_id,))
        order['items'] = items
        return order

    def history(self, user):
        require_any(user, ('admin', 'manager'), 'История заказов')
        return read(f'''SELECT o.id, o.created_at, {CUSTOMER_NAME} AS customer,
            COALESCE(SUM(oi.quantity * oi.unit_price), 0)::NUMERIC(14,2) AS total,
            COALESCE(creator.username, e.login, '') AS created_by_login,
            COALESCE(SUM(oi.quantity), 0)::INTEGER AS quantity
            FROM orders o JOIN customers c ON c.id=o.customer_id
            LEFT JOIN employees e ON e.id=o.employee_id
            LEFT JOIN LATERAL (
                SELECT al.username FROM audit_log al
                WHERE al.order_id=o.id AND al.action='ORDER_CREATED'
                ORDER BY al.event_time LIMIT 1
            ) creator ON TRUE
            LEFT JOIN order_items oi ON oi.order_id=o.id
            GROUP BY o.id, c.full_name, e.login, creator.username
            ORDER BY o.id DESC LIMIT 100''')

    def report(self, user, date_from, date_to):
        require(user, 'admin', 'Просмотр отчёта')
        if date_from > date_to:
            raise ValidationError('Дата начала не должна быть позже даты окончания.')
        return read('''SELECT (o.created_at::date) AS day,
            count(DISTINCT o.id) AS orders,
            coalesce(sum(oi.quantity), 0) AS products,
            coalesce(sum(oi.quantity * oi.unit_price), 0)::NUMERIC(14,2) AS revenue
            FROM orders o JOIN order_items oi ON oi.order_id=o.id
            WHERE o.created_at::date BETWEEN %s AND %s
            GROUP BY o.created_at::date ORDER BY day''', (date_from, date_to))

    def demo_enabled(self):
        return bool(one('SELECT exists(SELECT 1 FROM products WHERE is_demo=TRUE) AS enabled')['enabled'])

    def set_demo(self, user, enabled):
        require(user, 'admin', 'Переключение демонстрационных данных')
        with transaction() as cur:
            cur.execute('SELECT exists(SELECT 1 FROM products WHERE is_demo=TRUE) AS enabled')
            currently = cur.fetchone()['enabled']
            if enabled == currently:
                return
            if enabled:
                items = [
                    ('DEMO-001', 'Диван «Комфорт»', 'Диваны', 'Ткань', 210, 95, 85, '42990.00', 12),
                    ('DEMO-002', 'Стол «Лофт»', 'Столы', 'Массив дерева', 140, 80, 75, '18990.00', 8),
                    ('DEMO-003', 'Шкаф «Сканди»', 'Шкафы', 'ЛДСП', 180, 60, 220, '32990.00', 5),
                    ('DEMO-004', 'Кресло «Модерн»', 'Кресла', 'Велюр', 80, 84, 95, '12990.00', 0),
                    ('DEMO-005', 'Кровать «Норд»', 'Кровати', 'Дерево', 170, 210, 90, '45990.00', 7),
                ]
                ids = []
                for article, name, cat, mat, w, d, h, price, stock in items:
                    category_id = lookup_id(cur, 'categories', cat)
                    material_id = lookup_id(cur, 'materials', mat)
                    cur.execute('''INSERT INTO products(article,name,category_id,material_id,
                        width_cm,depth_cm,height_cm,price,stock,is_demo)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,TRUE) RETURNING id''',
                        (article,name,category_id,material_id,w,d,h,price,stock))
                    pid = cur.fetchone()['id']; ids.append(pid)
                for name, phone, email in [('Иванов Иван Иванович', '+7 (912) 111-22-33', 'ivanov@example.com'),
                                           ('Петрова Анна Сергеевна', '+7 (912) 444-55-66', 'anna@example.com')]:
                    cur.execute('''INSERT INTO customers(full_name,phone,email,is_demo)
                        VALUES (%s,%s,%s,TRUE) RETURNING id''', (name, phone, email))
                    if name.startswith('Иванов'):
                        customer_id = cur.fetchone()['id']
                    else:
                        cur.fetchone()
                cur.execute('''INSERT INTO orders(customer_id, employee_id, created_at, is_demo)
                    VALUES (%s,%s,%s,TRUE) RETURNING id''',
                    (customer_id, user['id'], datetime.now() - timedelta(days=1)))
                order_id = cur.fetchone()['id']
                demo_total = Decimal('0.00')
                for pid, price in ((ids[0], Decimal('42990.00')), (ids[1], Decimal('18990.00'))):
                    cur.execute('''INSERT INTO order_items(order_id,product_id,quantity,unit_price)
                        VALUES (%s,%s,1,%s)''', (order_id,pid,price))
                    cur.execute('UPDATE products SET stock=stock-1 WHERE id=%s', (pid,))
                    demo_total += price
                audit(cur, user['login'], 'ORDER_CREATED',
                      f'№{order_id}; сумма {demo_total}; демонстрационный заказ',
                      employee_id=user['id'], order_id=order_id)
                audit(cur, user['login'], 'DEMO_ENABLED', 'Созданы демонстрационные записи и заказ')
            else:
                cur.execute('''SELECT count(*) AS n FROM order_items oi
                    JOIN products p ON p.id=oi.product_id
                    JOIN orders o ON o.id=oi.order_id
                    WHERE p.is_demo=TRUE AND o.is_demo=FALSE''')
                if cur.fetchone()['n']:
                    raise ValidationError('Демо-товары уже используются в обычных заказах: удалить их нельзя.')
                cur.execute('''SELECT count(*) AS n FROM orders o JOIN customers c ON c.id=o.customer_id
                    WHERE c.is_demo=TRUE AND o.is_demo=FALSE''')
                if cur.fetchone()['n']:
                    raise ValidationError('Демо-клиенты уже используются в обычных заказах: удалить их нельзя.')
                cur.execute('DELETE FROM orders WHERE is_demo=TRUE')
                cur.execute('DELETE FROM products WHERE is_demo=TRUE')
                cur.execute('DELETE FROM customers WHERE is_demo=TRUE')
                audit(cur, user['login'], 'DEMO_DISABLED', 'Удалены демонстрационные записи')
