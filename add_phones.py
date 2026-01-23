import sqlite3

def add_phone_numbers():
    conn = sqlite3.connect('cargo.db')
    cursor = conn.cursor()
    
    # Телефоны для пользователей
    phone_numbers = {
        'admin': '+7 (123) 456-78-90',
        'manager1': '+7 (987) 654-32-10',
        'manager2': '+7 (999) 888-77-66',
        'client1': '+7 (111) 222-33-44',
        'client2': '+7 (555) 666-77-88'
    }
    
    print("📱 Добавление телефонных номеров пользователям...")
    print("="*50)
    
    for username, phone in phone_numbers.items():
        # Проверяем, есть ли уже телефон
        cursor.execute('SELECT phone FROM users WHERE username = ?', (username,))
        current_phone = cursor.fetchone()[0]
        
        if not current_phone:
            cursor.execute('UPDATE users SET phone = ? WHERE username = ?', (phone, username))
            print(f"✅ Добавлен телефон для {username}: {phone}")
        else:
            print(f"ℹ️ У {username} уже есть телефон: {current_phone}")
    
    conn.commit()
    conn.close()
    
    print("="*50)
    print("🎯 Обновление завершено!")

if __name__ == '__main__':
    add_phone_numbers()
