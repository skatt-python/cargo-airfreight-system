import sqlite3

def update_database():
    conn = sqlite3.connect('cargo.db')
    cursor = conn.cursor()
    
    print("🔄 Обновление базы данных...")
    print("="*50)
    
    # Добавляем новые статусы
    try:
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                order_id INTEGER,
                message TEXT NOT NULL,
                is_read INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id),
                FOREIGN KEY (order_id) REFERENCES orders (id)
            )
        ''')
        print("✅ Таблица 'notifications' создана")
    except Exception as e:
        print(f"ℹ️ Таблица 'notifications': {e}")
    
    # Таблица истории изменений заявок
    try:
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS order_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                old_value TEXT,
                new_value TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (order_id) REFERENCES orders (id),
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
        ''')
        print("✅ Таблица 'order_history' создана")
    except Exception as e:
        print(f"ℹ️ Таблица 'order_history': {e}")
    
    # Добавляем новые статусы в orders
    try:
        # Сначала создаем временную таблицу с новым статусом
        cursor.execute('''
            CREATE TABLE orders_new (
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
                need_pickup INTEGER DEFAULT 0,
                need_delivery INTEGER DEFAULT 0,
                shipper_type TEXT DEFAULT "physical",
                shipper_name TEXT,
                shipper_phone TEXT,
                shipper_address TEXT,
                shipper_company TEXT,
                shipper_inn TEXT,
                consignee_type TEXT DEFAULT "physical",
                consignee_name TEXT,
                consignee_phone TEXT,
                consignee_address TEXT,
                consignee_company TEXT,
                consignee_inn TEXT,
                price REAL,
                price_proposed_at TIMESTAMP,
                price_accepted INTEGER DEFAULT 0,
                price_rejected INTEGER DEFAULT 0,
                price_responded_at TIMESTAMP,
                is_archived INTEGER DEFAULT 0,
                archived_at TIMESTAMP,
                FOREIGN KEY (client_id) REFERENCES users (id),
                FOREIGN KEY (manager_id) REFERENCES users (id)
            )
        ''')
        
        # Копируем данные из старой таблицы
        cursor.execute('''
            INSERT INTO orders_new 
            SELECT *, 0, NULL FROM orders
        ''')
        
        # Удаляем старую таблицу
        cursor.execute('DROP TABLE orders')
        
        # Переименовываем новую таблицу
        cursor.execute('ALTER TABLE orders_new RENAME TO orders')
        
        print("✅ Таблица 'orders' обновлена с новыми полями")
    except Exception as e:
        print(f"ℹ️ Обновление таблицы 'orders': {e}")
    
    conn.commit()
    conn.close()
    
    print("="*50)
    print("🎉 База данных успешно обновлена!")

if __name__ == '__main__':
    update_database()
