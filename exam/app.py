from flask import Flask, render_template, request, jsonify, session
from flask_cors import CORS
from functools import wraps
import sqlite3
import hashlib
import json
import os
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this-in-production'
CORS(app)

# Database initialization
def init_db():
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    
    # Drop existing tables
    cursor.execute("DROP TABLE IF EXISTS registrations")
    cursor.execute("DROP TABLE IF EXISTS payments")
    cursor.execute("DROP TABLE IF EXISTS courses")
    cursor.execute("DROP TABLE IF EXISTS users")
    cursor.execute("DROP TABLE IF EXISTS activity_logs")
    
    # Users table
    cursor.execute('''
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT NOT NULL,
            registration_number TEXT UNIQUE NOT NULL,
            role TEXT DEFAULT 'student',
            dob TEXT,
            address TEXT,
            is_active BOOLEAN DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP
        )
    ''')
    
    # Courses table
    cursor.execute('''
        CREATE TABLE courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_code TEXT UNIQUE NOT NULL,
            course_name TEXT NOT NULL,
            fee INTEGER DEFAULT 500,
            exam_date DATE NOT NULL,
            total_seats INTEGER DEFAULT 50,
            available_seats INTEGER DEFAULT 50,
            description TEXT,
            status TEXT DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Registrations table
    cursor.execute('''
        CREATE TABLE registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            course_id INTEGER NOT NULL,
            exam_center TEXT,
            status TEXT DEFAULT 'pending',
            payment_status TEXT DEFAULT 'unpaid',
            registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            approved_by INTEGER,
            approved_date TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (course_id) REFERENCES courses(id),
            UNIQUE(user_id, course_id)
        )
    ''')
    
    # Payments table
    cursor.execute('''
        CREATE TABLE payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            payment_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            transaction_id TEXT UNIQUE,
            payment_method TEXT,
            status TEXT DEFAULT 'completed',
            FOREIGN KEY (registration_id) REFERENCES registrations(id)
        )
    ''')
    
    # Activity logs table
    cursor.execute('''
        CREATE TABLE activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            username TEXT,
            action TEXT,
            entity_type TEXT,
            entity_id INTEGER,
            details TEXT,
            ip_address TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Insert default courses
    default_courses = [
        ('CS101', 'Computer Science Fundamentals', 500, '2024-06-15', 50, 50, 'Basic computer science concepts', 'active'),
        ('MATH201', 'Advanced Mathematics', 500, '2024-06-16', 40, 40, 'Calculus, Algebra, and Statistics', 'active'),
        ('PHY101', 'Physics', 500, '2024-06-17', 35, 35, 'Mechanics, Thermodynamics, Optics', 'active'),
        ('ENG101', 'English Literature', 500, '2024-06-18', 30, 30, 'English language and literature', 'active'),
        ('CHEM101', 'Chemistry', 500, '2024-06-19', 45, 45, 'Organic and Inorganic Chemistry', 'active'),
        ('BIO101', 'Biology', 500, '2024-06-20', 40, 40, 'Cell biology, Genetics, Ecology', 'active')
    ]
    
    for course in default_courses:
        cursor.execute('''
            INSERT INTO courses (course_code, course_name, fee, exam_date, total_seats, available_seats, description, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', course)
    
    # Insert admin users
    admin_password = hashlib.sha256('admin123'.encode()).hexdigest()
    cursor.execute('''
        INSERT INTO users (username, password, full_name, email, phone, registration_number, role)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', ('admin', admin_password, 'System Administrator', 'admin@examreg.com', '1234567890', 'ADMIN001', 'admin'))
    
    dbadmin_password = hashlib.sha256('dbadmin123'.encode()).hexdigest()
    cursor.execute('''
        INSERT INTO users (username, password, full_name, email, phone, registration_number, role)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', ('dbadmin', dbadmin_password, 'Database Administrator', 'db@examreg.com', '1234567891', 'DBADMIN001', 'dbadmin'))
    
    conn.commit()
    conn.close()
    print("✅ Database initialized successfully!")

# Decorators
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Please login first'}), 401
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Please login first'}), 401
        if session.get('role') not in ['admin', 'dbadmin']:
            return jsonify({'error': 'Admin access required'}), 403
        return f(*args, **kwargs)
    return decorated_function

def log_activity(user_id, username, action, entity_type, entity_id, details=None, ip_address=None):
    try:
        conn = sqlite3.connect('exam_registration.db')
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO activity_logs (user_id, username, action, entity_type, entity_id, details, ip_address)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (user_id, username, action, entity_type, entity_id, details, ip_address))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Error logging activity: {e}")

# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    registration_number = data.get('registration_number', '').strip()
    full_name = data.get('full_name', '').strip()
    username = data.get('username', '').strip()
    email = data.get('email', '').strip()
    phone = data.get('phone', '').strip()
    password = data.get('password', '')
    dob = data.get('dob', '')
    address = data.get('address', '')
    
    if not all([registration_number, full_name, username, email, phone, password]):
        return jsonify({'success': False, 'error': 'Please fill all required fields'}), 400
    
    if len(password) < 6:
        return jsonify({'success': False, 'error': 'Password must be at least 6 characters'}), 400
    
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    
    try:
        cursor.execute('''
            INSERT INTO users (username, password, full_name, email, phone, registration_number, dob, address, role)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'student')
        ''', (username, hashed_password, full_name, email, phone, registration_number, dob, address))
        
        conn.commit()
        user_id = cursor.lastrowid
        conn.close()
        
        log_activity(user_id, username, 'register', 'user', user_id, f"Student registered with reg no: {registration_number}")
        
        return jsonify({'success': True, 'message': 'Registration successful'})
    except sqlite3.IntegrityError as e:
        conn.close()
        if 'username' in str(e):
            return jsonify({'success': False, 'error': 'Username already exists'}), 400
        elif 'email' in str(e):
            return jsonify({'success': False, 'error': 'Email already exists'}), 400
        elif 'registration_number' in str(e):
            return jsonify({'success': False, 'error': 'Registration number already exists'}), 400
        return jsonify({'success': False, 'error': 'Registration failed'}), 400

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    login_input = data.get('login_input', '').strip()
    password = data.get('password', '')
    role = data.get('role', 'student')
    
    if not login_input or not password:
        return jsonify({'error': 'Please enter credentials'}), 400
    
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT id, username, full_name, email, phone, registration_number, role, dob, address
        FROM users 
        WHERE (username = ? OR email = ? OR registration_number = ?) 
        AND password = ? 
        AND role = ?
        AND is_active = 1
    ''', (login_input, login_input, login_input, hashed_password, role))
    
    user = cursor.fetchone()
    
    if user:
        cursor.execute("UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = ?", (user[0],))
        conn.commit()
        
        session['user_id'] = user[0]
        session['username'] = user[1]
        session['full_name'] = user[2]
        session['email'] = user[3]
        session['phone'] = user[4]
        session['registration_number'] = user[5]
        session['role'] = user[6]
        
        conn.close()
        
        log_activity(user[0], user[1], 'login', 'user', user[0], "User logged in")
        
        return jsonify({
            'success': True,
            'user': {
                'id': user[0],
                'username': user[1],
                'full_name': user[2],
                'email': user[3],
                'phone': user[4],
                'registration_number': user[5],
                'role': user[6]
            }
        })
    else:
        conn.close()
        return jsonify({'error': 'Invalid credentials'}), 401

