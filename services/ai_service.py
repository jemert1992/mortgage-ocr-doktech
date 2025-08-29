import os
import json
import logging
from typing import Dict, Any, List
from datetime import datetime

# the newest OpenAI model is "gpt-5" which was released August 7, 2025.
# do not change this unless explicitly requested by the user
from openai import OpenAI

from models import RequirementExtraction, db
from services.gemini_service import GeminiService
from services.natural_language_service import NaturalLanguageService
from services.translation_service import TranslationService
from services.google_vision_service import GoogleVisionService
from app import app

class AIService:
    """AI-powered document analysis and requirement extraction"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.openai_client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
        self.gemini_service = GeminiService()
        self.natural_language_service = NaturalLanguageService()
        self.translation_service = TranslationService()
        self.vision_service = GoogleVisionService()
        self.model = "gpt-5"  # Latest model as of August 2025
        self.confidence_threshold = 0.8
    
    def analyze_document(self, document, ocr_result: Dict[str, Any]) -> Dict[str, Any]:
        """Comprehensive AI analysis of document using both OpenAI and Gemini"""
        try:
            text_content = ocr_result.get('text', '')
            
            if not text_content.strip():
                return {
                    'confidence': 0.0,
                    'analysis': {},
                    'requirements': [],
                    'error': 'No text content to analyze'
                }
            
            # Update progress with detailed AI analysis stage
            with app.app_context():
                document.progress_stage = 'ai_analysis'
                document.progress_percentage = 85
                document.progress_message = '🤖 Starting advanced AI analysis with Gemini and GPT-5...'
                db.session.commit()
            
            # Perform OpenAI analysis (original pipeline)
            classification = self._classify_document(text_content)
            openai_requirements = self._extract_requirements(text_content, document)
            context_analysis = self._analyze_context(text_content)
            compliance_check = self._check_compliance(text_content)
            
            # Update progress for Gemini analysis
            with app.app_context():
                document.progress_stage = 'ai_analysis'
                document.progress_percentage = 88
                document.progress_message = '🧠 Applying Gemini\'s superior intelligence for advanced document understanding...'
                db.session.commit()
            
            # Perform Gemini advanced analysis
            gemini_classification = self.gemini_service.classify_document_advanced(text_content)
            gemini_requirements = self.gemini_service.extract_requirements_intelligent(
                text_content, 
                document_context=f"Document: {document.original_filename}, Type: {classification.get('type', 'Unknown')}"
            )
            
            # Update progress for Google Cloud Natural Language analysis
            with app.app_context():
                document.progress_stage = 'ai_analysis'
                document.progress_percentage = 92
                document.progress_message = '🌐 Performing advanced Natural Language analysis and multi-language processing...'
                db.session.commit()
            
            # Perform Google Cloud Natural Language analysis
            nl_analysis = self.natural_language_service.comprehensive_analysis(text_content)
            
            # Detect language and translate if needed
            language_analysis = self.translation_service.analyze_document_language_profile(text_content)
            translated_content = None
            if language_analysis.get('translation_recommended', False):
                translation_result = self.translation_service.translate_text(text_content, 'en')
                translated_content = translation_result.get('translated_text')
            
            # Combine and synthesize results from all AI systems
            combined_analysis = self._synthesize_ai_results(
                openai_results={
                    'classification': classification,
                    'requirements': openai_requirements,
                    'context': context_analysis,
                    'compliance': compliance_check
                },
                gemini_results={
                    'classification': gemini_classification,
                    'requirements': gemini_requirements
                },
                natural_language_results=nl_analysis,
                language_analysis=language_analysis,
                translated_content=translated_content,
                text_content=text_content
            )
            
            # Final progress update
            with app.app_context():
                document.progress_stage = 'ai_analysis'
                document.progress_percentage = 95
                document.progress_message = '✨ Finalizing enhanced AI analysis with dual-AI intelligence...'
                db.session.commit()
            
            # Store enhanced requirements in database
            all_requirements = combined_analysis.get('requirements', [])
            self._store_requirements(document, all_requirements)
            
            return combined_analysis
            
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
    
    def _synthesize_ai_results(self, openai_results: Dict[str, Any], gemini_results: Dict[str, Any], 
                              natural_language_results: Dict[str, Any], language_analysis: Dict[str, Any], 
                              translated_content: str, text_content: str) -> Dict[str, Any]:
        """Synthesize results from both OpenAI GPT-5 and Gemini for superior analysis"""
        try:
            # Extract requirements from both systems
            openai_reqs = openai_results.get('requirements', {}).get('requirements', [])
            gemini_reqs = gemini_results.get('requirements', {}).get('requirements', [])
            
            # Combine and deduplicate requirements intelligently
            combined_requirements = self._merge_requirements(openai_reqs, gemini_reqs)
            
            # Synthesize classifications with preference for Gemini's advanced understanding
            combined_classification = self._merge_classifications(
                openai_results.get('classification', {}),
                gemini_results.get('classification', {})
            )
            
            # Calculate enhanced confidence based on dual-AI agreement
            confidence_scores = []
            
            # Base confidence on OpenAI results
            for key in ['classification', 'requirements', 'context', 'compliance']:
                if key in openai_results and 'confidence' in openai_results[key]:
                    confidence_scores.append(openai_results[key]['confidence'])
            
            # Boost confidence if Gemini agrees
            gemini_confidence = gemini_results.get('classification', {}).get('confidence', 0)
            if gemini_confidence > 0:
                confidence_scores.append(gemini_confidence)
            
            overall_confidence = sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0.8
            
            # Boost confidence with Natural Language analysis
            nl_confidence = natural_language_results.get('confidence', 0)
            if nl_confidence > 0:
                confidence_scores.append(nl_confidence)
                overall_confidence = sum(confidence_scores) / len(confidence_scores)
            
            # If all AI systems agree on key points, boost confidence significantly
            if self._check_ai_agreement(openai_results, gemini_results):
                overall_confidence = min(0.98, overall_confidence * 1.15)  # Cap at 98%
            
            return {
                'confidence': overall_confidence,
                'analysis': {
                    'classification': combined_classification,
                    'context': openai_results.get('context', {}),
                    'compliance': openai_results.get('compliance', {}),
                    'gemini_insights': {
                        'classification': gemini_results.get('classification', {}),
                        'advanced_analysis': True
                    },
                    'natural_language': {
                        'sentiment': natural_language_results.get('sentiment', {}),
                        'entities': natural_language_results.get('entities', {}),
                        'key_phrases': natural_language_results.get('syntax', {}).get('key_phrases', []),
                        'document_category': natural_language_results.get('classification', {}).get('primary_category', 'Unknown')
                    },
                    'language_profile': language_analysis,
                    'multilingual_support': {
                        'original_language': language_analysis.get('primary_language', 'unknown'),
                        'translation_available': translated_content is not None,
                        'translated_content': translated_content
                    }
                },
                'requirements': combined_requirements,
                'metadata': {
                    'analyzed_at': datetime.utcnow().isoformat(),
                    'models_used': ['gpt-5', 'gemini-2.0-flash-thinking-exp', 'google-natural-language'],
                    'text_length': len(text_content),
                    'dual_ai_analysis': True,
                    'enhanced_intelligence': True,
                    'multilingual_processing': True,
                    'google_cloud_enhanced': True
                }
            }
            
        except Exception as e:
            self.logger.error(f"AI synthesis failed: {str(e)}")
            # Fallback to OpenAI results
            return {
                'confidence': 0.8,
                'analysis': openai_results,
                'requirements': openai_results.get('requirements', {}).get('requirements', []),
                'metadata': {
                    'analyzed_at': datetime.utcnow().isoformat(),
                    'models_used': ['gpt-5'],
                    'fallback_mode': True,
                    'error': str(e)
                }
            }
    
    def _merge_requirements(self, openai_reqs: List[Dict], gemini_reqs: List[Dict]) -> List[Dict]:
        """Intelligently merge requirements from both AI systems"""
        # Use Gemini requirements as primary since they're more intelligent
        if isinstance(gemini_reqs, list) and gemini_reqs:
            primary_reqs = gemini_reqs
        else:
            primary_reqs = openai_reqs
            
        # Add any unique OpenAI requirements that Gemini might have missed
        if isinstance(openai_reqs, list):
            for openai_req in openai_reqs:
                if isinstance(openai_req, dict) and 'text' in openai_req:
                    # Check if this requirement is already covered by Gemini
                    req_text = openai_req['text'].lower()
                    is_duplicate = False
                    
                    for gemini_req in (primary_reqs if isinstance(primary_reqs, list) else []):
                        if isinstance(gemini_req, dict) and 'text' in gemini_req:
                            if self._requirements_similar(req_text, gemini_req['text'].lower()):
                                is_duplicate = True
                                break
                    
                    if not is_duplicate:
                        primary_reqs.append({
                            **openai_req,
                            'source': 'openai_supplement'
                        })
        
        return primary_reqs if isinstance(primary_reqs, list) else []
    
    def _merge_classifications(self, openai_class: Dict, gemini_class: Dict) -> Dict:
        """Merge classification results, preferring Gemini's advanced understanding"""
        if gemini_class and isinstance(gemini_class, dict):
            # Use Gemini as primary, supplement with OpenAI
            return {
                **openai_class,
                **gemini_class,
                'dual_ai_classified': True,
                'primary_source': 'gemini'
            }
        return openai_class
    
    def _check_ai_agreement(self, openai_results: Dict, gemini_results: Dict) -> bool:
        """Check if both AI systems agree on key document characteristics"""
        # Check document type agreement
        openai_type = openai_results.get('classification', {}).get('document_type', '').lower()
        gemini_type = gemini_results.get('classification', {}).get('PRIMARY_TYPE', '').lower()
        
        if openai_type and gemini_type:
            # Simple similarity check
            return openai_type in gemini_type or gemini_type in openai_type
        
        return False
    
    def _requirements_similar(self, req1: str, req2: str) -> bool:
        """Check if two requirements are similar (simple approach)"""
        # Simple similarity check - in production, you might use more sophisticated NLP
        words1 = set(req1.split())
        words2 = set(req2.split())
        
        if not words1 or not words2:
            return False
            
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        similarity = len(intersection) / len(union)
        return similarity > 0.6  # 60% word overlap threshold

    def get_confidence_explanation(self, confidence_score: float) -> str:
        """Provide human-readable explanation of confidence score"""
        if confidence_score >= 0.9:
            return "Very High - Dual AI systems are very confident in this analysis"
        elif confidence_score >= 0.8:
            return "High - AI systems are confident, minor validation recommended"
        elif confidence_score >= 0.7:
            return "Medium - AI systems are moderately confident, validation recommended"
        elif confidence_score >= 0.5:
            return "Low - AI systems have low confidence, human review required"
        else:
            return "Very Low - AI analysis may be unreliable, full human review needed"
