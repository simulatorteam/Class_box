import re
import json
import os
import hashlib
import mimetypes
from datetime import datetime
from flask import Flask, render_template, request, jsonify, redirect, url_for, session, send_from_directory, abort

app = Flask(__name__)
app.secret_key = os.environ.get('SESSION_SECRET_KEY', 'classbox_2026_secret_key!')
app.config['MAX_CONTENT_LENGTH'] = None  # بلا حد للحجم

ADMIN_EMAILS = ['omarfarhat243@gmail.com']
ADMIN_PHONES = ['01020390771']

STAGES = {
    'primary':    {'label': 'الابتدائية', 'color': '#3b82f6', 'grades': ['الأول الابتدائي','الثاني الابتدائي','الثالث الابتدائي','الرابع الابتدائي','الخامس الابتدائي','السادس الابتدائي']},
    'middle':     {'label': 'الإعدادية',  'color': '#8b5cf6', 'grades': ['الأول الإعدادي','الثاني الإعدادي','الثالث الإعدادي']},
    'high':       {'label': 'الثانوية',   'color': '#06b6d4', 'grades': ['الأول الثانوي','الثاني الثانوي','الثالث الثانوي']},
    'university': {'label': 'الجامعية',   'color': '#10b981', 'grades': ['الفرقة الأولى','الفرقة الثانية','الفرقة الثالثة','الفرقة الرابعة']},
}

BASE        = os.path.dirname(__file__)
DB_FILE     = os.path.join(BASE, 'users_db.json')
CONTENT_FILE= os.path.join(BASE, 'content_db.json')
IMAGES_DIR  = os.path.join(BASE, 'static', 'teacher_images')
UPLOADS_DIR = os.path.join(BASE, 'static', 'uploads')
os.makedirs(IMAGES_DIR,  exist_ok=True)
os.makedirs(UPLOADS_DIR, exist_ok=True)

def load_json(path, default):
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return default

def save_json(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

INTERACTIONS_FILE = os.path.join(BASE, 'interactions_db.json')

USERS_DATABASE    = load_json(DB_FILE, [])
CONTENT_DATABASE  = load_json(CONTENT_FILE, [])
INTERACTIONS_DB   = load_json(INTERACTIONS_FILE, {})
# Structure: { "content_id": { "views": [{"username","full_name","timestamp"}],
#                               "likes": ["username"],  "dislikes": ["username"],
#                               "comments": [{"username","full_name","text","timestamp"}] } }

def get_inter(cid):
    if cid not in INTERACTIONS_DB:
        INTERACTIONS_DB[cid] = {"views": [], "likes": [], "dislikes": [], "comments": []}
    return INTERACTIONS_DB[cid]

def save_inter():
    save_json(INTERACTIONS_FILE, INTERACTIONS_DB)

def is_admin_user(user):
    return bool(user) and (user.get('email') in ADMIN_EMAILS or user.get('phone') in ADMIN_PHONES)

# ─── error handlers ────────────────────────────────────────────────────────────
@app.errorhandler(413)
def too_large(e):
    return jsonify({"success": False, "error": "حجم الملف كبير جداً (الحد الأقصى 500 ميجا)"}), 413

# ─── pages ─────────────────────────────────────────────────────────────────────
@app.route('/')
def splash():
    return render_template('splash.html')

@app.route('/welcome')
def welcome():
    return render_template('welcome.html')

@app.route('/privacy')
def privacy_page():
    return render_template('privacy.html')

@app.route('/terms')
def terms_page():
    return render_template('terms.html')

@app.route('/register')
def register_page():
    return render_template('register.html', stages=STAGES)

@app.route('/creating-account')
def creating_account():
    return render_template('creating_account.html')

@app.route('/login')
def login_page():
    return render_template('login.html')

@app.route('/login-success')
def login_success():
    return render_template('login_success.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login_page'))

