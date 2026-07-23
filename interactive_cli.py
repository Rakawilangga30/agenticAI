"""
interactive_cli.py
-------------------
Mode interaktif untuk Presentation Agent.

Cara pakai:
    python interactive_cli.py

Flow:
  1. User memilih sumber data (file JSON / input manual)
  2. User bisa atur setting (jumlah slide, bahasa, dll)
  3. Agent generate presentasi
  4. User bisa review dan revisi via chat (loop sampai puas)
  5. Hasil akhir disimpan ke file JSON

Tidak butuh API key — otomatis pakai MockLLMClient kalau LLM_API_KEY belum diset.
"""

import json
import os
import sys
import time

from presentation_agent import PresentationAgent
from llm_client import MockLLMClient, OpenAICompatibleClient


# ────────────────────────────────────────────────────────────
# Utilitas tampilan
# ────────────────────────────────────────────────────────────

def clear_screen():
    os.system("cls" if os.name == "nt" else "clear")


def print_header():
    print()
    print("═" * 55)
    print("  🎤  PRESENTATION AGENT — Interactive Mode")
    print("═" * 55)
    print()


def print_divider(char="─", width=55):
    print(char * width)


def print_slide_summary(slides):
    """Tampilkan ringkasan slide dalam format tabel."""
    print()
    print_divider()
    print(f"  {'No':>3}  {'Tipe':<15}  Judul")
    print_divider()
    for s in slides:
        print(f"  {s['slide_number']:>3}. [{s['type']:<12}]  {s['title']}")
    print_divider()
    print()


def loading_animation(message, duration=1.5):
    """Animasi loading sederhana."""
    frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
    end_time = time.time() + duration
    i = 0
    while time.time() < end_time:
        print(f"\r  {frames[i % len(frames)]} {message}", end="", flush=True)
        time.sleep(0.1)
        i += 1
    print(f"\r  ✓ {message}  ")


def prompt_input(label, default=None, explanation=None, agent=None):
    """Input dengan default value dan dukungan obrolan bebas ke AI."""
    if explanation:
        print(f"  ℹ️  {explanation}")
        
    while True:
        if default is not None:
            raw = input(f"  {label} [default: {default}]: ").strip()
            if not raw:
                return default
        else:
            raw = input(f"  {label}: ").strip()
            if not raw:
                print("  ⚠ Tidak boleh kosong.")
                continue

        # Deteksi kalau user ingin ngobrol (pakai prefix '?')
        if raw.startswith("?"):
            if agent:
                question = raw[1:].strip()
                if not question:
                    question = f"Jelaskan maksud dari form '{label}' ini."
                
                print("\n  🤖 Asisten sedang mengetik...")
                try:
                    answer = agent.answer_question(label, question)
                    print(f"  🤖 Asisten: {answer}\n")
                except Exception as e:
                    print(f"  ⚠ Gagal menghubungi asisten: {e}\n")
                continue
            else:
                print("  ⚠ Fitur tanya asisten tidak tersedia (agent belum di-load).\n")
                continue
        
        return raw


def prompt_choice(label, options, default=1):
    """Pilihan angka dari list options."""
    print(f"\n  {label}")
    for i, opt in enumerate(options, 1):
        marker = "→" if i == default else " "
        print(f"  {marker} [{i}] {opt}")
    while True:
        raw = input(f"\n  Pilih [1-{len(options)}, default: {default}]: ").strip()
        if not raw:
            return default
        try:
            choice = int(raw)
            if 1 <= choice <= len(options):
                return choice
        except ValueError:
            pass
        print(f"  ⚠ Pilih angka 1-{len(options)}")


# ────────────────────────────────────────────────────────────
# Fase 1: Setup
# ────────────────────────────────────────────────────────────

def setup_llm_client():
    """Pilih LLM client berdasarkan environment variable."""
    if os.environ.get("LLM_API_KEY"):
        print("  ✓ LLM_API_KEY ditemukan → memakai LLM asli")
        return OpenAICompatibleClient()
    else:
        print("  ℹ LLM_API_KEY tidak diset → memakai MockLLMClient (tanpa API key)")
        return MockLLMClient()


def choose_data_source():
    """Pilih sumber data: file JSON atau input manual."""
    choice = prompt_choice(
        "📁 Sumber data:",
        [
            "Pakai file context yang sudah ada (orchestrator_context.json)",
            "Input manual (ketik sendiri info proyek)",
            "Mode Interview (Ngobrol bebas dengan Asisten AI) 🌟 BARU!"
        ],
    )
    return choice


