# Overview

DOKTECH 2.0 is an enterprise-grade AI-driven document intelligence platform that provides comprehensive OCR, document analysis, and requirement extraction capabilities. The system combines multiple OCR engines (Tesseract and Google Vision) with advanced AI models (GPT-5) to process, analyze, and extract meaningful information from various document types including PDFs and images. The platform features human-in-the-loop validation workflows, comprehensive audit trails, role-based access control, and multi-format export capabilities designed for enterprise compliance and scalability.

# User Preferences

Preferred communication style: Simple, everyday language.

# System Architecture

## Core Framework
The application is built on Flask with SQLAlchemy for database operations, using a modular service-oriented architecture. The system employs a clear separation of concerns with dedicated services for each major function (OCR, AI analysis, validation, export, audit) that communicate through well-defined interfaces.

## Authentication & Authorization
Implements Flask-Login for session management with a hierarchical role-based permission system (Viewer < Analyst < Manager < Admin). User permissions are enforced through decorators and middleware, with comprehensive audit logging for all user actions and security events.

## Document Processing Pipeline
The system uses a multi-stage processing pipeline:
1. **Upload & Validation** - Secure file handling with type and size validation
2. **OCR Processing** - Dual-engine approach with Tesseract and Google Vision for maximum accuracy
3. **AI Analysis** - GPT-5 powered document classification, requirement extraction, and context analysis
4. **Human Validation** - Configurable human-in-the-loop workflows for quality assurance
5. **Export & Delivery** - Multiple output formats (PDF, CSV, JSON) with audit trails

## Data Storage Strategy
Uses SQLAlchemy with configurable database backends (SQLite for development, PostgreSQL for production). The data model includes comprehensive tracking of document lifecycle, validation states, user actions, and audit events. Document DNA fingerprinting provides unique identification and integrity verification.

## AI Integration Architecture
Revolutionary dual-AI architecture combining OpenAI GPT-5 and Google Gemini for unprecedented document intelligence. The system leverages Gemini's superior multimodal understanding alongside GPT-5's analytical capabilities, providing enhanced accuracy and confidence through AI consensus. Features include intelligent requirement synthesis, dual-model validation, confidence boosting through AI agreement, and fallback mechanisms for maximum reliability.

## Security & Compliance Design
Enterprise-grade security with encrypted password storage, session management, IP tracking, and comprehensive audit trails. Role-based access control with granular permissions ensures proper data segregation. All user actions and system events are logged with full context for compliance reporting.

# External Dependencies

## AI Services
- **OpenAI API** - GPT-5 model for document analysis, classification, and requirement extraction
- **Google Gemini API** - Latest Gemini-2.0-flash-thinking-exp model for superior document intelligence and multimodal analysis
- **Google Cloud Vision API** - Advanced OCR capabilities with logo detection and form analysis
- **Google Cloud Natural Language API** - Entity recognition, sentiment analysis, document classification, and syntax analysis
- **Google Cloud Translation API** - Multi-language document processing and automatic translation for global enterprise clients

## OCR Engines
- **Tesseract** - Primary open-source OCR engine with configurable confidence thresholds
- **PyMuPDF (fitz)** - PDF text extraction and manipulation
- **pdf2image** - PDF to image conversion for OCR processing

## Image Processing
- **PIL (Pillow)** - Image manipulation and preprocessing
- **python-magic** - File type detection and MIME type validation

## Document Generation
- **ReportLab** - PDF generation for reports and exports
- **CSV module** - Structured data export capabilities

## Database
- **SQLAlchemy** - ORM for database operations with support for multiple backends
- **Flask-SQLAlchemy** - Flask integration for database management

## Web Framework
- **Flask** - Core web framework with modular blueprint architecture
- **Flask-Login** - User session and authentication management
- **Werkzeug** - WSGI utilities and security helpers

## Frontend Libraries
- **Bootstrap 5** - UI framework with dark theme support
- **Feather Icons** - Consistent iconography throughout the application
- **Chart.js** - Data visualization for dashboards and reports