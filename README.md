# 数据分类分级系统

本项目是一个由行业分类分级大纲驱动的文档自动分类分级系统。用户提供 XLSX 格式的行业大纲和待分类文件后，系统会自动完成大纲解析、多格式文本提取、自适应预处理、候选检索、单模型分类、分类路径校验和数据分级回填，并为每份文档生成结构化 JSON 结果。

## 设计原则

- 单次运行只使用一个模型，不串联多个模型。
- 模型只选择分类 ID，不自行生成分类路径和数据分级。
- 分类路径和分级字段以用户大纲为唯一依据。
- 短文档尽量保留全文，长文档进行分类导向压缩。
- 分类结果必须经过候选 ID 和大纲路径校验。
- 分类分级与准确率评估保持为两个独立阶段。

## 系统流程

```text
行业大纲 XLSX
    ↓
解析层级、对应数据和分级字段
    ↓
生成稳定分类 ID、文本大纲和结构化大纲
    ↓
多格式文档文本提取
    ↓
自适应文本预处理
    ↓
混合候选召回和二阶段本地重排
    ↓
当前配置的单一模型选择分类 ID
    ↓
JSON 解析、ID 校验和自动重试
    ↓
程序从大纲回填分类路径和分级字段
    ↓
保存分类结果 JSON
```

## 支持的文件格式

| 文件格式 | 提取方式 |
|---|---|
| TXT、Markdown | 多编码纯文本读取 |
| CSV | CSV 表格解析 |
| PDF | pypdf 文本提取 |
| 扫描 PDF | PyMuPDF 渲染后使用 Tesseract OCR |
| DOCX | python-docx |
| DOC | LibreOffice 转换后提取 |
| PPTX | python-pptx |
| PPT | LibreOffice 转换；失败时使用 OLE 文本回退 |
| XLSX | openpyxl |
| XLS | LibreOffice 转换后提取 |
| PNG、JPG、BMP、TIFF | Tesseract 中英文 OCR |

## 行业大纲

当前大纲解析器要求 XLSX 输入，可自动识别：

- 一级至六级子类；
- 对应数据；
- 数据分级或安全级别；
- 敏感分级；
- 重要数据。

分类层数由程序动态检测，不固定为三级。大纲至少应包含分类层级、每个末级分类的“对应数据”和任务所需的分级字段。

### 稳定分类 ID

系统根据规范化的完整分类路径生成 SHA-256 摘要 ID：

```text
生产相关 > 供销数据 > 物流数据
    ↓
CAT-XXXXXXXXXXXX
```

只要分类路径不变，调整 Excel 行顺序不会导致 ID 变化。

## 自适应文本预处理

默认使用 `adaptive` 方式：

| 文档规模 | 默认条件 | 处理方式 |
|---|---:|---|
| 短文档 | ≤ 6000 字符 | 清洗后保留全文 |
| 中等文档 | 6000～30000 字符 | 构建分类导向画像 |
| 超长文档 | > 30000 字符 | 从全文不同区域提取代表证据 |

分类画像包含标题、章节结构、大纲术语、统计关键词、表格线索、关键数字和高分证据句。预处理阶段不调用第二个模型。

## 候选召回与重排

第一阶段综合使用 BM25、中文二元/三元 N-gram、“对应数据”精确术语、关键词包含关系和分类路径进行高召回。

第二阶段根据文件名、标题、章节、表格、正文、结尾、核心术语、区分术语、同义词、正向词、排除词和文档类型完成本地重排。两个阶段都不调用额外模型。

### 检索增强配置

`retrieval_terms.yaml` 用于配置通用词、行业同义词、文档类型、分类正向词、排除词和类别区分说明。

即使没有行业专属规则，系统也能根据用户大纲自动生成基础检索画像并运行。当前文件包含工业行业增强规则，属于项目实施侧配置，不是普通用户必须提供的输入。

## 模型职责与自动重试

分类过程只使用 `config.yaml` 中启用的一个模型。可以切换 Qwen3.5、MiniCPM5 或其他兼容 OpenAI Chat Completions 接口的模型。

模型仅输出：

```json
{
  "category_id": "CAT-XXXXXXXXXXXX",
  "confidence": 0.85,
  "分类理由": "文档主要记录物流运输及配送运行数据"
}
```

程序校验 ID 后从大纲回填各级分类和分级字段。如果响应为空、JSON 无法解析、输出截断、`finish_reason=length`、ID 超出候选或大纲，系统会使用同一模型自动重试。重试可通过配置关闭 thinking，避免思考内容占用输出预算。

## 安装依赖

```bash
pip install -r requirements.txt
```

建议在独立的 Conda 或 Python 虚拟环境中运行。旧版 Office 转换需要 LibreOffice，图片和扫描 PDF 需要 Tesseract 及中文语言包。

## 模型配置

```bash
cp config.yaml.example config.yaml
```

修改本地 `config.yaml`：

```yaml
api_url: "http://127.0.0.1:8000/v1/chat/completions"
api_key: "YOUR_API_KEY"
model: "Qwen3.5-4B"
max_tokens: 4096

request_options:
  response_format:
    type: "json_object"

retry_request_options:
  response_format:
    type: "json_object"
  chat_template_kwargs:
    enable_thinking: false
```

`config.yaml` 已被 `.gitignore` 排除，不会提交到仓库。

## 一键运行

```bash
python3 run_all.py \
  --outline "outline_document/outline_template_industry.xlsx" \
  --input "待分类文件目录" \
  --workers 4
```

