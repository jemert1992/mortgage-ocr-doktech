"""
ULTRA-FAST OCR SERVICE - TRUE MOBILE SPEED
Bypasses all bottlenecks for instant parallel processing
"""

import os
import time
import logging
import multiprocessing as mp
from typing import List, Dict, Any
from PIL import Image
import pytesseract
from concurrent.futures import ProcessPoolExecutor, as_completed
from services.pdf_service import PDFService
from app import app, db
from models import Document

class UltraFastOCRService:
    """Ultra-aggressive parallel OCR for true mobile speed"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.pdf_service = PDFService()
        
    def process_document_ultra_fast(self, document) -> Dict[str, Any]:
        """Process document with maximum parallel aggression"""
        
        self.logger.info(f"⚡ ULTRA-FAST PROCESSING: {document.original_filename}")
        start_time = time.time()
        
        temp_dir = f"/tmp/ultra_pdf_{document.id}"
        os.makedirs(temp_dir, exist_ok=True)
        
        try:
            # Fast PDF conversion
            with app.app_context():
                document.progress_stage = 'converting'
                document.progress_percentage = 5
                document.progress_message = '⚡ Ultra-fast conversion...'
                db.session.commit()
            
            # Convert at maximum speed
            image_paths = self.pdf_service.convert_pdf_to_images(document.file_path, temp_dir, dpi=120)
            total_pages = len(image_paths)
            
            self.logger.info(f"⚡ MAXIMUM PARALLEL: {total_pages} pages with ALL CPU cores!")
            
            with app.app_context():
                document.total_pages = total_pages
                document.progress_percentage = 10
                document.progress_message = f'⚡ Launching {mp.cpu_count()} parallel workers...'
                db.session.commit()
            
            # MAXIMUM PARALLEL PROCESSING
            results = self._maximum_parallel_processing(image_paths, document, total_pages)
            
            processing_time = time.time() - start_time
            self.logger.info(f"⚡ ULTRA-FAST complete in {processing_time:.1f} seconds!")
            
            # Quick results compilation
            successful_results = [r for r in results if r.get('text')]
            combined_text = "\n\n--- PAGE BREAK ---\n\n".join([
                f"=== PAGE {r['page_number']} ===\n{r['text']}" 
                for r in successful_results
            ])
            
            avg_confidence = sum(r.get('confidence', 0.0) for r in successful_results) / len(successful_results) if successful_results else 0.0
            
            with app.app_context():
                document.progress_percentage = 100
                document.progress_message = f'⚡ ULTRA-FAST complete! ({processing_time:.1f}s)'
                db.session.commit()
            
            return {
                'text': combined_text,
                'confidence': avg_confidence,
                'pages': results,
                'total_pages': total_pages,
                'successful_pages': len(successful_results),
                'engine': 'ultra_fast_parallel',
                'processing_time': processing_time
            }
            
        finally:
            try:
                import shutil
                shutil.rmtree(temp_dir, ignore_errors=True)
            except:
                pass
    
    def _maximum_parallel_processing(self, image_paths: List[str], document, total_pages: int) -> List[Dict[str, Any]]:
        """Maximum parallel processing with ALL available CPU cores"""
        
        # Use ALL CPU cores for maximum speed
        max_workers = mp.cpu_count()
        self.logger.info(f"⚡ Using {max_workers} CPU cores for parallel processing")
        
        # Process ALL pages simultaneously
        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            # Create all OCR tasks
            future_to_page = {}
            for i, image_path in enumerate(image_paths):
                page_num = i + 1
                future = executor.submit(ultra_fast_ocr_single_page, image_path, page_num)
                future_to_page[future] = page_num
            
            # Collect results as they complete
            results = [None] * len(image_paths)
            completed = 0
            
            for future in as_completed(future_to_page):
                page_num = future_to_page[future]
                try:
                    result = future.result()
                    results[page_num - 1] = result
                    completed += 1
                    
                    # Update progress frequently
                    if completed % 5 == 0:
                        progress_percent = 10 + (completed / total_pages) * 85
                        with app.app_context():
                            document.progress_stage = 'ultra_processing'
                            document.progress_percentage = int(progress_percent)
                            document.progress_message = f'⚡ Ultra-fast: {completed}/{total_pages} pages ({max_workers} cores)'
                            db.session.commit()
                            
                except Exception as e:
                    self.logger.warning(f"Page {page_num} failed: {e}")
                    results[page_num - 1] = {
                        'text': '',
                        'confidence': 0.0,
                        'page_number': page_num,
                        'error': str(e)
                    }
        
        return [r for r in results if r is not None]

def ultra_fast_ocr_single_page(image_path: str, page_num: int) -> Dict[str, Any]:
    """Ultra-fast OCR for single page (runs in separate process)"""
    try:
        # Fastest possible OCR settings
        config = '--psm 3 --oem 3'  # Fastest reliable settings
        text = pytesseract.image_to_string(Image.open(image_path), config=config)
        
        # Quick confidence estimation
        confidence = min(0.95, len(text.strip()) / 50) if text.strip() else 0.1
        
        return {
            'text': text,
            'confidence': confidence,
            'page_number': page_num,
            'engine': 'ultra_fast_tesseract'
        }
        
    except Exception as e:
        return {
            'text': '',
            'confidence': 0.0,
            'page_number': page_num,
            'error': str(e)
        }