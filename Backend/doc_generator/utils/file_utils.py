"""File utility functions for document processing."""
import os
import re
import docx
import pypdf
import pytesseract
from pdf2image import convert_from_path
from typing import Optional


def sanitize_filename(filename: str) -> str:
    """
    Sanitize filename to remove or replace characters that can't be encoded in latin-1.
    
    Args:
        filename: Original filename
        
    Returns:
        Sanitized filename safe for use in HTTP headers
    """
    if not filename:
        return "document"
    
    # Replace problematic Unicode characters with ASCII equivalents
    replacements = {
        '–': '-',  # en dash
        '—': '-',  # em dash
        ''': "'",  # left single quote
        ''': "'",  # right single quote
        '"': '"',  # left double quote
        '"': '"',  # right double quote
    }
    
    for unicode_char, ascii_char in replacements.items():
        filename = filename.replace(unicode_char, ascii_char)
    
    # Remove any remaining non-ASCII characters
    filename = ''.join(char if ord(char) < 128 else '_' for char in filename)
    
    # Remove problematic filename characters
    filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
    
    # Clean up spaces
    filename = re.sub(r'\s+', '_', filename.strip())
    
    return filename or "document"


def extract_content_from_file(file_path: str) -> str:
    """
    Extract text content from various file formats.
    
    Supports:
    - .txt: Direct text reading
    - .docx: Extract paragraphs using python-docx
    - .pdf: Text extraction using pypdf, with OCR fallback if needed
    
    Args:
        file_path: Path to the file to extract content from
        
    Returns:
        Extracted text content as string
    """
    print(f"--- Extracting content from {file_path} ---")
    content = ""
    
    try:
        _, extension = os.path.splitext(file_path)
        extension = extension.lower()

        if extension == ".txt":
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

        elif extension == ".docx":
            doc = docx.Document(file_path)
            content = "\n".join([para.text for para in doc.paragraphs])

        elif extension == ".pdf":
            pdf_reader = pypdf.PdfReader(file_path)
            for page in pdf_reader.pages:
                content += page.extract_text() or ""

            # Fallback to OCR if minimal text extracted
            if len(content.strip()) < 100:
                print("Minimal text extracted. Attempting OCR...")
                ocr_content = ""
                images = convert_from_path(file_path)
                for i, image in enumerate(images):
                    print(f"OCR processing page {i+1}/{len(images)}")
                    ocr_content += pytesseract.image_to_string(image) + "\n"
                content = ocr_content

    except FileNotFoundError:
        print(f"Error: File not found at {file_path}")
        return ""
    except Exception as e:
        print(f"An error occurred while processing the file: {e}")
        return ""

    print("--- Content extraction complete ---")
    return content

