"""Проверка паролей, ролевой доступ, журнал безопасности."""
import re
import bcrypt
from db import transaction, audit


class AccessDenied(Exception):
    pass


class ValidationError(Exception):
    pass


def password_hash(password):
    if len(password) < 8:
        raise ValidationError('Пароль должен содержать не менее 8 символов.')
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def password_matches(password, hashed):
    try:
        return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))
    except (ValueError, TypeError):
        return False


def check_text(value, label):
    value = value.strip()
    if not value:
        raise ValidationError(f'Заполните поле «{label}».')
    return value


def check_email(value):
    value = value.strip()
    if value and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
        raise ValidationError('Укажите корректную электронную почту.')
    return value


def check_phone(value):
    value = check_text(value, 'Телефон')
    if not re.fullmatch(r'[+\d()\s-]{7,30}', value) or len(re.sub(r'\D', '', value)) < 7:
        raise ValidationError('Телефон должен содержать минимум 7 цифр.')
    return value


def require_any(user, roles, action):
    """Повторно проверяет роль сотрудника по справочнику roles."""
    username = user.get('login', '') if user else ''
    denied = False
    with transaction() as cur:
        row = None
        if user:
            cur.execute('''SELECT r.code AS role, e.active, e.login
                FROM employees e JOIN roles r ON r.id=e.role_id WHERE e.id=%s''', (user['id'],))
            row = cur.fetchone()
        if (not row or not row['active'] or row['role'] not in roles
                or row['login'] != username):
            audit(cur, username, 'ACCESS_DENIED', action)
            denied = True
    if denied:
        raise AccessDenied('Недостаточно прав для выполнения операции. Войдите заново.')


def require(user, role, action):
    require_any(user, (role,), action)


def login_user(login, password):
    """Проверяет хэш, фиксирует успешные и неуспешные входы."""
    login = login.strip()
    with transaction() as cur:
        cur.execute('''SELECT e.*, r.code AS role FROM employees e
            JOIN roles r ON r.id=e.role_id WHERE lower(e.login) = lower(%s)''', (login,))
        row = cur.fetchone()
        if not row or not row['active'] or not password_matches(password, row['password_hash']):
            audit(cur, login, 'LOGIN_FAILED', 'Неверные учетные данные или запись отключена')
            return None
        audit(cur, row['login'], 'LOGIN', 'Вход в приложение')
        return {'id': row['id'], 'login': row['login'], 'name': row['full_name'],
                'role': row['role'], 'must_change_password': row['must_change_password']}


def change_password(user, current_password, new_password):
    hashed = password_hash(new_password)
    with transaction() as cur:
        cur.execute('SELECT password_hash FROM employees WHERE id = %s FOR UPDATE', (user['id'],))
        row = cur.fetchone()
        if not row or not password_matches(current_password, row['password_hash']):
            audit(cur, user['login'], 'PASSWORD_CHANGE_FAILED', 'Неверный текущий пароль')
            raise ValidationError('Текущий пароль указан неверно.')
        if password_matches(new_password, row['password_hash']):
            raise ValidationError('Новый пароль должен отличаться от предыдущего.')
        cur.execute('UPDATE employees SET password_hash = %s, must_change_password = FALSE WHERE id = %s',
                    (hashed, user['id']))
        audit(cur, user['login'], 'PASSWORD_CHANGED')
    user['must_change_password'] = False
