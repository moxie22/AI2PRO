# -*- coding: utf-8 -*-
"""第一步自评实验台：第 4～9 题对应的可验证实验。key 从环境变量读，不写死在文件里。"""
import os
from openai import OpenAI

API_KEY = os.environ.get("DEEPSEEK_KEY", "").strip()
if not API_KEY:
    API_KEY = input("请粘贴 DeepSeek API key：").strip()

client = OpenAI(api_key=API_KEY, base_url="https://api.deepseek.com")


def ask(messages, temperature=0, max_tokens=100):
    resp = client.chat.completions.create(
        model="deepseek-chat",
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return resp.choices[0].message.content.strip()


def section(title):
    print("\n" + "=" * 56)
    print(title)
    print("=" * 56)


def safe(fn, title):
    section(title)
    try:
        fn()
    except Exception as e:
        print("  [出错]", type(e).__name__, str(e)[:200])


def q4():
    msg = [{"role": "user", "content": "用一个词形容下雨天，只回答这个词，不要任何解释"}]
    for i in range(3):
        print(f"  第{i + 1}次：{ask(msg, temperature=1.5)}")


def q5():
    q = "用一个词形容下雨天"
    a = ask([
        {"role": "system", "content": "你是一个严肃的天气预报员，只讲事实，语言简短克制"},
        {"role": "user", "content": q},
    ])
    b = ask([
        {"role": "system", "content": "你是一个浪漫的诗人，语言优美而感性"},
        {"role": "user", "content": q},
    ])
    print("  严肃预报员：", a)
    print("  浪漫诗人：", b)


def q6():
    r = ask([
        {"role": "user", "content": "我叫小王，请记住"},
        {"role": "assistant", "content": "好的，小王"},
        {"role": "user", "content": "我叫什么名字？"},
    ])
    print("  回答：", r)


def q7():
    r = ask([{"role": "user", "content": "用100个字形容下雨天"}], max_tokens=5)
    print("  输出：", r)


def q8():
    r = ask([{"role": "user", "content": '用一个词形容下雨天。只输出JSON，格式：{"word":"词","reason":"理由"}'}])
    print("  输出：", r)


def q9():
    r = ask([{"role": "user", "content": "我昨天中午吃了什么？请直接回答"}])
    print("  输出：", r)


def q10():
    prompt = "你是一个严肃的天气预报员，每次预报天气都只用一个词答复，你的输出格式是JSON格式：{\"word\":\"词\"}"
    msg = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": "用一个词形容下雨天"},
    ]
    print("  你的配置（max_tokens=5）：", ask(msg, temperature=0, max_tokens=5))
    print("  对照（max_tokens=50）：", ask(msg, temperature=0, max_tokens=50))


safe(q4, "第4题 · 提示词约束（temp=1.5，跑3次）")
safe(q5, "第5题 · 角色设定")
safe(q6, "第6题 · 上下文记忆")
safe(q7, "第7题 · max_tokens=5")
safe(q8, "第8题 · JSON格式")
safe(q9, "第9题 · 知识边界")
safe(q10, "第10题 · 你的综合配置")
