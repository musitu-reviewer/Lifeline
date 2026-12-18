from pathlib import Path
from io import BytesIO

class Documents:
    def __init__(self, root):
        self.root=Path(root).resolve(strict=True)
    def convert(self, relative_path):
        from docling.document_converter import DocumentConverter
        from docling.datamodel.base_models import DocumentStream, ConversionStatus
        path=(self.root/relative_path).resolve(strict=True)
        if not path.is_relative_to(self.root) or not path.is_file():
            raise ValueError("outside approved document directory")
        if path.suffix.lower() not in {".pdf",".docx",".html",".md",".csv"}:
            raise ValueError("unsupported document format")
        with path.open("rb") as f:
            data=f.read(10_000_001)
        if len(data)>10_000_000: raise ValueError("document too large")
        result=DocumentConverter().convert(DocumentStream(name=path.name,stream=BytesIO(data)))
        if result.status != ConversionStatus.SUCCESS: raise RuntimeError("document conversion not complete")
        return {"markdown":result.document.export_to_markdown(),"document":result.document.export_to_dict()}
