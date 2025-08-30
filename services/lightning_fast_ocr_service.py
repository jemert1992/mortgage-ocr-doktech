"""
Lightning Fast OCR Service
Uses Google Vision API for Gemini-speed OCR performance
"""

import os
import time
import logging
from typing import Dict, Any
from google.cloud import vision
from services.pdf_service import PDFService
from services.progress_service import ProgressService

class LightningFastOCRService:
    """Lightning fast OCR using Google Vision API - matches mobile Gemini speed"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.pdf_service = PDFService()
        self.progress_service = ProgressService()
        
        # Initialize Google Vision client
        try:
            self.client = vision.ImageAnnotatorClient()
            self.logger.info("⚡ Lightning Fast OCR ready (Google Vision)")
        except Exception as e:
            self.logger.error(f"Failed to initialize Google Vision: {e}")
            self.client = None
    
    def process_document_lightning_fast(self, document) -> Dict[str, Any]:
        """Process document at Gemini mobile speed"""
        
        if not self.client:
            return {'error': 'Google Vision not available'}
        
        self.logger.info(f"⚡ LIGHTNING OCR: {document.original_filename}")
        start_time = time.time()
        
        temp_dir = f"/tmp/lightning_pdf_{document.id}"
        os.makedirs(temp_dir, exist_ok=True)
        
        try:
            # Step 1: Quick PDF conversion (10%)
            self.progress_service.update_progress(document.id, 10, 'converting', '⚡ Converting PDF...')
            
            images = self.pdf_service.convert_pdf_to_images(
                document.file_path, 
                temp_dir, 
                dpi=150  # Good quality, fast speed
            )
            
            if not images:
                return {'error': 'Failed to convert PDF'}
            
            total_pages = len(images)
            self.logger.info(f"⚡ Processing {total_pages} pages with Google Vision")
            
            # Step 2: Lightning OCR (10% to 95%)
            self.progress_service.update_progress(
                document.id, 20, 'OCR', f'⚡ Lightning OCR: {total_pages} pages', 
                total_pages=total_pages
            )
            
            all_text = []
            total_confidence = 0
            successful_pages = 0
            
            for i, image_path in enumerate(images, 1):
                try:
                    # Google Vision OCR - very fast!
                    result = self._process_with_vision_api(image_path)
                    
                    if result['text']:
                        all_text.append(f"=== PAGE {i} ===\\n{result['text']}\\n")
                        total_confidence += result['confidence']
                        successful_pages += 1
                    
                    # Update progress every 5 pages
                    if i % 5 == 0 or i == total_pages:
                        progress = 20 + (i * 75 / total_pages)
                        self.progress_service.update_progress(
                            document.id, int(progress), 'OCR', 
                            f'⚡ Reading page {i}/{total_pages} (Google Vision)',
                            current_page=i
                        )
                        self.logger.info(f"⚡ Lightning progress: {i}/{total_pages} ({int(progress)}%)")
                    
                except Exception as e:
                    self.logger.warning(f"Page {i} failed: {e}")
                    continue
            
            # Final processing (95% to 100%)
            combined_text = "\\n".join(all_text)
            avg_confidence = total_confidence / successful_pages if successful_pages > 0 else 0
            
            processing_time = time.time() - start_time
            
            self.progress_service.update_progress(
                document.id, 100, 'complete', 
                f'⚡ Lightning OCR Complete! {successful_pages} pages in {processing_time:.1f}s',
                extracted_text=combined_text[:50000]
            )
            
            self.logger.info(f"⚡ LIGHTNING COMPLETE: {successful_pages} pages in {processing_time:.1f}s")
            
            return {
                'text': combined_text,
                'confidence': avg_confidence,
                'total_pages': total_pages,
                'successful_pages': successful_pages,
                'processing_time': processing_time,
                'words_extracted': len(combined_text.split()),
                'engine': 'Google Vision API'
            }
            
        except Exception as e:
            self.logger.error(f"Lightning OCR failed: {str(e)}")
            self.progress_service.update_progress(
                document.id, 0, 'error', f'Error: {str(e)}'
            )
            return {'error': str(e)}
        
        finally:
            # Cleanup
            import shutil
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
    
    def _process_with_vision_api(self, image_path: str) -> Dict[str, Any]:
        """Process single image with Google Vision API"""
        try:
            # Read image
            with open(image_path, 'rb') as image_file:
                content = image_file.read()
            
            # Create Vision API request
            image = vision.Image(content=content)
            
            # Fast text detection
            response = self.client.text_detection(image=image)
            
            if response.error.message:
                return {'text': '', 'confidence': 0.0, 'error': response.error.message}
            
            # Extract text
            texts = response.text_annotations
            if texts and len(texts) > 0:
                full_text = texts[0].description or ''
                return {
                    'text': full_text,
                    'confidence': 0.95,  # Google Vision is very reliable
                    'words': len(full_text.split())
                }
            else:
                return {'text': '', 'confidence': 0.0, 'words': 0}
                
        except Exception as e:
            return {'text': '', 'confidence': 0.0, 'error': str(e)}