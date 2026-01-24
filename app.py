"""
===============================================================================
Cargo System - Система управления заявками грузоперевозок
Версия: 3.0 (Исправлены все ошибки блокировок БД)
===============================================================================
"""

# =============================================================================
# ИМПОРТ БИБЛИОТЕК
# =============================================================================
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
import atexit
import time
import threading
import random

# =============================================================================
# ИНИЦИАЛИЗАЦИЯ FLASK ПРИЛОЖЕНИЯ
# =============================================================================
app = Flask(__name__)
app.secret_key = 'cargo-system-secret-key-2024'
app.config['CACHE_TIMEOUT'] = 30

# =============================================================================
# НАСТРОЙКА СИСТЕМЫ АУТЕНТИФИКАЦИИ
# =============================================================================
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# =============================================================================
# ГЛОБАЛЬНЫЕ ПЕРЕМЕННЫЕ ДЛЯ УПРАВЛЕНИЯ БЛОКИРОВКАМИ
# =============================================================================
# Глобальный lock для операций записи в БД
db_write_lock = threading.Lock()

# Словарь для хранения соединений по потокам
thread_local = threading.local()

# Простой кэш для часто используемых данных
cache = {}


# =============================================================================
# МОДЕЛЬ ПОЛЬЗОВАТЕЛЯ ДЛЯ FLASK-LOGIN
# =============================================================================
class User(UserMixin):
    def __init__(self, id, username, role, full_name, phone=None):
        self.id = id
        self.username = username
        self.role = role
        self.full_name = full_name
        self.phone = phone


# =============================================================================
# ФУНКЦИИ ДЛЯ РАБОТЫ С БАЗОЙ ДАННЫХ (ИСПРАВЛЕННЫЕ)
# =============================================================================

def get_thread_db_connection():
    """Создает или возвращает соединение с БД для текущего потока"""
    if not hasattr(thread_local, "connection") or thread_local.connection is None:
        thread_local.connection = sqlite3.connect(
            'cargo.db',
            timeout=60,  # Большой таймаут
            check_same_thread=False,
            isolation_level=None  # Автокоммит - ВАЖНО для избежания блокировок!
        )
        # Оптимальные настройки для SQLite
        thread_local.connection.execute('PRAGMA journal_mode=WAL')
        thread_local.connection.execute('PRAGMA synchronous=NORMAL')
        thread_local.connection.execute('PRAGMA busy_timeout=30000')  # 30 секунд
        thread_local.connection.execute('PRAGMA cache_size=20000')
        thread_local.connection.execute('PRAGMA foreign_keys=ON')
        thread_local.connection.row_factory = sqlite3.Row

    return thread_local.connection


def close_thread_db_connection():
    """Закрывает соединение для текущего потока"""
    if hasattr(thread_local, "connection") and thread_local.connection is not None:
        try:
            thread_local.connection.close()
        except:
            pass
        thread_local.connection = None


def get_db_connection():
    """
    Создает новое соединение с БД с защитой от блокировок.
    Используется для операций чтения.
    """
    try:
        conn = sqlite3.connect(
            'cargo.db',
            timeout=60,
            check_same_thread=False,
            isolation_level=None  # Автокоммит
        )
        # Критические настройки для предотвращения блокировок
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA synchronous=NORMAL')
        conn.execute('PRAGMA busy_timeout=30000')  # 30 секунд ожидания
        conn.execute('PRAGMA cache_size=20000')
        conn.execute('PRAGMA read_uncommitted=1')  # Разрешаем dirty reads
        conn.row_factory = sqlite3.Row
        return conn
    except Exception as e:
        print(f"❌ Ошибка подключения к БД: {e}")
        # Пробуем переподключиться с задержкой
        time.sleep(0.1)
        return get_db_connection()


# =============================================================================
# ФУНКЦИЯ ДОБАВЛЕНИЯ УВЕДОМЛЕНИЙ (ПОЛНОСТЬЮ ИСПРАВЛЕННАЯ)
# =============================================================================
def add_notification(user_id, message, order_id=None):
    """
    Добавление уведомления пользователю с максимальной защитой от блокировок.
    Использует отдельное соединение, повторные попытки и экспоненциальную задержку.
    """
    max_retries = 8  # Максимальное количество попыток
    base_delay = 0.05  # Базовая задержка 50ms

    for attempt in range(max_retries):
        try:
            # Создаем ОТДЕЛЬНОЕ соединение только для этого уведомления
            conn = sqlite3.connect(
                'cargo.db',
                timeout=60,
                check_same_thread=False,
                isolation_level=None  # Автокоммит - КРИТИЧЕСКИ ВАЖНО!
            )

            # Настройки для максимальной производительности
            conn.execute('PRAGMA journal_mode=WAL')
            conn.execute('PRAGMA synchronous=NORMAL')
            conn.execute('PRAGMA busy_timeout=30000')

            try:
                # Используем контекстный менеджер для автоматического коммита
                with conn:
                    conn.execute(
                        'INSERT INTO notifications (user_id, order_id, message) VALUES (?, ?, ?)',
                        (user_id, order_id, message)
                    )

                print(f"✅ Уведомление #{attempt + 1} отправлено пользователю {user_id}")
                conn.close()
                return True  # Успешно

            except sqlite3.OperationalError as e:
                conn.close()
                if "database is locked" in str(e) and attempt < max_retries - 1:
                    # Экспоненциальная задержка с рандомизацией
                    delay = base_delay * (2 ** attempt) + (random.random() * 0.02)
                    print(f"⚠️ БД заблокирована, попытка {attempt + 1}/{max_retries}, ждем {delay:.3f} сек...")
                    time.sleep(delay)
                    continue
                else:
                    print(f"❌ Не удалось отправить уведомление после {attempt + 1} попыток: {e}")
                    return False
            except Exception as e:
                conn.close()
                print(f"❌ Ошибка при вставке уведомления: {e}")
                if attempt < max_retries - 1:
                    time.sleep(base_delay * (attempt + 1))
                    continue
                return False

        except Exception as e:
            print(f"❌ Ошибка создания соединения для уведомления: {e}")
            if attempt < max_retries - 1:
                time.sleep(base_delay * (attempt + 1))
                continue
            return False

    return False  # Все попытки исчерпаны


