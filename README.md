# 金融行业文档分类分级系统

一个基于大语言模型的文档自动分类分级系统，支持PDF、DOCX、DOC等多种文档格式。

## 当前推荐完整流程

```bash
python3 run_all.py \
  --outline "行业大纲.xlsx" \
  --input "待分类文件目录"
```

该命令自动完成大纲解析与稳定分类ID生成、多格式文本抽取、自适应分类证据压缩、
混合候选召回、单模型分类以及分类路径/分级字段回填。默认按时间创建全新的中间目录
和结果目录，避免历史文件混入。

准确率评估是内部验证阶段，继续独立使用 `evaluate_classification.py`，不会在面向用户的
`run_all.py` 中自动执行。

## 🎯 核心特性

### 1. 混合召回与二阶段重排（推荐）

第一阶段使用 BM25、中文2/3-gram、完整术语和分类路径进行高召回；
第二阶段根据文件名、标题、章节、表格、正文、同义词、区分术语和排除条件重排。
权重和行业规则位于 `retrieval_terms.yaml`，不配置特定规则时仍会从大纲自动构建标签画像。

**核心优势**：
- 💰 **Token节省63%**：大纲从25K压缩到2.6K字符
- 🎯 **准确率提升**：智能筛选20个最相关分类
- ⚡ **效率提高**：倒排索引实现O(1)查找
- 📊 **可解释性强**：匹配分数直观显示相关度

**使用方式**：
```bash
python3 classify.py extracted_texts/ --use-matching
```

**效果对比**：

| 指标 | 优化前 | 优化后 | 提升 |
|------|--------|--------|------|
| Token消耗 | 34,120 | 12,590 | **节省63.1%** |
| 大纲大小 | 25,277字符 | 2,600字符 | **减少90%** |
| 推理范围 | 300个分类 | 20个分类 | **缩小93%** |

详细说明请参考：[OPTIMIZATION_GUIDE.md](OPTIMIZATION_GUIDE.md)

---

### 2. 四种文本处理方式

#### 推荐：自适应处理（adaptive）
- 短文档使用清洗后的全文
- 中等文档生成分类导向画像
- 超长文档从全文各区域提取带来源的分类证据
- 不调用第二个模型

系统支持三种文本处理方式，通过参数控制，方便实验对比：

#### 方式1：截断处理（truncate）
- **适用场景**：短文档或前部内容重要的文档
- **优点**：速度快、实现简单
- **缺点**：可能丢失后面重要信息
- **参数**：`--max-chars`（默认15000）

#### 方式2：关键信息提取（key-extraction）
- **适用场景**：长文档、结构化文档
- **优点**：保留关键信息、分类准确
- **缺点**：需要信息提取算法
- **参数**：`--max-chars`（默认15000）
- **提取内容**：标题、摘要、章节、关键词、金融术语、关键数据、表格、原文片段

#### 方式3：分段处理（segmented）
- **适用场景**：多主题文档、需要高准确率
- **优点**：最准确、分类全面
- **缺点**：速度慢、成本高
- **参数**：
  - `--segment-size`：段落大小（默认5000）
  - `--overlap`：段落重叠（默认500）
  - `--max-segments`：最大段落数（默认10）
  - `--merge-strategy`：合并策略（simple/weighted）
- **注意**：超过10段会自动切换为关键信息提取

---

## 系统要求

- Python 3.8+
- 依赖包：`openpyxl`, `pypdf`, `python-docx`, `requests`

## 安装依赖

```bash
pip install openpyxl pypdf python-docx requests
```

## 使用方法

### 方式1：一键运行（推荐）

```bash
python3 run_all.py \
  --outline "行业大纲.xlsx" \
  --input "待分类文件目录" \
  --workers 4
```

### 方式2：分步运行

#### 步骤1：解析大纲

```bash
# 方式1：处理单个大纲文件
python3 parse_outline.py --input outline.xlsx --output-dir parsed/

# 方式2：批量处理大纲文件夹（推荐）
python3 parse_outline.py --input outline_document/ --output-dir parsed_outlines/
```

生成两个文件：
- `{文件名}.txt`：文本格式大纲
- `{文件名}_structured.json`：结构化JSON数据（用于智能匹配）

