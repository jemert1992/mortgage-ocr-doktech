import os
import logging
from typing import Dict, List, Any
from google.cloud import language_v1

class NaturalLanguageService:
    """Google Cloud Natural Language API service for advanced text analysis"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.client = language_v1.LanguageServiceClient()
        self.api_key = os.environ.get('GOOGLE_CLOUD_API_KEY')
        
        if not self.api_key:
            self.logger.error("GOOGLE_CLOUD_API_KEY not found in environment")
        
        # Configure the client with API key
        if self.api_key:
            self.client._transport._credentials = None
            self.client._transport._host = f"language.googleapis.com?key={self.api_key}"
    
    def analyze_sentiment(self, text: str) -> Dict[str, Any]:
        """Analyze sentiment of document text"""
        try:
            document = language_v1.Document(
                content=text,
                type_=language_v1.Document.Type.PLAIN_TEXT
            )
            
            response = self.client.analyze_sentiment(
                request={"document": document}
            )
            
            sentiment = response.document_sentiment
            
            return {
                'score': sentiment.score,
                'magnitude': sentiment.magnitude,
                'confidence': abs(sentiment.score) * sentiment.magnitude,
                'classification': self._classify_sentiment(sentiment.score),
                'analysis': {
                    'overall_tone': 'positive' if sentiment.score > 0.1 else 'negative' if sentiment.score < -0.1 else 'neutral',
                    'emotional_intensity': 'high' if sentiment.magnitude > 0.6 else 'medium' if sentiment.magnitude > 0.3 else 'low',
                    'raw_score': sentiment.score,
                    'raw_magnitude': sentiment.magnitude
                }
            }
            
        except Exception as e:
            self.logger.error(f"Sentiment analysis failed: {str(e)}")
            return {
                'score': 0.0,
                'magnitude': 0.0,
                'confidence': 0.0,
                'classification': 'neutral',
                'error': str(e)
            }
    
    def extract_entities(self, text: str) -> Dict[str, Any]:
        """Extract entities (people, organizations, locations, etc.)"""
        try:
            document = language_v1.Document(
                content=text,
                type_=language_v1.Document.Type.PLAIN_TEXT
            )
            
            response = self.client.analyze_entities(
                request={"document": document}
            )
            
            entities = []
            for entity in response.entities:
                entities.append({
                    'name': entity.name,
                    'type': entity.type_.name,
                    'salience': entity.salience,
                    'confidence': entity.salience,
                    'mentions': [
                        {
                            'text': mention.text.content,
                            'type': mention.type_.name,
                            'offset': mention.text.begin_offset
                        }
                        for mention in entity.mentions
                    ],
                    'metadata': dict(entity.metadata)
                })
            
            # Categorize entities
            categorized = {
                'people': [],
                'organizations': [],
                'locations': [],
                'dates': [],
                'numbers': [],
                'other': []
            }
            
            for entity in entities:
                entity_type = entity['type'].lower()
                if entity_type == 'person':
                    categorized['people'].append(entity)
                elif entity_type == 'organization':
                    categorized['organizations'].append(entity)
                elif entity_type in ['location', 'address']:
                    categorized['locations'].append(entity)
                elif entity_type == 'date':
                    categorized['dates'].append(entity)
                elif entity_type == 'number':
                    categorized['numbers'].append(entity)
                else:
                    categorized['other'].append(entity)
            
            return {
                'entities': entities,
                'categorized': categorized,
                'total_entities': len(entities),
                'confidence': sum(e['confidence'] for e in entities) / len(entities) if entities else 0.0
            }
            
        except Exception as e:
            self.logger.error(f"Entity extraction failed: {str(e)}")
            return {
                'entities': [],
                'categorized': {},
                'total_entities': 0,
                'confidence': 0.0,
                'error': str(e)
            }
    
    def classify_text(self, text: str) -> Dict[str, Any]:
        """Classify text into categories"""
        try:
            document = language_v1.Document(
                content=text,
                type_=language_v1.Document.Type.PLAIN_TEXT
            )
            
            response = self.client.classify_text(
                request={"document": document}
            )
            
            categories = []
            for category in response.categories:
                categories.append({
                    'name': category.name,
                    'confidence': category.confidence
                })
            
            return {
                'categories': categories,
                'primary_category': categories[0]['name'] if categories else 'Unknown',
                'confidence': categories[0]['confidence'] if categories else 0.0,
                'total_categories': len(categories)
            }
            
        except Exception as e:
            self.logger.error(f"Text classification failed: {str(e)}")
            return {
                'categories': [],
                'primary_category': 'Unknown',
                'confidence': 0.0,
                'total_categories': 0,
                'error': str(e)
            }
    
    def analyze_syntax(self, text: str) -> Dict[str, Any]:
        """Analyze syntax and extract key phrases"""
        try:
            document = language_v1.Document(
                content=text,
                type_=language_v1.Document.Type.PLAIN_TEXT
            )
            
            response = self.client.analyze_syntax(
                request={"document": document}
            )
            
            tokens = []
            for token in response.tokens:
                tokens.append({
                    'text': token.text.content,
                    'part_of_speech': token.part_of_speech.tag.name,
                    'lemma': token.lemma,
                    'dependency': token.dependency_edge.label.name if token.dependency_edge else None
                })
            
            # Extract key phrases (nouns and noun phrases)
            key_phrases = []
            for token in tokens:
                if token['part_of_speech'] in ['NOUN', 'PROPN']:
                    key_phrases.append(token['text'])
            
            return {
                'tokens': tokens,
                'key_phrases': list(set(key_phrases)),  # Remove duplicates
                'total_tokens': len(tokens),
                'confidence': 0.9  # Syntax analysis is generally reliable
            }
            
        except Exception as e:
            self.logger.error(f"Syntax analysis failed: {str(e)}")
            return {
                'tokens': [],
                'key_phrases': [],
                'total_tokens': 0,
                'confidence': 0.0,
                'error': str(e)
            }
    
    def comprehensive_analysis(self, text: str) -> Dict[str, Any]:
        """Perform comprehensive Natural Language analysis"""
        try:
            self.logger.info("Starting comprehensive Natural Language analysis")
            
            # Perform all analyses
            sentiment = self.analyze_sentiment(text)
            entities = self.extract_entities(text)
            classification = self.classify_text(text)
            syntax = self.analyze_syntax(text)
            
            # Calculate overall confidence
            confidences = [
                sentiment.get('confidence', 0),
                entities.get('confidence', 0),
                classification.get('confidence', 0),
                syntax.get('confidence', 0)
            ]
            overall_confidence = sum(confidences) / len(confidences)
            
            return {
                'sentiment': sentiment,
                'entities': entities,
                'classification': classification,
                'syntax': syntax,
                'summary': {
                    'document_tone': sentiment.get('classification', 'neutral'),
                    'primary_category': classification.get('primary_category', 'Unknown'),
                    'key_entities': len(entities.get('entities', [])),
                    'key_phrases_count': len(syntax.get('key_phrases', [])),
                    'overall_confidence': overall_confidence
                },
                'confidence': overall_confidence
            }
            
        except Exception as e:
            self.logger.error(f"Comprehensive analysis failed: {str(e)}")
            return {
                'sentiment': {},
                'entities': {},
                'classification': {},
                'syntax': {},
                'summary': {},
                'confidence': 0.0,
                'error': str(e)
            }
    
    def _classify_sentiment(self, score: float) -> str:
        """Classify sentiment score into human-readable categories"""
        if score >= 0.5:
            return 'very_positive'
        elif score >= 0.1:
            return 'positive'
        elif score >= -0.1:
            return 'neutral'
        elif score >= -0.5:
            return 'negative'
        else:
            return 'very_negative'