该命令会自动执行大纲解析、文本提取、自适应预处理、候选召回与重排、单模型分类、路径/分级回填和结果保存。默认按时间创建 `pipeline_work/run_时间/` 和 `results/run_时间/`。

大纲和待分类文件会按内容 SHA-256 自动缓存到 `pipeline_cache/`。大纲内容完全相同时复用解析结果；文档内容完全相同时逐文件复用提取文本。文件改名不影响内容识别，内容发生变化时只重新处理变化项。每次运行会在工作目录生成 `cache_manifest.json`，记录缓存键、内容哈希和命中情况。

如需忽略已有缓存并刷新全部中间产物：

```bash
python3 run_all.py \
  --outline "行业大纲.xlsx" \
  --input "待分类文件目录" \
  --no-cache
```

### 指定输出目录

```bash
python3 run_all.py \
  --outline "行业大纲.xlsx" \
  --input "待分类文件目录" \
  --work-dir "pipeline_work/my_run" \
  --output "results/my_run" \
  --workers 4
```

### 断点续跑

```bash
python3 run_all.py \
  --outline "行业大纲.xlsx" \
  --input "待分类文件目录" \
  --work-dir "pipeline_work/my_run" \
  --output "results/my_run" \
  --workers 4 \
  --resume
```

`--resume` 会跳过已存在且 `success=true` 的结果。

### 常用参数

| 参数 | 默认值 | 说明 |
|---|---:|---|
| `--method` | `adaptive` | 文本预处理方式 |
| `--max-chars` | 15000 | 最大文本字符数 |
| `--short-threshold` | 6000 | 短文档全文阈值 |
| `--medium-threshold` | 30000 | 中等文档阈值 |
| `--evidence-sentences` | 36 | 高分证据句数量 |
| `--max-matched-classes` | 20 | 最大候选分类数 |
| `--max-retries` | 1 | 无效输出重试次数 |
| `--workers` | 1 | 并发分类文件数 |
| `--resume` | 关闭 | 跳过已有成功结果 |
| `--cache-dir` | `pipeline_cache` | 内容哈希缓存目录 |
| `--no-cache` | 关闭 | 强制重新解析和提取，并刷新缓存 |
| `--retrieval-config` | `retrieval_terms.yaml` | 检索增强配置 |

## 分类结果

每份文档会生成 `文件名_分类结果.json`，包含文档信息、预处理模式、性能统计、请求尝试记录、候选检索明细、分类 ID、完整分类路径、数据分级、分类理由和置信度。

## 内部评估

评估属于项目内部验证阶段，不会由 `run_all.py` 自动执行。

### 分类准确率评估

```bash
python3 evaluate_classification.py \
  --classification-dir "results/my_run" \
  --outline-json "pipeline_work/my_run/parsed_outline/行业大纲_structured.json" \
  --base-dir "."
```

输出包括完整路径和分层准确率、Recall@N、MRR、高频混淆类别对、错误明细、TXT 报告和 JSON 指标。评估脚本从测试目录结构中提取真值，仅适用于内部带标签测试集。

### 离线检索评估

```bash
python3 evaluate_retrieval.py \
  --input "提取后的测试文本目录" \
  --outline-json "结构化大纲.json" \
  --retrieval-config "retrieval_terms.yaml" \
  --output "retrieval_eval.json"
```

该工具不调用模型，会输出 Recall@N、MRR、未召回样本及每份文档的候选排序和分数明细。

## 测试

```bash
python3 test_pipeline_core.py
python3 -m py_compile *.py
```

核心回归测试不调用真实模型服务。

## 当前基准结果

在工业行业测试集、Qwen3.5-4B、`adaptive` 自适应预处理及当前检索增强规则下，2026-08-19 完整流程测试结果如下：

| 指标 | 结果 |
|---|---:|
| 测试文档 | 73 |
| 有效 / 无效分类 | 73 / 0 |
| 正确 / 错误分类 | 54 / 19 |
| 一级路径准确率 | 84.93% |
| 二级路径准确率 | 80.82% |
| 完整三级路径准确率 | 73.97% |
| Recall@1 / @3 / @5 / @10 | 56.16% / 73.97% / 83.56% / 91.78% |
| MRR | 0.67 |

该结果包含针对当前工业大纲配置的增强规则，且测试数据曾参与规则与提示词优化，因此属于开发阶段基准结果。

## 主要文件

| 文件 | 作用 |
|---|---|
| `run_all.py` | 完整流程入口 |
| `pipeline_cache.py` | 大纲解析和文本提取的内容哈希缓存 |
| `parse_outline.py` | 大纲解析及分类 ID 生成 |
| `extract_text.py` | 多格式文本提取 |
| `text_processor.py` | 自适应文本预处理 |
| `outline_matcher.py` | 候选召回和二阶段重排 |
| `retrieval_config.py` | 检索配置加载 |
| `retrieval_terms.yaml` | 同义词、正负向词和区分规则 |
| `classification_engine.py` | 模型调用、提示词、JSON 解析和分类校验 |
| `classify.py` | 批量分类、并发和断点续跑 |
| `evaluate_classification.py` | 分类准确率评估 |
| `evaluate_retrieval.py` | 离线候选检索评估 |
| `config.yaml.example` | 安全配置模板 |
| `test_pipeline_core.py` | 核心流程回归测试 |

## 版本控制

`config.yaml`、`pipeline_cache/`、`pipeline_work/`、`results*/`、`parsed_outlines/`、提取后的用户文本、测试数据、Python 缓存和日志默认不提交到 Git。

请勿将 API Key、内部服务器地址、用户文件或分类结果提交到公开仓库。
