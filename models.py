from app import db
from flask_login import UserMixin
from datetime import datetime
from enum import Enum
import json

class UserRole(Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    ANALYST = "analyst"
    VIEWER = "viewer"

class DocumentStatus(Enum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    OCR_COMPLETE = "ocr_complete"
    AI_ANALYZED = "ai_analyzed"
    VALIDATION_REQUIRED = "validation_required"
    VALIDATED = "validated"
    EXPORTED = "exported"
    ERROR = "error"

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256))
    role = db.Column(db.Enum(UserRole), default=UserRole.ANALYST, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    def has_permission(self, required_role):
        role_hierarchy = {
            UserRole.VIEWER: 1,
            UserRole.ANALYST: 2,
            UserRole.MANAGER: 3,
            UserRole.ADMIN: 4
        }
        return role_hierarchy.get(self.role, 0) >= role_hierarchy.get(required_role, 0)

class Document(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(500), nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    mime_type = db.Column(db.String(100), nullable=False)
    status = db.Column(db.Enum(DocumentStatus), default=DocumentStatus.UPLOADED, nullable=False)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # OCR and AI processing results
    ocr_confidence = db.Column(db.Float)
    ai_confidence = db.Column(db.Float)
    processing_time = db.Column(db.Float)
    
    # Progress tracking
    progress_stage = db.Column(db.String(50), default='uploaded')  # uploaded, converting, ocr_processing, ai_analysis, complete
    progress_percentage = db.Column(db.Integer, default=0)
    progress_message = db.Column(db.Text)
    current_page = db.Column(db.Integer)
    total_pages = db.Column(db.Integer)
    
    # Relationships
    user = db.relationship('User', backref='documents')
    dna = db.relationship('DocumentDNA', backref='document', uselist=False)
    extractions = db.relationship('RequirementExtraction', backref='document', cascade='all, delete-orphan')
    validations = db.relationship('ValidationTask', backref='document', cascade='all, delete-orphan')
    audit_logs = db.relationship('AuditLog', backref='document', cascade='all, delete-orphan')

class DocumentDNA(db.Model):
    """Document fingerprinting and metadata"""
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('document.id'), nullable=False, unique=True)
    
    # Document characteristics
    page_count = db.Column(db.Integer)
    word_count = db.Column(db.Integer)
    character_count = db.Column(db.Integer)
    language = db.Column(db.String(10))
    
    # Content fingerprint
    content_hash = db.Column(db.String(64), nullable=False)
    structure_hash = db.Column(db.String(64))
    
    # Document type and classification
    document_type = db.Column(db.String(100))
    classification_confidence = db.Column(db.Float)
    
    # Completeness and quality metrics
    completeness_score = db.Column(db.Float)
    quality_score = db.Column(db.Float)
    anomaly_score = db.Column(db.Float)
    
    # Key fields extracted (JSON format)
    key_fields = db.Column(db.Text)  # JSON string
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def get_key_fields(self):
        if self.key_fields:
            return json.loads(self.key_fields)
        return {}
    
    def set_key_fields(self, fields_dict):
        self.key_fields = json.dumps(fields_dict)

class RequirementExtraction(db.Model):
    """AI-extracted requirements and document facts"""
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('document.id'), nullable=False)
    
    # Requirement details
    requirement_type = db.Column(db.String(100), nullable=False)
    requirement_text = db.Column(db.Text, nullable=False)
    context = db.Column(db.Text)
    
    # AI confidence and metadata
    confidence_score = db.Column(db.Float, nullable=False)
    extraction_method = db.Column(db.String(50))  # 'ai', 'rule-based', 'hybrid'
    
    # Location in document
    page_number = db.Column(db.Integer)
    bounding_box = db.Column(db.Text)  # JSON coordinates
    
    # Validation status
    is_validated = db.Column(db.Boolean, default=False)
    validated_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    validated_at = db.Column(db.DateTime)
    validation_notes = db.Column(db.Text)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    validator = db.relationship('User', foreign_keys=[validated_by])

