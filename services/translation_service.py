import os
import logging
from typing import Dict, List, Any, Optional
from google.cloud import translate_v2 as translate

class TranslationService:
    """Google Cloud Translation API service for multi-language document processing"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.api_key = os.environ.get('GOOGLE_CLOUD_API_KEY')
        
        if not self.api_key:
            self.logger.error("GOOGLE_CLOUD_API_KEY not found in environment")
            self.client = None
        else:
            try:
                self.client = translate.Client(api_key=self.api_key)
            except Exception as e:
                self.logger.error(f"Failed to initialize Translation client: {str(e)}")
                self.client = None
    
    def detect_language(self, text: str) -> Dict[str, Any]:
        """Detect the language of the text"""
        try:
            if not self.client:
                return {'error': 'Translation client not available'}
            
            result = self.client.detect_language(text)
            
            return {
                'language': result['language'],
                'confidence': result['confidence'],
                'is_reliable': result['confidence'] > 0.8,
                'input_text_length': len(text)
            }
            
        except Exception as e:
            self.logger.error(f"Language detection failed: {str(e)}")
            return {
                'language': 'unknown',
                'confidence': 0.0,
                'is_reliable': False,
                'error': str(e)
            }
    
    def translate_text(self, text: str, target_language: str = 'en', source_language: Optional[str] = None) -> Dict[str, Any]:
        """Translate text to target language"""
        try:
            if not self.client:
                return {'error': 'Translation client not available'}
            
            # If source language not provided, detect it
            if not source_language:
                detection = self.detect_language(text)
                source_language = detection.get('language', 'auto')
            
            result = self.client.translate(
                text,
                target_language=target_language,
                source_language=source_language if source_language != 'auto' else None
            )
            
            return {
                'translated_text': result['translatedText'],
                'source_language': result['detectedSourceLanguage'] if 'detectedSourceLanguage' in result else source_language,
                'target_language': target_language,
                'confidence': 0.9,  # Translation API is generally reliable
                'original_text': text,
                'character_count': len(text)
            }
            
        except Exception as e:
            self.logger.error(f"Translation failed: {str(e)}")
            return {
                'translated_text': text,  # Return original if translation fails
                'source_language': 'unknown',
                'target_language': target_language,
                'confidence': 0.0,
                'error': str(e)
            }
    
    def translate_requirements(self, requirements: List[Dict], target_language: str = 'en') -> List[Dict]:
        """Translate a list of requirements to target language"""
        try:
            translated_requirements = []
            
            for req in requirements:
                if isinstance(req, dict) and 'text' in req:
                    translation = self.translate_text(req['text'], target_language)
                    
                    translated_req = req.copy()
                    translated_req['text'] = translation['translated_text']
                    translated_req['original_text'] = req['text']
                    translated_req['source_language'] = translation['source_language']
                    translated_req['target_language'] = target_language
                    translated_req['translation_confidence'] = translation['confidence']
                    
                    translated_requirements.append(translated_req)
                else:
                    translated_requirements.append(req)
            
            return translated_requirements
            
        except Exception as e:
            self.logger.error(f"Requirements translation failed: {str(e)}")
            return requirements  # Return original if translation fails
    
    def get_supported_languages(self) -> Dict[str, Any]:
        """Get list of supported languages"""
        try:
            if not self.client:
                return {'error': 'Translation client not available'}
            
            results = self.client.get_languages()
            
            languages = []
            for language in results:
                languages.append({
                    'code': language['language'],
                    'name': language.get('name', language['language'])
                })
            
            return {
                'languages': languages,
                'total_supported': len(languages),
                'popular_languages': self._get_popular_languages(languages)
            }
            
        except Exception as e:
            self.logger.error(f"Failed to get supported languages: {str(e)}")
            return {
                'languages': [],
                'total_supported': 0,
                'error': str(e)
            }
    
    def batch_translate(self, texts: List[str], target_language: str = 'en') -> List[Dict[str, Any]]:
        """Translate multiple texts efficiently"""
        try:
            if not self.client:
                return [{'error': 'Translation client not available'} for _ in texts]
            
            results = []
            for text in texts:
                result = self.translate_text(text, target_language)
                results.append(result)
            
            return results
            
        except Exception as e:
            self.logger.error(f"Batch translation failed: {str(e)}")
            return [{'error': str(e)} for _ in texts]
    
    def create_multilingual_summary(self, text: str, languages: List[str] = ['en', 'es', 'fr', 'de', 'zh']) -> Dict[str, Any]:
        """Create summaries in multiple languages"""
        try:
            # First, create a summary (simplified - in production you'd use summarization AI)
            summary = text[:500] + "..." if len(text) > 500 else text
            
            multilingual_summaries = {}
            for lang in languages:
                translation = self.translate_text(summary, lang)
                multilingual_summaries[lang] = {
                    'summary': translation['translated_text'],
                    'confidence': translation['confidence'],
                    'language_name': self._get_language_name(lang)
                }
            
            return {
                'multilingual_summaries': multilingual_summaries,
                'source_summary': summary,
                'languages_generated': len(languages),
                'confidence': 0.9
            }
            
        except Exception as e:
            self.logger.error(f"Multilingual summary creation failed: {str(e)}")
            return {
                'multilingual_summaries': {},
                'source_summary': text,
                'languages_generated': 0,
                'error': str(e)
            }
    
    def analyze_document_language_profile(self, text: str) -> Dict[str, Any]:
        """Analyze language characteristics of document"""
        try:
            detection = self.detect_language(text)
            
            # Analyze text characteristics
            analysis = {
                'primary_language': detection['language'],
                'confidence': detection['confidence'],
                'is_multilingual': False,  # Could be enhanced to detect multiple languages
                'character_count': len(text),
                'word_count': len(text.split()),
                'translation_recommended': detection['language'] != 'en' and detection['confidence'] > 0.8,
                'language_complexity': self._assess_language_complexity(text),
                'suitable_for_auto_translation': detection['confidence'] > 0.8
            }
            
            return analysis
            
        except Exception as e:
            self.logger.error(f"Language profile analysis failed: {str(e)}")
            return {
                'primary_language': 'unknown',
                'confidence': 0.0,
                'error': str(e)
            }
    
    def _get_popular_languages(self, all_languages: List[Dict]) -> List[Dict]:
        """Get list of most commonly used languages for business documents"""
        popular_codes = ['en', 'es', 'fr', 'de', 'zh', 'ja', 'pt', 'ru', 'ar', 'hi']
        popular = []
        
        for lang in all_languages:
            if lang['code'] in popular_codes:
                popular.append(lang)
        
        return popular
    
    def _get_language_name(self, language_code: str) -> str:
        """Get human-readable language name"""
        language_names = {
            'en': 'English',
            'es': 'Spanish',
            'fr': 'French',
            'de': 'German',
            'zh': 'Chinese',
            'ja': 'Japanese',
            'pt': 'Portuguese',
            'ru': 'Russian',
            'ar': 'Arabic',
            'hi': 'Hindi',
            'it': 'Italian',
            'ko': 'Korean'
        }
        return language_names.get(language_code, language_code.upper())
    
    def _assess_language_complexity(self, text: str) -> str:
        """Assess complexity of language for translation purposes"""
        # Simple heuristic based on text characteristics
        avg_word_length = sum(len(word) for word in text.split()) / len(text.split()) if text.split() else 0
        
        if avg_word_length > 8:
            return 'high'
        elif avg_word_length > 5:
            return 'medium'
        else:
            return 'low'