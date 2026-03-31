from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash
from flask_login import login_required, current_user
from database.db import db
from models.user import User
from models.document import DocumentRecord
from models.conversation import Conversation
import os, uuid
from flask import current_app

profile_bp = Blueprint('profile', __name__)

@profile_bp.route('/', methods=['GET'])
@login_required
def profile_page():
    # Get recent activity
    conversations = Conversation.query.filter_by(user_id=current_user.id).order_by(Conversation.upload_date.desc()).all()
    total_docs = len(conversations)
    return render_template('profile.html', conversations=conversations, total_docs=total_docs)

@profile_bp.route('/api/update', methods=['POST'])
@login_required
def update_profile():
    data = request.json
    try:
        if 'name' in data and data['name']:
            current_user.username = data['name']
        if 'email' in data and data['email']:
            current_user.email = data['email']
        if 'password' in data and data['password']:
            current_user.set_password(data['password'])
            
        db.session.commit()
        return jsonify({"message": "Profile updated successfully"})
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 400

@profile_bp.route('/api/upload_picture', methods=['POST'])
@login_required
def upload_profile_picture():
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
        
    if file:
        ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
        if ext not in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
            return jsonify({"error": "Invalid file type"}), 400
            
        filename = f"user_{current_user.id}_{uuid.uuid4().hex[:8]}.{ext}"
        filepath = os.path.join(current_app.config['PROFILE_PICS_FOLDER'], filename)
        file.save(filepath)
        
        # update db
        current_user.profile_picture = filename
        db.session.commit()
        
        return jsonify({"message": "Profile picture updated", "filename": filename})
    
    return jsonify({"error": "Unknown error"}), 500
