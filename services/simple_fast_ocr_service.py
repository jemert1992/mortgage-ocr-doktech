"""
SIMPLE FAST OCR SERVICE
Just extract text - no AI, no analysis, no complexity
"""

import os
import time
import logging
from typing import List, Dict, Any
from PIL import Image
import pytesseract
from concurrent.futures import ThreadPoolExecutor, as_completed
from services.pdf_service import PDFService
from app import app, db
from models import Document

class SimpleFastOCRService:
    """Simple, fast OCR - just extract text, nothing else"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.pdf_service = PDFService()
        
    def process_document_simple_fast(self, document) -> Dict[str, Any]:
        """Simple fast OCR - just get the text out quickly"""
        
        self.logger.info(f"🔥 SIMPLE FAST OCR: {document.original_filename}")
        start_time = time.time()
        
        temp_dir = f"/tmp/simple_pdf_{document.id}"
        os.makedirs(temp_dir, exist_ok=True)
        
        try:
            # Fast PDF conversion
            with app.app_context():
                # Re-fetch document in this context
                doc = Document.query.get(document.id)
                if doc:
                    doc.progress_stage = 'converting'
                    doc.progress_percentage = 10
                    doc.progress_message = '🔥 Fast PDF conversion...'
                    db.session.commit()
                    self.logger.info(f"Progress updated: {doc.progress_percentage}% - {doc.progress_message}")
            
            # Convert at low DPI for speed
            image_paths = self.pdf_service.convert_pdf_to_images(document.file_path, temp_dir, dpi=100)
            total_pages = len(image_paths)
            
            self.logger.info(f"🔥 SIMPLE OCR: {total_pages} pages - text extraction only!")
            
            with app.app_context():
                # Re-fetch document in this context
                doc = Document.query.get(document.id)
                if doc:
                    doc.total_pages = total_pages
                    doc.progress_percentage = 20
                    doc.progress_message = f'🔥 Simple OCR: extracting text from {total_pages} pages...'
                    db.session.commit()
                    self.logger.info(f"Progress updated: {doc.progress_percentage}% - {doc.progress_message}")
            
            # Try Document AI for enhanced analysis first
            document_ai_result = None
            try:
                from services.document_ai_service import DocumentAIService
                doc_ai_service = DocumentAIService()
                
                with app.app_context():
                    # Re-fetch document in this context
                    doc = Document.query.get(document.id)
                    if doc:
                        doc.progress_message = f'🤖 Analyzing document structure with Document AI...'
                        doc.progress_percentage = 25
                        db.session.commit()
                        self.logger.info(f"Progress updated: {doc.progress_percentage}% - Document AI")
                
                document_ai_result = doc_ai_service.process_document(document.file_path)
                self.logger.info(f"✨ Document AI analysis complete: {document_ai_result.get('engine', 'unknown')}")
                
            except Exception as e:
                self.logger.warning(f"Document AI analysis failed, continuing with simple OCR: {str(e)}")
            
            # Simple parallel OCR - just get text
            results = self._simple_parallel_ocr(image_paths, document, total_pages)
            
            processing_time = time.time() - start_time
            self.logger.info(f"🔥 SIMPLE OCR complete in {processing_time:.1f} seconds!")
            
            # Combine results - prefer Document AI text if available and good quality
            if document_ai_result and document_ai_result.get('text') and len(document_ai_result['text']) > 100:
                self.logger.info("✨ Using Document AI text as primary extraction")
                combined_text = document_ai_result['text']
                confidence = document_ai_result.get('confidence', 0.8)
                engine = 'document_ai_enhanced'
                
                # Add structured data if available
                structured_info = ""
                if document_ai_result.get('form_fields'):
                    structured_info += "\n\n=== FORM FIELDS ===\n"
                    for field in document_ai_result['form_fields']:
                        if field['name'] and field['value']:
                            structured_info += f"{field['name']}: {field['value']}\n"
                
                if document_ai_result.get('entities'):
                    structured_info += "\n\n=== ENTITIES ===\n"
                    for entity in document_ai_result['entities']:
                        if entity['text']:
                            structured_info += f"{entity['type']}: {entity['text']}\n"
                
                combined_text += structured_info
                
            else:
                # Fallback to simple OCR text
                all_text = []
                successful_pages = 0
                
                for i, result in enumerate(results):
                    if result and result.get('text', '').strip():
                        all_text.append(f"=== PAGE {i+1} ===\n{result['text']}")
                        successful_pages += 1
                
                combined_text = "\n\n--- PAGE BREAK ---\n\n".join(all_text)
                confidence = 0.8
                engine = 'simple_fast_ocr'
            
            # Update completion
            with app.app_context():
                # Re-fetch document in this context
                doc = Document.query.get(document.id)
                if doc:
                    doc.progress_percentage = 100
                    doc.progress_message = f'🔥 Simple OCR complete! ({processing_time:.1f}s)'
                    doc.extracted_text = combined_text[:50000]  # Store first 50k chars
                    db.session.commit()
                    self.logger.info(f"OCR COMPLETE: Document {document.id} - {processing_time:.1f}s")
            
            result = {
                'text': combined_text,
                'confidence': confidence,
                'pages': results,
                'total_pages': total_pages,
                'successful_pages': len([r for r in results if r and r.get('text', '').strip()]),
                'engine': engine,
                'processing_time': processing_time
            }
            
            # Add Document AI insights if available
            if document_ai_result:
                result['document_ai_analysis'] = {
                    'document_type': document_ai_result.get('document_type', 'unknown'),
                    'form_fields_count': len(document_ai_result.get('form_fields', [])),
                    'entities_count': len(document_ai_result.get('entities', [])),
                    'tables_count': len(document_ai_result.get('tables', [])),
                    'is_structured_document': document_ai_result.get('structured_data', {}).get('has_structured_content', False)
                }
            
            return result
            
        finally:
            try:
                import shutil
                shutil.rmtree(temp_dir, ignore_errors=True)
            except:
                pass
    
    def _simple_parallel_ocr(self, image_paths: List[str], document, total_pages: int) -> List[Dict[str, Any]]:
        """Simple parallel OCR - just extract text quickly"""
        
        def extract_text_simple(args):
            image_path, page_num = args
            try:
                # Super simple OCR - fastest settings
                text = pytesseract.image_to_string(Image.open(image_path), config='--psm 1 --oem 3')
                return {
                    'text': text,
                    'page_number': page_num,
                    'confidence': 0.8 if text.strip() else 0.1
                }
            except Exception as e:
                return {
                    'text': '',
                    'page_number': page_num,
                    'confidence': 0.0,
                    'error': str(e)
                }
        
        # Process with moderate parallelism (not too aggressive)
        max_workers = min(6, len(image_paths))
        page_args = [(image_paths[i], i + 1) for i in range(len(image_paths))]
        
        results = [None] * len(image_paths)
        completed = 0
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_page = {executor.submit(extract_text_simple, args): args[1] for args in page_args}
            
            for future in as_completed(future_to_page):
                page_num = future_to_page[future]
                try:
                    result = future.result()
                    results[page_num - 1] = result
                    completed += 1
                    
                    # Update progress for every page as requested
                    progress_percent = 30 + (completed * 70 / total_pages)  # 30% to 100%
                    with app.app_context():
                        # CRITICAL: Re-fetch document in this context
                        doc = Document.query.get(document.id)
                        if doc:
                            doc.progress_stage = 'OCR'
                            doc.progress_percentage = int(progress_percent)
                            doc.progress_message = f"Processing page {completed} of {total_pages}"
                            doc.current_page = completed
                            doc.total_pages = total_pages
                            db.session.commit()
                            
                            # Log every 10 pages to confirm it's working
                            if completed % 10 == 0 or completed == total_pages:
                                self.logger.info(f"OCR Progress: {completed}/{total_pages} pages - {int(progress_percent)}%")
                            
                except Exception as e:
                    self.logger.warning(f"Page {page_num} failed: {e}")
                    results[page_num - 1] = {
                        'text': '',
                        'page_number': page_num,
                        'confidence': 0.0,
                        'error': str(e)
                    }
        
        return results