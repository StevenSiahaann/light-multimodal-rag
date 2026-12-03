"""High-DPI PDF Page Rasterizer & Visual Bounding-Box Cropper using pypdfium2 + Pillow."""

from __future__ import annotations

from pathlib import Path

import pypdf
import pypdfium2 as pdfium
from PIL import Image

from lex_rag.application.ports import RasterizedPageInput
from lex_rag.domain.entities import BoundingBox
from lex_rag.domain.lex_parser import compute_ocr_noise_score


class PdfiumRasterizerAdapter:
    def __init__(self, pages_root_dir: Path) -> None:
        self._pages_root = pages_root_dir
        self._pages_root.mkdir(parents=True, exist_ok=True)

    def inspect_and_rasterize(
        self,
        pdf_path: Path,
        doc_id: str,
        dpi: int = 200,
    ) -> list[RasterizedPageInput]:
        doc_dir = self._pages_root / doc_id
        doc_dir.mkdir(parents=True, exist_ok=True)

        reader = pypdf.PdfReader(str(pdf_path))
        pdf_doc = pdfium.PdfDocument(str(pdf_path))
        scale = max(1.0, dpi / 72.0)

        outputs: list[RasterizedPageInput] = []
        total = len(pdf_doc)
        for idx in range(total):
            page_num = idx + 1
            raw_ocr = ""
            if idx < len(reader.pages):
                raw_ocr = (reader.pages[idx].extract_text() or "").strip()

            pdf_page = pdf_doc[idx]
            width_pt, height_pt = pdf_page.get_size()
            bitmap = pdf_page.render(scale=scale)
            pil_image = bitmap.to_pil()

            img_filename = f"page_{page_num:03d}.png"
            abs_img_path = doc_dir / img_filename
            pil_image.save(abs_img_path, format="PNG", optimize=True)
            rel_path = f"pages/{doc_id}/{img_filename}"

            outputs.append(
                RasterizedPageInput(
                    page_number=page_num,
                    width_pt=float(width_pt),
                    height_pt=float(height_pt),
                    image_abs_path=abs_img_path,
                    image_rel_path=rel_path,
                    raw_embedded_ocr=raw_ocr,
                    ocr_noise_score=compute_ocr_noise_score(raw_ocr),
                )
            )
        pdf_doc.close()
        return outputs

    def crop_visual_region(
        self,
        page_image_abs_path: Path,
        doc_id: str,
        page_number: int,
        element_id: str,
        bbox: BoundingBox,
    ) -> str | None:
        if not page_image_abs_path.is_file():
            return None
        clamped = bbox.clamp()
        crops_dir = self._pages_root / doc_id / "crops"
        crops_dir.mkdir(parents=True, exist_ok=True)

        with Image.open(page_image_abs_path) as img:
            w, h = img.size
            left = int((clamped.xmin / 1000.0) * w)
            top = int((clamped.ymin / 1000.0) * h)
            right = int((clamped.xmax / 1000.0) * w)
            bottom = int((clamped.ymax / 1000.0) * h)
            if right - left < 12 or bottom - top < 12:
                return None
            cropped = img.crop((left, top, right, bottom))
            crop_name = f"p{page_number:03d}_{element_id[:12]}.png"
            crop_abs = crops_dir / crop_name
            cropped.save(crop_abs, format="PNG", optimize=True)
            return f"pages/{doc_id}/crops/{crop_name}"

