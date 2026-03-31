from database.db import db
from datetime import datetime

class Conversation(db.Model):
    __tablename__ = 'conversations'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    file_name = db.Column(db.String(300), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    transcription = db.Column(db.Text, nullable=True)
    diarization = db.Column(db.Text, nullable=True)
    summary = db.Column(db.Text, nullable=True)
    insights = db.Column(db.Text, nullable=True) # stored as json string or plain text
    sentiment = db.Column(db.String(50), nullable=True)
    upload_date = db.Column(db.DateTime, default=datetime.utcnow)