@app.route('/dashboard')
def dashboard():
    user = session.get('user')
    return render_template('dashboard.html', user=user, is_admin=is_admin_user(user), stages=STAGES)

@app.route('/grade/<stage>')
def grade_page(stage):
    if stage not in STAGES:
        return redirect(url_for('dashboard'))
    user        = session.get('user')
    grade_class = request.args.get('class', '')

    def matches(u):
        if u.get('account_type') != 'teacher' or stage not in u.get('stages', []):
            return False
        if grade_class:
            return grade_class in u.get('classes', {}).get(stage, [])
        return True

    teachers = [u for u in USERS_DATABASE if matches(u)]
    return render_template('grade.html',
        stage=stage, stage_info=STAGES[stage],
        grade_class=grade_class, teachers=teachers,
        user=user, is_admin=is_admin_user(user), stages=STAGES)

@app.route('/teacher/<path:teacher_username>')
def teacher_page(teacher_username):
    user    = session.get('user')
    teacher = next((u for u in USERS_DATABASE if u['username'] == teacher_username), None)
    if not teacher:
        return redirect(url_for('dashboard'))
    content = [c for c in CONTENT_DATABASE if c['teacher_username'] == teacher_username]
    return render_template('teacher_page.html',
        teacher=teacher, content=content,
        user=user, is_admin=is_admin_user(user), stages=STAGES)

@app.route('/stream/<content_id>')
def stream_video(content_id):
    item = next((c for c in CONTENT_DATABASE if c['id'] == content_id and c['content_type'] == 'video'), None)
    if not item or not item.get('file_path'):
        abort(404)
    filename = os.path.basename(item['file_path'])
    mime, _ = mimetypes.guess_type(filename)
    if not mime:
        mime = 'video/mp4'
    return send_from_directory(UPLOADS_DIR, filename, mimetype=mime, conditional=True)

@app.route('/video/<content_id>')
def video_player(content_id):
    item = next((c for c in CONTENT_DATABASE if c['id'] == content_id and c['content_type'] == 'video'), None)
    if not item:
        return redirect(url_for('dashboard'))
    user = session.get('user')
    teacher = next((u for u in USERS_DATABASE if u['username'] == item['teacher_username']), None)
    teacher_videos = [c for c in CONTENT_DATABASE if c['teacher_username'] == item['teacher_username'] and c['content_type'] == 'video']
    inter = get_inter(content_id)
    is_teacher_owner = bool(user and user.get('username') == item['teacher_username'])
    user_reaction = 'none'
    if user:
        uname = user.get('username','')
        if uname in inter['likes']: user_reaction = 'like'
        elif uname in inter['dislikes']: user_reaction = 'dislike'
    return render_template('video_player.html',
        item=item, teacher=teacher, teacher_videos=teacher_videos,
        inter=inter, user=user, is_admin=is_admin_user(user),
        is_teacher_owner=is_teacher_owner, user_reaction=user_reaction, stages=STAGES)

@app.route('/add-content')
def add_content_page():
    user = session.get('user')
    if not user or user.get('account_type') != 'teacher':
        return redirect(url_for('dashboard'))
    return render_template('add_content.html', user=user, stages=STAGES)

@app.route('/download/<content_id>')
def download_file(content_id):
    item = next((c for c in CONTENT_DATABASE if c['id'] == content_id), None)
    if not item or not item.get('file_path'):
        abort(404)
    filename = os.path.basename(item['file_path'])
    dl_name  = item.get('original_filename', filename)
    return send_from_directory(UPLOADS_DIR, filename, as_attachment=True, download_name=dl_name)

