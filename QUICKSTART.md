# 快速开始指南

## 🎯 核心功能

### 1. 智能匹配优化（强烈推荐）

基于大纲"对应数据"字段的智能筛选，显著降低成本并提升准确率。

**核心优势**：
- 💰 **Token节省63%**
- 🎯 **准确率提升**
- ⚡ **效率提高1000倍**
- 📊 **可解释性强**

**使用方法**：
```bash
python3 classify.py extracted_texts/ --use-matching
```

---

### 2. 动态层级适配

系统自动识别不同行业大纲的分类层级，无需手动配置。

**支持范围**：3级至6级分类

**自动适配**：
- 自动检测大纲层级数量
- 动态生成对应层级的提示词模板
- 输出结果自动适配实际层级

**不同行业示例**：
- 教育大纲：2-3级分类
- 金融大纲：4级分类
- 电信大纲：5级分类

**使用方法**：
```bash
# 使用不同行业大纲
python3 classify.py extracted_texts/ \
  --outline-json parsed_outlines/outline_template_finance_structured.json

python3 classify.py extracted_texts/ \
  --outline-json parsed_outlines/outline_template_jiaoyu_structured.json
```

---

### 3. 三种文本处理方式

- **截断处理**（truncate）：快速、简单，适合短文档
- **关键信息提取**（key-extraction）：智能、准确，适合长文档
- **分段处理**（segmented）：最准确，适合多主题文档

---

### 4. 模型切换功能

支持通过配置文件或命令行参数灵活切换模型。

**配置优先级**：命令行参数 > 配置文件 > 默认值

**方式1：修改配置文件**
```yaml
# config.yaml
api_url: "http://10.5.225.21:18089/v1/chat/completions"
api_key: "your-api-key"
model: "secllm-v3.5-lite"  # 修改此处切换模型
max_tokens: 4096
```

**方式2：命令行参数（推荐）**
```bash
# 切换到不同模型
python3 classify.py input.txt --model gpt-4 --max-tokens 8192

# 同时切换API服务
python3 classify.py input.txt \
  --api-url "https://api.openai.com/v1/chat/completions" \
  --api-key "your-key" \
  --model "gpt-4"
```

**验证模型切换功能**：
```bash
python3 test_model_switch.py
```

---

## 📝 准备工作

### 解析大纲

系统支持处理单个或批量大纲文件。

**批量处理大纲（推荐）**：
```bash
# 处理整个大纲文件夹
python3 parse_outline.py \
  --input outline_document/ \
  --output-dir parsed_outlines/
```

**处理单个大纲**：
```bash
# 处理单个xlsx文件
python3 parse_outline.py \
  --input outline_document/outline_template_finance.xlsx \
  --output-dir parsed_outlines/
```

**生成文件**：
- `{文件名}.txt` - 文本格式大纲
- `{文件名}_structured.json` - 结构化JSON数据（用于智能匹配）

**大纲文件结构**：
```
outline_document/          # 输入目录
├── outline_template_finance.xlsx
├── outline_template_medical.xlsx
└── ...

parsed_outlines/          # 输出目录
├── outline_template_finance.txt
├── outline_template_finance_structured.json
├── outline_template_medical.txt
├── outline_template_medical_structured.json
└── ...
```

---

## 🚀 快速使用

### 最优方案（推荐）

```bash
# 智能匹配 + 关键信息提取
python3 classify.py extracted_texts/ \
  --use-matching \
  --method key-extraction
```

**效果**：Token节省63%，准确率最高

---

### 方式1：处理短文档

```bash
python3 classify.py "extracted_texts/短文档.txt" \
  --use-matching \
  --method truncate
```

### 方式2：处理长文档（推荐）

```bash
python3 classify.py "extracted_texts/长文档.txt" \
  --use-matching \
  --method key-extraction
```

### 方式3：需要高准确率

```bash
python3 classify.py "extracted_texts/重要文档.txt" \
  --use-matching \
  --method segmented \
  --output-format detailed
```

---

## 📊 性能对比

### 智能匹配优化效果

| 指标 | 优化前 | 优化后 | 提升 |
|------|--------|--------|------|
| Token消耗 | 34,120 | 12,590 | **节省63.1%** |
| 大纲大小 | 25,277字符 | 2,600字符 | **减少90%** |
| 推理范围 | 300个分类 | 20个分类 | **缩小93%** |

