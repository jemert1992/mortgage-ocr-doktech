"""
Document Assembly Service
Creates custom PDFs with only pages needed to fulfill lender requirements
"""

import os
import logging
import fitz  # PyMuPDF
from typing import Dict, List, Any
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch

class DocumentAssemblyService:
    """Service for assembling custom PDFs based on requirement fulfillment"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def assemble_custom_document(self, 
                                source_pdf_path: str, 
                                page_correlations: Dict[str, Any],
                                output_path: str,
                                include_summary: bool = True) -> Dict[str, Any]:
        """
        Assemble a custom PDF with only pages needed for requirements
        
        Args:
            source_pdf_path: Path to original PDF
            page_correlations: Results from page correlation service
            output_path: Where to save the assembled PDF
            include_summary: Whether to include summary page
            
        Returns:
            Dict with assembly results
        """
        self.logger.info(f"📦 Assembling custom document from {source_pdf_path}")
        
        try:
            if not page_correlations.get('success'):
                return {
                    'success': False,
                    'error': 'Page correlations failed'
                }
            
            minimal_pages = page_correlations.get('minimal_page_set', [])
            correlations = page_correlations.get('correlations', [])
            
            if not minimal_pages:
                return {
                    'success': False,
                    'error': 'No pages identified for requirements'
                }
            
            # Open source PDF
            source_doc = fitz.open(source_pdf_path)
            
            # Create new PDF
            assembled_doc = fitz.open()  # Create empty PDF
            
            # Add summary page if requested
            summary_page_added = False
            if include_summary:
                summary_page_added = self._add_summary_page(assembled_doc, correlations, minimal_pages)
            
            # Add required pages in order
            pages_added = []
            for page_num in sorted(minimal_pages):
                # PyMuPDF uses 0-based indexing
                pdf_page_index = page_num - 1
                
                if 0 <= pdf_page_index < source_doc.page_count:
                    # Copy page from source to assembled document
                    assembled_doc.insert_pdf(source_doc, from_page=pdf_page_index, to_page=pdf_page_index)
                    pages_added.append(page_num)
                    self.logger.info(f"📄 Added page {page_num}")
            
            # Save assembled document
            assembled_doc.save(output_path)
            assembled_doc.close()
            source_doc.close()
            
            # Calculate statistics
            original_page_count = source_doc.page_count if 'source_doc' in locals() else 0
            assembled_page_count = len(pages_added) + (1 if summary_page_added else 0)
            reduction_percentage = ((original_page_count - assembled_page_count) / original_page_count * 100) if original_page_count > 0 else 0
            
            self.logger.info(f"✅ Assembly complete: {assembled_page_count} pages (reduced by {reduction_percentage:.1f}%)")
            
            return {
                'success': True,
                'output_path': output_path,
                'original_page_count': original_page_count,
                'assembled_page_count': assembled_page_count,
                'pages_included': pages_added,
                'reduction_percentage': reduction_percentage,
                'summary_page_included': summary_page_added,
                'requirements_fulfilled': len(correlations)
            }
            
        except Exception as e:
            self.logger.error(f"Document assembly failed: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _add_summary_page(self, assembled_doc: fitz.Document, correlations: List[Dict[str, Any]], minimal_pages: List[int]) -> bool:
        """Add a summary page mapping requirements to pages"""
        try:
            # Create a temporary PDF for the summary page using ReportLab
            temp_summary_path = "/tmp/summary_page.pdf"
            
            # Create summary content
            doc = SimpleDocTemplate(temp_summary_path, pagesize=letter)
            styles = getSampleStyleSheet()
            story = []
            
            # Title
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontSize=16,
                spaceAfter=20,
                textColor=colors.darkblue
            )
            story.append(Paragraph("Lender Requirements Summary", title_style))
            story.append(Spacer(1, 12))
            
            # Summary stats
            stats_style = styles['Normal']
            story.append(Paragraph(f"<b>Total Requirements:</b> {len(correlations)}", stats_style))
            story.append(Paragraph(f"<b>Pages Included:</b> {len(minimal_pages)}", stats_style))
            story.append(Paragraph(f"<b>Pages:</b> {', '.join(map(str, minimal_pages))}", stats_style))
            story.append(Spacer(1, 20))
            
            # Requirements table
            if correlations:
                # Create table data
                table_data = [['Requirement', 'Type', 'Fulfilling Pages']]
                
                for corr in correlations:
                    req_text = corr.get('requirement_text', '')[:60] + '...' if len(corr.get('requirement_text', '')) > 60 else corr.get('requirement_text', '')
                    req_type = corr.get('requirement_type', 'General')
                    fulfilling_pages = ', '.join(map(str, corr.get('fulfilling_pages', [])))
                    
                    table_data.append([req_text, req_type, fulfilling_pages])
                
                # Create and style table
                table = Table(table_data, colWidths=[4*inch, 1*inch, 1.5*inch])
                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 10),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                    ('FONTSIZE', (0, 1), (-1, -1), 8),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black)
                ]))
                
                story.append(table)
            
            # Build the PDF
            doc.build(story)
            
            # Insert the summary page at the beginning
            summary_doc = fitz.open(temp_summary_path)
            assembled_doc.insert_pdf(summary_doc, from_page=0, to_page=0)
            summary_doc.close()
            
            # Clean up temp file
            if os.path.exists(temp_summary_path):
                os.remove(temp_summary_path)
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to add summary page: {str(e)}")
            return False
    
    def create_requirement_fulfillment_report(self, correlations: List[Dict[str, Any]], output_path: str) -> Dict[str, Any]:
        """Create a detailed report of requirement fulfillment"""
        try:
            doc = SimpleDocTemplate(output_path, pagesize=letter)
            styles = getSampleStyleSheet()
            story = []
            
            # Title
            title_style = ParagraphStyle(
                'ReportTitle',
                parent=styles['Heading1'],
                fontSize=18,
                spaceAfter=30,
                textColor=colors.darkblue,
                alignment=1  # Center
            )
            story.append(Paragraph("Lender Requirements Fulfillment Report", title_style))
            story.append(Spacer(1, 20))
            
            # Executive Summary
            story.append(Paragraph("<b>Executive Summary</b>", styles['Heading2']))
            
            total_requirements = len(correlations)
            fulfilled_requirements = len([c for c in correlations if c.get('fulfilling_pages')])
            fulfillment_rate = (fulfilled_requirements / total_requirements * 100) if total_requirements > 0 else 0
            
            story.append(Paragraph(f"Total Requirements Identified: {total_requirements}", styles['Normal']))
            story.append(Paragraph(f"Requirements with Fulfilling Pages: {fulfilled_requirements}", styles['Normal']))
            story.append(Paragraph(f"Fulfillment Rate: {fulfillment_rate:.1f}%", styles['Normal']))
            story.append(Spacer(1, 20))
            
            # Detailed breakdown by requirement type
            story.append(Paragraph("<b>Requirements by Type</b>", styles['Heading2']))
            
            # Group by requirement type
            by_type = {}
            for corr in correlations:
                req_type = corr.get('requirement_type', 'General')
                if req_type not in by_type:
                    by_type[req_type] = []
                by_type[req_type].append(corr)
            
            for req_type, type_correlations in by_type.items():
                story.append(Paragraph(f"<b>{req_type} Requirements ({len(type_correlations)})</b>", styles['Heading3']))
                
                for i, corr in enumerate(type_correlations, 1):
                    req_text = corr.get('requirement_text', '')
                    fulfilling_pages = corr.get('fulfilling_pages', [])
                    score = corr.get('fulfillment_score', 0)
                    
                    story.append(Paragraph(f"{i}. {req_text}", styles['Normal']))
                    
                    if fulfilling_pages:
                        story.append(Paragraph(f"   → Fulfilled by pages: {', '.join(map(str, fulfilling_pages))} (Score: {score:.2f})", styles['Normal']))
                    else:
                        story.append(Paragraph(f"   → <font color='red'>No fulfilling pages found</font>", styles['Normal']))
                    
                    story.append(Spacer(1, 6))
                
                story.append(Spacer(1, 12))
            
            # Build the report
            doc.build(story)
            
            return {
                'success': True,
                'output_path': output_path,
                'total_requirements': total_requirements,
                'fulfilled_requirements': fulfilled_requirements,
                'fulfillment_rate': fulfillment_rate
            }
            
        except Exception as e:
            self.logger.error(f"Failed to create fulfillment report: {str(e)}")
            return {
                'success': False,
                'error': str(e)
            }