from typing import List, Optional
import os
import logging
import fitz  # PyMuPDF
from PIL import Image
import pytesseract
from langchain_community.document_loaders import (
    TextLoader,
    PyPDFLoader,
    UnstructuredWordDocumentLoader,
)
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_community.chat_models import ChatOllama
from config import Config


logger = logging.getLogger(__name__)

def sanitize_text(text: str) -> str:
    return text.encode("utf-8", errors="replace").decode("utf-8")


def load_document(path: str) -> List[Document]:

    ext = os.path.splitext(path)[1].lower()
    docs = []

    try:
        if ext == ".pdf":
            logger.info(f"Loading PDF document: {path}")
            loader = PyPDFLoader(path)
            docs = loader.load_and_split()
            # Check if the PDF text is sparse, indicating a scanned PDF
            full_text = " ".join(d.page_content for d in docs).strip()
            if len(full_text) < 200:  # Threshold for triggering OCR
                logger.info(f"PDF text sparse (length: {len(full_text)}), triggering OCR for {path}")
                ocr_docs = []
                pdf = fitz.open(path)
                for page in pdf:
                    pix = page.get_pixmap()
                    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    txt = sanitize_text(pytesseract.image_to_string(img))
                    ocr_docs.append(
                        Document(
                            page_content=txt,
                            metadata={"source": path, "page_number": page.number + 1},
                        )
                    )
                return ocr_docs
        elif ext == ".docx":
            logger.info(f"Loading DOCX document: {path}")
            loader = UnstructuredWordDocumentLoader(path)
            docs = loader.load()
            for d in docs:
                d.page_content = sanitize_text(d.page_content)
                d.metadata.update({"source": path, "page_number": None})
            return docs
        elif ext == ".doc":
            # LibreOffice conversion avoids "not a zip archive (so not a docx file)" when parsing legacy .doc.
            logger.info(f"Converting legacy DOC to DOCX via LibreOffice: {path}")
            import subprocess, tempfile, shutil
            tmp_dir = tempfile.mkdtemp()
            try:
                result = subprocess.run(
                    ["libreoffice", "--headless", "--convert-to", "docx", "--outdir", tmp_dir, path],
                    capture_output=True, text=True, timeout=300
                )
                if result.returncode != 0:
                    raise RuntimeError(f"LibreOffice conversion failed: {result.stderr}")

                converted = [f for f in os.listdir(tmp_dir) if f.lower().endswith(".docx")]
                if not converted:
                    raise RuntimeError("LibreOffice produced no .docx output")

                converted_path = os.path.join(tmp_dir, converted[0])
                loader = UnstructuredWordDocumentLoader(converted_path)
                docs = loader.load()
                for d in docs:
                    d.page_content = sanitize_text(d.page_content)
                    d.metadata.update({"source": path, "page_number": None})
                return docs
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
        elif ext == ".pptx":
            logger.info(f"Loading PPTX document: {path}")
            loader = UnstructuredPowerPointLoader(path)
            docs = loader.load()
        elif ext == ".ppt":
            # Legacy .ppt (binary) — convert to .pptx via LibreOffice first
            logger.info(f"Converting legacy PPT to PPTX via LibreOffice: {path}")
            import subprocess, tempfile, shutil
            tmp_dir = tempfile.mkdtemp()
            try:
                result = subprocess.run(
                    ["libreoffice", "--headless", "--convert-to", "pptx", "--outdir", tmp_dir, path],
                    capture_output=True, text=True, timeout=300
                )
                if result.returncode != 0:
                    raise RuntimeError(f"LibreOffice conversion failed: {result.stderr}")
                # Find the converted file
                converted = [f for f in os.listdir(tmp_dir) if f.endswith(".pptx")]
                if not converted:
                    raise RuntimeError("LibreOffice produced no .pptx output")
                converted_path = os.path.join(tmp_dir, converted[0])
                logger.info(f"Converted to: {converted_path}")
                loader = UnstructuredPowerPointLoader(converted_path)
                docs = loader.load()
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
        else:
            logger.info(f"Loading text document: {path}")
            loader = TextLoader(path, encoding="utf-8")
            docs = loader.load()

        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            pg = d.metadata.get("page_number", d.metadata.get("page", None))
            d.metadata.update({"source": path, "page_number": pg})

    except Exception as e:
        logger.error(f"Error loading document {path}: {e}")

    return docs


class DocumentSummarizer:


    def __init__(self):
 
        self.llm = ChatOllama(
            model=Config.GENERATIVE_MODEL,
            temperature=Config.GENERATIVE_TEMPERATURE,
            base_url=Config.GENERATIVE_BASE_URL,
            num_ctx=Config.GENERATIVE_NUM_CTX,
        )
        print(f"DocumentSummarizer initialized with model: {Config.GENERATIVE_MODEL}")

    def generate_summary( self, document_path: Optional[str] = None, text_input: Optional[str] = None, user_prompt: Optional[str] = "", word_count: Optional[int] = 100, file_hash: Optional[str] = None, file_cache: Optional[dict] = None, ) -> str:
        if not document_path and not text_input: 
            return "Error: No document or text provided."
        
        docs = [] 
        if document_path: 
            docs = load_document(document_path)
        if docs: 
            full_text = "\n\n".join([doc.page_content for doc in docs])
            # Cache the extracted text for future reuse
            if file_hash and file_cache is not None:
                import time
                file_cache[file_hash] = (time.time(), full_text)
                logger.info(f"Cached extracted text for hash: {file_hash}")
        else: 
            full_text = sanitize_text(text_input or "")
        if not full_text.strip(): 
            return "Error: Document/Text is empty."
        prompt_template = """You are an expert document summarizer.

**Document Text:**
{document_text}

**User Instructions:**
{user_prompt}

**CRITICAL — Word Count Requirement:**
Your summary MUST be approximately {word_count} words long. This is very important.
- A higher word count means you should include more detail, examples, and explanations from the document.
- A lower word count means you should be more concise and cover only the key points.

**Formatting:**
- If the user's instructions specify a format (tabular, bullet points, topic-wise, numbered list, etc.), follow that format.
- Otherwise, use clear paragraphs with proper Markdown formatting.
- The user's instructions always take highest priority.

**IMPORTANT: Output ONLY the summary itself. Do NOT write "Word count", "Word Count: X", "Summary:", or any other labels or meta-information. Your response must contain nothing but the actual summary.**

**Summary:**
"""
        summary_prompt = ChatPromptTemplate.from_template(prompt_template) 
        summary_chain = summary_prompt | self.llm


        try: 
            logger.info(f"Invoking LLM for summary (target word count: {word_count})")
            result = summary_chain.invoke( { "user_prompt": user_prompt or "Summarize the document concisely.", "word_count": str(word_count), "document_text": full_text, } ) 
            logger.info("LLM summary generation successful")
            return result.content 
        except Exception as e: 
            logger.error(f"An error occurred during summary generation: {e}") 
            return "Failed to generate summary due to an error."
           



if __name__ == "__main__":

    summarizer = DocumentSummarizer()

    doc_path = "generated_document (1).docx"  # Change to your document path

    custom_prompt = "Provide a concise overview of the main topic discussed in the document."
    summary = summarizer.generate_summary(
        document_path=doc_path,
        user_prompt=custom_prompt,
        word_count=70,
    )

    print("\n--- SUMMARY ---")
    print(summary)
    print("---------------")