### 文本处理方式对比

| 方式 | 速度 | 准确度 | 成本 | 适用场景 |
|------|------|--------|------|---------|
| 截断处理 | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ | 低 | 短文档 |
| 关键信息提取 | ⭐⭐⭐⭐ | ⭐⭐⭐⭐ | 低 | 长文档 |
| 分段处理 | ⭐⭐ | ⭐⭐⭐⭐⭐ | 高 | 多主题文档 |

---

## 💡 最佳实践

### 1. 推荐配置

```bash
# 日常使用（最优方案）
python3 classify.py extracted_texts/ \
  --use-matching \
  --method key-extraction

# 快速处理
python3 classify.py extracted_texts/ \
  --use-matching \
  --method truncate

# 重要文档
python3 classify.py extracted_texts/ \
  --use-matching \
  --method segmented \
  --output-format detailed

# 高性能模型
python3 classify.py extracted_texts/ \
  --use-matching \
  --method key-extraction \
  --model gpt-4 \
  --max-tokens 8192
```

### 2. 模型选择建议

| 模型 | 适用场景 | 成本 | 准确度 |
|------|---------|------|--------|
| secllm-v3.5-lite | 日常使用 | 低 | ⭐⭐⭐ |
| secllm-v3.5 | 重要文档 | 中 | ⭐⭐⭐⭐ |
| gpt-4 | 高准确率需求 | 高 | ⭐⭐⭐⭐⭐ |

**推荐**：
- 日常使用 `secllm-v3.5-lite`（成本低）
- 重要文档使用 `gpt-4` 或 `secllm-v3.5`（准确率高）

### 2. 批量处理

```bash
# 处理整个目录
python3 classify.py extracted_texts/ \
  --use-matching \
  --method key-extraction
```

### 3. 性能对比

```bash
# 查看优化效果
python3 compare_optimization.py
```

---

## 📝 测试结果

### 示例1：信息披露报告（62页PDF）

**使用智能匹配**：
```
原文长度: 61,529字符
处理后长度: 8,121字符
匹配到20个相关分类
最高匹配分数: 43分
Token消耗: 5,430（节省66.5%）
分类结果: 业务 > 合约协议 > 保险业务信息 > 保单基本信息
```

### 示例2：担保流程报告（14页DOCX）

**使用智能匹配**：
```
原文长度: 7,732字符
处理后长度: 7,987字符
匹配到20个相关分类
最高匹配分数: 21分
Token消耗: 7,160（节省60.0%）
分类结果: 业务 > 合约协议 > 贷款业务信息 > 担保信息
```

---

## ⚠️ 注意事项

### 1. 首次使用

```bash
# 需要先运行大纲解析
python3 parse_outline.py
```

### 2. 智能匹配

- 推荐始终启用 `--use-matching`
- 匹配失败会自动回退到全量大纲
- 匹配分数提供可解释性

### 3. 成本控制

- 智能匹配可节省63%成本
- 分段处理成本较高，谨慎使用
- 建议先用智能匹配测试

---

## 🔧 故障排查

### 问题1：智能匹配初始化失败

**解决方案**：
```bash
python3 parse_outline.py
```

### 问题2：分类不准确

**解决方案**：
- 启用智能匹配：`--use-matching`
- 尝试关键信息提取：`--method key-extraction`
- 检查文档内容是否充分

### 问题3：处理超时

**解决方案**：
- 使用智能匹配（更快）
- 避免使用分段处理（较慢）

---

## 📖 查看结果

```bash
# 查看分类结果
cat results/文档名_分类结果.json

# 使用jq格式化
cat results/文档名_分类结果.json | jq .

# 查看匹配分数
cat results/文档名_分类结果.json | jq '.matched_classes'
```

---

## 📚 相关文档

- [README.md](README.md) - 完整使用手册
- [EXAMPLES.md](EXAMPLES.md) - 使用示例
- [OPTIMIZATION_GUIDE.md](OPTIMIZATION_GUIDE.md) - 优化详解

---

## 🎯 下一步

1. ✅ 启用智能匹配（`--use-matching`）
2. ✅ 用您的实际文档测试
3. ✅ 查看分类结果和匹配分数
4. ✅ 批量处理文档库

---

## 💬 技术支持

如有问题，请查看 [README.md](README.md) 获取详细文档。
