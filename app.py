from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import hashlib
import secrets
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup
import sys

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)


class DateManager:
    def __init__(self, custom_date=None):
        self.custom_date = None
        if custom_date:
            try:
                self.custom_date = datetime.strptime(custom_date, '%Y-%m-%d')
            except ValueError:
                print(f"Ошибка формата даты: {custom_date}")

    def get_date(self):
        return self.custom_date or datetime.now()


def init_db():
    conn = sqlite3.connect('olympiads.db')
    c = conn.cursor()

    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        notify_days INTEGER DEFAULT 7,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')

    c.execute('SELECT COUNT(*) FROM users')
    if c.fetchone()[0] == 0:
        test_password = hash_password('test123')
        c.execute('INSERT INTO users (username, password) VALUES (?, ?)',
                  ('test', test_password))
        print("Создан тестовый пользователь: логин 'test', пароль 'test123'")

    conn.commit()
    conn.close()


def hash_password(password):
    salt = secrets.token_hex(8)
    return salt + ':' + hashlib.sha256((salt + password).encode()).hexdigest()


def verify_password(password, hashed):
    if ':' not in hashed:
        return False
    salt, hash_val = hashed.split(':')
    return hash_val == hashlib.sha256((salt + password).encode()).hexdigest()


class OlympiadParser:
    def __init__(self, date_manager):
        self.date_manager = date_manager
        self.url = "https://postypashki.ru/ecwd_calendar/calendar/"

    def fetch_and_parse(self):
        try:
            response = requests.get(self.url, timeout=10)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, 'html.parser')

            events = []
            calendar_table = soup.find('table', class_='ecwd_calendar_container')

            if not calendar_table:
                print("Таблица календаря не найдена")
                return self._get_demo_data()

            day_cells = calendar_table.find_all('td', attrs={'data-date': True})

            for cell in day_cells:
                date_str = cell.get('data-date', '').strip()

                if not date_str or not date_str[0].isdigit():
                    continue

                if date_str.count('-') == 2:
                    year, month, day = date_str.split('-')
                    date_str = f"{year}-{month}-{day.zfill(2)}"

                events_list = cell.find('ul', class_='events')
                if not events_list:
                    continue

                event_items = events_list.find_all('li')
                for event_item in event_items:
                    event_link = event_item.find('a')
                    if not event_link:
                        continue

                    event_title_elem = event_link.find('span')
                    event_title = event_title_elem.text.strip() if event_title_elem else event_link.text.strip()
                    event_url = event_link.get('href', '#')

                    events.append({
                        'date': date_str,
                        'title': event_title,
                        'link': event_url
                    })

            events.sort(key=lambda x: x['date'])
            print(f"Найдено {len(events)} олимпиад")
            return events

        except Exception as e:
            print(f"Ошибка парсинга: {e}")
            return self._get_demo_data()


    def _get_demo_data(self):
        base_date = self.date_manager.get_date()
        demo_data = [
            {'date': '2025-12-01', 'title': 'Отбор – когнитивные технологии 2',
             'link': 'https://postypashki.ru/event/отбор-когнитивные-технологии-2/'},
            {'date': '2025-12-07', 'title': 'Отбор – Технокубок 2',
             'link': 'https://postypashki.ru/event/отбор-технокубок-2/'},
            {'date': '2025-12-12', 'title': 'Отбор – Шаг в будущее (математика)',
             'link': 'https://postypashki.ru/event/отбор-шаг-в-будущее-математика-3/'},
            {'date': '2025-12-14', 'title': 'Отбор – когнитивные технологии 3',
             'link': 'https://postypashki.ru/event/отбор-когнитивные-технологии-3/'},
            {'date': '2025-12-16', 'title': 'Отбор – Вузовская олимпиада по информатике 1',
             'link': 'https://postypashki.ru/event/отбор-вузовская-олимпиада-по-информа/'},
            {'date': '2025-12-22', 'title': 'Отбор – Технокубок 3',
             'link': 'https://postypashki.ru/event/отбор-технокубок-3/'}
        ]

        current_year = base_date.year
        for item in demo_data:
            original_date = datetime.strptime(item['date'], '%Y-%m-%d')
            new_date = original_date.replace(year=current_year)
            item['date'] = new_date.strftime('%Y-%m-%d')

        print(f"Используются демо-данные ({len(demo_data)} олимпиад)")
        return demo_data


@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return render_template('index.html')


@app.route('/register', methods=['POST'])
def register():
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '').strip()

    if not username or not password:
        flash('Заполните все поля')
        return redirect(url_for('index'))

    if len(password) < 6:
        flash('Пароль должен быть не менее 6 символов')
        return redirect(url_for('index'))

    hashed_pw = hash_password(password)

    conn = sqlite3.connect('olympiads.db')
    c = conn.cursor()

    try:
        c.execute('INSERT INTO users (username, password) VALUES (?, ?)',
                  (username, hashed_pw))
        user_id = c.lastrowid
        conn.commit()

        session['user_id'] = user_id
        session['username'] = username
        session.permanent = True

        flash(f'Регистрация успешна! Добро пожаловать, {username}')
        return redirect(url_for('dashboard'))

    except sqlite3.IntegrityError:
        flash('Пользователь с таким именем уже существует')
    except Exception as e:
        flash(f'Ошибка регистрации: {str(e)}')
    finally:
        conn.close()

    return redirect(url_for('index'))