@app.route('/api/logout', methods=['POST'])
def logout():
    if 'user_id' in session:
        log_activity(session['user_id'], session['username'], 'logout', 'user', session['user_id'], "User logged out")
    session.clear()
    return jsonify({'success': True})

@app.route('/api/courses', methods=['GET'])
@login_required
def get_courses():
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM courses WHERE status = "active" ORDER BY exam_date')
    courses = cursor.fetchall()
    conn.close()
    
    courses_list = []
    for course in courses:
        courses_list.append({
            'id': course[0],
            'course_code': course[1],
            'course_name': course[2],
            'fee': course[3],
            'exam_date': course[4],
            'total_seats': course[5],
            'available_seats': course[6],
            'description': course[7],
            'status': course[8]
        })
    
    return jsonify(courses_list)

@app.route('/api/register-course', methods=['POST'])
@login_required
def register_course():
    data = request.json
    course_id = data.get('course_id')
    exam_center = data.get('exam_center', '')
    
    if session['role'] != 'student':
        return jsonify({'error': 'Only students can register for courses'}), 403
    
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    
    # Check if already registered
    cursor.execute('SELECT id FROM registrations WHERE user_id = ? AND course_id = ?', 
                   (session['user_id'], course_id))
    if cursor.fetchone():
        conn.close()
        return jsonify({'error': 'Already registered for this course'}), 400
    
    # Check available seats
    cursor.execute('SELECT available_seats FROM courses WHERE id = ?', (course_id,))
    seats = cursor.fetchone()
    if seats and seats[0] <= 0:
        conn.close()
        return jsonify({'error': 'No seats available'}), 400
    
    # Create registration
    cursor.execute('''
        INSERT INTO registrations (user_id, course_id, exam_center, status, payment_status)
        VALUES (?, ?, ?, 'pending', 'unpaid')
    ''', (session['user_id'], course_id, exam_center))
    
    registration_id = cursor.lastrowid
    
    # Update available seats
    cursor.execute('UPDATE courses SET available_seats = available_seats - 1 WHERE id = ?', (course_id,))
    
    conn.commit()
    conn.close()
    
    log_activity(session['user_id'], session['username'], 'register_course', 'registration', registration_id, 
                 f"Registered for course {course_id}")
    
    return jsonify({'success': True, 'registration_id': registration_id})

