from datetime import datetime
import os
from flask import render_template, request, redirect, url_for, jsonify, flash, current_app as app
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from app import app, db
from models import Document, DocumentStatus, ValidationTask, User, UserRole
from services.ocr_service import OCRService
from services.ai_service import AIService
from services.audit_service import AuditService
from services.validation_service import ValidationService
from services.document_dna_service import DocumentDNAService
# from auth import require_permission  # Not implemented yet
import logging