def load_from_file(agent=None):
    """Load context dari file JSON."""
    default_path = "orchestrator_context.json"
    path = prompt_input("📄 Path file context", default=default_path, agent=agent)
    try:
        with open(path, "r", encoding="utf-8") as f:
            context = json.load(f)
        print(f"  ✓ Berhasil memuat: {path}")
        return context
    except FileNotFoundError:
        print(f"  ✗ File tidak ditemukan: {path}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"  ✗ File bukan JSON valid: {e}")
        sys.exit(1)


def input_manual_context(agent=None):
    """User input manual info proyek field-by-field."""
    print("\n  📝 Masukkan informasi proyek:")
    print_divider()

    project_name = prompt_input("Nama proyek", agent=agent)
    project_desc = prompt_input("Deskripsi singkat proyek")

    context = {
        "project_name": project_name,
        "project_description": project_desc,
    }

    # Business Analyst
    print("\n  ── Business Analyst ──")
    problem = prompt_input("Masalah utama yang diselesaikan (kosongkan jika skip)", agent=agent)
    if problem:
        stakeholders_raw = prompt_input("Stakeholders (pisah koma)", default="Pengguna, Admin", agent=agent)
        context["business_analyst_agent"] = {
            "problem_statement": problem,
            "stakeholders": [s.strip() for s in stakeholders_raw.split(",")],
        }

    # Product Manager
    print("\n  ── Product Manager ──")
    vision = prompt_input("Visi produk (kosongkan jika skip)", agent=agent)
    if vision:
        print("  Fitur MVP (ketik satu per baris, kosongkan untuk selesai):")
        features = []
        while True:
            f = input("    - ").strip()
            if not f:
                break
            features.append(f)
        context["product_manager_agent"] = {
            "vision": vision,
            "mvp_features": features if features else ["Fitur utama akan ditentukan"],
            "roadmap": [],
        }

    # Software Architect
    print("\n  ── Software Architect ──")
    arch_style = prompt_input("Gaya arsitektur (misal: Monolith, Microservices)", default="", agent=agent)
    if arch_style:
        tech_backend = prompt_input("Tech stack backend", default="Python (FastAPI)", agent=agent)
        tech_frontend = prompt_input("Tech stack frontend", default="React", agent=agent)
        tech_db = prompt_input("Database", default="PostgreSQL", agent=agent)
        context["software_architect_agent"] = {
            "architecture_style": arch_style,
            "components": [],
            "tech_stack": {
                "backend": tech_backend,
                "frontend": tech_frontend,
                "database": tech_db,
            },
        }

    # Ringkasan input
    print()
    print_divider()
    agent_count = sum(1 for k in context if k.endswith("_agent"))
    print(f"  ✓ Context terkumpul: {agent_count} agent section(s)")
    print_divider()

    return context


def configure_settings():
    """Konfigurasi tambahan sebelum generate."""
    print("\n  ⚙️  Pengaturan (tekan Enter untuk pakai default):")
    print_divider()

    include_demo = prompt_input("Sertakan demo script? [Y/n]", default="Y")

    return {
        "include_demo": include_demo.lower() in ("y", "yes", "ya"),
    }


def run_interview_mode(agent):
    """Jalankan mode wawancara interaktif."""
    print("\n  🤖 Memulai Mode Interview...")
    print_divider()
    print("  Ketik obrolanmu secara bebas. Jika Asisten merasa informasi sudah cukup,")
    print("  dia akan otomatis memproses presentasi.")
    print("  Ketik 'keluar' atau 'quit' jika ingin membatalkan.")
    print_divider()

    messages = [{"role": "system", "content": agent.INTERVIEW_SYSTEM_PROMPT}] if hasattr(agent, 'INTERVIEW_SYSTEM_PROMPT') else []
    
    # Trigger sapaan awal wawancara
    loading_animation("Menunggu asisten...", 1.0)
    try:
        reply = agent.chat_interview(messages)
        messages.append({"role": "assistant", "content": reply})
        print(f"\n  🤖 Asisten: {reply}\n")
    except Exception as e:
        print(f"\n  ⚠ Gagal memulai wawancara: {e}\n")
        sys.exit(1)

    while True:
        user_input = input("  Kamu: ").strip()
        if not user_input:
            continue
        if user_input.lower() in ("keluar", "quit", "exit"):
            print("  👋 Wawancara dibatalkan.")
            sys.exit(0)
            
        messages.append({"role": "user", "content": user_input})
        print()
        loading_animation("Asisten sedang mengetik...", 1.0)
        
        try:
            reply = agent.chat_interview(messages)
            
            # Cek apakah wawancara selesai
            is_done = "[DONE]" in reply
            if is_done:
                reply = reply.replace("[DONE]", "").strip()

            if reply:
                messages.append({"role": "assistant", "content": reply})
                print(f"\n  🤖 Asisten: {reply}\n")
                
            if is_done:
                print("  ✅ Asisten: Informasi sudah cukup! Sedang merangkum JSON context...\n")
                break
                
        except Exception as e:
            print(f"\n  ⚠ Gagal membalas: {e}\n")
            messages.pop() # hapus input terakhir agar bisa diulang
            continue

    # Ekstrak json
    loading_animation("Mengekstrak data dari obrolan...", 2.0)
    try:
        context = agent.extract_context_from_interview(messages)
        return context
    except Exception as e:
        print(f"\n  ⚠ Gagal mengekstrak context: {e}\n")
        sys.exit(1)

# ────────────────────────────────────────────────────────────
# Fase 2: Generate & Revisi
# ────────────────────────────────────────────────────────────

def generate_presentation(agent, context):
    """Generate presentasi dan tampilkan hasilnya."""
    print()
    loading_animation("Menganalisis context dari agent-agent lain...", 1.0)
    loading_animation("Menyusun struktur slide...", 0.8)
    loading_animation("Menulis konten dan speaker notes...", 1.0)

    presentation = agent.generate(context)

    loading_animation("Memvalidasi output...", 0.5)
    print()

    total = presentation["metadata"]["total_slides"]
    duration = presentation["metadata"]["estimated_duration_minutes"]

    print(f"  ✅ Presentasi berhasil dibuat!")
    print(f"     📊 {total} slide | ⏱  ~{duration} menit")

    print_slide_summary(presentation["slides"])

    return presentation


def revision_loop(agent, presentation):
    """Loop interaktif untuk revisi presentasi."""
    print("  💬 Kamu bisa merevisi presentasi di atas.")
    print("     Contoh instruksi:")
    print("       • \"Tambahkan slide tentang analisis kompetitor\"")
    print("       • \"Hapus slide demo\"")
    print("       • \"Ubah judul slide 3 jadi Masalah Mahasiswa\"")
    print()
    print("     Ketik 'done' / 'selesai' untuk simpan & keluar.")
    print()

    revision_count = 0

    while True:
        try:
            instruction = input("  🔄 Revisi > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not instruction:
            continue

        if instruction.lower() in ("done", "selesai", "quit", "exit", "q"):
            break

        revision_count += 1
        print()
        loading_animation(f"Merevisi presentasi (revisi #{revision_count})...", 1.2)

        try:
            presentation = agent.revise(presentation, instruction)
            total = presentation["metadata"]["total_slides"]
            duration = presentation["metadata"]["estimated_duration_minutes"]

            print(f"\n  ✅ Revisi #{revision_count} selesai!")
            print(f"     📊 {total} slide | ⏱  ~{duration} menit")

            print_slide_summary(presentation["slides"])

        except Exception as e:
            print(f"\n  ⚠ Gagal merevisi: {e}")
            print("  Coba instruksi lain.\n")

    return presentation


def save_output(presentation, path="presentation_output.json"):
    """Simpan hasil akhir ke file JSON."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(presentation, f, ensure_ascii=False, indent=2)
    print(f"\n  💾 Disimpan ke: {path}")


# ────────────────────────────────────────────────────────────
# Main
# ────────────────────────────────────────────────────────────

def main():
    clear_screen()
    print_header()

    # Setup LLM
    client = setup_llm_client()
    agent = PresentationAgent(llm_client=client)

    # Sambutan Asisten
    print("\n  🤖 Asisten sedang menyiapkan sambutan...")
    try:
        greeting = agent.generate_greeting()
        print(f"\n  🤖 Asisten: {greeting}\n")
    except Exception as e:
        print(f"\n  ⚠ Gagal men-generate sambutan: {e}\n")

    # Fase 1: Pilih sumber data
    source = choose_data_source()
    if source == 1:
        context = load_from_file(agent=agent)
    elif source == 2:
        context = input_manual_context(agent=agent)
    else:
        context = run_interview_mode(agent)

    # Konfigurasi
    settings = configure_settings()

    # Fase 2: Generate
    presentation = generate_presentation(agent, context)

    # Fase 3: Review & Revisi (loop)
    presentation = revision_loop(agent, presentation)

    # Simpan
    save_output(presentation)

    print()
    print("  🎉 Selesai! Presentasi siap dipakai.")
    print()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n  👋 Dibatalkan oleh user.")
        sys.exit(0)
    except Exception as e:
        print(f"\n  [error] {e}", file=sys.stderr)
        sys.exit(1)
