import json
import logging
import re
from typing import Dict, Any, List, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass

from models import RequirementExtraction, Document, db
from services.ai_service import AIService

@dataclass
class ExtractionRule:
    name: str
    pattern: str
    requirement_type: str
    confidence: float
    context_window: int = 100

class RequirementExtractionService:
    """Advanced requirement extraction with rule-based and AI-powered methods"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.ai_service = AIService()
        
        # Define rule-based extraction patterns
        self.extraction_rules = [
            # Financial requirements
            ExtractionRule("payment_due", r"(?:payment|amount|sum).*(?:due|owed|payable).*?(\$[\d,]+\.?\d*)", "financial_obligation", 0.8),
            ExtractionRule("interest_rate", r"(?:interest|rate).*?(\d+\.?\d*%)", "financial_term", 0.9),
            ExtractionRule("penalty_fee", r"(?:penalty|fee|fine).*?(\$[\d,]+\.?\d*)", "penalty", 0.8),
            
            # Date requirements
            ExtractionRule("deadline", r"(?:by|before|due|deadline|expire).*?(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})", "deadline", 0.9),
            ExtractionRule("expiration", r"(?:expir|valid until).*?(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})", "expiration", 0.8),
            
            # Legal requirements
            ExtractionRule("obligation", r"(?:shall|must|required to|obligated to|responsible for)([^.]{1,200})", "obligation", 0.7),
            ExtractionRule("prohibition", r"(?:shall not|must not|prohibited|forbidden)([^.]{1,200})", "prohibition", 0.8),
            ExtractionRule("condition", r"(?:if|provided that|on condition|subject to)([^.]{1,200})", "condition", 0.6),
            
            # Document requirements
            ExtractionRule("signature_required", r"(?:signature|sign|execute).*?(?:required|necessary)", "signature_requirement", 0.9),
            ExtractionRule("witness_required", r"(?:witness|notarize).*?(?:required|necessary)", "witness_requirement", 0.8),
            
            # Contact information
            ExtractionRule("contact_info", r"(?:contact|reach|call).*?(\d{3}[-.]?\d{3}[-.]?\d{4})", "contact_requirement", 0.7),
            ExtractionRule("email_contact", r"(?:email|contact).*?([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", "contact_requirement", 0.8),
        ]
    
    def extract_requirements(self, document: Document, text_content: str, method: str = 'hybrid') -> Dict[str, Any]:
        """Extract requirements using specified method"""
        try:
            results = {
                'requirements': [],
                'confidence': 0.0,
                'method': method,
                'extracted_at': datetime.utcnow().isoformat()
            }
            
            if method == 'rule_based':
                results = self._rule_based_extraction(text_content)
            elif method == 'ai_only':
                results = self._ai_extraction(text_content, document)
            elif method == 'hybrid':
                results = self._hybrid_extraction(text_content, document)
            else:
                raise ValueError(f"Unknown extraction method: {method}")
            
            # Store extracted requirements
            self._store_extracted_requirements(document, results['requirements'], method)
            
            return results
            
        except Exception as e:
            self.logger.error(f"Requirement extraction failed for document {document.id}: {str(e)}")
            return {
                'requirements': [],
                'confidence': 0.0,
                'method': method,
                'error': str(e)
            }
    
    def _rule_based_extraction(self, text_content: str) -> Dict[str, Any]:
        """Extract requirements using rule-based patterns"""
        requirements = []
        
        for rule in self.extraction_rules:
            matches = re.finditer(rule.pattern, text_content, re.IGNORECASE)
            
            for match in matches:
                # Extract context around the match
                start_pos = max(0, match.start() - rule.context_window)
                end_pos = min(len(text_content), match.end() + rule.context_window)
                context = text_content[start_pos:end_pos].strip()
                
                requirement = {
                    'type': rule.requirement_type,
                    'text': match.group(1) if match.groups() else match.group(0),
                    'context': context,
                    'confidence': rule.confidence,
                    'extraction_method': 'rule_based',
                    'rule_name': rule.name,
                    'position': {
                        'start': match.start(),
                        'end': match.end()
                    }
                }
                
                requirements.append(requirement)
        
        # Calculate overall confidence
        confidences = [req['confidence'] for req in requirements]
        overall_confidence = sum(confidences) / len(confidences) if confidences else 0.0
        
        return {
            'requirements': requirements,
            'confidence': overall_confidence,
            'method': 'rule_based',
            'rules_matched': len(set([req['rule_name'] for req in requirements]))
        }
    
    def _ai_extraction(self, text_content: str, document: Document) -> Dict[str, Any]:
        """Extract requirements using AI only"""
        try:
            # Use specialized AI prompt for requirement extraction
            prompt = self._build_extraction_prompt(text_content, document)
            
            response = self.ai_service.openai_client.chat.completions.create(
                model=self.ai_service.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert legal and business analyst specialized in extracting precise requirements, obligations, and key facts from documents. Be thorough and accurate."
                    },
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"},
                max_tokens=4000
            )
            
            result = json.loads(response.choices[0].message.content)
            
            return {
                'requirements': result.get('requirements', []),
                'confidence': result.get('overall_confidence', 0.0),
                'method': 'ai_only',
                'ai_metadata': {
                    'model': self.ai_service.model,
                    'tokens_used': response.usage.total_tokens if response.usage else 0
                }
            }
            
        except Exception as e:
            self.logger.error(f"AI extraction failed: {str(e)}")
            return {
                'requirements': [],
                'confidence': 0.0,
                'method': 'ai_only',
                'error': str(e)
            }
    
    def _hybrid_extraction(self, text_content: str, document: Document) -> Dict[str, Any]:
        """Combine rule-based and AI extraction methods"""
        # Get results from both methods
        rule_results = self._rule_based_extraction(text_content)
        ai_results = self._ai_extraction(text_content, document)
        
        # Combine and deduplicate requirements
        combined_requirements = []
        
        # Add rule-based requirements
        for req in rule_results['requirements']:
            req['source'] = 'rule_based'
            combined_requirements.append(req)
        
        # Add AI requirements, avoiding duplicates
        for ai_req in ai_results['requirements']:
            ai_req['source'] = 'ai'
            
            # Check for similarity with existing requirements
            if not self._is_duplicate_requirement(ai_req, combined_requirements):
                combined_requirements.append(ai_req)
            else:
                # Enhance existing requirement with AI insights
                self._enhance_existing_requirement(ai_req, combined_requirements)
        
        # Calculate hybrid confidence
        rule_confidence = rule_results['confidence']
        ai_confidence = ai_results['confidence']
        
        # Weight AI more heavily but consider rule-based as validation
        hybrid_confidence = (ai_confidence * 0.7) + (rule_confidence * 0.3)
        
        return {
            'requirements': combined_requirements,
            'confidence': hybrid_confidence,
            'method': 'hybrid',
            'component_results': {
                'rule_based': rule_results,
                'ai': ai_results
            }
        }
    
    def _build_extraction_prompt(self, text_content: str, document: Document) -> str:
        """Build specialized prompt for requirement extraction"""
        document_context = f"Document: {document.original_filename}"
        
        if hasattr(document, 'dna') and document.dna:
            document_context += f"\nDocument Type: {document.dna.document_type or 'Unknown'}"
        
        prompt = f"""
        {document_context}
        
        Extract ALL requirements, obligations, deadlines, conditions, and key facts from this document.
        Focus on actionable items and compliance requirements.
        
        For each requirement found, provide:
        - type: specific category (obligation, deadline, condition, financial_requirement, etc.)
        - text: the exact requirement text
        - context: surrounding context that explains the requirement
        - confidence: your confidence in this extraction (0.0-1.0)
        - importance: high/medium/low
        - stakeholders: who is responsible or affected
        - deadline: if applicable, extracted date in YYYY-MM-DD format or null
        - category: legal/financial/technical/operational/compliance/etc.
        
        Respond in JSON format:
        {{
            "requirements": [
                {{
                    "type": "requirement_type",
                    "text": "exact requirement text",
                    "context": "surrounding context",
                    "confidence": 0.95,
                    "importance": "high",
                    "stakeholders": ["responsible parties"],
                    "deadline": "2025-12-31 or null",
                    "category": "legal",
                    "implications": "what this means in practice"
                }}
            ],
            "overall_confidence": 0.85,
            "extraction_notes": "any important notes about the extraction"
        }}
        
        Document text:
        {text_content}
        """
        
        return prompt
    
    def _is_duplicate_requirement(self, new_req: Dict, existing_reqs: List[Dict]) -> bool:
        """Check if a requirement is duplicate of existing ones"""
        new_text = new_req.get('text', '').lower().strip()
        
        for existing in existing_reqs:
            existing_text = existing.get('text', '').lower().strip()
            
            # Simple text similarity check
            if self._calculate_similarity(new_text, existing_text) > 0.8:
                return True
        
        return False
    
    def _calculate_similarity(self, text1: str, text2: str) -> float:
        """Calculate simple similarity score between two texts"""
        if not text1 or not text2:
            return 0.0
        
        # Simple word-based similarity
        words1 = set(text1.split())
        words2 = set(text2.split())
        
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        return len(intersection) / len(union) if union else 0.0
    
    def _enhance_existing_requirement(self, ai_req: Dict, existing_reqs: List[Dict]):
        """Enhance existing requirement with AI insights"""
        ai_text = ai_req.get('text', '').lower().strip()
        
        for existing in existing_reqs:
            existing_text = existing.get('text', '').lower().strip()
            
            if self._calculate_similarity(ai_text, existing_text) > 0.8:
                # Enhance with AI insights
                if 'ai_enhancements' not in existing:
                    existing['ai_enhancements'] = {}
                
                existing['ai_enhancements'].update({
                    'ai_confidence': ai_req.get('confidence', 0.0),
                    'ai_context': ai_req.get('context', ''),
                    'ai_implications': ai_req.get('implications', '')
                })
                
                # Update confidence to average of both methods
                original_confidence = existing.get('confidence', 0.0)
                ai_confidence = ai_req.get('confidence', 0.0)
                existing['confidence'] = (original_confidence + ai_confidence) / 2
                
                break
    
    def _store_extracted_requirements(self, document: Document, requirements: List[Dict], method: str):
        """Store extracted requirements in database"""
        try:
            for req_data in requirements:
                # Check if similar requirement already exists
                existing = RequirementExtraction.query.filter_by(
                    document_id=document.id,
                    requirement_type=req_data.get('type', 'unknown')
                ).filter(
                    RequirementExtraction.requirement_text.ilike(f"%{req_data.get('text', '')[:50]}%")
                ).first()
                
                if existing:
                    # Update existing requirement with new information
                    existing.confidence_score = max(existing.confidence_score, req_data.get('confidence', 0.0))
                    existing.extraction_method = f"{existing.extraction_method},{method}" if method not in existing.extraction_method else existing.extraction_method
                    existing.context = req_data.get('context', existing.context)
                else:
                    # Create new requirement
                    requirement = RequirementExtraction(
                        document_id=document.id,
                        requirement_type=req_data.get('type', 'unknown'),
                        requirement_text=req_data.get('text', ''),
                        context=req_data.get('context', ''),
                        confidence_score=req_data.get('confidence', 0.0),
                        extraction_method=method,
                        page_number=None,  # Would need page mapping from OCR
                        bounding_box=json.dumps(req_data.get('position', {})) if req_data.get('position') else None
                    )
                    
                    db.session.add(requirement)
            
            db.session.commit()
            self.logger.info(f"Stored {len(requirements)} requirements for document {document.id}")
            
        except Exception as e:
            self.logger.error(f"Failed to store extracted requirements: {str(e)}")
            db.session.rollback()
            raise
    
    def get_document_requirements(self, document_id: int, validated_only: bool = False) -> List[RequirementExtraction]:
        """Get all requirements for a document"""
        query = RequirementExtraction.query.filter_by(document_id=document_id)
        
        if validated_only:
            query = query.filter_by(is_validated=True)
        
        return query.order_by(RequirementExtraction.confidence_score.desc()).all()
    
    def update_requirement_validation(self, requirement_id: int, is_valid: bool, user_id: int, notes: str = "") -> bool:
        """Update requirement validation status"""
        try:
            requirement = RequirementExtraction.query.get(requirement_id)
            if not requirement:
                return False
            
            requirement.is_validated = True
            requirement.validated_by = user_id
            requirement.validated_at = datetime.utcnow()
            requirement.validation_notes = notes
            
            # If marked as invalid, could adjust confidence or flag for review
            if not is_valid:
                requirement.confidence_score *= 0.5  # Reduce confidence for invalid extractions
            
            db.session.commit()
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to update requirement validation: {str(e)}")
            db.session.rollback()
            return False
