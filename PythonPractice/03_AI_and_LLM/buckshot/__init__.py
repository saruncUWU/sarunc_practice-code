"""buckshot：本地 LLM《恶魔轮盘》评测实验的规则引擎与分析包。

模块划分：
- engine.py   纯 Python 规则引擎（不依赖 LLM / 网络 / 文件）
- dealer.py   庄家的确定性策略
- prompts.py  系统提示词与观测文本模板
- parsing.py  模型输出的结构化解析
- llm.py      OpenAI 兼容接口的最小封装
- config.py   实验配置（JSON -> dataclass）
- runner.py   单局/批量实验执行、重试与兜底
- results.py  JSONL 读写、续跑、指标汇总与表格
- cli.py      命令行入口（run / report）
"""