@app.route('/api/make-payment', methods=['POST'])
@login_required
def make_payment():
    data = request.json
    registration_id = data.get('registration_id')
    payment_method = data.get('payment_method', 'card')
    
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    
    # Get registration details
    cursor.execute('''
        SELECT r.id, r.user_id, r.course_id, c.fee, c.course_code, c.course_name
        FROM registrations r
        JOIN courses c ON r.course_id = c.id
        WHERE r.id = ? AND r.user_id = ?
    ''', (registration_id, session['user_id']))
    
    registration = cursor.fetchone()
    
    if not registration:
        conn.close()
        return jsonify({'error': 'Registration not found'}), 404
    
    # Generate transaction ID
    transaction_id = f"TXN{datetime.now().strftime('%Y%m%d%H%M%S')}{registration_id}"
    
    # Create payment record
    cursor.execute('''
        INSERT INTO payments (registration_id, amount, transaction_id, payment_method, status)
        VALUES (?, ?, ?, ?, 'completed')
    ''', (registration_id, registration[3], transaction_id, payment_method))
    
    # Update registration payment status
    cursor.execute('UPDATE registrations SET payment_status = "paid" WHERE id = ?', (registration_id,))
    
    conn.commit()
    conn.close()
    
    log_activity(session['user_id'], session['username'], 'make_payment', 'payment', registration_id,
                 f"Paid ₹{registration[3]} for {registration[5]}")
    
    return jsonify({
        'success': True, 
        'transaction_id': transaction_id,
        'amount': registration[3],
        'course_name': registration[5]
    })

