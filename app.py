from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
import csv, os, io, uuid
from datetime import datetime
from functools import wraps
import pymysql
from config import Config
from models import db, User, Material, InventoryLog, CompetitionRecord, ChatMessage, PendingProfileUpdate, MeetingRecord, MeetingAttachment
from sqlalchemy import func

app = Flask(__name__)
app.config.from_object(Config)
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024
db.init_app(app)

UPLOAD_FOLDER = app.config['UPLOAD_FOLDER']
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def ensure_mysql_database_exists():
    """Auto-create MySQL database before SQLAlchemy metadata init."""
    db_cfg = app.config.get('DB_CONFIG', {})
    if not db_cfg:
        return

    conn = None
    try:
        conn = pymysql.connect(
            host=db_cfg.get('host', '127.0.0.1'),
            port=int(db_cfg.get('port', 3306)),
            user=db_cfg.get('user', 'root'),
            password=db_cfg.get('password', ''),
            charset=db_cfg.get('charset', 'utf8mb4'),
            autocommit=True,
        )
        with conn.cursor() as cursor:
            db_name = db_cfg.get('database', 'ykzc_system')
            charset = db_cfg.get('charset', 'utf8mb4')
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                f"DEFAULT CHARACTER SET {charset}"
            )
    finally:
        if conn:
            conn.close()


