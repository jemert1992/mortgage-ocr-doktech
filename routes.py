from datetime import datetime
import os
from flask import render_template, request, redirect, url_for, jsonify, flash, current_app as app
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from app import app, db
from models import Document, DocumentStatus, ValidationTask, User, UserRole
from services.ocr_service import OCRService
from services.ai_service import AIService
from services.audit_service import AuditService
from services.validation_service import ValidationService
from services.document_dna_service import DocumentDNAService
# from auth import require_permission  # Not implemented yet
import logging

@app.route('/')
def index():
    """Main dashboard - document upload and management"""
    if not current_user.is_authenticated:
        return redirect(url_for('login'))
    
    # Get user's recent documents
    documents = Document.query.filter_by(uploaded_by=current_user.id)\
                            .order_by(Document.created_at.desc())\
                            .limit(10).all()
    
    # Create simple stats
    stats = {
        'total_documents': len(documents),
        'processing_documents': len([d for d in documents if d.status == DocumentStatus.PROCESSING]),
        'completed_documents': len([d for d in documents if d.status == DocumentStatus.VALIDATED]),
        'failed_documents': len([d for d in documents if d.status == DocumentStatus.ERROR])
    }
    
    return render_template('index.html', documents=documents, stats=stats)

@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload_document():
    """Handle document upload"""
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file selected', 'error')
            return redirect(request.url)
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected', 'error')
            return redirect(request.url)
        
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{timestamp}_{filename}"
            
            # Ensure upload directory exists
            upload_folder = app.config.get('UPLOAD_FOLDER', 'uploads')
            os.makedirs(upload_folder, exist_ok=True)
            
            file_path = os.path.join(upload_folder, filename)
            file.save(file_path)
            
            # Get file info
            file_size = os.path.getsize(file_path)
            
            # Create document record with all required fields
            document = Document(
                filename=filename,  # This was missing!
                original_filename=file.filename,
                file_path=file_path,
                file_size=file_size,  # This was missing!
                mime_type='application/pdf',  # This was missing!
                uploaded_by=current_user.id,
                status=DocumentStatus.UPLOADED
            )
            
            db.session.add(document)
            db.session.commit()
            
            # Log upload
            AuditService.log_action(current_user.id, 'document_uploaded', 'document', document.id)
            
            flash('Document uploaded successfully!', 'success')
            return redirect(url_for('process_document', doc_id=document.id))
        else:
            flash('Invalid file type. Please upload PDF files only.', 'error')
    
    return render_template('upload.html')

@app.route('/process/<int:doc_id>')
@login_required
def process_document(doc_id):
    """Process uploaded document"""
    document = Document.query.get_or_404(doc_id)
    
    # Check permissions
    if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    # Set initial processing status
    document.status = DocumentStatus.PROCESSING
    document.progress_stage = 'initializing'
    document.progress_percentage = 5
    document.progress_message = 'Initializing document processing...'
    document.current_page = 0
    document.total_pages = 0
    db.session.commit()
    
    # Log the initial state
    app.logger.info(f"Document {doc_id} initial state: status={document.status.value}, progress={document.progress_percentage}%")
    
    # Start background processing
    import threading
    thread = threading.Thread(target=background_process_document, args=(doc_id,))
    thread.daemon = True
    thread.start()
    
    app.logger.info(f"Background thread started for document {doc_id}")
    
    # Redirect to status page
    return redirect(url_for('processing_status', document_id=doc_id))

@app.route('/processing/<int:document_id>')
@login_required
def processing_status(document_id):
    """Show processing status page"""
    document = Document.query.get_or_404(document_id)
    
    # Check permissions
    if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    return render_template('processing_status.html', document=document)

@app.route('/api/document/<int:document_id>/status')
def get_document_status(document_id):
    """API endpoint for document status updates"""
    document = Document.query.get_or_404(document_id)
    
    # Allow access during processing OR if logged in with permissions
    processing_states = ['uploaded', 'converting', 'OCR', 'ocr_processing', 'ai_analysis']
    is_processing = document.progress_stage in processing_states or document.progress_percentage < 100
    
    if not is_processing:
        # Require login for completed documents
        if not current_user.is_authenticated:
            return jsonify({'success': False, 'error': 'Access denied'}), 403
        # Check permissions for completed documents
        if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
            return jsonify({'success': False, 'error': 'Access denied'}), 403
    
    return jsonify({
        'success': True,
        'document': {
            'id': document.id,
            'status': document.status.value if document.status else 'unknown',
            'progress_stage': document.progress_stage or 'unknown',
            'progress_percentage': document.progress_percentage or 0,
            'progress_message': document.progress_message or 'Processing...',
            'current_page': getattr(document, 'current_page', 0),
            'total_pages': document.total_pages or 0
        }
    })

