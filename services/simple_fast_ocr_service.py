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
from services.progress_service import ProgressService
from app import app, db
from models import Document

class SimpleFastOCRService:
    """Simple, fast OCR - just extract text, nothing else"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.pdf_service = PDFService()
        self.progress_service = ProgressService()
    
    def _update_progress(self, doc_id, percentage, stage, message, total_pages=None, current_page=None, extracted_text=None):
        """Helper method to update document progress reliably"""
        return self.progress_service.update_progress(
            doc_id, percentage, stage, message, 
            total_pages, current_page, extracted_text
        )
        
    def process_document_simple_fast(self, document) -> Dict[str, Any]:
        """Simple fast OCR - just get the text out quickly"""
        
        self.logger.info(f"🔥 SIMPLE FAST OCR: {document.original_filename}")
        start_time = time.time()
        
        temp_dir = f"/tmp/simple_pdf_{document.id}"
        os.makedirs(temp_dir, exist_ok=True)
        
        try:
            # Update progress - SIMPLIFIED APPROACH
            self._update_progress(document.id, 10, 'converting', '🔥 Converting PDF to images...')
            
            # Convert at low DPI for speed
            image_paths = self.pdf_service.convert_pdf_to_images(document.file_path, temp_dir, dpi=100)
            total_pages = len(image_paths)
            
            self.logger.info(f"🔥 SIMPLE OCR: {total_pages} pages - text extraction only!")
            
            # Update progress
            self._update_progress(document.id, 20, 'OCR', f'📖 Reading {total_pages} pages...', total_pages=total_pages)
            
            # Skip Document AI - user just wants simple OCR
            document_ai_result = None
            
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
            self._update_progress(document.id, 100, 'complete', f'✅ OCR Complete! Read {len([r for r in results if r and r.get("text", "").strip()])} pages in {processing_time:.1f}s', extracted_text=combined_text[:50000])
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
                    
                    # Update progress for every page
                    progress_percent = 30 + (completed * 70 / total_pages)  # 30% to 100%
                    
                    # Update every 5 pages to avoid too many DB updates
                    if completed % 5 == 0 or completed == total_pages:
                        self._update_progress(
                            document.id, 
                            int(progress_percent), 
                            'OCR', 
                            f"📖 Reading page {completed} of {total_pages}",
                            total_pages=total_pages,
                            current_page=completed
                        )
                            
                except Exception as e:
                    self.logger.warning(f"Page {page_num} failed: {e}")
                    results[page_num - 1] = {
                        'text': '',
                        'page_number': page_num,
                        'confidence': 0.0,
                        'error': str(e)
                    }
        
        return results