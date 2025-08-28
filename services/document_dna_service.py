import hashlib
import json
import logging
import re
from typing import Dict, Any, List, Optional
from datetime import datetime
from collections import Counter

from models import DocumentDNA, Document, db
from services.ai_service import AIService

class DocumentDNAService:
    """Document fingerprinting and DNA generation service"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.ai_service = AIService()
    
    def generate_dna(self, document: Document, ocr_result: Dict[str, Any], ai_result: Dict[str, Any]) -> DocumentDNA:
        """Generate comprehensive document DNA"""
        try:
            text_content = ocr_result.get('text', '')
            
            # Calculate content metrics
            content_metrics = self._calculate_content_metrics(text_content)
            
            # Generate content hashes
            content_hash = self._generate_content_hash(text_content)
            structure_hash = self._generate_structure_hash(ocr_result)
            
            # Extract key fields
            key_fields = self._extract_key_fields(text_content, ai_result)
            
            # Analyze document quality and completeness
            quality_metrics = self._analyze_quality(ocr_result, ai_result)
            
            # Create or update DNA record
            dna = DocumentDNA.query.filter_by(document_id=document.id).first()
            if not dna:
                dna = DocumentDNA(document_id=document.id)
            
            # Update DNA with calculated values
            dna.page_count = ocr_result.get('page_count', 1)
            dna.word_count = content_metrics['word_count']
            dna.character_count = content_metrics['character_count']
            dna.language = content_metrics['language']
            
            dna.content_hash = content_hash
            dna.structure_hash = structure_hash
            
            dna.document_type = ai_result.get('analysis', {}).get('classification', {}).get('document_type', 'unknown')
            dna.classification_confidence = ai_result.get('analysis', {}).get('classification', {}).get('confidence', 0.0)
            
            dna.completeness_score = quality_metrics['completeness_score']
            dna.quality_score = quality_metrics['quality_score']
            dna.anomaly_score = quality_metrics['anomaly_score']
            
            dna.set_key_fields(key_fields)
            
            db.session.add(dna)
            db.session.commit()
            
            self.logger.info(f"Generated DNA for document {document.id}")
            return dna
            
        except Exception as e:
            self.logger.error(f"DNA generation failed for document {document.id}: {str(e)}")
            raise
    
    def _calculate_content_metrics(self, text_content: str) -> Dict[str, Any]:
        """Calculate basic content metrics"""
        if not text_content:
            return {
                'word_count': 0,
                'character_count': 0,
                'language': 'unknown',
                'sentence_count': 0,
                'paragraph_count': 0
            }
        
        # Basic counts
        word_count = len(text_content.split())
        character_count = len(text_content)
        sentence_count = len(re.findall(r'[.!?]+', text_content))
        paragraph_count = len([p for p in text_content.split('\n\n') if p.strip()])
        
        # Simple language detection based on common words
        language = self._detect_language(text_content)
        
        return {
            'word_count': word_count,
            'character_count': character_count,
            'language': language,
            'sentence_count': sentence_count,
            'paragraph_count': paragraph_count
        }
    
    def _detect_language(self, text_content: str) -> str:
        """Simple language detection based on common words"""
        # This is a basic implementation. In production, use proper language detection library
        english_words = ['the', 'and', 'is', 'in', 'to', 'of', 'a', 'that', 'it', 'with', 'for', 'as', 'was', 'on', 'are']
        spanish_words = ['el', 'de', 'que', 'y', 'en', 'un', 'es', 'se', 'no', 'te', 'lo', 'le', 'da', 'su', 'por']
        french_words = ['le', 'de', 'et', 'à', 'un', 'il', 'être', 'et', 'en', 'avoir', 'que', 'pour', 'dans', 'ce', 'son']
        
        text_lower = text_content.lower()
        words = text_lower.split()
        
        if len(words) < 10:
            return 'unknown'
        
        english_count = sum(1 for word in words if word in english_words)
        spanish_count = sum(1 for word in words if word in spanish_words)
        french_count = sum(1 for word in words if word in french_words)
        
        total_words = len(words)
        
        if english_count / total_words > 0.05:
            return 'en'
        elif spanish_count / total_words > 0.05:
            return 'es'
        elif french_count / total_words > 0.05:
            return 'fr'
        else:
            return 'unknown'
    
    def _generate_content_hash(self, text_content: str) -> str:
        """Generate hash of document content"""
        # Normalize text for consistent hashing
        normalized = re.sub(r'\s+', ' ', text_content.strip().lower())
        return hashlib.sha256(normalized.encode('utf-8')).hexdigest()
    
    def _generate_structure_hash(self, ocr_result: Dict[str, Any]) -> str:
        """Generate hash based on document structure"""
        # Extract structural elements
        structure_elements = []
        
        # Page count
        structure_elements.append(f"pages:{ocr_result.get('page_count', 1)}")
        
        # Word positions and blocks (if available)
        if 'pages' in ocr_result:
            for page in ocr_result['pages']:
                if 'blocks' in page:
                    structure_elements.append(f"blocks:{len(page['blocks'])}")
                if 'words' in page:
                    structure_elements.append(f"words:{len(page['words'])}")
        
        # OCR confidence patterns
        if 'confidence' in ocr_result:
            conf_range = "high" if ocr_result['confidence'] > 0.8 else "medium" if ocr_result['confidence'] > 0.5 else "low"
            structure_elements.append(f"confidence:{conf_range}")
        
        structure_string = '|'.join(structure_elements)
        return hashlib.md5(structure_string.encode('utf-8')).hexdigest()
    
    def _extract_key_fields(self, text_content: str, ai_result: Dict[str, Any]) -> Dict[str, Any]:
        """Extract key fields and metadata from document"""
        key_fields = {}
        
        # Extract from AI analysis
        if 'analysis' in ai_result:
            classification = ai_result['analysis'].get('classification', {})
            key_fields.update({
                'document_type': classification.get('document_type', 'unknown'),
                'category': classification.get('category', 'unknown'),
                'industry': classification.get('industry', 'unknown')
            })
        
        # Extract dates using regex
        date_patterns = [
            r'\d{1,2}[\/\-]\d{1,2}[\/\-]\d{4}',  # MM/DD/YYYY or MM-DD-YYYY
            r'\d{4}[\/\-]\d{1,2}[\/\-]\d{1,2}',  # YYYY/MM/DD or YYYY-MM-DD
            r'(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4}'
        ]
        
        dates_found = []
        for pattern in date_patterns:
            dates_found.extend(re.findall(pattern, text_content, re.IGNORECASE))
        
        if dates_found:
            key_fields['dates_found'] = list(set(dates_found))
        
        # Extract monetary amounts
        money_pattern = r'\$\d{1,3}(?:,\d{3})*(?:\.\d{2})?'
        amounts = re.findall(money_pattern, text_content)
        if amounts:
            key_fields['monetary_amounts'] = list(set(amounts))
        
        # Extract email addresses
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = re.findall(email_pattern, text_content)
        if emails:
            key_fields['email_addresses'] = list(set(emails))
        
        # Extract phone numbers
        phone_pattern = r'(?:\+?1[-.\s]?)?\(?(?:[0-9]{3})\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}'
        phones = re.findall(phone_pattern, text_content)
        if phones:
            key_fields['phone_numbers'] = list(set(phones))
        
        # Extract names (capitalized words)
        name_pattern = r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b'
        potential_names = re.findall(name_pattern, text_content)
        # Filter out common words and keep likely names
        common_words = {'The', 'This', 'That', 'And', 'Or', 'But', 'For', 'To', 'From', 'In', 'On', 'At', 'By'}
        likely_names = [name for name in potential_names if name not in common_words and len(name.split()) <= 3]
        
        # Count occurrences and keep most frequent (likely actual names)
        name_counts = Counter(likely_names)
        frequent_names = [name for name, count in name_counts.most_common(10) if count > 1 or len(name.split()) > 1]
        
        if frequent_names:
            key_fields['potential_names'] = frequent_names
        
        # Extract addresses (basic pattern)
        address_pattern = r'\d+\s+[A-Za-z\s]+(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Court|Ct|Place|Pl)'
        addresses = re.findall(address_pattern, text_content, re.IGNORECASE)
        if addresses:
            key_fields['addresses'] = list(set(addresses))
        
        return key_fields
    
    def _analyze_quality(self, ocr_result: Dict[str, Any], ai_result: Dict[str, Any]) -> Dict[str, float]:
        """Analyze document quality and completeness"""
        
        # OCR quality indicators
        ocr_confidence = ocr_result.get('confidence', 0.0)
        
        # AI confidence
        ai_confidence = ai_result.get('confidence', 0.0)
        
        # Text quality indicators
        text_content = ocr_result.get('text', '')
        quality_indicators = self._calculate_text_quality_indicators(text_content)
        
        # Completeness indicators
        completeness_indicators = self._calculate_completeness_indicators(text_content, ai_result)
        
        # Anomaly detection
        anomaly_indicators = self._detect_anomalies(ocr_result, ai_result)
        
        # Calculate composite scores
        quality_score = (
            ocr_confidence * 0.3 +
            ai_confidence * 0.2 +
            quality_indicators * 0.3 +
            (1 - anomaly_indicators) * 0.2
        )
        
        completeness_score = completeness_indicators
        
        anomaly_score = anomaly_indicators
        
        return {
            'quality_score': max(0.0, min(1.0, quality_score)),
            'completeness_score': max(0.0, min(1.0, completeness_score)),
            'anomaly_score': max(0.0, min(1.0, anomaly_score))
        }
    
    def _calculate_text_quality_indicators(self, text_content: str) -> float:
        """Calculate text quality indicators"""
        if not text_content:
            return 0.0
        
        indicators = []
        
        # Character distribution
        total_chars = len(text_content)
        if total_chars > 0:
            alpha_ratio = sum(1 for c in text_content if c.isalpha()) / total_chars
            digit_ratio = sum(1 for c in text_content if c.isdigit()) / total_chars
            space_ratio = sum(1 for c in text_content if c.isspace()) / total_chars
            
            # Good documents have reasonable character distribution
            indicators.append(1.0 if 0.5 <= alpha_ratio <= 0.9 else alpha_ratio)
            indicators.append(1.0 if space_ratio <= 0.3 else 0.5)
        
        # Word length distribution
        words = text_content.split()
        if words:
            avg_word_length = sum(len(word) for word in words) / len(words)
            indicators.append(1.0 if 3 <= avg_word_length <= 8 else 0.5)
        
        # Sentence structure (basic check)
        sentences = re.split(r'[.!?]+', text_content)
        valid_sentences = [s.strip() for s in sentences if len(s.strip()) > 10]
        if sentences:
            sentence_quality = len(valid_sentences) / len(sentences)
            indicators.append(sentence_quality)
        
        return sum(indicators) / len(indicators) if indicators else 0.0
    
    def _calculate_completeness_indicators(self, text_content: str, ai_result: Dict[str, Any]) -> float:
        """Calculate document completeness indicators"""
        indicators = []
        
        # Minimum length check
        indicators.append(1.0 if len(text_content) > 100 else len(text_content) / 100.0)
        
        # Presence of key document elements
        key_elements = [
            r'date',  # Some form of date
            r'\d',    # Numbers
            r'[.!?]', # Sentence endings
            r'[A-Z]'  # Capital letters
        ]
        
        for element in key_elements:
            if re.search(element, text_content, re.IGNORECASE):
                indicators.append(1.0)
            else:
                indicators.append(0.0)
        
        # AI-identified completeness
        if 'analysis' in ai_result:
            context_analysis = ai_result['analysis'].get('context', {})
            missing_info = context_analysis.get('missing_info', [])
            
            # Penalize for missing information identified by AI
            completeness_penalty = min(0.5, len(missing_info) * 0.1)
            indicators.append(1.0 - completeness_penalty)
        
        return sum(indicators) / len(indicators) if indicators else 0.0
    
    def _detect_anomalies(self, ocr_result: Dict[str, Any], ai_result: Dict[str, Any]) -> float:
        """Detect document anomalies"""
        anomaly_score = 0.0
        
        # OCR confidence anomalies
        ocr_confidence = ocr_result.get('confidence', 1.0)
        if ocr_confidence < 0.3:
            anomaly_score += 0.3  # High anomaly for very low OCR confidence
        
        # Text pattern anomalies
        text_content = ocr_result.get('text', '')
        
        # Too much repetition
        words = text_content.split()
        if len(words) > 10:
            word_counts = Counter(words)
            most_common_word_freq = word_counts.most_common(1)[0][1] if word_counts else 0
            if most_common_word_freq > len(words) * 0.2:  # Single word >20% of document
                anomaly_score += 0.2
        
        # Unusual character patterns
        if text_content:
            # Too many special characters
            special_chars = sum(1 for c in text_content if not c.isalnum() and not c.isspace())
            special_ratio = special_chars / len(text_content)
            if special_ratio > 0.3:
                anomaly_score += 0.2
            
            # Too many uppercase letters
            upper_ratio = sum(1 for c in text_content if c.isupper()) / len(text_content)
            if upper_ratio > 0.5:
                anomaly_score += 0.1
        
        # AI-detected risks
        if 'analysis' in ai_result:
            compliance = ai_result['analysis'].get('compliance', {})
            risks = compliance.get('risks', [])
            if len(risks) > 3:
                anomaly_score += 0.2
        
        return min(1.0, anomaly_score)
    
    def find_similar_documents(self, document: Document, similarity_threshold: float = 0.8) -> List[Document]:
        """Find documents with similar DNA"""
        try:
            if not document.dna:
                return []
            
            # Find documents with similar content hash or structure hash
            similar_docs = Document.query.join(DocumentDNA).filter(
                Document.id != document.id,
                db.or_(
                    DocumentDNA.content_hash == document.dna.content_hash,
                    DocumentDNA.structure_hash == document.dna.structure_hash
                )
            ).all()
            
            # Additional similarity checks could be added here
            # For now, return documents with exact hash matches
            return similar_docs
            
        except Exception as e:
            self.logger.error(f"Error finding similar documents: {str(e)}")
            return []
    
    def get_dna_summary(self, document: Document) -> Dict[str, Any]:
        """Get comprehensive DNA summary for display"""
        if not document.dna:
            return {'error': 'No DNA available for this document'}
        
        dna = document.dna
        
        return {
            'content_metrics': {
                'pages': dna.page_count,
                'words': dna.word_count,
                'characters': dna.character_count,
                'language': dna.language
            },
            'classification': {
                'type': dna.document_type,
                'confidence': dna.classification_confidence
            },
            'quality_metrics': {
                'completeness': dna.completeness_score,
                'quality': dna.quality_score,
                'anomaly': dna.anomaly_score
            },
            'key_fields': dna.get_key_fields(),
            'fingerprints': {
                'content_hash': dna.content_hash[:16] + '...',  # Truncated for display
                'structure_hash': dna.structure_hash[:16] + '...'
            },
            'created_at': dna.created_at.isoformat() if dna.created_at else None
        }
