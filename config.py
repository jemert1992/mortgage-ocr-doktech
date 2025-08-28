import os

class Config:
    # Flask settings
    SECRET_KEY = os.environ.get("SESSION_SECRET", "doktech-2.0-secret-key")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///doktech.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # File upload settings
    MAX_CONTENT_LENGTH = 100 * 1024 * 1024  # 100MB
    UPLOAD_FOLDER = os.path.join(os.getcwd(), 'uploads')
    ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'gif', 'tiff', 'bmp'}
    
    # API Keys (from environment)
    OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
    GOOGLE_CLOUD_API_KEY = os.environ.get("GOOGLE_CLOUD_API_KEY", "")
    
    # OCR Settings
    TESSERACT_CMD = os.environ.get("TESSERACT_CMD", "tesseract")
    OCR_CONFIDENCE_THRESHOLD = 0.7
    
    # AI Processing Settings
    AI_CONFIDENCE_THRESHOLD = 0.8
    VALIDATION_REQUIRED_THRESHOLD = 0.6
    
    # Security Settings
    BCRYPT_LOG_ROUNDS = 12
    SESSION_TIMEOUT = 3600  # 1 hour
    
    # Audit Settings
    AUDIT_RETENTION_DAYS = 365
    
    @staticmethod
    def init_app(app):
        pass

class DevelopmentConfig(Config):
    DEBUG = True

class ProductionConfig(Config):
    DEBUG = False

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}
