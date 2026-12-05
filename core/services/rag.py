import asyncio
import logging
import os
from pathlib import Path
from dotenv import load_dotenv

from core.services.db import db
from core.services.embeddings import get_embeddings
from core.services.ocr import ocr_service


def _split_chunks(text: str, chunk_size: int = 1000, overlap: int = 200) -> list[str]:
    step = max(1, chunk_size - overlap)
    return [text[i : i + chunk_size].strip() for i in range(0, len(text), step) if text[i : i + chunk_size].strip()]

load_dotenv()
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
UPLOAD_DIR = PROJECT_ROOT / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


class RAGService:
    def __init__(self):
        self._supabase = None
        if (os.getenv("DB_BACKEND") or "sqlite").strip().lower() == "supabase":
            supabase_url = os.getenv("SUPABASE_URL")
            supabase_key = os.getenv("SUPABASE_SERVICE_KEY")
            if supabase_url and supabase_key:
                try:
                    from supabase import create_client
                    self._supabase = create_client(supabase_url, supabase_key)
                    logger.info("RAG Service connected to Supabase (opt-in)")
                except Exception as e:
                    logger.warning(f"Supabase opt-in unavailable for RAG ({e}); using local DB.")

        self.embeddings = get_embeddings()

    def _extract_text(self, filepath: Path) -> str:
        suffix = filepath.suffix.lower()
        try:
            if suffix == ".pdf":
                import pypdf
                text = ""
                with open(filepath, "rb") as f:
                    pdf = pypdf.PdfReader(f)
                    for page in pdf.pages:
                        extracted = page.extract_text()
                        if extracted:
                            text += extracted + "\n"
                # Automatic local OCR fallback for scanned / image-based PDFs
                if len(text.strip()) < 40:
                    logger.info(f"Low text layer in {filepath.name}; running local OCR...")
                    ocr_text = ocr_service.extract_text_from_scanned_pdf(filepath)
                    if ocr_text.strip():
                        text = ocr_text
                return text
            elif suffix in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"):
                logger.info(f"Running local OCR on image {filepath.name}...")
                return ocr_service.extract_text_from_image(filepath)
            elif suffix == ".pptx":
                from pptx import Presentation
                text = ""
                prs = Presentation(filepath)
                for slide in prs.slides:
                    for shape in slide.shapes:
                        if hasattr(shape, "text") and shape.text:
                            text += shape.text + "\n"
                return text
            else:
                with open(filepath, "r", encoding="utf-8") as f:
                    return f.read()
        except Exception as e:
            logger.error(f"Error extracting text from {filepath.name}: {e}")
            return ""

    def add_document(self, filepath: Path) -> int:
        content = self._extract_text(filepath)
        if not content.strip():
            logger.warning(f"No text extracted from {filepath.name}")
            return 0

        chunks = _split_chunks(content, chunk_size=1000, overlap=200)
        filename = filepath.name
        # Replace previous chunks when the same filename is re-uploaded
        if not self._supabase:
            db.delete_document_source(filename)
        batch_size = 50
        indexed = 0

        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]
            vectors = None
            if self.embeddings:
                try:
                    vectors = self.embeddings.embed_documents(batch)
                except Exception as e:
                    logger.warning(f"Embedding generation failed for {filename} ({e}); indexing text-only.")

            if self._supabase and vectors:
                data = [
                    {"content": b, "embedding": v, "metadata": {"source": filename}}
                    for b, v in zip(batch, vectors)
                ]
                self._supabase.table("documents").insert(data).execute()
                indexed += len(data)
            else:
                docs = [
                    {
                        "source": filename,
                        "content": b,
                        "embedding": vectors[idx] if vectors else None,
                        "metadata": {"source": filename},
                    }
                    for idx, b in enumerate(batch)
                ]
                indexed += db.insert_documents(docs)

        logger.info(f"Indexed {indexed} chunks for {filename}.")
        return indexed

    def list_documents(self) -> list[dict]:
        return db.list_document_sources()

    def delete_document(self, source: str) -> int:
        return db.delete_document_source(source)

    def search_with_metadata(self, query: str, limit: int = 3) -> list[dict]:
        if not query or not query.strip():
            return []
        if not self._supabase and not db.list_document_sources():
            return []

        query_vec = None
        if self.embeddings:
            try:
                query_vec = self.embeddings.embed_query(query)
            except Exception as e:
                logger.debug(f"Query embedding failed: {e}")

        if self._supabase and query_vec:
            try:
                res = self._supabase.rpc(
                    "match_documents",
                    {"query_embedding": query_vec, "match_count": limit},
                ).execute()
                return [
                    {
                        "source": row.get("metadata", {}).get("source", "Unknown"),
                        "content": row.get("content", ""),
                        "score": float(row.get("similarity", 0.0)),
                    }
                    for row in (res.data or [])
                ]
            except Exception as e:
                logger.warning(f"Supabase RAG search failed ({e}); falling back to local DB.")

        rows = db.search_documents(query, query_embedding=query_vec, limit=limit)
        return [
            {
                "source": r.get("source", "Unknown"),
                "content": r.get("content", ""),
                "score": float(r.get("score", 0.0)),
            }
            for r in rows
        ]

    async def asearch_with_metadata(self, query: str, limit: int = 3) -> list[dict]:
        return await asyncio.to_thread(self.search_with_metadata, query, limit)

    def search(self, query: str, limit: int = 3) -> list[str]:
        hits = self.search_with_metadata(query, limit=limit)
        return [f"[From {h['source']}]:\n{h['content']}" for h in hits]


rag_service = RAGService()
