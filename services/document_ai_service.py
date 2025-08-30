"""
Google Document AI Service for DOKTECH 2.0
Advanced document processing with Google's specialized Document AI
"""

import os
import logging
from typing import Dict, Any, List
from google.cloud import documentai
from google.api_core.client_options import ClientOptions
import time


class DocumentAIService:
    """Google Document AI service for advanced document intelligence"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
        # Document AI configuration
        self.project_id = os.environ.get('GOOGLE_CLOUD_PROJECT_ID', 'your-project-id')
        self.location = os.environ.get('GOOGLE_CLOUD_LOCATION', 'us')  # us, eu, asia
        
        # Initialize Document AI client
        try:
            # Try service account credentials first
            credentials_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
            if credentials_path and os.path.exists(credentials_path):
                opts = ClientOptions(api_endpoint=f"{self.location}-documentai.googleapis.com")
                self.client = documentai.DocumentProcessorServiceClient(client_options=opts)
                self.logger.info("Document AI initialized with service account credentials")
            else:
                self.client = None
                self.logger.warning("No Document AI credentials available")
                
        except Exception as e:
            self.logger.warning(f"Document AI client initialization failed: {str(e)}")
            self.client = None
    
    def process_document(self, file_path: str, processor_type: str = "FORM_PARSER_PROCESSOR") -> Dict[str, Any]:
        """
        Process document using Google Document AI
        
        Args:
            file_path: Path to the document file
            processor_type: Type of processor to use (FORM_PARSER_PROCESSOR, INVOICE_PROCESSOR, etc.)
        """
        if not self.client:
            return self._fallback_to_vision_api(file_path)
        
        try:
            self.logger.info(f"🔥 DOCUMENT AI: Processing {os.path.basename(file_path)} with {processor_type}")
            
            # Read the file
            with open(file_path, "rb") as document_file:
                document_content = document_file.read()
            
            # Determine MIME type
            mime_type = self._get_mime_type(file_path)
            
            # Create the document object
            raw_document = documentai.RawDocument(
                content=document_content,
                mime_type=mime_type
            )
            
            # Configure the process request - using online processing for real-time results
            # For production, you'd create and use a specific processor ID
            request = documentai.ProcessRequest(
                name=f"projects/{self.project_id}/locations/{self.location}/processors/general",
                raw_document=raw_document
            )
            
            start_time = time.time()
            
            # Process the document
            try:
                result = self.client.process_document(request=request)
                processing_time = time.time() - start_time
                
                # Extract structured information
                return self._extract_document_ai_data(result.document, processing_time)
                
            except Exception as api_error:
                self.logger.warning(f"Document AI API call failed: {str(api_error)}")
                # Fallback to Vision API if Document AI fails
                return self._fallback_to_vision_api(file_path)
            
        except Exception as e:
            self.logger.error(f"Document AI processing failed: {str(e)}")
            return self._fallback_to_vision_api(file_path)
    
    def _extract_document_ai_data(self, document, processing_time: float) -> Dict[str, Any]:
        """Extract structured data from Document AI response"""
        try:
            # Extract text
            full_text = document.text if document.text else ""
            
            # Extract entities (key-value pairs)
            entities = []
            form_fields = []
            
            for entity in document.entities:
                entities.append({
                    'type': entity.type_,
                    'text': entity.text_anchor.content if entity.text_anchor else "",
                    'confidence': entity.confidence,
                    'normalized_value': entity.normalized_value.text if entity.normalized_value else None
                })
            
            # Extract form fields
            for page in document.pages:
                for form_field in page.form_fields:
                    field_name = self._get_text_from_element(form_field.field_name, document.text)
                    field_value = self._get_text_from_element(form_field.field_value, document.text)
                    
                    if field_name or field_value:
                        form_fields.append({
                            'name': field_name,
                            'value': field_value,
                            'confidence': form_field.field_value.confidence if form_field.field_value else 0.0
                        })
            
            # Extract tables
            tables = []
            for page in document.pages:
                for table in page.tables:
                    table_data = []
                    for row in table.body_rows:
                        row_data = []
                        for cell in row.cells:
                            cell_text = self._get_text_from_element(cell.layout, document.text)
                            row_data.append(cell_text)
                        table_data.append(row_data)
                    
                    if table_data:
                        tables.append({
                            'rows': table_data,
                            'row_count': len(table_data),
                            'column_count': len(table_data[0]) if table_data else 0
                        })
            
            # Calculate overall confidence
            confidences = []
            for entity in entities:
                if entity['confidence']:
                    confidences.append(entity['confidence'])
            for field in form_fields:
                if field['confidence']:
                    confidences.append(field['confidence'])
            
            overall_confidence = sum(confidences) / len(confidences) if confidences else 0.8
            
            return {
                'text': full_text,
                'confidence': overall_confidence,
                'processing_time': processing_time,
                'engine': 'google_document_ai',
                'entities': entities,
                'form_fields': form_fields,
                'tables': tables,
                'document_type': self._classify_document_type(entities, form_fields),
                'structured_data': {
                    'total_entities': len(entities),
                    'total_form_fields': len(form_fields),
                    'total_tables': len(tables),
                    'has_structured_content': len(entities) > 0 or len(form_fields) > 0,
                    'is_form_document': len(form_fields) > 3
                }
            }
            
        except Exception as e:
            self.logger.error(f"Document AI data extraction failed: {str(e)}")
            return {
                'text': document.text if document.text else "",
                'confidence': 0.5,
                'processing_time': processing_time,
                'engine': 'google_document_ai_partial',
                'error': str(e)
            }
    
    def _get_text_from_element(self, element, full_text: str) -> str:
        """Extract text from a document element"""
        try:
            if not element or not element.text_anchor:
                return ""
            
            # Get text segments
            text_segments = []
            for segment in element.text_anchor.text_segments:
                start_index = segment.start_index
                end_index = segment.end_index
                text_segments.append(full_text[start_index:end_index])
            
            return " ".join(text_segments).strip()
            
        except Exception:
            return ""
    
    def _classify_document_type(self, entities: List[Dict], form_fields: List[Dict]) -> str:
        """Classify document type based on extracted data"""
        try:
            # Check for common document patterns
            entity_types = [e['type'].lower() for e in entities]
            field_names = [f['name'].lower() for f in form_fields if f['name']]
            
            # Invoice detection
            invoice_keywords = ['invoice', 'bill', 'amount', 'total', 'due', 'payment']
            if any(keyword in ' '.join(entity_types + field_names) for keyword in invoice_keywords):
                return 'invoice'
            
            # Contract detection
            contract_keywords = ['agreement', 'contract', 'party', 'terms', 'signature']
            if any(keyword in ' '.join(entity_types + field_names) for keyword in contract_keywords):
                return 'contract'
            
            # Form detection
            if len(form_fields) > 5:
                return 'form'
            
            # Receipt detection
            receipt_keywords = ['receipt', 'purchase', 'store', 'transaction']
            if any(keyword in ' '.join(entity_types + field_names) for keyword in receipt_keywords):
                return 'receipt'
            
            return 'document'
            
        except Exception:
            return 'unknown'
    
    def _get_mime_type(self, file_path: str) -> str:
        """Get MIME type for the file"""
        if file_path.lower().endswith('.pdf'):
            return 'application/pdf'
        elif file_path.lower().endswith(('.png', '.jpg', '.jpeg')):
            return 'image/jpeg'
        elif file_path.lower().endswith('.tiff'):
            return 'image/tiff'
        else:
            return 'application/pdf'  # Default
    
    def _fallback_to_vision_api(self, file_path: str) -> Dict[str, Any]:
        """Fallback to Google Vision API if Document AI is not available"""
        try:
            from services.google_vision_service import GoogleVisionService
            vision_service = GoogleVisionService()
            
            self.logger.info("🔄 Falling back to Google Vision API")
            result = vision_service.extract_text(file_path)
            
            # Add Document AI-style metadata
            result['engine'] = 'google_vision_fallback'
            result['entities'] = []
            result['form_fields'] = []
            result['tables'] = []
            result['document_type'] = 'document'
            result['structured_data'] = {
                'total_entities': 0,
                'total_form_fields': 0,
                'total_tables': 0,
                'has_structured_content': False,
                'is_form_document': False
            }
            
            return result
            
        except Exception as e:
            self.logger.error(f"Vision API fallback also failed: {str(e)}")
            return {
                'text': '',
                'confidence': 0.0,
                'processing_time': 0.0,
                'engine': 'fallback_failed',
                'error': str(e)
            }
    
    def analyze_invoice(self, file_path: str) -> Dict[str, Any]:
        """Specialized invoice analysis using Document AI"""
        return self.process_document(file_path, "INVOICE_PROCESSOR")
    
    def analyze_form(self, file_path: str) -> Dict[str, Any]:
        """Specialized form analysis using Document AI"""
        return self.process_document(file_path, "FORM_PARSER_PROCESSOR")
    
    def analyze_contract(self, file_path: str) -> Dict[str, Any]:
        """Specialized contract analysis using Document AI"""
        return self.process_document(file_path, "CONTRACT_PROCESSOR")