import os
import json
import logging
import requests
from typing import Dict, Any, List
from google.cloud import vision
import base64

class GoogleVisionService:
    """Google Cloud Vision API service for OCR"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.api_key = os.environ.get("GOOGLE_CLOUD_API_KEY", "")
        
        try:
            if self.api_key:
                # Use API key for Google Vision
                self.client = "api_key_client"  # Marker that we're using API key
                self.logger.info("Google Vision initialized with API key")
            else:
                # Try service account credentials
                credentials_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
                if credentials_path and os.path.exists(credentials_path):
                    self.client = vision.ImageAnnotatorClient.from_service_account_json(credentials_path)
                    self.logger.info("Google Vision initialized with service account credentials")
                else:
                    self.client = None
                    self.logger.warning("No Google Vision credentials available")
        except Exception as e:
            self.logger.warning(f"Google Vision client initialization failed: {str(e)}")
            self.client = None
    
    def extract_text(self, image_path: str) -> Dict[str, Any]:
        """Extract text using Google Vision API"""
        if not self.client:
            raise Exception("Google Vision client not available")
            
        # Use REST API if we have API key
        if self.client == "api_key_client":
            return self._extract_text_with_api_key(image_path)
        
        try:
            # Read image file
            with open(image_path, 'rb') as image_file:
                content = image_file.read()
            
            # Create Vision API image object
            image = vision.Image(content=content)
            
            # Perform text detection
            response = self.client.text_detection(image=image)
            
            if response.error.message:
                raise Exception(f"Google Vision API error: {response.error.message}")
            
            texts = response.text_annotations
            
            if not texts:
                return {
                    'text': '',
                    'confidence': 0.0,
                    'words': [],
                    'engine': 'google_vision'
                }
            
            # First annotation contains the entire text
            full_text = texts[0].description
            
            # Extract word-level information
            words = []
            confidence_scores = []
            
            for text_annotation in texts[1:]:  # Skip first (full text)
                # Calculate confidence (Google Vision doesn't provide explicit confidence)
                # Use bounding polygon area as a proxy for confidence
                vertices = text_annotation.bounding_poly.vertices
                if len(vertices) >= 4:
                    width = abs(vertices[1].x - vertices[0].x)
                    height = abs(vertices[2].y - vertices[1].y)
                    area = width * height
                    
                    # Normalize area to confidence score (heuristic)
                    confidence = min(0.95, max(0.5, (area / 1000.0)))
                else:
                    confidence = 0.8  # Default confidence
                
                words.append({
                    'text': text_annotation.description,
                    'confidence': confidence,
                    'bbox': {
                        'vertices': [(v.x, v.y) for v in vertices]
                    }
                })
                confidence_scores.append(confidence)
            
            # Calculate average confidence
            avg_confidence = sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0.8
            
            return {
                'text': full_text,
                'confidence': avg_confidence,
                'words': words,
                'engine': 'google_vision'
            }
            
        except Exception as e:
            self.logger.error(f"Google Vision text extraction failed: {str(e)}")
            raise
    
    def detect_document_features(self, image_path: str) -> Dict[str, Any]:
        """Detect document features like tables, forms, etc."""
        if not self.client:
            raise Exception("Google Vision client not available")
        
        try:
            with open(image_path, 'rb') as image_file:
                content = image_file.read()
            
            image = vision.Image(content=content)
            
            # Document text detection (more structured than basic text detection)
            response = self.client.document_text_detection(image=image)
            
            if response.error.message:
                raise Exception(f"Google Vision API error: {response.error.message}")
            
            document = response.full_text_annotation
            
            if not document:
                return {'blocks': [], 'paragraphs': [], 'words': []}
            
            # Extract structured information
            blocks = []
            paragraphs = []
            words = []
            
            for page in document.pages:
                for block in page.blocks:
                    block_text = ""
                    block_words = []
                    
                    for paragraph in block.paragraphs:
                        para_text = ""
                        para_words = []
                        
                        for word in paragraph.words:
                            word_text = ''.join([symbol.text for symbol in word.symbols])
                            word_confidence = word.confidence if hasattr(word, 'confidence') else 0.8
                            
                            word_info = {
                                'text': word_text,
                                'confidence': word_confidence,
                                'bbox': self._extract_bounding_box(word.bounding_box)
                            }
                            
                            para_words.append(word_info)
                            block_words.append(word_info)
                            words.append(word_info)
                            para_text += word_text + " "
                        
                        paragraphs.append({
                            'text': para_text.strip(),
                            'words': para_words,
                            'bbox': self._extract_bounding_box(paragraph.bounding_box)
                        })
                        
                        block_text += para_text + "\n"
                    
                    blocks.append({
                        'text': block_text.strip(),
                        'paragraphs': len(block.paragraphs),
                        'words': block_words,
                        'bbox': self._extract_bounding_box(block.bounding_box)
                    })
            
            return {
                'blocks': blocks,
                'paragraphs': paragraphs,
                'words': words,
                'page_count': len(document.pages)
            }
            
        except Exception as e:
            self.logger.error(f"Google Vision document feature detection failed: {str(e)}")
            raise
    
    def _extract_bounding_box(self, bounding_box) -> Dict[str, Any]:
        """Extract bounding box coordinates"""
        if not bounding_box or not bounding_box.vertices:
            return {}
        
        vertices = [(v.x, v.y) for v in bounding_box.vertices]
        
        if len(vertices) >= 4:
            x_coords = [v[0] for v in vertices]
            y_coords = [v[1] for v in vertices]
            
            return {
                'x': min(x_coords),
                'y': min(y_coords),
                'width': max(x_coords) - min(x_coords),
                'height': max(y_coords) - min(y_coords),
                'vertices': vertices
            }
        
        return {'vertices': vertices}
    
    def _extract_text_with_api_key(self, image_path: str) -> Dict[str, Any]:
        """Extract text using Google Vision REST API with API key"""
        try:
            # Debug logging to catch API key confusion
            self.logger.info(f"Processing image at path: {image_path}")
            
            # Validate that image_path is actually a file path, not an API key
            if not image_path or image_path.startswith('AIzaSy') or len(image_path.split('/')) < 2:
                raise Exception(f"Invalid image path detected: {image_path[:50]}... - appears to be API key or invalid path")
            
            if not os.path.exists(image_path):
                raise Exception(f"Image file not found at path: {image_path}")
            
            # Read and encode image
            with open(image_path, 'rb') as image_file:
                content = image_file.read()
                image_base64 = base64.b64encode(content).decode('utf-8')
            
            # Prepare request
            url = f"https://vision.googleapis.com/v1/images:annotate?key={self.api_key}"
            
            request_data = {
                "requests": [{
                    "image": {
                        "content": image_base64
                    },
                    "features": [{
                        "type": "TEXT_DETECTION"
                    }]
                }]
            }
            
            # Make API call with SSL configuration
            import ssl
            import urllib3
            
            # Disable SSL warnings for this specific case if needed
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            
            session = requests.Session()
            
            # Enhanced retry logic with exponential backoff and circuit breaker
            max_retries = 5  # Increased retries for large documents
            for attempt in range(max_retries):
                try:
                    # Progressive timeout: start short, increase with retries
                    timeout = 20 + (attempt * 15)  # 20s, 35s, 50s, 65s, 80s
                    
                    response = session.post(url, json=request_data, timeout=timeout, verify=True)
                    response.raise_for_status()
                    break
                    
                except (requests.exceptions.Timeout, requests.exceptions.ConnectionError, requests.exceptions.SSLError) as e:
                    if attempt < max_retries - 1:
                        # Exponential backoff with jitter: 2s, 5s, 10s, 20s
                        wait_time = min(2 ** attempt + 1, 20)
                        self.logger.warning(f"Google Vision API connection issue (attempt {attempt + 1}/{max_retries}), retrying in {wait_time}s... Error: {str(e)[:100]}")
                        import time
                        time.sleep(wait_time)
                        
                        # Create fresh session for retry
                        session.close()
                        session = requests.Session()
                        continue
                    else:
                        self.logger.error(f"Google Vision API failed permanently after {max_retries} attempts: {str(e)}")
                        raise Exception(f"Google Vision API connection failed after {max_retries} attempts: {str(e)}")
                        
                except requests.exceptions.HTTPError as e:
                    if e.response.status_code == 429:  # Rate limit
                        if attempt < max_retries - 1:
                            wait_time = min(5 * (2 ** attempt), 60)  # 5s, 10s, 20s, 40s, 60s max
                            self.logger.warning(f"Rate limited, waiting {wait_time}s before retry...")
                            import time
                            time.sleep(wait_time)
                            continue
                    raise Exception(f"Google Vision API HTTP error: {str(e)}")
                    
                except Exception as e:
                    self.logger.error(f"Unexpected error in Google Vision API call: {str(e)}")
                    raise Exception(f"Google Vision API request failed: {str(e)}")
            
            result = response.json()
            
            if 'error' in result:
                raise Exception(f"Google Vision API error: {result['error']}")
            
            annotations = result.get('responses', [{}])[0].get('textAnnotations', [])
            
            if not annotations:
                return {
                    'text': '',
                    'confidence': 0.0,
                    'words': [],
                    'engine': 'google_vision'
                }
            
            # First annotation is the full text
            full_text = annotations[0].get('description', '')
            
            # Extract word-level information from remaining annotations
            words = []
            confidence_scores = []
            
            for annotation in annotations[1:]:  # Skip first (full text)
                word_text = annotation.get('description', '')
                vertices = annotation.get('boundingPoly', {}).get('vertices', [])
                
                # Calculate pseudo-confidence based on bounding box
                confidence = 0.8  # Default confidence for Google Vision
                if len(vertices) >= 4:
                    try:
                        width = abs(vertices[1]['x'] - vertices[0]['x'])
                        height = abs(vertices[2]['y'] - vertices[1]['y'])
                        area = width * height
                        confidence = min(0.95, max(0.5, (area / 1000.0)))
                    except (KeyError, ZeroDivisionError):
                        pass
                
                words.append({
                    'text': word_text,
                    'confidence': confidence,
                    'bbox': {
                        'vertices': [(v.get('x', 0), v.get('y', 0)) for v in vertices]
                    }
                })
                confidence_scores.append(confidence)
            
            # Calculate average confidence
            avg_confidence = sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0.8
            
            self.logger.info(f"Google Vision API extracted {len(words)} words with confidence {avg_confidence:.2f}")
            
            return {
                'text': full_text,
                'confidence': avg_confidence,
                'words': words,
                'engine': 'google_vision'
            }
            
        except requests.RequestException as e:
            self.logger.error(f"Google Vision API request failed: {str(e)}")
            raise Exception(f"Google Vision API request failed: {str(e)}")
        except Exception as e:
            self.logger.error(f"Google Vision text extraction with API key failed: {str(e)}")
            raise

    def detect_logos(self, image_path: str) -> Dict[str, Any]:
        """Detect logos and brands in document images"""
        try:
            if self.client == "api_key_client":
                return self._detect_logos_with_api_key(image_path)
            elif not self.client:
                return {'error': 'Google Vision client not available'}
            
            with open(image_path, 'rb') as image_file:
                content = image_file.read()
            
            image = vision.Image(content=content)
            response = self.client.logo_detection(image=image)
            
            if response.error.message:
                raise Exception(f"Google Vision API error: {response.error.message}")
            
            logos = []
            for logo in response.logo_annotations:
                # Extract bounding box coordinates
                vertices = []
                for vertex in logo.bounding_poly.vertices:
                    vertices.append({'x': vertex.x, 'y': vertex.y})
                
                logos.append({
                    'description': logo.description,
                    'confidence': logo.score,
                    'bounding_box': vertices
                })
            
            return {
                'logos': logos,
                'total_logos': len(logos),
                'confidence': sum(logo['confidence'] for logo in logos) / len(logos) if logos else 0.0,
                'has_branded_content': len(logos) > 0
            }
            
        except Exception as e:
            self.logger.error(f"Logo detection failed: {str(e)}")
            return {
                'logos': [],
                'total_logos': 0,
                'confidence': 0.0,
                'has_branded_content': False,
                'error': str(e)
            }
    
    def _detect_logos_with_api_key(self, image_path: str) -> Dict[str, Any]:
        """Detect logos using Google Vision REST API with API key"""
        try:
            with open(image_path, 'rb') as image_file:
                content = image_file.read()
                image_base64 = base64.b64encode(content).decode('utf-8')
            
            url = f"https://vision.googleapis.com/v1/images:annotate?key={self.api_key}"
            
            request_data = {
                "requests": [{
                    "image": {
                        "content": image_base64
                    },
                    "features": [{
                        "type": "LOGO_DETECTION",
                        "maxResults": 10
                    }]
                }]
            }
            
            session = requests.Session()
            response = session.post(url, json=request_data, timeout=30, verify=True)
            response.raise_for_status()
            
            result = response.json()
            
            if 'error' in result:
                raise Exception(f"Google Vision API error: {result['error']}")
            
            logo_annotations = result.get('responses', [{}])[0].get('logoAnnotations', [])
            
            logos = []
            for logo in logo_annotations:
                vertices = logo.get('boundingPoly', {}).get('vertices', [])
                logos.append({
                    'description': logo.get('description', ''),
                    'confidence': logo.get('score', 0.8),
                    'bounding_box': vertices
                })
            
            return {
                'logos': logos,
                'total_logos': len(logos),
                'confidence': sum(logo['confidence'] for logo in logos) / len(logos) if logos else 0.0,
                'has_branded_content': len(logos) > 0
            }
            
        except Exception as e:
            self.logger.error(f"Logo detection with API key failed: {str(e)}")
            return {
                'logos': [],
                'total_logos': 0,
                'confidence': 0.0,
                'has_branded_content': False,
                'error': str(e)
            }
    
    def comprehensive_vision_analysis(self, image_path: str) -> Dict[str, Any]:
        """Perform comprehensive vision analysis including OCR, logos, and structure"""
        try:
            self.logger.info("Starting comprehensive Google Vision analysis")
            
            # Perform all vision analyses
            ocr_result = self.extract_text(image_path)
            logo_result = self.detect_logos(image_path)
            feature_result = self.detect_document_features(image_path)
            
            return {
                'ocr': ocr_result,
                'logos': logo_result,
                'features': feature_result,
                'comprehensive_analysis': {
                    'has_text': len(ocr_result.get('text', '')) > 0,
                    'has_logos': logo_result.get('has_branded_content', False),
                    'is_structured_document': len(feature_result.get('blocks', [])) > 1,
                    'overall_confidence': (
                        ocr_result.get('confidence', 0) + 
                        logo_result.get('confidence', 0)
                    ) / 2
                }
            }
            
        except Exception as e:
            self.logger.error(f"Comprehensive vision analysis failed: {str(e)}")
            return {
                'ocr': {'error': str(e)},
                'logos': {'error': str(e)},
                'features': {'error': str(e)},
                'error': str(e)
            }

    def is_available(self) -> bool:
        """Check if Google Vision service is available"""
        return self.client is not None