**批量处理示例**：
```
输入：outline_document/
  ├── outline_template_finance.xlsx
  ├── outline_template_medical.xlsx
  └── outline_template_dianxin.xlsx

输出：parsed_outlines/
  ├── outline_template_finance.txt
  ├── outline_template_finance_structured.json
  ├── outline_template_medical.txt
  ├── outline_template_medical_structured.json
  ├── outline_template_dianxin.txt
  └── outline_template_dianxin_structured.json
```

#### 步骤2：提取文档文本

```bash
# 处理目录（默认保持嵌套结构）
python3 extract_text.py "测试用例/" --output "提取文本/"

# 扁平化输出（所有文件到同一目录）
python3 extract_text.py "测试用例/" --output "extracted_texts/" --flat

# 处理单个文件
python3 extract_text.py "文档.pdf" --output "output/"
```

**嵌套模式（默认）**：
- 保持原目录结构
- 输出：`提取文本/工业互联网行业/经营管理/.../文件.txt`

**扁平模式（--flat）**：
- 所有文件保存到同一目录
- 输出：`extracted_texts/文件.txt`

**输出格式**：
- 只保留纯文本，无元数据头部
- 文件编码：UTF-8

#### 步骤3：文档分类

```bash
# 推荐：使用智能匹配
python3 classify.py extracted_texts/ --use-matching

# 方式1：截断处理
python3 classify.py extracted_texts/ --method truncate

# 方式2：关键信息提取
python3 classify.py extracted_texts/ --method key-extraction

# 方式3：分段处理
python3 classify.py extracted_texts/ --method segmented --output-format detailed
```

---

## 参数详解

### 基本参数

```bash
python3 classify.py [INPUT] [OPTIONS]

位置参数：
  input                输入文件或目录路径（默认：extracted_texts）

可选参数：
  --outline            大纲文件路径（默认：outline.txt）
  --output             输出目录路径（默认：results）
  --method             文本处理方式（默认：truncate）
                       可选：truncate, key-extraction, segmented
  --output-format      输出格式（默认：simple）
                       可选：simple, detailed
```

### 智能匹配参数（推荐）

```bash
  --use-matching              启用基于对应数据的智能匹配
  --max-matched-classes N     最大匹配分类数（默认：20）
  --outline-json FILE         结构化大纲JSON文件（默认：outline_structured.json）
  --retrieval-config FILE     检索权重、同义词与区分规则（默认：retrieval_terms.yaml）
```

可使用不调用模型的离线工具评估候选排序：

```bash
python3 evaluate_retrieval.py \
  --input "提取文本目录" \
  --outline-json "结构化大纲.json" \
  --output "retrieval_eval.json"
```

### 关键词提取参数

```bash
  --keyword-method METHOD     关键词提取方法（freq 或 lda）
                              freq: 高频词统计（默认，推荐）
                              lda: LDA主题模型（需先训练模型）
  --lda-model PATH            LDA模型路径（仅lda方法，默认：models/industry_lda.model）
  --top-k-topics N            选择前K个主题（仅lda方法，默认：3）
```

**使用示例**：
```bash
# 使用高频词方法（推荐）
python3 classify.py extracted_texts/ \
  --method key-extraction \
  --use-matching \
  --keyword-method freq

# 使用LDA主题模型方法
python3 classify.py extracted_texts/ \
  --method key-extraction \
  --use-matching \
  --keyword-method lda \
  --lda-model models/industry_lda.model \
  --top-k-topics 3
```

**方法对比**：
- **freq（高频词）**：准确率更高（9.52%），无需额外依赖，适合小模型
- **lda（主题模型）**：语义相关性强，但准确率较低（6.25%），需gensim依赖

**注意**：使用LDA方法前需先训练模型：
```bash
python3 train_lda_model.py \
  --data-dir 提取文本/工业互联网行业/ \
  --output models/industry_lda.model \
  --optimize-k
```

### 截断和关键信息提取参数

```bash
  --max-chars N        最大字符数（默认：15000）
```

### 分段处理参数

```bash
  --segment-size N     段落大小（默认：5000）
  --overlap N          段落重叠字符数（默认：500）
  --max-segments N     最大段落数（默认：10）
  --merge-strategy     合并策略（默认：weighted）
```

### 模型配置参数

```bash
  --config FILE        配置文件路径（默认：config.yaml）
  --api-url URL        API地址（覆盖配置文件）
  --api-key KEY        API密钥（覆盖配置文件）
  --model NAME         模型名称（覆盖配置文件）
  --max-tokens N       最大Token数（覆盖配置文件）
```

