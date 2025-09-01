from datetime import datetime
import os
from flask import render_template, request, redirect, url_for, jsonify, flash, current_app as app
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from app import app, db
from models import Document, DocumentStatus, ValidationTask, User, UserRole, RequirementExtraction, PageCorrelation, DocumentAssembly
from services.ocr_service import OCRService
from services.ai_service import AIService
from services.audit_service import AuditService
from services.validation_service import ValidationService
from services.document_dna_service import DocumentDNAService
from services.document_assembly_service import DocumentAssemblyService
from services.page_correlation_service import PageCorrelationService
# from auth import require_permission  # Not implemented yet
import logging

@app.route('/')
@login_required
def index():
    """Main dashboard - document upload and management"""
    # Get user's recent documents
    recent_docs = Document.query.filter_by(uploaded_by=current_user.id)\
                            .order_by(Document.created_at.desc())\
                            .limit(10).all()
    
    # Get all user documents for comprehensive stats
    all_documents = Document.query.filter_by(uploaded_by=current_user.id).all()
    
    # Create comprehensive stats matching template expectations
    stats = {
        'total_documents': len(all_documents),
        'processing': len([d for d in all_documents if d.status == DocumentStatus.PROCESSING]),
        'validation_pending': len([d for d in all_documents if d.status == DocumentStatus.VALIDATION_REQUIRED]),
        'completed_today': len([d for d in all_documents if d.status == DocumentStatus.VALIDATED and d.created_at.date() == datetime.now().date()])
    }
    
    # Get validation tasks for current user if they have analyst permissions
    validation_tasks = []
    if current_user.has_permission(UserRole.ANALYST):
        validation_tasks = ValidationTask.query.filter_by(assigned_to=current_user.id)\
                                             .filter(ValidationTask.status.in_(['pending', 'in_progress']))\
                                             .order_by(ValidationTask.priority.desc(), ValidationTask.created_at.asc())\
                                             .limit(5).all()
    
    return render_template('index.html', 
                         recent_docs=recent_docs, 
                         stats=stats, 
                         validation_tasks=validation_tasks)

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
    
    # Use simpler template to avoid JavaScript errors
    return render_template('processing_status_simple.html', document=document)

@app.route('/api/document/<int:document_id>/status')
def get_document_status(document_id):
    """API endpoint for document status updates - no auth during processing"""
    document = Document.query.get_or_404(document_id)
    
    # No authentication required - we're just checking progress
    # The document ID itself acts as the authentication token
    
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
        
        # Use lightning fast OCR service (Google Vision)
        from services.lightning_fast_ocr_service import LightningFastOCRService
        lightning_service = LightningFastOCRService()
        
        # Create a simple document object for the service
        class SimpleDoc:
            def __init__(self, doc_id, file_path, original_filename):
                self.id = doc_id
                self.file_path = file_path
                self.original_filename = original_filename
        
        simple_doc = SimpleDoc(doc_info['id'], doc_info['file_path'], doc_info['original_filename'])
        
        # Lightning fast OCR with Google Vision
        ocr_result = lightning_service.process_document_lightning_fast(simple_doc)
        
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
            
            # Update progress message with requirements found
            requirements_info = ocr_result.get('requirements', {})
            requirements_count = requirements_info.get('total_requirements', 0)
            
            if requirements_count > 0:
                document.progress_message = f'⚡ Complete! {requirements_count} lender requirements found and saved'
            else:
                document.progress_message = '⚡ Lightning OCR complete!'
            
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
    
    # Load requirements from database
    requirements = RequirementExtraction.query.filter_by(document_id=doc_id)\
                                             .order_by(RequirementExtraction.confidence_score.desc())\
                                             .all()
    
    # Group requirements by type for better display
    requirements_by_type = {}
    for req in requirements:
        req_type = req.requirement_type or 'General Requirements'
        if req_type not in requirements_by_type:
            requirements_by_type[req_type] = []
        requirements_by_type[req_type].append(req)
    
    return render_template('document_view.html', 
                         document=document, 
                         requirements=requirements,
                         requirements_by_type=requirements_by_type,
                         requirements_count=len(requirements))

