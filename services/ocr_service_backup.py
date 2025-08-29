import os
import json
import logging
from typing import Dict, Any, List
import pytesseract
from PIL import Image
from google.cloud import vision

from services.google_vision_service import GoogleVisionService
from services.pdf_service import PDFService
from utils.helpers import get_file_extension
from app import app, db

class OCRResult:
    def __init__(self):
        self.text = ""
        self.confidence = 0.0
        self.words = []
        self.blocks = []
        self.metadata = {}

class OCRService:
    """Dual OCR engine service with Tesseract and Google Vision"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.tesseract_cmd = os.environ.get("TESSERACT_CMD", "tesseract")
        self.google_vision = GoogleVisionService()
        self.pdf_service = PDFService()
        self.confidence_threshold = 0.7
    
    def process_document(self, document) -> Dict[str, Any]:
        """Process document with dual OCR engines"""
        try:
            # HANDOFF LOGGING: OCR SERVICE ENTRY POINT
            self.logger.info(f"=== OCR SERVICE ENTRY POINT ===")
            self.logger.info(f"Received document.id: {document.id}")
            self.logger.info(f"Received document.file_path: '{document.file_path}'")
            self.logger.info(f"Received document.filename: '{document.filename}'")
            self.logger.info(f"File exists check: {os.path.exists(document.file_path) if document.file_path else 'No file_path'}")
            
            # Validate input integrity
            if not document.file_path:
                raise Exception("OCR Service received document with empty file_path")
            if document.file_path.startswith('AIzaSy'):
                raise Exception(f"CRITICAL: OCR Service received API key as file_path: {document.file_path[:20]}...")
            
            file_ext = get_file_extension(document.filename).lower()
            self.logger.info(f"File extension detected: {file_ext}")
            
            if file_ext == 'pdf':
                self.logger.info(f"=== OCR SERVICE -> PDF PROCESSING HANDOFF ===")
                return self._process_pdf(document)
            else:
                self.logger.info(f"=== OCR SERVICE -> IMAGE PROCESSING HANDOFF ===")
                return self._process_image(document)
                
        except Exception as e:
            self.logger.error(f"OCR processing failed for document {document.id}: {str(e)}")
            raise
    
    def _process_pdf(self, document) -> Dict[str, Any]:
        """Process PDF document with enhanced progress tracking and timeout protection"""
        
        # CRITICAL DEBUG: Check document file path integrity
        self.logger.info(f"=== PDF PROCESSING DEBUG ===")
        self.logger.info(f"Document ID: {document.id}")
        self.logger.info(f"Document file_path: '{document.file_path}'")
        self.logger.info(f"Document filename: '{document.filename}'")
        self.logger.info(f"File exists check: {os.path.exists(document.file_path) if document.file_path else 'No file_path'}")
        
        # Validate file path is not an API key
        if not document.file_path:
            raise Exception("Document file_path is None or empty")
        if document.file_path.startswith('AIzaSy'):
            raise Exception(f"CRITICAL ERROR: Document file_path is API key: {document.file_path[:20]}...")
        if not os.path.exists(document.file_path):
            raise Exception(f"Document file not found at: {document.file_path}")
            
        # Create temp directory for PDF images
        temp_dir = f"/tmp/pdf_{document.id}"
        os.makedirs(temp_dir, exist_ok=True)
        
        try:
            # Update progress to converting stage
            with app.app_context():
                document.progress_stage = 'converting'
                document.progress_percentage = 10
                document.progress_message = 'Converting PDF to images...'
                db.session.commit()
            
            # Convert PDF to images using PDFService (optimized DPI for speed)
            image_paths = self.pdf_service.convert_pdf_to_images(document.file_path, temp_dir, dpi=200)
            
            if not image_paths:
                raise Exception("Failed to convert PDF to images")
            
            total_pages = len(image_paths)
            self.logger.info(f"Processing complete document: {total_pages} pages")
            
            # Update document with total pages
            with app.app_context():
                document.total_pages = total_pages
                db.session.commit()
            
            # Update progress to OCR processing stage
            with app.app_context():
                document.progress_stage = 'ocr_processing'
                document.progress_percentage = 20
                document.progress_message = f'Starting OCR analysis of {total_pages} pages using Google Vision...'
                db.session.commit()
            
            results = []
            total_confidence = 0.0
            
            # Process pages with intelligent batch processing for large documents
            batch_size = 20 if total_pages > 100 else 50  # Smaller batches for large docs
            
            for batch_start in range(0, total_pages, batch_size):
                batch_end = min(batch_start + batch_size, total_pages)
                self.logger.info(f"Processing batch {batch_start//batch_size + 1}: pages {batch_start + 1}-{batch_end}")
                
                for i in range(batch_start, batch_end):
                    page_num = i + 1
                    image_path = image_paths[i]
                    
                    # Update progress for current page with detailed info
                    progress_percent = 20 + (page_num / total_pages) * 60  # 20-80% for OCR
                    with app.app_context():
                        document.progress_stage = 'ocr_processing'
                        document.progress_percentage = int(progress_percent)
                        document.progress_message = f'🔍 Processing page {page_num}/{total_pages} with enhanced AI pipeline...'
                        document.current_page = page_num
                        db.session.commit()
                    
                    # Process single page with robust error handling
                    try:
                        page_result = self._process_single_image(image_path, page_num)
                        results.append(page_result)
                        total_confidence += page_result.get('confidence', 0.0)
                        
                        # Log progress every 10 pages
                        if page_num % 10 == 0:
                            avg_confidence = total_confidence / page_num
                            self.logger.info(f"Processed {page_num}/{total_pages} pages, avg confidence: {avg_confidence:.2f}")
                    
                    except Exception as page_error:
                        self.logger.warning(f"Page {page_num} processing failed: {str(page_error)}")
                        # Continue with empty result for failed page
                        results.append({
                            'text': '',
                            'confidence': 0.0,
                            'words': [],
                            'page_number': page_num,
                            'engine': 'fallback_failed',
                            'error': str(page_error)
                        })
                    
                    # Add small delay every 5 pages to prevent API rate limiting
                    if page_num % 5 == 0:
                        import time
                        time.sleep(0.5)  # 500ms pause every 5 pages
                
                # Longer pause between batches for large documents
                if batch_end < total_pages and total_pages > 50:
                    import time
                    pause_time = 2 if total_pages > 100 else 1
                    self.logger.info(f"Batch completed. Pausing {pause_time}s before next batch...")
                    time.sleep(pause_time)
                    document.progress_percentage = int(progress_percent)
                    document.progress_message = f'📄 Processing page {page_num} of {total_pages} with Google Vision...'
                    document.current_page = page_num
                    db.session.commit()
                
                self.logger.info(f"Processing page {page_num} of document {document.id}")
                
                try:
                    page_result = self._process_single_image(image_path, page_num)
                    results.append(page_result)
                    total_confidence += page_result['confidence']
                    
                    # Update progress after successful page processing
                    with app.app_context():
                        document.progress_stage = 'ocr_processing'
                        document.progress_percentage = int(progress_percent)
                        document.progress_message = f'✅ Page {page_num} complete! Confidence: {page_result["confidence"]:.1%}'
                        document.current_page = page_num
                        db.session.commit()
                    
                except Exception as page_error:
                    self.logger.error(f"Error processing page {page_num}: {str(page_error)}")
                    # Continue with other pages even if one fails
                    results.append({
                        'text': f'[Error processing page {page_num}: {str(page_error)}]',
                        'confidence': 0.0,
                        'page_number': page_num,
                        'error': str(page_error)
                    })
                    
                    # Update progress to show error but continue
                    with app.app_context():
                        document.progress_stage = 'ocr_processing'
                        document.progress_percentage = int(progress_percent)
                        document.progress_message = f'❌ Error on page {page_num}, continuing with next page...'
                        document.current_page = page_num
                        db.session.commit()
                
                # Small delay to prevent resource exhaustion
                import time
                time.sleep(0.05)
            
            # Combine results
            successful_results = [r for r in results if 'error' not in r]
            combined_text = "\n\n--- PAGE BREAK ---\n\n".join([r['text'] for r in successful_results])
            avg_confidence = total_confidence / len(successful_results) if successful_results else 0.0
            
            # Final OCR progress update
            with app.app_context():
                document.progress_stage = 'ocr_processing'
                document.progress_percentage = 80
                document.progress_message = f'🎯 OCR completed! {len(successful_results)}/{total_pages} pages successful. Average confidence: {avg_confidence:.1%}'
                db.session.commit()
            
            return {
                'text': combined_text,
                'confidence': avg_confidence,
                'pages': results,
                'page_count': len(results),
                'successful_pages': len(successful_results),
                'method': 'google_vision_optimized',
                'engines_used': ['google_vision']
            }
            
        finally:
            # Clean up temporary files
            if os.path.exists(temp_dir):
                import shutil
                shutil.rmtree(temp_dir, ignore_errors=True)
    
    def _process_image(self, document) -> Dict[str, Any]:
        """Process image document"""
        return self._process_single_image(document.file_path, 1)
    
    def _process_single_image(self, image_path: str, page_number: int = 1) -> Dict[str, Any]:
        """Process single image with Google Vision (Tesseract temporarily disabled due to timeouts)"""
        
        # Use only Google Vision for now to avoid Tesseract timeout issues
        google_result = self._run_google_vision(image_path, page_number)
        
        # Create a mock tesseract result for compatibility
        tesseract_result = {
            'text': '',
            'confidence': 0.0,
            'method': 'tesseract_disabled',
            'words': [],
            'blocks': []
        }
        
        return {
            'text': google_result['text'],
            'confidence': google_result['confidence'],
            'page_number': page_number,
            'chosen_engine': 'google_vision',
            'tesseract_result': tesseract_result,
            'google_result': google_result,
            'words': google_result.get('words', []),
            'blocks': google_result.get('blocks', [])
        }
    
    def _run_tesseract(self, image_path: str, page_number: int) -> Dict[str, Any]:
        """Run Tesseract OCR"""
        try:
            # Configure Tesseract
            config = "--oem 1 --psm 3"
            
            # Extract text with confidence data
            data = pytesseract.image_to_data(
                Image.open(image_path), 
                config=config, 
                output_type=pytesseract.Output.DICT
            )
            
            # Extract text
            text = pytesseract.image_to_string(Image.open(image_path), config=config)
            
            # Calculate confidence
            confidences = [int(conf) for conf in data['conf'] if int(conf) > 0]
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0
            confidence = avg_confidence / 100.0  # Convert to 0-1 scale
            
            # Extract word-level data
            words = []
            for i in range(len(data['text'])):
                if data['conf'][i] > 0:
                    words.append({
                        'text': data['text'][i],
                        'confidence': data['conf'][i] / 100.0,
                        'bbox': {
                            'x': data['left'][i],
                            'y': data['top'][i],
                            'width': data['width'][i],
                            'height': data['height'][i]
                        }
                    })
            
            return {
                'text': text.strip(),
                'confidence': confidence,
                'words': words,
                'engine': 'tesseract'
            }
            
        except Exception as e:
            self.logger.error(f"Tesseract OCR failed: {str(e)}")
            return {
                'text': '',
                'confidence': 0.0,
                'words': [],
                'engine': 'tesseract',
                'error': str(e)
            }
    
    def _run_google_vision(self, image_path: str, page_number: int) -> Dict[str, Any]:
        """Run Google Vision OCR with fallback to Tesseract"""
        try:
            # Debug logging to trace the issue
            self.logger.info(f"OCR Service calling Google Vision with image_path: {image_path}")
            
            # Validate image path before calling Google Vision
            if not image_path or not os.path.exists(image_path):
                raise Exception(f"Invalid or missing image path: {image_path}")
            
            # Try Google Vision with timeout
            result = self.google_vision.extract_text(image_path)
            return result
            
        except Exception as e:
            self.logger.warning(f"Google Vision failed for page {page_number}: {str(e)}")
            self.logger.info(f"Falling back to Tesseract OCR for page {page_number}")
            
            # Fallback to Tesseract OCR
            try:
                return self._run_tesseract(image_path, page_number)
            except Exception as fallback_error:
                self.logger.error(f"Both Google Vision and Tesseract failed for page {page_number}: {str(fallback_error)}")
                return {
                    'text': '',
                    'confidence': 0.0,
                    'words': [],
                    'engine': 'fallback_failed',
                    'error': f"Google Vision: {str(e)}; Tesseract: {str(fallback_error)}"
                }
    
    def _create_hybrid_result(self, tesseract_result: Dict, google_result: Dict) -> Dict[str, Any]:
        """Create hybrid result combining both OCR engines"""
        
        # Simple hybrid approach: use the result with higher confidence per word
        # More sophisticated approaches could use NLP to determine best combination
        
        tesseract_words = tesseract_result.get('words', [])
        google_words = google_result.get('words', [])
        
        # If one engine failed, use the other
        if not tesseract_words:
            return google_result
        if not google_words:
            return tesseract_result
        
        # For now, simple fallback: use text from higher confidence engine
        if google_result['confidence'] >= tesseract_result['confidence']:
            base_result = google_result
            fallback_text = tesseract_result['text']
        else:
            base_result = tesseract_result
            fallback_text = google_result['text']
        
        # Calculate hybrid confidence
        hybrid_confidence = (tesseract_result['confidence'] + google_result['confidence']) / 2
        
        return {
            'text': base_result['text'],
            'confidence': hybrid_confidence,
            'words': base_result['words'],
            'engine': 'hybrid',
            'fallback_text': fallback_text
        }
    
    def validate_ocr_result(self, result: Dict[str, Any]) -> bool:
        """Validate OCR result quality"""
        if not result.get('text'):
            return False
        
        if result.get('confidence', 0) < 0.3:
            return False
        
        # Check for minimum text length
        if len(result['text'].strip()) < 10:
            return False
        
        # Check for reasonable character distribution
        text = result['text']
        if len([c for c in text if c.isalnum()]) / len(text) < 0.3:
            return False
        
        return True
    
    def enhance_image_for_ocr(self, image_path: str) -> str:
        """Enhance image quality for better OCR results"""
        try:
            from PIL import ImageEnhance, ImageFilter
            
            image = Image.open(image_path)
            
            # Convert to grayscale
            image = image.convert('L')
            
            # Enhance contrast
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(1.5)
            
            # Enhance sharpness
            enhancer = ImageEnhance.Sharpness(image)
            image = enhancer.enhance(2.0)
            
            # Apply slight blur to reduce noise
            image = image.filter(ImageFilter.MedianFilter(size=3))
            
            # Save enhanced image
            enhanced_path = image_path.replace('.', '_enhanced.')
            image.save(enhanced_path)
            
            return enhanced_path
            
        except Exception as e:
            self.logger.warning(f"Image enhancement failed: {str(e)}")
            return image_path  # Return original if enhancement fails
