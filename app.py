from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from functools import wraps
from pymongo import MongoClient
from bson.objectid import ObjectId
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import re
import os

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'nove_luxury_secret_key_2026')

# MongoDB Connection
MONGO_URI = os.environ.get('MONGO_URI', 'mongodb+srv://jash1239:nove6382@nove.hvd159o.mongodb.net/?appName=nove')
client = MongoClient(MONGO_URI)
db = client['nove']
users_collection = db['users']

# Create indexes for better performance
try:
    users_collection.create_index('email', unique=True)
    users_collection.create_index('username', unique=True)
except:
    pass  # Index already exists

# Login required decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    return decorated_function

# Admin required decorator
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login_page'))
        if session.get('role') != 'Admin':
            flash('Admin access required.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def index():
    user = None
    if 'user_id' in session:
        user = {
            'username': session.get('username'),
            'email': session.get('email'),
            'role': session.get('role'),
            'first_name': session.get('first_name')
        }
    return render_template('index.html', user=user)

@app.route('/login')
def login_page():
    if 'user_id' in session:
        return redirect(url_for('index'))
    return render_template('login.html')

@app.route('/api/login', methods=['POST'])
def api_login():
    """Login API endpoint"""
    data = request.get_json()
    email = data.get('email', '').strip().lower()
    password = data.get('password', '').strip()
    
    if not email or not password:
        return jsonify({'success': False, 'message': 'Please enter both email and password.'}), 400
    
    # Find user by email
    user = users_collection.find_one({'email': email})
    
    if user and check_password_hash(user['password'], password):
        # Check if user is active
        if not user.get('is_active', True):
            return jsonify({'success': False, 'message': 'Your account has been deactivated. Please contact support.'}), 401
        
        # Update last login time
        users_collection.update_one(
            {'_id': user['_id']},
            {'$set': {'last_login': datetime.utcnow()}}
        )
        
        # Set session
        session['user_id'] = str(user['_id'])
        session['username'] = user['username']
        session['email'] = user['email']
        session['role'] = user['role']
        session['first_name'] = user.get('first_name', '')
        
        return jsonify({
            'success': True, 
            'message': f'Welcome back, {user["first_name"] or user["username"]}!',
            'role': user['role']
        })
    
    return jsonify({'success': False, 'message': 'Invalid email or password.'}), 401

@app.route('/register')
def register_page():
    if 'user_id' in session:
        return redirect(url_for('index'))
    return render_template('register.html')

@app.route('/api/register', methods=['POST'])
def api_register():
    """Registration API endpoint - handles 3-step registration data"""
    data = request.get_json()
    
    # Step 1: Role
    role = data.get('role', 'Customer')
    if role not in ['Customer', 'Admin']:
        role = 'Customer'
    
    # Step 2: Personal Information
    first_name = data.get('first_name', '').strip()
    last_name = data.get('last_name', '').strip()
    email = data.get('email', '').strip().lower()
    phone = data.get('phone', '').strip()
    dob = data.get('dob', '').strip()
    
    # Step 3: Security
    username = data.get('username', '').strip().lower()
    password = data.get('password', '').strip()
    confirm_password = data.get('confirm_password', '').strip()
    
    # Validation
    errors = []
    
    if not first_name:
        errors.append('First name is required.')
    if not last_name:
        errors.append('Last name is required.')
    if not email:
        errors.append('Email address is required.')
    elif not re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', email):
        errors.append('Please enter a valid email address.')
    if not phone:
        errors.append('Phone number is required.')
    elif not re.match(r'^[\+]?[0-9\s\-\(\)]{8,20}$', phone):
        errors.append('Please enter a valid phone number.')
    if not dob:
        errors.append('Date of birth is required.')
    if not username:
        errors.append('Username is required.')
    elif len(username) < 3:
        errors.append('Username must be at least 3 characters long.')
    elif not re.match(r'^[a-zA-Z0-9_]+$', username):
        errors.append('Username can only contain letters, numbers, and underscores.')
    if not password:
        errors.append('Password is required.')
    elif len(password) < 4:
        errors.append('Password must be at least 4 characters.')
    if password != confirm_password:
        errors.append('Passwords do not match.')
    
    # Check for existing email or username
    if users_collection.find_one({'email': email}):
        errors.append('Email address already registered.')
    
    if users_collection.find_one({'username': username}):
        errors.append('Username already taken.')
    
    if errors:
        return jsonify({'success': False, 'message': errors[0], 'errors': errors}), 400
    
    # Hash the password
    hashed_password = generate_password_hash(password)
    
    # Create new user
    new_user = {
        'username': username,
        'email': email,
        'password': hashed_password,
        'role': role,
        'first_name': first_name,
        'last_name': last_name,
        'phone': phone,
        'dob': dob,
        'created_at': datetime.utcnow(),
        'last_login': None,
        'is_active': True,
        'preferences': {
            'newsletter': False,
            'marketing_emails': False
        },
        'addresses': []
    }
    
    try:
        result = users_collection.insert_one(new_user)
        
        return jsonify({
            'success': True,
            'message': f'Welcome to NOVE, {first_name}! Your account has been created.',
            'role': role
        })
    except Exception as e:
        return jsonify({'success': False, 'message': 'An error occurred during registration. Please try again.'}), 500

@app.route('/api/logout', methods=['POST'])
def api_logout():
    """Logout endpoint"""
    session.clear()
    return jsonify({'success': True, 'message': 'Logged out successfully.'})

@app.route('/api/check-auth', methods=['GET'])
def check_auth():
    """Check if user is logged in"""
    if 'user_id' in session:
        return jsonify({
            'authenticated': True,
            'user': {
                'username': session.get('username'),
                'email': session.get('email'),
                'role': session.get('role'),
                'first_name': session.get('first_name')
            }
        })
    return jsonify({'authenticated': False})

@app.route('/profile')
@login_required
def profile():
    user = {
        'username': session.get('username'),
        'email': session.get('email'),
        'role': session.get('role'),
        'first_name': session.get('first_name')
    }
    return render_template('profile.html', user=user)

@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    users = list(users_collection.find({}, {'password': 0}))  # Exclude password field
    # Convert ObjectId to string for JSON serialization
    for user in users:
        user['_id'] = str(user['_id'])
    
    current_user = {
        'username': session.get('username'),
        'email': session.get('email'),
        'role': session.get('role'),
        'first_name': session.get('first_name')
    }
    
    return render_template('admin_dashboard.html', users=users, current_user=current_user)

# Error handlers
@app.errorhandler(404)
def not_found(error):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    return render_template('500.html'), 500

# Run the app
if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)