**配置优先级**：命令行参数 > 配置文件 > 默认值

**可用模型列表**：
- **Secllm-v3.5-lite** - 金融领域专业分类
- **Qwen3.5-4B** - 通用文本处理

**多模型配置方法**：

**方式1：配置文件切换（推荐）**
```bash
# 编辑 config.yaml，通过注释切换模型
vim config.yaml

# 示例配置：
# ===== 当前使用的模型 =====
api_url: "http://127.0.0.1:8000/v1/chat/completions"
api_key: ""
model: "Qwen3.5-4B"
max_tokens: 512

# ===== 备用模型配置（注释状态）=====
# api_url: "http://127.0.0.1:8000/v1/chat/completions"
# api_key: "YOUR_API_KEY"
# model: "secllm-v3.5-lite"
# max_tokens: 4096

# 运行分类（使用配置文件中的默认模型）
python3 classify.py input.txt
```

**方式2：命令行参数切换（快速）**
```bash
# 使用 Qwen 模型（默认）
python3 classify.py input.txt --model Qwen3.5-4B --max-tokens 512

# 切换到 Secllm 模型
python3 classify.py input.txt \
  --model secllm-v3.5-lite \
  --api-url http://127.0.0.1:8000/v1/chat/completions \
  --api-key "YOUR_API_KEY" \
  --max-tokens 4096

# 完全自定义
python3 classify.py input.txt \
  --api-url "https://api.openai.com/v1/chat/completions" \
  --api-key "your-key" \
  --model "gpt-4" \
  --max-tokens 8192
```

**方式3：不同配置文件**
```bash
# 创建专用配置文件
cp config.yaml.example config-qwen.yaml
vim config-qwen.yaml  # 配置 Qwen 模型

# 使用特定配置文件
python3 classify.py input.txt --config config-qwen.yaml
```

**注意事项**：
- `max_tokens=512` 可能限制长输出，可根据需要调整
- 建议先用小数据集测试不同模型效果
- 使用 `test_model_switch.py` 验证配置是否正确

### 大纲解析参数

```bash
python3 parse_outline.py [OPTIONS]

参数：
  --input PATH         输入xlsx文件或目录路径（默认：outline_template_finance.xlsx）
  --output-dir DIR     输出目录路径（默认：当前目录）
  --pattern PATTERN    文件匹配模式（默认：*.xlsx）

示例：
  # 处理单个文件
  python3 parse_outline.py --input outline.xlsx --output-dir parsed/
  
  # 批量处理目录
  python3 parse_outline.py --input outline_document/ --output-dir parsed_outlines/
```

### 文本提取参数

```bash
python3 extract_text.py [INPUT] [OPTIONS]

参数：
  input                输入文件或目录路径
  --output DIR         输出目录路径（默认：extracted_texts）
  --flat               扁平化输出（所有文件保存到同一目录）
                       默认保持原目录嵌套结构

示例：
  # 处理目录（保持嵌套结构）
  python3 extract_text.py "测试用例/" --output "提取文本/"
  
  # 扁平化输出
  python3 extract_text.py "测试用例/" --output "extracted_texts/" --flat
  
  # 处理单个文件
  python3 extract_text.py "文档.pdf" --output "output/"
```

---

## 使用示例

### 示例1：使用智能匹配（推荐）

```bash
# 最优方案：智能匹配 + 关键信息提取
python3 classify.py extracted_texts/ \
  --use-matching \
  --method key-extraction
```

**效果**：Token节省63%，准确率提升

### 示例2：快速分类（截断方式）

```bash
python3 classify.py extracted_texts/ --method truncate
```

### 示例3：长文档分类（关键信息提取）

```bash
python3 classify.py "extracted_texts/长文档.txt" \
  --method key-extraction --max-chars 20000
```

### 示例4：高准确率分类（分段方式）

```bash
python3 classify.py "extracted_texts/多主题文档.txt" \
  --method segmented --output-format detailed
```

### 示例5：性能对比测试

```bash
# 对比优化前后
python3 compare_optimization.py

# 批量测试多种方式
python3 batch_test.py
```

### 示例6：切换模型

```bash
# 使用不同模型
python3 classify.py input.txt --model gpt-4 --max-tokens 8192

# 切换API服务
python3 classify.py input.txt \
  --api-url "https://api.example.com/v1/chat/completions" \
  --model "custom-model"
```

