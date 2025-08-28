import os
import json
import csv
import hashlib
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime
from io import StringIO, BytesIO
import zipfile

from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors

from models import Document, ExportJob, RequirementExtraction, DocumentDNA, db
from services.audit_service import AuditService

class ExportService:
    """Document export service supporting multiple formats"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.export_dir = os.path.join(os.getcwd(), 'exports')
        os.makedirs(self.export_dir, exist_ok=True)
    
    def export_documents(self, export_job: ExportJob) -> Dict[str, Any]:
        """Export documents based on job configuration"""
        try:
            document_ids = json.loads(export_job.document_ids)
            documents = Document.query.filter(Document.id.in_(document_ids)).all()
            
            if not documents:
                raise ValueError("No valid documents found for export")
            
            export_job.status = 'processing'
            db.session.commit()
            
            # Generate export based on format and type
            if export_job.export_format == 'pdf':
                result = self._export_to_pdf(documents, export_job)
            elif export_job.export_format == 'csv':
                result = self._export_to_csv(documents, export_job)
            elif export_job.export_format == 'json':
                result = self._export_to_json(documents, export_job)
            else:
                raise ValueError(f"Unsupported export format: {export_job.export_format}")
            
            # Update export job
            export_job.status = 'completed'
            export_job.file_path = result['file_path']
            export_job.audit_signature = self._generate_audit_signature(result['file_path'])
            export_job.completed_at = datetime.utcnow()
            
            db.session.commit()
            
            # Log export completion
            AuditService.log_export_event(
                document_ids, 
                export_job.export_format, 
                export_job.export_type
            )
            
            return {
                'success': True,
                'file_path': result['file_path'],
                'download_url': f"/download/export/{export_job.id}",
                'file_size': os.path.getsize(result['file_path']),
                'audit_signature': export_job.audit_signature
            }
            
        except Exception as e:
            self.logger.error(f"Export failed for job {export_job.id}: {str(e)}")
            export_job.status = 'failed'
            db.session.commit()
            raise
    
    def _export_to_pdf(self, documents: List[Document], export_job: ExportJob) -> Dict[str, Any]:
        """Export documents to PDF format"""
        timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
        filename = f"doktech_export_{export_job.export_type}_{timestamp}.pdf"
        file_path = os.path.join(self.export_dir, filename)
        
        doc = SimpleDocTemplate(file_path, pagesize=A4, rightMargin=72, leftMargin=72,
                               topMargin=72, bottomMargin=18)
        
        # Get styles
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            alignment=1  # Center alignment
        )
        
        story = []
        
        # Title page
        story.append(Paragraph("DOKTECH 2.0 Document Export", title_style))
        story.append(Spacer(1, 12))
        story.append(Paragraph(f"Export Type: {export_job.export_type.title()}", styles['Normal']))
        story.append(Paragraph(f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}", styles['Normal']))
        story.append(Paragraph(f"Document Count: {len(documents)}", styles['Normal']))
        story.append(Paragraph(f"Export ID: {export_job.id}", styles['Normal']))
        story.append(PageBreak())
        
        for i, document in enumerate(documents, 1):
            story.append(Paragraph(f"Document {i}: {document.original_filename}", styles['Heading2']))
            story.append(Spacer(1, 12))
            
            # Document metadata table
            doc_data = [
                ['Property', 'Value'],
                ['File Name', document.original_filename],
                ['Upload Date', document.created_at.strftime('%Y-%m-%d %H:%M:%S')],
                ['File Size', f"{document.file_size:,} bytes"],
                ['Status', document.status.value],
                ['OCR Confidence', f"{document.ocr_confidence:.2%}" if document.ocr_confidence else "N/A"],
                ['AI Confidence', f"{document.ai_confidence:.2%}" if document.ai_confidence else "N/A"]
            ]
            
            doc_table = Table(doc_data, colWidths=[2*inch, 4*inch])
            doc_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            
            story.append(doc_table)
            story.append(Spacer(1, 12))
            
            if export_job.export_type in ['full', 'extractions']:
                # Requirements and extractions
                requirements = RequirementExtraction.query.filter_by(document_id=document.id).all()
                if requirements:
                    story.append(Paragraph("Extracted Requirements", styles['Heading3']))
                    story.append(Spacer(1, 6))
                    
                    for req in requirements[:10]:  # Limit for PDF readability
                        story.append(Paragraph(f"<b>Type:</b> {req.requirement_type}", styles['Normal']))
                        story.append(Paragraph(f"<b>Text:</b> {req.requirement_text[:500]}{'...' if len(req.requirement_text) > 500 else ''}", styles['Normal']))
                        story.append(Paragraph(f"<b>Confidence:</b> {req.confidence_score:.2%}", styles['Normal']))
                        story.append(Spacer(1, 6))
            
            if export_job.export_type in ['full', 'dna'] and document.dna:
                # Document DNA
                story.append(Paragraph("Document DNA", styles['Heading3']))
                story.append(Spacer(1, 6))
                
                dna_data = [
                    ['Property', 'Value'],
                    ['Document Type', document.dna.document_type or 'Unknown'],
                    ['Page Count', str(document.dna.page_count or 0)],
                    ['Word Count', str(document.dna.word_count or 0)],
                    ['Language', document.dna.language or 'Unknown'],
                    ['Quality Score', f"{document.dna.quality_score:.2%}" if document.dna.quality_score else "N/A"],
                    ['Completeness Score', f"{document.dna.completeness_score:.2%}" if document.dna.completeness_score else "N/A"]
                ]
                
                dna_table = Table(dna_data, colWidths=[2*inch, 4*inch])
                dna_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.black),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black)
                ]))
                
                story.append(dna_table)
            
            if i < len(documents):
                story.append(PageBreak())
        
        # Build PDF
        doc.build(story)
        
        return {'file_path': file_path}
    
    def _export_to_csv(self, documents: List[Document], export_job: ExportJob) -> Dict[str, Any]:
        """Export documents to CSV format"""
        timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
        
        if export_job.export_type == 'extractions':
            return self._export_extractions_csv(documents, timestamp)
        elif export_job.export_type == 'dna':
            return self._export_dna_csv(documents, timestamp)
        else:  # full
            return self._export_full_csv(documents, timestamp)
    
    def _export_extractions_csv(self, documents: List[Document], timestamp: str) -> Dict[str, Any]:
        """Export requirement extractions to CSV"""
        filename = f"doktech_extractions_{timestamp}.csv"
        file_path = os.path.join(self.export_dir, filename)
        
        with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.writer(csvfile)
            
            # Write header
            writer.writerow([
                'Document ID', 'Document Name', 'Requirement Type', 'Requirement Text', 
                'Context', 'Confidence Score', 'Extraction Method', 'Page Number', 
                'Is Validated', 'Validated By', 'Validated At', 'Validation Notes'
            ])
            
            for document in documents:
                requirements = RequirementExtraction.query.filter_by(document_id=document.id).all()
                for req in requirements:
                    writer.writerow([
                        document.id,
                        document.original_filename,
                        req.requirement_type,
                        req.requirement_text,
                        req.context,
                        req.confidence_score,
                        req.extraction_method,
                        req.page_number,
                        req.is_validated,
                        req.validated_by,
                        req.validated_at.isoformat() if req.validated_at else '',
                        req.validation_notes
                    ])
        
        return {'file_path': file_path}
    
    def _export_dna_csv(self, documents: List[Document], timestamp: str) -> Dict[str, Any]:
        """Export document DNA to CSV"""
        filename = f"doktech_dna_{timestamp}.csv"
        file_path = os.path.join(self.export_dir, filename)
        
        with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.writer(csvfile)
            
            # Write header
            writer.writerow([
                'Document ID', 'Document Name', 'Document Type', 'Page Count', 
                'Word Count', 'Character Count', 'Language', 'Content Hash', 
                'Quality Score', 'Completeness Score', 'Anomaly Score', 
                'Classification Confidence', 'Key Fields'
            ])
            
            for document in documents:
                if document.dna:
                    dna = document.dna
                    writer.writerow([
                        document.id,
                        document.original_filename,
                        dna.document_type,
                        dna.page_count,
                        dna.word_count,
                        dna.character_count,
                        dna.language,
                        dna.content_hash,
                        dna.quality_score,
                        dna.completeness_score,
                        dna.anomaly_score,
                        dna.classification_confidence,
                        json.dumps(dna.get_key_fields())
                    ])
        
        return {'file_path': file_path}
    
    def _export_full_csv(self, documents: List[Document], timestamp: str) -> Dict[str, Any]:
        """Export full document information to CSV"""
        filename = f"doktech_full_{timestamp}.csv"
        file_path = os.path.join(self.export_dir, filename)
        
        with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.writer(csvfile)
            
            # Write header
            writer.writerow([
                'Document ID', 'Original Filename', 'File Size', 'Upload Date', 
                'Status', 'OCR Confidence', 'AI Confidence', 'Document Type', 
                'Quality Score', 'Completeness Score', 'Requirement Count', 
                'Validation Status'
            ])
            
            for document in documents:
                req_count = RequirementExtraction.query.filter_by(document_id=document.id).count()
                validation_status = 'Validated' if document.status.value == 'validated' else 'Pending'
                
                writer.writerow([
                    document.id,
                    document.original_filename,
                    document.file_size,
                    document.created_at.isoformat(),
                    document.status.value,
                    document.ocr_confidence,
                    document.ai_confidence,
                    document.dna.document_type if document.dna else 'Unknown',
                    document.dna.quality_score if document.dna else None,
                    document.dna.completeness_score if document.dna else None,
                    req_count,
                    validation_status
                ])
        
        return {'file_path': file_path}
    
    def _export_to_json(self, documents: List[Document], export_job: ExportJob) -> Dict[str, Any]:
        """Export documents to JSON format"""
        timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
        filename = f"doktech_export_{export_job.export_type}_{timestamp}.json"
        file_path = os.path.join(self.export_dir, filename)
        
        export_data = {
            'export_metadata': {
                'export_id': export_job.id,
                'export_type': export_job.export_type,
                'export_format': export_job.export_format,
                'generated_at': datetime.utcnow().isoformat(),
                'document_count': len(documents),
                'doktech_version': '2.0'
            },
            'documents': []
        }
        
        for document in documents:
            doc_data = {
                'id': document.id,
                'original_filename': document.original_filename,
                'file_size': document.file_size,
                'mime_type': document.mime_type,
                'status': document.status.value,
                'uploaded_at': document.created_at.isoformat(),
                'updated_at': document.updated_at.isoformat() if document.updated_at else None,
                'ocr_confidence': document.ocr_confidence,
                'ai_confidence': document.ai_confidence,
                'processing_time': document.processing_time
            }
            
            # Add DNA if requested
            if export_job.export_type in ['full', 'dna'] and document.dna:
                doc_data['dna'] = {
                    'document_type': document.dna.document_type,
                    'page_count': document.dna.page_count,
                    'word_count': document.dna.word_count,
                    'character_count': document.dna.character_count,
                    'language': document.dna.language,
                    'content_hash': document.dna.content_hash,
                    'structure_hash': document.dna.structure_hash,
                    'quality_score': document.dna.quality_score,
                    'completeness_score': document.dna.completeness_score,
                    'anomaly_score': document.dna.anomaly_score,
                    'classification_confidence': document.dna.classification_confidence,
                    'key_fields': document.dna.get_key_fields(),
                    'created_at': document.dna.created_at.isoformat() if document.dna.created_at else None
                }
            
            # Add extractions if requested
            if export_job.export_type in ['full', 'extractions']:
                requirements = RequirementExtraction.query.filter_by(document_id=document.id).all()
                doc_data['requirements'] = []
                
                for req in requirements:
                    req_data = {
                        'id': req.id,
                        'requirement_type': req.requirement_type,
                        'requirement_text': req.requirement_text,
                        'context': req.context,
                        'confidence_score': req.confidence_score,
                        'extraction_method': req.extraction_method,
                        'page_number': req.page_number,
                        'is_validated': req.is_validated,
                        'validated_by': req.validated_by,
                        'validated_at': req.validated_at.isoformat() if req.validated_at else None,
                        'validation_notes': req.validation_notes,
                        'created_at': req.created_at.isoformat() if req.created_at else None
                    }
                    doc_data['requirements'].append(req_data)
            
            export_data['documents'].append(doc_data)
        
        # Write JSON file
        with open(file_path, 'w', encoding='utf-8') as jsonfile:
            json.dump(export_data, jsonfile, indent=2, ensure_ascii=False)
        
        return {'file_path': file_path}
    
    def _generate_audit_signature(self, file_path: str) -> str:
        """Generate audit signature for exported file"""
        try:
            with open(file_path, 'rb') as f:
                file_hash = hashlib.sha256(f.read()).hexdigest()
            
            # Create signature with timestamp and file hash
            signature_data = {
                'file_hash': file_hash,
                'generated_at': datetime.utcnow().isoformat(),
                'system': 'DOKTECH-2.0'
            }
            
            signature_string = json.dumps(signature_data, sort_keys=True)
            signature_hash = hashlib.md5(signature_string.encode()).hexdigest()
            
            return signature_hash
            
        except Exception as e:
            self.logger.error(f"Failed to generate audit signature: {str(e)}")
            return hashlib.md5(datetime.utcnow().isoformat().encode()).hexdigest()
    
    def create_bulk_export(self, document_ids: List[int], formats: List[str], export_types: List[str], user_id: int) -> Dict[str, Any]:
        """Create bulk export with multiple formats"""
        try:
            timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
            bulk_dir = os.path.join(self.export_dir, f"bulk_export_{timestamp}")
            os.makedirs(bulk_dir, exist_ok=True)
            
            export_jobs = []
            
            for fmt in formats:
                for export_type in export_types:
                    job = ExportJob(
                        user_id=user_id,
                        document_ids=json.dumps(document_ids),
                        export_format=fmt,
                        export_type=export_type
                    )
                    db.session.add(job)
                    db.session.flush()  # Get job ID
                    
                    result = self.export_documents(job)
                    if result['success']:
                        # Move file to bulk directory
                        original_path = result['file_path']
                        bulk_filename = f"{export_type}_{fmt}_{os.path.basename(original_path)}"
                        bulk_path = os.path.join(bulk_dir, bulk_filename)
                        
                        os.rename(original_path, bulk_path)
                        job.file_path = bulk_path
                        
                        export_jobs.append(job)
            
            db.session.commit()
            
            # Create ZIP file
            zip_filename = f"doktech_bulk_export_{timestamp}.zip"
            zip_path = os.path.join(self.export_dir, zip_filename)
            
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for root, dirs, files in os.walk(bulk_dir):
                    for file in files:
                        file_path = os.path.join(root, file)
                        arcname = os.path.relpath(file_path, bulk_dir)
                        zipf.write(file_path, arcname)
            
            # Clean up individual files
            import shutil
            shutil.rmtree(bulk_dir)
            
            return {
                'success': True,
                'zip_path': zip_path,
                'job_count': len(export_jobs),
                'file_size': os.path.getsize(zip_path)
            }
            
        except Exception as e:
            self.logger.error(f"Bulk export failed: {str(e)}")
            db.session.rollback()
            raise
    
    def get_export_status(self, export_job_id: int) -> Dict[str, Any]:
        """Get status of an export job"""
        job = ExportJob.query.get(export_job_id)
        if not job:
            return {'error': 'Export job not found'}
        
        return {
            'id': job.id,
            'status': job.status,
            'export_format': job.export_format,
            'export_type': job.export_type,
            'created_at': job.created_at.isoformat(),
            'completed_at': job.completed_at.isoformat() if job.completed_at else None,
            'file_path': job.file_path,
            'audit_signature': job.audit_signature
        }
    
    def cleanup_old_exports(self, days: int = 30) -> int:
        """Clean up old export files"""
        try:
            from datetime import datetime, timedelta
            
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            
            # Find old export jobs
            old_jobs = ExportJob.query.filter(
                ExportJob.created_at < cutoff_date,
                ExportJob.status == 'completed'
            ).all()
            
            cleaned_count = 0
            
            for job in old_jobs:
                if job.file_path and os.path.exists(job.file_path):
                    try:
                        os.remove(job.file_path)
                        cleaned_count += 1
                    except OSError:
                        pass
            
            self.logger.info(f"Cleaned up {cleaned_count} old export files")
            return cleaned_count
            
        except Exception as e:
            self.logger.error(f"Export cleanup failed: {str(e)}")
            return 0
