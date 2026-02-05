import os
import json
import fitz  # PyMuPDF for PDF
from PIL import Image
import pytesseract
from langchain_community.document_loaders import (
    TextLoader,
    PyPDFLoader,
    UnstructuredWordDocumentLoader,
)
from langchain_core.documents import Document


# ----------------------------- Helpers -----------------------------
def sanitize_text(text: str) -> str:
    """Ensure text is UTF-8 clean."""
    return text.encode("utf-8", errors="ignore").decode("utf-8")


# ----------------------------- Document Loader -----------------------------
def load_document(path: str):
    ext = os.path.splitext(path)[1].lower()

    # Case 1: PDF
    if ext == ".pdf":
        loader = PyPDFLoader(path)
        docs = loader.load_and_split()
        full_text = " ".join(d.page_content for d in docs).strip()

        # Fallback: OCR if native PDF text is too small
        if len(full_text) < 100:
            ocr_docs = []
            pdf = fitz.open(path)
            for page in pdf:
                pix = page.get_pixmap()
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                txt = sanitize_text(pytesseract.image_to_string(img))
                ocr_docs.append(
                    Document(
                        page_content=txt,
                        metadata={"source": path, "page_number": page.number},
                    )
                )
            return ocr_docs

        # Clean text + metadata
        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            pg = d.metadata.get("page_number", d.metadata.get("page", None))
            d.metadata.update({"source": path, "page_number": pg})
        return docs

    # Case 2: DOCX
    elif ext == ".docx":
        loader = UnstructuredWordDocumentLoader(path)
        docs = loader.load()
        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            d.metadata.update({"source": path, "page_number": None})
        return docs

    # Case 3: TXT
    elif ext == ".txt":
        loader = TextLoader(path, encoding="utf-8")
        docs = loader.load()
        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            d.metadata.update({"source": path, "page_number": None})
        return docs

    # Case 4: Images (JPG, PNG, JPEG)
    elif ext in [".jpg", ".jpeg", ".png", ".tiff", ".bmp"]:
        img = Image.open(path)
        txt = sanitize_text(pytesseract.image_to_string(img))
        return [
            Document(page_content=txt, metadata={"source": path, "page_number": None})
        ]

    else:
        raise ValueError(f"Unsupported file type: {ext}")


# ----------------------------- Save Extracted Text -----------------------------
def save_extracted_text(docs, output_path: str):
    """Save extracted text from Document objects into a text file."""
    with open(output_path, "w", encoding="utf-8") as f:
        for d in docs:
            pg = d.metadata.get("page_number")
            if pg is not None:
                f.write(f"[Page {pg}]\n")
            f.write(d.page_content.strip() + "\n\n")
    print(f"✅ Extracted text saved to: {output_path}")


def save_extracted_markdown(docs, output_path: str):
    """Save extracted text from Document objects into a markdown file."""
    with open(output_path, "w", encoding="utf-8") as f:
        # Add header
        source_file = docs[0].metadata.get("source", "Unknown") if docs else "Unknown"
        f.write(f"# Document Extraction\n\n")
        f.write(f"**Source:** {os.path.basename(source_file)}\n\n")
        f.write("---\n\n")

        for d in docs:
            pg = d.metadata.get("page_number")
            if pg is not None:
                f.write(f"## Page {pg}\n\n")
            else:
                f.write(f"## Content\n\n")
            f.write(d.page_content.strip() + "\n\n")
    print(f"✅ Extracted markdown saved to: {output_path}")


def save_extracted_json(docs, output_path: str):
    """Save extracted text from Document objects into a JSON file."""
    json_data = {
        "metadata": {
            "source": docs[0].metadata.get("source", "Unknown") if docs else "Unknown",
            "total_pages": len(docs),
            "extraction_type": "document_text_extraction",
        },
        "pages": [],
    }

    for d in docs:
        page_data = {
            "page_number": d.metadata.get("page_number"),
            "content": d.page_content.strip(),
            "metadata": d.metadata,
        }
        json_data["pages"].append(page_data)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(json_data, f, indent=2, ensure_ascii=False)
    print(f"✅ Extracted JSON saved to: {output_path}")


def save_extracted_content(docs, base_output_path: str, formats=None):
    """
    Save extracted content in multiple formats.

    Args:
        docs: List of Document objects
        base_output_path: Base path without extension
        formats: List of formats to save ['txt', 'md', 'json']. If None, saves all formats.
    """
    if formats is None:
        formats = ["txt", "md", "json"]

    for fmt in formats:
        if fmt == "txt":
            save_extracted_text(docs, f"{base_output_path}.txt")
        elif fmt == "md":
            save_extracted_markdown(docs, f"{base_output_path}.md")
        elif fmt == "json":
            save_extracted_json(docs, f"{base_output_path}.json")
        else:
            print(f"⚠️ Unsupported format: {fmt}")


# ----------------------------- Main Processing Function -----------------------------
def process_document(input_file: str, output_formats=None):
    """
    Main function to process a document and extract text in multiple formats.
    This is the function that should be exposed via API endpoints.

    Args:
        input_file: Path to the input document
        output_formats: List of output formats ['txt', 'md', 'json']

    Returns:
        dict: Processing results with file paths and metadata
    """
    if not os.path.exists(input_file):
        return {"error": f"File not found: {input_file}"}

    try:
        # Extract document content
        docs = load_document(input_file)

        # Prepare output paths
        base_output = os.path.splitext(input_file)[0] + "_extracted"

        # Save in requested formats
        if output_formats is None:
            output_formats = ["txt", "md", "json"]

        save_extracted_content(docs, base_output, output_formats)

        # Prepare result
        result = {
            "success": True,
            "input_file": input_file,
            "total_pages": len(docs),
            "output_files": {},
            "preview": docs[0].page_content[:] if docs else "",
        }

        # Add output file paths
        for fmt in output_formats:
            result["output_files"][fmt] = f"{base_output}.{fmt}"

        return result

    except Exception as e:
        return {"error": str(e)}
