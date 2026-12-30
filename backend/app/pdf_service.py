import hashlib
import io
import ntpath
import posixpath
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree as ET

import pymupdf
from fastapi import HTTPException, UploadFile, status

from app.storage_service import LocalStorageBackend, StorageBackend

PDF_SIGNATURE = b"%PDF-"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"
OLE2_DOC_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP_SIGNATURES = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
DOCX_MIME_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

READ_CHUNK_SIZE = 64 * 1024  # 64 KB
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._\- ()]+")


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    text_content: str
    char_count: int


@dataclass(frozen=True)
class ProcessedPdf:
    document_id: str
    original_filename: str
    stored_filename: str
    stored_path: Path
    file_size_bytes: int
    page_count: int
    sha256_hash: str
    pages: list[ExtractedPage]
    status: str = "extracted"


def _is_valid_docx_archive(raw_bytes: bytes) -> bool:
    """Return True if raw_bytes is a valid ZIP archive containing DOCX markers."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            names = set(zf.namelist())
            return "[Content_Types].xml" in names and "word/document.xml" in names
    except Exception:
        return False


def _extract_docx_text_and_tables(raw_bytes: bytes) -> str:
    """Extract paragraph text and table rows from a DOCX file using stdlib XML parsing."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            xml_bytes = zf.read("word/document.xml")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or corrupted DOCX file. Could not read document content.",
        ) from exc

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or corrupted DOCX XML structure.",
        ) from exc

    body = root.find(f"{WORD_NS}body")
    if body is None:
        return ""

    blocks: list[str] = []

    def _paragraph_text(p_elem: ET.Element) -> str:
        parts: list[str] = []
        for elem in p_elem.iter():
            if elem.tag == f"{WORD_NS}t" and elem.text:
                parts.append(elem.text)
            elif elem.tag == f"{WORD_NS}tab":
                parts.append("\t")
            elif elem.tag == f"{WORD_NS}br":
                parts.append("\n")
        return "".join(parts).strip()

    for child in body:
        if child.tag == f"{WORD_NS}p":
            txt = _paragraph_text(child)
            if txt:
                blocks.append(txt)
        elif child.tag == f"{WORD_NS}tbl":
            for row in child.findall(f"{WORD_NS}tr"):
                cells: list[str] = []
                for cell in row.findall(f"{WORD_NS}tc"):
                    cell_parts = [
                        _paragraph_text(p) for p in cell.findall(f"{WORD_NS}p")
                    ]
                    cells.append(" ".join(part for part in cell_parts if part).strip())
                if any(cells):
                    blocks.append(" | ".join(cells))

    return "\n".join(blocks).strip()


def detect_file_type(raw_bytes: bytes) -> tuple[str, str] | None:
    """Return (extension, mime_type) based on magic file signature, or None if unsupported."""
    if raw_bytes.startswith(PDF_SIGNATURE):
        return ".pdf", "application/pdf"
    if raw_bytes.startswith(PNG_SIGNATURE):
        return ".png", "image/png"
    if raw_bytes.startswith(JPEG_SIGNATURE):
        return ".jpg", "image/jpeg"
    if len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        return ".webp", "image/webp"
    if raw_bytes.startswith(ZIP_SIGNATURES) and _is_valid_docx_archive(raw_bytes):
        return ".docx", DOCX_MIME_TYPE
    return None


def sanitize_display_filename(raw_name: str | None) -> str:
    """Return a safe display-only basename (never used as a disk path)."""
    if not raw_name:
        return "document.pdf"
    base = posixpath.basename(ntpath.basename(raw_name)).strip()
    base = _SAFE_NAME_RE.sub("_", base).strip(". ")
    if not base:
        return "document.pdf"
    if len(base) > 255:
        stem, dot, ext = base.rpartition(".")
        if dot and len(ext) <= 10:
            base = f"{stem[: 255 - len(ext) - 1]}.{ext}"
        else:
            base = base[:255]
    return base


async def read_upload_with_limit(file: UploadFile, max_bytes: int) -> bytes:
    """Read upload stream in chunks and reject immediately if over max_bytes."""
    buffer = bytearray()
    while True:
        chunk = await file.read(READ_CHUNK_SIZE)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds the maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
            )
    return bytes(buffer)


def _persist_file(
    raw_bytes: bytes,
    ext: str,
    mime_type: str,
    original_filename: str | None,
    upload_dir: Path,
    page_count: int,
    extracted_pages: list[ExtractedPage],
    doc_status: str,
    storage: StorageBackend | None = None,
) -> ProcessedPdf:
    document_id = str(uuid4())
    stored_filename = f"{uuid4().hex}{ext}"
    safe_original_name = sanitize_display_filename(original_filename)
    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()

    active_storage = storage if storage is not None else LocalStorageBackend(upload_dir)
    active_storage.put(stored_filename, raw_bytes, mime_type)
    stored_path = (upload_dir / stored_filename).resolve()

    return ProcessedPdf(
        document_id=document_id,
        original_filename=safe_original_name,
        stored_filename=stored_filename,
        stored_path=stored_path,
        file_size_bytes=len(raw_bytes),
        page_count=page_count,
        sha256_hash=sha256_hash,
        pages=extracted_pages,
        status=doc_status,
    )


