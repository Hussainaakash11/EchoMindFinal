import os
import uuid
import mimetypes
from io import BytesIO
from datetime import datetime
from flask import Blueprint, request, jsonify, current_app, session, send_file
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from flask_login import login_required, current_user
from database.db import db
from models.document import DocumentRecord
from models.conversation import Conversation
import json
from utils.gemini_helper import upload_to_gemini, transcribe_file, diarize_file, summarize_content
from utils.rag_helper import create_embeddings, query_rag

api_bp = Blueprint('api', __name__)
global_cache = {}

ALLOWED_EXTENSIONS = {'mp3', 'wav', 'm4a', 'flac', 'aac', 'mp4', 'mov', 'mkv', 'avi', 'txt', 'pdf', 'doc', 'docx'}

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@api_bp.route('/upload', methods=['POST'])
@login_required
def upload_file():
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
        
    if file and allowed_file(file.filename):
        # Generate a unique filename and save
        ext = file.filename.rsplit('.', 1)[1].lower()
        filename = f"{uuid.uuid4()}.{ext}"
        filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        # Upload to Gemini immediately so it processes while user navigates to results
        try:
            mime_type, _ = mimetypes.guess_type(filepath)
            # Send file to Gemini API (wait for processing)
            gemini_file = upload_to_gemini(filepath, mime_type=mime_type)
            # Store the gemini URI or name in session
            session['gemini_file_name'] = gemini_file.name
            session['upload_context'] = request.form.get('context', '')
            
            # Record an activity log
            new_doc = DocumentRecord(filename=file.filename, user_id=current_user.id)
            db.session.add(new_doc)
            
            # Record conversation
            new_conv = Conversation(
                user_id=current_user.id,
                file_name=file.filename,
                file_path=filepath
            )
            db.session.add(new_conv)
            
            db.session.commit()
            session['conversation_id'] = new_conv.id
            
            return jsonify({
                "message": "Upload successful", 
                "gemini_file_name": gemini_file.name
            }), 200
        except Exception as e:
            return jsonify({"error": str(e)}), 500
            
    return jsonify({"error": "File type not allowed"}), 400