# =============================================================================
# ИНИЦИАЛИЗАЦИЯ БАЗЫ ДАННЫХ
# =============================================================================
def init_database():
    """Инициализация базы данных при первом запуске"""
    print("🔧 Инициализация базы данных...")

    # Удаляем все временные файлы SQLite
    temp_files = ['cargo.db', 'cargo.db-wal', 'cargo.db-shm', 'cargo.db-journal']
    for file in temp_files:
        if os.path.exists(file):
            try:
                os.remove(file)
                print(f"🗑️ Удален: {file}")
            except:
                pass

    time.sleep(0.5)  # Даем время файловой системе

    conn = None
    try:
        conn = sqlite3.connect('cargo.db', timeout=60)

        # Оптимальные настройки SQLite
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA synchronous=NORMAL')
        conn.execute('PRAGMA busy_timeout=30000')
        conn.execute('PRAGMA cache_size=20000')
        conn.execute('PRAGMA foreign_keys=ON')

        cursor = conn.cursor()

        # Проверяем существование таблицы users
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
        if not cursor.fetchone():
            print("📦 Создаем таблицы базы данных...")

            # Таблица пользователей
            cursor.execute('''
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('admin', 'manager', 'client')),
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    phone TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Таблица заявок
            cursor.execute('''
                CREATE TABLE orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_id INTEGER NOT NULL,
                    manager_id INTEGER,
                    status TEXT DEFAULT 'Новая' CHECK(status IN ('Новая', 'В работе', 'Согласование', 'Цена согласована', 'Доставлен', 'Отменена')),
                    origin TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    cargo_description TEXT NOT NULL,
                    weight REAL NOT NULL,
                    dimensions TEXT NOT NULL,
                    price REAL,
                    price_proposed_at TIMESTAMP,
                    price_accepted BOOLEAN DEFAULT 0,
                    price_responded_at TIMESTAMP,
                    is_archived BOOLEAN DEFAULT 0,
                    archived_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (client_id) REFERENCES users (id),
                    FOREIGN KEY (manager_id) REFERENCES users (id)
                )
            ''')

            # Таблица комментариев
            cursor.execute('''
                CREATE TABLE order_comments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    author_id INTEGER NOT NULL,
                    comment_text TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (order_id) REFERENCES orders (id),
                    FOREIGN KEY (author_id) REFERENCES users (id)
                )
            ''')

            # Таблица уведомлений
            cursor.execute('''
                CREATE TABLE notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    order_id INTEGER,
                    message TEXT NOT NULL,
                    is_read BOOLEAN DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (id),
                    FOREIGN KEY (order_id) REFERENCES orders (id)
                )
            ''')

            print("✅ Таблицы созданы")

            # Добавляем тестовых пользователей
            test_users = [
                ('admin', generate_password_hash('123456'), 'admin',
                 'Администратор Системы', 'admin@cargo.ru', '+7 (999) 111-2233'),
                ('manager1', generate_password_hash('123456'), 'manager',
                 'Менеджер Иванов И.И.', 'manager@cargo.ru', '+7 (999) 222-3344'),
                ('client1', generate_password_hash('123456'), 'client',
                 'Клиент Петров П.П.', 'client@cargo.ru', '+7 (999) 333-4455')
            ]

            cursor.executemany('''
                INSERT INTO users (username, password_hash, role, full_name, email, phone)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', test_users)

            # Тестовые заявки
            cursor.execute('''
                INSERT INTO orders (client_id, origin, destination, cargo_description, weight, dimensions, status)
                VALUES (3, 'Москва', 'Санкт-Петербург', 'Электроника', 150.5, '100x80x60', 'Новая')
            ''')

            cursor.execute('''
                INSERT INTO orders (client_id, manager_id, origin, destination, cargo_description, weight, dimensions, status, price)
                VALUES (3, 2, 'Казань', 'Новосибирск', 'Одежда', 85.0, '120x80x40', 'В работе', 15000.00)
            ''')

            print("✅ Тестовые данные добавлены")

            conn.commit()
            print("✅ База данных готова к работе")

    except Exception as e:
        print(f"❌ Ошибка при инициализации БД: {e}")
        if conn:
            try:
                conn.rollback()
            except:
                pass
        # Рекурсивный вызов
        time.sleep(1)
        init_database()
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


