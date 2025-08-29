import os
import json
import logging
from typing import Dict, Any, List
from google import genai
from google.genai import types
from pydantic import BaseModel

class GeminiService:
    """Advanced document analysis using Google Gemini AI"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.api_key = os.environ.get("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY environment variable is required")
        
        # Initialize Gemini client with the latest model
        self.client = genai.Client(api_key=self.api_key)
        self.model = "gemini-2.0-flash-thinking-exp"  # Latest Gemini model
        
        self.logger.info("Gemini service initialized successfully")
    
    def analyze_document_image(self, image_path: str) -> Dict[str, Any]:
        """Perform advanced document analysis on an image using Gemini's vision capabilities"""
        try:
            with open(image_path, "rb") as f:
                image_bytes = f.read()
                
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=[
                        types.Part.from_bytes(
                            data=image_bytes,
                            mime_type="image/jpeg",
                        ),
                        """Analyze this document image with extreme detail and intelligence. Provide:

1. DOCUMENT TYPE: Identify the exact type of document
2. STRUCTURE ANALYSIS: Describe the layout, sections, and organization
3. TEXT EXTRACTION: Extract all readable text with high accuracy
4. KEY INFORMATION: Identify critical data points, numbers, dates, names
5. REQUIREMENTS: Extract any requirements, conditions, or obligations mentioned
6. COMPLIANCE ELEMENTS: Identify regulatory or compliance-related content
7. QUALITY ASSESSMENT: Rate the document quality and readability
8. CONTEXT UNDERSTANDING: Provide intelligent interpretation of the document's purpose

Format your response as structured JSON with these sections.""",
                    ],
                )
                
                if response.text:
                    return self._parse_gemini_response(response.text)
                else:
                    return self._create_error_response("Empty response from Gemini")
                    
        except Exception as e:
            self.logger.error(f"Gemini document analysis failed: {str(e)}")
            return self._create_error_response(str(e))
    
    def extract_requirements_intelligent(self, text: str, document_context: str = "") -> Dict[str, Any]:
        """Use Gemini's superior intelligence to extract requirements from document text"""
        try:
            prompt = f"""You are the world's most intelligent document requirements extraction system. 

DOCUMENT CONTEXT: {document_context}

DOCUMENT TEXT:
{text}

Your task is to extract ALL requirements, obligations, conditions, and actionable items from this document with extreme intelligence and accuracy. Think deeply about:

1. Explicit requirements (clearly stated)
2. Implicit requirements (implied or inferred)
3. Conditional requirements (if-then scenarios)
4. Compliance requirements (regulatory, legal)
5. Process requirements (steps, procedures)
6. Timeline requirements (deadlines, durations)
7. Quality requirements (standards, specifications)
8. Stakeholder requirements (roles, responsibilities)

Provide your analysis as structured JSON with:
- requirements: array of requirement objects with id, text, type, priority, category
- compliance_items: regulatory or legal obligations
- deadlines: time-sensitive requirements
- stakeholders: parties involved and their obligations
- risk_factors: potential compliance or execution risks
- recommendations: intelligent suggestions for implementation

Be incredibly thorough and intelligent in your analysis."""

            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                ),
            )

            if response.text:
                return json.loads(response.text)
            else:
                return {"error": "Empty response from Gemini"}
                
        except Exception as e:
            self.logger.error(f"Gemini requirements extraction failed: {str(e)}")
            return {"error": str(e)}
    
    def document_intelligence_summary(self, ocr_text: str, image_analysis: Dict[str, Any]) -> Dict[str, Any]:
        """Generate an intelligent summary combining OCR and visual analysis"""
        try:
            prompt = f"""You are an incredibly intelligent document analysis AI. Combine these inputs to create a comprehensive document intelligence report:

OCR TEXT:
{ocr_text}

VISUAL ANALYSIS:
{json.dumps(image_analysis, indent=2)}

Create an intelligent synthesis that provides:
1. DOCUMENT SUMMARY: High-level overview and purpose
2. CRITICAL INSIGHTS: Most important findings and implications
3. CONFIDENCE ASSESSMENT: Overall quality and reliability of analysis
4. ACTION ITEMS: Specific next steps or follow-up requirements
5. RISK ASSESSMENT: Potential issues or concerns identified
6. INTELLIGENCE RATING: Your assessment of how well you understood the document

Format as clean, structured JSON."""

            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                ),
            )

            if response.text:
                return json.loads(response.text)
            else:
                return {"error": "Empty response from Gemini"}
                
        except Exception as e:
            self.logger.error(f"Gemini document intelligence summary failed: {str(e)}")
            return {"error": str(e)}
    
    def classify_document_advanced(self, text: str, image_path: str = None) -> Dict[str, Any]:
        """Advanced document classification using multimodal analysis"""
        try:
            contents = []
            
            # Add image if provided
            if image_path and os.path.exists(image_path):
                with open(image_path, "rb") as f:
                    image_bytes = f.read()
                    contents.append(
                        types.Part.from_bytes(
                            data=image_bytes,
                            mime_type="image/jpeg",
                        )
                    )
            
            # Add classification prompt
            contents.append(f"""Perform advanced document classification with extreme intelligence:

DOCUMENT TEXT:
{text}

Classify this document with comprehensive analysis:

1. PRIMARY TYPE: Main document category (contract, invoice, report, etc.)
2. SECONDARY TYPE: Specific subtype or variant
3. INDUSTRY: Business sector or domain
4. PURPOSE: Primary function and intent
5. COMPLEXITY: Document sophistication level
6. URGENCY: Time-sensitivity assessment
7. STAKEHOLDERS: Key parties involved
8. REGULATORY CONTEXT: Compliance framework if applicable
9. CONFIDENCE: Your certainty in this classification
10. SIMILAR DOCUMENTS: Related document types

Provide as structured JSON with detailed reasoning.""")

            response = self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                ),
            )

            if response.text:
                return json.loads(response.text)
            else:
                return {"error": "Empty response from Gemini"}
                
        except Exception as e:
            self.logger.error(f"Gemini document classification failed: {str(e)}")
            return {"error": str(e)}
    
    def _parse_gemini_response(self, response_text: str) -> Dict[str, Any]:
        """Parse and structure Gemini's response"""
        try:
            # Try to parse as JSON first
            if response_text.strip().startswith('{'):
                return json.loads(response_text)
            
            # If not JSON, create structured response
            return {
                "analysis": response_text,
                "confidence": 0.9,  # High confidence for Gemini
                "engine": "gemini",
                "model": self.model
            }
        except json.JSONDecodeError:
            return {
                "analysis": response_text,
                "confidence": 0.9,
                "engine": "gemini",
                "model": self.model,
                "note": "Response was not JSON formatted"
            }
    
    def _create_error_response(self, error_message: str) -> Dict[str, Any]:
        """Create a standardized error response"""
        return {
            "error": error_message,
            "confidence": 0.0,
            "engine": "gemini",
            "model": self.model
        }