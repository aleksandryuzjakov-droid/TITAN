# ТИТАН

Сайт каталога станков с сервером заявок и закрытой панелью управления.

## Локальный запуск

```bash
cd titan
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python server.py
```

Откройте `http://127.0.0.1:8000/`. Панель заявок: `http://127.0.0.1:8000/admin`.

Пароль для первой настройки уже сохранён в `private/admin.hash` как хеш, а не обычным текстом. Рабочие данные появляются в папке `data/`: SQLite-база и ключ серверной сессии. Не публикуйте эту папку в Git или в архиве для сайта.

Для настоящего домена `TitanGraver.com` нужен хостинг/VPS или платформа деплоя. На прокси с HTTPS задайте `COOKIE_SECURE=1`, а перед запуском замените `private/admin.hash` на хеш нового пароля через `werkzeug.security.generate_password_hash`.

## Проверка

```bash
python -m pytest -q tests
```

## Структура

- `index.html` — публичная страница.
- `assets/css/styles.css` — стили публичной страницы.
- `assets/js/main.js` — интерактивность и отправка заявок на сервер.
- `app.py` — Flask-сервер, API заявок и панель администратора.
- `templates/` — страницы входа и списка заявок.
- `assets/css/admin.css` — стили панели.
- `private/admin.hash` — хеш пароля администратора.
- `data/` — создаётся автоматически при первом запуске.
