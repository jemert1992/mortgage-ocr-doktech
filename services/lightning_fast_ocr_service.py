"""
Lightning Fast OCR Service
Uses Google Vision API for Gemini-speed OCR performance
"""

import os
import time
import logging
from typing import Dict, Any
from google.cloud import vision
from services.pdf_service import PDFService
from services.progress_service import ProgressService
from services.lender_requirements_extraction_service import LenderRequirementsExtractionService
from services.page_correlation_service import PageCorrelationService

class LightningFastOCRService:
    """Lightning fast OCR using Google Vision API - matches mobile Gemini speed"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.pdf_service = PDFService()
        self.progress_service = ProgressService()
        self.requirements_extractor = LenderRequirementsExtractionService()
        self.page_correlator = PageCorrelationService()
        
        # Use simple Google Vision REST API service
        from services.simple_google_vision_service import SimpleGoogleVisionService
        self.vision_service = SimpleGoogleVisionService()
        
        if self.vision_service.is_available():
            self.logger.info("⚡ Lightning Fast OCR ready (Google Vision REST API)")
        else:
            self.logger.error("Google Vision service not available")
    
    def process_document_lightning_fast(self, document) -> Dict[str, Any]:
        """Process document at Gemini mobile speed"""
        
        if not self.vision_service.is_available():
            return {'error': 'Google Vision not available'}
        
        self.logger.info(f"⚡ LIGHTNING OCR: {document.original_filename}")
        start_time = time.time()
        
        temp_dir = f"/tmp/lightning_pdf_{document.id}"
        os.makedirs(temp_dir, exist_ok=True)
        
        try:
            # Step 1: Quick PDF conversion (10%)
            self.progress_service.update_progress(document.id, 10, 'converting', '⚡ Converting PDF...')
            
            images = self.pdf_service.convert_pdf_to_images(
                document.file_path, 
                temp_dir, 
                dpi=150  # Good quality, fast speed
            )
            
            if not images:
                return {'error': 'Failed to convert PDF'}
            
            total_pages = len(images)
            self.logger.info(f"⚡ Processing {total_pages} pages with Google Vision")
            
            # Step 2: Lightning OCR (10% to 95%)
            self.progress_service.update_progress(
                document.id, 20, 'OCR', f'⚡ Lightning OCR: {total_pages} pages', 
                total_pages=total_pages
            )
            
            all_text = []
            total_confidence = 0
            successful_pages = 0
            
            for i, image_path in enumerate(images, 1):
                try:
                    # Google Vision OCR - very fast!
                    result = self._process_with_vision_api(image_path)
                    
                    if result['text']:
                        all_text.append(f"=== PAGE {i} ===\\n{result['text']}\\n")
                        total_confidence += result['confidence']
                        successful_pages += 1
                    
                    # Update progress every 5 pages
                    if i % 5 == 0 or i == total_pages:
                        progress = 20 + (i * 75 / total_pages)
                        self.progress_service.update_progress(
                            document.id, int(progress), 'OCR', 
                            f'⚡ Reading page {i}/{total_pages} (Google Vision)',
                            current_page=i
                        )
                        self.logger.info(f"⚡ Lightning progress: {i}/{total_pages} ({int(progress)}%)")
                    
                except Exception as e:
                    self.logger.warning(f"Page {i} failed: {e}")
                    continue
            
            # Final processing (95% to 100%)
            combined_text = "\\n".join(all_text)
            avg_confidence = total_confidence / successful_pages if successful_pages > 0 else 0
            
            # Extract lender requirements from first 10 pages
            self.progress_service.update_progress(
                document.id, 96, 'analyzing', '🔍 Finding lender requirements...'
            )
            
            requirements_result = self.requirements_extractor.extract_requirements_from_first_10_pages(
                combined_text, document.id
            )
            
            # Save requirements to database
            self.progress_service.update_progress(
                document.id, 97, 'saving', '💾 Saving requirements to database...'
            )
            
            requirements_saved = self._save_requirements_to_database(document, requirements_result)
            
            # Perform page correlation for document assembly
            self.progress_service.update_progress(
                document.id, 98, 'correlating', '🔗 Mapping requirements to pages...'
            )
            
            correlation_result = self._perform_page_correlation(document, combined_text, requirements_result)
            
            processing_time = time.time() - start_time
            
            # Update with final results including requirements
            requirements_found = requirements_result.get('total_requirements', 0)
            sections_found = requirements_result.get('sections_found', 0)
            pages_correlated = len(correlation_result.get('minimal_page_set', [])) if correlation_result.get('success') else 0
            
            final_message = f'⚡ Complete! {requirements_found} lender requirements found and saved'
            if pages_correlated > 0:
                final_message += f', {pages_correlated} pages needed for assembly'
            
            self.progress_service.update_progress(
                document.id, 100, 'complete', 
                final_message,
                extracted_text=combined_text[:50000]
            )
            
            self.logger.info(f"⚡ LIGHTNING COMPLETE: {successful_pages} pages in {processing_time:.1f}s")
            
            return {
                'text': combined_text,
                'confidence': avg_confidence,
                'total_pages': total_pages,
                'successful_pages': successful_pages,
                'processing_time': processing_time,
                'words_extracted': len(combined_text.split()),
                'engine': 'Google Vision API',
                'requirements': requirements_result,
                'page_correlations': correlation_result
            }
            
        except Exception as e:
            self.logger.error(f"Lightning OCR failed: {str(e)}")
            self.progress_service.update_progress(
                document.id, 0, 'error', f'Error: {str(e)}'
            )
            return {'error': str(e)}
        
        finally:
            # Cleanup
            import shutil
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
    
    def _process_with_vision_api(self, image_path: str) -> Dict[str, Any]:
        """Process single image with Google Vision API"""
        return self.vision_service.extract_text_from_image(image_path)
    
    def _save_requirements_to_database(self, document, requirements_result: Dict[str, Any]) -> int:
        """Save extracted requirements to database with proper app context"""
        try:
            from app import app, db
            from models import RequirementExtraction
            
            saved_count = 0
            
            # Use app context for database operations in background thread
            with app.app_context():
                if requirements_result.get('success') and requirements_result.get('all_requirements'):
                    for req in requirements_result['all_requirements']:
                        # Create RequirementExtraction record with required fields
                        extraction = RequirementExtraction()
                        extraction.document_id = document.id
                        extraction.requirement_type = req.get('requirement_type', 'General')
                        extraction.requirement_text = req.get('text', '')
                        extraction.context = f"Found in section: {req.get('section_title', 'Unknown')}"
                        extraction.confidence_score = 0.95  # High confidence for pattern-matched requirements
                        extraction.extraction_method = 'pattern_matching'
                        extraction.page_number = req.get('page_number')
                        extraction.bounding_box = None
                        
                        db.session.add(extraction)
                        saved_count += 1
                    
                    # Save all at once
                    db.session.commit()
                    self.logger.info(f"💾 Saved {saved_count} requirements to database")
                    
            return saved_count
            
        except Exception as e:
            self.logger.error(f"Failed to save requirements to database: {str(e)}")
            try:
                from app import app, db
                with app.app_context():
                    db.session.rollback()
            except:
                pass
            return 0
    
    def _perform_page_correlation(self, document, document_text: str, requirements_result: Dict[str, Any]) -> Dict[str, Any]:
        """Perform page correlation to map requirements to fulfilling pages"""
        try:
            if not requirements_result.get('success') or not requirements_result.get('all_requirements'):
                return {
                    'success': False,
                    'error': 'No requirements to correlate'
                }
            
            # Use page correlation service
            correlation_result = self.page_correlator.correlate_requirements_to_pages(
                document_text, 
                requirements_result['all_requirements']
            )
            
            if correlation_result.get('success'):
                # Save page correlations to database
                self._save_page_correlations_to_database(document, correlation_result)
                self.logger.info(f"🔗 Page correlation complete: {len(correlation_result.get('minimal_page_set', []))} pages needed")
            
            return correlation_result
            
        except Exception as e:
            self.logger.error(f"Page correlation failed: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _save_page_correlations_to_database(self, document, correlation_result: Dict[str, Any]) -> int:
        """Save page correlations to database"""
        try:
            from app import app, db
            from models import PageCorrelation, RequirementExtraction
            
            saved_count = 0
            
            with app.app_context():
                correlations = correlation_result.get('correlations', [])
                
                for corr in correlations:
                    # Find the requirement extraction record
                    req_text = corr.get('requirement_text', '')
                    requirement = RequirementExtraction.query.filter_by(
                        document_id=document.id,
                        requirement_text=req_text
                    ).first()
                    
                    if requirement:
                        # Create page correlation record
                        page_correlation = PageCorrelation()
                        page_correlation.document_id = document.id
                        page_correlation.requirement_extraction_id = requirement.id
                        page_correlation.set_fulfilling_pages(corr.get('fulfilling_pages', []))
                        page_correlation.fulfillment_score = corr.get('fulfillment_score', 0.0)
                        page_correlation.correlation_method = 'keyword_matching'
                        page_correlation.analysis_notes = f"Correlated via lightning OCR service"
                        
                        db.session.add(page_correlation)
                        saved_count += 1
                
                db.session.commit()
                self.logger.info(f"💾 Saved {saved_count} page correlations to database")
                
            return saved_count
            
        except Exception as e:
            self.logger.error(f"Failed to save page correlations: {str(e)}")
            try:
                from app import app, db
                with app.app_context():
                    db.session.rollback()
            except:
                pass
            return 0