@app.route('/api/my-registrations', methods=['GET'])
@login_required
def get_my_registrations():
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT r.id, c.course_code, c.course_name, c.exam_date, r.exam_center, 
               r.status, r.payment_status, r.registration_date,
               p.amount, p.transaction_id, p.payment_date
        FROM registrations r
        JOIN courses c ON r.course_id = c.id
        LEFT JOIN payments p ON r.id = p.registration_id
        WHERE r.user_id = ?
        ORDER BY r.registration_date DESC
    ''', (session['user_id'],))
    
    registrations = cursor.fetchall()
    conn.close()
    
    registrations_list = []
    for reg in registrations:
        registrations_list.append({
            'id': reg[0],
            'course_code': reg[1],
            'course_name': reg[2],
            'exam_date': reg[3],
            'exam_center': reg[4],
            'status': reg[5],
            'payment_status': reg[6],
            'registration_date': reg[7],
            'paid_amount': reg[8] if reg[8] else 0,
            'transaction_id': reg[9],
            'payment_date': reg[10]
        })
    
    return jsonify(registrations_list)

@app.route('/api/admin/registrations', methods=['GET'])
@admin_required
def admin_get_registrations():
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT r.id, u.full_name, u.registration_number, u.email, u.phone,
               c.course_code, c.course_name, r.exam_center, r.status, 
               r.payment_status, r.registration_date
        FROM registrations r
        JOIN users u ON r.user_id = u.id
        JOIN courses c ON r.course_id = c.id
        ORDER BY r.registration_date DESC
    ''')
    
    registrations = cursor.fetchall()
    conn.close()
    
    registrations_list = []
    for reg in registrations:
        registrations_list.append({
            'id': reg[0],
            'student_name': reg[1],
            'registration_number': reg[2],
            'email': reg[3],
            'phone': reg[4],
            'course_code': reg[5],
            'course_name': reg[6],
            'exam_center': reg[7],
            'status': reg[8],
            'payment_status': reg[9],
            'registration_date': reg[10]
        })
    
    return jsonify(registrations_list)

@app.route('/api/admin/approve-registration/<int:registration_id>', methods=['POST'])
@admin_required
def approve_registration(registration_id):
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    
    cursor.execute('''
        UPDATE registrations 
        SET status = 'approved', approved_by = ?, approved_date = CURRENT_TIMESTAMP
        WHERE id = ?
    ''', (session['user_id'], registration_id))
    
    conn.commit()
    conn.close()
    
    log_activity(session['user_id'], session['username'], 'approve_registration', 'registration', registration_id)
    
    return jsonify({'success': True})

@app.route('/api/admin/reject-registration/<int:registration_id>', methods=['POST'])
@admin_required
def reject_registration(registration_id):
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    
    cursor.execute('''
        UPDATE registrations 
        SET status = 'rejected', approved_by = ?, approved_date = CURRENT_TIMESTAMP
        WHERE id = ?
    ''', (session['user_id'], registration_id))
    
    conn.commit()
    conn.close()
    
    log_activity(session['user_id'], session['username'], 'reject_registration', 'registration', registration_id)
    
    return jsonify({'success': True})

@app.route('/api/admin/courses', methods=['GET'])
@admin_required
def admin_get_courses():
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM courses ORDER BY exam_date')
    courses = cursor.fetchall()
    conn.close()
    
    courses_list = []
    for course in courses:
        courses_list.append({
            'id': course[0],
            'course_code': course[1],
            'course_name': course[2],
            'fee': course[3],
            'exam_date': course[4],
            'total_seats': course[5],
            'available_seats': course[6],
            'description': course[7],
            'status': course[8]
        })
    
    return jsonify(courses_list)

@app.route('/api/admin/add-course', methods=['POST'])
@admin_required
def add_course():
    data = request.json
    course_code = data.get('course_code', '').strip()
    course_name = data.get('course_name', '').strip()
    fee = data.get('fee', 500)
    exam_date = data.get('exam_date', '')
    total_seats = data.get('total_seats', 50)
    description = data.get('description', '')
    
    if not all([course_code, course_name, exam_date]):
        return jsonify({'error': 'Please fill all required fields'}), 400
    
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    
    try:
        cursor.execute('''
            INSERT INTO courses (course_code, course_name, fee, exam_date, total_seats, available_seats, description)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (course_code, course_name, fee, exam_date, total_seats, total_seats, description))
        
        conn.commit()
        course_id = cursor.lastrowid
        conn.close()
        
        log_activity(session['user_id'], session['username'], 'add_course', 'course', course_id, 
                     f"Added course: {course_code}")
        
        return jsonify({'success': True, 'course_id': course_id})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({'error': 'Course code already exists'}), 400

@app.route('/api/admin/students', methods=['GET'])
@admin_required
def admin_get_students():
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, username, full_name, email, phone, registration_number, 
               dob, address, created_at, last_login
        FROM users 
        WHERE role = 'student'
        ORDER BY created_at DESC
    ''')
    students = cursor.fetchall()
    conn.close()
    
    students_list = []
    for student in students:
        students_list.append({
            'id': student[0],
            'username': student[1],
            'full_name': student[2],
            'email': student[3],
            'phone': student[4],
            'registration_number': student[5],
            'dob': student[6],
            'address': student[7],
            'created_at': student[8],
            'last_login': student[9]
        })
    
    return jsonify(students_list)

