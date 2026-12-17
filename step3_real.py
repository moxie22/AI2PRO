# -*- coding: utf-8 -*-
"""
第三步：接入真实天气 API
你只改两处：KEY 和 HOST（下面标了「改这里」）
"""
import os
import requests
from openai import OpenAI

# ========== 你动手改的地方 ==========
QWEATHER_KEY = ""       # 改这里1：和风天气控制台生成的 API KEY
API_HOST = ""           # 改这里2：控制台给你的 API Host，不带 https://
CITY = "北京"            # 想查的城市（经纬度见下面 CITIES）
# ===================================

# 城市 → 经纬度（和风新版接口用经纬度，不用城市名）
CITIES = {
    "北京": ("39.90", "116.41"),
    "上海": ("31.23", "121.47"),
    "广州": ("23.13", "113.26"),
    "深圳": ("22.54", "114.06"),
}

DEEPSEEK_KEY = os.environ.get("DEEPSEEK_KEY", "").strip()


# 真实天气函数：发 HTTP 请求去和风天气问
def get_weather(city):
    lat, lon = CITIES[city]
    url = f"https://{API_HOST}/weather/v1/current/{lat}/{lon}"
    headers = {"X-QW-Api-Key": QWEATHER_KEY}
    resp = requests.get(url, headers=headers, timeout=10)
    data = resp.json()
    # 从返回 JSON 里抠出天气现象和温度
    text = data["condition"]["text"]
    temp = data["temperature"]["value"]
    return f"{text}，{temp}℃"


# 告诉模型有这个工具
tools = [{
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "获取指定城市的实时天气",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "城市名称：北京/上海/广州/深圳"}
            },
            "required": ["city"]
        }
    }
}]

client = OpenAI(api_key=DEEPSEEK_KEY, base_url="https://api.deepseek.com")
QUESTION = f"{CITY}今天天气怎么样？"

resp = client.chat.completions.create(
    model="deepseek-chat",
    messages=[{"role": "user", "content": QUESTION}],
    tools=tools,
    tool_choice="auto",
)
msg = resp.choices[0].message

if msg.tool_calls:
    for tc in msg.tool_calls:
        city = eval(tc.function.arguments)["city"]
        print(f"模型决定调用：{tc.function.name}，参数：{city}")
        result = get_weather(city)
        print(f"真实 API 返回：{result}")
else:
    print("模型没调用工具：", msg.content)
