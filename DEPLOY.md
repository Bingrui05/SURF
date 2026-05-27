# GuestLecture 部署文档

## 系统架构

```
[PC本地]                              [A10云服务器 39.106.76.68]
麦克风 → sounddevice               Flask-Sock WebSocket (:8765/stream)
   ↓                                      ↓
FunASR Paraformer-zh (CPU)          Qwen2.5-7B-Instruct (GPU)
   ↓                                      ↓
cultural_terms.json 本地匹配          翻译 + 脏话过滤
   ↓                                      ↓
Flask (:5000) + asyncio WS (:5005) ← WebSocket → 浏览器字幕 + Key Terms
```

## 服务器部署 (Ubuntu 24.04, A10 23GB)

### 环境要求

- Conda 环境 `gl`，Python 3.10
- CUDA 12.2，PyTorch GPU
- 端口 8765 (阿里云安全组已开放)

### 依赖安装

```bash
conda activate gl
pip install flask flask-sock transformers torch modelscope
```

### 模型下载

首次运行 `server.py` 时自动从 ModelScope 下载 Qwen2.5-7B-Instruct (~14GB)，路径：
```
/root/.cache/modelscope/hub/models/qwen/Qwen2.5-7B-Instruct
```

### 启动

```bash
cd ~/GuestLecture
conda activate gl
python server.py
```

### 文件清单 (服务器端)

| 文件 | 用途 |
|---|---|
| `server.py` | 翻译服务主程序 |
| `cultural_terms.json` | 文化词库 + 敏感词过滤 |

---

## 客户端部署 (Windows, CPU)

### 环境要求

- Python 3.10+
- 麦克风设备

### 依赖安装

```bash
pip install numpy sounddevice flask websocket-client websockets funasr
# 若下载慢，使用清华镜像:
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple numpy sounddevice flask websocket-client websockets funasr
```

### 模型下载

首次运行 `client_v2.py` 时自动从 ModelScope 下载：
- Paraformer-zh ASR (~1GB)
- FSMN-VAD (~50MB)
- CT-Transformer 标点 (~200MB)

路径：`C:\Users\<用户名>\.cache\modelscope\hub\`

### 启动

```bash
cd C:\Users\<你的用户名>\Desktop\GuestLecture
python client_v2.py
```

### 文件清单 (客户端)

| 文件 | 用途 |
|---|---|
| `client_v2.py` | 客户端主程序 (音频采集 + 本地ASR + WebSocket) |
| `index.html` | 浏览器前端页面 |
| `cultural_terms.json` | 文化词库 (与服务器同步) |

---

## 端口一览

| 端口 | 协议 | 位置 | 用途 |
|---|---|---|---|
| 5000 | HTTP | 本地 | Flask 提供 index.html |
| 5005 | WebSocket | 本地 | 浏览器实时数据推送 |
| 8765 | WebSocket | 服务器 | 客户端→服务器翻译请求 |
