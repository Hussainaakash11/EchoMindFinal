from flask import Blueprint, render_template
from flask_login import login_required
import json

pages_bp = Blueprint('pages', __name__)

@pages_bp.route('/')
def index():
    return render_template('index.html')

@pages_bp.route('/upload')
@login_required
def upload():
    return render_template('upload.html')

@pages_bp.route('/results')
@pages_bp.route('/results/<int:conversation_id>')
@login_required
def results(conversation_id=None):
    from models.conversation import Conversation
    from flask_login import current_user
    from flask import session
    
    conv_data = None
    cid = conversation_id or session.get('conversation_id')
    if cid:
        conv = Conversation.query.get(cid)
        if conv and conv.user_id == current_user.id:
            # Safely parse JSON properties
            try:
                insights = json.loads(conv.insights) if conv.insights else []
            except Exception:
                insights = []
                
            try:
                sentiment = json.loads(conv.sentiment) if conv.sentiment else {}
            except Exception:
                sentiment = {}

            # Prepare dictionary to pass to template
            conv_data = {
                "id": conv.id,
                "file_name": conv.file_name,
                "file_path": conv.file_path,
                "transcription": conv.transcription,
                "diarization": conv.diarization,
                "summary": conv.summary,
                "insights": insights,
                "sentiment": sentiment
            }
            
    return render_template('results.html', past_conversation=conv_data)

@pages_bp.route('/about')
def about():
    return render_template('about.html')

@pages_bp.route('/contact')
def contact():
    return render_template('contact.html')

@pages_bp.route('/team')
def team():
    return render_template('team.html')

@pages_bp.route('/membership')
def membership():
    return render_template('membership.html')
