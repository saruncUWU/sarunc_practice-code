#!/usr/bin/env python3
"""本地 LLM《恶魔轮盘》评测实验 —— 新入口（旧版 emlpdCeshi.py 原样保留作对照）。

运行（在 03_AI_and_LLM 目录下）：
    python buckshot_experiment.py run --config configs/default.json
    python buckshot_experiment.py run --config configs/default.json --dry-run --games 2
    python buckshot_experiment.py report results/<run_id>
    python -m unittest discover -s tests -v

--------------------------------------------------------------------------------
这个文件解决什么问题：优化点与实际价值
--------------------------------------------------------------------------------
1. 规则与 LLM 彻底解耦（buckshot/engine.py）。
   旧版规则、回合推进、重试、兜底、写文件全在 run_single_game 里，和 OpenAI 调用绑死，
   没法单测；现在引擎是纯 Python，给定 seed + 动作序列结果完全可复现，不 import openai。
   -> 实际价值：规则可以放心改、放心测；换任意模型/接口不需要碰规则代码。

2. 修掉 3 个影响结果可信度的问题（细节见 README 与 tests/test_engine.py）。
   - 旧版庄家 shoot_dealer 会被解析成打自己（实弹自伤），玩家胜率被严重高估；
     现在射击按目标命名：玩家打庄家用 shoot_dealer，庄家打玩家用 shoot_player。
   - 旧版庄家回合最多 6 步的隐藏截断（连续用道具+空包自击时触发），现在与玩家同规则。
   - 旧版“已知弹种后仍能接受 use:magnifying_glass”，现在 apply_action 与 legal_actions
     一致，非法动作不改变任何状态。
   -> 实际价值：对比实验的胜负数字终于能反映模型水平，而不是引擎 bug 的产物。

3. 实验可复现、可中断续跑（buckshot/results.py + runner.py）。
   每次运行写 results/<run_id>/meta.json（配置快照 + 配置 hash + 时间）和 games.jsonl
   （模型、温度、提示词版本/hash、seed、每步动作/合法性/重试/耗时/失败原因、完整 stats）。
   同一个 --run-id 重跑时校验配置 hash 并跳过已完成对局；结果文件末尾写坏的半行会被忽略，
   新记录前自动补换行，不会和残行粘连；汇总前按 (variant, game_id) 去重。
   -> 实际价值：换模型/提示词不会把数据混在一起；跑到一半中断不用重来。

4. 结构化输出解析更稳（buckshot/parsing.py + llm.py）。
   支持 ```json 围栏、前后杂文本、字符串里带花括号、多个 JSON 对象；区分空响应、
   非法 JSON、缺字段、字段类型错误；超时/连接失败/HTTP 错误都变成可统计的 error 类别，
   而不是让整轮实验崩掉（重试和兜底次数照常计数）。
   -> 实际价值：本地小模型的输出很“脏”，这些失败必须能量化，否则对比不公平。

5. 指标更完整（buckshot/results.py）。
   胜率、合法输出率、首轮合法率、非法动作/解析失败/传输失败次数、重试、兜底、
   延迟均值/中位/P95、自击实弹率、平均回合数。延迟按每次 LLM 请求统计（旧版是局均值的均值），
   自击实弹用引擎返回的结构化 shell 判断（旧版靠中文文案里“实弹”二字匹配）。
   -> 实际价值：能回答“这个模型是更准，还是只是运气好/更会重试”。

6. 配置驱动的对比实验（configs/*.json）。
   模型列表、温度、局数、seed 基数、提示词策略、重试次数、超时、结果目录都在 JSON 里；
   一份配置可以声明多个 variant（模型 × 提示词），一起跑、一起出表。
   -> 实际价值：加模型/换提示词不用改代码，能直接做消融对比，也方便复现给别人看。

局限（诚实说明）：
- 每局样本量仍小（默认 10 局/variant），结论只适合作为趋势参考；
- 温度 > 0 时模型本身不可复现，本项目的可复现指“引擎 + 种子 + 配置 + 记录”；
- 同一 run_id 的并发写入没有加锁，不要两个进程同时写同一次实验；
- 本地模型受机器性能影响，延迟指标只代表这台机器上的相对比较。
"""

from __future__ import annotations

from buckshot.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
