from flask import Blueprint, render_template, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from database.db import db
from models.user import User
from models.document import DocumentRecord
from sqlalchemy import func

admin_bp = Blueprint('admin', __name__)

@admin_bp.before_request
@login_required
def check_admin():
    if not current_user.is_admin:
        flash("You do not have permission to access the admin panel.", "error")
        return redirect(url_for('pages.index'))

@admin_bp.route('/dashboard')
def dashboard():
    # Show active users, registered users, and document count mapped to them
    users = User.query.all()
    active_users_count = len(users)  # Since this is a simple local app, all users are considered active
    
    # Query document count per user
    user_stats = []
    total_docs = 0
    for user in users:
        docs = DocumentRecord.query.filter_by(user_id=user.id).count()
        total_docs += docs
        user_stats.append({
            'user': user,
            'doc_count': docs
        })
        
    return render_template('admin.html', 
                           user_stats=user_stats, 
                           active_users_count=active_users_count, 
                           total_docs=total_docs)

@admin_bp.route('/delete_user/<int:user_id>', methods=['POST'])
def delete_user(user_id):
    if user_id == current_user.id:
        return jsonify({"error": "Cannot delete your own admin account."}), 400
        
    user = User.query.get(user_id)
    if not user:
        return jsonify({"error": "User not found."}), 404
        
    try:
        # Delete related documents first
        DocumentRecord.query.filter_by(user_id=user_id).delete()
        db.session.delete(user)
        db.session.commit()
        return jsonify({"message": "User deleted successfully."}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500