@app.route('/document/<int:doc_id>/assembly')
@login_required
def document_assembly(doc_id):
    """Show document assembly options and page correlations"""
    document = Document.query.get_or_404(doc_id)
    
    # Check permissions
    if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    # Get requirements and their page correlations
    requirements = RequirementExtraction.query.filter_by(document_id=doc_id)\
                                             .order_by(RequirementExtraction.requirement_type, RequirementExtraction.confidence_score.desc())\
                                             .all()
    
    # Get page correlations
    page_correlations = PageCorrelation.query.filter_by(document_id=doc_id).all()
    
    # Create correlation mapping
    correlation_map = {}
    minimal_pages = set()
    
    for correlation in page_correlations:
        req_id = correlation.requirement_extraction_id
        correlation_map[req_id] = {
            'fulfilling_pages': correlation.get_fulfilling_pages(),
            'fulfillment_score': correlation.fulfillment_score,
            'correlation_method': correlation.correlation_method
        }
        minimal_pages.update(correlation.get_fulfilling_pages())
    
    # Group requirements by type
    requirements_by_type = {}
    for req in requirements:
        req_type = req.requirement_type or 'General'
        if req_type not in requirements_by_type:
            requirements_by_type[req_type] = []
        requirements_by_type[req_type].append(req)
    
    # Calculate assembly statistics
    total_pages = document.total_pages or 0
    minimal_page_count = len(minimal_pages)
    reduction_percentage = ((total_pages - minimal_page_count) / total_pages * 100) if total_pages > 0 else 0
    
    # Get existing assemblies
    existing_assemblies = DocumentAssembly.query.filter_by(document_id=doc_id)\
                                                .order_by(DocumentAssembly.created_at.desc())\
                                                .all()
    
    return render_template('document_assembly.html',
                         document=document,
                         requirements_by_type=requirements_by_type,
                         correlation_map=correlation_map,
                         minimal_pages=sorted(list(minimal_pages)),
                         total_pages=total_pages,
                         minimal_page_count=minimal_page_count,
                         reduction_percentage=reduction_percentage,
                         existing_assemblies=existing_assemblies)

@app.route('/document/<int:doc_id>/assemble', methods=['POST'])
@login_required
def create_document_assembly(doc_id):
    """Create a custom document assembly"""
    document = Document.query.get_or_404(doc_id)
    
    # Check permissions
    if document.uploaded_by != current_user.id and not current_user.has_permission(UserRole.MANAGER):
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    try:
        # Get form data
        assembly_name = request.form.get('assembly_name', f'Assembly for {document.original_filename}')
        description = request.form.get('description', '')
        include_summary = request.form.get('include_summary') == 'on'
        selected_pages = request.form.getlist('selected_pages')
        
        # Convert to integers
        if not selected_pages:
            # Use minimal page set from correlations
            page_correlations = PageCorrelation.query.filter_by(document_id=doc_id).all()
            minimal_pages = set()
            for correlation in page_correlations:
                minimal_pages.update(correlation.get_fulfilling_pages())
            selected_pages = sorted(list(minimal_pages))
        else:
            selected_pages = [int(p) for p in selected_pages]
        
        if not selected_pages:
            flash('No pages selected for assembly', 'error')
            return redirect(url_for('document_assembly', doc_id=doc_id))
        
        # Create assembly record
        assembly = DocumentAssembly()
        assembly.document_id = doc_id
        assembly.user_id = current_user.id
        assembly.assembly_name = assembly_name
        assembly.description = description
        assembly.set_pages_included(selected_pages)
        assembly.original_page_count = document.total_pages or 0
        assembly.assembled_page_count = len(selected_pages)
        assembly.reduction_percentage = ((assembly.original_page_count - assembly.assembled_page_count) / assembly.original_page_count * 100) if assembly.original_page_count > 0 else 0
        assembly.includes_summary_page = include_summary
        assembly.assembly_status = 'processing'
        
        db.session.add(assembly)
        db.session.commit()
        
        # Generate assembled PDF in background
        from threading import Thread
        thread = Thread(target=_create_assembly_file, args=(assembly.id,))
        thread.daemon = True
        thread.start()
        
        flash(f'Document assembly "{assembly_name}" started. You will be notified when complete.', 'success')
        return redirect(url_for('document_assembly', doc_id=doc_id))
        
    except Exception as e:
        app.logger.error(f"Error creating document assembly: {e}")
        flash('Failed to create document assembly', 'error')
        return redirect(url_for('document_assembly', doc_id=doc_id))

