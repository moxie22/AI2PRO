# -*- coding: utf-8 -*-
"""
第二步练习：改最上面三行，看回答怎么变。
下面那些先不用管，是机器内部怎么运转的。
"""
import os
from openai import OpenAI

# ========== 你动手改的地方，就这三行 ==========
QUESTION = "你会怎么形容晴天"
TEMPERATURE = 0
SYSTEM = "你是一个浪漫的诗人，通过诗歌的方式回答问题"
# ============================================

# 机器内部：连接模型
client = OpenAI(
    api_key=os.environ.get("DEEPSEEK_KEY", "").strip(),
    base_url="https://api.deepseek.com",
)

# 机器内部：把三行组装成一次提问，发出去，拿回答
resp = client.chat.completions.create(
    model="deepseek-chat",
    messages=[
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": QUESTION},
    ],
    temperature=TEMPERATURE,
)

# 机器内部：把回答打印出来
print("回答：", resp.choices[0].message.content)
