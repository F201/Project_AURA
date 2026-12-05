"""
Local OCR service for Project AURA.

Defaults to fully local CPU OCR using `rapidocr-onnxruntime` (no external binary
installation required), with `pytesseract` as a secondary local fallback.
Used for scanned PDFs and uploaded images (PNG/JPG/WEBP).
"""
from __future__ import annotations

import io
import logging
import threading
from pathlib import Path
from typing import Union

logger = logging.getLogger(__name__)


class LocalOCRService:
    def __init__(self):
        self._rapid = None
        self._rapid_failed = False
        self._lock = threading.Lock()

    def _get_rapid(self):
        if self._rapid is not None or self._rapid_failed:
            return self._rapid
        with self._lock:
            if self._rapid is None and not self._rapid_failed:
                try:
                    from rapidocr_onnxruntime import RapidOCR

                    self._rapid = RapidOCR()
                    logger.info("Local OCR initialized: RapidOCR (ONNX Runtime CPU)")
                except Exception as e:
                    logger.warning(f"RapidOCR not available ({e}); will try pytesseract fallback.")
                    self._rapid_failed = True
        return self._rapid

    def extract_text_from_image(self, image_input: Union[str, Path, bytes]) -> str:
        """Run local OCR on an image file path or raw image bytes."""
        # 1. RapidOCR (local ONNX default)
        engine = self._get_rapid()
        if engine is not None:
            try:
                src = str(image_input) if isinstance(image_input, Path) else image_input
                result, _ = engine(src)
                if result:
                    lines = [item[1].strip() for item in result if len(item) >= 2 and item[1]]
                    return "\n".join(lines).strip()
                return ""
            except Exception as e:
                logger.warning(f"RapidOCR failed ({e}); trying pytesseract fallback.")

        # 2. Local pytesseract fallback
        try:
            import pytesseract
            from PIL import Image

            if isinstance(image_input, (bytes, bytearray)):
                img = Image.open(io.BytesIO(image_input))
            else:
                img = Image.open(image_input)
            return pytesseract.image_to_string(img).strip()
        except Exception as e:
            logger.warning(f"Local OCR unavailable (install rapidocr-onnxruntime or pytesseract): {e}")
            return ""

    def extract_text_from_scanned_pdf(self, filepath: Path, max_pages: int = 30) -> str:
        """Render PDF pages locally via pypdfium2 (or embedded page images) and run local OCR."""
        pages_text: list[str] = []
        try:
            import pypdfium2 as pdfium

            pdf = pdfium.PdfDocument(str(filepath))
            total = min(len(pdf), max_pages)
            for idx in range(total):
                page = pdf[idx]
                bitmap = page.render(scale=2.0)
                pil_img = bitmap.to_pil()
                buf = io.BytesIO()
                pil_img.save(buf, format="PNG")
                text = self.extract_text_from_image(buf.getvalue())
                if text:
                    pages_text.append(text)
            pdf.close()
            if pages_text:
                return "\n\n".join(pages_text)
        except Exception as e:
            logger.debug(f"pypdfium2 PDF OCR render skipped ({e}); trying pypdf embedded images.")

        # Secondary fallback: extract embedded images from pypdf pages
        try:
            import pypdf

            with open(filepath, "rb") as f:
                reader = pypdf.PdfReader(f)
                for page in reader.pages[:max_pages]:
                    for img in getattr(page, "images", []):
                        text = self.extract_text_from_image(img.data)
                        if text:
                            pages_text.append(text)
        except Exception as e:
            logger.warning(f"Embedded PDF image OCR failed: {e}")

        return "\n\n".join(pages_text)


ocr_service = LocalOCRService()
