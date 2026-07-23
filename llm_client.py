"""
llm_client.py
--------------
Abstraksi LLM supaya Presentation Agent tidak terikat ke satu provider.

Dua implementasi disediakan:

1. OpenAICompatibleClient
   Bisa dipakai untuk provider APAPUN yang mengikuti format
   `POST {base_url}/chat/completions` ala OpenAI. Ini mencakup:
   - OpenAI langsung
   - Banyak proxy/gateway ke Claude yang expose endpoint kompatibel OpenAI
   - LLM lokal seperti Ollama / LM Studio / vLLM (biasanya juga expose
     endpoint kompatibel OpenAI)
   Tinggal set environment variable:
     LLM_BASE_URL, LLM_API_KEY, LLM_MODEL

2. MockLLMClient
   Tidak butuh API key / internet sama sekali. Berguna untuk:
   - Development saat agent lain (BA, PM, Architect, dst) belum jadi
   - Demo di kelas tanpa bergantung pada kuota API
   Cara kerja: menyusun JSON presentasi langsung dari mock_data
   memakai aturan/template (mensimulasikan apa yang akan dihasilkan LLM).
"""

import json
import os
import urllib.request
import urllib.error
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path


def _load_dotenv():
    """Load variabel dari file .env (kalau ada) ke os.environ.
    Implementasi ringan tanpa dependency eksternal."""
    env_path = Path(__file__).parent / ".env"
    if not env_path.exists():
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:  # jangan overwrite yang sudah diset
                    os.environ[key] = value


_load_dotenv()