# ─── APIs ───────────────────────────────────────────────────────────────────────
@app.route('/api/register', methods=['POST'])
def handle_registration():
    data   = request.form
    errors = {}

    username = data.get('username', '').strip()
    if len(username.split()) < 3:
        errors['username'] = "يجب إدخال الاسم ثلاثياً على الأقل."
    elif any(u['username'] == username for u in USERS_DATABASE):
        errors['username'] = "هذا الاسم مسجل مسبقاً."

    email = data.get('email', '').strip()
    if not re.match(r'^[a-zA-Z0-9._%+-]+@(gmail|outlook|yahoo|hotmail|icloud)\.[a-zA-Z]{2,}$', email):
        errors['email'] = "صيغة البريد غير مدعومة."
    elif any(u['email'] == email for u in USERS_DATABASE):
        errors['email'] = "هذا البريد الإلكتروني مستخدم بالفعل."

    phone_code   = data.get('phone_code', '')
    phone_number = data.get('phone', '').strip()
    lengths      = {'+20': 11, '+966': 9, '+971': 9, '+964': 10}
    exp_len      = lengths.get(phone_code, 10)
    if not phone_number.isdigit():
        errors['phone'] = "يجب أن يحتوي رقم الهاتف على أرقام فقط."
    elif len(phone_number) != exp_len:
        errors['phone'] = f"رقم الهاتف يجب أن يكون {exp_len} أرقام."
    elif any(u['phone'] == phone_number for u in USERS_DATABASE):
        errors['phone'] = "رقم الهاتف مسجل مسبقاً."

    gender = data.get('gender')
    if not gender or gender not in ['male', 'female']:
        errors['gender'] = "يرجى تحديد الجنس."

    try:
        day   = int(data.get('birth_day',   0))
        month = int(data.get('birth_month', 0))
        year  = int(data.get('birth_year',  0))
        if year < 1920 or year > 2026:
            errors['birth_date'] = "سنة الميلاد غير منطقية."
        elif month < 1 or month > 12:
            errors['birth_date'] = "الشهر غير صحيح."
        else:
            datetime(year, month, day)
    except ValueError:
        errors['birth_date'] = "تاريخ الميلاد غير صالح."

    account_type = data.get('account_type')
    if not account_type or account_type not in ['student', 'teacher']:
        errors['account_type'] = "يرجى تحديد نوع الحساب."

    img_filename    = ""
    teacher_stages  = []
    teacher_classes = {}
    subject         = ""

    if account_type == 'teacher':
        subject = data.get('subject', '').strip()
        if not subject:
            errors['subject'] = "يجب اختيار المادة الدراسية."
        if 'teacher_image' not in request.files or request.files['teacher_image'].filename == '':
            errors['teacher_image'] = "يجب رفع الصورة الشخصية للمعلم."
        selected = data.getlist('teacher_stages')
        teacher_stages = [s for s in selected if s in STAGES]
        if not teacher_stages:
            errors['teacher_stages'] = "يجب اختيار مرحلة دراسية واحدة على الأقل."
        else:
            for stg in teacher_stages:
                cls   = data.getlist(f'classes_{stg}')
                valid = [c for c in cls if c in STAGES[stg]['grades']]
                if not valid:
                    errors[f'classes_{stg}'] = f"اختر صفاً واحداً على الأقل في {STAGES[stg]['label']}."
                else:
                    teacher_classes[stg] = valid

    password = data.get('password', '').strip()
    confirm  = data.get('confirm_password', '').strip()
    if len(password) < 8:
        errors['password'] = "يجب أن تكون كلمة المرور 8 أحرف على الأقل."
    elif not re.search(r'[A-Z]', password):
        errors['password'] = "يجب أن تحتوي على حرف كبير واحد على الأقل."
    elif not re.search(r'[a-z]', password):
        errors['password'] = "يجب أن تحتوي على حرف صغير واحد على الأقل."
    elif not re.search(r'\d', password):
        errors['password'] = "يجب أن تحتوي على رقم واحد على الأقل."
    elif not re.search(r'[@$!%*?&]', password):
        errors['password'] = "يجب أن تحتوي على علامة مميزة (مثل @، $، !)."
    if 'password' not in errors and password != confirm:
        errors['confirm_password'] = "كلمة المرور وتأكيدها غير متطابقين."

    if errors:
        return jsonify({"success": False, "errors": errors}), 400

    if account_type == 'teacher' and 'teacher_image' in request.files:
        img = request.files['teacher_image']
        if img.filename:
            ext          = img.filename.rsplit('.', 1)[-1].lower()
            img_filename = hashlib.md5(username.encode()).hexdigest() + '.' + ext
            img.save(os.path.join(IMAGES_DIR, img_filename))

    pw_hash  = hashlib.sha256(password.encode()).hexdigest()
    new_user = {
        "username": username, "email": email, "phone": phone_number,
        "gender": gender, "birth_date": f"{year}-{month}-{day}",
        "account_type": account_type, "password_hash": pw_hash,
        "stages": teacher_stages, "classes": teacher_classes,
        "teacher_image": img_filename, "subject": subject
    }
    USERS_DATABASE.append(new_user)
    save_json(DB_FILE, USERS_DATABASE)

    session['user'] = {k: new_user[k] for k in
        ['username','email','phone','account_type','stages','classes','teacher_image']}
    return jsonify({"success": True})

