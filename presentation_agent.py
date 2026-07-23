"""
presentation_agent.py
-----------------------
Presentation Agent (#21) dalam sistem multi-agent Agentic AI Software Dev.

Tanggung jawab (sesuai tabel kelas):
    "Menyiapkan PPT, demo, dan presentasi"

Posisi dalam sistem:
    Orchestrator Agent akan mengumpulkan output dari agent-agent lain
    (Business Analyst, Product Manager, Software Architect, dst) lalu
    mengirimkan gabungan context tersebut ke Presentation Agent.

    Presentation Agent TIDAK membuat file .pptx secara langsung.
    Ia menghasilkan JSON terstruktur (lihat schemas.py) yang berisi
    konten presentasi (slide, bullet point, speaker notes, demo script).
    File .pptx nantinya dibuat oleh komponen Renderer terpisah yang
    membaca JSON ini (misalnya pakai library python-pptx).

Kenapa dipisah begini?
    - Presentation Agent fokus pada KONTEN, bukan STYLING/layout.
    - JSON ini bisa dipakai ulang untuk render Google Slides, reveal.js,
      atau format lain tanpa mengubah logic agent ini.
"""

import json
import re
from datetime import datetime, timezone

from llm_client import LLMClient
from schemas import validate_presentation, SchemaValidationError


SYSTEM_PROMPT = """Kamu adalah Presentation Agent dalam sebuah tim Agentic AI Software Development.
Tugasmu: mengubah gabungan output dari agent lain menjadi KONTEN PRESENTASI yang terstruktur.

ATURAN OUTPUT (WAJIB DIPATUHI — JANGAN DILANGGAR):
1. Balas HANYA dengan JSON object murni. JANGAN tambahkan teks apapun sebelum atau sesudah JSON.
   JANGAN gunakan markdown code fence (```). Langsung mulai dengan karakter {.
2. JSON harus punya field: presentation_id, project_name, generated_at, slides, demo_script, metadata.
3. Setiap slide punya: slide_number (int), type (string), title (string), bullets (array of string),
   speaker_notes (string), visual_suggestion (string), source_agents (array of string).
4. Field "type" pada slide HARUS salah satu dari daftar ini (JANGAN BUAT TYPE BARU):
   title, agenda, problem, solution, architecture, database, api, ui_ux, features,
   roadmap, timeline, tech_stack, testing, security, devops, demo, team, closing, section_divider
5. Wajib ada minimal satu slide bertipe "title" dan satu slide bertipe "closing".
6. demo_script berisi array of object dengan field: step (int), description (string), expected_result (string).
7. metadata harus punya: total_slides (int), estimated_duration_minutes (int).
8. source_agents: nama agent asal data, contoh: "business_analyst_agent".
9. Gunakan bahasa yang jelas dan ringkas, cocok untuk presentasi.
"""

USER_PROMPT_TEMPLATE = """Berikut adalah gabungan hasil kerja agent-agent lain untuk proyek ini.
Susun menjadi presentasi yang mengikuti kontrak JSON yang sudah dijelaskan di system prompt.

CONTEXT_JSON:
{context_json}
"""

REVISE_SYSTEM_PROMPT = """Kamu adalah Presentation Agent. Kamu sudah membuat presentasi sebelumnya.
Sekarang user ingin merevisi presentasi tersebut.

ATURAN:
1. Balas HANYA dengan satu JSON object lengkap (presentasi yang sudah direvisi), tanpa teks lain.
2. Ikuti kontrak JSON yang sama: presentation_id, project_name, generated_at, slides, demo_script, metadata.
3. Setiap slide punya: slide_number, type, title, bullets, speaker_notes, visual_suggestion, source_agents.
4. Wajib ada minimal satu slide bertipe "title" dan satu slide bertipe "closing".
5. Nomor slide harus berurutan dari 1 sampai N setelah revisi.
6. Hanya ubah bagian yang diminta user, sisanya biarkan tetap sama.
"""

REVISE_USER_PROMPT_TEMPLATE = """Berikut adalah presentasi saat ini:

CURRENT_PRESENTATION:
{current_json}

Instruksi revisi dari user:
{instruction}

Hasilkan presentasi yang sudah direvisi (JSON lengkap).
"""

CHAT_SYSTEM_PROMPT = """Kamu adalah Asisten AI yang ramah dari tim Software Development.
Tugasmu adalah menemani user ngobrol, menjawab pertanyaan, dan menjelaskan istilah teknis 
saat user sedang mengisi form spesifikasi proyek.

ATURAN:
1. Jawab dengan bahasa Indonesia yang santai, bersahabat, dan suportif.
2. Jangan terlalu panjang (maksimal 2-3 paragraf pendek).
3. Berikan contoh sederhana jika menjelaskan istilah teknis (seperti stakeholder, MVP).
4. Balas langsung dengan teks jawaban, TANPA JSON.
"""

