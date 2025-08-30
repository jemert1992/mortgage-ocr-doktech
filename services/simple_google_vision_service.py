"""
Simple Google Vision OCR Service using REST API
Fast and reliable OCR without complex authentication
"""

import os
import base64
import requests
import logging
from typing import Dict, Any

class SimpleGoogleVisionService:
    """Simple Google Vision OCR using REST API"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.api_key = os.environ.get('GOOGLE_CLOUD_API_KEY')
        self.base_url = 'https://vision.googleapis.com/v1/images:annotate'
        
        if self.api_key:
            self.logger.info("⚡ Simple Google Vision OCR ready")
        else:
            self.logger.error("No Google Cloud API key found")
    
    def extract_text_from_image(self, image_path: str) -> Dict[str, Any]:
        """Extract text from image using Google Vision REST API"""
        
        if not self.api_key:
            return {'text': '', 'confidence': 0.0, 'error': 'No API key'}
        
        try:
            # Read and encode image
            with open(image_path, 'rb') as image_file:
                image_content = image_file.read()
                image_base64 = base64.b64encode(image_content).decode('utf-8')
            
            # Prepare request
            request_data = {
                'requests': [{
                    'image': {
                        'content': image_base64
                    },
                    'features': [{
                        'type': 'TEXT_DETECTION',
                        'maxResults': 1
                    }]
                }]
            }
            
            # Make API call
            response = requests.post(
                f'{self.base_url}?key={self.api_key}',
                json=request_data,
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                
                if 'responses' in result and len(result['responses']) > 0:
                    annotations = result['responses'][0].get('textAnnotations', [])
                    
                    if annotations:
                        full_text = annotations[0].get('description', '')
                        return {
                            'text': full_text,
                            'confidence': 0.95,  # Google Vision is very reliable
                            'words': len(full_text.split()) if full_text else 0
                        }
                
                return {'text': '', 'confidence': 0.0, 'words': 0}
            
            else:
                error_msg = f"API error: {response.status_code} - {response.text}"
                self.logger.error(error_msg)
                return {'text': '', 'confidence': 0.0, 'error': error_msg}
                
        except Exception as e:
            error_msg = f"Vision API failed: {str(e)}"
            self.logger.error(error_msg)
            return {'text': '', 'confidence': 0.0, 'error': error_msg}
    
    def is_available(self) -> bool:
        """Check if the service is available"""
        return bool(self.api_key)