# 免费 API 速查清单

> 用途：给客服 Agent 接工具调用。实测地点为国内网络环境，实测时间 2026-12-17。
> 标注「实测通过」的接口均为本次真实调用，返回值为当时真实数据；免费额度会变，接入前以官网控制台为准。

## 一、结论：今天就能接的九个接口

下表九个全部不需要注册、不需要 key，本次实测国内直连通过。

| 用途 | 服务 | 请求地址 | 实测返回（2026-12-17） |
|---|---|---|---|
| 天气（城市名） | wttr.in | `https://wttr.in/北京?format=j1&lang=zh` | 北京 -2°C，多云，湿度 40% |
| 天气（坐标） | Open-Meteo | `https://api.open-meteo.com/v1/forecast?latitude=39.9042&longitude=116.4074&current=temperature_2m,wind_speed_10m&timezone=Asia/Shanghai` | 北京 -1.4°C，风速 14.8km/h |
| 城市名转坐标 | Open-Meteo | `https://geocoding-api.open-meteo.com/v1/search?name=北京&count=1&language=zh&format=json` | 北京 lat=39.9075 lon=116.39723 |
| 汇率 | Frankfurter | `https://api.frankfurter.dev/v1/latest?base=USD&symbols=CNY` | USD→CNY 6.7118，日期 2026-12-16 |
| 汇率 | er-api | `https://open.er-api.com/v6/latest/USD` | USD→CNY 6.711881，更新 12-17 |
| 翻译 | MyMemory | `https://api.mymemory.translated.net/get?q=hello&langpair=en\|zh-CN` | hello → 你好 |
| IP 归属 | ipwho.is | `https://ipwho.is/8.8.8.8` | 美国 圣何塞 |
| 当前时间 | timeapi.io | `https://timeapi.io/api/Time/current/zone?timeZone=Asia/Shanghai` | 2026-12-17T18:05 Thursday |
| 中国节假日 | Nager.Date | `https://date.nager.at/api/v3/PublicHolidays/2026/CN` | 2026 年 6 个节假日 |

## 二、零门槛接口详情

### 天气：wttr.in（最省事）

直接用城市名，中文、英文、经纬度都支持，零注册。

```
单行文本：https://wttr.in/北京?format=3&lang=zh
结构化数据：https://wttr.in/北京?format=j1&lang=zh
```

- 返回 `current_condition[0]` 里有 `temp_C`（温度）、`weatherDesc[0].value`（天气）、`humidity`（湿度）
- 坑：`format=j1` 返回的确实是 JSON，但响应头写的是 `text/plain`，按 JSON 解析即可，别被头骗了
- 限制：公共社区服务，建议不超过 60 次/分钟，偶有不稳定；正式场景用下面的 Open-Meteo 或和风

### 天气与坐标：Open-Meteo（最稳）

非商业用途每天 1 万次免费，无需 key，数据是 30 多家气象机构汇总。

```
查天气：https://api.open-meteo.com/v1/forecast?latitude=39.9042&longitude=116.4074&current=temperature_2m,wind_speed_10m&timezone=Asia/Shanghai
查坐标：https://geocoding-api.open-meteo.com/v1/search?name=北京&count=1&language=zh&format=json
```

- 只认经纬度，不认城市名——所以要先调「查坐标」拿到 lat/lon，再调「查天气」
- 地理编码只到地级市，区县粒度粗；国内区县场景用和风的 GeoAPI 补
- 返回 `current.temperature_2m`、`current.wind_speed_10m`
- 商用需订阅（约 29 美元/月起），数据需署名 CC BY 4.0

### 汇率：Frankfurter（央行参考价）

```
https://api.frankfurter.dev/v1/latest?base=USD&symbols=CNY
```

- 欧洲央行参考汇率，每工作日更新，可查历史（加 `?date=2026-01-01`）
- 另一个 `open.er-api.com/v6/latest/USD` 也能用，但要求页面署名「Rates By Exchange Rate API」，且超量会封 20 分钟
- 注意：免费汇率都是参考价、大多每天只更新一次，不能当实时交易价用

### 翻译：MyMemory

```
https://api.mymemory.translated.net/get?q=hello&langpair=en|zh-CN
```

- 匿名每天 5000 字符；请求里加 `&de=你的邮箱` 提到每天 5 万字符
- 单次原文不超过 500 字节
- 国内直连可用，本次实测 hello → 你好

### IP 归属：ipwho.is

```
https://ipwho.is/8.8.8.8
```

- 免 key，HTTPS，每月约 1 万次
- 返回国家、城市、时区、经纬度、ASN
- 备选 `ip-api.com/json/8.8.8.8?lang=zh-CN`，但只有 HTTP、免费版禁止商用、国内 IP 精度差

### 时间与节假日

```
当前时间：https://timeapi.io/api/Time/current/zone?timeZone=Asia/Shanghai
中国节假日：https://date.nager.at/api/v3/PublicHolidays/2026/CN
```

- 两个都免 key；节假日接口覆盖 100 多个国家，延迟低
- 避坑：老教程常见的 `worldtimeapi.org` 已于 2026 年关停，不要再接

## 三、需注册但更稳的国内接口

| 用途 | 服务 | 免费额度 | 特点与坑 |
|---|---|---|---|
| 天气 | 和风天气 | 1000 次/天 | 国内覆盖最全，3000+ 市县区、中文搜索、灾害预警。注册建项目后选 API KEY 认证最省事（另有 JWT 方式更复杂）。免费版限 1 个项目 1 个 key，禁止商用 |
| 天气 | 高德天气 | 5000 次/月 | 国内最快最稳，但要用城市 adcode，没有逐小时预报，预报每天更新 3 次 |
| 翻译 | 百度翻译 | 5 万字符/月（免认证） | 国内最稳，28 语种；个人认证后 100 万字符/月 |
| 快递 | 快递100 | 约 100 单测试量 | 需注册；快递鸟新用户赠 1000 次，有沙箱。快递查询是本次调研里最难完全免费的一类 |
| 新闻 | 天行数据 | 100 次/天 | 免费会员即可；注意条款限定「内部数据分析」，不得终端展示。聚合数据头条 50 次/天 |

## 四、已失效与收费陷阱

- **WorldTimeAPI 已关停**：2026 年 4 月起返回 410/502，老教程还在用，别接。
- **LibreTranslate 官方托管站已收费**：匿名调用返回 400。免费方式只有自己部署（开源 AGPLv3）。
- **ip-api 免费版**：只有 HTTP、不支持 HTTPS，且明确禁止商用。
- **免费汇率是参考价**：不是可成交价格，且多数每天只更新一次。

## 五、接入客服项目的做法

这些接口要变成客服的工具，走的路径和之前那个假天气工具一样，只是把函数内部的假数据换成一次真实 HTTP 请求：

```
访客提问 → 模型判断要不要用工具 → 后端函数请求上面的 API → 结果回灌给模型 → 模型组织成人话回答
```

两条纪律：

1. **有 key 的放服务端环境变量**，不写进网页、不进代码、不进仓库。前端永远拿不到 key。
2. **给工具写好说明**：模型靠说明判断什么时候调。比如天气工具的说明写「用户问天气、温度、冷热时调用，参数是城市名」，比只写函数名准确得多。

建议的起步组合（全部零门槛，今天就能接）：

- 客服工具一：天气 → wttr.in（城市名直接查，链路最短）
- 客服工具二：汇率 → Frankfurter
- 客服工具三：节假日 → Nager.Date
