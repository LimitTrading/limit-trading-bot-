import asyncpg
from config import DATABASE_URL
from datetime import datetime, timedelta

pool = None

async def init_db():
    global pool
    pool = await asyncpg.create_pool(DATABASE_URL)
    
    async with pool.acquire() as conn:
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                username TEXT,
                referral_code TEXT UNIQUE,
                referred_by BIGINT,
                trial_used BOOLEAN DEFAULT FALSE,
                trial_start TIMESTAMP,
                subscription_end TIMESTAMP,
                created_at TIMESTAMP DEFAULT NOW()
            )
        ''')
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS signals_log (
                id SERIAL PRIMARY KEY,
                user_id BIGINT,
                signal_date DATE,
                signal_time TIMESTAMP DEFAULT NOW()
            )
        ''')
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS active_trades (
                id SERIAL PRIMARY KEY,
                user_id BIGINT,
                symbol TEXT,
                direction TEXT,
                entry DECIMAL,
                sl DECIMAL,
                tp DECIMAL,
                status TEXT DEFAULT 'active',
                result TEXT,
                pnl_percent DECIMAL,
                closed_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT NOW()
            )
        ''')
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS payments (
                id SERIAL PRIMARY KEY,
                user_id BIGINT,
                plan TEXT,
                amount DECIMAL,
                status TEXT DEFAULT 'pending',
                paid_at TIMESTAMP
            )
        ''')
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS referrals (
                id SERIAL PRIMARY KEY,
                referrer_id BIGINT,
                referred_id BIGINT,
                registered_at TIMESTAMP DEFAULT NOW(),
                paid BOOLEAN DEFAULT FALSE,
                paid_at TIMESTAMP,
                reward_given BOOLEAN DEFAULT FALSE
            )
        ''')
    print("✅ База данных инициализирована")

async def get_or_create_user(user_id: int, username: str = None, referred_by: int = None):
    async with pool.acquire() as conn:
        user = await conn.fetchrow('SELECT * FROM users WHERE user_id = $1', user_id)
        if not user:
            import random, string
            referral_code = 'EMA_' + ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
            await conn.execute('''
                INSERT INTO users (user_id, username, referral_code, referred_by)
                VALUES ($1, $2, $3, $4)
            ''', user_id, username, referral_code, referred_by)
            user = await conn.fetchrow('SELECT * FROM users WHERE user_id = $1', user_id)
        return dict(user)

async def check_subscription(user_id: int) -> dict:
    async with pool.acquire() as conn:
        user = await conn.fetchrow('SELECT * FROM users WHERE user_id = $1', user_id)
        if not user: return {'status': 'not_found'}
        
        now = datetime.now()
        if user['subscription_end'] and user['subscription_end'] > now:
            return {'status': 'premium', 'end_date': user['subscription_end'], 'days_left': (user['subscription_end'] - now).days}
        
        if user['trial_used'] and user['trial_start']:
            trial_end = user['trial_start'] + timedelta(days=3)
            if trial_end > now:
                today = now.date()
                signals_today = await conn.fetchval('SELECT COUNT(*) FROM signals_log WHERE user_id = $1 AND signal_date = $2', user_id, today)
                return {'status': 'trial', 'end_date': trial_end, 'hours_left': int((trial_end - now).total_seconds() / 3600), 'signals_today': signals_today, 'signals_limit': 3}
            else:
                return {'status': 'trial_expired'}
        
        if not user['trial_used']:
            return {'status': 'trial_available'}
        return {'status': 'expired'}

async def activate_trial(user_id: int):
    async with pool.acquire() as conn:
        await conn.execute('UPDATE users SET trial_used = TRUE, trial_start = NOW() WHERE user_id = $1', user_id)

async def log_signal(user_id: int):
    async with pool.acquire() as conn:
        await conn.execute('INSERT INTO signals_log (user_id, signal_date) VALUES ($1, CURRENT_DATE)', user_id)

async def get_signals_today(user_id: int) -> int:
    async with pool.acquire() as conn:
        count = await conn.fetchval('SELECT COUNT(*) FROM signals_log WHERE user_id = $1 AND signal_date = CURRENT_DATE', user_id)
        return count or 0

async def get_all_active_users() -> list:
    async with pool.acquire() as conn:
        now = datetime.now()
        today = now.date()
        premium_users = await conn.fetch('SELECT user_id FROM users WHERE subscription_end > $1', now)
        trial_users = await conn.fetch('''
            SELECT u.user_id FROM users u
            LEFT JOIN signals_log s ON u.user_id = s.user_id AND s.signal_date = $2
            WHERE u.trial_used = TRUE AND u.trial_start + INTERVAL '3 days' > $1
            GROUP BY u.user_id HAVING COUNT(s.id) < 3
        ''', now, today)
        return list(set([row['user_id'] for row in premium_users] + [row['user_id'] for row in trial_users]))

async def save_trade(user_id: int, symbol: str, direction: str, entry: float, sl: float, tp: float):
    async with pool.acquire() as conn:
        await conn.execute('''
            INSERT INTO active_trades (user_id, symbol, direction, entry, sl, tp, status)
            VALUES ($1, $2, $3, $4, $5, $6, 'active')
        ''', user_id, symbol, direction, entry, sl, tp)

async def get_active_trades():
    async with pool.acquire() as conn:
        rows = await conn.fetch('SELECT * FROM active_trades WHERE status = \'active\'')
        return [dict(row) for row in rows]

async def close_trade(trade_id: int, status: str, result: str, pnl: float):
    async with pool.acquire() as conn:
        await conn.execute('''
            UPDATE active_trades SET status = $1, result = $2, pnl_percent = $3, closed_at = NOW() WHERE id = $4
        ''', status, result, pnl, trade_id)

# === АДМИНСКИЕ И РЕФЕРАЛЬНЫЕ ФУНКЦИИ ===

async def get_bot_stats():
    async with pool.acquire() as conn:
        now = datetime.now()
        total = await conn.fetchval('SELECT COUNT(*) FROM users')
        premium = await conn.fetchval('SELECT COUNT(*) FROM users WHERE subscription_end > $1', now)
        trial = await conn.fetchval('SELECT COUNT(*) FROM users WHERE trial_used = TRUE AND trial_start + INTERVAL \'3 days\' > $1', now)
        return {'total': total, 'premium': premium, 'trial': trial}

async def add_subscription_manual(user_id: int, days: int):
    async with pool.acquire() as conn:
        user = await conn.fetchrow('SELECT subscription_end FROM users WHERE user_id = $1', user_id)
        now = datetime.now()
        if user and user['subscription_end'] and user['subscription_end'] > now:
            new_end = user['subscription_end'] + timedelta(days=days)
        else:
            new_end = now + timedelta(days=days)
        await conn.execute('UPDATE users SET subscription_end = $1, trial_used = TRUE WHERE user_id = $2', new_end, user_id)
        return new_end

async def get_all_users_for_broadcast():
    async with pool.acquire() as conn:
        rows = await conn.fetch('SELECT user_id FROM users')
        return [row['user_id'] for row in rows]

async def get_top_referrers(limit: int = 5):
    """Получить Топ рефереров текущего месяца (только оплативших)"""
    async with pool.acquire() as conn:
        current_month = datetime.now().strftime("%Y-%m")
        rows = await conn.fetch('''
            SELECT u.username, u.user_id, COUNT(r.id) as count
            FROM users u
            JOIN referrals r ON u.user_id = r.referrer_id
            WHERE r.paid = TRUE AND TO_CHAR(r.paid_at, 'YYYY-MM') = $1
            GROUP BY u.user_id, u.username
            ORDER BY count DESC
            LIMIT $2
        ''', current_month, limit)
        return [dict(row) for row in rows]

async def close_db():
    global pool
    if pool: await pool.close()
