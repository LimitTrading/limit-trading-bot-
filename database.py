import psycopg2
from datetime import datetime, timedelta
from config import DATABASE_URL

def get_db_connection():
    """Получить соединение с базой данных"""
    return psycopg2.connect(DATABASE_URL)

def init_db():
    """Инициализация таблиц БД"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id BIGINT PRIMARY KEY,
            username TEXT,
            referred_by BIGINT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS subscriptions (
            user_id BIGINT PRIMARY KEY,
            end_date TIMESTAMP NOT NULL,
            is_trial BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS signals_log (
            id SERIAL PRIMARY KEY,
            user_id BIGINT,
            symbol TEXT,
            direction TEXT,
            timeframe TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    conn.close()
    print("✅ База данных инициализирована")

def get_or_create_user(user_id, username=None, referred_by=None):
    """Создать или получить пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO users (user_id, username, referred_by) 
        VALUES (%s, %s, %s)
        ON CONFLICT (user_id) DO UPDATE SET username = COALESCE(EXCLUDED.username, users.username)
    ''', (user_id, username, referred_by))
    conn.commit()
    conn.close()

def check_subscription(user_id):
    """Проверить статус подписки пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT end_date, is_trial FROM subscriptions WHERE user_id = %s', (user_id,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return {'status': 'none'}
    
    end_date, is_trial = row
    now = datetime.now()
    
    if end_date < now:
        return {'status': 'expired'}
    
    days_left = (end_date - now).days
    hours_left = (end_date - now).total_seconds() / 3600
    status = 'trial' if is_trial else 'premium'
    
    return {
        'status': status,
        'end_date': end_date,
        'days_left': days_left,
        'hours_left': hours_left
    }

def activate_trial(user_id):
    """Активировать триал на 3 дня"""
    conn = get_db_connection()
    cursor = conn.cursor()
    end_date = datetime.now() + timedelta(days=3)
    cursor.execute('''
        INSERT INTO subscriptions (user_id, end_date, is_trial) 
        VALUES (%s, %s, TRUE)
        ON CONFLICT (user_id) DO UPDATE SET end_date = %s, is_trial = TRUE
    ''', (user_id, end_date, end_date))
    conn.commit()
    conn.close()

def add_subscription(user_id, days):
    """Добавить подписку и начислить 50% бонус рефереру"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Добавляем подписку текущему пользователю
    end_date = datetime.now() + timedelta(days=days)
    cursor.execute('''
        INSERT INTO subscriptions (user_id, end_date, is_trial) 
        VALUES (%s, %s, FALSE)
        ON CONFLICT (user_id) DO UPDATE SET end_date = subscriptions.end_date + INTERVAL '1 day' * %s, is_trial = FALSE
    ''', (user_id, end_date, days))
    
    # 2. Проверяем, есть ли у пользователя реферер
    cursor.execute('SELECT referred_by FROM users WHERE user_id = %s', (user_id,))
    ref_row = cursor.fetchone()
    
    if ref_row and ref_row[0] is not None:
        referrer_id = ref_row[0]
        bonus_days = days / 2 # 50% от времени
        
        # Начисляем бонус рефереру
        bonus_end_date = datetime.now() + timedelta(days=bonus_days)
        cursor.execute('''
            INSERT INTO subscriptions (user_id, end_date, is_trial) 
            VALUES (%s, %s, FALSE)
            ON CONFLICT (user_id) DO UPDATE SET end_date = subscriptions.end_date + INTERVAL '1 day' * %s, is_trial = FALSE
        ''', (referrer_id, bonus_end_date, bonus_days))
        print(f"✅ Начислен бонус {bonus_days} дней рефереру {referrer_id}")
    
    conn.commit()
    conn.close()
    return end_date

def remove_subscription(user_id):
    """Полностью удалить подписку пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM subscriptions WHERE user_id = %s', (user_id,))
    conn.commit()
    conn.close()

def get_all_subscribers():
    """Получить список всех активных подписчиков"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT user_id FROM subscriptions WHERE end_date > NOW()')
    users = [row[0] for row in cursor.fetchall()]
    conn.close()
    return users

def get_all_users_for_notify():
    """Получить список всех пользователей для рассылки (включая триалы)"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT user_id FROM users')
    users = [row[0] for row in cursor.fetchall()]
    conn.close()
    return users

def reset_referrals():
    """Заглушка для конкурса (чтобы не ломать main.py)"""
    pass

def get_signals_today(user_id):
    """Получить количество сигналов, отправленных пользователю сегодня"""
    conn = get_db_connection()
    cursor = conn.cursor()
    today = datetime.now().date()
    cursor.execute('''
        SELECT COUNT(*) FROM signals_log 
        WHERE user_id = %s AND DATE(created_at) = %s
    ''', (user_id, today))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def log_signal(user_id, symbol, direction, timeframe):
    """Записать отправленный сигнал в лог"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO signals_log (user_id, symbol, direction, timeframe) 
        VALUES (%s, %s, %s, %s)
    ''', (user_id, symbol, direction, timeframe))
    conn.commit()
    conn.close()

def get_all_users():
    """Получить список всех пользователей"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT user_id FROM users')
    users = [row[0] for row in cursor.fetchall()]
    conn.close()
    return users

def get_top_referrers(limit=5):
    """Получить топ рефереров (считаем только ОПЛАЧЕННЫЕ подписки)"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT u.referred_by, COUNT(*) as count
        FROM users u
        JOIN subscriptions s ON u.user_id = s.user_id
        WHERE u.referred_by IS NOT NULL AND s.is_trial = FALSE
        GROUP BY u.referred_by
        ORDER BY count DESC
        LIMIT %s
    ''', (limit,))
    result = cursor.fetchall()
    conn.close()
    return [{'user_id': row[0], 'count': row[1]} for row in result]

def get_bot_stats():
    """Получить статистику бота"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('SELECT COUNT(*) FROM users')
    total = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM subscriptions WHERE is_trial = TRUE AND end_date > NOW()")
    trial = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM subscriptions WHERE is_trial = FALSE AND end_date > NOW()")
    premium = cursor.fetchone()[0]
    
    conn.close()
    
    return {
        'total': total,
        'trial': trial,
        'premium': premium
    }
