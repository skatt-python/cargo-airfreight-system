"""
Главный файл веб-приложения Cargo System
Система управления заявками на грузоперевозки
"""

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from datetime import datetime
import os

# Создаем Flask приложение
app = Flask(__name__)
app.secret_key = 'cargo-system-secret-key-2024'  # Секретный ключ для безопасности

# Настройка системы авторизации
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'  # Куда перенаправлять неавторизованных
login_manager.login_message = "Пожалуйста, войдите в систему для доступа к этой странице."


# Класс пользователя для системы авторизации
class User(UserMixin):
    """Класс пользователя для Flask-Login"""

    def __init__(self, id, username, role, full_name):
        self.id = id
        self.username = username
        self.role = role
        self.full_name = full_name


# Функция загрузки пользователя по ID (нужна для Flask-Login)
@login_manager.user_loader
def load_user(user_id):
    """Загружает пользователя из базы данных по ID"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT id, username, role, full_name FROM users WHERE id = ?', (user_id,))
    user_data = cursor.fetchone()
    conn.close()

    if user_data:
        return User(user_data[0], user_data[1], user_data[2], user_data[3])
    return None


def get_db_connection():
    """Создает и возвращает подключение к базе данных"""
    conn = sqlite3.connect('cargo.db')
    conn.row_factory = sqlite3.Row  # Чтобы строки возвращались как словари
    return conn


# ==================== ОСНОВНЫЕ МАРШРУТЫ ====================

@app.route('/')
def index():
    """Главная страница - перенаправляет на логин или личный кабинет"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    """Страница входа в систему"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        if not username or not password:
            flash('Заполните все поля')
            return render_template('login.html')

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
        user_data = cursor.fetchone()
        conn.close()

        if user_data and check_password_hash(user_data['password_hash'], password):
            user = User(user_data['id'], user_data['username'], user_data['role'], user_data['full_name'])
            login_user(user)
            flash(f'✅ Добро пожаловать, {user.full_name}!')
            return redirect(url_for('dashboard'))
        else:
            flash('❌ Неверное имя пользователя или пароль')

    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    """Страница регистрации новых клиентов"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()

        if not all([username, password, full_name, email]):
            flash('Заполните все поля')
            return render_template('register.html')

        password_hash = generate_password_hash(password)

        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO users (username, password_hash, role, full_name, email)
                VALUES (?, ?, ?, ?, ?)
            ''', (username, password_hash, 'client', full_name, email))
            conn.commit()
            conn.close()

            flash('✅ Регистрация успешна! Теперь войдите в систему.')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('❌ Пользователь с таким именем уже существует')

    return render_template('register.html')


@app.route('/dashboard')
@login_required
def dashboard():
    """Личный кабинет пользователя"""
    return render_template('dashboard.html', user=current_user)


@app.route('/logout')
@login_required
def logout():
    """Выход из системы"""
    logout_user()
    flash('✅ Вы успешно вышли из системы')
    return redirect(url_for('login'))


# ==================== УПРАВЛЕНИЕ ЗАЯВКАМИ ====================

@app.route('/create_order', methods=['GET', 'POST'])
@login_required
def create_order():
    """Создание новой заявки на перевозку (только для клиентов)"""
    if current_user.role != 'client':
        flash('❌ Только клиенты могут создавать заявки')
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        origin = request.form.get('origin', '').strip()
        destination = request.form.get('destination', '').strip()
        cargo_description = request.form.get('cargo_description', '').strip()
        weight = request.form.get('weight', '0').strip()
        dimensions = request.form.get('dimensions', '').strip()

        if not all([origin, destination, cargo_description, weight, dimensions]):
            flash('Заполните все поля')
            return render_template('create_order.html')

        try:
            weight = float(weight)
            if weight <= 0:
                flash('Вес должен быть больше 0')
                return render_template('create_order.html')
        except ValueError:
            flash('Введите корректный вес (число)')
            return render_template('create_order.html')

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO orders (client_id, origin, destination, cargo_description, weight, dimensions)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (current_user.id, origin, destination, cargo_description, weight, dimensions))
        conn.commit()
        conn.close()

        flash('✅ Заявка успешно создана!')
        return redirect(url_for('my_orders'))

    return render_template('create_order.html')


@app.route('/my_orders')
@login_required
def my_orders():
    """Просмотр заявок пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()

    if current_user.role == 'client':
        cursor.execute('''
            SELECT o.*, u.full_name as manager_name 
            FROM orders o 
            LEFT JOIN users u ON o.manager_id = u.id 
            WHERE o.client_id = ? 
            ORDER BY o.created_at DESC
        ''', (current_user.id,))
    elif current_user.role == 'manager':
        cursor.execute('''
            SELECT o.*, c.full_name as client_name 
            FROM orders o 
            JOIN users c ON o.client_id = c.id 
            WHERE o.manager_id = ? 
            ORDER BY o.created_at DESC
        ''', (current_user.id,))
    else:  # admin видит все заявки
        cursor.execute('''
            SELECT o.*, c.full_name as client_name, m.full_name as manager_name 
            FROM orders o 
            JOIN users c ON o.client_id = c.id 
            LEFT JOIN users m ON o.manager_id = m.id 
            ORDER BY o.created_at DESC
        ''')

    orders = cursor.fetchall()
    conn.close()

    return render_template('orders.html', orders=orders, user=current_user)


