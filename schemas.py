"""
schemas.py
-----------
Kontrak data (schema) untuk output Presentation Agent.

Output-nya berupa JSON terstruktur, BUKAN file .pptx langsung.
File .pptx nantinya dibuat oleh komponen terpisah (misalnya "Renderer"
atau langsung dipakai agent lain / tool python-pptx) yang membaca
JSON ini.

Kenapa didesain begini?
- Presentation Agent fokus pada KONTEN (apa yang mau disampaikan),
  bukan STYLING (bagaimana bentuk visualnya di slide).
- Renderer bisa diganti-ganti (python-pptx, Google Slides API, reveal.js,
  dsb) tanpa mengubah logic Presentation Agent sama sekali.
"""

from dataclasses import dataclass, field, asdict
from typing import List, Optional

VALID_SLIDE_TYPES = {
    "title", "agenda", "problem", "solution", "architecture",
    "database", "api", "ui_ux", "features", "roadmap", "timeline",
    "tech_stack", "testing", "security", "devops", "demo",
    "team", "closing", "section_divider"
}


@dataclass
class Slide:
    slide_number: int
    type: str
    title: str
    bullets: List[str] = field(default_factory=list)
    subtitle: Optional[str] = None
    speaker_notes: str = ""
    visual_suggestion: str = "none"          # e.g. "diagram", "table", "chart", "screenshot"
    source_agents: List[str] = field(default_factory=list)  # provenance / traceability


@dataclass
class DemoStep:
    step: int
    description: str
    expected_result: str


@dataclass
class PresentationMetadata:
    total_slides: int
    estimated_duration_minutes: int


@dataclass
class Presentation:
    presentation_id: str
    project_name: str
    generated_at: str
    slides: List[Slide]
    demo_script: List[DemoStep]
    metadata: PresentationMetadata

    def to_dict(self) -> dict:
        return asdict(self)


class SchemaValidationError(Exception):
    pass


def validate_presentation(data: dict) -> None:
    """Validasi ringan (tanpa dependency eksternal seperti pydantic/jsonschema).
    Melempar SchemaValidationError kalau struktur tidak sesuai kontrak.
    """
    required_top = ["presentation_id", "project_name", "generated_at", "slides", "demo_script", "metadata"]
    for key in required_top:
        if key not in data:
            raise SchemaValidationError(f"Field wajib '{key}' tidak ditemukan di root object.")

    if not isinstance(data["slides"], list) or len(data["slides"]) == 0:
        raise SchemaValidationError("'slides' harus berupa list dan tidak boleh kosong.")

    slide_types_found = set()
    for i, slide in enumerate(data["slides"]):
        for req in ["slide_number", "type", "title", "bullets"]:
            if req not in slide:
                raise SchemaValidationError(f"Slide index {i} kehilangan field wajib '{req}'.")
        if slide["type"] not in VALID_SLIDE_TYPES:
            raise SchemaValidationError(
                f"Slide index {i} punya type tidak valid: '{slide['type']}'. "
                f"Harus salah satu dari {sorted(VALID_SLIDE_TYPES)}."
            )
        slide_types_found.add(slide["type"])

    if "title" not in slide_types_found:
        raise SchemaValidationError("Presentasi wajib punya minimal satu slide bertipe 'title'.")
    if "closing" not in slide_types_found:
        raise SchemaValidationError("Presentasi wajib punya minimal satu slide bertipe 'closing'.")

    if not isinstance(data["demo_script"], list):
        raise SchemaValidationError("'demo_script' harus berupa list (boleh kosong kalau memang tidak ada demo).")

    meta = data["metadata"]
    for req in ["total_slides", "estimated_duration_minutes"]:
        if req not in meta:
            raise SchemaValidationError(f"'metadata' kehilangan field wajib '{req}'.")
