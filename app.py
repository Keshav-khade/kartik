import os
import sys
from flask import Flask, render_template, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash
import mysql.connector

# Add directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from config.config import Config
from controllers.auth_controller import auth_bp
from controllers.student_controller import student_bp
from controllers.staff_controller import staff_bp
from controllers.admin_controller import admin_bp
from database.db_helper import DatabaseHelper
from services.ml_service import MLService
from services.stats_service import StatsService

app = Flask(__name__)
app.config.from_object(Config)

# Register Blueprints
app.register_blueprint(auth_bp)
app.register_blueprint(student_bp)
app.register_blueprint(staff_bp)
app.register_blueprint(admin_bp)

@app.route('/')
def index():
    if 'user_id' in session:
        role = session.get('role')
        if role == 'student':
            return redirect(url_for('student.dashboard'))
        elif role == 'staff':
            return redirect(url_for('staff.dashboard'))
        elif role == 'admin':
            return redirect(url_for('admin.dashboard'))
    return render_template('index.html')

@app.errorhandler(500)
def server_error(e):
    return render_template('error.html', title="Internal Server Error", 
                           message="An internal server error occurred. Please try again later or check database connection."), 500

@app.errorhandler(404)
def not_found_error(e):
    return render_template('error.html', title="Page Not Found", 
                           message="The page you are looking for does not exist."), 404

def initialize_database():
    """
    Checks if MySQL connection works, creates the database if it doesn't exist,
    executes schema.sql and sample_data.sql if tables are missing,
    and seeds default credentials for Student, Staff, and Admin roles.
    """
    print("Initializing Database connection...")
    conn = None
    cursor = None
    try:
        # Connect to MySQL server without database first to ensure server is accessible
        conn = mysql.connector.connect(
            host=Config.DB_HOST,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            port=Config.DB_PORT
        )
        cursor = conn.cursor()
        
        # Create database
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {Config.DB_DATABASE}")
        cursor.execute(f"USE {Config.DB_DATABASE}")
        conn.commit()
        
        # Check if table 'Users' exists
        cursor.execute("SHOW TABLES LIKE 'Users'")
        table_exists = cursor.fetchone()
        
        if not table_exists:
            print("Database tables not found. Executing schema.sql...")
            schema_path = os.path.join(Config.BASE_DIR, 'database', 'schema.sql')
            if os.path.exists(schema_path):
                with open(schema_path, 'r') as f:
                    schema_sql = f.read()
                # Split and execute sql statements
                statements = schema_sql.split(';')
                for stmt in statements:
                    stmt_clean = stmt.strip()
                    if stmt_clean:
                        cursor.execute(stmt_clean)
                conn.commit()
                print("Database schema imported successfully.")
                
            # Run sample data seeding
            sample_path = os.path.join(Config.BASE_DIR, 'database', 'sample_data.sql')
            if os.path.exists(sample_path):
                print("Importing menu sample items...")
                with open(sample_path, 'r') as f:
                    sample_sql = f.read()
                # Remove USE statements if any to keep execution direct
                sample_sql = sample_sql.replace(f"USE {Config.DB_DATABASE};", "")
                statements = sample_sql.split(';')
                for stmt in statements:
                    stmt_clean = stmt.strip()
                    if stmt_clean:
                        cursor.execute(stmt_clean)
                conn.commit()
                print("Sample menu items imported successfully.")
        
        # Check if default credentials exist and seed them
        cursor.execute("SELECT COUNT(*) as count FROM Users")
        users_count = cursor.fetchone()
        
        if users_count and users_count[0] == 0:
            print("Seeding default credentials...")
            insert_query = """
                INSERT INTO Users (name, email, mobile, password, role) 
                VALUES (%s, %s, %s, %s, %s)
            """
            
            # 1. Admin: admin@queue.com / admin123
            admin_pwd = generate_password_hash("admin123")
            cursor.execute(insert_query, ("System Admin", "admin@queue.com", "9876543210", admin_pwd, "admin"))
            
            # 2. Staff: staff@queue.com / staff123
            staff_pwd = generate_password_hash("staff123")
            cursor.execute(insert_query, ("Kitchen Staff", "staff@queue.com", "9876543211", staff_pwd, "staff"))
            
            # 3. Student: student@queue.com / student123
            student_pwd = generate_password_hash("student123")
            cursor.execute(insert_query, ("Rahul Sharma", "student@queue.com", "9876543212", student_pwd, "student"))
            
            conn.commit()
            print("Default users seeded successfully:")
            print("  - Admin: admin@queue.com / admin123")
            print("  - Staff: staff@queue.com / staff123")
            print("  - Student: student@queue.com / student123")
            
    except mysql.connector.Error as err:
        print(f"CRITICAL: Database initialization failed! Details: {str(err)}")
        print("Ensure MySQL server is running and configuration in config/config.py is correct.")
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

if __name__ == '__main__':
    # Initialize Database structure
    initialize_database()
    
    # Trigger model check/training on startup to guarantee pickles are ready
    try:
        print("Checking Machine Learning models...")
        MLService._load_models()
        # Generate initial charts so they render immediately
        print("Generating analytical charts...")
        StatsService.generate_charts()
    except Exception as e:
        print(f"Error checking models or generating charts at startup: {str(e)}")
        
    # Start Flask development server
    # Running on 0.0.0.0 enables access from local network if desired, port 5000 is default
    app.run(host='0.0.0.0', port=5000, debug=True)
