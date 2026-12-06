| Variant (12 E7d prompts) | task_success | json_valid | citation_f1 | abstain_correct | fact_exact | mean latency ms |
|---|---|---|---|---|---|---|
| mlx_base | 2/12 | 11/12 | 0.256 | 12/12 | 2/12 | 5236 |
| mlx_adapter | 2/12 | 12/12 | 0.556 | 12/12 | 2/12 | 4516 |
| F16 GGUF, llama.cpp b12977, Metal | 2/12 | 12/12 | 0.556 | 12/12 | 2/12 | 5866 |
| Q4_K_M GGUF, llama.cpp b12977, Metal | 3/12 | 12/12 | 0.556 | 12/12 | 3/12 | 4045 |
| Q4_K_M GGUF, llama.cpp b12977, CPU only (4 threads) | 2/12 | 12/12 | 0.306 | 12/12 | 2/12 | 8391 |
| Q8_0 GGUF base, llama.cpp b12977, CPU only (2 threads) | 1/12 | 12/12 | 0.264 | 12/12 | 1/12 | 15869 |
| Q8_0 GGUF fine-tuned, llama.cpp b12977, CPU only (2 threads) | 2/12 | 12/12 | 0.639 | 12/12 | 2/12 | 12905 |
| WebLLM q4f16_1 base, WebGPU, Chrome 156 on Apple M2 | 0/12 | 7/12 | 0.361 | 12/12 | 1/12 | 30181 |
| WebLLM q4f16_1 fine-tuned (checkpoint 500 fused), WebGPU, Chrome 156 on Apple M2 | 2/12 | 12/12 | 0.556 | 12/12 | 2/12 | 15986 |
| WebLLM q4f16_1 base, least-squares scales, WebGPU, Chrome 156 on Apple M2 | 2/12 | 9/12 | 0.167 | 11/12 | 2/12 | 20487 |
| WebLLM q4f16_1 fine-tuned, least-squares scales, WebGPU, Chrome 156 on Apple M2 | 3/12 | 12/12 | 0.500 | 12/12 | 3/12 | 14770 |
