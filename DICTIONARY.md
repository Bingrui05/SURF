# cultural_terms.json 词库说明

## 文件位置

`cultural_terms.json` — 客户端和服务器各一份，内容需保持同步。

## 文件结构

```json
{
    "中文词条": {
        "translation": "英文翻译",
        "explanation": "详细解释 (英文)"
    }
}
```

## 字段说明

| 字段 | 必填 | 说明 |
|---|---|---|
| `translation` | ✅ | 英文翻译，显示在 Key Terms 卡片右侧 |
| `explanation` | ✅ | 详细解释，显示在 Key Terms 卡片下方 |

## 关键词匹配规则

系统在识别到的中文文本中**搜索匹配**词库中的词条。例如识别到"现在行业内卷很严重" → 匹配到"内卷"。

匹配是**包含关系**：只要中文文本中出现词库中的词，就会触发。

- 匹配成功 → 左侧 Key Terms 面板显示翻译和解释
- 不区分句子位置，一句话可匹配多个词条

## 特殊标签 (敏感词/脏话过滤)

在 `translation` 字段中使用以下标签控制过滤行为：

| 标签 | 效果 | 适用场景 |
|---|---|---|
| `[OMIT]` | 完全过滤，不在前端显示 | 脏话 (卧槽、他妈的) |
| `[RACIAL SLUR — OMIT]` | 完全过滤，不在前端显示 | 种族歧视词 |
| `[DEROGATORY — OMIT]` | 完全过滤，不在前端显示 | 贬损/歧视词 |
| `[POTENTIALLY OFFENSIVE]` | 正常显示，但标注为可能冒犯 | 语境相关词 |

### 过滤机制 (三层)

1. **词库层**：`translation` 含 `OMIT` 的词汇 → 客户端匹配时自动跳过，不在 Key Terms 显示
2. **替换层** (服务器)：含 `OMIT` / `RACIAL SLUR` / `DEROGATORY` 标签的词 → 原文替换为"（不当用语，已过滤）"
3. **Prompt 层** (服务器)：LLM 提示词强制要求不输出脏话/歧视语

## 如何添加新词条

1. 编辑 `cultural_terms.json`
2. 在最后一个词条后加逗号，添加新词条（保持 JSON 格式合法）
3. 保存文件
4. 客户端和服务器各放一份同步版本
5. 重启程序生效

### 示例：添加文化词

```json
"躺平": {
    "translation": "opting out",
    "explanation": "a lifestyle choice to reject hustle culture and do the bare minimum"
}
```

### 示例：添加需过滤的脏话

```json
"草": {
    "translation": "[OMIT]",
    "explanation": "常见中文脏话，语气词"
}
```

## 注意事项

- JSON 格式必须合法 (可用 [JSONLint](https://jsonlint.com/) 验证)
- 最后一个词条后面**不要加逗号**
- 词条越短越容易误匹配 (如"草"会匹配"草地")
- 建议词条长度 ≥ 2 个汉字
- 修改后客户端和服务器需同步
