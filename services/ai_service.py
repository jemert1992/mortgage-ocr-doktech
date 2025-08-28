import os
import json
import logging
from typing import Dict, Any, List
from datetime import datetime

# the newest OpenAI model is "gpt-5" which was released August 7, 2025.
# do not change this unless explicitly requested by the user
from openai import OpenAI

from models import RequirementExtraction, db

class AIService:
    """AI-powered document analysis and requirement extraction"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.openai_client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
        self.model = "gpt-5"  # Latest model as of August 2025
        self.confidence_threshold = 0.8
    
    def analyze_document(self, document, ocr_result: Dict[str, Any]) -> Dict[str, Any]:
        """Comprehensive AI analysis of document"""
        try:
            text_content = ocr_result.get('text', '')
            
            if not text_content.strip():
                return {
                    'confidence': 0.0,
                    'analysis': {},
                    'requirements': [],
                    'error': 'No text content to analyze'
                }
            
            # Perform multiple AI analysis tasks
            classification = self._classify_document(text_content)
            requirements = self._extract_requirements(text_content, document)
            context_analysis = self._analyze_context(text_content)
            compliance_check = self._check_compliance(text_content)
            
            # Calculate overall confidence
            confidences = [
                classification.get('confidence', 0),
                requirements.get('confidence', 0),
                context_analysis.get('confidence', 0),
                compliance_check.get('confidence', 0)
            ]
            overall_confidence = sum(confidences) / len(confidences)
            
            analysis_result = {
                'confidence': overall_confidence,
                'analysis': {
                    'classification': classification,
                    'context': context_analysis,
                    'compliance': compliance_check
                },
                'requirements': requirements.get('requirements', []),
                'metadata': {
                    'analyzed_at': datetime.utcnow().isoformat(),
                    'model_used': self.model,
                    'text_length': len(text_content),
                    'analysis_time': None  # Will be filled by caller
                }
            }
            
            # Store requirements in database
            self._store_requirements(document, requirements.get('requirements', []))
            
            return analysis_result
            
        except Exception as e:
            self.logger.error(f"AI analysis failed for document {document.id}: {str(e)}")
            return {
                'confidence': 0.0,
                'analysis': {},
                'requirements': [],
                'error': str(e)
            }
    
    def _classify_document(self, text_content: str) -> Dict[str, Any]:
        """Classify document type and extract metadata"""
        try:
            prompt = f"""
            Analyze the following document text and classify it. Provide your response in JSON format:

            {{
                "document_type": "type of document (e.g., contract, invoice, report, form, etc.)",
                "category": "broader category (legal, financial, technical, administrative, etc.)",
                "industry": "relevant industry if identifiable",
                "language": "primary language",
                "formality_level": "formal/informal/mixed",
                "confidence": 0.95,
                "key_characteristics": ["list", "of", "key", "document", "features"],
                "summary": "brief summary of document content"
            }}

            Document text:
            {text_content[:4000]}...
            """
            
            response = self.openai_client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert document analyst. Analyze documents accurately and provide structured classification information in JSON format."
                    },
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"},
                max_tokens=1500
            )
            
            result = json.loads(response.choices[0].message.content)
            return result
            
        except Exception as e:
            self.logger.error(f"Document classification failed: {str(e)}")
            return {
                'document_type': 'unknown',
                'confidence': 0.0,
                'error': str(e)
            }
    
    def _extract_requirements(self, text_content: str, document) -> Dict[str, Any]:
        """Extract requirements and key information from document"""
        try:
            prompt = f"""
            Extract all requirements, obligations, key facts, and important information from this document.
            Focus on actionable items, compliance requirements, deadlines, conditions, and critical data points.
            
            Provide your response in JSON format:
            {{
                "requirements": [
                    {{
                        "type": "requirement_type (obligation, deadline, condition, fact, etc.)",
                        "text": "exact text of the requirement",
                        "context": "surrounding context that explains the requirement",
                        "importance": "high/medium/low",
                        "confidence": 0.95,
                        "category": "legal/financial/technical/operational/etc.",
                        "deadline": "if applicable, extracted deadline in ISO format or null",
                        "stakeholders": ["who is responsible or affected"],
                        "location": "approximate location in document (beginning/middle/end)"
                    }}
                ],
                "key_facts": [
                    {{
                        "fact": "important factual information",
                        "confidence": 0.90,
                        "category": "dates/amounts/names/locations/etc."
                    }}
                ],
                "overall_confidence": 0.85,
                "extraction_summary": "summary of what was extracted"
            }}

            Document text:
            {text_content}
            """
            
            response = self.openai_client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert at extracting requirements and key information from documents. Be thorough and accurate in your extractions."
                    },
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"},
                max_tokens=3000
            )
            
            result = json.loads(response.choices[0].message.content)
            return result
            
        except Exception as e:
            self.logger.error(f"Requirement extraction failed: {str(e)}")
            return {
                'requirements': [],
                'confidence': 0.0,
                'error': str(e)
            }
    
    def _analyze_context(self, text_content: str) -> Dict[str, Any]:
        """Analyze document context and relationships"""
        try:
            prompt = f"""
            Analyze the context and meaning of this document. Provide insights about:
            - Purpose and intent
            - Key relationships and dependencies
            - Implied information
            - Potential risks or concerns
            - Missing information that might be expected
            
            Respond in JSON format:
            {{
                "purpose": "main purpose of the document",
                "key_entities": ["important people, organizations, or things mentioned"],
                "relationships": ["key relationships described in the document"],
                "risks": ["potential risks or concerns identified"],
                "missing_info": ["information that seems to be missing or unclear"],
                "implications": ["broader implications of this document"],
                "confidence": 0.85,
                "context_summary": "overall context analysis"
            }}

            Document text (first 3000 chars):
            {text_content[:3000]}...
            """
            
            response = self.openai_client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert document analyst skilled at understanding context, implications, and relationships in documents."
                    },
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"},
                max_tokens=2000
            )
            
            result = json.loads(response.choices[0].message.content)
            return result
            
        except Exception as e:
            self.logger.error(f"Context analysis failed: {str(e)}")
            return {
                'confidence': 0.0,
                'error': str(e)
            }
    
    def _check_compliance(self, text_content: str) -> Dict[str, Any]:
        """Check for compliance issues and regulatory requirements"""
        try:
            prompt = f"""
            Analyze this document for compliance and regulatory considerations:
            - Legal compliance requirements
            - Industry standards that may apply
            - Data privacy concerns
            - Financial regulations
            - Potential compliance risks
            - Required disclosures or documentation
            
            Respond in JSON format:
            {{
                "compliance_areas": ["areas of compliance that apply"],
                "requirements": ["specific compliance requirements identified"],
                "risks": ["potential compliance risks"],
                "missing_disclosures": ["disclosures that may be required but missing"],
                "recommendations": ["compliance recommendations"],
                "severity": "low/medium/high",
                "confidence": 0.80,
                "compliance_summary": "overall compliance assessment"
            }}

            Document text (first 3000 chars):
            {text_content[:3000]}...
            """
            
            response = self.openai_client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a compliance expert analyzing documents for regulatory and legal requirements."
                    },
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"},
                max_tokens=2000
            )
            
            result = json.loads(response.choices[0].message.content)
            return result
            
        except Exception as e:
            self.logger.error(f"Compliance check failed: {str(e)}")
            return {
                'confidence': 0.0,
                'error': str(e)
            }
    
    def _store_requirements(self, document, requirements: List[Dict[str, Any]]):
        """Store extracted requirements in database"""
        try:
            for req in requirements:
                extraction = RequirementExtraction(
                    document_id=document.id,
                    requirement_type=req.get('type', 'unknown'),
                    requirement_text=req.get('text', ''),
                    context=req.get('context', ''),
                    confidence_score=req.get('confidence', 0.0),
                    extraction_method='ai',
                    page_number=None,  # Would need OCR integration for page mapping
                    bounding_box=None
                )
                
                db.session.add(extraction)
            
            db.session.commit()
            
        except Exception as e:
            self.logger.error(f"Failed to store requirements: {str(e)}")
            db.session.rollback()
    
    def validate_extraction(self, extraction_id: int, user_feedback: Dict[str, Any]) -> Dict[str, Any]:
        """Process human validation feedback for continuous improvement"""
        try:
            extraction = RequirementExtraction.query.get(extraction_id)
            if not extraction:
                return {'success': False, 'error': 'Extraction not found'}
            
            # Update extraction with validation
            extraction.is_validated = True
            extraction.validated_by = user_feedback.get('user_id')
            extraction.validated_at = datetime.utcnow()
            extraction.validation_notes = user_feedback.get('notes', '')
            
            # If user provided corrections, store them for retraining
            if user_feedback.get('corrected_text'):
                extraction.requirement_text = user_feedback['corrected_text']
            
            if user_feedback.get('corrected_type'):
                extraction.requirement_type = user_feedback['corrected_type']
            
            db.session.commit()
            
            # TODO: Store feedback for model retraining
            self._store_training_feedback(extraction, user_feedback)
            
            return {'success': True, 'message': 'Validation stored successfully'}
            
        except Exception as e:
            self.logger.error(f"Validation processing failed: {str(e)}")
            db.session.rollback()
            return {'success': False, 'error': str(e)}
    
    def _store_training_feedback(self, extraction, feedback):
        """Store feedback for future model improvement"""
        # This would typically go to a specialized training data store
        # For now, just log it
        self.logger.info(f"Training feedback for extraction {extraction.id}: {feedback}")
    
    def get_confidence_explanation(self, confidence_score: float) -> str:
        """Provide human-readable explanation of confidence score"""
        if confidence_score >= 0.9:
            return "Very High - AI is very confident in this analysis"
        elif confidence_score >= 0.8:
            return "High - AI is confident, minor validation recommended"
        elif confidence_score >= 0.7:
            return "Medium - AI is moderately confident, validation recommended"
        elif confidence_score >= 0.5:
            return "Low - AI has low confidence, human review required"
        else:
            return "Very Low - AI analysis may be unreliable, full human review needed"
