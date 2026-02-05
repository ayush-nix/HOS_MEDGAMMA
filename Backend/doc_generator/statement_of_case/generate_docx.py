from io import BytesIO
import os
import shutil
import subprocess
import tempfile
import logging
import asyncio

# Setup basic logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

from .perfect_format_generator import PerfectFormatGenerator

def _create_base_docx_content(data: dict):
    """Generate SOC document with perfect formatting using PerfectFormatGenerator only."""
    logging.info("Using PerfectFormatGenerator for document creation.")
    from config import Config
    generator = PerfectFormatGenerator(formatting_file_path=Config.FORMATTING_ANALYSIS_FILE)
    result = generator.create_document_with_perfect_formatting(data)
    logging.info("✓ PerfectFormatGenerator successfully used for document generation.")
    return result


# Fallback formatter removed as per requirement. PerfectFormatGenerator is mandatory.

def _generate_docx_file(data: dict):
    """Generate DOCX file stream"""
    doc, heading = _create_base_docx_content(data)
    docx_stream = BytesIO()
    doc.save(docx_stream)
    docx_stream.seek(0)
    return docx_stream, heading

def _convert_docx_to_pdf(docx_stream: BytesIO, heading: str):
    """Convert DOCX stream to PDF using LibreOffice"""
    temp_docx_path = None
    temp_pdf_path = None
    try:
        # Create temporary file for DOCX
        with tempfile.NamedTemporaryFile(suffix='.docx', delete=False) as temp_docx:
            temp_docx.write(docx_stream.getvalue())
            temp_docx_path = temp_docx.name
        
        output_dir = os.path.dirname(temp_docx_path)
        
        # Check if LibreOffice is available
        if not shutil.which("libreoffice"):
            raise FileNotFoundError("LibreOffice is not installed or not in the system's PATH. PDF conversion is not possible.")

        # Convert using LibreOffice headless mode
        cmd = [
            'libreoffice',
            '--headless',
            '--convert-to', 'pdf',
            '--outdir', output_dir,
            temp_docx_path
        ]
        
        logging.info(f"Running command: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        
        temp_pdf_path = os.path.join(output_dir, os.path.basename(temp_docx_path).replace('.docx', '.pdf'))

        if result.returncode == 0 and os.path.exists(temp_pdf_path):
            logging.info("LibreOffice conversion successful.")
            with open(temp_pdf_path, 'rb') as pdf_file:
                pdf_stream = BytesIO(pdf_file.read())
            pdf_stream.seek(0)
            return pdf_stream, heading
        else:
            error_message = f"LibreOffice conversion failed. Return code: {result.returncode}. Stderr: {result.stderr}"
            logging.error(error_message)
            raise Exception(error_message)
            
    except FileNotFoundError as e:
        logging.error(str(e))
        raise e
    except subprocess.TimeoutExpired:
        logging.error("LibreOffice conversion timed out after 60 seconds.")
        raise Exception("PDF conversion timed out")
    except Exception as e:
        logging.error(f"An unexpected error occurred during PDF conversion: {e}")
        raise
    finally:
        # Clean up temporary files
        if temp_docx_path and os.path.exists(temp_docx_path):
            os.unlink(temp_docx_path)
        if temp_pdf_path and os.path.exists(temp_pdf_path):
            os.unlink(temp_pdf_path)

async def generate_soc_file(data: dict, file_type: str):
    """Generate SOC file in requested format."""
    docx_stream, heading = _generate_docx_file(data)
    if file_type.lower() == "pdf":
        return await asyncio.to_thread(_convert_docx_to_pdf, docx_stream, heading)
    else:
        return docx_stream, heading