@app.route('/login', methods=['POST'])
def login():
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '').strip()

    if not username or not password:
        flash('Заполните все поля')
        return redirect(url_for('index'))

    conn = sqlite3.connect('olympiads.db')
    c = conn.cursor()

    try:
        c.execute('SELECT id, password FROM users WHERE username = ?', (username,))
        user = c.fetchone()

        if user and verify_password(password, user[1]):
            user_id = user[0]

            session['user_id'] = user_id
            session['username'] = username
            session.permanent = True

            flash(f'Добро пожаловать, {username}!')
            return redirect(url_for('dashboard'))
        else:
            flash('Неверное имя пользователя или пароль')

    except Exception as e:
        flash(f'Ошибка входа: {str(e)}')
    finally:
        conn.close()

    return redirect(url_for('index'))


@app.route('/dashboard', methods=['GET', 'POST'])
def dashboard():
    if 'user_id' not in session:
        flash('Сначала войдите в систему')
        return redirect(url_for('index'))

    user_id = session['user_id']
    username = session.get('username', 'Пользователь')

    custom_date = request.args.get('date')
    date_manager = DateManager(custom_date)

    conn = sqlite3.connect('olympiads.db')
    c = conn.cursor()

    c.execute('SELECT notify_days FROM users WHERE id = ?', (user_id,))
    result = c.fetchone()
    notify_days = result[0] if result else 7

    if request.method == 'POST':
        days = request.form.get('days', type=int)
        if days and 1 <= days <= 365:
            c.execute('UPDATE users SET notify_days = ? WHERE id = ?',
                      (days, user_id))
            conn.commit()
            notify_days = days
            flash(f'Настройки сохранены: уведомления за {days} дней')

    conn.close()

    parser = OlympiadParser(date_manager)
    all_olympiads = parser.fetch_and_parse()
    current_date = date_manager.get_date()

    upcoming = []
    for olympiad in all_olympiads:
        try:
            olympiad_date = datetime.strptime(olympiad['date'], '%Y-%m-%d')
            days_diff = (olympiad_date - current_date).days
            if 0 <= days_diff <= notify_days:
                olympiad['days_left'] = days_diff
                upcoming.append(olympiad)
        except:
            continue

    return render_template('dashboard.html',
                           username=username,
                           olympiads=upcoming,
                           notify_days=notify_days,
                           current_date=current_date.strftime('%Y-%m-%d'),
                           olympiad_count=len(upcoming))


@app.route('/all_olympiads')
def all_olympiads():
    if 'user_id' not in session:
        flash('Сначала войдите в систему')
        return redirect(url_for('index'))

    custom_date = request.args.get('date')
    date_manager = DateManager(custom_date)
    parser = OlympiadParser(date_manager)

    all_olymp = parser.fetch_and_parse()

    return render_template('all_olympiads.html',
                           olympiads=all_olymp,
                           count=len(all_olymp))


@app.route('/help')
def help_page():
    help_text = """
    Уведомления об олимпиадах - Справка

    1. РЕГИСТРАЦИЯ И ВХОД:
       - Зарегистрируйтесь на главной странице
       - Или используйте тестового пользователя:
         Логин: test
         Пароль: test123

    2. ЛИЧНЫЙ КАБИНЕТ:
       - Настройте количество дней для уведомлений
       - Просматривайте ближайшие олимпиады

    3. ВСЕ ОЛИМПИАДЫ:
       - Полный список из календаря

    4. КАСТОМНАЯ ДАТА:
       - Добавьте ?date=ГГГГ-ММ-ДД к URL
       - Пример: /dashboard?date=2024-12-01
    """
    return f'<pre>{help_text}</pre>'


@app.route('/logout')
def logout():
    username = session.get('username', '')
    session.clear()
    flash(f'Вы вышли из системы. До свидания, {username}!')
    return redirect(url_for('index'))


if __name__ == '__main__':
    custom_date = None
    if len(sys.argv) > 1:
        for i, arg in enumerate(sys.argv):
            if arg in ['--date', '-d'] and i + 1 < len(sys.argv):
                custom_date = sys.argv[i + 1]
            elif arg in ['--help', '-h']:
                print("""
Использование: python app.py [опции]

Опции:
  --date, -d YYYY-MM-DD   Установить кастомную дату
  --help, -h              Показать эту справку

Примеры:
  python app.py                    # Запуск с текущей датой
  python app.py --date 2024-12-01  # Запуск с датой 1 декабря 2024
                """)
                sys.exit(0)

    print("=" * 50)
    print("Инициализация приложения...")
    init_db()

    print(f"Запуск с датой: {custom_date or 'текущая'}")
    print(f"Сервер доступен по адресу: http://localhost:5000")
    print("=" * 50)

    app.run(debug=True, host='0.0.0.0', port=5000, use_reloader=False)