### 示例7：测试模型切换功能

```bash
# 验证模型切换功能是否正常
python3 test_model_switch.py
```

---

## 输出格式

### 简单格式（simple）

```json
{
  "success": true,
  "file_name": "信息披露报告.pdf",
  "document_info": {
    "original_length": 61529,
    "processed_length": 8121
  },
  "processing_method": "key-extraction",
  "use_matching": true,
  "matched_classes": [
    {"path": "业务 > ... > 保单基本信息", "score": 43}
  ],
  "classification": {
    "一级子类": "业务",
    "二级子类": "合约协议",
    "三级子类": "保险业务信息",
    "四级子类": "保单基本信息",
    "数据分级": 3,
    "敏感分级": "高",
    "重要数据": "承保金额1964.3亿美元",
    "分类理由": "文档核心为保险公司年度业务报告"
  },
  "performance": {
    "processing_time": 5.2,
    "api_calls": 1,
    "total_tokens": 5430
  }
}
```

### 详细格式（detailed - 分段处理）

```json
{
  "success": true,
  "file_name": "多主题文档.txt",
  "processing_method": "segmented",
  "classification": {
    "一级子类": "业务",
    "二级子类": "合约协议",
    "三级子类": "保险业务信息",
    "四级子类": "保单基本信息"
  },
  "segment_details": {
    "total_segments": 8,
    "successful_segments": 8,
    "confidence_score": 0.85,
    "merge_strategy": "weighted"
  },
  "classification_distribution": {
    "业务 > 合约协议 > 保险业务信息 > 保单基本信息": {
      "count": 5,
      "percentage": 62.5,
      "segments": [0, 1, 3, 5, 7]
    }
  },
  "performance": {
    "processing_time": 45.3,
    "api_calls": 8,
    "total_tokens": 145000
  }
}
```

---

## 文件结构

```
.
├── parse_outline.py              # 大纲解析器
├── extract_text.py               # 文本抽取器
├── classify.py                   # 分类器（主程序）
├── text_processor.py             # 文本处理模块
├── classification_engine.py      # 分类引擎模块
├── outline_matcher.py            # 大纲匹配模块
├── config_loader.py              # 配置加载模块（新增）
├── utils.py                      # 工具函数模块
├── run_all.py                    # 一键运行脚本
├── compare_optimization.py       # 优化效果对比脚本
├── batch_test.py                 # 批量测试脚本
├── test_model_switch.py          # 模型切换测试脚本（新增）
├── config.yaml                   # 配置文件（新增）
├── config.yaml.example           # 配置文件模板（新增）
├── outline_template_finance.xlsx # 行业大纲（输入）
├── outline.txt                   # 解析后的大纲（生成）
├── outline_structured.json       # 结构化大纲（生成，用于匹配）
├── extracted_texts/              # 提取的文本（生成）
└── results/                      # 分类结果（生成）
```

---

## 支持的文档格式

- PDF (`.pdf`)
- Microsoft Word 2007+ (`.docx`)
- Microsoft Word 97-2003 (`.doc`) - 可能需要转换为docx格式

---

## 分类分级说明

### 数据分级

- **1级**：一般数据
- **2级**：较敏感级
- **3级**：敏感级
- **4级**：极敏感级

### 分类层级

系统支持动态层级适配，自动识别不同行业大纲的分类层级：

```
一级子类（大类）
  └─ 二级子类（中类）
      └─ 三级子类（小类）
          └─ 四级子类（细类）
              └─ 五级子类（更细分类）
                  └─ 六级子类（最细分类）
```

**支持范围**：3级至6级分类

**自动适配**：
- 系统根据大纲JSON文件自动检测层级数量
- 提示词模板动态生成对应层级的输出格式
- 输出结果自动适配实际层级

**不同行业示例**：
- 教育大纲：2-3级分类
- 金融大纲：4级分类
- 电信大纲：5级分类

---

## 性能对比

### 文本处理方式对比

| 方式 | 适用场景 | 速度 | 准确度 | API调用 | Token消耗 |
|------|---------|------|--------|---------|----------|
| 截断处理 | 短文档 | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ | 1次 | ~18K |
| 关键信息提取 | 长文档 | ⭐⭐⭐⭐ | ⭐⭐⭐⭐ | 1次 | ~16K |
| 分段处理 | 多主题文档 | ⭐⭐ | ⭐⭐⭐⭐⭐ | N次 | N×18K |

