# helpers.py - Вспомогательные функции для шаблонов

def can_see_price_button(user, order):
    """Проверяет, может ли пользователь видеть кнопку предложения цены"""
    if not user or not order:
        return False

    # Только менеджеры и админы могут предлагать цену
    if user.role not in ['manager', 'admin']:
        return False

    # Заявка должна быть в статусе "В работе" или "Новая" с назначенным менеджером
    if order['status'] != 'В работе':
        return False

    # Если пользователь менеджер, проверяем что он назначен на заявку
    if user.role == 'manager':
        return order['manager_id'] == user.id

    # Админы всегда могут предложить цену
    return True


def can_assign_manager(user, order):
    """Проверяет, может ли пользователь назначать менеджера"""
    if not user or not order:
        return False

    # Только админы могут назначать менеджеров
    if user.role != 'admin':
        return False

    # Менеджер еще не назначен
    return order['manager_id'] is None


def can_take_order(user, order):
    """Проверяет, может ли менеджер взять заявку в работу"""
    if not user or not order:
        return False

    # Только менеджеры могут брать заявки
    if user.role != 'manager':
        return False

    # Заявка должна быть в статусе "Новая" и без менеджера
    return order['status'] == 'Новая' and order['manager_id'] is None


def can_change_status(user, order):
    """Проверяет, может ли пользователь изменять статус"""
    if not user or not order:
        return False

    # Менеджеры и админы могут изменять статус
    if user.role not in ['manager', 'admin']:
        return False

    # Нельзя изменять статус доставленных или отмененных заявок
    if order['status'] in ['Доставлен', 'Отменена']:
        return False

    # Если пользователь менеджер, проверяем что он назначен на заявку
    if user.role == 'manager':
        return order['manager_id'] == user.id

    # Админы всегда могут изменять статус
    return True