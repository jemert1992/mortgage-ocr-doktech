import os
import logging
import fitz  # PyMuPDF
from typing import List, Dict, Any, Optional, Tuple
from PIL import Image
import io

class PDFService:
    """Universal PDF handling service"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def extract_text_from_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """Extract text from PDF using PyMuPDF"""
        try:
            doc = fitz.open(pdf_path)
            
            pages_text = []
            total_text = ""
            
            for page_num in range(doc.page_count):
                page = doc.load_page(page_num)
                text = page.get_text()
                
                pages_text.append({
                    'page_number': page_num + 1,
                    'text': text,
                    'char_count': len(text),
                    'word_count': len(text.split())
                })
                
                total_text += text + "\n\n--- PAGE BREAK ---\n\n"
            
            doc.close()
            
            return {
                'success': True,
                'text': total_text.strip(),
                'pages': pages_text,
                'page_count': len(pages_text),
                'total_chars': sum(p['char_count'] for p in pages_text),
                'total_words': sum(p['word_count'] for p in pages_text)
            }
            
        except Exception as e:
            self.logger.error(f"PDF text extraction failed: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'text': '',
                'pages': [],
                'page_count': 0
            }
    
    def convert_pdf_to_images(self, pdf_path: str, output_dir: str, dpi: int = 200) -> List[str]:
        """Convert PDF pages to images for OCR processing (optimized for speed)"""
        try:
            # HANDOFF LOGGING: PDF SERVICE ENTRY POINT
            self.logger.info(f"=== PDF SERVICE ENTRY POINT ===")
            self.logger.info(f"Received pdf_path: '{pdf_path}'")
            self.logger.info(f"Output directory: '{output_dir}'")
            self.logger.info(f"DPI setting: {dpi}")
            self.logger.info(f"File exists check: {os.path.exists(pdf_path) if pdf_path else 'No pdf_path'}")
            
            # Validate PDF path integrity
            if not pdf_path:
                raise Exception("PDF Service received empty pdf_path")
            if pdf_path.startswith('AIzaSy'):
                raise Exception(f"CRITICAL: PDF Service received API key as pdf_path: {pdf_path[:20]}...")
            if not os.path.exists(pdf_path):
                raise Exception(f"PDF file not found: {pdf_path}")
            doc = fitz.open(pdf_path)
            image_paths = []
            
            os.makedirs(output_dir, exist_ok=True)
            
            # Get page count for progress tracking
            total_pages = doc.page_count
            self.logger.info(f"Converting {total_pages} pages to images at {dpi} DPI")
            
            for page_num in range(total_pages):
                try:
                    page = doc.load_page(page_num)
                    
                    # Use lower DPI for faster processing while maintaining OCR quality
                    mat = fitz.Matrix(dpi/72, dpi/72)  # Scaling factor
                    pix = page.get_pixmap(matrix=mat, alpha=False)  # No alpha channel for speed
                    
                    # Save as PNG with optimized settings
                    image_path = os.path.join(output_dir, f"page_{page_num + 1:03d}.png")
                    pix.save(image_path)
                    image_paths.append(image_path)
                    
                    # Progress logging every 5 pages
                    if (page_num + 1) % 5 == 0 or page_num + 1 == total_pages:
                        self.logger.info(f"Converted page {page_num + 1}/{total_pages}")
                    
                    # Explicit memory cleanup
                    pix = None
                    page = None
                    
                except Exception as page_error:
                    self.logger.warning(f"Failed to convert page {page_num + 1}: {str(page_error)}")
                    continue
            
            doc.close()
            doc = None
            
            self.logger.info(f"Successfully converted {len(image_paths)} out of {total_pages} pages")
            return image_paths
            
        except Exception as e:
            self.logger.error(f"PDF to images conversion failed: {str(e)}")
            return []
    
    def extract_pdf_metadata(self, pdf_path: str) -> Dict[str, Any]:
        """Extract PDF metadata"""
        try:
            doc = fitz.open(pdf_path)
            metadata = doc.metadata
            
            # Get additional information
            page_count = doc.page_count
            
            # Calculate total file size
            file_size = os.path.getsize(pdf_path)
            
            doc.close()
            
            return {
                'success': True,
                'metadata': {
                    'title': metadata.get('title', ''),
                    'author': metadata.get('author', ''),
                    'subject': metadata.get('subject', ''),
                    'creator': metadata.get('creator', ''),
                    'producer': metadata.get('producer', ''),
                    'creation_date': metadata.get('creationDate', ''),
                    'modification_date': metadata.get('modDate', ''),
                    'keywords': metadata.get('keywords', ''),
                    'page_count': page_count,
                    'file_size': file_size,
                    'encrypted': metadata.get('encrypted', False)
                }
            }
            
        except Exception as e:
            self.logger.error(f"PDF metadata extraction failed: {str(e)}")
            return {
                'success': False,
                'error': str(e),
                'metadata': {}
            }
    
    def extract_images_from_pdf(self, pdf_path: str, output_dir: str) -> List[Dict[str, Any]]:
        """Extract embedded images from PDF"""
        try:
            doc = fitz.open(pdf_path)
            images_info = []
            
            os.makedirs(output_dir, exist_ok=True)
            
            for page_num in range(doc.page_count):
                page = doc.load_page(page_num)
                image_list = page.get_images(full=True)
                
                for img_index, img in enumerate(image_list):
                    try:
                        xref = img[0]
                        pix = fitz.Pixmap(doc, xref)
                        
                        if pix.n - pix.alpha < 4:  # Skip if not RGB or grayscale
                            img_filename = f"page_{page_num + 1:03d}_img_{img_index + 1:03d}.png"
                            img_path = os.path.join(output_dir, img_filename)
                            pix.save(img_path)
                            
                            images_info.append({
                                'page_number': page_num + 1,
                                'image_index': img_index + 1,
                                'filename': img_filename,
                                'path': img_path,
                                'width': pix.width,
                                'height': pix.height,
                                'colorspace': pix.colorspace.name if pix.colorspace else 'unknown'
                            })
                        
                        pix = None  # Free memory
                        
                    except Exception as img_error:
                        self.logger.warning(f"Failed to extract image {img_index} from page {page_num + 1}: {str(img_error)}")
            
            doc.close()
            
            self.logger.info(f"Extracted {len(images_info)} images from PDF")
            return images_info
            
        except Exception as e:
            self.logger.error(f"PDF image extraction failed: {str(e)}")
            return []
    
    def extract_tables_from_pdf(self, pdf_path: str) -> List[Dict[str, Any]]:
        """Extract table structures from PDF (basic implementation)"""
        try:
            doc = fitz.open(pdf_path)
            tables = []
            
            for page_num in range(doc.page_count):
                page = doc.load_page(page_num)
                
                # Find tables using text blocks and positioning
                blocks = page.get_text("dict")
                
                # This is a basic table detection - would need more sophisticated logic for production
                potential_tables = self._detect_table_structures(blocks, page_num + 1)
                tables.extend(potential_tables)
            
            doc.close()
            
            return tables
            
        except Exception as e:
            self.logger.error(f"PDF table extraction failed: {str(e)}")
            return []
    
    def _detect_table_structures(self, blocks: Dict[str, Any], page_number: int) -> List[Dict[str, Any]]:
        """Basic table structure detection"""
        # This is a simplified implementation
        # Production would use more sophisticated table detection algorithms
        
        tables = []
        
        try:
            # Look for blocks that might be table cells based on positioning
            text_blocks = []
            
            for block in blocks.get("blocks", []):
                if "lines" in block:
                    for line in block["lines"]:
                        for span in line.get("spans", []):
                            text_blocks.append({
                                'text': span.get('text', '').strip(),
                                'bbox': span.get('bbox', []),
                                'font': span.get('font', ''),
                                'size': span.get('size', 0)
                            })
            
            # Group blocks that might form table rows based on y-coordinates
            text_blocks.sort(key=lambda x: (x['bbox'][1], x['bbox'][0]))  # Sort by y, then x
            
            # Simple heuristic: if we have aligned blocks, might be a table
            if len(text_blocks) > 6:  # Minimum threshold for table detection
                # Group by similar y-coordinates (rows)
                rows = []
                current_row = []
                last_y = None
                
                for block in text_blocks:
                    y_coord = block['bbox'][1]
                    
                    if last_y is None or abs(y_coord - last_y) < 5:  # Same row threshold
                        current_row.append(block)
                    else:
                        if current_row:
                            rows.append(current_row)
                        current_row = [block]
                    
                    last_y = y_coord
                
                if current_row:
                    rows.append(current_row)
                
                # If we have multiple rows with similar column count, might be a table
                if len(rows) >= 3:
                    col_counts = [len(row) for row in rows]
                    avg_cols = sum(col_counts) / len(col_counts)
                    
                    if avg_cols >= 2:  # At least 2 columns on average
                        tables.append({
                            'page_number': page_number,
                            'row_count': len(rows),
                            'estimated_columns': int(avg_cols),
                            'bbox': self._calculate_table_bbox(rows),
                            'rows': [[cell['text'] for cell in row] for row in rows[:5]]  # First 5 rows as sample
                        })
        
        except Exception as e:
            self.logger.warning(f"Table detection failed for page {page_number}: {str(e)}")
        
        return tables
    
    def _calculate_table_bbox(self, rows: List[List[Dict]]) -> List[float]:
        """Calculate bounding box for detected table"""
        if not rows:
            return [0, 0, 0, 0]
        
        all_bboxes = []
        for row in rows:
            for cell in row:
                all_bboxes.append(cell['bbox'])
        
        if not all_bboxes:
            return [0, 0, 0, 0]
        
        min_x = min(bbox[0] for bbox in all_bboxes)
        min_y = min(bbox[1] for bbox in all_bboxes)
        max_x = max(bbox[2] for bbox in all_bboxes)
        max_y = max(bbox[3] for bbox in all_bboxes)
        
        return [min_x, min_y, max_x, max_y]
    
    def merge_pdfs(self, pdf_paths: List[str], output_path: str) -> bool:
        """Merge multiple PDFs into one"""
        try:
            merged_doc = fitz.open()
            
            for pdf_path in pdf_paths:
                if os.path.exists(pdf_path):
                    doc = fitz.open(pdf_path)
                    merged_doc.insert_pdf(doc)
                    doc.close()
                else:
                    self.logger.warning(f"PDF not found: {pdf_path}")
            
            merged_doc.save(output_path)
            merged_doc.close()
            
            self.logger.info(f"Merged {len(pdf_paths)} PDFs into {output_path}")
            return True
            
        except Exception as e:
            self.logger.error(f"PDF merge failed: {str(e)}")
            return False
    
    def split_pdf(self, pdf_path: str, output_dir: str, pages_per_split: int = 1) -> List[str]:
        """Split PDF into smaller documents"""
        try:
            doc = fitz.open(pdf_path)
            output_files = []
            
            os.makedirs(output_dir, exist_ok=True)
            
            total_pages = doc.page_count
            
            for start_page in range(0, total_pages, pages_per_split):
                end_page = min(start_page + pages_per_split - 1, total_pages - 1)
                
                # Create new document for this split
                split_doc = fitz.open()
                split_doc.insert_pdf(doc, from_page=start_page, to_page=end_page)
                
                # Save split document
                output_filename = f"split_{start_page + 1:03d}_{end_page + 1:03d}.pdf"
                output_path = os.path.join(output_dir, output_filename)
                split_doc.save(output_path)
                split_doc.close()
                
                output_files.append(output_path)
            
            doc.close()
            
            self.logger.info(f"Split PDF into {len(output_files)} files")
            return output_files
            
        except Exception as e:
            self.logger.error(f"PDF split failed: {str(e)}")
            return []
    
    def validate_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """Validate PDF file integrity"""
        try:
            if not os.path.exists(pdf_path):
                return {'valid': False, 'error': 'File does not exist'}
            
            # Check file size
            file_size = os.path.getsize(pdf_path)
            if file_size == 0:
                return {'valid': False, 'error': 'File is empty'}
            
            # Try to open with PyMuPDF
            doc = fitz.open(pdf_path)
            
            validation_info = {
                'valid': True,
                'page_count': doc.page_count,
                'file_size': file_size,
                'encrypted': doc.needs_pass,
                'metadata_available': bool(doc.metadata),
                'can_extract_text': True
            }
            
            # Test text extraction on first page
            if doc.page_count > 0:
                try:
                    first_page = doc.load_page(0)
                    text = first_page.get_text()
                    validation_info['first_page_text_length'] = len(text)
                except Exception:
                    validation_info['can_extract_text'] = False
            
            doc.close()
            
            return validation_info
            
        except Exception as e:
            return {
                'valid': False,
                'error': str(e)
            }
