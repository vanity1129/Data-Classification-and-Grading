# LDA关键词提取功能使用说明

## 功能概述

LDA（Latent Dirichlet Allocation）主题模型已集成到文档分类系统，用于提升关键词提取的语义相关性。

---

## 一、功能特点

| 特点 | 说明 |
|------|------|
| **语义聚类** | 关键词围绕主题聚类，相关性更强 |
| **噪声过滤** | 自动过滤通用高频词（如"管理"、"制度"） |
| **领域适应** | 主题反映领域特征，适合专业文档 |
| **功能开关** | 配置级切换，无需修改代码 |
| **降级机制** | LDA失败时自动降级使用高频词方法 |

---

## 二、环境准备

### 依赖安装（必需）

```bash
# 安装gensim和jieba
pip install gensim jieba

# 验证安装
python3 -c "from gensim import models; import jieba; print('✓ 依赖已安装')"
```

---

## 三、使用步骤

### 步骤1：训练LDA模型（离线）

```bash
# 基础用法
python3 train_lda_model.py \
    --data-dir 提取文本/工业互联网行业/ \
    --output models/industry_lda.model \
    --num-topics 25

# 高级用法：优化主题数K
python3 train_lda_model.py \
    --data-dir 提取文本/工业互联网行业/ \
    --output models/industry_lda.model \
    --optimize-k \
    --k-range 10 50 5
```

**参数说明**：
- `--data-dir`: 文档目录路径
- `--output`: 模型输出路径
- `--num-topics`: 主题数量（默认25）
- `--passes`: 迭代次数（默认10）
- `--optimize-k`: 是否优化主题数K
- `--k-range`: K值范围（start end step）

**输出文件**：
```
models/
├── industry_lda.model      # LDA模型文件
├── industry_lda.dict       # 词典文件
└── industry_lda.json       # 主题-关键词映射表
```

---

### 步骤2：修改配置文件

编辑 `config.yaml`：

```yaml
keyword_extraction:
  # 切换到LDA方法
  method: "lda"  # 原来是 "freq"
  
  # LDA模型路径
  lda_model_path: "models/industry_lda.model"
  
  # 选择前K个主题
  top_k_topics: 3
```

---

### 步骤3：运行分类测试

```bash
# 使用LDA关键词提取
python3 classify.py \
    --method key-extraction \
    --use-matching \
    --model MiniCPM5-1B

# 查看输出（应包含）
#   关键词提取: LDA主题模型（models/industry_lda.model）
```

---

### 步骤4：评估效果

```bash
# 评估分类准确率
python3 evaluate_classification.py \
    --classification-dir results_industry_minicpm5_1b_lda \
    --outline-json parsed_outlines/outline_template_industry_structured.json

# 对比高频词方法的准确率
```

---

## 四、回退方案

### 方案1：配置回退（推荐）

修改 `config.yaml`：

```yaml
keyword_extraction:
  method: "freq"  # 切换回高频词方法
```

立即生效，无需修改代码。

---

### 方案2：Git分支回退

```bash
# 切换到main分支（LDA之前的版本）
git checkout main

# 或删除feature分支
git branch -D feature/lda-keywords
```

---

## 五、效果对比

### 高频词方法（现有）

```
关键词: 管理、制度、规定、生产、质量、负责、抽检...
↑ 通用高频词占主导，缺乏主题性
```

### LDA方法（新增）

```
关键词: 质量管理、质检流程、生产车间、质量标准、生产管理...
↑ 围绕主题聚类，语义相关性强
```

---

## 六、常见问题

### Q1: gensim未安装怎么办？

**错误信息**：
```
WARNING:lda_manager:gensim或jieba未安装，LDA功能不可用
```

**解决方案**：
```bash
pip install gensim jieba
```

---

### Q2: 训练LDA模型需要多长时间？

**参考时间**：
- 68个文档：约2-5分钟
- passes=10（默认）
- num_topics=25（默认）

---

### Q3: 如何选择最优主题数K？

**方法1**：使用自动优化
```bash
python3 train_lda_model.py --optimize-k --k-range 10 50 5
```

**方法2**：参考大纲分类数
```python
# 大纲分类数：32个
# 建议主题数：大纲分类数的70%-100%（即22-32）
--num-topics 25
```

---

### Q4: LDA训练失败怎么办？

**降级机制**：
- 如果LDA提取失败，系统自动降级使用高频词方法
- 不会影响分类流程

**日志示例**：
```
WARNING:utils:LDA关键词提取失败，使用高频词方法: ...
```

---

## 七、技术细节

### 文件结构

```
.
├── lda_manager.py              # LDA管理模块
│   ├── LDAManager类            # 加载模型、提取关键词
│   └── LDATrainer类            # 训练模型
│
├── train_lda_model.py          # 训练脚本
│
├── utils.py                    # 工具函数
│   └── extract_keywords_lda()  # LDA关键词提取接口
│
├── text_processor.py           # 文本处理器
│   └── KeyExtractionProcessor  # 支持use_lda参数
│
├── config.yaml                 # 配置文件
│   └── keyword_extraction节    # LDA配置
│
└── models/                     # 模型目录
    ├── industry_lda.model
    ├── industry_lda.dict
    └── industry_lda.json
```

---

### 核心流程

```
训练阶段：
  文档集 → 分词 → 构建词典 → 训练LDA → 提取主题关键词 → 保存模型

应用阶段：
  单文档 → 分词 → 推断主题分布 → 选择Top-K主题 → 合并关键词 → 返回关键词列表
```

---

## 八、进阶用法

### 自定义停用词

编辑 `lda_manager.py`：

```python
def preprocess_text(self, text: str, stopwords: set = None) -> List[str]:
    if stopwords is None:
        stopwords = {
            '进行', '可以', '需要', '通过', '规定',  # 现有停用词
            '您的', '自定义', '停用词'               # 添加自定义停用词
        }
    # ...
```

---

### 主题可视化

```python
from lda_manager import LDAManager

manager = LDAManager('models/industry_lda.model')
topics = manager.list_topics()

for topic in topics:
    print(f"{topic['label']}: {', '.join(topic['keywords'])}")
```

---

## 九、注意事项

1. **首次使用**：需要先训练LDA模型（运行train_lda_model.py）
2. **模型文件**：确保models目录下有模型文件
3. **配置正确**：config.yaml中lda_model_path需指向正确的模型路径
4. **依赖安装**：gensim和jieba必须安装
5. **降级机制**：LDA失败时自动使用高频词方法，不会中断流程

---

**更新时间**: 2026年8月3日  
**版本**: v1.1-lda-keywords