class LLMClient(ABC):
    @abstractmethod
    def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Kirim prompt tunggal dan kembalikan jawaban dari LLM."""
        pass

    @abstractmethod
    def generate_chat(self, messages: list[dict]) -> str:
        """Kirim riwayat percakapan dan kembalikan jawaban dari LLM."""
        pass


class OpenAICompatibleClient(LLMClient):
    def __init__(self, base_url: str = None, api_key: str = None, model: str = None, timeout: int = 60):
        self.base_url = (base_url or os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.api_key = api_key or os.environ.get("LLM_API_KEY")
        self.model = model or os.environ.get("LLM_MODEL", "gpt-4o-mini")
        self.timeout = timeout

        if not self.api_key:
            raise ValueError(
                "LLM_API_KEY belum diset. Set environment variable LLM_API_KEY, "
                "LLM_BASE_URL, dan LLM_MODEL sesuai provider yang dipakai, "
                "atau gunakan MockLLMClient kalau belum ada API key."
            )

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        return self.generate_chat(messages)

    def generate_chat(self, messages: list[dict]) -> str:
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.4,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "User-Agent": "PresentationAgent/1.0",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                return body["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            # Baca body error untuk detail lebih lanjut
            error_body = ""
            try:
                error_body = e.read().decode("utf-8")
            except Exception:
                pass
            raise RuntimeError(
                f"Gagal memanggil LLM API di {url}:\n"
                f"  HTTP {e.code}: {e.reason}\n"
                f"  Model: {self.model}\n"
                f"  Response: {error_body}"
            ) from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"Gagal memanggil LLM API di {url}: {e}") from e


class MockLLMClient(LLMClient):
    """Tidak memanggil LLM sungguhan. Menyusun output JSON presentasi
    langsung dari context yang dikirim di user_prompt (yang berisi JSON
    mock data dari agent lain), memakai aturan template sederhana.

    Ini membuat seluruh pipeline Presentation Agent bisa dites end-to-end
    TANPA API key dan TANPA menunggu agent lain benar-benar jadi.
    """

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        return self.generate_chat(messages)

    def generate_chat(self, messages: list[dict]) -> str:
        if not messages:
            return ""
        
        system_prompt = messages[0]["content"] if messages[0]["role"] == "system" else ""
        user_prompt = messages[-1]["content"] if messages[-1]["role"] == "user" else ""

        # Deteksi request sapaan awal
        if "sambutan pembuka" in system_prompt.lower():
            return (
                "Halo! Aku adalah Presentation Agent. Tugas utamaku adalah membantu menyusun "
                "struktur slide presentasi dari data mentah proyekmu.\n"
                "Nanti kamu bisa pilih mau pakai mock data yang sudah ada, atau ketik manual.\n"
                "Oh ya, kapan aja kamu butuh ngobrol atau nanya sesuatu, cukup awali "
                "pesanmu dengan tanda tanya `?` ya! (contoh: `? apa itu stakeholder?`).\n"
                "Mari kita mulai! 🚀"
            )

        # Deteksi interview mode
        if "mewawancarai user secara natural" in system_prompt.lower():
            return "Ceritain dong proyek apa yang mau dibikin? [DONE]"
            
        if "ekstrak obrolan wawancara" in system_prompt.lower():
            # Kembalikan mock JSON context
            return json.dumps({
                "project_name": "Proyek Mock Interview",
                "project_description": "Ini dari mock LLM",
                "business_analyst_agent": {"problem_statement": "Mock problem"}
            })

        # Deteksi apakah ini request penjelasan (Asisten)
        if "tim software development" in system_prompt.lower():
            return (
                "(Mock Answer) Wah, pertanyaan bagus! Karena kamu sedang di mode MockLLM "
                "(tanpa API key), aku cuma bisa ngasih jawaban dummy nih. Silakan lanjut isi form ya!"
            )

        # Deteksi apakah ini request revisi atau generate baru
        if "CURRENT_PRESENTATION:" in user_prompt:
            return self._handle_revision(user_prompt)

        # Ambil kembali context JSON yang disisipkan di user_prompt
        marker = "CONTEXT_JSON:"
        idx = user_prompt.find(marker)
        if idx == -1:
            raise ValueError("MockLLMClient butuh 'CONTEXT_JSON:' di dalam prompt.")
        context = json.loads(user_prompt[idx + len(marker):].strip())
        return json.dumps(self._build_presentation(context), ensure_ascii=False)

    def _handle_revision(self, user_prompt: str) -> str:
        """Handle revision requests by parsing the current presentation and instruction."""
        import copy

        pres_marker = "CURRENT_PRESENTATION:"
        instr_marker = "Instruksi revisi dari user:"
        end_marker = "Hasilkan presentasi yang sudah direvisi"

        pres_start = user_prompt.find(pres_marker) + len(pres_marker)
        instr_start = user_prompt.find(instr_marker)
        pres_json_str = user_prompt[pres_start:instr_start].strip()
        current = json.loads(pres_json_str)

        instr_end = user_prompt.find(end_marker)
        instruction = user_prompt[instr_start + len(instr_marker):instr_end].strip()

        revised = self._revise_presentation(copy.deepcopy(current), instruction)
        return json.dumps(revised, ensure_ascii=False)

    def _revise_presentation(self, pres: dict, instruction: str) -> dict:
        """Simulasi revisi presentasi berdasarkan keyword matching."""
        slides = pres["slides"]
        instr_lower = instruction.lower()

        # --- Deteksi: Hapus slide ---
        if any(kw in instr_lower for kw in ["hapus", "hilangkan", "buang", "remove", "delete"]):
            keywords_to_remove = []
            for slide_type in ["demo", "security", "devops", "testing", "roadmap",
                               "timeline", "agenda", "tech_stack", "architecture",
                               "database", "api", "ui_ux", "problem", "solution"]:
                if slide_type.replace("_", " ") in instr_lower or slide_type in instr_lower:
                    keywords_to_remove.append(slide_type)

            if keywords_to_remove:
                slides = [s for s in slides if s["type"] not in keywords_to_remove]
                print(f"  [mock-revise] Menghapus slide bertipe: {', '.join(keywords_to_remove)}")
            else:
                new_slides = []
                for s in slides:
                    title_lower = s["title"].lower()
                    should_remove = False
                    for word in instr_lower.split():
                        if len(word) > 3 and word in title_lower and word not in ["slide", "hapus", "hilangkan", "buang", "yang", "dengan", "tentang"]:
                            should_remove = True
                            break
                    if not should_remove:
                        new_slides.append(s)
                    else:
                        print(f"  [mock-revise] Menghapus slide: \"{s['title']}\"")
                slides = new_slides

        # --- Deteksi: Tambah slide ---
        elif any(kw in instr_lower for kw in ["tambah", "add", "sisipkan", "buat slide"]):
            topic = instruction
            for prefix in ["tambahkan slide tentang ", "tambahkan slide ",
                           "tambah slide tentang ", "tambah slide ",
                           "add slide about ", "add slide ",
                           "sisipkan slide tentang ", "sisipkan slide ",
                           "buat slide tentang ", "buat slide "]:
                if instr_lower.startswith(prefix):
                    topic = instruction[len(prefix):].strip().rstrip(".")
                    break

            closing_idx = len(slides) - 1
            for i, s in enumerate(slides):
                if s["type"] == "closing":
                    closing_idx = i
                    break

            new_slide = {
                "slide_number": closing_idx + 1,
                "type": "features",
                "title": topic.capitalize() if topic else "Slide Baru",
                "bullets": [
                    f"Poin utama tentang {topic}",
                    f"Detail tambahan mengenai {topic}",
                    "Penjelasan lebih lanjut akan ditambahkan"
                ],
                "speaker_notes": f"Jelaskan {topic} kepada audiens dengan bahasa yang mudah dipahami.",
                "visual_suggestion": "diagram",
                "source_agents": ["presentation_agent"]
            }
            slides.insert(closing_idx, new_slide)
            print(f"  [mock-revise] Menambahkan slide: \"{new_slide['title']}\"")

        # --- Deteksi: Ubah judul ---
        elif any(kw in instr_lower for kw in ["ubah judul", "ganti judul", "rename"]):
            import re
            slide_num_match = re.search(r'slide\s+(\d+)', instr_lower)
            new_title = instruction

            for sep in ['" menjadi "', "' menjadi '", " jadi ", " menjadi ", ' jadi "', ' menjadi "']:
                if sep in instruction.lower():
                    idx = instruction.lower().find(sep)
                    new_title = instruction[idx + len(sep):].strip().strip('"').strip("'")
                    break

            if slide_num_match:
                target_num = int(slide_num_match.group(1))
                for s in slides:
                    if s["slide_number"] == target_num:
                        old_title = s["title"]
                        s["title"] = new_title
                        print(f"  [mock-revise] Mengubah judul slide {target_num}: \"{old_title}\" → \"{new_title}\"")
                        break

        # --- Fallback: Perubahan umum ---
        else:
            for s in reversed(slides):
                if s["type"] != "closing":
                    s["speaker_notes"] += f"\n[Revisi] {instruction}"
                    print(f"  [mock-revise] Menambahkan catatan revisi ke slide \"{s['title']}\"")
                    break

        # Renumber slides
        for i, s in enumerate(slides, 1):
            s["slide_number"] = i

        pres["slides"] = slides
        pres["generated_at"] = datetime.now(timezone.utc).isoformat()
        pres["metadata"]["total_slides"] = len(slides)
        pres["metadata"]["estimated_duration_minutes"] = round(len(slides) * 1.5)

        return pres

    def _build_presentation(self, ctx: dict) -> dict:
        ba = ctx.get("business_analyst_agent", {})
        pm = ctx.get("product_manager_agent", {})
        arch = ctx.get("software_architect_agent", {})
        db = ctx.get("database_designer_agent", {})
        api = ctx.get("api_designer_agent", {})
        ui = ctx.get("ui_designer_agent", {})
        ux = ctx.get("ux_designer_agent", {})
        devops = ctx.get("devops_agent", {})
        unit_test = ctx.get("unit_testing_agent", {})
        integ_test = ctx.get("integration_testing_agent", {})
        security = ctx.get("security_agent", {})
        planner = ctx.get("project_planner_agent", {})

        slides = []
        n = 1

        slides.append({
            "slide_number": n, "type": "title",
            "title": ctx.get("project_name", "Nama Proyek"),
            "subtitle": ctx.get("project_description", ""),
            "bullets": [], "speaker_notes": "Perkenalkan nama proyek dan satu kalimat value proposition.",
            "visual_suggestion": "logo/hero image", "source_agents": ["product_manager_agent"]
        }); n += 1

        slides.append({
            "slide_number": n, "type": "agenda",
            "title": "Agenda",
            "bullets": ["Latar Belakang Masalah", "Solusi & Fitur MVP", "Arsitektur & Teknologi",
                        "Desain UI/UX", "Progres & Pengujian", "Keamanan", "Demo", "Roadmap Selanjutnya"],
            "speaker_notes": "Jelaskan alur presentasi singkat.",
            "visual_suggestion": "none", "source_agents": ["orchestrator_agent"]
        }); n += 1

        if ba:
            slides.append({
                "slide_number": n, "type": "problem",
                "title": "Latar Belakang Masalah",
                "bullets": [ba.get("problem_statement", "")] + [f"Stakeholder: {s}" for s in ba.get("stakeholders", [])],
                "speaker_notes": "Tekankan dampak masalah ke pengguna sebelum masuk ke solusi.",
                "visual_suggestion": "diagram", "source_agents": ["business_analyst_agent"]
            }); n += 1

        if pm:
            slides.append({
                "slide_number": n, "type": "solution",
                "title": "Solusi & Fitur MVP",
                "bullets": pm.get("mvp_features", []),
                "speaker_notes": f"Visi produk: {pm.get('vision', '')}",
                "visual_suggestion": "screenshot", "source_agents": ["product_manager_agent"]
            }); n += 1

        if arch:
            comp_bullets = arch.get("components", [])
            slides.append({
                "slide_number": n, "type": "architecture",
                "title": "Arsitektur Sistem",
                "bullets": [f"Gaya arsitektur: {arch.get('architecture_style', '')}"] + comp_bullets,
                "speaker_notes": "Tunjukkan diagram komponen dan bagaimana mereka saling berkomunikasi.",
                "visual_suggestion": "diagram", "source_agents": ["software_architect_agent"]
            }); n += 1

            tech = arch.get("tech_stack", {})
            slides.append({
                "slide_number": n, "type": "tech_stack",
                "title": "Tech Stack",
                "bullets": [f"{k.capitalize()}: {v}" for k, v in tech.items()],
                "speaker_notes": "Jelaskan alasan pemilihan stack secara singkat.",
                "visual_suggestion": "table", "source_agents": ["software_architect_agent"]
            }); n += 1

        if db or api:
            bullets = []
            if db:
                bullets.append("Entitas utama: " + ", ".join(db.get("main_entities", [])))
            if api:
                bullets.append("Contoh endpoint: " + ", ".join(api.get("key_endpoints", [])[:3]))
            slides.append({
                "slide_number": n, "type": "database",
                "title": "Data & API",
                "bullets": bullets,
                "speaker_notes": "Tampilkan ERD dan contoh kontrak API secara visual.",
                "visual_suggestion": "diagram", "source_agents": ["database_designer_agent", "api_designer_agent"]
            }); n += 1

        if ui or ux:
            bullets = []
            if ux:
                bullets.append(f"Alur utama: {ux.get('key_flow', '')}")
            if ui:
                bullets.append("Layar utama: " + ", ".join(ui.get("screens", [])))
            slides.append({
                "slide_number": n, "type": "ui_ux",
                "title": "Desain UI/UX",
                "bullets": bullets,
                "speaker_notes": "Tunjukkan wireframe/mockup kunci di sini.",
                "visual_suggestion": "screenshot", "source_agents": ["ui_designer_agent", "ux_designer_agent"]
            }); n += 1

        if planner:
            bullets = [f"{m.get('name')}: {m.get('status')}" for m in planner.get("milestones", [])]
            slides.append({
                "slide_number": n, "type": "timeline",
                "title": "Progres Proyek",
                "bullets": [f"Sprint saat ini: {planner.get('current_sprint', '-')}"] + bullets,
                "speaker_notes": "Highlight milestone yang sudah selesai vs yang masih berjalan.",
                "visual_suggestion": "chart", "source_agents": ["project_planner_agent"]
            }); n += 1

        if unit_test or integ_test:
            bullets = []
            if unit_test:
                bullets.append(f"Unit test coverage: {unit_test.get('coverage_percent', '-')}%")
                if unit_test.get("notes"):
                    bullets.append(unit_test["notes"])
            if integ_test:
                bullets.append(f"Integration test: {integ_test.get('status', '-')}")
            slides.append({
                "slide_number": n, "type": "testing",
                "title": "Kualitas & Pengujian",
                "bullets": bullets,
                "speaker_notes": "Jelaskan strategi testing dan gap yang masih perlu ditutup.",
                "visual_suggestion": "chart", "source_agents": ["unit_testing_agent", "integration_testing_agent"]
            }); n += 1

        if security:
            slides.append({
                "slide_number": n, "type": "security",
                "title": "Keamanan Aplikasi",
                "bullets": security.get("audit_findings", []) + [f"Risk level saat ini: {security.get('risk_level', '-')}"],
                "speaker_notes": "Sampaikan mitigasi yang sudah dan belum dilakukan.",
                "visual_suggestion": "table", "source_agents": ["security_agent"]
            }); n += 1

        if devops:
            slides.append({
                "slide_number": n, "type": "devops",
                "title": "Deployment & Monitoring",
                "bullets": [f"CI/CD: {devops.get('ci_cd', '-')}",
                            f"Deployment: {devops.get('deployment', '-')}",
                            f"Monitoring: {devops.get('monitoring', '-')}"],
                "speaker_notes": "Tunjukkan dashboard monitoring kalau memungkinkan.",
                "visual_suggestion": "diagram", "source_agents": ["devops_agent"]
            }); n += 1

        slides.append({
            "slide_number": n, "type": "demo",
            "title": "Demo Aplikasi",
            "bullets": ["Alur pemesanan dari login sampai notifikasi pesanan siap"],
            "speaker_notes": "Lakukan demo langsung / rekaman singkat di sini.",
            "visual_suggestion": "screenshot", "source_agents": ["frontend_developer_agent", "backend_developer_agent"]
        }); n += 1

        roadmap = pm.get("roadmap", [])
        if roadmap:
            slides.append({
                "slide_number": n, "type": "roadmap",
                "title": "Roadmap Selanjutnya",
                "bullets": [f"{r.get('phase')} ({r.get('duration')}): {r.get('focus')}" for r in roadmap],
                "speaker_notes": "Tutup dengan rencana ke depan agar audiens tahu arah proyek.",
                "visual_suggestion": "timeline", "source_agents": ["product_manager_agent"]
            }); n += 1

        slides.append({
            "slide_number": n, "type": "closing",
            "title": "Terima Kasih",
            "bullets": ["Pertanyaan & Diskusi"],
            "speaker_notes": "Buka sesi tanya jawab.",
            "visual_suggestion": "none", "source_agents": []
        }); n += 1

        demo_script = [
            {"step": 1, "description": "Login sebagai mahasiswa", "expected_result": "Berhasil masuk ke halaman daftar kantin"},
            {"step": 2, "description": "Pilih kantin dan tambahkan menu ke keranjang", "expected_result": "Keranjang menampilkan item dan total harga"},
            {"step": 3, "description": "Checkout dan bayar via QRIS mock", "expected_result": "Status pesanan berubah menjadi 'Diproses'"},
            {"step": 4, "description": "Simulasikan penjual menandai pesanan siap", "expected_result": "Mahasiswa menerima notifikasi 'Pesanan Siap Diambil'"},
        ]

        return {
            "presentation_id": "pres-" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S"),
            "project_name": ctx.get("project_name", ""),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "slides": slides,
            "demo_script": demo_script,
            "metadata": {
                "total_slides": len(slides),
                "estimated_duration_minutes": round(len(slides) * 1.5),
            }
        }