def ensure_mysql_schema_compatibility():
    """Auto-fix legacy column widths for smoother deployment upgrades."""
    db_cfg = app.config.get('DB_CONFIG', {})
    if not db_cfg:
        return

    conn = None
    try:
        conn = pymysql.connect(
            host=db_cfg.get('host', '127.0.0.1'),
            port=int(db_cfg.get('port', 3306)),
            user=db_cfg.get('user', 'root'),
            password=db_cfg.get('password', ''),
            database=db_cfg.get('database', 'ykzc_system'),
            charset=db_cfg.get('charset', 'utf8mb4'),
            autocommit=True,
        )
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT CHARACTER_MAXIMUM_LENGTH
                FROM information_schema.columns
                WHERE table_schema=%s AND table_name='user' AND column_name='password_hash'
                """,
                (db_cfg.get('database', 'ykzc_system'),),
            )
            row = cursor.fetchone()
            if row and row[0] and int(row[0]) < 255:
                cursor.execute(
                    "ALTER TABLE `user` MODIFY COLUMN `password_hash` VARCHAR(255) NULL"
                )
    finally:
        if conn:
            conn.close()


ensure_mysql_database_exists()
with app.app_context():
    db.create_all()
ensure_mysql_schema_compatibility()


class CompGroup:
    def __init__(self, name, date):
        self.name = name
        self.date = date
        self.records = []


def get_semester(dt):
    year = dt.year
    month = dt.month
    if 2 <= month <= 7:
        return f"{year - 1}-{year}学年 春季学期"
    elif month == 1:
        return f"{year - 1}-{year}学年 秋季学期"
    else:
        return f"{year}-{year + 1}学年 秋季学期"


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录', 'danger')
            return redirect(url_for('login'))
        user = db.session.get(User, session['user_id'])
        if not user or user.password_hash != session.get('pwd_hash'):
            session.clear()
            flash('密码已被重置或登录过期，请重新登录。', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)

    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get('is_admin'):
            flash('需要管理员权限', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)

    return wrapper


@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        student_id = request.form['student_id']
        if User.query.filter_by(student_id=student_id).first():
            flash('学号已存在', 'danger')
            return redirect(url_for('register'))
        user = User(
            student_id=student_id, name=request.form['name'],
            major=request.form['major'], grade=request.form['grade'],
            class_name=request.form['class_name'], phone=request.form['phone']
        )
        user.set_password(request.form['password'])
        db.session.add(user)
        db.session.commit()
        flash('注册成功！请登录', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(student_id=request.form['student_id']).first()
        if user and check_password_hash(user.password_hash, request.form['password']):
            session['user_id'] = user.id
            session['student_id'] = user.student_id
            session['name'] = user.name
            session['is_admin'] = user.is_admin
            session['pwd_hash'] = user.password_hash
            session.permanent = True
            return redirect(url_for('dashboard'))
        flash('学号或密码错误', 'danger')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.context_processor
def inject_shared_data():
    """Make shared data and current endpoint available in all templates."""
    from flask import request
    if session.get('user_id'):
        pending_count = PendingProfileUpdate.query.filter_by(status='pending').count()
        member_count = User.query.count()
    else:
        pending_count = 0
        member_count = 0
    return dict(
        pending_count=pending_count,
        member_count=member_count,
        _endpoint=request.endpoint or '',
    )


@app.route('/upgrade', methods=['POST'])
@login_required
def upgrade():
    if request.form['invite_code'] == 'yqj13378151525':
        user = db.session.get(User, session['user_id'])
        user.is_admin = True
        db.session.commit()
        session['is_admin'] = True
        flash('🎉 已成为管理员', 'success')
    else:
        flash('邀请码错误', 'danger')
    return redirect(url_for('profile'))


@app.route('/admin/upgrade_to_admin/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def upgrade_to_admin(user_id):
    user = User.query.get_or_404(user_id)
    user.is_admin = True
    db.session.commit()
    flash(f'{user.name} 已成为管理员', 'success')
    return redirect(url_for('admin_users'))


@app.route('/dashboard')
@login_required
def dashboard():
    total_items = db.session.query(func.sum(Material.stock)).filter(Material.stock > 0).scalar() or 0
    total_types = Material.query.count()
    pending_returns = InventoryLog.query.filter_by(status='pending').count()
    member_count = User.query.count()
    pending_approvals = PendingProfileUpdate.query.filter_by(status='pending').count()
    if session.get('is_admin'):
        total_logs = InventoryLog.query.count()
        my_meetings_count = MeetingRecord.query.count()
    else:
        total_logs = InventoryLog.query.filter_by(user_id=session['user_id']).count()
        user_name = session.get('name', '')
        my_meetings_count = MeetingRecord.query.filter(
            MeetingRecord.participants.ilike(f'%{user_name}%')
        ).count()
    return render_template(
        'dashboard.html',
        total_items=total_items,
        total_types=total_types,
        total_logs=total_logs,
        pending_returns=pending_returns,
        member_count=member_count,
        pending_approvals=pending_approvals,
        my_meetings_count=my_meetings_count,
    )


@app.route('/inventory')
@login_required
def inventory():
    q = request.args.get('q', '').strip()
    category = request.args.get('category', '').strip()

    query = Material.query
    if q:
        query = query.filter(
            db.or_(Material.name.ilike(f'%{q}%'), Material.category.ilike(f'%{q}%'))
        )
    if category:
        query = query.filter(Material.category == category)

    materials = query.order_by(Material.category.asc(), Material.name.asc()).all()
    categories = [c[0] for c in db.session.query(Material.category).distinct().order_by(Material.category.asc()).all() if c[0]]
    return render_template(
        'inventory.html',
        materials=materials,
        categories=categories,
        current_q=q,
        current_category=category,
    )


@app.route('/claim/<int:material_id>', methods=['POST'])
@login_required
def claim(material_id):
    material = Material.query.get_or_404(material_id)
    amount = int(request.form['amount'])
    purpose = request.form['purpose']
    action_type = request.form['action_type']

    if material.stock <= 0 or material.stock < amount:
        flash('库存不足或状态未知，无法操作！', 'danger')
        return redirect(url_for('inventory'))

    material.stock -= amount
    status = 'consumed' if action_type == 'consume' else 'pending'

    log = InventoryLog(user_id=session['user_id'], material_id=material_id, amount=amount, purpose=purpose,
                       action_type=action_type, status=status)
    db.session.add(log)
    db.session.commit()

    action_txt = "领用(消耗)" if action_type == 'consume' else "借用"
    flash(f'{action_txt}成功！已扣减 {amount} 件', 'success')
    return redirect(url_for('inventory'))


@app.route('/import_csv', methods=['POST'])
@login_required
@admin_required
def import_csv():
    file = request.files.get('csv_file')
    if not file or file.filename == '':
        return redirect(url_for('inventory'))

    filename = file.filename.lower()
    is_xlsx = filename.endswith('.xlsx') or filename.endswith('.xls')

    try:
        count = 0

        if is_xlsx:
            try:
                import openpyxl
            except ImportError:
                flash('请先安装 openpyxl：pip install openpyxl', 'danger')
                return redirect(url_for('inventory'))

            wb = openpyxl.load_workbook(file, data_only=True)
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))

            name_idx = -1
            spec_idx = -1
            stock_idx = -1
            unit_idx = -1

            for i, row in enumerate(rows):
                if i == 0:
                    clean = [str(str(cell).replace(' ', '').strip().lower()) if cell else '' for cell in row]
                    for j, cell in enumerate(clean):
                        if '耗材名称' in cell or '名称' in cell or 'name' in cell:
                            name_idx = j
                        elif '规格' in cell or '型号' in cell:
                            spec_idx = j
                        elif '数量' in cell or '库存' in cell:
                            stock_idx = j
                        elif '单位' in cell:
                            unit_idx = j
                    if name_idx == -1:
                        flash('表头不正确，需要包含"耗材名称"列', 'danger')
                        return redirect(url_for('inventory'))
                else:
                    name_val = str(row[name_idx]).strip() if name_idx != -1 and row[name_idx] else ''
                    if not name_val:
                        continue

                    spec_val = str(row[spec_idx]).strip() if spec_idx != -1 and spec_idx < len(row) and row[spec_idx] else ''
                    qty_str = str(row[stock_idx]).strip() if stock_idx != -1 and stock_idx < len(row) and row[stock_idx] else '0'
                    unit_val = str(row[unit_idx]).strip() if unit_idx != -1 and unit_idx < len(row) and row[unit_idx] else ''

                    stock = int(float(qty_str)) if qty_str not in ['未知', '', '无'] else 0
                    category_val = spec_val if spec_val else '未分类'

                    existing_material = Material.query.filter_by(name=name_val, category=category_val).first()
                    if existing_material:
                        if stock >= 0:
                            if existing_material.stock == -1:
                                existing_material.stock = stock
                            else:
                                existing_material.stock += stock
                    else:
                        db.session.add(Material(name=name_val, category=category_val, stock=stock))
                    count += 1
        else:
            file_bytes = file.read()
            try:
                text = file_bytes.decode('utf-8-sig')
            except UnicodeDecodeError:
                text = file_bytes.decode('gbk')
            parsed_rows = list(csv.reader(text.splitlines()))
            header_index, name_idx, category_idx, stock_idx = -1, -1, -1, -1
            for i, row in enumerate(parsed_rows):
                clean = [str(item).replace(' ', '').strip().lower() for item in row]
                if any(h in clean for h in ['耗材名称', '名称', 'name']):
                    header_index = i
                    if '耗材名称' in clean:
                        name_idx = clean.index('耗材名称')
                    elif '名称' in clean:
                        name_idx = clean.index('名称')
                    else:
                        name_idx = clean.index('name')

                    if '耗材服务活动名称' in clean:
                        category_idx = clean.index('耗材服务活动名称')
                    elif '分类' in clean:
                        category_idx = clean.index('分类')
                    elif 'category' in clean:
                        category_idx = clean.index('category')
                    else:
                        category_idx = -1

                    if '数量' in clean:
                        stock_idx = clean.index('数量')
                    elif '库存' in clean:
                        stock_idx = clean.index('库存')
                    elif 'stock' in clean:
                        stock_idx = clean.index('stock')
                    else:
                        stock_idx = -1
                    break
            if header_index == -1:
                flash('CSV 表头不正确，请使用模板或确保包含 名称/name 字段。', 'danger')
                return redirect(url_for('inventory'))
            for i in range(header_index + 1, len(parsed_rows)):
                row = parsed_rows[i]
                if len(row) <= name_idx or not str(row[name_idx]).strip(): continue
                qty_str = str(row[stock_idx]).strip() if stock_idx != -1 and len(row) > stock_idx else '0'
                stock = -1 if qty_str in ['未知', '', '无'] else int(float(qty_str))

                name_val = str(row[name_idx]).strip()
                cat_val = str(row[category_idx]).strip() if category_idx != -1 else '未分类'

                existing_material = Material.query.filter_by(name=name_val, category=cat_val).first()
                if existing_material:
                    if stock != -1:
                        if existing_material.stock == -1:
                            existing_material.stock = stock
                        else:
                            existing_material.stock += stock
                else:
                    db.session.add(Material(name=name_val, category=cat_val, stock=stock))
                count += 1

        db.session.commit()
        flash(f'✅ 成功导入并自动整合了 {count} 条物料数据！', 'success')
    except Exception as e:
        flash(f'解析出错: {str(e)}', 'danger')
    return redirect(url_for('inventory'))


@app.route('/admin/materials/create', methods=['POST'])
@login_required
@admin_required
def create_material():
    name = request.form.get('name', '').strip()
    category = request.form.get('category', '').strip() or '未分类'
    stock_raw = request.form.get('stock', '0').strip()

    if not name:
        flash('物料名称不能为空', 'danger')
        return redirect(url_for('inventory'))
    try:
        stock = int(stock_raw)
    except ValueError:
        flash('库存必须是整数', 'danger')
        return redirect(url_for('inventory'))

    exists = Material.query.filter_by(name=name, category=category).first()
    if exists:
        flash('同分类下已存在该物料，可直接编辑库存', 'warning')
        return redirect(url_for('inventory'))

    db.session.add(Material(name=name, category=category, stock=stock))
    db.session.commit()
    flash('物料已新增', 'success')
    return redirect(url_for('inventory'))


@app.route('/admin/materials/<int:material_id>/update', methods=['POST'])
@login_required
@admin_required
def update_material(material_id):
    material = Material.query.get_or_404(material_id)
    name = request.form.get('name', '').strip()
    category = request.form.get('category', '').strip() or '未分类'
    stock_raw = request.form.get('stock', '0').strip()

    if not name:
        flash('物料名称不能为空', 'danger')
        return redirect(url_for('inventory'))
    try:
        stock = int(stock_raw)
    except ValueError:
        flash('库存必须是整数', 'danger')
        return redirect(url_for('inventory'))

    conflict = Material.query.filter(
        Material.id != material.id, Material.name == name, Material.category == category
    ).first()
    if conflict:
        flash('目标分类下已存在同名物料', 'danger')
        return redirect(url_for('inventory'))

    material.name = name
    material.category = category
    material.stock = stock
    db.session.commit()
    flash('物料已更新', 'success')
    return redirect(url_for('inventory'))


@app.route('/admin/materials/<int:material_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_material(material_id):
    material = Material.query.get_or_404(material_id)
    if material.logs:
        flash('该物料存在领用记录，不能直接删除。建议把库存改为 0 并停用。', 'danger')
        return redirect(url_for('inventory'))
    db.session.delete(material)
    db.session.commit()
    flash('物料已删除', 'success')
    return redirect(url_for('inventory'))


@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user = db.session.get(User, session['user_id'])
    pending_update = PendingProfileUpdate.query.filter_by(user_id=user.id, status='pending').order_by(
        PendingProfileUpdate.timestamp.desc()).first()

    if request.method == 'POST':
        try:
            raw_date = request.form['date'].strip()
            clean_date = raw_date.replace('/', '-').replace('.', '-')

            record = CompetitionRecord(
                user_id=user.id, competition_name=request.form['competition_name'],
                award=request.form['award'], date=datetime.strptime(clean_date, '%Y-%m-%d').date(),
                is_team=(request.form.get('is_team') == '1'), teammates=request.form.get('teammates', '')
            )
            if 'certificate' in request.files and request.files['certificate'].filename:
                f = request.files['certificate']
                ext = os.path.splitext(f.filename)[1].lower()
                ext = ext if ext else '.jpg'
                fname = f'{uuid.uuid4().hex}{ext}'
                f.save(os.path.join(UPLOAD_FOLDER, fname))
                record.certificate_path = f'uploads/{fname}'

            if 'materials' in request.files and request.files['materials'].filename:
                f = request.files['materials']
                fname = str(uuid.uuid4().hex) + '.zip'
                f.save(os.path.join(UPLOAD_FOLDER, fname))
                record.materials_path = f'uploads/{fname}'

            db.session.add(record)
            db.session.commit()
            flash('竞赛记录上传成功！系统已自动汇总。', 'success')
        except Exception as e:
            flash(f'上传失败，系统提示：{str(e)}', 'danger')

        return redirect(url_for('profile'))
    return render_template('profile.html', user=user, pending_update=pending_update)


@app.route('/edit_competition/<int:record_id>', methods=['GET', 'POST'])
@login_required
def edit_competition(record_id):
    record = CompetitionRecord.query.get_or_404(record_id)
    if record.user_id != session['user_id'] and not session.get('is_admin'):
        flash('无权编辑此竞赛记录', 'danger')
        return redirect(url_for('profile'))

    if request.method == 'POST':
        try:
            raw_date = request.form['date'].strip()
            clean_date = raw_date.replace('/', '-').replace('.', '-')

            record.competition_name = request.form['competition_name']
            record.award = request.form['award']
            record.date = datetime.strptime(clean_date, '%Y-%m-%d').date()
            record.is_team = (request.form.get('is_team') == '1')
            record.teammates = request.form.get('teammates', '')

            if request.form.get('delete_certificate') == '1' and record.certificate_path:
                record.certificate_path = None
            if request.form.get('delete_materials') == '1' and record.materials_path:
                record.materials_path = None

            if 'certificate' in request.files and request.files['certificate'].filename:
                f = request.files['certificate']
                ext = os.path.splitext(f.filename)[1].lower()
                ext = ext if ext else '.jpg'
                fname = f'{uuid.uuid4().hex}{ext}'
                f.save(os.path.join(UPLOAD_FOLDER, fname))
                record.certificate_path = f'uploads/{fname}'

            if 'materials' in request.files and request.files['materials'].filename:
                f = request.files['materials']
                fname = str(uuid.uuid4().hex) + '.zip'
                f.save(os.path.join(UPLOAD_FOLDER, fname))
                record.materials_path = f'uploads/{fname}'

            db.session.commit()
            flash('竞赛记录更新成功！', 'success')
            return redirect(url_for('profile'))
        except Exception as e:
            flash(f'更新失败，系统提示：{str(e)}', 'danger')

    return render_template('edit_competition.html', record=record)


@app.route('/request_profile_update', methods=['POST'])
@login_required
def request_profile_update():
    PendingProfileUpdate.query.filter_by(user_id=session['user_id'], status='pending').delete()
    update = PendingProfileUpdate(
        user_id=session['user_id'],
        name=request.form.get('name'),
        major=request.form.get('major'),
        grade=request.form.get('grade'),
        class_name=request.form.get('class_name'),
        phone=request.form.get('phone')
    )
    db.session.add(update)
    db.session.commit()
    flash('资料修改已提交，请等待管理员审核。', 'success')
    return redirect(url_for('profile'))


@app.route('/admin/users')
@login_required
@admin_required
def admin_users():
    q = request.args.get('q', '').strip()
    query = User.query
    if q:
        query = query.filter(db.or_(User.major.ilike(f'%{q}%'), User.grade.ilike(f'%{q}%'), User.name.ilike(f'%{q}%'),
                                    User.student_id.ilike(f'%{q}%')))

    users = query.all()
    pending_count = PendingProfileUpdate.query.filter_by(status='pending').count()
    return render_template('admin_users.html', users=users, q=q, pending_count=pending_count)


@app.route('/admin/approvals')
@login_required
@admin_required
def admin_approvals():
    updates = PendingProfileUpdate.query.filter_by(status='pending').all()
    return render_template('admin_approvals.html', updates=updates)


@app.route('/admin/handle_approval/<int:update_id>/<action>', methods=['POST'])
@login_required
@admin_required
def handle_approval(update_id, action):
    update = PendingProfileUpdate.query.get_or_404(update_id)
    if action == 'approve':
        user = update.user
        user.name = update.name
        user.major = update.major
        user.grade = update.grade
        user.class_name = update.class_name
        user.phone = update.phone
        update.status = 'approved'
        flash(f'已批准并更新 {user.name} 的基本资料。', 'success')
    else:
        update.status = 'rejected'
        flash(f'已驳回该修改请求。', 'warning')
    db.session.commit()
    return redirect(url_for('admin_approvals'))


@app.route('/admin/reset_password/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def reset_password(user_id):
    user = User.query.get_or_404(user_id)
    user.set_password(user.student_id)
    db.session.commit()
    flash(f'已将 {user.name} 的密码重置为其学号。该用户已被强制踢下线。', 'success')
    return redirect(url_for('admin_users'))


@app.route('/logs')
@login_required
def logs():
    all_logs_raw = InventoryLog.query.all()
    semesters = sorted(list(set([get_semester(l.timestamp) for l in all_logs_raw])), reverse=True)

    query = InventoryLog.query.join(User).join(Material)
    if not session.get('is_admin'):
        query = query.filter(InventoryLog.user_id == session['user_id'])

    req_sem = request.args.get('semester', '')
    req_q = request.args.get('q', '').strip()

    if req_q:
        query = query.filter(db.or_(User.name.ilike(f'%{req_q}%'), Material.name.ilike(f'%{req_q}%')))

    filtered_logs = []
    for log in query.order_by(InventoryLog.timestamp.desc()).all():
        log.semester_str = get_semester(log.timestamp)
        if req_sem and log.semester_str != req_sem:
            continue
        filtered_logs.append(log)

    return render_template('logs.html', logs=filtered_logs, semesters=semesters, current_sem=req_sem)


@app.route('/returns')
@login_required
def my_returns():
    user_logs = InventoryLog.query.filter_by(user_id=session['user_id']).order_by(InventoryLog.timestamp.desc()).all()
    pending_returns = sum(1 for l in user_logs if l.status == 'pending')
    grouped = {}
    for log in user_logs:
        log.semester_str = get_semester(log.timestamp)
        cat = log.material.category or '未分类耗材'
        if cat not in grouped: grouped[cat] = []
        grouped[cat].append(log)
    member_count = User.query.count()
    return render_template('return.html', grouped_logs=grouped, pending_returns=pending_returns, member_count=member_count)


@app.route('/process_return', methods=['POST'])
@login_required
def process_return():
    return_ids = request.form.getlist('return_ids')
    count = 0
    for rid in return_ids:
        log = db.session.get(InventoryLog, int(rid))
        if log and log.user_id == session['user_id'] and log.status == 'pending':
            log.status = 'returned'
            log.material.stock += log.amount
            count += 1
    db.session.commit()
    flash(f'成功归还 {count} 项物品！', 'success')
    return redirect(url_for('logs'))


@app.route('/competitions')
@login_required
def competitions():
    records = CompetitionRecord.query.order_by(CompetitionRecord.date.desc()).all()
    comps_list, comp_map = [], {}
    for r in records:
        name = r.competition_name
        if name not in comp_map:
            comp_data = {'name': name, 'date': r.date.strftime('%Y/%m/%d') if r.date else '未知时间', 'records': []}
            comp_map[name] = comp_data
            comps_list.append(comp_data)
        comp_map[name]['records'].append(r)
    return render_template('competitions.html', comps=comps_list)


@app.route('/chat')
@login_required
def chat():
    return render_template('chat.html')


@app.route('/send_message', methods=['POST'])
@login_required
def send_message():
    msg_text = request.form.get('message', '').strip()
    if msg_text:
        msg = ChatMessage(user_id=session['user_id'], message=msg_text)
        db.session.add(msg)
        db.session.commit()
    return jsonify({'status': 'success'})


@app.route('/get_messages')
@login_required
def get_messages():
    msgs = ChatMessage.query.order_by(ChatMessage.timestamp.desc()).limit(50).all()
    msgs.reverse()
    result = []
    for m in msgs:
        time_str = m.timestamp.strftime('%H:%M') if m.timestamp else ''
        result.append({
            'name': m.user.name,
            'is_admin': m.user.is_admin,
            'time': time_str,
            'message': m.message
        })
    return jsonify(result)


MEETING_TYPE_NAMES = {
    'activity': '活动会议',
    'project': '项目会议',
    'competition': '竞赛会议'
}

MEETING_TYPE_ICONS = {
    'activity': '🎪',
    'project': '💼',
    'competition': '🏆'
}


@app.route('/meetings')
@login_required
def meetings():
    activity_count = MeetingRecord.query.filter_by(meeting_type='activity').count()
    project_count = MeetingRecord.query.filter_by(meeting_type='project').count()
    competition_count = MeetingRecord.query.filter_by(meeting_type='competition').count()
    return render_template(
        'meetings.html',
        activity_count=activity_count,
        project_count=project_count,
        competition_count=competition_count
    )


@app.route('/meetings/<meeting_type>')
@login_required
def meetings_by_type(meeting_type):
    if meeting_type not in MEETING_TYPE_NAMES:
        flash('无效的会议类型', 'danger')
        return redirect(url_for('meetings'))
    records = MeetingRecord.query.filter_by(meeting_type=meeting_type).order_by(MeetingRecord.meeting_date.desc()).all()
    return render_template(
        'meeting_list.html',
        records=records,
        meeting_type=meeting_type,
        type_name=MEETING_TYPE_NAMES[meeting_type],
        type_icon=MEETING_TYPE_ICONS[meeting_type]
    )


@app.route('/meetings/create/<meeting_type>', methods=['GET', 'POST'])
@login_required
@admin_required
def meeting_create(meeting_type):
    if meeting_type not in MEETING_TYPE_NAMES:
        flash('无效的会议类型', 'danger')
        return redirect(url_for('meetings'))

    if request.method == 'POST':
        try:
            raw_date = request.form['meeting_date'].strip()
            clean_date = raw_date.replace('/', '-').replace('.', '-')
            participants = request.form.get('participants', '').strip()
            host = request.form.get('host_selected', request.form.get('host', '')).strip()

            start_date = None
            end_date = None
            if request.form.get('start_date'):
                try:
                    start_date = datetime.strptime(request.form['start_date'].strip(), '%Y-%m-%d').date()
                except:
                    pass
            if request.form.get('end_date'):
                try:
                    end_date = datetime.strptime(request.form['end_date'].strip(), '%Y-%m-%d').date()
                except:
                    pass

            meeting = MeetingRecord(
                meeting_type=meeting_type,
                title=request.form['title'].strip(),
                meeting_date=datetime.strptime(clean_date, '%Y-%m-%d').date(),
                meeting_time=request.form.get('meeting_time', '').strip(),
                location=request.form.get('location', '').strip(),
                host=host,
                participants=participants,
                content=request.form.get('content', '').strip(),
                start_date=start_date,
                end_date=end_date,
                created_by=session['user_id']
            )
            db.session.add(meeting)
            db.session.flush()

            files = request.files.getlist('attachments')
            for f in files:
                if f.filename:
                    ext = os.path.splitext(f.filename)[1].lower()
                    fname = f'{uuid.uuid4().hex}{ext}'
                    f.save(os.path.join(UPLOAD_FOLDER, fname))
                    att = MeetingAttachment(
                        meeting_id=meeting.id,
                        file_name=f.filename,
                        file_path=f'uploads/{fname}',
                        file_type=ext[1:] if ext else 'unknown',
                        file_size=0
                    )
                    db.session.add(att)

            db.session.commit()
            flash(f'{MEETING_TYPE_NAMES[meeting_type]}创建成功！', 'success')
            return redirect(url_for('meeting_detail', meeting_id=meeting.id))
        except Exception as e:
            flash(f'创建失败：{str(e)}', 'danger')

    return render_template(
        'meeting_form.html',
        meeting_type=meeting_type,
        type_name=MEETING_TYPE_NAMES[meeting_type],
        type_icon=MEETING_TYPE_ICONS[meeting_type],
        meeting=None
    )


@app.route('/meetings/<int:meeting_id>')
@login_required
def meeting_detail(meeting_id):
    meeting = MeetingRecord.query.get_or_404(meeting_id)
    type_name = MEETING_TYPE_NAMES.get(meeting.meeting_type, '会议')
    return render_template(
        'meeting_detail.html',
        meeting=meeting,
        type_name=type_name
    )


@app.route('/meetings/<int:meeting_id>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def meeting_edit(meeting_id):
    meeting = MeetingRecord.query.get_or_404(meeting_id)

    if request.method == 'POST':
        try:
            raw_date = request.form['meeting_date'].strip()
            clean_date = raw_date.replace('/', '-').replace('.', '-')
            participants = request.form.get('participants', '').strip()
            host = request.form.get('host_selected', request.form.get('host', '')).strip()

            start_date = None
            end_date = None
            if request.form.get('start_date'):
                try:
                    start_date = datetime.strptime(request.form['start_date'].strip(), '%Y-%m-%d').date()
                except:
                    pass
            if request.form.get('end_date'):
                try:
                    end_date = datetime.strptime(request.form['end_date'].strip(), '%Y-%m-%d').date()
                except:
                    pass

            meeting.title = request.form['title'].strip()
            meeting.meeting_date = datetime.strptime(clean_date, '%Y-%m-%d').date()
            meeting.meeting_time = request.form.get('meeting_time', '').strip()
            meeting.location = request.form.get('location', '').strip()
            meeting.host = host
            meeting.participants = participants
            meeting.content = request.form.get('content', '').strip()
            meeting.start_date = start_date
            meeting.end_date = end_date

            files = request.files.getlist('attachments')
            for f in files:
                if f.filename:
                    ext = os.path.splitext(f.filename)[1].lower()
                    fname = f'{uuid.uuid4().hex}{ext}'
                    f.save(os.path.join(UPLOAD_FOLDER, fname))
                    att = MeetingAttachment(
                        meeting_id=meeting.id,
                        file_name=f.filename,
                        file_path=f'uploads/{fname}',
                        file_type=ext[1:] if ext else 'unknown',
                        file_size=0
                    )
                    db.session.add(att)

            db.session.commit()
            flash('会议记录已更新！', 'success')
            return redirect(url_for('meeting_detail', meeting_id=meeting.id))
        except Exception as e:
            flash(f'更新失败：{str(e)}', 'danger')

    type_name = MEETING_TYPE_NAMES.get(meeting.meeting_type, '会议')
    return render_template(
        'meeting_form.html',
        meeting_type=meeting.meeting_type,
        type_name=type_name,
        type_icon=MEETING_TYPE_ICONS.get(meeting.meeting_type, '📝'),
        meeting=meeting
    )


@app.route('/meetings/<int:meeting_id>/delete', methods=['POST'])
@login_required
@admin_required
def meeting_delete(meeting_id):
    meeting = MeetingRecord.query.get_or_404(meeting_id)
    meeting_type = meeting.meeting_type
    db.session.delete(meeting)
    db.session.commit()
    flash('会议记录已删除', 'success')
    return redirect(url_for('meetings_by_type', meeting_type=meeting_type))


@app.route('/download/attachment/<int:attachment_id>')
@login_required
def download_attachment(attachment_id):
    att = MeetingAttachment.query.get_or_404(attachment_id)
    return redirect(url_for('static', filename=att.file_path))


@app.route('/admin/meeting_attachment/<int:attachment_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_meeting_attachment(attachment_id):
    att = MeetingAttachment.query.get_or_404(attachment_id)
    db.session.delete(att)
    db.session.commit()
    return jsonify({'status': 'success'})


@app.route('/api/search_members')
@login_required
def search_members():
    q = request.args.get('q', '').strip()
    if not q:
        return jsonify([])
    members = User.query.filter(
        db.or_(User.name.ilike(f'%{q}%'), User.student_id.ilike(f'%{q}%'))
    ).limit(10).all()
    return jsonify([{'id': m.id, 'name': m.name, 'major': m.major or '', 'grade': m.grade or '', 'student_id': m.student_id} for m in members])


@app.route('/api/user_meetings')
@login_required
@admin_required
def user_meetings():
    user_id = request.args.get('user_id', type=int)
    if not user_id:
        return jsonify([])
    user = User.query.get(user_id)
    if not user:
        return jsonify([])
    meetings = MeetingRecord.query.filter(
        MeetingRecord.participants.ilike(f'%{user.name}%')
    ).order_by(MeetingRecord.meeting_date.desc()).all()
    return jsonify([{
        'id': m.id,
        'title': m.title,
        'type': m.meeting_type,
        'type_name': MEETING_TYPE_NAMES.get(m.meeting_type, '会议'),
        'date': m.meeting_date.strftime('%Y-%m-%d'),
        'location': m.location or '',
        'host': m.host or ''
    } for m in meetings])


if __name__ == '__main__':
    app.run(
        debug=app.config.get('DEBUG', False),
        use_reloader=app.config.get('DEBUG', False),
        threaded=True,
        host=app.config['HTTP_HOST'],
        port=app.config['HTTP_PORT'],
    )