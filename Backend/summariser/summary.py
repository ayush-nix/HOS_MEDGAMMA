from typing import List, Optional
import os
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


def sanitize_text(text: str) -> str:
    return text.encode("utf-8", errors="replace").decode("utf-8")


def load_document(path: str) -> List[Document]:

    ext = os.path.splitext(path)[1].lower()
    docs = []

    try:
        if ext == ".pdf":
            loader = PyPDFLoader(path)
            docs = loader.load_and_split()
            # Check if the PDF text is sparse, indicating a scanned PDF
            full_text = " ".join(d.page_content for d in docs).strip()
            if len(full_text) < 200:  # Threshold for triggering OCR
                print("PDF text seems sparse, attempting OCR...")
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
            loader = UnstructuredWordDocumentLoader(path)
            docs = loader.load()
        else:
            loader = TextLoader(path, encoding="utf-8")
            docs = loader.load()

        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            pg = d.metadata.get("page_number", d.metadata.get("page", None))
            d.metadata.update({"source": path, "page_number": pg})

    except Exception as e:
        print(f"Error loading document {path}: {e}")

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

    def generate_summary( self, document_path: Optional[str] = None, text_input: Optional[str] = None, user_prompt: Optional[str] = "", word_count: Optional[int] = 100, num_paragraphs: Optional[int] = 2, ) -> str:
        if not document_path and not text_input: 
            return "Error: No document or text provided."
        
        docs = [] 
        if document_path: 
            docs = load_document(document_path)
        if docs: 
            full_text = "\n\n".join([doc.page_content for doc in docs]) 
        else: 
            full_text = sanitize_text(text_input or "")
        if not full_text.strip(): 
            return "Error: Document/Text is empty."
        prompt_template = """

        **Document Text:**
        {document_text}
        
        **Instructions:**  You are an expert summarizer. Your task is to generate a summary of the provided text based on the user's prompt and constraints.

        **User Prompt:**
        {user_prompt}

        **Constraints:**
        - summarize with Word Count= {word_count}
        - summarize with Number of Paragraphs= {num_paragraphs}

        Please FOLLOW to these constraints STRICTLY without adding extra paragraphs. just give the exact number of paragraphs as in {num_paragraphs}. Do not add extra /n/n apart from the asked number of paragraphs
        
        **Generated Summary:**
        """
        summary_prompt = ChatPromptTemplate.from_template(prompt_template) 
        summary_chain = summary_prompt | self.llm


        try: 
            result = summary_chain.invoke( { "user_prompt": user_prompt or "Summarize the document concisely.", "word_count": str(word_count), "num_paragraphs": str(num_paragraphs), "document_text": full_text, } ) 
            return result.content 
        except Exception as e: 
            print(f"An error occurred during summary generation: {e}") 
            return "Failed to generate summary due to an error."
           



if __name__ == "__main__":

    summarizer = DocumentSummarizer()

    doc_path = "generated_document (1).docx"  # Change to your document path

    custom_prompt = "Provide a concise overview of the main topic discussed in the document."
    summary = summarizer.generate_summary(
        document_path=doc_path,
        user_prompt=custom_prompt,
        word_count=70,
        num_paragraphs=2,
    )

    print("\n--- SUMMARY ---")
    print(summary)
    print("---------------")