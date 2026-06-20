"""
硬件回收通 - 二手硬件回收管理系统
Flask + SQLite 单文件后端
"""
import os
import re
import json
import hashlib
import secrets
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, request, jsonify, render_template, session, redirect, url_for, g

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, 'data')
DB_PATH = os.path.join(DATA_DIR, 'hardware.db')
os.makedirs(DATA_DIR, exist_ok=True)

import sqlite3

# ============================================================
# 数据库初始化
# ============================================================

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA journal_mode=WAL")
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            nickname TEXT,
            role TEXT DEFAULT 'member',
            permissions TEXT DEFAULT '[]',
            is_active INTEGER DEFAULT 1,
            created_by INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS inbound (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            barcode TEXT UNIQUE NOT NULL,
            original_sn TEXT DEFAULT '',
            category_id INTEGER,
            item_name TEXT NOT NULL,
            spec TEXT DEFAULT '',
            condition_grade TEXT DEFAULT 'B',
            quantity INTEGER DEFAULT 1,
            unit_price REAL DEFAULT 0,
            total_price REAL DEFAULT 0,
            recycler_id INTEGER,
            supplier TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            status TEXT DEFAULT 'in_stock',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS outbound (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            barcode TEXT NOT NULL,
            original_sn TEXT DEFAULT '',
            inbound_id INTEGER,
            sale_price REAL DEFAULT 0,
            buyer TEXT DEFAULT '',
            seller_id INTEGER,
            sale_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            notes TEXT DEFAULT '',
            is_returned INTEGER DEFAULT 0,
            return_reason TEXT DEFAULT '',
            return_date TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_inbound_barcode ON inbound(barcode);
        CREATE INDEX IF NOT EXISTS idx_inbound_original_sn ON inbound(original_sn);
        CREATE INDEX IF NOT EXISTS idx_outbound_barcode ON outbound(barcode);
        CREATE INDEX IF NOT EXISTS idx_outbound_original_sn ON outbound(original_sn);
    """)

    # 预设分类
    cats = ['硬盘', '内存', 'CPU', '显卡', '主板', '电源', '机箱', '显示器', '笔记本', '其他']
    for i, c in enumerate(cats):
        db.execute("INSERT OR IGNORE INTO categories (name, sort_order) VALUES (?, ?)", (c, i))

    # 预设超级管理员 admin / admin123
    pwd = hashlib.sha256('admin123'.encode()).hexdigest()
    db.execute("""
        INSERT OR IGNORE INTO users (username, password_hash, nickname, role, permissions)
        VALUES (?, ?, ?, ?, ?)
    """, ('admin', pwd, '超级管理员', 'superadmin', json.dumps([
        'inbound','outbound','return','view_reports','manage_users','manage_data'
    ])))

    db.commit()
    db.close()

init_db()

# ============================================================
# 工具函数
# ============================================================

def generate_barcode():
    """生成唯一条码: HW + 日期 + 随机码"""
    now = datetime.now()
    date_part = now.strftime('%Y%m%d')
    rand_part = secrets.token_hex(3).upper()
    return f"HW-{date_part}-{rand_part}"

def get_user():
    """获取当前登录用户"""
    if 'user_id' not in session:
        return None
    db = get_db()
    return db.execute("SELECT * FROM users WHERE id=? AND is_active=1", (session['user_id'],)).fetchone()

def login_required(f):
    """登录验证装饰器"""
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            if request.is_json or request.path.startswith('/api/'):
                return jsonify({'success': False, 'error': '未登录'}), 401
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    return decorated

def permission_required(perm):
    """权限验证装饰器"""
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            user = get_user()
            if not user:
                return jsonify({'success': False, 'error': '未登录'}), 401
            if user['role'] == 'superadmin':
                return f(*args, **kwargs)
            perms = json.loads(user['permissions'] or '[]')
            if perm not in perms:
                return jsonify({'success': False, 'error': '无此操作权限'}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator

# ============================================================
# 页面路由
# ============================================================

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect('/dashboard')
    return redirect('/login')

@app.route('/login')
def login_page():
    return render_template('login.html')

@app.route('/dashboard')
@login_required
def dashboard_page():
    return render_template('dashboard.html')

@app.route('/inbound')
@login_required
def inbound_page():
    return render_template('inbound.html')

@app.route('/inbound/list')
@login_required
def inbound_list_page():
    return render_template('inbound_list.html')

@app.route('/outbound')
@login_required
def outbound_page():
    return render_template('outbound.html')

@app.route('/outbound/list')
@login_required
def outbound_list_page():
    return render_template('outbound_list.html')

@app.route('/inventory')
@login_required
def inventory_page():
    return render_template('inventory.html')

@app.route('/scan')
@login_required
def scan_page():
    return render_template('scan.html')

@app.route('/users')
@login_required
def users_page():
    user = get_user()
    if user['role'] != 'superadmin':
        return redirect('/dashboard')
    return render_template('users.html')

@app.route('/settings')
@login_required
def settings_page():
    return render_template('settings.html')

# ============================================================
# PWA 路由
# ============================================================

@app.route('/manifest.json')
def manifest():
    return app.send_static_file('manifest.json')

@app.route('/sw.js')
def service_worker():
    return app.send_static_file('sw.js')

# ============================================================
# API - 认证
# ============================================================

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json()
    username = data.get('username', '').strip()
    password = data.get('password', '')

    if not username or not password:
        return jsonify({'success': False, 'error': '用户名和密码不能为空'})

    db = get_db()
    pwd_hash = hashlib.sha256(password.encode()).hexdigest()
    user = db.execute(
        "SELECT * FROM users WHERE username=? AND password_hash=? AND is_active=1",
        (username, pwd_hash)
    ).fetchone()

    if not user:
        return jsonify({'success': False, 'error': '用户名或密码错误'})

    session['user_id'] = user['id']
    session['username'] = user['username']
    session['role'] = user['role']
    session.permanent = True
    app.permanent_session_lifetime = timedelta(days=7)

    return jsonify({
        'success': True,
        'user': {
            'id': user['id'],
            'username': user['username'],
            'nickname': user['nickname'] or user['username'],
            'role': user['role'],
            'permissions': json.loads(user['permissions'] or '[]')
        }
    })

@app.route('/api/logout', methods=['POST'])
def api_logout():
    session.clear()
    return jsonify({'success': True})

@app.route('/api/me')
def api_me():
    user = get_user()
    if not user:
        return jsonify({'success': False, 'error': '未登录'}), 401
    return jsonify({
        'success': True,
        'user': {
            'id': user['id'],
            'username': user['username'],
            'nickname': user['nickname'] or user['username'],
            'role': user['role'],
            'permissions': json.loads(user['permissions'] or '[]')
        }
    })

@app.route('/api/change-password', methods=['POST'])
@login_required
def api_change_password():
    user = get_user()
    data = request.get_json()
    old_pwd = data.get('old_password', '')
    new_pwd = data.get('new_password', '')

    if not old_pwd or not new_pwd:
        return jsonify({'success': False, 'error': '密码不能为空'})
    if len(new_pwd) < 4:
        return jsonify({'success': False, 'error': '新密码至少4个字符'})

    db = get_db()
    old_hash = hashlib.sha256(old_pwd.encode()).hexdigest()
    if old_hash != user['password_hash']:
        return jsonify({'success': False, 'error': '原密码错误'})

    new_hash = hashlib.sha256(new_pwd.encode()).hexdigest()
    db.execute("UPDATE users SET password_hash=? WHERE id=?", (new_hash, user['id']))
    db.commit()
    return jsonify({'success': True, 'message': '密码修改成功'})

# ============================================================
# API - 入库
# ============================================================

@app.route('/api/inbound', methods=['POST'])
@login_required
@permission_required('inbound')
def api_inbound_create():
    user = get_user()
    data = request.get_json()

    original_sn = data.get('original_sn', '').strip()
    item_name = data.get('item_name', '').strip()
    if not item_name:
        return jsonify({'success': False, 'error': '物品名称不能为空'})

    # 如果有原厂条码，检查是否已入库
    if original_sn:
        db = get_db()
        existing = db.execute(
            "SELECT id, status, barcode FROM inbound WHERE original_sn=? AND original_sn!=''",
            (original_sn,)
        ).fetchone()
        if existing:
            if existing['status'] == 'in_stock':
                return jsonify({'success': False, 'error': f'该条码已入库(编号:{existing["barcode"]})，库存状态:在库，请勿重复录入'})
            elif existing['status'] == 'returned':
                # 退回来的，可以重新入库
                pass

    barcode = generate_barcode()
    category_id = data.get('category_id')
    spec = data.get('spec', '').strip()
    condition_grade = data.get('condition_grade', 'B')
    quantity = data.get('quantity', 1)
    unit_price = data.get('unit_price', 0)
    total_price = data.get('total_price', unit_price * quantity)
    supplier = data.get('supplier', '').strip()
    notes = data.get('notes', '').strip()

    db = get_db()
    db.execute("""
        INSERT INTO inbound (barcode, original_sn, category_id, item_name, spec, condition_grade,
                           quantity, unit_price, total_price, recycler_id, supplier, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (barcode, original_sn, category_id, item_name, spec, condition_grade,
          quantity, unit_price, total_price, user['id'], supplier, notes))
    db.commit()

    return jsonify({'success': True, 'barcode': barcode, 'message': '入库成功'})


@app.route('/api/inbound/list')
@login_required
def api_inbound_list():
    db = get_db()
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    status = request.args.get('status', '')
    category_id = request.args.get('category_id', '')
    keyword = request.args.get('keyword', '').strip()
    recycler_id = request.args.get('recycler_id', '')

    where = []
    params = []
    if status:
        where.append("i.status=?")
        params.append(status)
    if category_id:
        where.append("i.category_id=?")
        params.append(category_id)
    if keyword:
        where.append("(i.item_name LIKE ? OR i.barcode LIKE ? OR i.original_sn LIKE ? OR i.spec LIKE ?)")
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw, kw])
    if recycler_id:
        where.append("i.recycler_id=?")
        params.append(recycler_id)

    where_clause = " AND ".join(where) if where else "1=1"

    total = db.execute(f"SELECT COUNT(*) FROM inbound i WHERE {where_clause}", params).fetchone()[0]
    offset = (page - 1) * per_page
    rows = db.execute(f"""
        SELECT i.*, c.name as category_name, u.nickname as recycler_name
        FROM inbound i
        LEFT JOIN categories c ON i.category_id=c.id
        LEFT JOIN users u ON i.recycler_id=u.id
        WHERE {where_clause}
        ORDER BY i.created_at DESC
        LIMIT ? OFFSET ?
    """, params + [per_page, offset]).fetchall()

    return jsonify({
        'success': True,
        'data': [dict(r) for r in rows],
        'total': total,
        'page': page,
        'per_page': per_page
    })


