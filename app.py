import os
from flask import Flask
from flask_login import LoginManager
from database.db import db
import json

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

def create_app():
    app = Flask(__name__)
    
    # App config
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'default-secret-key-change-in-prod')
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///echomind.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    # Upload folder config
    UPLOAD_FOLDER = os.path.join(os.path.abspath(os.path.dirname(__file__)), 'uploads')
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
    
    # Profile Pictures folder config
    PROFILE_PICS_FOLDER = os.path.join(os.path.abspath(os.path.dirname(__file__)), 'static', 'profile_pictures')
    os.makedirs(PROFILE_PICS_FOLDER, exist_ok=True)
    app.config['PROFILE_PICS_FOLDER'] = PROFILE_PICS_FOLDER
    
    # Initialize DB
    db.init_app(app)
    
    # Create tables
    with app.app_context():
        from models.user import User
        from models.document import DocumentRecord
        from models.conversation import Conversation
        from sqlalchemy import text
        db.create_all()
        
        # Add role column if it doesn't exist
        try:
            db.session.execute(text("ALTER TABLE user ADD COLUMN role VARCHAR(20) DEFAULT 'user'"))
            db.session.commit()
        except:
            db.session.rollback()
            
        # Add profile_picture column if it doesn't exist
        try:
            db.session.execute(text("ALTER TABLE user ADD COLUMN profile_picture VARCHAR(500)"))
            db.session.commit()
        except:
            db.session.rollback()
            
        # Seed default admin user
        admin = User.query.filter_by(email='admin@echomind.cc').first()
        if not admin:
            admin = User(username='admin', email='admin@echomind.cc', role='admin')
            admin.set_password('EchoMindLess')
            db.session.add(admin)
            db.session.commit()

    # Flask-Login configuration
    login_manager = LoginManager()
    login_manager.login_view = 'auth.login'
    login_manager.login_message_category = 'info'
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        from models.user import User
        return User.query.get(int(user_id))
    
    # Register blueprints (routes)
    from routes.pages import pages_bp
    from routes.auth import auth_bp
    from routes.api import api_bp
    from routes.profile import profile_bp
    from routes.admin import admin_bp
    
    app.register_blueprint(pages_bp)
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(api_bp, url_prefix='/api')
    app.register_blueprint(profile_bp, url_prefix='/profile')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    
    return app

if __name__ == '__main__':
    app = create_app()
    app.run(debug=True, host='0.0.0.0', port=5000)
