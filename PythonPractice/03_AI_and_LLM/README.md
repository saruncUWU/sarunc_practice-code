# 03_AI_and_LLM — AI & Local LLM Explorations

> 探索人工智能基础、大语言模型（LLM）应用、Agent 交互沙盒以及可控性验证的代码实践目录。  
> *A dedicated space for AI fundamentals, local LLM experiments, agent game sandboxes, and controllability evaluations.*

---

## 📂 目录内容 / Contents

| 文件 / 文件夹 | 说明 / Description |
| :--- | :--- |
| `emlpdCeshi.py` | **《恶魔轮盘》(Buckshot Roulette) 本地 LLM 对战测试沙盒**<br>基于回合制规则引擎接入本地 Ollama 模型，测试 LLM 在不确定性环境下的概率推理、道具规划、结构化 JSON 输出稳定性以及外部规则校验（Guardrail）兜底机制。 |
| `gpt1_local_test.py` | **初代 GPT-1 (2018) 本地离线推理测试 (`openai-gpt`)**<br>使用 Hugging Face `transformers` 在纯离线环境下加载 OpenAI 初代 GPT-1 权重，实测早期自回归预训练模型的文本续写边界与时代局限性。 |

---

## 🎮 实验一：本地模型玩《恶魔轮盘》 (`emlpdCeshi.py`)

### 实验动机 / Motivation
回合制 Roguelike / 博弈游戏具有离散的状态空间、明确的规则边界与可复现的随机种子，非常适合作为本地大模型的轻量级评测环境。本实验重点观察：
1. **概率与状态追踪**：模型能否根据剩余实弹/空包弹数量、放大镜与啤酒等道具状态做出合理决策。
2. **结构化输出稳定性**：本地中小参数模型在多轮交互中严格遵守 JSON 格式的能力。
3. **外部校验底线（Guardrail）**：当模型出现幻觉或选择非法动作（如使用不存在的道具）时，外部规则引擎拦截与重试兜底的实际效果。

### 运行环境与用法 / Quick Start

1. **前置依赖 / Prerequisites**
   - 本地安装并启动 [Ollama](https://ollama.com/)（默认端口 `http://localhost:11434/v1`）
   - 拉取测试模型（例如 `ollama pull qwen3:8b`）
   - 安装 Python OpenAI SDK：
     ```bash
     pip install openai
     ```

2. **运行测试 / Run**
   ```bash
   python emlpdCeshi.py
