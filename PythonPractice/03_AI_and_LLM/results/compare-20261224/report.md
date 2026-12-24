| Variant | Model | Prompt | Games | W/D/L | Win rate | Legal output rate | First-try legal rate | Illegal actions | Retries | Fallbacks | Latency mean (s) | Latency P95 (s) | Self-shot live rate | Avg rounds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3-8b-baseline | qwen3:8b | baseline | 10 | 5/0/5 | 50.0% | 100.0% | 100.0% | 0 | 0 | 0 | 4.01 | 5.37 | 41.2% | 3.2 |
| qwen3-8b-cautious | qwen3:8b | cautious | 10 | 5/0/5 | 50.0% | 98.3% | 98.2% | 1 | 1 | 0 | 3.80 | 4.54 | 30.8% | 3.3 |
| qwen3.5-4b-baseline | qwen3.5:4b | baseline | 10 | 3/0/7 | 30.0% | 92.1% | 92.7% | 6 | 7 | 0 | 1.88 | 4.49 | 59.1% | 3.6 |
| gemma4-e4b-baseline | gemma4:e4b | baseline | 10 | 3/0/7 | 30.0% | 96.7% | 96.6% | 2 | 2 | 0 | 1.95 | 2.81 | 100.0% | 3.5 |

| Variant | LLM attempts | Legal outputs | Parse failures | Illegal actions | Transport errors | Decisions | Retries | Fallbacks |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| qwen3-8b-baseline | 78 | 78 | 0 | 0 | 0 | 78 | 0 | 0 |
| qwen3-8b-cautious | 58 | 57 | 0 | 1 | 0 | 57 | 1 | 0 |
| qwen3.5-4b-baseline | 89 | 82 | 1 | 6 | 0 | 82 | 7 | 0 |
| gemma4-e4b-baseline | 61 | 59 | 0 | 2 | 0 | 59 | 2 | 0 |
