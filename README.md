# GuestLecture1.0交付物说明

## 项目文件结构

```
GuestLecture/
├── README.md                          ← 本文件
│
├── 📖 文档
│   ├── USAGE.md                       使用说明：怎么在您电脑上跑起来、怎么测试
│   ├── DICTIONARY.md                  词库说明：词条格式、怎么增删改
│   ├── DEPLOY.md                      部署文档：服务器环境配置
│   └── API.md                         接口文档：前后端通信协议
│
├── 💻 代码
│   ├── client_v2.py                   客户端：在您电脑上运行，录音→识别→翻译
│   ├── server.py                      服务端：在 GPU 服务器上运行，做翻译推理
│   └── index.html                     网页界面：浏览器打开，看字幕和关键词
│
├── 📝 词库
│   ├── cultural_terms.json            当前词库（不够准确，待您补充）
│   └── cultural_terms_template.json   空白模板：您直接在这里填写正确的词条
```

## 怎么开始

1. 先看 `USAGE.md`，了解怎么在您电脑上安装和启动
2. 测试需要服务器在线，测之前跟我说一声，我开机
3. 词库部分请看 `DICTIONARY.md` 和 `cultural_terms_template.json`

## 词库说明

目前词库是我们自己整理的 41 个词条，准确度有限。**这部分需要您来提供正确的文化词/敏感词**。

您可以直接编辑 `cultural_terms_template.json`，里面有格式示例，填好后替换 `cultural_terms.json` 即可生效。

## 时间安排

- **5.22 ~ 6.12**：我们readingweek+期末考试，您可以测试、记录问题
- **6.12 之后**：根据您的反馈集中优化
