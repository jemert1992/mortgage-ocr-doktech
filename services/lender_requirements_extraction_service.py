"""
Lender Requirements Extraction Service
Intelligently finds and extracts lender requirements from loan documents
"""

import os
import re
import logging
from typing import Dict, List, Any, Optional
from services.progress_service import ProgressService

class LenderRequirementsExtractionService:
    """Extracts lender requirements from the first 10 pages of documents"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.progress_service = ProgressService()
        
        # Common requirement section patterns
        self.requirement_patterns = [
            r"HOW TO CLOSE.*?LOAN",
            r"SHIPPING INSTRUCTIONS",
            r"REQUIREMENTS TO FUND",
            r"FUNDING REQUIREMENTS",
            r"CLOSING INSTRUCTIONS",
            r"FUNDING CHECKLIST",
            r"LENDER REQUIREMENTS",
            r"RETURN DELIVERY INSTRUCTIONS",
            r"OTHER REQUIREMENTS",
            r"TITLE COMPANY.*?NOTICE",
            r"FUNDING APPROVAL",
            r"CLOSING PACKAGE"
        ]
        
        # Common requirement item patterns
        self.item_patterns = [
            r"(\d+)\.?\s+(.+?)(?=\n\d+\.|\n[A-Z]|\Z)",  # Numbered items
            r"[-•]\s+(.+?)(?=\n[-•]|\n[A-Z]|\Z)",        # Bullet points
            r"☐\s+(.+?)(?=\n☐|\n[A-Z]|\Z)",              # Checkboxes
            r"✓\s+(.+?)(?=\n✓|\n[A-Z]|\Z)",              # Checkmarks
        ]
    
    def extract_requirements_from_first_10_pages(self, document_text: str, document_id: int) -> Dict[str, Any]:
        """Extract lender requirements from the first 10 pages"""
        
        self.logger.info(f"🔍 Extracting lender requirements from document {document_id}")
        
        try:
            # Split document into pages
            pages = self._split_into_pages(document_text)
            
            # Focus on first 10 pages
            first_10_pages = pages[:10]
            self.logger.info(f"📄 Analyzing first {len(first_10_pages)} pages for requirements")
            
            # Find requirement sections
            requirement_sections = []
            all_requirements = []
            
            for page_num, page_text in enumerate(first_10_pages, 1):
                sections = self._find_requirement_sections(page_text, page_num)
                requirement_sections.extend(sections)
                
                # Extract individual requirements from each section
                for section in sections:
                    requirements = self._extract_requirements_from_section(section)
                    all_requirements.extend(requirements)
            
            # Summary
            total_requirements = len(all_requirements)
            sections_found = len(requirement_sections)
            
            self.logger.info(f"✅ Found {sections_found} requirement sections with {total_requirements} total requirements")
            
            return {
                'success': True,
                'total_requirements': total_requirements,
                'sections_found': sections_found,
                'requirement_sections': requirement_sections,
                'all_requirements': all_requirements,
                'pages_analyzed': len(first_10_pages)
            }
            
        except Exception as e:
            self.logger.error(f"Failed to extract requirements: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'total_requirements': 0,
                'sections_found': 0
            }
    
    def _split_into_pages(self, document_text: str) -> List[str]:
        """Split document text into pages"""
        # Look for page markers
        page_markers = [
            r"=== PAGE \d+ ===",
            r"Page \d+",
            r"\f",  # Form feed character
        ]
        
        # Try to split by page markers
        for pattern in page_markers:
            if re.search(pattern, document_text):
                pages = re.split(pattern, document_text)
                # Remove empty pages
                pages = [page.strip() for page in pages if page.strip()]
                if len(pages) > 1:
                    return pages
        
        # If no page markers, split by large text chunks (approximate pages)
        # Average page is about 3000-5000 characters
        chunk_size = 4000
        pages = []
        for i in range(0, len(document_text), chunk_size):
            page = document_text[i:i + chunk_size]
            if page.strip():
                pages.append(page)
        
        return pages
    
    def _find_requirement_sections(self, page_text: str, page_num: int) -> List[Dict[str, Any]]:
        """Find sections that contain lender requirements"""
        sections = []
        
        for pattern in self.requirement_patterns:
            matches = re.finditer(pattern, page_text, re.IGNORECASE | re.MULTILINE)
            
            for match in matches:
                # Get surrounding context (next 500-1000 characters)
                start_pos = match.start()
                section_text = page_text[start_pos:start_pos + 1000]
                
                section = {
                    'title': match.group().strip(),
                    'page_number': page_num,
                    'text': section_text,
                    'start_position': start_pos,
                    'pattern_matched': pattern
                }
                
                sections.append(section)
                self.logger.info(f"📋 Found requirement section: '{section['title']}' on page {page_num}")
        
        return sections
    
    def _extract_requirements_from_section(self, section: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract individual requirements from a section"""
        requirements = []
        section_text = section['text']
        
        # Try different item patterns
        for pattern in self.item_patterns:
            matches = re.finditer(pattern, section_text, re.IGNORECASE | re.MULTILINE | re.DOTALL)
            
            for match in matches:
                requirement_text = match.group(1) if match.groups() else match.group()
                requirement_text = requirement_text.strip()
                
                # Skip very short or empty requirements
                if len(requirement_text) < 10:
                    continue
                
                # Clean up the requirement text
                requirement_text = re.sub(r'\s+', ' ', requirement_text)
                requirement_text = requirement_text[:200]  # Limit length
                
                requirement = {
                    'text': requirement_text,
                    'section_title': section['title'],
                    'page_number': section['page_number'],
                    'section_start': section['start_position'],
                    'requirement_type': self._classify_requirement(requirement_text)
                }
                
                requirements.append(requirement)
        
        # If no structured items found, look for key phrases
        if not requirements:
            requirements = self._extract_key_phrases(section)
        
        return requirements
    
    def _classify_requirement(self, requirement_text: str) -> str:
        """Classify the type of requirement"""
        text_lower = requirement_text.lower()
        
        if any(word in text_lower for word in ['note', 'mortgage', 'deed']):
            return 'Document'
        elif any(word in text_lower for word in ['fund', 'funding', 'money', 'cash']):
            return 'Funding'
        elif any(word in text_lower for word in ['close', 'closing', 'settlement']):
            return 'Closing'
        elif any(word in text_lower for word in ['return', 'send', 'mail', 'deliver']):
            return 'Delivery'
        elif any(word in text_lower for word in ['check', 'verification', 'verify']):
            return 'Verification'
        else:
            return 'General'
    
    def _extract_key_phrases(self, section: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract key phrases when no structured items are found"""
        requirements = []
        text = section['text']
        
        # Look for sentences with key requirement words
        key_words = [
            'must', 'required', 'need', 'send', 'provide', 'submit', 'obtain',
            'funding', 'closing', 'settlement', 'lender', 'title', 'deed'
        ]
        
        sentences = re.split(r'[.!?]+', text)
        
        for sentence in sentences:
            sentence = sentence.strip()
            if len(sentence) < 20:
                continue
                
            if any(word in sentence.lower() for word in key_words):
                requirement = {
                    'text': sentence[:200],
                    'section_title': section['title'],
                    'page_number': section['page_number'],
                    'section_start': section['start_position'],
                    'requirement_type': self._classify_requirement(sentence)
                }
                requirements.append(requirement)
        
        return requirements[:5]  # Limit to 5 key phrases per section