# =============================================================================
# ПРОВЕРКА И ИСПРАВЛЕНИЕ СТРУКТУРЫ БД
# =============================================================================
def check_and_fix_database():
    """Проверяет и исправляет структуру базы данных"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("PRAGMA table_info(orders)")
        columns = {column[1]: column for column in cursor.fetchall()}

        required_columns = [
            ('price_proposed_at', 'TIMESTAMP'),
            ('price_responded_at', 'TIMESTAMP'),
            ('price_accepted', 'BOOLEAN DEFAULT 0'),
            ('is_archived', 'BOOLEAN DEFAULT 0'),
            ('archived_at', 'TIMESTAMP')
        ]

        for column_name, column_type in required_columns:
            if column_name not in columns:
                print(f"🔧 Добавляем колонку {column_name}...")
                try:
                    conn.execute(f'ALTER TABLE orders ADD COLUMN {column_name} {column_type}')
                    print(f"✅ Колонка {column_name} добавлена")
                except Exception as e:
                    print(f"⚠️ Не удалось добавить колонку {column_name}: {e}")

        conn.commit()
    except Exception as e:
        print(f"❌ Ошибка при проверке БД: {e}")
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


# =============================================================================
# ЗАГРУЗКА ПОЛЬЗОВАТЕЛЯ ДЛЯ FLASK-LOGIN
# =============================================================================
@login_manager.user_loader
def load_user(user_id):
    """Загрузка пользователя для Flask-Login"""
    conn = None
    try:
        conn = get_db_connection()
        user_data = conn.execute(
            'SELECT id, username, role, full_name, phone FROM users WHERE id = ?',
            (user_id,)
        ).fetchone()

        if user_data:
            return User(
                user_data['id'],
                user_data['username'],
                user_data['role'],
                user_data['full_name'],
                user_data['phone']
            )
        return None
    except Exception as e:
        print(f"❌ Ошибка при загрузке пользователя: {e}")
        return None
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


# =============================================================================
# КОНТЕКСТНЫЕ ПРОЦЕССОРЫ ДЛЯ ШАБЛОНОВ
# =============================================================================
@app.context_processor
def utility_processor():
    """Контекстный процессор Flask"""

    def get_unread_notifications_count(user_id):
        """Получение количества непрочитанных уведомлений"""
        conn = None
        try:
            conn = get_db_connection()
            count = conn.execute(
                'SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0',
                (user_id,)
            ).fetchone()[0]
            return count
        except:
            return 0
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    def can_take_order(order_id, user_id):
        """Проверяет, может ли менеджер взять заявку"""
        if not user_id:
            return False

        conn = None
        try:
            conn = get_db_connection()
            order = conn.execute(
                'SELECT status, manager_id FROM orders WHERE id = ?',
                (order_id,)
            ).fetchone()

            if order and order['status'] == 'Новая' and order['manager_id'] is None:
                return True
            return False
        except:
            return False
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    def can_assign_manager(order_id, user_role):
        """Проверяет, может ли администратор назначить менеджера"""
        if user_role != 'admin':
            return False

        conn = None
        try:
            conn = get_db_connection()
            order = conn.execute(
                'SELECT manager_id FROM orders WHERE id = ?',
                (order_id,)
            ).fetchone()

            if order and order['manager_id'] is None:
                return True
            return False
        except:
            return False
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    return dict(
        get_unread_notifications_count=get_unread_notifications_count,
        can_take_order=can_take_order,
        can_assign_manager=can_assign_manager
    )


# =============================================================================
# ОСНОВНЫЕ СТРАНИЦЫ ПРИЛОЖЕНИЯ
# =============================================================================

@app.route('/')
def index():
    """Главная страница"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    """Страница входа"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        if not username or not password:
            flash('Заполните все поля', 'error')
            return render_template('login.html')

        conn = None
        try:
            conn = get_db_connection()
            user_data = conn.execute(
                'SELECT * FROM users WHERE username = ?',
                (username,)
            ).fetchone()

            if user_data and check_password_hash(user_data['password_hash'], password):
                user = User(
                    user_data['id'],
                    user_data['username'],
                    user_data['role'],
                    user_data['full_name'],
                    user_data['phone']
                )
                login_user(user)
                flash(f'Добро пожаловать, {user.full_name}!', 'success')
                return redirect(url_for('dashboard'))
            else:
                flash('Неверное имя пользователя или пароль', 'error')
        except Exception as e:
            flash(f'Ошибка при входе: {e}', 'error')
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    """Страница регистрации"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        phone = request.form.get('phone', '').strip()

        if not all([username, password, full_name, email]):
            flash('Заполните все обязательные поля', 'error')
            return render_template('register.html')

        password_hash = generate_password_hash(password)

        conn = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute('''
                INSERT INTO users (username, password_hash, role, full_name, email, phone)
                VALUES (?, ?, 'client', ?, ?, ?)
            ''', (username, password_hash, full_name, email, phone))

            user_id = cursor.lastrowid

            # Асинхронное уведомление
            def send_welcome_notification():
                add_notification(user_id, 'Добро пожаловать в Cargo System! Ваш аккаунт успешно создан.')

            threading.Thread(target=send_welcome_notification, daemon=True).start()

            conn.commit()
            flash('Регистрация успешна! Теперь войдите в систему.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Пользователь с таким именем уже существует', 'error')
        except Exception as e:
            flash(f'Ошибка при регистрации: {e}', 'error')
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    return render_template('register.html')


@app.route('/dashboard')
@login_required
def dashboard():
    """Панель управления"""
    conn = None
    try:
        conn = get_db_connection()
        stats = {}

        if current_user.role == 'client':
            stats['total_orders'] = conn.execute(
                'SELECT COUNT(*) FROM orders WHERE client_id = ? AND is_archived = 0',
                (current_user.id,)
            ).fetchone()[0]

            stats['active_orders'] = conn.execute(
                'SELECT COUNT(*) FROM orders WHERE client_id = ? AND status != "Доставлен" AND status != "Отменена" AND is_archived = 0',
                (current_user.id,)
            ).fetchone()[0]

            recent_orders = conn.execute('''
                SELECT o.*, u.full_name as manager_name
                FROM orders o
                LEFT JOIN users u ON o.manager_id = u.id
                WHERE o.client_id = ? AND o.is_archived = 0
                ORDER BY o.created_at DESC
                LIMIT 5
            ''', (current_user.id,)).fetchall()

        elif current_user.role == 'manager':
            stats['total_orders'] = conn.execute(
                'SELECT COUNT(*) FROM orders WHERE manager_id = ? AND is_archived = 0',
                (current_user.id,)
            ).fetchone()[0]

            stats['new_orders'] = conn.execute(
                'SELECT COUNT(*) FROM orders WHERE status = "Новая" AND manager_id IS NULL AND is_archived = 0'
            ).fetchone()[0]

            recent_orders = conn.execute('''
                SELECT o.*, c.full_name as client_name
                FROM orders o
                JOIN users c ON o.client_id = c.id
                WHERE o.manager_id = ? AND o.is_archived = 0
                ORDER BY o.created_at DESC
                LIMIT 5
            ''', (current_user.id,)).fetchall()

        else:  # admin
            stats['total_users'] = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
            stats['total_orders'] = conn.execute('SELECT COUNT(*) FROM orders WHERE is_archived = 0').fetchone()[0]
            stats['new_orders'] = \
            conn.execute('SELECT COUNT(*) FROM orders WHERE status = "Новая" AND is_archived = 0').fetchone()[0]

            recent_orders = conn.execute('''
                SELECT o.*, c.full_name as client_name, m.full_name as manager_name
                FROM orders o
                JOIN users c ON o.client_id = c.id
                LEFT JOIN users m ON o.manager_id = m.id
                WHERE o.is_archived = 0
                ORDER BY o.created_at DESC
                LIMIT 5
            ''').fetchall()

        return render_template('dashboard.html',
                               user=current_user,
                               stats=stats,
                               recent_orders=recent_orders)
    except Exception as e:
        flash(f'Ошибка при загрузке данных: {e}', 'error')
        return render_template('dashboard.html', user=current_user, stats={}, recent_orders=[])
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


@app.route('/logout')
@login_required
def logout():
    """Выход из системы"""
    logout_user()
    flash('Вы вышли из системы', 'success')
    return redirect(url_for('login'))


# =============================================================================
# МАРШРУТЫ ДЛЯ РАБОТЫ С ЗАЯВКАМИ (ИСПРАВЛЕННЫЕ ОТ БЛОКИРОВОК)
# =============================================================================

@app.route('/create_order', methods=['GET', 'POST'])
@login_required
def create_order():
    """Создание новой заявки"""
    if current_user.role != 'client':
        flash('Только клиенты могут создавать заявки', 'error')
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        origin = request.form.get('origin', '').strip()
        destination = request.form.get('destination', '').strip()
        cargo_description = request.form.get('cargo_description', '').strip()
        weight_str = request.form.get('weight', '0').strip()
        dimensions = request.form.get('dimensions', '').strip()

        if not all([origin, destination, cargo_description, weight_str, dimensions]):
            flash('Заполните все обязательные поля', 'error')
            return render_template('create_order.html', user=current_user)

        try:
            weight = float(weight_str)
            if weight <= 0:
                flash('Вес должен быть больше 0', 'error')
                return render_template('create_order.html', user=current_user)
        except ValueError:
            flash('Введите корректный вес', 'error')
            return render_template('create_order.html', user=current_user)

        # Используем lock для операции записи
        with db_write_lock:
            conn = None
            try:
                conn = get_db_connection()
                conn.execute('BEGIN IMMEDIATE')  # Явная транзакция

                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO orders (client_id, origin, destination, cargo_description, weight, dimensions)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (current_user.id, origin, destination, cargo_description, weight, dimensions))

                order_id = cursor.lastrowid

                # Получаем администраторов для уведомлений
                admins = conn.execute('SELECT id FROM users WHERE role = "admin"').fetchall()

                conn.execute('COMMIT')

                # Асинхронные уведомления администраторам
                def notify_admins_async():
                    for admin in admins:
                        add_notification(
                            admin['id'],
                            f'Создана новая заявка #{order_id} от {current_user.full_name}',
                            order_id
                        )

                threading.Thread(target=notify_admins_async, daemon=True).start()

                flash('Заявка успешно создана!', 'success')
                return redirect(url_for('my_orders'))

            except Exception as e:
                if conn:
                    try:
                        conn.execute('ROLLBACK')
                    except:
                        pass
                flash(f'Ошибка при создании заявки: {e}', 'error')
            finally:
                if conn:
                    try:
                        conn.close()
                    except:
                        pass

        return render_template('create_order.html', user=current_user)

    return render_template('create_order.html', user=current_user)


@app.route('/my_orders')
@login_required
def my_orders():
    """Просмотр заявок пользователя"""
    conn = None
    try:
        conn = get_db_connection()

        if current_user.role == 'client':
            orders = conn.execute('''
                SELECT o.*, u.full_name as manager_name
                FROM orders o
                LEFT JOIN users u ON o.manager_id = u.id
                WHERE o.client_id = ? AND o.is_archived = 0
                ORDER BY o.created_at DESC
            ''', (current_user.id,)).fetchall()

        elif current_user.role == 'manager':
            orders = conn.execute('''
                SELECT o.*, c.full_name as client_name
                FROM orders o
                JOIN users c ON o.client_id = c.id
                WHERE o.manager_id = ? AND o.is_archived = 0
                ORDER BY o.created_at DESC
            ''', (current_user.id,)).fetchall()

        else:  # admin
            orders = conn.execute('''
                SELECT o.*, c.full_name as client_name, m.full_name as manager_name
                FROM orders o
                JOIN users c ON o.client_id = c.id
                LEFT JOIN users m ON o.manager_id = m.id
                WHERE o.is_archived = 0
                ORDER BY o.created_at DESC
            ''').fetchall()

        return render_template('orders.html', orders=orders, user=current_user)
    except Exception as e:
        flash(f'Ошибка при загрузке заявок: {e}', 'error')
        return redirect(url_for('dashboard'))
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


@app.route('/archive')
@login_required
def archive():
    """Архив заявок"""
    conn = None
    try:
        conn = get_db_connection()

        if current_user.role == 'client':
            orders = conn.execute('''
                SELECT o.*, u.full_name as manager_name
                FROM orders o
                LEFT JOIN users u ON o.manager_id = u.id
                WHERE o.client_id = ? AND o.is_archived = 1
                ORDER BY o.created_at DESC
            ''', (current_user.id,)).fetchall()

        elif current_user.role == 'manager':
            orders = conn.execute('''
                SELECT o.*, c.full_name as client_name
                FROM orders o
                JOIN users c ON o.client_id = c.id
                WHERE o.manager_id = ? AND o.is_archived = 1
                ORDER BY o.created_at DESC
            ''', (current_user.id,)).fetchall()

        else:  # admin
            orders = conn.execute('''
                SELECT o.*, c.full_name as client_name, m.full_name as manager_name
                FROM orders o
                JOIN users c ON o.client_id = c.id
                LEFT JOIN users m ON o.manager_id = m.id
                WHERE o.is_archived = 1
                ORDER BY o.created_at DESC
            ''').fetchall()

        return render_template('archive.html', orders=orders, user=current_user)
    except Exception as e:
        flash(f'Ошибка при загрузке архива: {e}', 'error')
        return redirect(url_for('dashboard'))
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


@app.route('/order/<int:order_id>')
@login_required
def order_detail(order_id):
    """Детали заявки"""
    conn = None
    try:
        conn = get_db_connection()

        order = conn.execute('''
            SELECT
                o.id, o.client_id, o.manager_id, o.status,
                o.origin, o.destination, o.cargo_description,
                o.weight, o.dimensions, o.price, o.price_accepted,
                o.created_at, o.updated_at,
                c.full_name as client_name,
                m.full_name as manager_name
            FROM orders o
            LEFT JOIN users c ON o.client_id = c.id
            LEFT JOIN users m ON o.manager_id = m.id
            WHERE o.id = ?
        ''', (order_id,)).fetchone()

        if not order:
            flash('Заявка не найдена', 'error')
            return redirect(url_for('my_orders'))

        # Проверка прав доступа
        access_denied = False
        if current_user.role == 'client' and order['client_id'] != current_user.id:
            access_denied = True
        elif current_user.role == 'manager' and order['manager_id'] != current_user.id:
            if order['status'] != 'Новая' and order['manager_id'] is not None:
                access_denied = True

        if access_denied:
            flash('У вас нет доступа к этой заявке', 'error')
            return redirect(url_for('my_orders'))

        # Комментарии
        try:
            comments = conn.execute('''
                SELECT
                    oc.comment_text, oc.created_at,
                    u.full_name as author_name, u.role as author_role
                FROM order_comments oc
                JOIN users u ON oc.author_id = u.id
                WHERE oc.order_id = ?
                ORDER BY oc.created_at DESC
                LIMIT 20
            ''', (order_id,)).fetchall()
        except:
            comments = []

        # Менеджеры для админа
        managers = []
        if current_user.role == 'admin':
            managers = conn.execute(
                'SELECT id, full_name FROM users WHERE role = "manager" ORDER BY full_name'
            ).fetchall()

        return render_template('order_detail.html',
                               order=order,
                               comments=comments,
                               managers=managers,
                               user=current_user)
    except Exception as e:
        flash(f'Ошибка при загрузке деталей заявки: {e}', 'error')
        return redirect(url_for('my_orders'))
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


# =============================================================================
# ДЕЙСТВИЯ С ЗАЯВКАМИ (ПОЛНОСТЬЮ ИСПРАВЛЕННЫЕ)
# =============================================================================

@app.route('/new_orders')
@login_required
def new_orders():
    """Новые заявки для менеджеров"""
    if current_user.role != 'manager':
        flash('Только менеджеры могут просматривать новые заявки', 'error')
        return redirect(url_for('dashboard'))

    conn = None
    try:
        conn = get_db_connection()
        orders = conn.execute('''
            SELECT o.*, c.full_name as client_name
            FROM orders o
            JOIN users c ON o.client_id = c.id
            WHERE o.status = "Новая" AND o.manager_id IS NULL AND o.is_archived = 0
            ORDER BY o.created_at DESC
        ''').fetchall()

        return render_template('new_orders.html', orders=orders, user=current_user)
    except Exception as e:
        flash(f'Ошибка при загрузке новых заявок: {e}', 'error')
        return redirect(url_for('dashboard'))
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


@app.route('/take_order/<int:order_id>')
@login_required
def take_order(order_id):
    """Взять заявку в работу"""
    if current_user.role != 'manager':
        flash('Только менеджеры могут брать заявки в работу', 'error')
        return redirect(url_for('dashboard'))

    # Используем lock для операции записи
    with db_write_lock:
        conn = None
        try:
            conn = get_db_connection()
            conn.execute('BEGIN IMMEDIATE')

            # Проверяем доступность заявки
            order = conn.execute(
                'SELECT * FROM orders WHERE id = ? AND status = "Новая" AND manager_id IS NULL',
                (order_id,)
            ).fetchone()

            if not order:
                conn.execute('ROLLBACK')
                flash('Эта заявка уже в работе', 'error')
                return redirect(url_for('new_orders'))

            # Берем заявку
            conn.execute('''
                UPDATE orders
                SET manager_id = ?, status = "В работе", updated_at = datetime('now')
                WHERE id = ?
            ''', (current_user.id, order_id))

            conn.execute('COMMIT')

            # Асинхронное уведомление клиенту
            def notify_client_async():
                add_notification(
                    order['client_id'],
                    f'Ваша заявка #{order_id} взята в работу менеджером {current_user.full_name}',
                    order_id
                )

            threading.Thread(target=notify_client_async, daemon=True).start()

            flash('Вы взяли заявку в работу!', 'success')
            return redirect(url_for('order_detail', order_id=order_id))

        except Exception as e:
            if conn:
                try:
                    conn.execute('ROLLBACK')
                except:
                    pass
            flash(f'Ошибка: {e}', 'error')
            return redirect(url_for('new_orders'))
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass


@app.route('/set_price/<int:order_id>', methods=['POST'])
@login_required
def set_price(order_id):
    """Указать стоимость заявки"""
    if current_user.role not in ['manager', 'admin']:
        flash('Только менеджеры и администраторы могут указывать стоимость', 'error')
        return redirect(url_for('dashboard'))

    price_str = request.form.get('price', '').strip()
    if not price_str:
        flash('Укажите стоимость', 'error')
        return redirect(url_for('order_detail', order_id=order_id))

    try:
        price = float(price_str)
        if price <= 0:
            flash('Стоимость должна быть больше 0', 'error')
            return redirect(url_for('order_detail', order_id=order_id))
    except ValueError:
        flash('Введите корректную стоимость', 'error')
        return redirect(url_for('order_detail', order_id=order_id))

    # Используем lock для операции записи
    with db_write_lock:
        conn = None
        try:
            conn = get_db_connection()
            conn.execute('BEGIN IMMEDIATE')

            # Проверка прав для менеджера
            if current_user.role == 'manager':
                order = conn.execute(
                    'SELECT * FROM orders WHERE id = ? AND manager_id = ?',
                    (order_id, current_user.id)
                ).fetchone()
                if not order:
                    conn.execute('ROLLBACK')
                    flash('У вас нет доступа к этой заявке', 'error')
                    return redirect(url_for('my_orders'))

            # Устанавливаем цену
            conn.execute('''
                UPDATE orders
                SET price = ?, status = "Согласование", updated_at = datetime('now')
                WHERE id = ?
            ''', (price, order_id))

            # price_proposed_at
            try:
                conn.execute('''
                    UPDATE orders
                    SET price_proposed_at = datetime('now')
                    WHERE id = ?
                ''', (order_id,))
            except:
                pass

            # Получаем client_id для уведомления
            order = conn.execute(
                'SELECT client_id FROM orders WHERE id = ?',
                (order_id,)
            ).fetchone()

            conn.execute('COMMIT')

            # Асинхронное уведомление клиенту
            if order:
                def notify_client_async():
                    add_notification(
                        order['client_id'],
                        f'Менеджер предложил стоимость {price} руб. для заявки #{order_id}',
                        order_id
                    )

                threading.Thread(target=notify_client_async, daemon=True).start()

            flash(f'Стоимость {price} руб. указана. Заявка перешла в статус "Согласование".', 'success')

        except Exception as e:
            if conn:
                try:
                    conn.execute('ROLLBACK')
                except:
                    pass
            flash(f'Ошибка: {e}', 'error')
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    return redirect(url_for('order_detail', order_id=order_id))


@app.route('/respond_to_price/<int:order_id>', methods=['POST'])
@login_required
def respond_to_price(order_id):
    """Ответить на предложение цены"""
    if current_user.role != 'client':
        flash('Только клиенты могут отвечать на предложение цены', 'error')
        return redirect(url_for('dashboard'))

    action = request.form.get('action', '').strip()
    if action not in ['accept', 'reject']:
        flash('Неверное действие', 'error')
        return redirect(url_for('order_detail', order_id=order_id))

    # Используем lock для операции записи
    with db_write_lock:
        conn = None
        try:
            conn = get_db_connection()
            conn.execute('BEGIN IMMEDIATE')

            # Проверяем, что заявка принадлежит клиенту
            order = conn.execute(
                'SELECT * FROM orders WHERE id = ? AND client_id = ?',
                (order_id, current_user.id)
            ).fetchone()

            if not order:
                conn.execute('ROLLBACK')
                flash('У вас нет доступа к этой заявке', 'error')
                return redirect(url_for('my_orders'))

            if order['status'] != 'Согласование':
                conn.execute('ROLLBACK')
                flash('Заявка не в статусе "Согласование"', 'error')
                return redirect(url_for('order_detail', order_id=order_id))

            if action == 'accept':
                # Принимаем цену
                conn.execute('''
                    UPDATE orders
                    SET price_accepted = 1, status = "Цена согласована", updated_at = datetime('now')
                    WHERE id = ?
                ''', (order_id,))

                # price_responded_at
                try:
                    conn.execute('''
                        UPDATE orders
                        SET price_responded_at = datetime('now')
                        WHERE id = ?
                    ''', (order_id,))
                except:
                    pass

                conn.execute('COMMIT')

                # Уведомляем менеджера асинхронно
                if order['manager_id']:
                    def notify_manager_async():
                        add_notification(
                            order['manager_id'],
                            f'Клиент принял предложенную стоимость для заявки #{order_id}',
                            order_id
                        )

                    threading.Thread(target=notify_manager_async, daemon=True).start()

                flash('Вы согласились с предложенной стоимостью. Заявка перешла в статус "Цена согласована".',
                      'success')
            else:  # reject
                # Отклоняем цену
                conn.execute('''
                    UPDATE orders
                    SET status = "Отменена", updated_at = datetime('now')
                    WHERE id = ?
                ''', (order_id,))

                conn.execute('COMMIT')

                # Уведомляем менеджера асинхронно
                if order['manager_id']:
                    def notify_manager_async():
                        add_notification(
                            order['manager_id'],
                            f'Клиент отказался от предложенной стоимости для заявки #{order_id}',
                            order_id
                        )

                    threading.Thread(target=notify_manager_async, daemon=True).start()

                flash('Вы отказались от предложенной стоимости. Заявка отменена.', 'error')

        except Exception as e:
            if conn:
                try:
                    conn.execute('ROLLBACK')
                except:
                    pass
            flash(f'Ошибка: {e}', 'error')
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    return redirect(url_for('my_orders'))


@app.route('/add_comment/<int:order_id>', methods=['POST'])
@login_required
def add_comment(order_id):
    """Добавить комментарий к заявке"""
    comment_text = request.form.get('comment_text', '').strip()
    if not comment_text:
        flash('Комментарий не может быть пустым', 'error')
        return redirect(url_for('order_detail', order_id=order_id))

    # Используем lock для операции записи
    with db_write_lock:
        conn = None
        try:
            conn = get_db_connection()
            conn.execute('BEGIN IMMEDIATE')

            # Проверяем доступ к заявке
            order = conn.execute(
                'SELECT client_id, manager_id FROM orders WHERE id = ?',
                (order_id,)
            ).fetchone()

            if not order:
                conn.execute('ROLLBACK')
                flash('Заявка не найдена', 'error')
                return redirect(url_for('my_orders'))

            # Проверяем права
            can_access = False
            if current_user.role == 'admin':
                can_access = True
            elif current_user.role == 'client' and order['client_id'] == current_user.id:
                can_access = True
            elif current_user.role == 'manager' and order['manager_id'] == current_user.id:
                can_access = True
            elif order['manager_id'] is None and current_user.role == 'manager':
                can_access = True

            if not can_access:
                conn.execute('ROLLBACK')
                flash('У вас нет доступа к этой заявке', 'error')
                return redirect(url_for('my_orders'))

            # Добавляем комментарий
            conn.execute('''
                INSERT INTO order_comments (order_id, author_id, comment_text)
                VALUES (?, ?, ?)
            ''', (order_id, current_user.id, comment_text))

            conn.execute('COMMIT')

            # Асинхронные уведомления участникам
            def notify_participants_async():
                participants = []
                if order['client_id'] != current_user.id:
                    participants.append(order['client_id'])
                if order['manager_id'] and order['manager_id'] != current_user.id:
                    participants.append(order['manager_id'])

                for user_id in participants:
                    add_notification(
                        user_id,
                        f'Новый комментарий в заявке #{order_id}',
                        order_id
                    )

            threading.Thread(target=notify_participants_async, daemon=True).start()

            flash('Комментарий добавлен!', 'success')

        except Exception as e:
            if conn:
                try:
                    conn.execute('ROLLBACK')
                except:
                    pass
            flash(f'Ошибка при добавлении комментария: {e}', 'error')
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    return redirect(url_for('order_detail', order_id=order_id))


@app.route('/update_order_status/<int:order_id>', methods=['POST'])
@login_required
def update_order_status(order_id):
    """Изменить статус заявки"""
    if current_user.role not in ['manager', 'admin']:
        flash('Только менеджеры и администраторы могут изменять статус', 'error')
        return redirect(url_for('dashboard'))

    new_status = request.form.get('status', '').strip()
    if not new_status:
        flash('Выберите статус', 'error')
        return redirect(url_for('order_detail', order_id=order_id))

    # Используем lock для операции записи
    with db_write_lock:
        conn = None
        try:
            conn = get_db_connection()
            conn.execute('BEGIN IMMEDIATE')

            # Проверка прав для менеджера
            if current_user.role == 'manager':
                order = conn.execute(
                    'SELECT * FROM orders WHERE id = ? AND manager_id = ?',
                    (order_id, current_user.id)
                ).fetchone()
                if not order:
                    conn.execute('ROLLBACK')
                    flash('У вас нет доступа к этой заявке', 'error')
                    return redirect(url_for('my_orders'))

            # Обновляем статус
            conn.execute(
                'UPDATE orders SET status = ?, updated_at = datetime("now") WHERE id = ?',
                (new_status, order_id)
            )

            # Автоматическое архивирование
            if new_status == 'Доставлен':
                conn.execute(
                    'UPDATE orders SET is_archived = 1, archived_at = datetime("now") WHERE id = ?',
                    (order_id,)
                )

            # Получаем данные для уведомлений
            order = conn.execute(
                'SELECT client_id, manager_id FROM orders WHERE id = ?',
                (order_id,)
            ).fetchone()

            conn.execute('COMMIT')

            # Асинхронные уведомления
            def send_status_notifications_async():
                if order['client_id']:
                    add_notification(
                        order['client_id'],
                        f'Статус заявки #{order_id} изменен на "{new_status}"',
                        order_id
                    )

                if order['manager_id']:
                    add_notification(
                        order['manager_id'],
                        f'Статус заявки #{order_id} изменен на "{new_status}"',
                        order_id
                    )

            threading.Thread(target=send_status_notifications_async, daemon=True).start()

            flash(f'Статус заявки изменен на "{new_status}"', 'success')

        except Exception as e:
            if conn:
                try:
                    conn.execute('ROLLBACK')
                except:
                    pass
            flash(f'Ошибка при изменении статуса: {e}', 'error')
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    return redirect(url_for('order_detail', order_id=order_id))


@app.route('/assign_manager/<int:order_id>', methods=['POST'])
@login_required
def assign_manager(order_id):
    """Назначить менеджера на заявку"""
    if current_user.role != 'admin':
        flash('Только администраторы могут назначать менеджеров', 'error')
        return redirect(url_for('dashboard'))

    manager_id = request.form.get('manager_id', '').strip()
    if not manager_id:
        flash('Выберите менеджера', 'error')
        return redirect(url_for('order_detail', order_id=order_id))

    # Используем lock для операции записи
    with db_write_lock:
        conn = None
        try:
            conn = get_db_connection()
            conn.execute('BEGIN IMMEDIATE')

            # Проверяем, что пользователь - менеджер
            manager = conn.execute(
                'SELECT * FROM users WHERE id = ? AND role = "manager"',
                (manager_id,)
            ).fetchone()

            if not manager:
                conn.execute('ROLLBACK')
                flash('Выбранный пользователь не является менеджером', 'error')
                return redirect(url_for('order_detail', order_id=order_id))

            # Назначаем менеджера
            conn.execute('''
                UPDATE orders
                SET manager_id = ?, status = "В работе", updated_at = datetime('now')
                WHERE id = ?
            ''', (manager_id, order_id))

            # Получаем client_id для уведомления
            order = conn.execute(
                'SELECT client_id FROM orders WHERE id = ?',
                (order_id,)
            ).fetchone()

            conn.execute('COMMIT')

            # Асинхронные уведомления
            def send_assignment_notifications_async():
                # Уведомляем менеджера
                add_notification(
                    manager_id,
                    f'Администратор назначил вас на заявку #{order_id}',
                    order_id
                )

                # Уведомляем клиента
                if order and order['client_id']:
                    add_notification(
                        order['client_id'],
                        f'Администратор назначил менеджера на вашу заявку #{order_id}',
                        order_id
                    )

            threading.Thread(target=send_assignment_notifications_async, daemon=True).start()

            flash(f'Менеджер {manager["full_name"]} назначен на заявку!', 'success')

        except Exception as e:
            if conn:
                try:
                    conn.execute('ROLLBACK')
                except:
                    pass
            flash(f'Ошибка: {e}', 'error')
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    return redirect(url_for('order_detail', order_id=order_id))


# =============================================================================
# УПРАВЛЕНИЕ ПОЛЬЗОВАТЕЛЯМИ
# =============================================================================

@app.route('/manage_users')
@login_required
def manage_users():
    """Управление пользователями"""
    if current_user.role != 'admin':
        flash('Доступ запрещен! Только для администраторов.', 'error')
        return redirect(url_for('dashboard'))

    conn = None
    try:
        conn = get_db_connection()
        users = conn.execute('SELECT * FROM users ORDER BY role, username').fetchall()
        return render_template('manage_users.html', users=users, user=current_user)
    except Exception as e:
        flash(f'Ошибка при загрузке пользователей: {e}', 'error')
        return redirect(url_for('dashboard'))
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


@app.route('/add_user', methods=['POST'])
@login_required
def add_user():
    """Добавить пользователя"""
    if current_user.role != 'admin':
        flash('Доступ запрещен!', 'error')
        return redirect(url_for('dashboard'))

    username = request.form.get('username', '').strip()
    password = request.form.get('password', '').strip()
    full_name = request.form.get('full_name', '').strip()
    email = request.form.get('email', '').strip()
    phone = request.form.get('phone', '').strip()
    role = request.form.get('role', 'client').strip()

    if not all([username, password, full_name, email, role]):
        flash('Заполните все обязательные поля', 'error')
        return redirect(url_for('manage_users'))

    password_hash = generate_password_hash(password)

    # Используем lock для операции записи
    with db_write_lock:
        conn = None
        try:
            conn = get_db_connection()
            conn.execute('BEGIN IMMEDIATE')

            conn.execute('''
                INSERT INTO users (username, password_hash, role, full_name, email, phone)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (username, password_hash, role, full_name, email, phone))

            conn.execute('COMMIT')
            flash(f'Пользователь {username} успешно добавлен как {role}!', 'success')
        except sqlite3.IntegrityError:
            if conn:
                try:
                    conn.execute('ROLLBACK')
                except:
                    pass
            flash('Пользователь с таким именем уже существует', 'error')
        except Exception as e:
            if conn:
                try:
                    conn.execute('ROLLBACK')
                except:
                    pass
            flash(f'Ошибка при добавлении пользователя: {e}', 'error')
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    return redirect(url_for('manage_users'))


@app.route('/edit_user/<int:user_id>', methods=['GET', 'POST'])
@login_required
def edit_user(user_id):
    """Редактировать пользователя"""
    if current_user.role != 'admin':
        flash('Доступ запрещен! Только для администраторов.', 'error')
        return redirect(url_for('dashboard'))

    conn = None
    try:
        conn = get_db_connection()

        if request.method == 'POST':
            full_name = request.form.get('full_name', '').strip()
            email = request.form.get('email', '').strip()
            phone = request.form.get('phone', '').strip()
            role = request.form.get('role', 'client').strip()
            password = request.form.get('password', '').strip()

            if not all([full_name, email, role]):
                flash('Заполните все обязательные поля', 'error')
                return redirect(url_for('edit_user', user_id=user_id))

            # Используем lock для операции записи
            with db_write_lock:
                update_conn = None
                try:
                    update_conn = get_db_connection()
                    update_conn.execute('BEGIN IMMEDIATE')

                    if password:
                        password_hash = generate_password_hash(password)
                        update_conn.execute('''
                            UPDATE users
                            SET full_name = ?, email = ?, phone = ?, role = ?, password_hash = ?
                            WHERE id = ?
                        ''', (full_name, email, phone, role, password_hash, user_id))
                    else:
                        update_conn.execute('''
                            UPDATE users
                            SET full_name = ?, email = ?, phone = ?, role = ?
                            WHERE id = ?
                        ''', (full_name, email, phone, role, user_id))

                    update_conn.execute('COMMIT')
                    flash('Данные пользователя обновлены!', 'success')
                    return redirect(url_for('manage_users'))
                except Exception as e:
                    if update_conn:
                        try:
                            update_conn.execute('ROLLBACK')
                        except:
                            pass
                    flash(f'Ошибка: {e}', 'error')
                    return redirect(url_for('edit_user', user_id=user_id))
                finally:
                    if update_conn:
                        try:
                            update_conn.close()
                        except:
                            pass

        # GET запрос - показываем форму
        user_data = conn.execute(
            'SELECT * FROM users WHERE id = ?',
            (user_id,)
        ).fetchone()

        if not user_data:
            flash('Пользователь не найден', 'error')
            return redirect(url_for('manage_users'))

        return render_template('edit_user.html', user_data=user_data, user=current_user)

    except Exception as e:
        flash(f'Ошибка: {e}', 'error')
        return redirect(url_for('manage_users'))
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


@app.route('/delete_user/<int:user_id>')
@login_required
def delete_user(user_id):
    """Удалить пользователя"""
    if current_user.role != 'admin':
        flash('Доступ запрещен!', 'error')
        return redirect(url_for('dashboard'))

    if user_id == current_user.id:
        flash('Нельзя удалить самого себя!', 'error')
        return redirect(url_for('manage_users'))

    # Используем lock для операции записи
    with db_write_lock:
        conn = None
        try:
            conn = get_db_connection()
            conn.execute('BEGIN IMMEDIATE')

            # Проверяем наличие заявок
            orders_count = conn.execute(
                'SELECT COUNT(*) FROM orders WHERE client_id = ? OR manager_id = ?',
                (user_id, user_id)
            ).fetchone()[0]

            if orders_count > 0:
                conn.execute('ROLLBACK')
                flash('Нельзя удалить пользователя, у которого есть заявки!', 'error')
            else:
                # Удаляем уведомления пользователя
                conn.execute('DELETE FROM notifications WHERE user_id = ?', (user_id,))

                # Удаляем пользователя
                conn.execute('DELETE FROM users WHERE id = ?', (user_id,))

                conn.execute('COMMIT')
                flash('Пользователь удален!', 'success')

        except Exception as e:
            if conn:
                try:
                    conn.execute('ROLLBACK')
                except:
                    pass
            flash(f'Ошибка: {e}', 'error')
        finally:
            if conn:
                try:
                    conn.close()
                except:
                    pass

    return redirect(url_for('manage_users'))


# =============================================================================
# УВЕДОМЛЕНИЯ
# =============================================================================

@app.route('/notifications')
@login_required
def notifications():
    """Просмотр уведомлений"""
    conn = None
    try:
        conn = get_db_connection()

        notifications_list = conn.execute('''
            SELECT n.*, o.id as order_number
            FROM notifications n
            LEFT JOIN orders o ON n.order_id = o.id
            WHERE n.user_id = ?
            ORDER BY n.created_at DESC
            LIMIT 20
        ''', (current_user.id,)).fetchall()

        # Помечаем как прочитанные
        with db_write_lock:
            update_conn = None
            try:
                update_conn = get_db_connection()
                update_conn.execute('BEGIN IMMEDIATE')
                update_conn.execute(
                    'UPDATE notifications SET is_read = 1 WHERE user_id = ?',
                    (current_user.id,)
                )
                update_conn.execute('COMMIT')
            except:
                if update_conn:
                    try:
                        update_conn.execute('ROLLBACK')
                    except:
                        pass
            finally:
                if update_conn:
                    try:
                        update_conn.close()
                    except:
                        pass

        return render_template('notifications.html',
                               notifications=notifications_list,
                               user=current_user)
    except Exception as e:
        flash(f'Ошибка при загрузке уведомлений: {e}', 'error')
        return redirect(url_for('dashboard'))
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


@app.route('/notifications/count')
@login_required
def notifications_count():
    """Количество непрочитанных уведомлений (API)"""
    conn = None
    try:
        conn = get_db_connection()
        count = conn.execute(
            'SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0',
            (current_user.id,)
        ).fetchone()[0]
        return jsonify({'count': count})
    except:
        return jsonify({'count': 0})
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


# =============================================================================
# ОБРАБОТЧИКИ ОШИБОК
# =============================================================================

@app.errorhandler(sqlite3.OperationalError)
def handle_db_error(e):
    """Обработчик ошибок базы данных"""
    if "database is locked" in str(e):
        flash('Система занята, попробуйте еще раз через несколько секунд', 'error')
    else:
        flash(f'Ошибка базы данных: {str(e)[:100]}', 'error')
    return redirect(request.referrer or url_for('dashboard'))


@app.teardown_appcontext
def teardown_db(exception=None):
    """Закрывает соединение с БД после запроса"""
    close_thread_db_connection()


# =============================================================================
# ФУНКЦИЯ ОЧИСТКИ
# =============================================================================
def cleanup():
    """Очистка при завершении работы"""
    try:
        temp_files = ['cargo.db-wal', 'cargo.db-shm']
        for file in temp_files:
            if os.path.exists(file):
                try:
                    os.remove(file)
                except:
                    pass
    except:
        pass


atexit.register(cleanup)

# =============================================================================
# ЗАПУСК ПРИЛОЖЕНИЯ
# =============================================================================
if __name__ == '__main__':
    # Инициализация базы данных
    init_database()

    # Проверка и исправление структуры БД
    check_and_fix_database()

    print("=" * 50)
    print("🚀 CARGO SYSTEM - Версия 3.0 (Исправлены все блокировки БД)")
    print("=" * 50)
    print("✅ База данных инициализирована")
    print("✅ Структура БД проверена и исправлена")
    print("👤 Тестовые пользователи:")
    print("   👑 Администратор: admin / 123456")
    print("   👔 Менеджер: manager1 / 123456")
    print("   👤 Клиент: client1 / 123456")
    print("=" * 50)
    print("🛡️  Защита от блокировок БД:")
    print("   • Thread-safe соединения")
    print("   • Глобальные locks для операций записи")
    print("   • Автокоммит транзакции")
    print("   • Повторные попытки при блокировках")
    print("   • Асинхронные уведомления")
    print("=" * 50)
    print("🌐 Сервер запускается...")
    print("   Откройте в браузере: http://127.0.0.1:5000")
    print("=" * 50)

    # Запуск с оптимизированными настройками
    app.run(
        debug=False,  # ОТКЛЮЧИТЬ ДЕБАГ для предотвращения блокировок!
        host='127.0.0.1',
        port=5000,
        threaded=True,
        use_reloader=False  # ОТКЛЮЧИТЬ RELOADER - основная причина блокировок!
    )