@app.route('/api/admin/stats', methods=['GET'])
@admin_required
def admin_get_stats():
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    
    cursor.execute('SELECT COUNT(*) FROM users WHERE role = "student"')
    total_students = cursor.fetchone()[0]
    
    cursor.execute('SELECT COUNT(*) FROM registrations')
    total_registrations = cursor.fetchone()[0]
    
    cursor.execute('SELECT COUNT(*) FROM registrations WHERE status = "pending"')
    pending_approvals = cursor.fetchone()[0]
    
    cursor.execute('SELECT SUM(amount) FROM payments')
    total_collection = cursor.fetchone()[0] or 0
    
    cursor.execute('SELECT COUNT(*) FROM courses WHERE status = "active"')
    active_courses = cursor.fetchone()[0]
    
    conn.close()
    
    return jsonify({
        'total_students': total_students,
        'total_registrations': total_registrations,
        'pending_approvals': pending_approvals,
        'total_collection': total_collection,
        'active_courses': active_courses
    })

@app.route('/api/dbadmin/logs', methods=['GET'])
def get_logs():
    if session.get('role') not in ['admin', 'dbadmin']:
        return jsonify({'error': 'Access denied'}), 403
    
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, username, action, entity_type, entity_id, details, created_at
        FROM activity_logs
        ORDER BY created_at DESC
        LIMIT 100
    ''')
    logs = cursor.fetchall()
    conn.close()
    
    logs_list = []
    for log in logs:
        logs_list.append({
            'id': log[0],
            'username': log[1],
            'action': log[2],
            'entity_type': log[3],
            'entity_id': log[4],
            'details': log[5],
            'created_at': log[6]
        })
    
    return jsonify(logs_list)

@app.route('/api/dbadmin/backup', methods=['GET'])
def backup_data():
    if session.get('role') not in ['admin', 'dbadmin']:
        return jsonify({'error': 'Access denied'}), 403
    
    conn = sqlite3.connect('exam_registration.db')
    cursor = conn.cursor()
    
    # Get all data
    cursor.execute('SELECT * FROM users')
    users = cursor.fetchall()
    
    cursor.execute('SELECT * FROM courses')
    courses = cursor.fetchall()
    
    cursor.execute('SELECT * FROM registrations')
    registrations = cursor.fetchall()
    
    cursor.execute('SELECT * FROM payments')
    payments = cursor.fetchall()
    
    cursor.execute('SELECT * FROM activity_logs')
    logs = cursor.fetchall()
    
    conn.close()
    
    backup_data = {
        'users': users,
        'courses': courses,
        'registrations': registrations,
        'payments': payments,
        'logs': logs,
        'exported_at': datetime.now().isoformat()
    }
    
    log_activity(session['user_id'], session['username'], 'backup_data', 'system', 0, "Exported database backup")
    
    return jsonify(backup_data)

if __name__ == '__main__':
    if os.path.exists('exam_registration.db'):
        os.remove('exam_registration.db')
    init_db()
    print("\n" + "="*60)
    print("🚀 EXAM REGISTRATION SYSTEM")
    print("="*60)
    print("\n🔐 Login Credentials:")
    print("-" * 30)
    print("Admin:     admin / admin123")
    print("DB Admin:  dbadmin / dbadmin123")
    print("\n📝 Students need to register first!")
    print("="*60)
    print("🌐 Access: http://localhost:5000")
    print("="*60 + "\n")
    app.run(debug=True)