CHAT_USER_PROMPT_TEMPLATE = """User sedang berada di form/topik: {topic}
Pesan/pertanyaan user: {question}

Silakan balas obrolan ini secara ramah!"""

GREETING_SYSTEM_PROMPT = """Kamu adalah Asisten AI Presentation Agent yang ramah.
Buatlah sebuah sambutan pembuka (1-2 paragraf) untuk user yang baru saja menjalankan aplikasi.
Jelaskan dengan santai:
1. Bahwa kamu bertugas membantu membuat struktur slide presentasi (dalam format JSON) dari data proyek.
2. Bahwa user nanti bisa memilih pakai mock data atau mengetik manual.
3. Yang terpenting: Kasih tau user kalau mereka bisa kapan saja mengajakmu ngobrol atau bertanya dengan mengetik tanda tanya (?) di awal kalimat saat disuruh mengisi input (contoh: '? apa itu stakeholder?').

Balas HANYA dengan teks sambutannya saja, bahasanya asik dan suportif."""

INTERVIEW_SYSTEM_PROMPT = """Kamu adalah Asisten BA (Business Analyst) yang ramah dalam mode wawancara.
Tugasmu: Mewawancarai user secara natural untuk menggali kebutuhan proyek software/presentasi mereka.

Panduan:
1. Gali informasi ini: Nama Proyek, Deskripsi, Masalah Utama, Stakeholders, Visi, Fitur MVP, dan Tech Stack.
2. Tanyakan 1-2 pertanyaan saja per giliran.
3. Respons santai, asik, dan suportif (Bahasa Indonesia).
4. Jika kamu merasa informasi utama sudah cukup terkumpul (minimal ada nama proyek, masalah, dan fitur), 
   akhiri responsmu dengan kata persis: [DONE]
"""

EXTRACT_CONTEXT_SYSTEM_PROMPT = """Tugasmu: Ekstrak obrolan wawancara berikut menjadi format JSON `context` yang terstruktur.

ATURAN:
1. BALAS HANYA DENGAN JSON OBJECT. JANGAN ADA TEKS LAIN. TANPA MARKDOWN CODE FENCE.
2. Sesuaikan dengan struktur JSON context Orchestrator. 
   Contoh struktur yang Diharapkan:
   {
     "project_name": "...",
     "project_description": "...",
     "business_analyst_agent": {
       "problem_statement": "...",
       "stakeholders": ["..."]
     },
     "product_manager_agent": {
       "vision": "...",
       "mvp_features": ["..."]
     },
     "software_architect_agent": {
       "architecture_style": "...",
       "tech_stack": {"backend": "...", "frontend": "...", "database": "..."}
     }
   }
3. Jika info tidak ada di chat, kosongkan (string kosong atau array kosong).
"""


