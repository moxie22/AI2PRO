# -*- coding: utf-8 -*-
"""
temperature 实验：同一个问题，改一个数字，看输出怎么变。
你只需要动三个地方，都标在下面了。
"""
import os
from openai import OpenAI

# ========== 你可以改的地方 ==========
QUESTION = "用一个词形容下雨天"    # 想试别的问题就改这行引号里的话
TIMES = 5                          # 每个温度跑几次
# ====================================

# 优先读环境变量，读不到再提示输入（key 不写死在文件里）
API_KEY = os.environ.get("DEEPSEEK_KEY", "").strip()
if not API_KEY:
    API_KEY = input("请粘贴你的 DeepSeek API key（sk- 开头），然后按回车：").strip()

client = OpenAI(api_key=API_KEY, base_url="https://api.deepseek.com")


def ask(temp):
    """用某个 temperature 问一次，返回回答"""
    resp = client.chat.completions.create(
        model="deepseek-chat",
        messages=[{"role": "user", "content": QUESTION}],
        temperature=temp,
        max_tokens=50,
    )
    return resp.choices[0].message.content.strip()


print("问题：", QUESTION)
print("=" * 40)

for temp in [0, 1.5]:
    print(f"\n【temperature = {temp}】")
    for i in range(TIMES):
        print(f"  第{i + 1}次：{ask(temp)}")