@app.route('/order/<int:order_id>')
@login_required
def order_detail(order_id):
    """Детальная страница заявки"""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Получаем заявку с именами пользователей
    cursor.execute('''
        SELECT o.*, 
               c.full_name as client_name, 
               m.full_name as manager_name
        FROM orders o
        LEFT JOIN users c ON o.client_id = c.id
        LEFT JOIN users m ON o.manager_id = m.id
        WHERE o.id = ?
    ''', (order_id,))
    order = cursor.fetchone()

    if not order:
        flash('❌ Заявка не найдена')
        return redirect(url_for('my_orders'))

    # Проверяем права доступа
    if current_user.role == 'client' and order['client_id'] != current_user.id:
        flash('❌ У вас нет доступа к этой заявке')
        return redirect(url_for('my_orders'))

    if current_user.role == 'manager' and order['manager_id'] != current_user.id:
        flash('❌ У вас нет доступа к этой заявке')
        return redirect(url_for('my_orders'))

    # Получаем менеджеров для назначения (только для админов)
    managers = []
    if current_user.role == 'admin':
        cursor.execute('SELECT id, full_name FROM users WHERE role = "manager" ORDER BY full_name')
        managers = cursor.fetchall()

    # Получаем комментарии к заявке
    cursor.execute('''
        SELECT oc.*, u.full_name as author_name
        FROM order_comments oc
        JOIN users u ON oc.author_id = u.id
        WHERE oc.order_id = ?
        ORDER BY oc.created_at DESC
    ''', (order_id,))
    comments = cursor.fetchall()

    conn.close()

    return render_template('order_detail.html',
                           order=order,
                           managers=managers,
                           comments=comments,
                           user=current_user)


# ==================== УПРАВЛЕНИЕ ПОЛЬЗОВАТЕЛЯМИ ====================

@app.route('/manage_users')
@login_required
def manage_users():
    """Управление пользователями (только для администраторов)"""
    if current_user.role != 'admin':
        flash('❌ Доступ запрещен! Только для администраторов.')
        return redirect(url_for('dashboard'))

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM users ORDER BY role, username')
    users = cursor.fetchall()
    conn.close()

    return render_template('manage_users.html', users=users, user=current_user)


@app.route('/add_user', methods=['POST'])
@login_required
def add_user():
    """Добавление нового пользователя администратором"""
    if current_user.role != 'admin':
        flash('❌ Доступ запрещен!')
        return redirect(url_for('dashboard'))

    username = request.form.get('username', '').strip()
    password = request.form.get('password', '').strip()
    full_name = request.form.get('full_name', '').strip()
    email = request.form.get('email', '').strip()
    role = request.form.get('role', 'client').strip()

    if not all([username, password, full_name, email, role]):
        flash('Заполните все поля')
        return redirect(url_for('manage_users'))

    password_hash = generate_password_hash(password)

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO users (username, password_hash, role, full_name, email)
            VALUES (?, ?, ?, ?, ?)
        ''', (username, password_hash, role, full_name, email))
        conn.commit()
        conn.close()

        flash(f'✅ Пользователь {username} успешно добавлен как {role}!')
    except sqlite3.IntegrityError:
        flash('❌ Пользователь с таким логином уже существует')

    return redirect(url_for('manage_users'))


@app.route('/assign_manager/<int:order_id>', methods=['POST'])
@login_required
def assign_manager(order_id):
    """Назначение менеджера на заявку (только для администраторов)"""
    if current_user.role != 'admin':
        flash('❌ Доступ запрещен!')
        return redirect(url_for('dashboard'))

    manager_id = request.form.get('manager_id', '').strip()

    if not manager_id:
        flash('Выберите менеджера')
        return redirect(url_for('order_detail', order_id=order_id))

    conn = get_db_connection()
    cursor = conn.cursor()

    # Получаем имя менеджера для сообщения
    cursor.execute('SELECT full_name FROM users WHERE id = ?', (manager_id,))
    manager = cursor.fetchone()

    # Назначаем менеджера и меняем статус
    cursor.execute('''
        UPDATE orders 
        SET manager_id = ?, status = 'В работе', updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    ''', (manager_id, order_id))

    conn.commit()
    conn.close()

    if manager:
        flash(f'✅ Менеджер {manager["full_name"]} назначен на заявку!')

    return redirect(url_for('order_detail', order_id=order_id))


# ==================== ЗАПУСК ПРИЛОЖЕНИЯ ====================

if __name__ == '__main__':
    """Точка входа в приложение"""
    print("=" * 50)
    print("🚀 CARGO SYSTEM - Система грузоперевозок")
    print("=" * 50)
    print("Сервер запускается...")
    print("Откройте в браузере: http://127.0.0.1:5000")
    print("\nТестовые аккаунты:")
    print("👑 Администратор: admin / 123456")
    print("👨‍💼 Менеджер 1: manager1 / 123456")
    print("👤 Клиент 1: client1 / 123456")
    print("=" * 50)

    # Запускаем Flask сервер
    app.run(debug=True, host='127.0.0.1', port=5000)