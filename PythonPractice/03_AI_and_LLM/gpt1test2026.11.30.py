"""
Project: Local GPT-1 Inference Test
Description: Loaded OpenAI's original GPT-1 model (2018) from local weights using Hugging Face transformers in offline mode. Tested with a simple translation prompt.
"""

import os
from transformers import AutoModelForCausalLM, AutoTokenizer

# 强制本地离线加载
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

# 指向你的本地文件夹路径
# 注意最后加上了 \openai-gpt
local_path = r"D:\ZSLS\AibenQ\pythonCod3\SGG_xXSy\SSG_ph3_langchainUndETC\gpt1-local\openai-gpt"

print("正在加载分词器...")
tokenizer = AutoTokenizer.from_pretrained(local_path, local_files_only=True)

print("正在加载模型...")
# 现代 transformers 会自动检测并使用 model.safetensors
model = AutoModelForCausalLM.from_pretrained(local_path, local_files_only=True)

print("加载成功！开始生成：\n")

# 注意：GPT-1 只懂英文续写，给它一段英文开头
prompt = "Translate the following English to German. The cat is on the table. ->"
inputs = tokenizer(prompt, return_tensors="pt")

# 生成文本
outputs = model.generate(
    **inputs,
    max_length=60,
    do_sample=True,
    temperature=0.8,
    pad_token_id=tokenizer.eos_token_id # 避免警告
)

print(tokenizer.decode(outputs[0], skip_special_tokens=True))