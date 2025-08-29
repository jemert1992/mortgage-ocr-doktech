import os
import time
import logging
import pytesseract
from typing import List, Dict, Any, Optional
from PIL import Image
from services.pdf_service import PDFService
from services.google_vision_service import GoogleVisionService
from app import app, db
from models import Document

def get_file_extension(filename: str) -> str:
    """Extract file extension from filename"""
    return filename.split('.')[-1].lower() if '.' in filename else ''

class OCRResult:
    def __init__(self):
        self.text = ""
        self.confidence = 0.0
        self.words = []
        self.pages = []
        self.engine = ""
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
            file_ext = get_file_extension(document.filename).lower()
            
            if file_ext == 'pdf':
                return self._process_pdf(document)
            else:
                return self._process_image(document)
                
        except Exception as e:
            self.logger.error(f"OCR processing failed for document {document.id}: {str(e)}")
            raise
    
    def _process_pdf(self, document) -> Dict[str, Any]:
        """Process PDF document with intelligent batch processing for large documents"""
        
        # Validate document file path
        if not document.file_path or not os.path.exists(document.file_path):
            raise Exception(f"Document file not found: {document.file_path}")
            
        temp_dir = f"/tmp/pdf_{document.id}"
        os.makedirs(temp_dir, exist_ok=True)
        
        try:
            # Update progress to converting stage
            with app.app_context():
                document.progress_stage = 'converting'
                document.progress_percentage = 10
                document.progress_message = 'Converting PDF to images...'
                db.session.commit()
            
            # Convert PDF to images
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
                document.progress_message = f'Starting OCR analysis of {total_pages} pages...'
                db.session.commit()
            
            results = []
            total_confidence = 0.0
            
            # Smart engine selection based on document size
            use_tesseract_first = total_pages > 100  # Use Tesseract first for large docs to avoid timeouts
            if use_tesseract_first:
                self.logger.info(f"Large document detected ({total_pages} pages). Using Tesseract-first approach to avoid timeouts.")
            
            # Intelligent batch processing
            batch_size = 25 if total_pages > 100 else 50
            
            for batch_start in range(0, total_pages, batch_size):
                batch_end = min(batch_start + batch_size, total_pages)
                self.logger.info(f"Processing batch {batch_start//batch_size + 1}: pages {batch_start + 1}-{batch_end}")
                
                for i in range(batch_start, batch_end):
                    page_num = i + 1
                    image_path = image_paths[i]
                    
                    # Update progress
                    progress_percent = 20 + (page_num / total_pages) * 60
                    engine_name = "Tesseract OCR" if use_tesseract_first else "Google Vision AI"
                    with app.app_context():
                        document.progress_stage = 'ocr_processing'
                        document.progress_percentage = int(progress_percent)
                        document.progress_message = f'🔍 Processing page {page_num}/{total_pages} with {engine_name}...'
                        document.current_page = page_num
                        db.session.commit()
                    
                    # Process page with smart engine selection + Gemini analysis
                    try:
                        page_result = self._process_single_page_with_gemini(image_path, page_num, use_tesseract_first)
                        results.append(page_result)
                        total_confidence += page_result.get('confidence', 0.0)
                        
                        if page_num % 10 == 0:
                            avg_confidence = total_confidence / page_num
                            self.logger.info(f"Processed {page_num}/{total_pages} pages, avg confidence: {avg_confidence:.2f}")
                    
                    except Exception as page_error:
                        self.logger.warning(f"Page {page_num} processing failed: {str(page_error)}")
                        results.append({
                            'text': '',
                            'confidence': 0.0,
                            'page_number': page_num,
                            'error': str(page_error)
                        })
                    
                    # Minimal rate limiting for Tesseract, more for Google Vision
                    if not use_tesseract_first and page_num % 5 == 0:
                        time.sleep(0.3)  # Less delay when using Tesseract
                
                # Shorter pause for Tesseract-first approach
                if batch_end < total_pages and total_pages > 50:
                    pause_time = 1 if use_tesseract_first else 2
                    self.logger.info(f"Batch completed. Pausing {pause_time}s...")
                    time.sleep(pause_time)
            
            # Combine results with Gemini page insights
            successful_results = [r for r in results if 'error' not in r]
            
            # Create enhanced text with page insights
            enhanced_pages = []
            for r in successful_results:
                page_content = f"=== PAGE {r['page_number']} ==="
                if r.get('gemini_analysis'):
                    gemini = r['gemini_analysis']
                    page_content += f"\n[GEMINI INSIGHTS: {gemini.get('document_type', 'Unknown')} | {gemini.get('key_info', 'No key info')}]\n"
                page_content += r['text']
                enhanced_pages.append(page_content)
            
            combined_text = "\n\n--- PAGE BREAK ---\n\n".join(enhanced_pages)
            avg_confidence = total_confidence / len(successful_results) if successful_results else 0.0
            
            # Extract Gemini insights for document-level understanding
            gemini_insights = [r.get('gemini_analysis', {}) for r in successful_results]
            
            return {
                'text': combined_text,
                'confidence': avg_confidence,
                'pages': results,
                'total_pages': total_pages,
                'successful_pages': len(successful_results),
                'engine': 'hybrid_dual_ai_gemini',
                'gemini_page_insights': gemini_insights
            }
            
        finally:
            # Cleanup temp directory
            try:
                import shutil
                shutil.rmtree(temp_dir, ignore_errors=True)
            except:
                pass
    
    def _process_single_page_with_gemini(self, image_path: str, page_num: int, use_tesseract_first: bool = False) -> Dict[str, Any]:
        """Process single page with OCR + Gemini analysis for comprehensive understanding"""
        
        # First get OCR text
        ocr_result = self._process_single_page(image_path, page_num, use_tesseract_first)
        
        # Then analyze the page with Gemini for deep understanding
        try:
            from services.gemini_service import GeminiService
            gemini = GeminiService()
            
            self.logger.info(f"Analyzing page {page_num} with Gemini AI...")
            gemini_analysis = gemini.analyze_document_image(image_path)
            
            # Enhance OCR result with Gemini insights
            ocr_result['gemini_analysis'] = gemini_analysis
            ocr_result['enhanced_confidence'] = min(1.0, ocr_result.get('confidence', 0) + 0.2)  # Boost confidence with Gemini
            
            doc_type = gemini_analysis.get('document_type', 'Unknown type')
            word_count = len(ocr_result.get('text', '').split())
            self.logger.info(f"Page {page_num}: {doc_type} - {word_count} words extracted")
            
        except Exception as e:
            self.logger.warning(f"Gemini analysis failed for page {page_num}: {str(e)}")
            ocr_result['gemini_error'] = str(e)
        
        return ocr_result
    
    def _process_single_page(self, image_path: str, page_num: int, use_tesseract_first: bool = False) -> Dict[str, Any]:
        """Process single page with smart engine selection"""
        
        # For large documents or if specified, use Tesseract first to avoid timeouts
        if use_tesseract_first:
            try:
                return self._run_tesseract(image_path, page_num)
            except Exception as e:
                self.logger.warning(f"Tesseract failed for page {page_num}: {str(e)}")
                # Fallback to Google Vision
                try:
                    return self.google_vision.extract_text(image_path)
                except Exception as fallback_error:
                    self.logger.error(f"Both engines failed for page {page_num}")
                    return {
                        'text': '',
                        'confidence': 0.0,
                        'page_number': page_num,
                        'engine': 'both_failed',
                        'error': f"Tesseract: {str(e)}; Google Vision: {str(fallback_error)}"
                    }
        else:
            # Try Google Vision with quick timeout
            try:
                return self.google_vision.extract_text(image_path)
            except Exception as e:
                self.logger.warning(f"Google Vision failed for page {page_num}: {str(e)}")
                # Quick fallback to Tesseract
                try:
                    return self._run_tesseract(image_path, page_num)
                except Exception as fallback_error:
                    self.logger.error(f"Both engines failed for page {page_num}")
                    return {
                        'text': '',
                        'confidence': 0.0,
                        'page_number': page_num,
                        'engine': 'both_failed',
                        'error': f"Google Vision: {str(e)}; Tesseract: {str(fallback_error)}"
                    }
    
    def _run_tesseract(self, image_path: str, page_number: int) -> Dict[str, Any]:
        """Run Tesseract OCR with proper error handling"""
        try:
            image = Image.open(image_path)
            
            # Quick text extraction without detailed data (faster)
            text = pytesseract.image_to_string(image, config='--psm 6 -c tessedit_do_invert=0')
            
            # Better confidence estimation based on text quality
            words = text.split()
            word_count = len(words)
            
            # Calculate confidence based on multiple factors
            if word_count == 0:
                confidence = 0.0
            elif word_count < 5:
                confidence = 0.3
            elif word_count < 20:
                confidence = 0.5
            else:
                # Higher confidence for pages with more text
                confidence = min(0.9, 0.5 + (word_count / 100.0))
            
            return {
                'text': text.strip(),
                'confidence': confidence,
                'page_number': page_number,
                'engine': 'tesseract_ocr',
                'words': word_count
            }
                
        except Exception as e:
            self.logger.error(f"Tesseract OCR failed: {str(e)}")
            return {
                'text': '',
                'confidence': 0.0,
                'page_number': page_number,
                'engine': 'tesseract_failed',
                'error': str(e)
            }
    
    def _process_image(self, document) -> Dict[str, Any]:
        """Process single image document"""
        try:
            result = self._process_single_page(document.file_path, 1)
            return {
                'text': result['text'],
                'confidence': result['confidence'],
                'pages': [result],
                'total_pages': 1,
                'engine': result['engine']
            }
        except Exception as e:
            self.logger.error(f"Image processing failed: {str(e)}")
            raise