@app.route('/api/inbound/<barcode>')
@login_required
def api_inbound_detail(barcode):
    db = get_db()
    row = db.execute("""
        SELECT i.*, c.name as category_name, u.nickname as recycler_name
        FROM inbound i
        LEFT JOIN categories c ON i.category_id=c.id
        LEFT JOIN users u ON i.recycler_id=u.id
        WHERE i.barcode=? OR i.original_sn=?
    """, (barcode, barcode)).fetchone()

    if not row:
        return jsonify({'success': False, 'error': '未找到该条码的入库记录'})

    # 查询出库记录
    outbounds = db.execute("""
        SELECT o.*, u.nickname as seller_name
        FROM outbound o
        LEFT JOIN users u ON o.seller_id=u.id
        WHERE o.barcode=? OR o.original_sn=?
        ORDER BY o.sale_date DESC
    """, (barcode, barcode)).fetchall()

    return jsonify({
        'success': True,
        'inbound': dict(row),
        'outbounds': [dict(o) for o in outbounds]
    })

# ============================================================
# API - 出库
# ============================================================

@app.route('/api/outbound', methods=['POST'])
@login_required
@permission_required('outbound')
def api_outbound_create():
    user = get_user()
    data = request.get_json()

    barcode_or_sn = data.get('barcode', '').strip()
    if not barcode_or_sn:
        return jsonify({'success': False, 'error': '请扫描或输入条码'})

    db = get_db()

    # 查找入库记录
    inbound = db.execute(
        "SELECT * FROM inbound WHERE (barcode=? OR original_sn=?) AND status='in_stock'",
        (barcode_or_sn, barcode_or_sn)
    ).fetchone()

    if not inbound:
        # 检查是否已经卖出了
        sold = db.execute(
            "SELECT * FROM inbound WHERE (barcode=? OR original_sn=?) AND status='sold'",
            (barcode_or_sn, barcode_or_sn)
        ).fetchone()
        if sold:
            return jsonify({'success': False, 'error': '该物品已售出，不可重复出库'})
        return jsonify({'success': False, 'error': '未找到该条码的在库物品'})

    sale_price = data.get('sale_price', 0)
    buyer = data.get('buyer', '').strip()
    notes = data.get('notes', '').strip()

    db.execute("""
        INSERT INTO outbound (barcode, original_sn, inbound_id, sale_price, buyer, seller_id, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (inbound['barcode'], inbound['original_sn'], inbound['id'],
          sale_price, buyer, user['id'], notes))

    db.execute("UPDATE inbound SET status='sold' WHERE id=?", (inbound['id'],))
    db.commit()

    profit = sale_price - (inbound['total_price'] or 0)
    return jsonify({
        'success': True,
        'message': '出库成功',
        'profit': round(profit, 2),
        'barcode': inbound['barcode']
    })


@app.route('/api/outbound/list')
@login_required
def api_outbound_list():
    db = get_db()
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    keyword = request.args.get('keyword', '').strip()
    is_returned = request.args.get('is_returned', '')

    where = []
    params = []
    if keyword:
        where.append("(o.barcode LIKE ? OR o.original_sn LIKE ? OR o.buyer LIKE ?)")
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw])
    if is_returned:
        where.append(f"o.is_returned={1 if is_returned == '1' else 0}")

    where_clause = " AND ".join(where) if where else "1=1"

    total = db.execute(f"SELECT COUNT(*) FROM outbound o WHERE {where_clause}", params).fetchone()[0]
    offset = (page - 1) * per_page
    rows = db.execute(f"""
        SELECT o.*, u.nickname as seller_name, i.item_name, i.spec, i.unit_price as cost_price,
               i.total_price as cost_total, c.name as category_name
        FROM outbound o
        LEFT JOIN users u ON o.seller_id=u.id
        LEFT JOIN inbound i ON o.inbound_id=i.id
        LEFT JOIN categories c ON i.category_id=c.id
        WHERE {where_clause}
        ORDER BY o.sale_date DESC
        LIMIT ? OFFSET ?
    """, params + [per_page, offset]).fetchall()

    return jsonify({
        'success': True,
        'data': [dict(r) for r in rows],
        'total': total,
        'page': page,
        'per_page': per_page
    })

# ============================================================
# API - 退货追溯 ⭐核心功能
# ============================================================

@app.route('/api/scan/<barcode>')
@login_required
def api_scan_trace(barcode):
    """扫码追溯：一扫就知道完整流转链路"""
    db = get_db()

    # 查入库记录
    inbound = db.execute("""
        SELECT i.*, c.name as category_name, u.nickname as recycler_name
        FROM inbound i
        LEFT JOIN categories c ON i.category_id=c.id
        LEFT JOIN users u ON i.recycler_id=u.id
        WHERE i.barcode=? OR i.original_sn=?
    """, (barcode, barcode)).fetchone()

    if not inbound:
        return jsonify({'success': False, 'error': '未找到该条码的任何记录'})

    # 查出库记录
    outbounds = db.execute("""
        SELECT o.*, u.nickname as seller_name
        FROM outbound o
        LEFT JOIN users u ON o.seller_id=u.id
        WHERE o.barcode=? OR o.original_sn=?
        ORDER BY o.sale_date DESC
    """, (barcode, barcode)).fetchall()

    return jsonify({
        'success': True,
        'inbound': dict(inbound),
        'outbounds': [dict(o) for o in outbounds],
        'trace': {
            'recycler': inbound['recycler_name'],
            'recycle_price': inbound['total_price'],
            'recycle_date': inbound['created_at'],
            'status': inbound['status'],
            'item_name': inbound['item_name'],
            'spec': inbound['spec'],
            'category': inbound['category_name'],
            'original_sn': inbound['original_sn'],
            'sales': [{
                'seller': o['seller_name'],
                'sale_price': o['sale_price'],
                'buyer': o['buyer'],
                'sale_date': o['sale_date'],
                'is_returned': o['is_returned'],
                'return_reason': o['return_reason'],
                'return_date': o['return_date']
            } for o in outbounds]
        }
    })


@app.route('/api/return', methods=['POST'])
@login_required
@permission_required('return')
def api_process_return():
    """处理退货"""
    user = get_user()
    data = request.get_json()

    barcode_or_sn = data.get('barcode', '').strip()
    outbound_id = data.get('outbound_id')  # 指定要退哪笔出库（可能同一个东西卖了多次）
    return_reason = data.get('return_reason', '').strip()

    if not barcode_or_sn:
        return jsonify({'success': False, 'error': '请扫描或输入条码'})

    db = get_db()

    # 查出库记录
    if outbound_id:
        outbound = db.execute(
            "SELECT * FROM outbound WHERE id=? AND is_returned=0",
            (outbound_id,)
        ).fetchone()
    else:
        # 找最新一笔未退的出库
        outbound = db.execute(
            "SELECT * FROM outbound WHERE (barcode=? OR original_sn=?) AND is_returned=0 ORDER BY sale_date DESC LIMIT 1",
            (barcode_or_sn, barcode_or_sn)
        ).fetchone()

    if not outbound:
        return jsonify({'success': False, 'error': '未找到该条码的未退货出库记录'})

    # 标记退货
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    db.execute("""
        UPDATE outbound SET is_returned=1, return_reason=?, return_date=?
        WHERE id=?
    """, (return_reason, now, outbound['id']))

    # 恢复库存状态
    db.execute("UPDATE inbound SET status='returned' WHERE barcode=?", (outbound['barcode'],))
    db.commit()

    return jsonify({
        'success': True,
        'message': '退货处理成功，库存已恢复',
        'outbound_id': outbound['id']
    })

# ============================================================
# API - 库存 & 报表
# ============================================================

@app.route('/api/inventory')
@login_required
def api_inventory():
    db = get_db()
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    status = request.args.get('status', '')
    category_id = request.args.get('category_id', '')
    keyword = request.args.get('keyword', '').strip()

    where = []
    params = []
    if status:
        where.append("i.status=?")
        params.append(status)
    if category_id:
        where.append("i.category_id=?")
        params.append(category_id)
    if keyword:
        where.append("(i.item_name LIKE ? OR i.barcode LIKE ? OR i.original_sn LIKE ? OR i.spec LIKE ?)")
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw, kw])

    where_clause = " AND ".join(where) if where else "1=1"

    total = db.execute(f"SELECT COUNT(*) FROM inbound i WHERE {where_clause}", params).fetchone()[0]
    offset = (page - 1) * per_page
    rows = db.execute(f"""
        SELECT i.*, c.name as category_name, u.nickname as recycler_name
        FROM inbound i
        LEFT JOIN categories c ON i.category_id=c.id
        LEFT JOIN users u ON i.recycler_id=u.id
        WHERE {where_clause}
        ORDER BY i.created_at DESC
        LIMIT ? OFFSET ?
    """, params + [per_page, offset]).fetchall()

    return jsonify({
        'success': True,
        'data': [dict(r) for r in rows],
        'total': total,
        'page': page,
        'per_page': per_page
    })


@app.route('/api/stats')
@login_required
def api_stats():
    db = get_db()
    this_month = datetime.now().strftime('%Y-%m')

    # 总库存
    total_stock = db.execute("SELECT COUNT(*) FROM inbound WHERE status='in_stock'").fetchone()[0]

    # 本月回收
    month_inbound = db.execute(
        "SELECT COUNT(*), COALESCE(SUM(total_price),0) FROM inbound WHERE created_at LIKE ?",
        (f"{this_month}%",)
    ).fetchone()

    # 本月销售
    month_outbound = db.execute(
        "SELECT COUNT(*), COALESCE(SUM(sale_price),0) FROM outbound WHERE sale_date LIKE ? AND is_returned=0",
        (f"{this_month}%",)
    ).fetchone()

    # 本月退货
    month_return = db.execute(
        "SELECT COUNT(*) FROM outbound WHERE return_date LIKE ? AND is_returned=1",
        (f"{this_month}%",)
    ).fetchone()

    # 总销售额
    total_sales = db.execute("SELECT COALESCE(SUM(sale_price),0) FROM outbound WHERE is_returned=0").fetchone()[0]
    total_cost = db.execute("SELECT COALESCE(SUM(total_price),0) FROM inbound").fetchone()[0]
    total_profit = total_sales - total_cost

    return jsonify({
        'success': True,
        'stats': {
            'total_stock': total_stock,
            'month_inbound_count': month_inbound[0],
            'month_inbound_amount': round(month_inbound[1], 2),
            'month_outbound_count': month_outbound[0],
            'month_outbound_amount': round(month_outbound[1], 2),
            'month_return_count': month_return[0],
            'total_sales': round(total_sales, 2),
            'total_cost': round(total_cost, 2),
            'total_profit': round(total_profit, 2)
        }
    })

# ============================================================
# API - 用户管理
# ============================================================

@app.route('/api/users', methods=['GET'])
@login_required
def api_users_list():
    user = get_user()
    if user['role'] != 'superadmin':
        return jsonify({'success': False, 'error': '无权限'}), 403

    db = get_db()
    rows = db.execute("""
        SELECT id, username, nickname, role, permissions, is_active, created_at
        FROM users ORDER BY role DESC, id ASC
    """).fetchall()

    users_list = []
    for r in rows:
        u = dict(r)
        u['permissions'] = json.loads(u['permissions'] or '[]')
        users_list.append(u)

    return jsonify({'success': True, 'users': users_list})


@app.route('/api/users', methods=['POST'])
@login_required
def api_users_create():
    user = get_user()
    if user['role'] != 'superadmin':
        return jsonify({'success': False, 'error': '无权限'}), 403

    data = request.get_json()
    username = data.get('username', '').strip()
    password = data.get('password', '').strip()
    nickname = data.get('nickname', '').strip() or username
    role = data.get('role', 'member')
    permissions = data.get('permissions', [])

    if not username or len(username) < 2:
        return jsonify({'success': False, 'error': '用户名至少2个字符'})
    if not password or len(password) < 4:
        return jsonify({'success': False, 'error': '密码至少4个字符'})

    db = get_db()
    existing = db.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
    if existing:
        return jsonify({'success': False, 'error': '用户名已存在'})

    if role not in ('admin', 'member'):
        role = 'member'

    valid_perms = ['inbound','outbound','return','view_reports','manage_users','manage_data']
    permissions = [p for p in permissions if p in valid_perms]

    pwd_hash = hashlib.sha256(password.encode()).hexdigest()
    db.execute("""
        INSERT INTO users (username, password_hash, nickname, role, permissions, created_by)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (username, pwd_hash, nickname, role, json.dumps(permissions), user['id']))
    db.commit()

    return jsonify({'success': True, 'message': '用户创建成功'})


