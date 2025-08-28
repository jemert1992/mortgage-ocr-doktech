import json
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List
from flask import request, session
from flask_login import current_user

from models import AuditLog, User, Document, db

class AuditService:
    """Comprehensive audit trail service for enterprise compliance"""
    
    @staticmethod
    def log_action(user_id: Optional[int], action: str, entity_type: str, entity_id: Optional[int], 
                   old_values: Optional[Dict[str, Any]] = None, new_values: Optional[Dict[str, Any]] = None):
        """Log an action to the audit trail"""
        try:
            logger = logging.getLogger(__name__)
            
            # Get request context if available
            ip_address = None
            user_agent = None
            session_id = None
            
            if request:
                ip_address = request.environ.get('HTTP_X_FORWARDED_FOR', request.environ.get('REMOTE_ADDR'))
                user_agent = request.environ.get('HTTP_USER_AGENT', '')[:500]  # Truncate to fit field
                session_id = session.get('_id', '')[:100] if session else None
            
            audit_log = AuditLog(
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                old_values=json.dumps(old_values) if old_values else None,
                new_values=json.dumps(new_values) if new_values else None,
                ip_address=ip_address,
                user_agent=user_agent,
                session_id=session_id
            )
            
            db.session.add(audit_log)
            db.session.commit()
            
            logger.debug(f"Audit log created: {action} by user {user_id} on {entity_type} {entity_id}")
            
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to create audit log: {str(e)}")
            # Don't raise exception to avoid breaking main operations
    
    @staticmethod
    def log_document_access(document_id: int, access_type: str = 'view'):
        """Log document access events"""
        if current_user.is_authenticated:
            AuditService.log_action(
                user_id=current_user.id,
                action=f'document_{access_type}',
                entity_type='document',
                entity_id=document_id,
                new_values={'access_type': access_type}
            )
    
    @staticmethod
    def log_validation_event(validation_task_id: int, event_type: str, details: Dict[str, Any]):
        """Log validation-related events"""
        if current_user.is_authenticated:
            AuditService.log_action(
                user_id=current_user.id,
                action=f'validation_{event_type}',
                entity_type='validation_task',
                entity_id=validation_task_id,
                new_values=details
            )
    
    @staticmethod
    def log_export_event(document_ids: List[int], export_format: str, export_type: str):
        """Log document export events"""
        if current_user.is_authenticated:
            AuditService.log_action(
                user_id=current_user.id,
                action='documents_exported',
                entity_type='export',
                entity_id=None,
                new_values={
                    'document_ids': document_ids,
                    'format': export_format,
                    'type': export_type,
                    'document_count': len(document_ids)
                }
            )
    
    @staticmethod
    def log_security_event(event_type: str, details: Dict[str, Any], user_id: Optional[int] = None):
        """Log security-related events"""
        AuditService.log_action(
            user_id=user_id or (current_user.id if current_user.is_authenticated else None),
            action=f'security_{event_type}',
            entity_type='security',
            entity_id=None,
            new_values=details
        )
    
    @staticmethod
    def log_system_event(event_type: str, details: Dict[str, Any]):
        """Log system-level events"""
        AuditService.log_action(
            user_id=None,
            action=f'system_{event_type}',
            entity_type='system',
            entity_id=None,
            new_values=details
        )
    
    @staticmethod
    def get_user_activity(user_id: int, limit: int = 50) -> List[AuditLog]:
        """Get recent activity for a specific user"""
        return AuditLog.query.filter_by(user_id=user_id)\
                            .order_by(AuditLog.created_at.desc())\
                            .limit(limit).all()
    
    @staticmethod
    def get_document_activity(document_id: int) -> List[AuditLog]:
        """Get all activity for a specific document"""
        return AuditLog.query.filter_by(document_id=document_id)\
                            .order_by(AuditLog.created_at.desc()).all()
    
    @staticmethod
    def get_security_events(days: int = 30, limit: int = 100) -> List[AuditLog]:
        """Get recent security events"""
        from datetime import datetime, timedelta
        
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        return AuditLog.query.filter(
            AuditLog.action.like('security_%'),
            AuditLog.created_at >= cutoff_date
        ).order_by(AuditLog.created_at.desc()).limit(limit).all()
    
    @staticmethod
    def generate_compliance_report(start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Generate compliance report for a date range"""
        try:
            # Get all audit logs in date range
            logs = AuditLog.query.filter(
                AuditLog.created_at >= start_date,
                AuditLog.created_at <= end_date
            ).all()
            
            # Analyze activity patterns
            activity_summary = {}
            user_activity = {}
            document_activity = {}
            security_events = []
            
            for log in logs:
                # Count actions by type
                action = log.action
                if action in activity_summary:
                    activity_summary[action] += 1
                else:
                    activity_summary[action] = 1
                
                # Count activity by user
                if log.user_id:
                    if log.user_id in user_activity:
                        user_activity[log.user_id] += 1
                    else:
                        user_activity[log.user_id] = 1
                
                # Count document activity
                if log.document_id:
                    if log.document_id in document_activity:
                        document_activity[log.document_id] += 1
                    else:
                        document_activity[log.document_id] = 1
                
                # Collect security events
                if action.startswith('security_'):
                    security_events.append({
                        'timestamp': log.created_at.isoformat(),
                        'action': action,
                        'user_id': log.user_id,
                        'ip_address': log.ip_address,
                        'details': json.loads(log.new_values) if log.new_values else {}
                    })
            
            return {
                'report_period': {
                    'start_date': start_date.isoformat(),
                    'end_date': end_date.isoformat()
                },
                'total_events': len(logs),
                'activity_summary': activity_summary,
                'user_activity_count': len(user_activity),
                'document_activity_count': len(document_activity),
                'security_events_count': len(security_events),
                'top_users': sorted(user_activity.items(), key=lambda x: x[1], reverse=True)[:10],
                'top_documents': sorted(document_activity.items(), key=lambda x: x[1], reverse=True)[:10],
                'security_events': security_events,
                'generated_at': datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to generate compliance report: {str(e)}")
            return {
                'error': str(e),
                'generated_at': datetime.utcnow().isoformat()
            }
    
    @staticmethod
    def search_audit_logs(query: str, entity_type: Optional[str] = None, 
                         user_id: Optional[int] = None, limit: int = 100) -> List[AuditLog]:
        """Search audit logs"""
        filters = []
        
        if query:
            filters.append(AuditLog.action.contains(query))
        
        if entity_type:
            filters.append(AuditLog.entity_type == entity_type)
        
        if user_id:
            filters.append(AuditLog.user_id == user_id)
        
        if filters:
            return AuditLog.query.filter(*filters)\
                                .order_by(AuditLog.created_at.desc())\
                                .limit(limit).all()
        else:
            return AuditLog.query.order_by(AuditLog.created_at.desc())\
                                .limit(limit).all()
    
    @staticmethod
    def cleanup_old_logs(retention_days: int = 365):
        """Clean up old audit logs based on retention policy"""
        try:
            from datetime import datetime, timedelta
            
            cutoff_date = datetime.utcnow() - timedelta(days=retention_days)
            
            # Delete old logs
            deleted_count = AuditLog.query.filter(
                AuditLog.created_at < cutoff_date
            ).delete()
            
            db.session.commit()
            
            logger = logging.getLogger(__name__)
            logger.info(f"Cleaned up {deleted_count} old audit logs")
            
            return deleted_count
            
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to cleanup old audit logs: {str(e)}")
            db.session.rollback()
            return 0
