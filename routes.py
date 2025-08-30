import os
import json
from datetime import datetime
from flask import render_template, request, redirect, url_for, flash, jsonify, send_file
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename

from app import app, db
from models import Document, DocumentStatus, UserRole, ValidationTask, AuditLog, ExportJob
from services.ocr_service import OCRService
from services.ai_service import AIService
from services.document_dna_service import DocumentDNAService
from services.validation_service import ValidationService
from services.export_service import ExportService
from services.audit_service import AuditService
from utils.helpers import allowed_file, get_file_hash
from utils.security import require_permission

@app.route('/')
@login_required
def index():
    """Main dashboard"""
    # Get user's recent documents
    recent_docs = Document.query.filter_by(uploaded_by=current_user.id)\
                               .order_by(Document.created_at.desc())\
                               .limit(10).all()
    
    # Get validation tasks assigned to user
    validation_tasks = ValidationTask.query.filter_by(assigned_to=current_user.id, status='pending')\
                                          .order_by(ValidationTask.created_at.desc())\
                                          .limit(5).all()
    
    # Dashboard statistics
    stats = {
        'total_documents': Document.query.filter_by(uploaded_by=current_user.id).count(),
        'processing': Document.query.filter_by(uploaded_by=current_user.id, status=DocumentStatus.PROCESSING).count(),
        'validation_pending': ValidationTask.query.filter_by(assigned_to=current_user.id, status='pending').count(),
        'completed_today': Document.query.filter_by(uploaded_by=current_user.id, status=DocumentStatus.VALIDATED)\
                                         .filter(Document.updated_at >= datetime.utcnow().date()).count()
    }
    
    return render_template('dashboard.html', 
                         recent_docs=recent_docs, 
                         validation_tasks=validation_tasks,
                         stats=stats)

@app.route('/reset_stuck_documents', methods=['POST'])
@login_required
def reset_stuck_documents():
    """Reset documents that are stuck in processing state"""
    try:
        # Find documents stuck in processing
        stuck_docs = Document.query.filter(
            Document.status == DocumentStatus.PROCESSING
        ).all()
        
        reset_count = 0
        for doc in stuck_docs:
            doc.status = DocumentStatus.UPLOADED
            doc.progress_stage = 'uploaded'
            doc.progress_percentage = 0
            doc.progress_message = 'Document reset and ready for processing'
            doc.current_page = None
            reset_count += 1
        
        db.session.commit()
        
        flash(f'Reset {reset_count} stuck documents successfully!', 'success')
        return jsonify({'success': True, 'reset_count': reset_count})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'error': str(e)})

@app.route('/processing/<int:document_id>')
@login_required
def processing_status(document_id):
    """Advanced processing status page"""
    document = Document.query.get_or_404(document_id)
    
    # Check if user owns this document or has permission
    if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    return render_template('processing_status.html', document=document)