def validate_and_extract_pdf(
    raw_bytes: bytes,
    original_filename: str | None,
    upload_dir: Path,
    max_bytes: int,
    max_pages: int,
    vision_caller: Callable[[bytes, str], tuple[str | None, str]] | None = None,
    storage: StorageBackend | None = None,
) -> ProcessedPdf:
    """Validate PDF/PNG/JPG signature/size/pages/encryption, extract text (using vision
    LLM fallback for images and scanned PDFs), and persist under a random filename.
    """
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
        )

    # Explicitly reject old binary .doc files (OLE2 compound format) with a clear message
    raw_ext = Path(original_filename).suffix.lower() if original_filename else ""
    if raw_bytes.startswith(OLE2_DOC_SIGNATURE) or raw_ext == ".doc":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Old .doc files are not supported. Please save the file as .docx or PDF and upload again.",
        )

    detected = detect_file_type(raw_bytes)
    if detected is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file type. Only valid PDF, JPG, PNG, WEBP, or DOCX files are accepted.",
        )

    ext, mime_type = detected

    # Reject files whose declared extension contradicts their magic signature
    # (e.g. a PNG file renamed to invoice.pdf).
    if original_filename:
        normalized_raw_ext = ".jpg" if raw_ext == ".jpeg" else raw_ext
        if normalized_raw_ext in {".pdf", ".png", ".jpg", ".webp", ".docx"} and normalized_raw_ext != ext:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"File signature does not match extension '{raw_ext}'. "
                    f"Detected {mime_type} content; please upload a valid file with a matching extension."
                ),
            )

    # DOCX upload -> extract paragraphs and tables directly on the server
    if ext == ".docx":
        text = _extract_docx_text_and_tables(raw_bytes)
        if not text:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="This DOCX file contains no readable text or tables.",
            )
        return _persist_file(
            raw_bytes=raw_bytes,
            ext=ext,
            mime_type=mime_type,
            original_filename=original_filename,
            upload_dir=upload_dir,
            page_count=1,
            extracted_pages=[
                ExtractedPage(page_number=1, text_content=text, char_count=len(text))
            ],
            doc_status="extracted",
            storage=storage,
        )

    # Direct image upload (PNG / JPG / WEBP) -> requires vision LLM extraction
    if ext in {".png", ".jpg", ".webp"}:
        if vision_caller is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Image uploads require an LLM_API_KEY configured for vision text extraction.",
            )
        text, reason = vision_caller(raw_bytes, mime_type)
        if not text:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Could not extract text from image ({reason}). Please configure LLM_API_KEY for vision extraction or upload a text-based PDF.",
            )
        return _persist_file(
            raw_bytes=raw_bytes,
            ext=ext,
            mime_type=mime_type,
            original_filename=original_filename,
            upload_dir=upload_dir,
            page_count=1,
            extracted_pages=[
                ExtractedPage(page_number=1, text_content=text, char_count=len(text.strip()))
            ],
            doc_status="vision_extracted",
            storage=storage,
        )

    # PDF upload -> PyMuPDF text extraction, vision fallback if scanned/text-less
    try:
        pdf_doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or corrupted PDF file. Could not parse document.",
        ) from exc

    with pdf_doc:
        if pdf_doc.needs_pass or pdf_doc.is_encrypted:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Encrypted or password-protected PDFs are not supported. Please upload an unlocked PDF.",
            )

        page_count = pdf_doc.page_count
        if page_count == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid PDF: document contains no pages.",
            )

        if page_count > max_pages:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"PDF has {page_count} pages, which exceeds the maximum allowed limit of {max_pages} pages.",
            )

        extracted_pages: list[ExtractedPage] = []
        total_non_whitespace_chars = 0

        for idx in range(page_count):
            try:
                page = pdf_doc.load_page(idx)
                text = page.get_text("text") or ""
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Failed to read page {idx + 1}. The PDF may be corrupted.",
                ) from exc

            stripped_len = len(text.strip())
            total_non_whitespace_chars += stripped_len
            extracted_pages.append(
                ExtractedPage(
                    page_number=idx + 1,
                    text_content=text,
                    char_count=stripped_len,
                )
            )

        doc_status = "extracted"
        if total_non_whitespace_chars == 0:
            # Scanned / text-less PDF -> try vision extraction if available
            if vision_caller is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="This PDF appears to be scanned or contains no extractable text. Configure LLM_API_KEY for vision extraction or upload a text-based PDF.",
                )
            vision_pages: list[ExtractedPage] = []
            vision_chars = 0
            last_reason = "no text extracted"
            for idx in range(page_count):
                png_bytes = pdf_doc.load_page(idx).get_pixmap(dpi=150).tobytes("png")
                v_text, v_reason = vision_caller(png_bytes, "image/png")
                last_reason = v_reason
                if v_text:
                    stripped_len = len(v_text.strip())
                    vision_chars += stripped_len
                    vision_pages.append(
                        ExtractedPage(
                            page_number=idx + 1,
                            text_content=v_text,
                            char_count=stripped_len,
                        )
                    )
            if vision_chars == 0:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"This PDF appears to be scanned or contains no extractable text ({last_reason}). Configure LLM_API_KEY for vision extraction or upload a text-based PDF.",
                )
            extracted_pages = vision_pages
            doc_status = "vision_extracted"

    return _persist_file(
        raw_bytes=raw_bytes,
        ext=".pdf",
        mime_type="application/pdf",
        original_filename=original_filename,
        upload_dir=upload_dir,
        page_count=page_count,
        extracted_pages=extracted_pages,
        doc_status=doc_status,
        storage=storage,
    )