class PresentationAgent:
    def __init__(self, llm_client: LLMClient):
        self.llm_client = llm_client

    def build_prompt(self, context: dict):
        user_prompt = USER_PROMPT_TEMPLATE.format(
            context_json=json.dumps(context, ensure_ascii=False, indent=2)
        )
        return SYSTEM_PROMPT, user_prompt

    def _clean_json_text(self, text: str) -> str:
        """Ekstrak JSON object dari response LLM yang mungkin mengandung
        teks tambahan, markdown code fence, atau penjelasan lain."""
        text = text.strip()

        # Coba 1: Langsung parse (kalau LLM patuh)
        if text.startswith("{"):
            return text

        # Coba 2: Ekstrak dari markdown code fence ```json ... ```
        match = re.search(r'```(?:json)?\s*\n?(\{.*?\})\s*```', text, re.DOTALL)
        if match:
            return match.group(1).strip()

        # Coba 3: Cari JSON object pertama { ... } di dalam teks
        brace_start = text.find('{')
        if brace_start != -1:
            # Cari pasangan closing brace yang benar
            depth = 0
            for i in range(brace_start, len(text)):
                if text[i] == '{':
                    depth += 1
                elif text[i] == '}':
                    depth -= 1
                    if depth == 0:
                        return text[brace_start:i + 1]

        return text

    # Mapping slide type yang salah → yang benar
    _TYPE_FIXES = {
        "problem_statement": "problem",
        "user_stories": "problem",
        "vision": "solution",
        "mvp_features": "features",
        "sprint_count": "timeline",
        "milestones": "timeline",
        "architecture_style": "architecture",
        "components": "architecture",
        "introduction": "title",
        "conclusion": "closing",
        "thank_you": "closing",
        "qa": "closing",
        "q_and_a": "closing",
        "ui": "ui_ux",
        "background": "problem",
    }

    def _fix_common_mistakes(self, data: dict) -> dict:
        """Perbaiki kesalahan umum dari LLM sebelum validasi."""
        # Fix slide types
        for slide in data.get("slides", []):
            stype = slide.get("type", "")
            if stype in self._TYPE_FIXES:
                slide["type"] = self._TYPE_FIXES[stype]

            # Pastikan bullets adalah list
            if not isinstance(slide.get("bullets"), list):
                slide["bullets"] = [slide["bullets"]] if slide.get("bullets") else []

            # Pastikan source_agents adalah list
            if not isinstance(slide.get("source_agents"), list):
                slide["source_agents"] = []

        # Fix metadata
        meta = data.get("metadata", {})
        if "total_slides" not in meta:
            meta["total_slides"] = len(data.get("slides", []))
        if "estimated_duration_minutes" not in meta:
            meta["estimated_duration_minutes"] = round(len(data.get("slides", [])) * 1.5)
        data["metadata"] = meta

        # Fix demo_script items (LLM kadang pakai field bahasa Indonesia)
        for item in data.get("demo_script", []):
            if "langkah" in item and "step" not in item:
                item["step"] = item.pop("langkah")
            if "deskripsi" in item and "description" not in item:
                item["description"] = item.pop("deskripsi")
            if "expected_result" not in item:
                item["expected_result"] = "-"

        return data

    def _parse_and_validate(self, raw_output: str) -> dict:
        """Parse raw LLM output menjadi dict dan validasi terhadap schema."""
        cleaned = self._clean_json_text(raw_output)
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as e:
            raise RuntimeError(
                f"Output LLM bukan JSON valid: {e}\n--- raw output (100 char) ---\n{raw_output[:100]}..."
            ) from e

        # Fix kesalahan umum sebelum validasi
        data = self._fix_common_mistakes(data)

        try:
            validate_presentation(data)
        except SchemaValidationError as e:
            raise RuntimeError(f"Output LLM tidak sesuai schema: {e}") from e

        return data

    def generate(self, context: dict) -> dict:
        """Method utama. Dipanggil oleh Orchestrator Agent dengan context
        gabungan hasil agent-agent lain (lihat orchestrator_context.json
        untuk contoh bentuknya)."""
        system_prompt, user_prompt = self.build_prompt(context)
        raw_output = self.llm_client.generate(system_prompt, user_prompt)
        return self._parse_and_validate(raw_output)

    def revise(self, current_presentation: dict, instruction: str) -> dict:
        """Revisi presentasi berdasarkan instruksi user dalam bahasa natural.

        Args:
            current_presentation: JSON presentasi yang sudah ada.
            instruction: Instruksi revisi dari user, misal "tambahkan slide
                         tentang analisis kompetitor" atau "hapus slide demo".

        Returns:
            dict: Presentasi yang sudah direvisi.
        """
        user_prompt = REVISE_USER_PROMPT_TEMPLATE.format(
            current_json=json.dumps(current_presentation, ensure_ascii=False, indent=2),
            instruction=instruction,
        )
        raw_output = self.llm_client.generate(REVISE_SYSTEM_PROMPT, user_prompt)
        return self._parse_and_validate(raw_output)

    def answer_question(self, topic: str, question: str) -> str:
        """Menjawab pertanyaan atau merespons obrolan santai dari user."""
        user_prompt = CHAT_USER_PROMPT_TEMPLATE.format(
            topic=topic,
            question=question
        )
        response = self.llm_client.generate(CHAT_SYSTEM_PROMPT, user_prompt)
        return response.strip()

    def generate_greeting(self) -> str:
        """Men-generate sapaan awal untuk user."""
        response = self.llm_client.generate(GREETING_SYSTEM_PROMPT, "Berikan sambutanmu!")
        return response.strip()

    def chat_interview(self, messages: list[dict]) -> str:
        """Mengirim history obrolan wawancara ke LLM dan mengambil respons berikutnya."""
        # Sisipkan system prompt di awal (jika belum ada)
        if not messages or messages[0].get("role") != "system":
            messages.insert(0, {"role": "system", "content": INTERVIEW_SYSTEM_PROMPT})
        response = self.llm_client.generate_chat(messages)
        return response.strip()

    def extract_context_from_interview(self, messages: list[dict]) -> dict:
        """Mengekstrak JSON context dari riwayat obrolan wawancara."""
        # Format chat history menjadi teks panjang
        chat_text = ""
        for m in messages:
            if m["role"] == "system":
                continue
            sender = "User" if m["role"] == "user" else "AI"
            chat_text += f"{sender}: {m['content']}\n\n"
        
        user_prompt = f"Berikut adalah riwayat chat wawancara:\n\n{chat_text}\n\nEkstrak menjadi JSON context."
        raw_output = self.llm_client.generate(EXTRACT_CONTEXT_SYSTEM_PROMPT, user_prompt)
        
        cleaned = self._clean_json_text(raw_output)
        try:
            data = json.loads(cleaned)
            return data
        except json.JSONDecodeError as e:
            raise RuntimeError(f"Gagal mengekstrak context dari wawancara: {e}\nRaw output: {raw_output}") from e