@app.route('/api/login', methods=['POST'])
def handle_login():
    data   = request.form
    errors = {}
    inp    = data.get('login_input', '').strip()
    pw     = data.get('password', '')
    if not inp: errors['login_input'] = "يرجى إدخال البريد الإلكتروني أو رقم الهاتف."
    if not pw:  errors['password']    = "يرجى إدخال كلمة المرور."
    if errors:  return jsonify({"success": False, "errors": errors}), 400

    found = next((u for u in USERS_DATABASE if u.get('email') == inp or u.get('phone') == inp), None)
    if not found:
        errors['login_input'] = "البريد الإلكتروني أو رقم الهاتف غير مسجل لدينا."
    elif not found.get('password_hash'):
        errors['login_input'] = "هذا الحساب قديم، يرجى إنشاء حساب جديد."
    elif found['password_hash'] != hashlib.sha256(pw.encode()).hexdigest():
        errors['password'] = "كلمة المرور غير صحيحة."
    if errors:
        return jsonify({"success": False, "errors": errors}), 400
    if found.get('banned', False):
        return jsonify({"success": False, "banned": True}), 403

    session['user'] = {k: found.get(k, '') for k in
        ['username','email','phone','account_type','stages','classes','teacher_image']}
    return jsonify({"success": True})

@app.route('/api/add-content', methods=['POST'])
def api_add_content():
    user = session.get('user')
    if not user or user.get('account_type') != 'teacher':
        return jsonify({"success": False, "error": "غير مصرح"}), 403

    ctype    = request.form.get('content_type', '')
    title    = request.form.get('title', '').strip()
    stage    = request.form.get('stage', '').strip()
    grade    = request.form.get('grade', '').strip()
    url_link = request.form.get('url', '').strip()

    if not title or not stage or not grade:
        return jsonify({"success": False, "error": "البيانات ناقصة"}), 400

    uid = hashlib.md5(f"{user['username']}{title}{datetime.now().isoformat()}".encode()).hexdigest()[:14]
    item = {
        "id": uid, "teacher_username": user['username'],
        "teacher_image": user.get('teacher_image', ''),
        "content_type": ctype, "title": title,
        "stage": stage, "grade": grade,
        "created_at": datetime.now().strftime('%Y-%m-%d'),
        "url": url_link, "file_path": "", "original_filename": ""
    }

    if ctype in ['video', 'book'] and 'file' in request.files:
        f = request.files['file']
        if f and f.filename:
            ext      = f.filename.rsplit('.', 1)[-1].lower()
            name     = f"{uid}.{ext}"
            dest     = os.path.join(UPLOADS_DIR, name)
            CHUNK    = 4 * 1024 * 1024  # 4 MB chunks
            with open(dest, 'wb') as out:
                while True:
                    chunk = f.stream.read(CHUNK)
                    if not chunk:
                        break
                    out.write(chunk)
            item['file_path']         = name
            item['original_filename'] = f.filename

    CONTENT_DATABASE.append(item)
    save_json(CONTENT_FILE, CONTENT_DATABASE)
    return jsonify({"success": True, "item": item})

