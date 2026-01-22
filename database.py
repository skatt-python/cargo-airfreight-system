"""
Файл для работы с базой данных SQLite
Создает таблицы и добавляет тестовые данные
"""

import sqlite3
from werkzeug.security import generate_password_hash


def get_db_connection():
    """Создает подключение к базе данных"""
    conn = sqlite3.connect('cargo.db')
    conn.row_factory = sqlite3.Row  # Возвращает словари вместо кортежей
    return conn


def create_tables():
    """Создает все таблицы в базе данных"""
    print("🔄 Создаю таблицы в базе данных...")

    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Таблица пользователей
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('client', 'manager', 'admin')),
        full_name TEXT NOT NULL,
        email TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    print("✅ Таблица 'users' создана")

    # 2. Таблица заявок
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        client_id INTEGER NOT NULL,
        origin TEXT NOT NULL,
        destination TEXT NOT NULL,
        cargo_description TEXT NOT NULL,
        weight REAL NOT NULL,
        dimensions TEXT NOT NULL,
        status TEXT DEFAULT 'Новая',
        manager_id INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (client_id) REFERENCES users (id),
        FOREIGN KEY (manager_id) REFERENCES users (id)
    )
    ''')
    print("✅ Таблица 'orders' создана")

    # 3. Таблица комментариев
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS order_comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL,
        author_id INTEGER NOT NULL,
        comment_text TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (order_id) REFERENCES orders (id),
        FOREIGN KEY (author_id) REFERENCES users (id)
    )
    ''')
    print("✅ Таблица 'order_comments' создана")

    conn.commit()
    conn.close()
    print("🎉 Все таблицы успешно созданы!")


def add_test_data():
    """Добавляет тестовые данные в базу"""
    print("\n🔄 Добавляю тестовые данные...")

    conn = get_db_connection()
    cursor = conn.cursor()

    # Список тестовых пользователей (пароль для всех: 123456)
    test_users = [
        # (username, password, role, full_name, email)
        ('admin', '123456', 'admin', 'Александр Администраторов', 'admin@cargo.ru'),
        ('manager1', '123456', 'manager', 'Иван Менеджеров', 'manager1@cargo.ru'),
        ('manager2', '123456', 'manager', 'Петр Управляющий', 'manager2@cargo.ru'),
        ('client1', '123456', 'client', 'Сергей Клиентов', 'client1@mail.ru'),
        ('client2', '123456', 'client', 'Мария Заказчикова', 'client2@mail.ru'),
    ]

    users_added = 0
    for username, password, role, full_name, email in test_users:
        try:
            password_hash = generate_password_hash(password)
            cursor.execute('''
                INSERT INTO users (username, password_hash, role, full_name, email)
                VALUES (?, ?, ?, ?, ?)
            ''', (username, password_hash, role, full_name, email))
            print(f"  ✅ Добавлен {role}: {username} ({full_name})")
            users_added += 1
        except sqlite3.IntegrityError:
            print(f"  ⚠️  Пользователь {username} уже существует")

    # Тестовые заявки
    test_orders = [
        (4, 'Москва, Россия', 'Нью-Йорк, США', 'Электронные компоненты', 150.5, '120×80×60 см'),
        (4, 'Санкт-Петербург, Россия', 'Берлин, Германия', 'Медицинское оборудование', 200.0, '150×100×80 см'),
        (5, 'Казань, Россия', 'Дубай, ОАЭ', 'Одежда и текстиль', 300.0, '200×150×100 см'),
    ]

    orders_added = 0
    for client_id, origin, destination, description, weight, dimensions in test_orders:
        cursor.execute('''
            INSERT INTO orders (client_id, origin, destination, cargo_description, weight, dimensions)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (client_id, origin, destination, description, weight, dimensions))
        orders_added += 1
        print(f"  ✅ Добавлена заявка: {origin} → {destination}")

    conn.commit()
    conn.close()

    print(f"\n📊 Итог добавления данных:")
    print(f"   👤 Пользователей: {users_added}")
    print(f"   📦 Заявок: {orders_added}")
    print("🎉 Тестовые данные успешно добавлены!")


def init_database():
    """Основная функция инициализации базы данных"""
    print("=" * 50)
    print("🚀 ИНИЦИАЛИЗАЦИЯ БАЗЫ ДАННЫХ CARGO SYSTEM")
    print("=" * 50)

    try:
        # Шаг 1: Создаем таблицы
        create_tables()

        # Шаг 2: Добавляем тестовые данные
        add_test_data()

        print("\n" + "=" * 50)
        print("✅ БАЗА ДАННЫХ УСПЕШНО ПОДГОТОВЛЕНА!")
        print("=" * 50)
        print("\nТеперь можно запускать приложение:")
        print("1. Откройте файл app.py")
        print("2. Нажмите зеленый треугольник ▶️")
        print("3. Откройте браузер: http://127.0.0.1:5000")
        print("\nТестовые аккаунты:")
        print("👑 Администратор: admin / 123456")
        print("👨‍💼 Менеджер 1: manager1 / 123456")
        print("👨‍💼 Менеджер 2: manager2 / 123456")
        print("👤 Клиент 1: client1 / 123456")
        print("👤 Клиент 2: client2 / 123456")

    except Exception as e:
        print(f"\n❌ ОШИБКА при инициализации базы данных: {e}")
        print("Проверьте, что Python и библиотеки установлены корректно.")


if __name__ == "__main__":
    # Эта часть выполняется только при прямом запуске файла
    init_database()