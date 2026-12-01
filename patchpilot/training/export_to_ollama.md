# Export LoRA adapter to Ollama

1. Merge the LoRA adapter in the Colab notebook.
2. Convert the merged Hugging Face model to GGUF using `llama.cpp/convert_hf_to_gguf.py`:
   ```bash
   python convert_hf_to_gguf.py ../patchpilot-merged --outtype q4_k_m --outfile patchpilot-q4_k_m.gguf
   ```
3. Create `Modelfile.patchpilot`:
   ```text
   FROM ./patchpilot-q4_k_m.gguf
   PARAMETER temperature 0.1
   PARAMETER seed 42
   SYSTEM You are PatchPilot, a code-debugging assistant.
   ```
4. Import it:
   ```bash
   ollama create patchpilot:qwen2.5-coder-3b -f Modelfile.patchpilot
   ```
5. Set `LLM_MODEL=patchpilot:qwen2.5-coder-3b`.
