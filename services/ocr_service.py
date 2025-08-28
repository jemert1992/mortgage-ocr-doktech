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
            file_ext = get_file_extension(document.filename).lower()
            
            if file_ext == 'pdf':
                return self._process_pdf(document)
            else:
                return self._process_image(document)
                
        except Exception as e:
            self.logger.error(f"OCR processing failed for document {document.id}: {str(e)}")
            raise
    
    def _process_pdf(self, document) -> Dict[str, Any]:
        """Process PDF document using PyMuPDF for image conversion"""
        # Create temp directory for PDF images
        temp_dir = f"/tmp/pdf_{document.id}"
        os.makedirs(temp_dir, exist_ok=True)
        
        try:
            # Convert PDF to images using PDFService (optimized DPI for speed)
            image_paths = self.pdf_service.convert_pdf_to_images(document.file_path, temp_dir, dpi=200)
            
            if not image_paths:
                raise Exception("Failed to convert PDF to images")
            
            results = []
            total_confidence = 0.0
            
            for page_num, image_path in enumerate(image_paths, 1):
                self.logger.info(f"Processing page {page_num} of document {document.id}")
                
                page_result = self._process_single_image(image_path, page_num)
                results.append(page_result)
                total_confidence += page_result['confidence']
            
            # Combine results
            combined_text = "\n\n--- PAGE BREAK ---\n\n".join([r['text'] for r in results])
            avg_confidence = total_confidence / len(results) if results else 0.0
            
            return {
                'text': combined_text,
                'confidence': avg_confidence,
                'pages': results,
                'page_count': len(results),
                'method': 'dual_ocr',
                'engines_used': ['tesseract', 'google_vision']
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
        """Process single image with dual OCR engines"""
        
        # Run both OCR engines
        tesseract_result = self._run_tesseract(image_path, page_number)
        google_result = self._run_google_vision(image_path, page_number)
        
        # Choose best result based on confidence
        if google_result['confidence'] >= tesseract_result['confidence']:
            primary_result = google_result
            secondary_result = tesseract_result
            chosen_engine = 'google_vision'
        else:
            primary_result = tesseract_result
            secondary_result = google_result
            chosen_engine = 'tesseract'
        
        # If primary result has low confidence, try hybrid approach
        if primary_result['confidence'] < self.confidence_threshold:
            hybrid_result = self._create_hybrid_result(tesseract_result, google_result)
            if hybrid_result['confidence'] > primary_result['confidence']:
                primary_result = hybrid_result
                chosen_engine = 'hybrid'
        
        return {
            'text': primary_result['text'],
            'confidence': primary_result['confidence'],
            'page_number': page_number,
            'chosen_engine': chosen_engine,
            'tesseract_result': tesseract_result,
            'google_result': google_result,
            'words': primary_result.get('words', []),
            'blocks': primary_result.get('blocks', [])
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
        """Run Google Vision OCR"""
        try:
            return self.google_vision.extract_text(image_path)
        except Exception as e:
            self.logger.error(f"Google Vision OCR failed: {str(e)}")
            return {
                'text': '',
                'confidence': 0.0,
                'words': [],
                'engine': 'google_vision',
                'error': str(e)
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
