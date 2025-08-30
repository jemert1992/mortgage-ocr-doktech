"""
Google Vision OCR Service
Fast OCR using Google Cloud Vision API - much faster than Tesseract
"""

import os
import logging
import base64
from google.cloud import vision
from typing import Dict, Any

class GoogleVisionOCRService:
    """Fast OCR service using Google Vision API"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
        # Initialize Google Vision client
        try:
            # Use the API key from environment
            os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = os.environ.get('GOOGLE_APPLICATION_CREDENTIALS', '')
            self.client = vision.ImageAnnotatorClient()
            self.logger.info("🚀 Google Vision OCR client initialized")
        except Exception as e:
            self.logger.error(f"Failed to initialize Google Vision client: {e}")
            self.client = None
    
    def process_image_fast(self, image_path: str) -> Dict[str, Any]:
        """Process single image with Google Vision OCR"""
        if not self.client:
            return {'text': '', 'confidence': 0.0, 'error': 'Vision client not available'}
        
        try:
            # Read image file
            with open(image_path, 'rb') as image_file:
                content = image_file.read()
            
            # Create Vision API image object
            image = vision.Image(content=content)
            
            # Perform text detection
            response = self.client.text_detection(image=image)
            
            if response.error.message:
                return {
                    'text': '',
                    'confidence': 0.0,
                    'error': f'Vision API error: {response.error.message}'
                }
            
            # Extract text
            texts = response.text_annotations
            if texts:
                full_text = texts[0].description
                confidence = texts[0].bounding_poly.vertices[0].x if texts[0].bounding_poly.vertices else 0.95
                
                return {
                    'text': full_text,
                    'confidence': 0.95,  # Google Vision is very reliable
                    'words': len(full_text.split()) if full_text else 0
                }
            else:
                return {
                    'text': '',
                    'confidence': 0.0,
                    'words': 0
                }
                
        except Exception as e:
            self.logger.error(f"Google Vision OCR failed for {image_path}: {str(e)}")
            return {
                'text': '',
                'confidence': 0.0,
                'error': str(e)
            }
    
    def is_available(self) -> bool:
        """Check if Google Vision service is available"""
        return self.client is not None