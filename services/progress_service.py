"""
Progress Service
Handles reliable progress updates for document processing
"""

import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import os

class ProgressService:
    """Service for updating document processing progress"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        # Create a direct database connection for reliable updates
        self.engine = create_engine(os.environ.get('DATABASE_URL'))
        self.SessionLocal = sessionmaker(bind=self.engine)
    
    def update_progress(self, doc_id, percentage=None, stage=None, message=None, 
                       total_pages=None, current_page=None, extracted_text=None):
        """Update document progress using direct database connection"""
        session = None
        try:
            # Create a new session for this update
            session = self.SessionLocal()
            
            # Import here to avoid circular dependency
            from models import Document
            
            # Get document
            doc = session.query(Document).filter_by(id=doc_id).first()
            
            if doc:
                # Update fields if provided
                if percentage is not None:
                    doc.progress_percentage = percentage
                if stage is not None:
                    doc.progress_stage = stage
                if message is not None:
                    doc.progress_message = message
                if total_pages is not None:
                    doc.total_pages = total_pages
                if current_page is not None:
                    doc.current_page = current_page
                if extracted_text is not None:
                    doc.extracted_text = extracted_text
                
                # Commit the changes
                session.commit()
                
                self.logger.info(f"✅ Progress: Doc {doc_id} - {percentage}% - {stage} - {message}")
                return True
            else:
                self.logger.error(f"❌ Document {doc_id} not found!")
                return False
                
        except Exception as e:
            self.logger.error(f"❌ Progress update failed for doc {doc_id}: {str(e)}")
            if session:
                session.rollback()
            return False
        finally:
            if session:
                session.close()
    
    def get_progress(self, doc_id):
        """Get current progress for a document"""
        session = None
        try:
            session = self.SessionLocal()
            from models import Document
            
            doc = session.query(Document).filter_by(id=doc_id).first()
            if doc:
                return {
                    'progress_percentage': doc.progress_percentage,
                    'progress_stage': doc.progress_stage,
                    'progress_message': doc.progress_message,
                    'total_pages': doc.total_pages,
                    'current_page': doc.current_page
                }
            return None
        except Exception as e:
            self.logger.error(f"Failed to get progress for doc {doc_id}: {str(e)}")
            return None
        finally:
            if session:
                session.close()