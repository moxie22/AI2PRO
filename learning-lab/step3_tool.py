# -*- coding: utf-8 -*-
"""
第三步实验：让模型学会用工具查天气
你只改一行：城市名
"""
import os
from openai import OpenAI

# ========== 你动手改的地方 ==========
CITY = "北京"          # 改成你想查的城市
# ===================================

client = OpenAI(
    api_key=os.environ.get("DEEPSEEK_KEY", "").strip(),
    base_url="https://api.deepseek.com",
)

# 告诉模型：你有一个查天气的工具，长这样
tools = [{
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "获取指定城市的实时天气情况",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "城市名称"}
            },
            "required": ["city"]
        }
    }
}]

# 假装这是天气 API（真实项目里这里会去请求天气服务）
def fake_get_weather(city):
    data = {
        "北京": "晴，25℃，微风",
        "上海": "多云，28℃，东南风3级",
        "广州": "雷阵雨，30℃，湿度85%",
        "深圳": "晴，32℃，紫外线强",
    }
    return data.get(city, "晴，26℃")

QUESTION = f"{CITY}今天天气怎么样？"

# 第一次：不带工具，看它怎么说
print("【第一次：不给工具】")
print("问：", QUESTION)
resp1 = client.chat.completions.create(
    model="deepseek-chat",
    messages=[{"role": "user", "content": QUESTION}],
)
print("答：", resp1.choices[0].message.content)
print()

# 第二次：带上工具，看它怎么反应
print("【第二次：给了工具】")
print("问：", QUESTION)
resp2 = client.chat.completions.create(
    model="deepseek-chat",
    messages=[{"role": "user", "content": QUESTION}],
    tools=tools,
    tool_choice="auto",
)
msg = resp2.choices[0].message

if msg.tool_calls:
    for tc in msg.tool_calls:
        print("模型决定调用工具：", tc.function.name)
        print("传的参数：", tc.function.arguments)
        city = eval(tc.function.arguments)["city"]
        result = fake_get_weather(city)
        print("工具返回：", result)
else:
    print("模型没调用工具，直接答：", msg.content)
