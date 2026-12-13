"""Единственное место подключения к PostgreSQL."""
import os
from contextlib import contextmanager
from pathlib import Path

import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / '.env')


def connect():
    return psycopg2.connect(
        host=os.getenv('DB_HOST', '127.0.0.1'),
        port=int(os.getenv('DB_PORT', '5432')),
        dbname=os.getenv('DB_NAME', 'furniture_store'),
        user=os.getenv('DB_USER', 'furniture_app'),
        password=os.getenv('DB_PASSWORD', ''),
        connect_timeout=5,
        application_name='FurnitureStoreDesktop',
    )


@contextmanager
def transaction():
    """Все изменения в блоке сохраняются целиком или откатываются."""
    conn = connect()
    try:
        with conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                yield cur
    finally:
        conn.close()


def read(sql, params=()):
    with transaction() as cur:
        cur.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]


def one(sql, params=()):
    with transaction() as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row else None


def audit(cur, username, action, details='', employee_id=None, order_id=None):
    # Если ID сотрудника не передан, определяем его по логину.
    if employee_id is None and username:
        cur.execute('SELECT id FROM employees WHERE lower(login) = lower(%s)', (username,))
        employee = cur.fetchone()
        if employee:
            employee_id = employee['id']

    cur.execute(
        '''INSERT INTO audit_log(username, action, details, employee_id, order_id)
           VALUES (%s, %s, %s, %s, %s)''',
        (username or '', action, str(details)[:1500], employee_id, order_id),
    )
