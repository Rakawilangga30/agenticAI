"""
run_example.py
----------------
Contoh pemakaian Presentation Agent, mensimulasikan bagaimana
Orchestrator Agent akan memanggilnya.

Cara pakai:
    python run_example.py

Kalau environment variable LLM_API_KEY belum diset, script ini otomatis
pakai MockLLMClient (tidak butuh internet/API key sama sekali) supaya
tetap bisa didemokan di kelas.

Kalau sudah punya API key (OpenAI, atau provider lain yang kompatibel
format OpenAI chat completions), set dulu:

    export LLM_API_KEY="sk-xxxx"
    export LLM_BASE_URL="https://api.openai.com/v1"   # atau endpoint provider lain
    export LLM_MODEL="gpt-4o-mini"                     # atau model lain

lalu jalankan lagi script ini -> otomatis pakai LLM asli.
"""

import json
import os
import sys

from presentation_agent import PresentationAgent
from llm_client import MockLLMClient, OpenAICompatibleClient


def load_mock_context(path: str = "orchestrator_context.json") -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    context = load_mock_context()

    if os.environ.get("LLM_API_KEY"):
        print("[info] LLM_API_KEY ditemukan -> memakai OpenAICompatibleClient (LLM asli).")
        client = OpenAICompatibleClient()
    else:
        print("[info] LLM_API_KEY tidak diset -> memakai MockLLMClient (tanpa API key).")
        client = MockLLMClient()

    agent = PresentationAgent(llm_client=client)
    presentation = agent.generate(context)

    output_path = "presentation_output.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(presentation, f, ensure_ascii=False, indent=2)

    print(f"\n[ok] Presentasi berhasil dibuat: {presentation['metadata']['total_slides']} slide, "
          f"estimasi durasi {presentation['metadata']['estimated_duration_minutes']} menit.")
    print(f"[ok] Disimpan ke: {output_path}\n")

    print("Ringkasan slide:")
    for s in presentation["slides"]:
        print(f"  {s['slide_number']:>2}. [{s['type']}] {s['title']}")

    return presentation


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[error] {e}", file=sys.stderr)
        sys.exit(1)
