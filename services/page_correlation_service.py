"""
Page Correlation Service
Maps lender requirements to specific pages that fulfill them
"""

import re
import logging
from typing import Dict, List, Any, Set
from collections import defaultdict

class PageCorrelationService:
    """Service to find which pages fulfill specific lender requirements"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
        # Keywords that indicate fulfillment of common requirement types
        self.fulfillment_keywords = {
            'Document': [
                'promissory note', 'deed of trust', 'mortgage', 'title', 'appraisal',
                'insurance', 'loan agreement', 'contract', 'disclosure', 'statement'
            ],
            'Funding': [
                'wire instructions', 'account number', 'routing number', 'bank details',
                'funding amount', 'loan amount', 'principal', 'disbursement'
            ],
            'Closing': [
                'closing date', 'settlement', 'escrow', 'closing agent', 'notary',
                'recording', 'transfer', 'possession'
            ],
            'Delivery': [
                'return to', 'send to', 'mail to', 'deliver to', 'address', 'overnight',
                'fedex', 'ups', 'email to', 'fax to'
            ],
            'Verification': [
                'verification', 'confirm', 'verify', 'check', 'validate', 'review',
                'income verification', 'employment verification', 'asset verification'
            ],
            'General': [
                'required', 'must', 'shall', 'need', 'provide', 'submit', 'obtain'
            ]
        }
    
    def correlate_requirements_to_pages(self, document_text: str, requirements: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Find which pages in the document fulfill each requirement
        
        Args:
            document_text: Full document text with page markers
            requirements: List of extracted requirements
            
        Returns:
            Dict with correlation results
        """
        self.logger.info(f"🔗 Correlating {len(requirements)} requirements to pages")
        
        try:
            # Split document into pages
            pages = self._split_document_into_pages(document_text)
            
            # For each requirement, find fulfilling pages
            correlations = []
            page_usage = defaultdict(set)  # Track which requirements each page fulfills
            
            for req in requirements:
                fulfilling_pages = self._find_fulfilling_pages(req, pages)
                
                correlation = {
                    'requirement_id': req.get('id'),
                    'requirement_text': req.get('text', ''),
                    'requirement_type': req.get('requirement_type', 'General'),
                    'source_page': req.get('page_number'),
                    'fulfilling_pages': fulfilling_pages,
                    'fulfillment_score': self._calculate_fulfillment_score(req, fulfilling_pages, pages)
                }
                
                correlations.append(correlation)
                
                # Track page usage
                for page_num in fulfilling_pages:
                    page_usage[page_num].add(req.get('text', '')[:50])
            
            # Determine minimal page set
            minimal_pages = self._find_minimal_page_set(correlations)
            
            self.logger.info(f"✅ Correlation complete: {len(minimal_pages)} pages needed for all requirements")
            
            return {
                'success': True,
                'total_pages': len(pages),
                'correlations': correlations,
                'page_usage': dict(page_usage),
                'minimal_page_set': minimal_pages,
                'coverage_percentage': (len(minimal_pages) / len(pages)) * 100 if pages else 0
            }
            
        except Exception as e:
            self.logger.error(f"Page correlation failed: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'correlations': [],
                'minimal_page_set': []
            }
    
    def _split_document_into_pages(self, document_text: str) -> List[Dict[str, Any]]:
        """Split document into pages with metadata"""
        pages = []
        
        # Look for page markers
        page_pattern = r"=== PAGE (\d+) ==="
        page_splits = re.split(page_pattern, document_text)
        
        if len(page_splits) > 1:
            # Document has page markers
            for i in range(1, len(page_splits), 2):
                if i + 1 < len(page_splits):
                    page_num = int(page_splits[i])
                    page_text = page_splits[i + 1].strip()
                    
                    pages.append({
                        'page_number': page_num,
                        'text': page_text,
                        'word_count': len(page_text.split()),
                        'has_structured_data': self._has_structured_data(page_text)
                    })
        else:
            # Split by estimated page size
            chunk_size = 4000
            for i, start in enumerate(range(0, len(document_text), chunk_size)):
                page_text = document_text[start:start + chunk_size]
                if page_text.strip():
                    pages.append({
                        'page_number': i + 1,
                        'text': page_text,
                        'word_count': len(page_text.split()),
                        'has_structured_data': self._has_structured_data(page_text)
                    })
        
        return pages
    
    def _find_fulfilling_pages(self, requirement: Dict[str, Any], pages: List[Dict[str, Any]]) -> List[int]:
        """Find pages that fulfill a specific requirement"""
        fulfilling_pages = []
        req_text = requirement.get('text', '').lower()
        req_type = requirement.get('requirement_type', 'General')
        
        # Get relevant keywords for this requirement type
        keywords = self.fulfillment_keywords.get(req_type, [])
        
        # Extract key terms from the requirement itself
        req_keywords = self._extract_key_terms(req_text)
        all_keywords = keywords + req_keywords
        
        for page in pages:
            page_text_lower = page['text'].lower()
            
            # Calculate relevance score
            relevance_score = 0
            
            # Check for keyword matches
            for keyword in all_keywords:
                if keyword.lower() in page_text_lower:
                    relevance_score += 1
            
            # Check for specific phrases from requirement
            req_phrases = self._extract_phrases(req_text)
            for phrase in req_phrases:
                if phrase.lower() in page_text_lower:
                    relevance_score += 2  # Phrases are more valuable than individual keywords
            
            # Bonus for structured data (forms, tables, etc.)
            if page['has_structured_data']:
                relevance_score += 1
            
            # If relevance score is high enough, this page fulfills the requirement
            if relevance_score >= 2:  # Threshold for fulfillment
                fulfilling_pages.append(page['page_number'])
        
        return fulfilling_pages
    
    def _calculate_fulfillment_score(self, requirement: Dict[str, Any], fulfilling_pages: List[int], pages: List[Dict[str, Any]]) -> float:
        """Calculate how well the fulfilling pages satisfy the requirement"""
        if not fulfilling_pages:
            return 0.0
        
        # Base score for having fulfilling pages
        score = 0.7
        
        # Bonus for multiple pages (shows comprehensive coverage)
        if len(fulfilling_pages) > 1:
            score += 0.1
        
        # Bonus for structured data in fulfilling pages
        for page_num in fulfilling_pages:
            page = next((p for p in pages if p['page_number'] == page_num), None)
            if page and page['has_structured_data']:
                score += 0.1
                break
        
        # Cap at 1.0
        return min(score, 1.0)
    
    def _find_minimal_page_set(self, correlations: List[Dict[str, Any]]) -> List[int]:
        """Find the minimum set of pages that fulfill all requirements"""
        # Collect all fulfilling pages
        all_fulfilling_pages = set()
        for correlation in correlations:
            all_fulfilling_pages.update(correlation['fulfilling_pages'])
        
        # Sort by page number to maintain order
        return sorted(list(all_fulfilling_pages))
    
    def _has_structured_data(self, text: str) -> bool:
        """Check if page contains structured data like forms, tables, etc."""
        # Look for common structured data patterns
        patterns = [
            r'\b\w+:\s*[_\s]+',  # Form fields with underlines
            r'\|\s*\w+\s*\|',     # Table-like structures
            r'^\s*\d+\.\s',       # Numbered lists
            r'^\s*[A-Z]\.\s',     # Lettered lists
            r'\[\s*\]',           # Checkboxes
            r'Date:\s*[_\s]+',    # Date fields
            r'Amount:\s*[_\s]+',  # Amount fields
            r'Signature:\s*[_\s]+', # Signature lines
        ]
        
        for pattern in patterns:
            if re.search(pattern, text, re.MULTILINE):
                return True
        
        return False
    
    def _extract_key_terms(self, text: str) -> List[str]:
        """Extract key terms from requirement text"""
        # Remove common stop words and extract meaningful terms
        stop_words = {'the', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'a', 'an'}
        
        # Split into words and filter
        words = re.findall(r'\b\w+\b', text.lower())
        key_terms = [word for word in words if len(word) > 3 and word not in stop_words]
        
        return key_terms[:10]  # Limit to most relevant terms
    
    def _extract_phrases(self, text: str) -> List[str]:
        """Extract key phrases from requirement text"""
        # Look for important phrases (2-4 words)
        phrases = []
        
        # Split into sentences first
        sentences = re.split(r'[.!?;]', text)
        
        for sentence in sentences:
            # Extract noun phrases and important multi-word terms
            words = sentence.strip().split()
            
            # Look for 2-3 word phrases
            for i in range(len(words) - 1):
                if i + 2 < len(words):
                    phrase = ' '.join(words[i:i+3])
                    if len(phrase) > 8 and any(c.isalpha() for c in phrase):
                        phrases.append(phrase)
        
        return phrases[:5]  # Limit to most relevant phrases