@app.route('/api/document/<int:document_id>/status')
@login_required
def get_document_status(document_id):
    """API endpoint for real-time status updates"""
    try:
        document = Document.query.get_or_404(document_id)
        
        # Check permissions
        if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
            return jsonify({'success': False, 'error': 'Access denied'})
        
        return jsonify({
            'success': True,
            'document': {
                'id': document.id,
                'status': document.status.value,
                'progress_stage': document.progress_stage,
                'progress_percentage': document.progress_percentage,
                'progress_message': document.progress_message,
                'current_page': document.current_page,
                'total_pages': document.total_pages,
                'updated_at': document.updated_at.isoformat() if document.updated_at else None
            }
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/document/<int:document_id>/cancel', methods=['POST'])
@login_required
def cancel_document_processing(document_id):
    """Cancel document processing"""
    try:
        document = Document.query.get_or_404(document_id)
        
        # Check permissions
        if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
            return jsonify({'success': False, 'error': 'Access denied'})
        
        # Reset document to uploaded state
        document.status = DocumentStatus.UPLOADED
        document.progress_stage = 'uploaded'
        document.progress_percentage = 0
        document.progress_message = 'Processing cancelled by user'
        db.session.commit()
        
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload_document():
    """Document upload interface"""
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file selected', 'error')
            return redirect(request.url)
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected', 'error')
            return redirect(request.url)
        
        if file and allowed_file(file.filename):
            try:
                # Secure filename and save
                filename = secure_filename(file.filename)
                timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S_')
                unique_filename = timestamp + filename
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
                file.save(file_path)
                
                # Create document record
                document = Document(
                    filename=unique_filename,
                    original_filename=filename,
                    file_path=file_path,
                    file_size=os.path.getsize(file_path),
                    mime_type=file.content_type or 'application/octet-stream',
                    uploaded_by=current_user.id
                )
                
                db.session.add(document)
                db.session.commit()
                
                # Log the upload
                AuditService.log_action(current_user.id, 'document_uploaded', 
                                      'document', document.id, 
                                      new_values={'filename': filename})
                
                # Return JSON response for AJAX uploads and trigger processing
                if request.content_type and 'multipart/form-data' in request.content_type:
                    # Trigger processing immediately for AJAX uploads
                    return redirect(url_for('process_document', doc_id=document.id))
                else:
                    flash('Document uploaded successfully', 'success')
                    return redirect(url_for('process_document', doc_id=document.id))
                
            except Exception as e:
                app.logger.error(f"Upload error: {str(e)}")
                flash('Error uploading file', 'error')
                return redirect(request.url)
        else:
            flash('Invalid file type', 'error')
            return redirect(request.url)
    
    return render_template('upload.html')

@app.route('/process/<int:doc_id>')
@login_required
def process_document(doc_id):
    """Initiate document processing and redirect to status page"""
    document = Document.query.get_or_404(doc_id)
    
    # Check permissions
    if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    # Update status and redirect to processing page
    document.status = DocumentStatus.PROCESSING
    document.progress_stage = 'converting'
    document.progress_percentage = 5
    document.progress_message = 'Initializing document processing...'
    db.session.commit()
    
    # Start background processing
    import threading
    thread = threading.Thread(target=background_process_document, args=(doc_id,))
    thread.daemon = True
    thread.start()
    
    # Redirect to advanced status page
    return redirect(url_for('processing_status', document_id=doc_id))

def background_process_document(doc_id):
    """Background document processing with mobile-speed optimization"""
    try:
        with app.app_context():
            document = Document.query.get(doc_id)
            if not document:
                return
            
            # 🚀 MOBILE-SPEED PROCESSING MODE
            app.logger.info(f"🚀 Starting MOBILE-SPEED processing for document {doc_id}")
            
            # Check if we should use ultra-fast processing
            use_ultra_fast = True  # Always use ultra-fast for maximum speed
            
            if use_ultra_fast:
                # Import the ultra-fast service
                from services.ultra_fast_ocr_service import UltraFastOCRService
                ultra_service = UltraFastOCRService()
                
                # Process with maximum parallel aggression
                ocr_result = ultra_service.process_document_ultra_fast(document)
                
            elif False:  # Disable mobile speed temporarily
                # Import the new mobile-speed service
                from services.mobile_speed_ocr_service import MobileSpeedOCRService
                mobile_service = MobileSpeedOCRService()
                
                # Process with mobile speed (30 seconds for 150 pages!)
                ocr_result = mobile_service.process_document_mobile_speed(document)
                
                # Update progress
                document.ocr_confidence = ocr_result.get('confidence', 0.0)
                document.status = DocumentStatus.OCR_COMPLETE
                
                # Quick AI analysis
                app.logger.info(f"🧠 Quick AI analysis for document {doc_id}")
                ai_service = AIService()
                ai_result = ai_service.analyze_document(document, ocr_result)
                document.ai_confidence = ai_result.get('confidence', 0.0)
                document.status = DocumentStatus.AI_ANALYZED
                
            else:
                # Fallback to traditional processing
                ocr_service = OCRService()
                ai_service = AIService()
                
                app.logger.info(f"Starting traditional OCR for document {doc_id}")
                document.progress_stage = 'ocr_processing'
                document.progress_percentage = 10
                document.progress_message = 'Starting OCR analysis...'
                db.session.commit()
                
                ocr_result = ocr_service.process_document(document)
                document.ocr_confidence = ocr_result.get('confidence', 0.0)
                document.status = DocumentStatus.OCR_COMPLETE
                document.progress_stage = 'ai_analysis'
                document.progress_percentage = 80
                document.progress_message = 'OCR complete, starting AI analysis...'
                db.session.commit()
                
                # AI Analysis
                app.logger.info(f"Starting AI analysis for document {doc_id}")
                ai_result = ai_service.analyze_document(document, ocr_result)
                document.ai_confidence = ai_result.get('confidence', 0.0)
                document.status = DocumentStatus.AI_ANALYZED
            
            # Generate Document DNA (common for both approaches)
            app.logger.info(f"Generating DNA for document {doc_id}")
            dna_service = DocumentDNAService()
            dna_service.generate_dna(document, ocr_result, ai_result)
            
            # Complete processing
            document.status = DocumentStatus.VALIDATED
            document.progress_percentage = 100
            document.progress_message = '⚡ Mobile-speed processing complete!'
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
    """View document details and analysis"""
    document = Document.query.get_or_404(doc_id)
    
    # Check permissions
    if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    return render_template('document_view.html', document=document)

@app.route('/validation')
@login_required
@require_permission(UserRole.ANALYST)
def validation_dashboard():
    """Validation task dashboard"""
    # Get pending validation tasks
    pending_tasks = ValidationTask.query.filter_by(status='pending')\
                                       .order_by(ValidationTask.priority.desc(),
                                               ValidationTask.created_at.asc())\
                                       .all()
    
    # Get user's assigned tasks
    my_tasks = ValidationTask.query.filter_by(assigned_to=current_user.id)\
                                  .filter(ValidationTask.status.in_(['pending', 'in_progress']))\
                                  .order_by(ValidationTask.priority.desc())\
                                  .all()
    
    return render_template('validation.html', 
                         pending_tasks=pending_tasks,
                         my_tasks=my_tasks)

@app.route('/validation/<int:task_id>', methods=['GET', 'POST'])
@login_required
@require_permission(UserRole.ANALYST)
def validation_task(task_id):
    """Handle individual validation task"""
    task = ValidationTask.query.get_or_404(task_id)
    
    if request.method == 'POST':
        # Update validation task
        task.status = request.form.get('status', 'completed')
        task.result = request.form.get('result', '')
        task.feedback = request.form.get('feedback', '')
        task.completed_at = datetime.utcnow()
        
        # Update document status if task is completed
        if task.status == 'completed':
            document = task.document
            document.status = DocumentStatus.VALIDATED
            document.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        # Log validation completion
        AuditService.log_action(current_user.id, 'validation_completed',
                              'validation_task', task.id,
                              new_values={'status': task.status,
                                        'result': task.result})
        
        flash('Validation task completed', 'success')
        return redirect(url_for('validation_dashboard'))
    
    return render_template('validation_task.html', task=task)

@app.route('/export', methods=['POST'])
@login_required
def export_documents():
    """Export documents in various formats"""
    try:
        data = request.get_json()
        document_ids = data.get('document_ids', [])
        export_format = data.get('format', 'json')
        export_type = data.get('type', 'full')
        
        # Create export job
        export_job = ExportJob(
            user_id=current_user.id,
            document_ids=json.dumps(document_ids),
            export_format=export_format,
            export_type=export_type
        )
        
        db.session.add(export_job)
        db.session.commit()
        
        # Process export
        export_service = ExportService()
        result = export_service.export_documents(export_job)
        
        # Log export
        AuditService.log_action(current_user.id, 'documents_exported',
                              'export_job', export_job.id,
                              new_values={'format': export_format,
                                        'document_count': len(document_ids)})
        
        return jsonify({'success': True, 'download_url': result['download_url']})
        
    except Exception as e:
        app.logger.error(f"Export error: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/audit')
@login_required
@require_permission(UserRole.MANAGER)
def audit_dashboard():
    """Audit trail dashboard"""
    # Get recent audit logs
    audit_logs = AuditLog.query.order_by(AuditLog.created_at.desc())\
                              .limit(100).all()
    
    return render_template('audit.html', audit_logs=audit_logs)

@app.route('/api/document/<int:doc_id>/status')
@login_required
def document_status(doc_id):
    """API endpoint for document status"""
    document = Document.query.get_or_404(doc_id)
    
    # Check permissions
    if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
        return jsonify({'error': 'Access denied'}), 403
    
    return jsonify({
        'id': document.id,
        'status': document.status.value,
        'ocr_confidence': document.ocr_confidence,
        'ai_confidence': document.ai_confidence,
        'updated_at': document.updated_at.isoformat() if document.updated_at else None
    })

@app.route('/api/document/<int:doc_id>/progress')
@login_required
def get_document_progress(doc_id):
    """Get real-time document processing progress"""
    document = Document.query.get_or_404(doc_id)
    
    # Check user permission
    if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
        return jsonify({'error': 'Access denied'}), 403
    
    return jsonify({
        'id': document.id,
        'status': document.status.value,
        'progress_stage': document.progress_stage or 'uploaded',
        'progress_percentage': document.progress_percentage or 0,
        'progress_message': document.progress_message or 'Waiting to start...',
        'current_page': document.current_page,
        'total_pages': document.total_pages,
        'filename': document.original_filename
    })

@app.route('/api/validation/pending-count')
@login_required
def get_pending_validation_count():
    """Get count of documents pending validation"""
    try:
        # Count documents that need validation (processed but not validated)
        count = Document.query.filter(
            Document.status.in_([DocumentStatus.OCR_COMPLETE, DocumentStatus.AI_ANALYZED, DocumentStatus.VALIDATION_REQUIRED])
        ).count()
        
        return jsonify({'count': count})
    except Exception as e:
        app.logger.error(f"Error getting pending validation count: {str(e)}")
        return jsonify({'count': 0})

# Error handlers
@app.errorhandler(404)
def not_found_error(error):
    return render_template('errors/404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('errors/500.html'), 500

@app.errorhandler(413)
def too_large(error):
    flash('File too large. Maximum size is 100MB.', 'error')
    return redirect(url_for('upload_document'))