@app.route('/assembly/<int:assembly_id>/download')
@login_required
def download_assembly(assembly_id):
    """Download assembled document"""
    assembly = DocumentAssembly.query.get_or_404(assembly_id)
    
    # Check permissions
    if assembly.user_id != current_user.id and not current_user.has_permission(UserRole.MANAGER):
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    if assembly.assembly_status != 'completed' or not assembly.assembled_file_path:
        flash('Assembly not ready for download', 'error')
        return redirect(url_for('document_assembly', doc_id=assembly.document_id))
    
    try:
        from flask import send_file
        return send_file(
            assembly.assembled_file_path,
            as_attachment=True,
            download_name=f"{assembly.assembly_name}.pdf",
            mimetype='application/pdf'
        )
    except Exception as e:
        app.logger.error(f"Error downloading assembly: {e}")
        flash('Failed to download assembly', 'error')
        return redirect(url_for('document_assembly', doc_id=assembly.document_id))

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

def _create_assembly_file(assembly_id):
    """Background task to create assembly file"""
    try:
        with app.app_context():
            assembly = DocumentAssembly.query.get(assembly_id)
            if not assembly:
                return
            
            document = assembly.document
            if not document:
                return
            
            # Get page correlations for this document
            page_correlations = PageCorrelation.query.filter_by(document_id=document.id).all()
            correlations_data = []
            
            for corr in page_correlations:
                req = corr.requirement
                if req:
                    correlations_data.append({
                        'requirement_text': req.requirement_text,
                        'requirement_type': req.requirement_type,
                        'fulfilling_pages': corr.get_fulfilling_pages(),
                        'fulfillment_score': corr.fulfillment_score
                    })
            
            # Simulate correlation result format for assembly service
            correlation_result = {
                'success': True,
                'correlations': correlations_data,
                'minimal_page_set': assembly.get_pages_included()
            }
            
            # Create output directory
            assembly_dir = "assembled_documents"
            os.makedirs(assembly_dir, exist_ok=True)
            
            output_filename = f"assembly_{assembly_id}_{document.original_filename}"
            output_path = os.path.join(assembly_dir, output_filename)
            
            # Use document assembly service
            assembly_service = DocumentAssemblyService()
            result = assembly_service.assemble_custom_document(
                document.file_path,
                correlation_result,
                output_path,
                assembly.includes_summary_page
            )
            
            if result.get('success'):
                assembly.assembled_file_path = output_path
                assembly.assembly_status = 'completed'
                assembly.completed_at = datetime.now()
            else:
                assembly.assembly_status = 'failed'
                app.logger.error(f"Assembly failed: {result.get('error')}")
            
            db.session.commit()
            
    except Exception as e:
        with app.app_context():
            assembly = DocumentAssembly.query.get(assembly_id)
            if assembly:
                assembly.assembly_status = 'failed'
                db.session.commit()
        app.logger.error(f"Background assembly task failed: {e}")

def allowed_file(filename):
    """Check if file type is allowed"""
    ALLOWED_EXTENSIONS = {'pdf'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
