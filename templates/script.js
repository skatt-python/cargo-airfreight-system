// Ждем полной загрузки DOM
document.addEventListener('DOMContentLoaded', function() {

    // Элементы формы
    const loginForm = document.getElementById('loginForm');
    const usernameInput = document.getElementById('username');
    const passwordInput = document.getElementById('password');
    const showPasswordBtn = document.getElementById('showPassword');
    const rememberCheckbox = document.getElementById('remember');

    // Кнопки тестовых аккаунтов
    const useAccountBtns = document.querySelectorAll('.use-account-btn');

    // 1. Функция для показа/скрытия пароля
    showPasswordBtn.addEventListener('click', function() {
        const type = passwordInput.getAttribute('type') === 'password' ? 'text' : 'password';
        passwordInput.setAttribute('type', type);

        // Меняем иконку
        const icon = this.querySelector('i');
        if (type === 'text') {
            icon.classList.remove('fa-eye');
            icon.classList.add('fa-eye-slash');
        } else {
            icon.classList.remove('fa-eye-slash');
            icon.classList.add('fa-eye');
        }
    });

    // 2. Заполнение формы данными тестовых аккаунтов
    useAccountBtns.forEach(btn => {
        btn.addEventListener('click', function() {
            const accountCard = this.closest('.account-card');
            const username = accountCard.getAttribute('data-username');
            const password = accountCard.getAttribute('data-password');

            // Заполняем поля
            usernameInput.value = username;
            passwordInput.value = password;

            // Добавляем визуальный эффект
            accountCard.style.boxShadow = '0 0 0 3px rgba(106, 17, 203, 0.3)';
            accountCard.style.borderColor = '#6a11cb';

            // Убираем подсветку через 2 секунды
            setTimeout(() => {
                accountCard.style.boxShadow = '';
                accountCard.style.borderColor = '#e1e5ee';
            }, 2000);

            // Показываем уведомление
            showNotification(`Данные для ${username} заполнены!`, 'success');
        });
    });

    // 3. Обработка отправки формы
    loginForm.addEventListener('submit', function(e) {
        e.preventDefault();

        const username = usernameInput.value.trim();
        const password = passwordInput.value.trim();

        // Простая валидация
        if (!username || !password) {
            showNotification('Пожалуйста, заполните все поля', 'error');
            return;
        }

        if (password.length < 6) {
            showNotification('Пароль должен содержать минимум 6 символов', 'error');
            return;
        }

        // Имитация отправки данных
        showNotification('Выполняется вход...', 'info');

        // Запоминаем данные, если отмечен чекбокс
        if (rememberCheckbox.checked) {
            localStorage.setItem('rememberedUsername', username);
        } else {
            localStorage.removeItem('rememberedUsername');
        }

        // Имитация задержки сервера
        setTimeout(() => {
            // Проверка тестовых аккаунтов
            const testAccounts = {
                'admin': '123456',
                'manager1': '123456',
                'client1': '123456'
            };

            if (testAccounts[username] && testAccounts[username] === password) {
                showNotification(`Успешный вход! Добро пожаловать, ${username}!`, 'success');

                // Редирект на другую страницу (имитация)
                setTimeout(() => {
                    // В реальном приложении здесь будет window.location.href = 'dashboard.html';
                    console.log(`Редирект на dashboard для пользователя ${username}`);
                    // Для демонстрации просто показываем сообщение
                    alert(`Редирект на главную страницу для ${username}`);
                }, 1500);
            } else {
                showNotification('Неверное имя пользователя или пароль', 'error');
            }
        }, 1500);
    });

    // 4. Кнопка регистрации
    const registerBtn = document.querySelector('.register-btn');
    registerBtn.addEventListener('click', function() {
        showNotification('Перенаправление на страницу регистрации...', 'info');
        // В реальном приложении: window.location.href = 'register.html';
        setTimeout(() => {
            alert('Открывается страница регистрации клиента');
        }, 1000);
    });

    // 5. Ссылка "Забыли пароль"
    const forgotPasswordLink = document.querySelector('.forgot-password');
    forgotPasswordLink.addEventListener('click', function(e) {
        e.preventDefault();
        showNotification('Открывается форма восстановления пароля...', 'info');
        // В реальном приложении: window.location.href = 'forgot-password.html';
        setTimeout(() => {
            alert('Форма восстановления пароля');
        }, 1000);
    });

    // 6. Вспомогательная функция для уведомлений
    function showNotification(message, type = 'info') {
        // Удаляем предыдущие уведомления
        const existingNotification = document.querySelector('.notification');
        if (existingNotification) {
            existingNotification.remove();
        }

        // Создаем уведомление
        const notification = document.createElement('div');
        notification.className = `notification notification-${type}`;
        notification.innerHTML = `
            <div class="notification-content">
                <i class="fas ${getNotificationIcon(type)}"></i>
                <span>${message}</span>
            </div>
            <button class="notification-close"><i class="fas fa-times"></i></button>
        `;

        // Добавляем на страницу
        document.body.appendChild(notification);

        // Показываем с анимацией
        setTimeout(() => {
            notification.classList.add('show');
        }, 10);

        // Закрытие по кнопке
        notification.querySelector('.notification-close').addEventListener('click', () => {
            notification.classList.remove('show');
            setTimeout(() => {
                notification.remove();
            }, 300);
        });

        // Автоматическое закрытие через 5 секунд
        setTimeout(() => {
            if (notification.parentNode) {
                notification.classList.remove('show');
                setTimeout(() => {
                    if (notification.parentNode) {
                        notification.remove();
                    }
                }, 300);
            }
        }, 5000);
    }

    // 7. Функция для получения иконки уведомления
    function getNotificationIcon(type) {
        switch(type) {
            case 'success': return 'fa-check-circle';
            case 'error': return 'fa-exclamation-circle';
            case 'info': default: return 'fa-info-circle';
        }
    }

    // 8. Проверяем сохраненные данные
    const rememberedUsername = localStorage.getItem('rememberedUsername');
    if (rememberedUsername) {
        usernameInput.value = rememberedUsername;
        rememberCheckbox.checked = true;
    }

    // 9. Добавляем стили для уведомлений
    const style = document.createElement('style');
    style.textContent = `
        .notification {
            position: fixed;
            top: 20px;
            right: 20px;
            background: white;
            border-radius: 10px;
            padding: 18px 20px;
            box-shadow: 0 10px 25px rgba(0, 0, 0, 0.15);
            display: flex;
            align-items: center;
            justify-content: space-between;
            min-width: 300px;
            max-width: 400px;
            transform: translateX(150%);
            transition: transform 0.4s ease;
            z-index: 1000;
            border-left: 5px solid #6a11cb;
        }
        
        .notification.show {
            transform: translateX(0);
        }
        
        .notification-success {
            border-left-color: #28a745;
        }
        
        .notification-error {
            border-left-color: #dc3545;
        }
        
        .notification-info {
            border-left-color: #6a11cb;
        }
        
        .notification-content {
            display: flex;
            align-items: center;
            gap: 12px;
            flex: 1;
        }
        
        .notification-content i {
            font-size: 1.3rem;
        }
        
        .notification-success .notification-content i {
            color: #28a745;
        }
        
        .notification-error .notification-content i {
            color: #dc3545;
        }
        
        .notification-info .notification-content i {
            color: #6a11cb;
        }
        
        .notification-close {
            background: none;
            border: none;
            color: #999;
            cursor: pointer;
            font-size: 1rem;
            padding: 5px;
            margin-left: 15px;
            transition: color 0.3s;
        }
        
        .notification-close:hover {
            color: #333;
        }
        
        @media (max-width: 576px) {
            .notification {
                min-width: auto;
                width: calc(100% - 40px);
                max-width: none;
            }
        }
    `;
    document.head.appendChild(style);
    // Функция для автоматического обновления страницы после действий
document.addEventListener('DOMContentLoaded', function() {

    // 1. Автоматическое обновление уведомлений
    const updateNotifications = () => {
        const notificationBadge = document.querySelector('.badge');
        if (notificationBadge) {
            fetch('/notifications/count')
                .then(response => response.json())
                .then(data => {
                    if (data.count > 0) {
                        notificationBadge.textContent = data.count;
                        notificationBadge.style.display = 'inline-flex';
                    } else {
                        notificationBadge.style.display = 'none';
                    }
                })
                .catch(error => console.error('Ошибка обновления уведомлений:', error));
        }
    };

    // Обновляем каждые 30 секунд
    setInterval(updateNotifications, 30000);

    // 2. Автоматическое скрытие flash сообщений
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach(alert => {
        setTimeout(() => {
            if (alert.parentElement) {
                alert.style.opacity = '0';
                setTimeout(() => {
                    if (alert.parentElement) {
                        alert.remove();
                    }
                }, 300);
            }
        }, 5000);

        // Закрытие по клику
        const closeBtn = alert.querySelector('.alert-close');
        if (closeBtn) {
            closeBtn.addEventListener('click', function() {
                alert.style.opacity = '0';
                setTimeout(() => {
                    if (alert.parentElement) {
                        alert.remove();
                    }
                }, 300);
            });
        }
    });

    // 3. Подтверждение действий
    const confirmButtons = document.querySelectorAll('[data-confirm]');
    confirmButtons.forEach(button => {
        button.addEventListener('click', function(e) {
            const message = this.getAttribute('data-confirm');
            if (!confirm(message || 'Вы уверены?')) {
                e.preventDefault();
                e.stopPropagation();
            }
        });
    });

    // 4. Обновление статусов на странице заявок
    const statusSelects = document.querySelectorAll('.status-select');
    statusSelects.forEach(select => {
        select.addEventListener('change', function() {
            const form = this.closest('form');
            if (form) {
                form.submit();
            }
        });
    });

    // 5. Подсказки при наведении
    const tooltips = document.querySelectorAll('[data-tooltip]');
    tooltips.forEach(element => {
        element.addEventListener('mouseenter', function() {
            const tooltipText = this.getAttribute('data-tooltip');
            if (tooltipText) {
                const tooltip = document.createElement('div');
                tooltip.className = 'custom-tooltip';
                tooltip.textContent = tooltipText;
                tooltip.style.position = 'absolute';
                tooltip.style.background = '#333';
                tooltip.style.color = '#fff';
                tooltip.style.padding = '6px 10px';
                tooltip.style.borderRadius = '4px';
                tooltip.style.fontSize = '12px';
                tooltip.style.zIndex = '1000';
                tooltip.style.maxWidth = '200px';
                tooltip.style.whiteSpace = 'nowrap';

                const rect = this.getBoundingClientRect();
                tooltip.style.top = (rect.top - 35) + 'px';
                tooltip.style.left = (rect.left + rect.width / 2 - tooltip.offsetWidth / 2) + 'px';

                document.body.appendChild(tooltip);
                this.tooltipElement = tooltip;
            }
        });

        element.addEventListener('mouseleave', function() {
            if (this.tooltipElement) {
                this.tooltipElement.remove();
                this.tooltipElement = null;
            }
        });
    });

    // 6. Динамическое обновление счетчиков на dashboard
    if (window.location.pathname === '/dashboard') {
        const updateDashboardStats = () => {
            // Здесь можно добавить AJAX запросы для обновления статистики
            console.log('Обновление статистики dashboard...');
        };

        // Обновляем каждые 60 секунд
        setInterval(updateDashboardStats, 60000);
    }

    // 7. Автоматическое обновление страницы заявок
    if (window.location.pathname.includes('/order/')) {
        // Обновляем каждые 60 секунд
        setInterval(() => {
            if (!document.hidden) {
                window.location.reload();
            }
        }, 60000);
    }
});

// Функция для отправки форм через AJAX
function submitForm(form, successCallback = null) {
    const formData = new FormData(form);

    fetch(form.action, {
        method: form.method,
        body: formData
    })
    .then(response => response.text())
    .then(html => {
        // Если есть колбэк, вызываем его
        if (successCallback) {
            successCallback(html);
        } else {
            // Перезагружаем страницу
            window.location.reload();
        }
    })
    .catch(error => {
        console.error('Ошибка при отправке формы:', error);
        alert('Произошла ошибка при выполнении действия');
    });

    return false;
}
});