@app.route('/api/users/<int:user_id>', methods=['PUT'])
@login_required
def api_users_update(user_id):
    user = get_user()
    if user['role'] != 'superadmin':
        return jsonify({'success': False, 'error': '无权限'}), 403

    data = request.get_json()
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not target:
        return jsonify({'success': False, 'error': '用户不存在'})
    if target['role'] == 'superadmin' and target['id'] != user['id']:
        return jsonify({'success': False, 'error': '不能修改超级管理员'})

    updates = []
    params = []

    if 'nickname' in data:
        updates.append("nickname=?")
        params.append(data['nickname'].strip())

    if 'is_active' in data:
        updates.append("is_active=?")
        params.append(1 if data['is_active'] else 0)

    if 'permissions' in data and target['role'] != 'superadmin':
        valid_perms = ['inbound','outbound','return','view_reports','manage_users','manage_data']
        perms = [p for p in data['permissions'] if p in valid_perms]
        updates.append("permissions=?")
        params.append(json.dumps(perms))

    if 'password' in data and data['password']:
        if len(data['password']) < 4:
            return jsonify({'success': False, 'error': '密码至少4个字符'})
        updates.append("password_hash=?")
        params.append(hashlib.sha256(data['password'].encode()).hexdigest())

    if updates:
        params.append(user_id)
        db.execute(f"UPDATE users SET {', '.join(updates)} WHERE id=?", params)
        db.commit()

    return jsonify({'success': True, 'message': '用户更新成功'})


@app.route('/api/categories')
@login_required
def api_categories():
    db = get_db()
    rows = db.execute("SELECT * FROM categories ORDER BY sort_order").fetchall()
    return jsonify({'success': True, 'categories': [dict(r) for r in rows]})


# ============================================================
# 启动
# ============================================================

if __name__ == '__main__':
    import sys
    port = int(os.environ.get('PORT', 8080))
    print("\n" + "="*50)
    print("  硬件回收通 v1.0")
    print("  二手硬件回收管理系统")
    print("  默认超级管理员: admin / admin123")
    print(f"  运行端口: {port}")
    print("="*50 + "\n")
    # 生产模式用 gunicorn 启动，开发模式直接用 flask
    if '--dev' in sys.argv:
        app.run(host='0.0.0.0', port=port, debug=True)
    else:
        app.run(host='0.0.0.0', port=port, debug=False)
