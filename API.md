# GuestLecture 接口文档

## 概述

系统通过两个 WebSocket 通道实现实时通信：

```
浏览器 ← WS(:5005) → 客户端 ← WS(:8765) → 服务器
```

---

## 通道一：浏览器 ↔ 客户端 (localhost:5005)

### 连接

```javascript
const socket = new WebSocket("ws://localhost:5005");
```

### 客户端 → 浏览器

所有消息均为 JSON，由 `client_v2.py` 的 `broadcast()` 函数发送。

#### 1. 实时中文 (逐词更新，字幕不记录)

说话过程中持续推送当前识别到的中文片段。

```json
{
    "chinese": "现在行业内卷很严重",
    "partial": true,
    "keywords": [
        {
            "term": "内卷",
            "translation": "involution",
            "explanation": "intense internal competition where everyone works harder but nobody benefits"
        }
    ]
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `chinese` | string | 当前识别到的中文 (可能不完整) |
| `partial` | boolean | `true` 表示这是实时片段，不创建字幕卡片 |
| `keywords` | array | 匹配到的文化关键词列表 |

#### 2. 中文完整句 (等待翻译)

ASR 识别到一个完整句子后，标记为待翻译。

```json
{
    "chinese": "现在行业内卷很严重同质化。",
    "keywords": [
        {
            "term": "内卷",
            "translation": "involution",
            "explanation": "intense internal competition..."
        }
    ]
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `chinese` | string | 完整的中文句子 |
| `keywords` | array | 关键词列表 (无关键词时为空数组 `[]`) |

#### 3. 占位卡片 (已发送翻译请求)

```json
po'p{
    "chinese": "现在行业内卷很严重同质化。",
    "translation": "..."
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `chinese` | string | 原文，用于后续匹配更新 |
| `translation` | string | `"..."` 表示翻译进行中 |

#### 4. 翻译流式输出 (逐 token)

服务器每生成一个英文 token，推送增量更新。

```json
{
    "chinese": "现在行业内卷很严重同质化。",
    "translation": "Involution in the industry is severe",
    "keywords": []
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `chinese` | string | 原文 (用于匹配对应字幕卡片) |
| `translation` | string | 当前累积的英文翻译 (逐 token 增长) |
| `keywords` | array | 关键词列表 |

#### 5. 翻译完成

```json
{
    "chinese": "现在行业内卷很严重同质化。",
    "translation": "Involution in the industry is severe and highly homogenized.",
    "keywords": []
}
```

与流式输出格式相同，区别是 `translation` 为最终完整英文。

---

## 通道二：客户端 ↔ 服务器 (39.106.76.68:8765)

### 连接

```python
ws = websocket.WebSocketApp("ws://39.106.76.68:8765/stream")
```

### 客户端 → 服务器

#### 翻译请求

```json
{
    "type": "translate",
    "id": "42",
    "chinese": "现在行业内卷很严重同质化。"
}
```

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `type` | string | ✅ | 固定值 `"translate"` |
| `id` | string | ✅ | 递增请求 ID，用于追踪 |
| `chinese` | string | ✅ | 待翻译的中文文本 |

### 服务器 → 客户端

#### 1. 翻译开始

```json
{
    "type": "eng_start",
    "id": "42",
    "chinese": "现在行业内卷很严重同质化。",
    "keywords": [
        {
            "term": "内卷",
            "translation": "involution",
            "explanation": "intense internal competition..."
        }
    ]
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `type` | string | `"eng_start"` |
| `id` | string | 对应请求 ID |
| `chinese` | string | 原文 |
| `keywords` | array | 服务器侧匹配的关键词 (备用) |

#### 2. 翻译流式 Token

```json
{
    "type": "eng_tok",
    "id": "42",
    "chinese": "现在行业内卷很严重同质化。",
    "token": "Inv"
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `type` | string | `"eng_tok"` |
| `id` | string | 对应请求 ID |
| `chinese` | string | 原文 |
| `token` | string | 单个生成的 token |

#### 3. 翻译完成

```json
{
    "type": "eng_end",
    "id": "42",
    "chinese": "现在行业内卷很严重同质化。",
    "english": "Involution in the industry is severe and highly homogenized."
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `type` | string | `"eng_end"` |
| `id` | string | 对应请求 ID |
| `chinese` | string | 原文 |
| `english` | string | 最终完整英文翻译 |

---

## 数据流时序图

```
说话       客户端                 服务器                浏览器
 │          │                      │                    │
 ├─────────→│ 音频采集              │                    │
 │          ├─→ ASR 识别            │                    │
 │          ├─→ 关键词本地匹配       │                    │
 │          │──────────────────────────────────────────→│ {chinese, partial, keywords}
 │          │                      │                    │  (绿色实时条)
 │          │                      │                    │
 │          ├─→ 完整句检测          │                    │
 │          │──────────────────────────────────────────→│ {chinese, keywords}
 │          │                      │                    │  (关键词入侧栏)
 │          │                      │                    │
 │          ├─→ send_translate()    │                    │
 │          │──{type:translate}───→│                    │
 │          │                      ├─→ Qwen 生成        │
 │          │←─{eng_start}─────────│                    │
 │          │──────────────────────────────────────────→│ {chinese, translation:"..."}
 │          │                      │                    │  (创建 Translating 卡片)
 │          │                      │                    │
 │          │←─{eng_tok}───────────│ (逐token)           │
 │          │──────────────────────────────────────────→│ {chinese, translation}
 │          │                      │                    │  (更新字幕卡片)
 │          │                      │                    │
 │          │←─{eng_end}───────────│                    │
 │          │──────────────────────────────────────────→│ {chinese, translation}
 │          │                      │                    │  (最终字幕)
```

---

## 错误处理

- 服务器 WebSocket 断开 → 客户端自动 5 秒后重连
- 翻译队列满 → 新请求加入等待队列 (最多 20 条)
- 浏览器断开 → 自动移除，不影响其他客户端
- 端口绑定失败 → 自动重试 6 次 (递增间隔)