class ValidationTask(db.Model):
    """Human-in-the-loop validation tasks"""
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('document.id'), nullable=False)
    assigned_to = db.Column(db.Integer, db.ForeignKey('user.id'))
    
    task_type = db.Column(db.String(50), nullable=False)  # 'ocr_review', 'ai_validation', 'full_review'
    priority = db.Column(db.Integer, default=1)  # 1=low, 2=medium, 3=high
    
    status = db.Column(db.String(20), default='pending')  # 'pending', 'in_progress', 'completed', 'rejected'
    
    # Task details
    description = db.Column(db.Text)
    instructions = db.Column(db.Text)
    
    # Results
    result = db.Column(db.Text)  # JSON format
    feedback = db.Column(db.Text)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    assigned_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    
    assignee = db.relationship('User', foreign_keys=[assigned_to])

class PageCorrelation(db.Model):
    """Maps requirements to pages that fulfill them"""
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('document.id'), nullable=False)
    requirement_extraction_id = db.Column(db.Integer, db.ForeignKey('requirement_extraction.id'), nullable=False)
    
    # Page fulfillment details
    fulfilling_pages = db.Column(db.Text)  # JSON array of page numbers
    fulfillment_score = db.Column(db.Float)  # Confidence score for fulfillment
    correlation_method = db.Column(db.String(50))  # 'keyword_matching', 'ai_analysis', etc.
    
    # Analysis metadata
    keywords_matched = db.Column(db.Text)  # JSON array of matched keywords
    phrases_matched = db.Column(db.Text)  # JSON array of matched phrases
    analysis_notes = db.Column(db.Text)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    document = db.relationship('Document', backref='page_correlations')
    requirement = db.relationship('RequirementExtraction', backref='page_correlations')
    
    def get_fulfilling_pages(self):
        if self.fulfilling_pages:
            return json.loads(self.fulfilling_pages)
        return []
    
    def set_fulfilling_pages(self, pages_list):
        self.fulfilling_pages = json.dumps(pages_list)
    
    def get_keywords_matched(self):
        if self.keywords_matched:
            return json.loads(self.keywords_matched)
        return []
    
    def set_keywords_matched(self, keywords_list):
        self.keywords_matched = json.dumps(keywords_list)

class DocumentAssembly(db.Model):
    """Custom document assemblies based on requirement fulfillment"""
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('document.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    # Assembly details
    assembly_name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    pages_included = db.Column(db.Text)  # JSON array of page numbers
    requirements_fulfilled = db.Column(db.Text)  # JSON array of requirement IDs
    
    # File details
    assembled_file_path = db.Column(db.String(500))
    original_page_count = db.Column(db.Integer)
    assembled_page_count = db.Column(db.Integer)
    reduction_percentage = db.Column(db.Float)
    
    # Metadata
    includes_summary_page = db.Column(db.Boolean, default=True)
    assembly_status = db.Column(db.String(20), default='pending')  # 'pending', 'processing', 'completed', 'failed'
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime)
    
    # Relationships
    document = db.relationship('Document', backref='assemblies')
    user = db.relationship('User', backref='document_assemblies')
    
    def get_pages_included(self):
        if self.pages_included:
            return json.loads(self.pages_included)
        return []
    
    def set_pages_included(self, pages_list):
        self.pages_included = json.dumps(pages_list)
    
    def get_requirements_fulfilled(self):
        if self.requirements_fulfilled:
            return json.loads(self.requirements_fulfilled)
        return []
    
    def set_requirements_fulfilled(self, requirements_list):
        self.requirements_fulfilled = json.dumps(requirements_list)

class AuditLog(db.Model):
    """Comprehensive audit trail"""
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('document.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    # Action details
    action = db.Column(db.String(100), nullable=False)
    entity_type = db.Column(db.String(50))  # 'document', 'extraction', 'validation'
    entity_id = db.Column(db.Integer)
    
    # Change details
    old_values = db.Column(db.Text)  # JSON
    new_values = db.Column(db.Text)  # JSON
    
    # Context
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.String(500))
    session_id = db.Column(db.String(100))
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User', foreign_keys=[user_id])

class ExportJob(db.Model):
    """Document export jobs and history"""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    # Export configuration
    document_ids = db.Column(db.Text, nullable=False)  # JSON array
    export_format = db.Column(db.String(20), nullable=False)  # 'pdf', 'csv', 'json'
    export_type = db.Column(db.String(50), nullable=False)  # 'full', 'extractions', 'dna'
    
    # Status and results
    status = db.Column(db.String(20), default='pending')
    file_path = db.Column(db.String(500))
    audit_signature = db.Column(db.String(128))  # Hash for integrity
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at = db.Column(db.DateTime)
    
    user = db.relationship('User', foreign_keys=[user_id])
