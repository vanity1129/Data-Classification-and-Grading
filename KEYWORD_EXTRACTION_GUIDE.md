# 关键词提取方法使用指南

## 快速使用

### 使用高频词方法（推荐）

```bash
python3 classify.py \
    提取文本/工业互联网行业/ \
    --method key-extraction \
    --use-matching \
    --keyword-method freq \
    --outline parsed_outlines/outline_template_industry.txt \
    --outline-json parsed_outlines/outline_template_industry_structured.json
```

---

### 使用LDA主题模型方法

```bash
python3 classify.py \
    提取文本/工业互联网行业/ \
    --method key-extraction \
    --use-matching \
    --keyword-method lda \
    --lda-model models/industry_lda.model \
    --top-k-topics 3 \
    --outline parsed_outlines/outline_template_industry.txt \
    --outline-json parsed_outlines/outline_template_industry_structured.json
```

---

## 参数说明

### 核心参数

| 参数 | 说明 | 默认值 | 示例 |
|------|------|--------|------|
| `--keyword-method` | 关键词提取方法（freq或lda） | 配置文件中的值 | `freq` 或 `lda` |
| `--lda-model` | LDA模型路径 | `models/industry_lda.model` | 自定义路径 |
| `--top-k-topics` | 选择前K个主题 | 3 | 1-10 |

---

### 参数优先级

**命令行参数 > 配置文件 > 默认值**

```bash
# 示例：命令行覆盖配置文件
python3 classify.py ... --keyword-method freq

# 如果不指定--keyword-method，则使用config.yaml中的配置
python3 classify.py ...
```

---

## 配置文件方式

如果不使用命令行参数，可以修改 `config.yaml`：

```yaml
keyword_extraction:
  # 方法选择
  method: "freq"  # 或 "lda"
  
  # LDA模型路径（仅lda方法）
  lda_model_path: "models/industry_lda.model"
  
  # 主题数（仅lda方法）
  top_k_topics: 3
```

---

## 方法对比

| 方法 | 优点 | 缺点 | 适用场景 |
|------|------|------|---------|
| **freq（高频词）** | ✅ 简单快速<br>✅ 准确率更高（9.52%）<br>✅ 无需额外依赖 | ❌ 可能包含通用词 | **小模型推荐**<br>快速分类 |
| **lda（主题模型）** | ✅ 语义相关性强<br>✅ 主题聚类 | ❌ 准确率更低（6.25%）<br>❌ 需要gensim依赖<br>❌ 需要训练模型 | 大模型<br>语义分析研究 |

---

## 完整示例

### 示例1：高频词方法（推荐）

```bash
python3 classify.py \
    提取文本/工业互联网行业/ \
    --method key-extraction \
    --use-matching \
    --keyword-method freq \
    --outline parsed_outlines/outline_template_industry.txt \
    --outline-json parsed_outlines/outline_template_industry_structured.json \
    --output results_freq
```

**预期输出**：
```
关键词提取方法: freq
```

---

### 示例2：LDA方法

```bash
python3 classify.py \
    提取文本/工业互联网行业/ \
    --method key-extraction \
    --use-matching \
    --keyword-method lda \
    --lda-model models/industry_lda.model \
    --top-k-topics 5 \
    --outline parsed_outlines/outline_template_industry.txt \
    --outline-json parsed_outlines/outline_template_industry_structured.json \
    --output results_lda
```

**预期输出**：
```
关键词提取方法: lda
  LDA模型: models/industry_lda.model
  主题数: 5
```

---

### 示例3：混合使用配置文件和命令行

```bash
# config.yaml中method: "freq"
# 但通过命令行临时使用lda测试

python3 classify.py \
    提取文本/工业互联网行业/ \
    --method key-extraction \
    --use-matching \
    --keyword-method lda \
    --outline parsed_outlines/outline_template_industry.txt \
    --outline-json parsed_outlines/outline_template_industry_structured.json \
    --output results_lda_test
```

---

## 注意事项

1. **使用LDA方法前需先训练模型**
   ```bash
   python3 train_lda_model.py \
       --data-dir 提取文本/工业互联网行业/ \
       --output models/industry_lda.model \
       --optimize-k
   ```

2. **需要安装依赖**（仅LDA方法）
   ```bash
   pip install gensim jieba
   ```

3. **小模型推荐使用高频词方法**
   - MiniCPM5-1B测试结果：高频词准确率9.52%，LDA准确率6.25%
   - LDA方法对小模型无明显优势

4. **命令行参数优先级最高**
   - 会覆盖配置文件中的设置
   - 适合临时测试不同方法

---

## 常见问题

### Q1: 如何判断应该用哪种方法？

**A**: 根据模型大小选择：
- **小模型（≤1B）**：使用高频词方法（`--keyword-method freq`）
- **大模型（≥4B）**：两种方法都可用，建议测试对比

---

### Q2: 训练LDA模型需要多长时间？

**A**: 68个文档约需1-2分钟（包括优化主题数K）

---

### Q3: 如何查看当前使用的方法？

**A**: 运行classify.py时，会在输出中显示：
```
关键词提取方法: freq  # 或 lda
```

---

### Q4: 能否在不同文档上使用不同方法？

**A**: 不能，一次运行只能使用一种方法。如需对比，请分别运行：
```bash
# 测试高频词
python3 classify.py ... --keyword-method freq --output results_freq

# 测试LDA
python3 classify.py ... --keyword-method lda --output results_lda
```

---

## 更多信息

- **LDA完整文档**: `LDA_USAGE.md`
- **测试报告**: `LDA_TEST_REPORT.md`
- **训练脚本**: `train_lda_model.py`

---

**更新时间**: 2026年8月3日  
**版本**: v1.1