# ─── Video interactions ───────────────────────────────────────────────────────
@app.route('/api/video/view/<content_id>', methods=['POST'])
def api_video_view(content_id):
    user = session.get('user')
    item = next((c for c in CONTENT_DATABASE if c['id'] == content_id), None)
    if not item: return jsonify({"success": False}), 404
    inter = get_inter(content_id)
    if user:
        uname = user.get('username', '')
        already = any(v['username'] == uname for v in inter['views'])
        if not already:
            inter['views'].append({
                "username": uname,
                "full_name": user.get('username', uname),
                "timestamp": datetime.now().isoformat()
            })
            save_inter()
    return jsonify({"success": True, "views": len(inter['views'])})

@app.route('/api/video/react/<content_id>', methods=['POST'])
def api_video_react(content_id):
    user = session.get('user')
    if not user: return jsonify({"success": False, "error": "غير مسجل"}), 401
    inter = get_inter(content_id)
    uname = user.get('username', '')
    action = request.json.get('action', 'none')
    if uname in inter['likes']:    inter['likes'].remove(uname)
    if uname in inter['dislikes']: inter['dislikes'].remove(uname)
    if action == 'like':    inter['likes'].append(uname)
    elif action == 'dislike': inter['dislikes'].append(uname)
    save_inter()
    return jsonify({"success": True, "likes": len(inter['likes']),
                    "dislikes": len(inter['dislikes']), "reaction": action})

@app.route('/api/video/comment/<content_id>', methods=['POST'])
def api_video_comment(content_id):
    user = session.get('user')
    if not user: return jsonify({"success": False, "error": "غير مسجل"}), 401
    text = (request.json or {}).get('text', '').strip()
    if not text or len(text) > 500:
        return jsonify({"success": False, "error": "التعليق فارغ أو طويل جداً"}), 400
    inter = get_inter(content_id)
    comment = {
        "username": user.get('username', ''),
        "text": text,
        "timestamp": datetime.now().strftime('%Y-%m-%d %H:%M')
    }
    inter['comments'].append(comment)
    save_inter()
    return jsonify({"success": True, "comment": comment, "total": len(inter['comments'])})

@app.route('/api/video/viewers/<content_id>')
def api_video_viewers(content_id):
    user = session.get('user')
    item = next((c for c in CONTENT_DATABASE if c['id'] == content_id), None)
    if not item: return jsonify({"success": False}), 404
    if not user or (user.get('username') != item['teacher_username'] and not is_admin_user(user)):
        return jsonify({"success": False, "error": "غير مصرح"}), 403
    inter = get_inter(content_id)
    viewers = [{"username": v['username'],
                "full_name": v.get('full_name', v['username']),
                "timestamp": v['timestamp']} for v in inter['views']]
    return jsonify({"success": True, "viewers": viewers})

@app.route('/api/my-content')
def api_my_content():
    user = session.get('user')
    if not user or user.get('account_type') != 'teacher':
        return jsonify({"success": False, "error": "غير مصرح"}), 403
    items = [c for c in CONTENT_DATABASE if c['teacher_username'] == user['username']]
    return jsonify({"success": True, "content": items})

@app.route('/api/delete-content/<content_id>', methods=['DELETE'])
def api_delete_content(content_id):
    global CONTENT_DATABASE
    user = session.get('user')
    if not user or user.get('account_type') != 'teacher':
        return jsonify({"success": False, "error": "غير مصرح"}), 403
    item = next((c for c in CONTENT_DATABASE if c['id'] == content_id), None)
    if not item:
        return jsonify({"success": False, "error": "المحتوى غير موجود"}), 404
    if item['teacher_username'] != user['username'] and not is_admin_user(user):
        return jsonify({"success": False, "error": "غير مصرح"}), 403
    if item.get('file_path'):
        fp = os.path.join(UPLOADS_DIR, item['file_path'])
        if os.path.exists(fp):
            os.remove(fp)
    CONTENT_DATABASE = [c for c in CONTENT_DATABASE if c['id'] != content_id]
    save_json(CONTENT_FILE, CONTENT_DATABASE)
    return jsonify({"success": True})