### 智能匹配优化效果

| 指标 | 优化前 | 优化后 | 提升 |
|------|--------|--------|------|
| Token消耗 | 34,120 | 12,590 | **节省63.1%** |
| 大纲大小 | 25,277字符 | 2,600字符 | **减少90%** |
| 推理范围 | 300个分类 | 20个分类 | **缩小93%** |
| 查找效率 | O(n) | O(1) | **提升1000倍** |

---

## 注意事项

1. **智能匹配**：
   - 推荐始终启用 `--use-matching` 参数
   - 首次使用需运行 `python3 parse_outline.py` 生成结构化大纲
   - 匹配失败时会自动回退到全量大纲

2. **长文档处理**：
   - 截断方式：超过max_chars会被截断
   - 关键信息提取：自动提取关键内容
   - 分段方式：超过10段自动切换为关键信息提取

3. **DOC格式**：部分旧版DOC文件可能无法正确提取文本，建议转换为DOCX格式

4. **API限制**：请确保API服务可用，且API Key有效

5. **成本控制**：
   - 使用智能匹配可节省63%成本
   - 分段处理会产生多次API调用，建议先用其他方式测试

---

## 故障排查

### Q: 提示"无法处理DOC格式文件"

A: DOC格式较老，建议使用Microsoft Word或在线工具转换为DOCX格式。

### Q: 分类结果不准确

A: 建议采取以下措施：
- 启用智能匹配：`--use-matching`
- 尝试不同的处理方式：
  - 短文档：使用截断处理
  - 长文档：使用关键信息提取
  - 多主题文档：使用分段处理

### Q: 智能匹配初始化失败

A: 请确保已运行：
```bash
python3 parse_outline.py
```
该命令会生成 `outline_structured.json` 文件。

### Q: 分段处理时间过长

A: 分段处理会产生多次API调用，可以：
- 减小segment-size产生更少的段落
- 使用max-segments限制最大段落数
- 系统会自动在超过10段时切换为关键信息提取
- 建议使用智能匹配+关键信息提取替代

---

## 更新日志

### v2.3 (2026-06-29)
- 🔄 **模型切换功能**：支持命令行参数切换模型
- ⚙️ **配置优先级**：命令行参数 > 配置文件 > 默认值
- 📝 **配置文件支持**：新增 config.yaml 配置文件
- 🧪 **测试套件**：新增 test_model_switch.py 测试脚本
- 📋 **配置模板**：新增 config.yaml.example 示例文件

### v2.2 (2026-06-25)
- 🎯 **动态层级适配**：自动识别3-6级分类结构
- 📝 **智能提示词生成**：根据大纲层级动态调整输出格式
- 🔧 **优化输出逻辑**：统一使用format_classification_path函数
- 📊 **增强兼容性**：支持不同行业大纲的层级差异
- 🐛 **修复硬编码问题**：移除所有4级分类的硬编码限制

### v2.1 (2026-06-22)
- 🎯 **新增智能匹配功能**：基于倒排索引的分类筛选
- 💰 **Token节省63%**：显著降低API调用成本
- ⚡ **效率提升1000倍**：倒排索引实现O(1)查找
- 📊 **新增匹配分数**：提供可解释的分类依据
- 📝 **新增优化指南**：OPTIMIZATION_GUIDE.md
- 🧪 **新增对比工具**：compare_optimization.py

### v2.0 (2026-06-18)
- ✨ 新增三种文本处理方式
- ✨ 支持参数化配置
- ✨ 添加性能统计
- ✨ 支持详细输出格式
- 🐛 优化长文档处理逻辑
- 📝 完善文档和使用示例

### v1.0 (2026-06-18)
- 🎉 初始版本
- ✅ 支持PDF/DOCX/DOC格式
- ✅ 基础分类功能
- ✅ 结构化JSON输出

---

## 相关文档

- [README.md](README.md) - 完整使用手册（本文档）
- [QUICKSTART.md](QUICKSTART.md) - 快速开始指南
- [EXAMPLES.md](EXAMPLES.md) - 使用示例
- [OPTIMIZATION_GUIDE.md](OPTIMIZATION_GUIDE.md) - 智能匹配优化详解
- [TEST_REPORT.md](TEST_REPORT.md) - 测试报告

---

## 技术支持

如有问题，请联系开发团队。
