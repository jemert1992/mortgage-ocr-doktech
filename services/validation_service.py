import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

from models import ValidationTask, Document, RequirementExtraction, User, DocumentStatus, db
from services.audit_service import AuditService

class ValidationService:
    """Human-in-the-loop validation service"""
    
    @staticmethod
    def create_validation_task(document: Document, assigned_to: Optional[int] = None, 
                              task_type: str = 'full_review', priority: int = 2) -> ValidationTask:
        """Create a new validation task"""
        try:
            logger = logging.getLogger(__name__)
            
            # Determine task details based on document state
            description, instructions = ValidationService._generate_task_details(document, task_type)
            
            # Auto-assign if not specified
            if not assigned_to:
                assigned_to = ValidationService._auto_assign_validator(document, task_type)
            
            task = ValidationTask(
                document_id=document.id,
                assigned_to=assigned_to,
                task_type=task_type,
                priority=priority,
                description=description,
                instructions=instructions,
                status='pending'
            )
            
            if assigned_to:
                task.assigned_at = datetime.utcnow()
            
            db.session.add(task)
            db.session.commit()
            
            # Log task creation
            AuditService.log_action(
                user_id=assigned_to,
                action='validation_task_created',
                entity_type='validation_task',
                entity_id=task.id,
                new_values={
                    'document_id': document.id,
                    'task_type': task_type,
                    'priority': priority
                }
            )
            
            logger.info(f"Created validation task {task.id} for document {document.id}")
            return task
            
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to create validation task: {str(e)}")
            db.session.rollback()
            raise
    
    @staticmethod
    def _generate_task_details(document: Document, task_type: str) -> tuple[str, str]:
        """Generate task description and instructions"""
        
        if task_type == 'ocr_review':
            description = f"Review OCR results for {document.original_filename}"
            instructions = f"""
            Please review the OCR extraction results for accuracy:
            - Verify text recognition quality
            - Check for missing or garbled text
            - Confirm confidence scores align with text quality
            - OCR Confidence: {document.ocr_confidence:.2%} if document.ocr_confidence else 'Unknown'
            
            Mark as complete when review is finished.
            """
            
        elif task_type == 'ai_validation':
            description = f"Validate AI analysis for {document.original_filename}"
            instructions = f"""
            Please validate the AI analysis results:
            - Review extracted requirements for accuracy
            - Verify document classification is correct
            - Check requirement confidence scores
            - AI Confidence: {document.ai_confidence:.2%} if document.ai_confidence else 'Unknown'
            
            Provide feedback on any corrections needed.
            """
            
        elif task_type == 'requirement_review':
            req_count = RequirementExtraction.query.filter_by(document_id=document.id).count()
            description = f"Review {req_count} extracted requirements from {document.original_filename}"
            instructions = f"""
            Please review each extracted requirement:
            - Verify requirement text is accurate
            - Confirm requirement type classification
            - Check context relevance
            - Validate confidence scores
            
            Total requirements to review: {req_count}
            """
            
        elif task_type == 'compliance_check':
            description = f"Perform compliance review for {document.original_filename}"
            instructions = f"""
            Please perform comprehensive compliance review:
            - Check for regulatory compliance issues
            - Verify required disclosures are present
            - Review for data privacy concerns
            - Confirm audit trail completeness
            
            Document Type: {document.dna.document_type if document.dna else 'Unknown'}
            """
            
        else:  # full_review
            description = f"Complete validation review for {document.original_filename}"
            instructions = f"""
            Please perform a comprehensive review:
            - Verify OCR accuracy and completeness
            - Validate AI analysis and extracted requirements
            - Check document classification and metadata
            - Review compliance considerations
            - Confirm overall processing quality
            
            OCR Confidence: {document.ocr_confidence:.2%} if document.ocr_confidence else 'Unknown'
            AI Confidence: {document.ai_confidence:.2%} if document.ai_confidence else 'Unknown'
            Status: {document.status.value}
            """
        
        return description, instructions.strip()
    
    @staticmethod
    def _auto_assign_validator(document: Document, task_type: str) -> Optional[int]:
        """Automatically assign validator based on workload and expertise"""
        try:
            from models import UserRole
            
            # Find available validators
            if task_type == 'compliance_check':
                # Assign to managers or senior analysts for compliance
                validators = User.query.filter(
                    User.is_active == True,
                    User.role.in_([UserRole.MANAGER, UserRole.ADMIN])
                ).all()
            else:
                # Regular validation can go to any analyst or above
                validators = User.query.filter(
                    User.is_active == True,
                    User.role.in_([UserRole.ANALYST, UserRole.MANAGER, UserRole.ADMIN])
                ).all()
            
            if not validators:
                return None
            
            # Calculate current workload for each validator
            validator_workloads = []
            
            for validator in validators:
                # Count pending and in-progress tasks
                current_tasks = ValidationTask.query.filter_by(
                    assigned_to=validator.id,
                    status='pending'
                ).count() + ValidationTask.query.filter_by(
                    assigned_to=validator.id,
                    status='in_progress'
                ).count()
                
                validator_workloads.append({
                    'user_id': validator.id,
                    'workload': current_tasks,
                    'role': validator.role
                })
            
            # Sort by workload (lowest first), then by role (higher roles first)
            validator_workloads.sort(key=lambda x: (x['workload'], -x['role'].value if hasattr(x['role'], 'value') else 0))
            
            return validator_workloads[0]['user_id'] if validator_workloads else None
            
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Auto-assignment failed: {str(e)}")
            return None
    
    @staticmethod
    def assign_task(task_id: int, user_id: int, assigner_id: int) -> bool:
        """Manually assign task to a user"""
        try:
            task = ValidationTask.query.get(task_id)
            if not task:
                return False
            
            old_assignee = task.assigned_to
            task.assigned_to = user_id
            task.assigned_at = datetime.utcnow()
            
            db.session.commit()
            
            # Log assignment change
            AuditService.log_action(
                user_id=assigner_id,
                action='validation_task_assigned',
                entity_type='validation_task',
                entity_id=task_id,
                old_values={'assigned_to': old_assignee},
                new_values={'assigned_to': user_id}
            )
            
            return True
            
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Task assignment failed: {str(e)}")
            db.session.rollback()
            return False
    
    @staticmethod
    def start_task(task_id: int, user_id: int) -> bool:
        """Mark task as in progress"""
        try:
            task = ValidationTask.query.get(task_id)
            if not task or task.assigned_to != user_id:
                return False
            
            if task.status != 'pending':
                return False
            
            task.status = 'in_progress'
            db.session.commit()
            
            # Log task start
            AuditService.log_validation_event(
                task_id, 'started', {'user_id': user_id}
            )
            
            return True
            
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Task start failed: {str(e)}")
            db.session.rollback()
            return False
    
    @staticmethod
    def complete_task(task_id: int, user_id: int, result: Dict[str, Any], 
                     feedback: str = "") -> bool:
        """Complete a validation task"""
        try:
            task = ValidationTask.query.get(task_id)
            if not task or task.assigned_to != user_id:
                return False
            
            if task.status not in ['pending', 'in_progress']:
                return False
            
            # Update task
            task.status = 'completed'
            task.result = str(result) if result else ""
            task.feedback = feedback
            task.completed_at = datetime.utcnow()
            
            # Update document based on validation result
            ValidationService._apply_validation_result(task, result)
            
            db.session.commit()
            
            # Log task completion
            AuditService.log_validation_event(
                task_id, 'completed', 
                {
                    'user_id': user_id,
                    'result': result,
                    'has_feedback': bool(feedback)
                }
            )
            
            return True
            
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Task completion failed: {str(e)}")
            db.session.rollback()
            return False
    
    @staticmethod
    def _apply_validation_result(task: ValidationTask, result: Dict[str, Any]):
        """Apply validation results to document and related entities"""
        try:
            document = task.document
            
            # Parse result based on task type
            if task.task_type == 'full_review' and result.get('approved'):
                document.status = DocumentStatus.VALIDATED
                document.updated_at = datetime.utcnow()
            
            elif task.task_type == 'requirement_review':
                # Update individual requirements if specified
                requirement_updates = result.get('requirement_updates', {})
                for req_id, update in requirement_updates.items():
                    requirement = RequirementExtraction.query.get(int(req_id))
                    if requirement and requirement.document_id == document.id:
                        if 'is_valid' in update:
                            requirement.is_validated = update['is_valid']
                            requirement.validated_by = task.assigned_to
                            requirement.validated_at = datetime.utcnow()
                        
                        if 'corrected_text' in update:
                            requirement.requirement_text = update['corrected_text']
                        
                        if 'corrected_type' in update:
                            requirement.requirement_type = update['corrected_type']
                        
                        if 'notes' in update:
                            requirement.validation_notes = update['notes']
            
            # Handle rejection or issues
            if result.get('requires_reprocessing'):
                document.status = DocumentStatus.PROCESSING
                # Could trigger reprocessing workflow here
            
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to apply validation result: {str(e)}")
    
    @staticmethod
    def reject_task(task_id: int, user_id: int, reason: str) -> bool:
        """Reject a validation task"""
        try:
            task = ValidationTask.query.get(task_id)
            if not task or task.assigned_to != user_id:
                return False
            
            task.status = 'rejected'
            task.feedback = reason
            task.completed_at = datetime.utcnow()
            
            # Document may need attention or reassignment
            document = task.document
            document.status = DocumentStatus.VALIDATION_REQUIRED
            
            db.session.commit()
            
            # Log rejection
            AuditService.log_validation_event(
                task_id, 'rejected', 
                {
                    'user_id': user_id,
                    'reason': reason
                }
            )
            
            return True
            
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Task rejection failed: {str(e)}")
            db.session.rollback()
            return False
    
    @staticmethod
    def get_user_tasks(user_id: int, status: Optional[str] = None, limit: int = 50) -> List[ValidationTask]:
        """Get validation tasks for a user"""
        query = ValidationTask.query.filter_by(assigned_to=user_id)
        
        if status:
            query = query.filter_by(status=status)
        
        return query.order_by(
            ValidationTask.priority.desc(),
            ValidationTask.created_at.asc()
        ).limit(limit).all()
    
    @staticmethod
    def get_pending_tasks(limit: int = 100) -> List[ValidationTask]:
        """Get all pending validation tasks"""
        return ValidationTask.query.filter_by(status='pending')\
                                  .order_by(
                                      ValidationTask.priority.desc(),
                                      ValidationTask.created_at.asc()
                                  ).limit(limit).all()
    
    @staticmethod
    def get_task_statistics() -> Dict[str, Any]:
        """Get validation task statistics"""
        try:
            # Total counts by status
            pending_count = ValidationTask.query.filter_by(status='pending').count()
            in_progress_count = ValidationTask.query.filter_by(status='in_progress').count()
            completed_count = ValidationTask.query.filter_by(status='completed').count()
            rejected_count = ValidationTask.query.filter_by(status='rejected').count()
            
            # Average completion time
            completed_tasks = ValidationTask.query.filter(
                ValidationTask.status == 'completed',
                ValidationTask.created_at.isnot(None),
                ValidationTask.completed_at.isnot(None)
            ).all()
            
            completion_times = []
            for task in completed_tasks:
                if task.created_at and task.completed_at:
                    delta = task.completed_at - task.created_at
                    completion_times.append(delta.total_seconds() / 3600)  # hours
            
            avg_completion_time = sum(completion_times) / len(completion_times) if completion_times else 0
            
            # Tasks by priority
            high_priority = ValidationTask.query.filter_by(priority=3, status='pending').count()
            medium_priority = ValidationTask.query.filter_by(priority=2, status='pending').count()
            low_priority = ValidationTask.query.filter_by(priority=1, status='pending').count()
            
            # Overdue tasks (pending > 24 hours)
            overdue_threshold = datetime.utcnow() - timedelta(hours=24)
            overdue_count = ValidationTask.query.filter(
                ValidationTask.status == 'pending',
                ValidationTask.created_at < overdue_threshold
            ).count()
            
            return {
                'total_tasks': pending_count + in_progress_count + completed_count + rejected_count,
                'status_breakdown': {
                    'pending': pending_count,
                    'in_progress': in_progress_count,
                    'completed': completed_count,
                    'rejected': rejected_count
                },
                'priority_breakdown': {
                    'high': high_priority,
                    'medium': medium_priority,
                    'low': low_priority
                },
                'avg_completion_time_hours': round(avg_completion_time, 2),
                'overdue_tasks': overdue_count,
                'completion_rate': round((completed_count / (completed_count + rejected_count)) * 100, 1) if (completed_count + rejected_count) > 0 else 0
            }
            
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to get task statistics: {str(e)}")
            return {}
    
    @staticmethod
    def reassign_overdue_tasks(hours_threshold: int = 48) -> int:
        """Reassign tasks that have been pending too long"""
        try:
            overdue_threshold = datetime.utcnow() - timedelta(hours=hours_threshold)
            
            overdue_tasks = ValidationTask.query.filter(
                ValidationTask.status == 'pending',
                ValidationTask.created_at < overdue_threshold
            ).all()
            
            reassigned_count = 0
            
            for task in overdue_tasks:
                # Try to reassign to different validator
                new_assignee = ValidationService._auto_assign_validator(task.document, task.task_type)
                
                if new_assignee and new_assignee != task.assigned_to:
                    old_assignee = task.assigned_to
                    task.assigned_to = new_assignee
                    task.assigned_at = datetime.utcnow()
                    task.priority = min(3, task.priority + 1)  # Increase priority
                    
                    # Log reassignment
                    AuditService.log_action(
                        user_id=None,
                        action='validation_task_reassigned',
                        entity_type='validation_task',
                        entity_id=task.id,
                        old_values={'assigned_to': old_assignee},
                        new_values={'assigned_to': new_assignee, 'reason': 'overdue_reassignment'}
                    )
                    
                    reassigned_count += 1
            
            if reassigned_count > 0:
                db.session.commit()
            
            logger = logging.getLogger(__name__)
            logger.info(f"Reassigned {reassigned_count} overdue validation tasks")
            
            return reassigned_count
            
        except Exception as e:
            logger = logging.getLogger(__name__)
            logger.error(f"Overdue task reassignment failed: {str(e)}")
            db.session.rollback()
            return 0