@app.route('/api/edit-content/<content_id>', methods=['POST'])
def api_edit_content(content_id):
    user = session.get('user')
    if not user or user.get('account_type') != 'teacher':
        return jsonify({"success": False, "error": "غير مصرح"}), 403
    item = next((c for c in CONTENT_DATABASE if c['id'] == content_id), None)
    if not item:
        return jsonify({"success": False, "error": "المحتوى غير موجود"}), 404
    if item['teacher_username'] != user['username'] and not is_admin_user(user):
        return jsonify({"success": False, "error": "غير مصرح"}), 403
    title    = request.form.get('title', '').strip()
    stage    = request.form.get('stage', '').strip()
    grade    = request.form.get('grade', '').strip()
    url_link = request.form.get('url', '').strip()
    if not title or not stage or not grade:
        return jsonify({"success": False, "error": "البيانات ناقصة"}), 400
    item['title'] = title
    item['stage'] = stage
    item['grade'] = grade
    if url_link:
        item['url'] = url_link
    save_json(CONTENT_FILE, CONTENT_DATABASE)
    return jsonify({"success": True, "item": item})

# ─── admin panel ───────────────────────────────────────────────────────────────
@app.route('/admin')
def admin_panel():
    user = session.get('user')
    if not is_admin_user(user):
        return redirect(url_for('dashboard'))
    return render_template('admin.html', user=user)

@app.route('/api/admin/users')
def api_admin_users():
    user = session.get('user')
    if not is_admin_user(user):
        return jsonify({'success': False}), 403
    result = []
    for u in USERS_DATABASE:
        if u.get('email') in ADMIN_EMAILS or u.get('phone') in ADMIN_PHONES:
            continue
        stages_info = []
        for stg_key, cls_list in u.get('classes', {}).items():
            if cls_list and stg_key in STAGES:
                stages_info.append({'stage': STAGES[stg_key]['label'], 'classes': cls_list})
        result.append({
            'username':     u['username'],
            'email':        u.get('email', ''),
            'phone':        u.get('phone', ''),
            'gender':       u.get('gender', ''),
            'birth_date':   u.get('birth_date', ''),
            'account_type': u.get('account_type', ''),
            'banned':       u.get('banned', False),
            'stages_info':  stages_info,
            'subject':      u.get('subject', ''),
        })
    return jsonify({'success': True, 'users': result})

@app.route('/api/admin/delete-user/<username>', methods=['POST'])
def api_admin_delete_user(username):
    user = session.get('user')
    if not is_admin_user(user):
        return jsonify({'success': False}), 403
    global USERS_DATABASE
    before = len(USERS_DATABASE)
    USERS_DATABASE = [u for u in USERS_DATABASE if u['username'] != username]
    if len(USERS_DATABASE) == before:
        return jsonify({'success': False, 'error': 'المستخدم غير موجود'}), 404
    save_json(DB_FILE, USERS_DATABASE)
    return jsonify({'success': True})

@app.route('/api/admin/ban-user/<username>', methods=['POST'])
def api_admin_ban_user(username):
    user = session.get('user')
    if not is_admin_user(user):
        return jsonify({'success': False}), 403
    target = next((u for u in USERS_DATABASE if u['username'] == username), None)
    if not target:
        return jsonify({'success': False, 'error': 'المستخدم غير موجود'}), 404
    target['banned'] = not target.get('banned', False)
    save_json(DB_FILE, USERS_DATABASE)
    return jsonify({'success': True, 'banned': target['banned']})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, threaded=True)
