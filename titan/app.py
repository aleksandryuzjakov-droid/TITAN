"""Titan: public catalogue and private request dashboard."""
import hashlib
import os
import secrets
import sqlite3
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from flask import Flask, abort, g, jsonify, redirect, render_template, request, session, url_for, send_from_directory
from werkzeug.security import check_password_hash

ROOT = Path(__file__).resolve().parent
STATUSES = {'new': 'Новая', 'working': 'В работе', 'done': 'Завершена'}

def create_app(test_config=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_mapping(DATA_DIR=os.environ.get('DATA_DIR', str(ROOT / 'data')),
        SESSION_COOKIE_NAME='titan_session', SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.environ.get('COOKIE_SECURE') == '1',
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8), MAX_CONTENT_LENGTH=16384,
        MAX_FORM_MEMORY_SIZE=16384, MAX_FORM_PARTS=20,
        ADMIN_HASH=os.environ.get('ADMIN_PASSWORD_HASH') or (ROOT / 'private/admin.hash').read_text().strip())
    if test_config:
        app.config.update(test_config)
    data = Path(app.config['DATA_DIR'])
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    key_path = data / 'session.key'
    if not key_path.exists():
        try:
            fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w') as f:
                f.write(secrets.token_hex(32))
        except FileExistsError:
            pass
    app.secret_key = key_path.read_text().strip()
    if len(app.secret_key) < 32:
        raise RuntimeError('Invalid session key')
    db_path = data / 'titan.sqlite3'
    with sqlite3.connect(db_path) as db:
        db.executescript('''
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS leads (id INTEGER PRIMARY KEY, created TEXT NOT NULL,
            name TEXT NOT NULL, contact TEXT NOT NULL, task TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new');
        CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS limits (key TEXT PRIMARY KEY, count INTEGER NOT NULL, expires REAL NOT NULL);
        ''')
    os.chmod(db_path, 0o600)

    def db():
        if 'db' not in g:
            g.db = sqlite3.connect(db_path, timeout=15)
            g.db.row_factory = sqlite3.Row
            g.db.create_function('fold', 1, lambda value: str(value).casefold())
        return g.db

    @app.teardown_appcontext
    def close_db(error=None):
        connection = g.pop('db', None)
        if connection:
            connection.close()

    def csrf():
        if 'csrf' not in session:
            session['csrf'] = secrets.token_urlsafe(32)
        return session['csrf']

    def authenticated():
        token = session.get('admin_token')
        if not isinstance(token, str):
            return False
        return db().execute('SELECT 1 FROM sessions WHERE token=? AND expires>?',
            (hashlib.sha256(token.encode()).hexdigest(), time.time())).fetchone() is not None

    def allowed(bucket, maximum, seconds, global_bucket=False):
        peer = '*' if global_bucket else (request.remote_addr or 'unknown')
        digest = hashlib.sha256((bucket + ':' + peer).encode()).hexdigest()
        now = time.time()
        connection = db()
        with connection:
            connection.execute('DELETE FROM limits WHERE expires < ?', (now,))
            connection.execute('DELETE FROM sessions WHERE expires < ?', (now,))
            row = connection.execute('''INSERT INTO limits(key,count,expires) VALUES (?,1,?)
                ON CONFLICT(key) DO UPDATE SET count=count+1 RETURNING count''',
                (digest, now + seconds)).fetchone()
        return row['count'] <= maximum

    @app.before_request
    def protect():
        if request.method == 'POST':
            supplied = request.headers.get('X-CSRF-Token', '') if request.is_json else request.form.get('csrf', '')
            expected = session.get('csrf', '')
            if not isinstance(supplied, str) or not expected or not secrets.compare_digest(supplied, expected):
                abort(400, 'Обновите страницу и повторите отправку.')

    @app.after_request
    def headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
        if request.path.startswith(('/admin', '/api')):
            response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        if app.config['SESSION_COOKIE_SECURE']:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        return response

    @app.get('/')
    def index():
        return send_from_directory(ROOT, 'index.html')

    @app.get('/assets/<path:filename>')
    def asset(filename):
        return send_from_directory(ROOT / 'assets', filename)

    @app.get('/api/csrf')
    def csrf_api():
        return jsonify(csrf=csrf())

    @app.post('/api/requests')
    def add_request():
        if not request.is_json:
            abort(415)
        payload = request.get_json()
        if not isinstance(payload, dict):
            abort(400)
        values = {}
        for name, minimum, maximum in [('name', 1, 100), ('phone', 3, 100), ('task', 0, 2000)]:
            value = payload.get(name, '')
            if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum or '\x00' in value:
                return jsonify(error='Проверьте имя, контакт и длину описания.'), 400
            values[name] = value.strip()
        if not allowed('leads', 10, 600):
            return jsonify(error='Слишком много заявок. Попробуйте через 10 минут.'), 429
        with db() as connection:
            cursor = connection.execute('INSERT INTO leads(created,name,contact,task) VALUES (?,?,?,?)',
                (datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'), values['name'], values['phone'], values['task']))
        return jsonify(ok=True, id=cursor.lastrowid), 201

    @app.route('/admin', methods=['GET', 'POST'], strict_slashes=False)
    def admin():
        if authenticated():
            return redirect(url_for('dashboard'))
        error = None
        code = 200
        if request.method == 'POST':
            if not allowed('login', 8, 900) or not allowed('login-global', 80, 900, True):
                error, code = 'Слишком много попыток. Повторите через 15 минут.', 429
            else:
                password = request.form.get('password', '')
                if len(password) <= 256 and check_password_hash(app.config['ADMIN_HASH'], password):
                    session.clear()
                    session.permanent = True
                    token = secrets.token_urlsafe(32)
                    session['admin_token'] = token
                    csrf()
                    with db() as connection:
                        connection.execute('INSERT INTO sessions VALUES (?,?)',
                            (hashlib.sha256(token.encode()).hexdigest(), time.time() + 28800))
                    return redirect(url_for('dashboard'), code=303)
                error, code = 'Неверный пароль.', 401
        return render_template('login.html', csrf=csrf(), error=error), code

    @app.get('/admin/requests')
    def dashboard():
        if not authenticated():
            return redirect(url_for('admin'))
        query = request.args.get('q', '')[:100].strip()
        status = request.args.get('status', '')
        page = max(1, min(request.args.get('page', 1, type=int), 1000000))
        clauses, params = [], []
        if query:
            clauses.append('(instr(fold(name), fold(?))>0 OR instr(fold(contact), fold(?))>0 OR instr(fold(task), fold(?))>0)')
            params += [query] * 3
        if status in STATUSES:
            clauses.append('status=?')
            params.append(status)
        where = ' WHERE ' + ' AND '.join(clauses) if clauses else ''
        total = db().execute('SELECT COUNT(*) FROM leads' + where, params).fetchone()[0]
        pages = max(1, (total + 29) // 30)
        page = min(page, pages)
        rows = db().execute('SELECT * FROM leads' + where + ' ORDER BY id DESC LIMIT 30 OFFSET ?', params + [(page-1)*30]).fetchall()
        counts = {r['status']: r['n'] for r in db().execute('SELECT status, COUNT(*) n FROM leads GROUP BY status')}
        return render_template('dashboard.html', rows=rows, statuses=STATUSES, counts=counts, total=total,
            page=page, pages=pages, q=query, status=status, csrf=csrf())

    @app.post('/admin/requests/<int:lead_id>/status')
    def change_status(lead_id):
        if not authenticated():
            abort(401)
        status = request.form.get('status')
        if status not in STATUSES:
            abort(400)
        with db() as connection:
            cursor = connection.execute('UPDATE leads SET status=? WHERE id=?', (status, lead_id))
        if not cursor.rowcount:
            abort(404)
        return redirect(url_for('dashboard'), code=303)

    @app.post('/admin/logout')
    def logout():
        token = session.get('admin_token', '')
        with db() as connection:
            connection.execute('DELETE FROM sessions WHERE token=?', (hashlib.sha256(token.encode()).hexdigest(),))
        session.clear()
        return redirect(url_for('admin'), code=303)

    @app.errorhandler(400)
    @app.errorhandler(413)
    @app.errorhandler(415)
    def bad_request(error):
        return jsonify(error='Не удалось принять данные. Обновите страницу и проверьте поля.'), error.code

    return app