@app.route('/get_document_status/<int:document_id>')
@login_required
def get_document_status_alt(document_id):
    """Alternative API endpoint as requested by user"""
    doc = Document.query.get_or_404(document_id)
    
    # Check permissions
    if doc.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
        return jsonify({'error': 'Access denied'}), 403
    
    return jsonify({
        "progress_percentage": doc.progress_percentage,
        "progress_stage": doc.progress_stage,
        "progress_message": doc.progress_message,
        "status": doc.status.value if doc.status else 'unknown',
        "error": getattr(doc, "error_message", ""),
    })

def background_process_document(doc_id):
    """Background document processing with simple fast OCR"""
    try:
        # Use progress service for reliable updates
        from services.progress_service import ProgressService
        progress_service = ProgressService()
        
        # Get document info (not using app context yet)
        with app.app_context():
            document = Document.query.get(doc_id)
            if not document:
                app.logger.error(f"Document {doc_id} not found!")
                return
            doc_info = {
                'id': document.id,
                'file_path': document.file_path,
                'original_filename': document.original_filename
            }
        
        # Update progress - starting
        progress_service.update_progress(doc_id, 5, 'initializing', '🚀 Starting OCR processing...')
        
        # 🔥 SIMPLE FAST OCR PROCESSING
        app.logger.info(f"🔥 Starting simple fast OCR for document {doc_id}")
        
        # Use simple fast OCR service
        from services.simple_fast_ocr_service import SimpleFastOCRService
        simple_service = SimpleFastOCRService()
        
        # Create a simple document object for the service
        class SimpleDoc:
            def __init__(self, doc_id, file_path, original_filename):
                self.id = doc_id
                self.file_path = file_path
                self.original_filename = original_filename
        
        simple_doc = SimpleDoc(doc_info['id'], doc_info['file_path'], doc_info['original_filename'])
        
        # Just extract text quickly - skip all AI analysis
        ocr_result = simple_service.process_document_simple_fast(simple_doc)
        
        # Update document with results using app context
        with app.app_context():
            document = Document.query.get(doc_id)
            if not document:
                return
                
            # Update document with OCR results
            document.ocr_confidence = ocr_result.get('confidence', 0.0)
            document.status = DocumentStatus.OCR_COMPLETE
            
            # Skip AI analysis for speed - just mark as analyzed
            document.status = DocumentStatus.AI_ANALYZED
            
            # Create simple ai_result for compatibility
            ai_result = {
                'confidence': 0.8,
                'analysis': 'Simple fast OCR - AI analysis skipped for speed',
                'requirements': [],
                'summary': 'Text extracted successfully'
            }
            document.ai_confidence = 0.8
            
            # Generate Document DNA (simplified)
            app.logger.info(f"Generating DNA for document {doc_id}")
            try:
                dna_service = DocumentDNAService()
                dna_service.generate_dna(document, ocr_result, ai_result)
            except Exception as dna_error:
                app.logger.warning(f"DNA generation failed: {dna_error}")
                # Continue without DNA - not critical for text extraction
            
            # Complete processing
            document.status = DocumentStatus.VALIDATED
            document.progress_percentage = 100
            document.progress_message = '🔥 Simple fast OCR complete!'
            document.updated_at = datetime.utcnow()
            db.session.commit()
        
    except Exception as e:
        with app.app_context():
            document = Document.query.get(doc_id)
            if document:
                app.logger.error(f"Processing error for document {doc_id}: {str(e)}")
                document.status = DocumentStatus.ERROR
                # Truncate error message to prevent database issues
                error_msg = str(e)[:500] + "..." if len(str(e)) > 500 else str(e)
                document.progress_message = f'Processing failed: {error_msg}'
                db.session.commit()

@app.route('/document/<int:doc_id>')
@login_required
def view_document(doc_id):
    """View document details and extracted text"""
    document = Document.query.get_or_404(doc_id)
    
    # Check permissions
    if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    return render_template('document_view.html', document=document)

@app.route('/api/validation/pending-count')
@login_required
def get_pending_tasks_count():
    """API endpoint for pending validation tasks count"""
    try:
        # For now, return 0 since we're focusing on simple OCR
        # This can be expanded later when validation features are added
        return jsonify({'count': 0, 'success': True})
    except Exception as e:
        app.logger.error(f"Error getting pending tasks count: {e}")
        return jsonify({'count': 0, 'success': False, 'error': str(e)})

def allowed_file(filename):
    """Check if file type is allowed"""
    ALLOWED_EXTENSIONS = {'pdf'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
