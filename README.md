# Presentation Agent

Bagian dari sistem **Agentic AI Software Dev** (Agent #21).
Tanggung jawab: **menyiapkan konten presentasi (PPT), demo script, dan ringkasan proyek**
dari hasil kerja agent-agent lain.

## Posisi dalam sistem multi-agent

```
[Business Analyst] [Product Manager] [Architect] [DB Designer] [API Designer]
[UI Designer] [UX Designer] [DevOps] [Testing] [Security] ... dst
                    │
                    ▼
          Orchestrator Agent  (mengumpulkan semua output)
                    │
                    ▼
          Presentation Agent  <-- INI
                    │
                    ▼
       JSON Presentasi Terstruktur
                    │
                    ▼
   Renderer (python-pptx / Google Slides API / dll)  <-- di luar scope agent ini
                    │
                    ▼
              File .pptx
```

**Kenapa outputnya JSON, bukan langsung .pptx?**
Presentation Agent fokus ke *konten* (apa yang mau disampaikan), bukan *styling*.
Renderer bisa diganti-ganti tanpa menyentuh logic agent ini, dan JSON-nya juga
lebih mudah dites/divalidasi otomatis.

## Struktur file

```
presentation_agent/
├── web_app.py                # Server FastAPI untuk Backend & UI Web ← BARU
├── templates/                # Berisi file index.html (Web UI) ← BARU
├── static/                   # Berisi aset CSS dan JavaScript ← BARU
├── interactive_cli.py        # Mode interaktif CLI (input + chat/revisi)
├── run_example.py            # Mode otomatis (simulasi dipanggil Orchestrator)
├── presentation_agent.py     # Class utama: PresentationAgent
├── llm_client.py             # Abstraksi LLM (OpenAICompatibleClient + MockLLMClient)
├── schemas.py                # Kontrak/skema output + validator
├── orchestrator_context.json # Mock gabungan output agent lain
└── presentation_output.json  # Hasil generate (dibuat setelah script dijalankan)
```

## Input contract (dari Orchestrator)

Presentation Agent menerima satu dict/JSON berisi key per agent, contoh:

```json
{
  "project_name": "...",
  "project_description": "...",
  "business_analyst_agent": { "problem_statement": "...", "user_stories": [...] },
  "product_manager_agent": { "vision": "...", "mvp_features": [...], "roadmap": [...] },
  "software_architect_agent": { "architecture_style": "...", "components": [...], "tech_stack": {...} },
  ...
}
```

Lihat `mock_data/orchestrator_context.json` untuk contoh lengkap (mencakup ~15 agent).
Selama Orchestrator/agent lain belum jadi, mock file ini yang dipakai sebagai pengganti.

## Output contract (untuk Renderer)

Lihat `schemas.py`. Ringkasnya:

```json
{
  "presentation_id": "pres-20260716...",
  "project_name": "...",
  "generated_at": "...",
  "slides": [
    {
      "slide_number": 1,
      "type": "title",
      "title": "...",
      "bullets": ["..."],
      "speaker_notes": "...",
      "visual_suggestion": "diagram | table | chart | screenshot | none",
      "source_agents": ["business_analyst_agent"]
    }
  ],
  "demo_script": [
    {"step": 1, "description": "...", "expected_result": "..."}
  ],
  "metadata": {"total_slides": 15, "estimated_duration_minutes": 22}
}
```

`source_agents` di tiap slide penting untuk **traceability** — supaya jelas
slide itu datanya dari agent mana (berguna untuk debugging pipeline multi-agent).

## Cara menjalankan

### Mode Web UI (Paling Direkomendasikan) 🌟

Aplikasi ini sekarang memiliki antarmuka web interaktif yang cantik (Premium UI) di mana Anda bisa langsung ngobrol dengan AI untuk menyusun presentasi.

1. Instalasi dependensi tambahan:
   ```bash
   pip install fastapi uvicorn pydantic
   ```
2. Jalankan server FastAPI:
   ```bash
   uvicorn web_app:app --reload
   ```
3. Buka browser dan arahkan ke: **http://localhost:8000**
4. Mulai chat di mode wawancara, AI akan otomatis menyusun presentasi saat wawancara selesai.

### Mode Interaktif CLI (Lama)

```bash
cd presentation_agent
python interactive_cli.py
```

Flow:
1. Pilih sumber data (file JSON / input manual)
2. Atur setting (jumlah slide, bahasa, dll)
3. Agent generate presentasi
4. Review & revisi via chat (bisa iterasi sampai puas)
5. Ketik `done` untuk simpan

### Mode Otomatis (cara lama)

```bash
cd presentation_agent
python run_example.py
```

Tanpa API key sama sekali, kedua script akan otomatis memakai `MockLLMClient`
(logic rule-based, tidak butuh internet) dan tetap menghasilkan JSON valid.

## Kalau sudah mau pakai LLM asli

Bebas provider, asal expose endpoint kompatibel format OpenAI chat completions
(OpenAI langsung, banyak gateway ke Claude, atau LLM lokal seperti Ollama/vLLM
yang punya OpenAI-compatible endpoint):

```bash
export LLM_API_KEY="xxxx"
export LLM_BASE_URL="https://api.openai.com/v1"   # ganti sesuai provider
export LLM_MODEL="gpt-4o-mini"                     # ganti sesuai model
python3 run_example.py
```

`PresentationAgent` sendiri tidak tahu-menahu provider mana yang dipakai —
dia hanya bergantung pada interface `LLMClient.generate(system_prompt, user_prompt)`.
Ini memudahkan kalau nanti mau ganti ke provider lain, tinggal buat class baru
yang implement `LLMClient`.

## Integrasi dengan Orchestrator Agent (rencana ke depan)

Saat Orchestrator Agent sungguhan sudah jadi, dia cukup memanggil:

```python
from presentation_agent import PresentationAgent
from llm_client import OpenAICompatibleClient  # atau client lain

context = orchestrator.collect_all_agent_outputs()  # dari agent lain di tim
agent = PresentationAgent(llm_client=OpenAICompatibleClient())
result = agent.generate(context)
# result -> dikirim ke Renderer (python-pptx) untuk jadi file .pptx
```

Tidak ada perubahan pada `PresentationAgent` yang dibutuhkan — cukup ganti
sumber `context` dari mock file menjadi hasil agregasi Orchestrator asli.