@api_bp.route('/transcribe', methods=['POST'])
@login_required
def api_transcribe():
    gemini_file_name = session.get('gemini_file_name')
    if not gemini_file_name:
        return jsonify({"error": "No file context in session"}), 400
        
    try:
        data = request.get_json(silent=True) or {}
        language = data.get('language', 'Default')
        context = session.get('upload_context', '')
        transcript = transcribe_file(gemini_file_name, context=context, language=language)
        global_cache[gemini_file_name] = transcript
        
        # Save to DB
        conv_id = session.get('conversation_id')
        if conv_id:
            conv = Conversation.query.get(conv_id)
            if conv:
                conv.transcription = transcript
                db.session.commit()
                
        return jsonify({"transcript": transcript}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@api_bp.route('/diarize', methods=['POST'])
@login_required
def api_diarize():
    gemini_file_name = session.get('gemini_file_name')
    if not gemini_file_name:
        return jsonify({"error": "No file context in session"}), 400
        
    try:
        data = request.get_json(silent=True) or {}
        language = data.get('language', 'Default')
        context = session.get('upload_context', '')
        diarized = diarize_file(gemini_file_name, context=context, language=language)
        
        # Save to DB
        conv_id = session.get('conversation_id')
        if conv_id:
            conv = Conversation.query.get(conv_id)
            if conv:
                conv.diarization = diarized
                db.session.commit()
                
        return jsonify({"diarized": diarized}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@api_bp.route('/summarize', methods=['POST'])
@login_required
def api_summarize():
    gemini_file_name = session.get('gemini_file_name')
    if not gemini_file_name:
        return jsonify({"error": "No file context in session"}), 400
        
    try:
        data = request.get_json(silent=True) or {}
        language = data.get('language', 'Default')
        summary_length = data.get('summary_length', 'Detailed')
        summary_type = data.get('summary_type', 'Paragraph')
        context = session.get('upload_context', '')
        summary_data = summarize_content(gemini_file_name, context=context, language=language, summary_length=summary_length, summary_type=summary_type)
        
        # Save to DB
        conv_id = session.get('conversation_id')
        if conv_id:
            conv = Conversation.query.get(conv_id)
            if conv:
                conv.summary = summary_data.get('summary', '')
                conv.insights = json.dumps(summary_data.get('key_insights', []))
                conv.sentiment = json.dumps(summary_data.get('emotion_keywords', {}))
                db.session.commit()
        
        # Now populate RAG embeddings
        file_key = f"conv_{conv_id}" if conv_id else gemini_file_name
        transcript = global_cache.get(gemini_file_name, "")
        knowledge_base = transcript + "\n\nSUMMARY:\n" + str(summary_data)
        create_embeddings(file_key, knowledge_base)
        
        return jsonify(summary_data), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@api_bp.route('/ask', methods=['POST'])
@login_required
def api_ask():
    data = request.json or {}
    question = data.get('question')
    conv_id = data.get('conversation_id') or session.get('conversation_id')
    language = data.get('language', 'Default')
    
    if not question:
        return jsonify({"error": "Question is required"}), 400
        
    if not conv_id:
        # Fallback to gemini_file_name if conv_id is completely missing
        gemini_file_name = session.get('gemini_file_name')
        if not gemini_file_name:
            return jsonify({"error": "No file context in session"}), 400
        file_key = gemini_file_name
    else:
        # Validate conversation ownership
        from models.conversation import Conversation
        conv = Conversation.query.get(conv_id)
        if not conv or conv.user_id != current_user.id:
            return jsonify({"error": "Invalid conversation"}), 403
            
        file_key = f"conv_{conv.id}"
        
        # Build embeddings on the fly if missing from in-memory vector store
        from utils.rag_helper import vector_store, create_embeddings
        if file_key not in vector_store:
            knowledge_base = (conv.transcription or "") + "\n\nSUMMARY:\n" + (conv.summary or "")
            if knowledge_base.strip():
                create_embeddings(file_key, knowledge_base)
            else:
                return jsonify({"error": "Conversation context is empty"}), 400

    try:
        from utils.rag_helper import query_rag
        answer = query_rag(file_key, question, language=language)
        return jsonify({"answer": answer}), 200
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@api_bp.route('/generate_pdf', methods=['POST'])
@login_required
def api_generate_pdf():
    try:
        data = request.json
        if not data:
            return jsonify({"error": "No data provided"}), 400
            
        transcript = data.get('transcript', 'Not Available')
        diarization = data.get('diarization', 'Not Available')
        summary = data.get('summary', 'Not Available')
        insights = data.get('insights', [])
        
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter,
                                rightMargin=40, leftMargin=40,
                                topMargin=40, bottomMargin=40)
        
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle('TitleStyle', parent=styles['Heading1'], alignment=TA_CENTER)
        h2_style = styles['Heading2']
        normal_style = styles['Normal']
        
        flowables = []
        
        # Header
        flowables.append(Paragraph("EchoMind AI Report", title_style))
        flowables.append(Spacer(1, 12))
        flowables.append(Paragraph(f"Generated by: {current_user.username} ({current_user.email})", normal_style))
        flowables.append(Paragraph(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}", normal_style))
        flowables.append(Spacer(1, 24))
        
        # Summary
        flowables.append(Paragraph("Executive Summary", h2_style))
        flowables.append(Paragraph(summary, normal_style))
        flowables.append(Spacer(1, 16))
        
        # Insights
        flowables.append(Paragraph("Key Takeaways", h2_style))
        for insight in insights:
            flowables.append(Paragraph(f"• {insight}", normal_style))
        flowables.append(Spacer(1, 16))
        
        # Diarization
        flowables.append(Paragraph("Speaker Diarization", h2_style))
        # Replace newlines with breaks
        flowables.append(Paragraph(diarization.replace('\n', '<br/>'), normal_style))
        flowables.append(Spacer(1, 16))
        
        # Transcript
        flowables.append(Paragraph("Raw Transcript", h2_style))
        flowables.append(Paragraph(transcript.replace('\n', '<br/>'), normal_style))
        
        # Build PDF
        doc.build(flowables)
        buffer.seek(0)
        
        return send_file(
            buffer,
            as_attachment=True,
            download_name='EchoMind_Report.pdf',
            mimetype='application/pdf'
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@api_bp.route('/serve_file/<int:conversation_id>', methods=['GET'])
@login_required
def serve_file(conversation_id):
    conv = Conversation.query.get_or_404(conversation_id)
    if conv.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    
    directory = os.path.dirname(conv.file_path)
    filename = os.path.basename(conv.file_path)
    from flask import send_from_directory
    return send_from_directory(directory, filename)
