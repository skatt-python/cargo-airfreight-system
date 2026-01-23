from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3

app = Flask(__name__)
app.secret_key = 'cargo-secret-key-2024'

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

class User(UserMixin):
    def __init__(self, id, username, role, full_name):
        self.id = id
        self.username = username
        self.role = role
        self.full_name = full_name

@login_manager.user_loader
def load_user(user_id):
    conn = get_db_connection()
    user_data = conn.execute('SELECT id, username, role, full_name FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()
    if user_data:
        return User(user_data[0], user_data[1], user_data[2], user_data[3])
    return None

def get_db_connection():
    conn = sqlite3.connect('cargo.db')
    conn.row_factory = sqlite3.Row
    return conn

# =============== ОСНОВНЫЕ МАРШРУТЫ ===============
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db_connection()
        user_data = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()
        
        if user_data and check_password_hash(user_data['password_hash'], password):
            user = User(user_data['id'], user_data['username'], user_data['role'], user_data['full_name'])
            login_user(user)
            flash(f'✅ Добро пожаловать, {user.full_name}!')
            return redirect(url_for('dashboard'))
        flash('❌ Неверные данные')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        full_name = request.form['full_name']
        email = request.form['email']
        
        password_hash = generate_password_hash(password)
        
        try:
            conn = get_db_connection()
            conn.execute('INSERT INTO users (username, password_hash, role, full_name, email) VALUES (?, ?, ?, ?, ?)',
                        (username, password_hash, 'client', full_name, email))
            conn.commit()
            conn.close()
            flash('✅ Регистрация успешна!')
            return redirect(url_for('login'))
        except:
            flash('❌ Ошибка регистрации')
    
    return render_template('register.html')

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html', user=current_user)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('✅ Вы вышли из системы')
    return redirect(url_for('login'))

# =============== ЗАЯВКИ ===============
@app.route('/create_order', methods=['GET', 'POST'])
@login_required
def create_order():
    if current_user.role != 'client':
        flash('❌ Только клиенты')
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        origin = request.form['origin']
        destination = request.form['destination']
        cargo_description = request.form['cargo_description']
        weight = float(request.form['weight'])
        dimensions = request.form['dimensions']
        
        conn = get_db_connection()
        conn.execute('INSERT INTO orders (client_id, origin, destination, cargo_description, weight, dimensions) VALUES (?, ?, ?, ?, ?, ?)',
                    (current_user.id, origin, destination, cargo_description, weight, dimensions))
        conn.commit()
        conn.close()
        flash('✅ Заявка создана!')
        return redirect(url_for('my_orders'))
    
    return render_template('create_order.html')

@app.route('/my_orders')
@login_required
def my_orders():
    conn = get_db_connection()
    
    if current_user.role == 'client':
        orders = conn.execute('''
            SELECT o.*, u.full_name as manager_name FROM orders o 
            LEFT JOIN users u ON o.manager_id = u.id 
            WHERE o.client_id = ? ORDER BY o.created_at DESC
        ''', (current_user.id,)).fetchall()
    elif current_user.role == 'manager':
        orders = conn.execute('''
            SELECT o.*, c.full_name as client_name FROM orders o 
            JOIN users c ON o.client_id = c.id 
            WHERE o.manager_id = ? ORDER BY o.created_at DESC
        ''', (current_user.id,)).fetchall()
    else:  # admin
        orders = conn.execute('''
            SELECT o.*, c.full_name as client_name, m.full_name as manager_name 
            FROM orders o JOIN users c ON o.client_id = c.id 
            LEFT JOIN users m ON o.manager_id = m.id ORDER BY o.created_at DESC
        ''').fetchall()
    
    conn.close()
    return render_template('orders.html', orders=orders, user=current_user)

@app.route('/order/<int:order_id>')
@login_required
def order_detail(order_id):
    conn = get_db_connection()
    
    order = conn.execute('''
        SELECT o.*, c.full_name as client_name, m.full_name as manager_name
        FROM orders o LEFT JOIN users c ON o.client_id = c.id
        LEFT JOIN users m ON o.manager_id = m.id WHERE o.id = ?
    ''', (order_id,)).fetchone()
    
    if not order:
        flash('❌ Заявка не найдена')
        return redirect(url_for('my_orders'))
    
    # Проверка прав
    if current_user.role == 'client' and order['client_id'] != current_user.id:
        flash('❌ Нет доступа')
        return redirect(url_for('my_orders'))
    
    if current_user.role == 'manager' and order['manager_id'] != current_user.id:
        flash('❌ Нет доступа')
        return redirect(url_for('my_orders'))
    
    # Менеджеры для назначения
    managers = []
    if current_user.role == 'admin':
        managers = conn.execute('SELECT id, full_name FROM users WHERE role = "manager"').fetchall()
    
    # Комментарии
    comments = conn.execute('''
        SELECT oc.*, u.full_name as author_name FROM order_comments oc
        JOIN users u ON oc.author_id = u.id WHERE oc.order_id = ?
        ORDER BY oc.created_at DESC
    ''', (order_id,)).fetchall()
    
    conn.close()
    
    return render_template('order_detail.html', order=order, managers=managers, comments=comments)

# =============== НАЗНАЧЕНИЕ МЕНЕДЖЕРА ===============
@app.route('/assign_manager/<int:order_id>', methods=['POST'])
@login_required
def assign_manager(order_id):
    if current_user.role != 'admin':
        flash('❌ Только админ')
        return redirect(url_for('dashboard'))
    
    manager_id = request.form['manager_id']
    
    conn = get_db_connection()
    
    # Проверяем что это менеджер
    manager = conn.execute('SELECT * FROM users WHERE id = ? AND role = "manager"', (manager_id,)).fetchone()
    if not manager:
        flash('❌ Не менеджер')
        return redirect(url_for('order_detail', order_id=order_id))
    
    # Назначаем
    conn.execute('UPDATE orders SET manager_id = ?, status = "В работе" WHERE id = ?', (manager_id, order_id))
    conn.commit()
    conn.close()
    
    flash(f'✅ Менеджер {manager["full_name"]} назначен!')
    return redirect(url_for('order_detail', order_id=order_id))

# =============== ИЗМЕНЕНИЕ СТАТУСА ===============
@app.route('/update_status/<int:order_id>', methods=['POST'])
@login_required
def update_status(order_id):
    if current_user.role not in ['manager', 'admin']:
        flash('❌ Нет прав')
        return redirect(url_for('dashboard'))
    
    new_status = request.form['status']
    
    conn = get_db_connection()
    
    # Проверяем права менеджера
    if current_user.role == 'manager':
        order = conn.execute('SELECT * FROM orders WHERE id = ?', (order_id,)).fetchone()
        if order['manager_id'] != current_user.id:
            flash('❌ Не ваш заказ')
            return redirect(url_for('order_detail', order_id=order_id))
    
    # Обновляем статус
    conn.execute('UPDATE orders SET status = ? WHERE id = ?', (new_status, order_id))
    conn.commit()
    conn.close()
    
    flash(f'✅ Статус изменен на "{new_status}"')
    return redirect(url_for('order_detail', order_id=order_id))

# =============== КОММЕНТАРИИ ===============
@app.route('/add_comment/<int:order_id>', methods=['POST'])
@login_required
def add_comment(order_id):
    comment_text = request.form['comment_text']
    
    if not comment_text.strip():
        flash('❌ Пустой комментарий')
        return redirect(url_for('order_detail', order_id=order_id))
    
    conn = get_db_connection()
    
    # Проверяем доступ
    order = conn.execute('SELECT * FROM orders WHERE id = ?', (order_id,)).fetchone()
    if not order:
        flash('❌ Заявка не найдена')
        return redirect(url_for('my_orders'))
    
    if current_user.role == 'client' and order['client_id'] != current_user.id:
        flash('❌ Нет доступа')
        return redirect(url_for('my_orders'))
    
    if current_user.role == 'manager' and order['manager_id'] != current_user.id:
        flash('❌ Нет доступа')
        return redirect(url_for('my_orders'))
    
    # Добавляем комментарий
    conn.execute('INSERT INTO order_comments (order_id, author_id, comment_text) VALUES (?, ?, ?)',
                (order_id, current_user.id, comment_text))
    conn.commit()
    conn.close()
    
    flash('✅ Комментарий добавлен')
    return redirect(url_for('order_detail', order_id=order_id))

# =============== УПРАВЛЕНИЕ ПОЛЬЗОВАТЕЛЯМИ ===============
@app.route('/manage_users')
@login_required
def manage_users():
    if current_user.role != 'admin':
        flash('❌ Только админ')
        return redirect(url_for('dashboard'))
    
    conn = get_db_connection()
    users = conn.execute('SELECT * FROM users ORDER BY role, username').fetchall()
    conn.close()
    
    return render_template('manage_users.html', users=users, user=current_user)

@app.route('/add_user', methods=['POST'])
@login_required
def add_user():
    if current_user.role != 'admin':
        flash('❌ Только админ')
        return redirect(url_for('dashboard'))
    
    username = request.form['username']
    password = request.form['password']
    full_name = request.form['full_name']
    email = request.form['email']
    role = request.form['role']
    
    password_hash = generate_password_hash(password)
    
    try:
        conn = get_db_connection()
        conn.execute('INSERT INTO users (username, password_hash, role, full_name, email) VALUES (?, ?, ?, ?, ?)',
                    (username, password_hash, role, full_name, email))
        conn.commit()
        conn.close()
        flash(f'✅ Пользователь {username} добавлен')
    except:
        flash('❌ Ошибка добавления')
    
    return redirect(url_for('manage_users'))

@app.route('/edit_user/<int:user_id>', methods=['GET', 'POST'])
@login_required
def edit_user(user_id):
    if current_user.role != 'admin':
        flash('❌ Только админ')
        return redirect(url_for('dashboard'))
    
    conn = get_db_connection()
    
    if request.method == 'POST':
        full_name = request.form['full_name']
        email = request.form['email']
        role = request.form['role']
        password = request.form.get('password', '')
        
        if password:
            password_hash = generate_password_hash(password)
            conn.execute('UPDATE users SET full_name = ?, email = ?, role = ?, password_hash = ? WHERE id = ?',
                        (full_name, email, role, password_hash, user_id))
        else:
            conn.execute('UPDATE users SET full_name = ?, email = ?, role = ? WHERE id = ?',
                        (full_name, email, role, user_id))
        
        conn.commit()
        conn.close()
        flash('✅ Данные обновлены')
        return redirect(url_for('manage_users'))
    
    user = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()
    
    if not user:
        flash('❌ Пользователь не найден')
        return redirect(url_for('manage_users'))
    
    return render_template('edit_user.html', user=user)

@app.route('/delete_user/<int:user_id>')
@login_required
def delete_user(user_id):
    if current_user.role != 'admin':
        flash('❌ Только админ')
        return redirect(url_for('dashboard'))
    
    if user_id == current_user.id:
        flash('❌ Нельзя удалить себя')
        return redirect(url_for('manage_users'))
    
    conn = get_db_connection()
    
    # Проверяем заявки
    orders_count = conn.execute('SELECT COUNT(*) FROM orders WHERE client_id = ? OR manager_id = ?',
                               (user_id, user_id)).fetchone()[0]
    
    if orders_count > 0:
        flash('❌ У пользователя есть заявки')
    else:
        conn.execute('DELETE FROM users WHERE id = ?', (user_id,))
        conn.commit()
        flash('✅ Пользователь удален')
    
    conn.close()
    return redirect(url_for('manage_users'))

# =============== ЗАПУСК ===============
if __name__ == '__main__':
    print("=" * 50)
    print("🚀 CARGO SYSTEM запускается...")
    print("Откройте: http://127.0.0.1:5000")
    print("Тестовые аккаунты:")
    print("👑 Админ: admin / 123456")
    print("👨‍💼 Менеджер: manager1 / 123456")
    print("👤 Клиент: client1 / 123456")
    print("=" * 50)
    app.run(debug=True)
