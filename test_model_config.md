# 模型配置测试指南

## 🧪 测试验证命令

### 1. 验证配置文件加载

```bash
# 测试配置文件是否正确加载
python3 test_model_switch.py
```

**预期结果**：
- ✅ 配置文件加载成功
- ✅ 当前模型: Qwen3.5-4B
- ✅ Max Tokens: 512
- ✅ API Key 为空

---

### 2. 测试 Qwen 模型连接

```bash
# 创建测试文档
echo "这是一份金融行业信息披露报告，包含银行账户信息和保险业务数据。" > test_doc.txt

# 使用 Qwen 模型进行分类测试
python3 classify.py test_doc.txt \
  --model Qwen3.5-4B \
  --max-tokens 512 \
  --use-matching
```

**预期结果**：
- ✅ API 调用成功
- ✅ 返回分类结果
- ✅ Token 消耗统计正常

---

### 3. 测试 Secllm 模型连接

```bash
# 使用 Secllm 模型进行分类测试
python3 classify.py test_doc.txt \
  --model secllm-v3.5-lite \
  --api-url http://10.5.225.21:18089/v1/chat/completions \
  --api-key "sk-AWpBSMUyNSx9yRcKUl6eVw" \
  --max-tokens 4096 \
  --use-matching
```

**预期结果**：
- ✅ API 调用成功
- ✅ 返回分类结果
- ✅ 可以对比两个模型的效果

---

### 4. 验证多模型配置切换

```bash
# 步骤1: 查看当前配置
cat config.yaml

# 步骤2: 测试配置加载
python3 -c "from config_loader import load_config; c=load_config(); print(f'Model: {c[\"model\"]}, MaxTokens: {c[\"max_tokens\"]}')"

# 步骤3: 修改配置文件切换模型（手动）
# 编辑 config.yaml，取消注释 Secllm 配置，注释 Qwen 配置

# 步骤4: 再次测试配置加载
python3 -c "from config_loader import load_config; c=load_config(); print(f'Model: {c[\"model\"]}, MaxTokens: {c[\"max_tokens\"]}')"
```

---

### 5. 批量测试对比

```bash
# 测试多个文档，对比两个模型效果
python3 batch_test.py

# 或手动对比
python3 classify.py extracted_texts/ --model Qwen3.5-4B --max-tokens 512 --output results_qwen
python3 classify.py extracted_texts/ --model secllm-v3.5-lite --max-tokens 4096 --output results_secllm

# 对比结果
python3 compare_optimization.py
```

---

## 🔧 故障排查

### 问题1: API 调用失败

**检查服务器连接**：
```bash
# 测试 Qwen 服务器
curl http://10.24.12.131:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"Qwen3.5-4B","messages":[{"role":"user","content":"你好"}],"max_tokens":512}'

# 测试 Secllm 服务器
curl http://10.5.225.21:18089/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer sk-AWpBSMUyNSx9yRcKUl6eVw" \
  -d '{"model":"secllm-v3.5-lite","messages":[{"role":"user","content":"你好"}],"max_tokens":512}'
```

---

### 问题2: max_tokens=512 限制输出

**检查是否截断**：
```bash
# 查看分类结果是否完整
cat results/test_doc_分类结果.json | jq '.classification'

# 如果输出被截断，增加 max_tokens
python3 classify.py test_doc.txt --model Qwen3.5-4B --max-tokens 1024
```

---

### 问题3: 配置文件格式错误

**验证 YAML 格式**：
```bash
# 安装 yq 工具（如果需要）
# sudo apt install yq

# 检查 YAML 格式
python3 -c "import yaml; yaml.safe_load(open('config.yaml'))"

# 或使用在线验证工具
```

---

## 📊 性能对比建议

### 测试指标对比

```bash
# 创建测试脚本对比两个模型
python3 test_comparison.py

# 对比内容：
# - Token 消耗
# - 处理时间
# - 分类准确率
# - 输出质量
```

---

## ✅ 快速验证清单

执行以下命令完成完整验证：

```bash
# 1. 配置加载测试
python3 test_model_switch.py

# 2. 创建测试文档
echo "金融行业信息披露报告测试文档" > test_doc.txt

# 3. Qwen 模型测试
python3 classify.py test_doc.txt --model Qwen3.5-4B --max-tokens 512

# 4. Secllm 模型测试（可选）
python3 classify.py test_doc.txt \
  --model secllm-v3.5-lite \
  --api-url http://10.5.225.21:18089/v1/chat/completions \
  --api-key "sk-AWpBSMUyNSx9yRcKUl6eVw" \
  --max-tokens 4096

# 5. 查看结果
cat results/test_doc_分类结果.json | jq .

# 6. 清理测试文件
rm test_doc.txt
```

---

## 📝 测试记录模板

建议记录测试结果：

```
测试日期: 2026-06-30
测试人员: [姓名]

模型1: Qwen3.5-4B
- API URL: http://10.24.12.131:8000
- Max Tokens: 512
- 测试状态: ✅/❌
- Token 消耗: 
- 处理时间: 
- 分类准确率: 

模型2: Secllm-v3.5-lite
- API URL: http://10.5.225.21:18089
- Max Tokens: 4096
- 测试状态: ✅/❌
- Token 消耗: 
- 处理时间: 
- 分类准确率: 

结论：
- 推荐使用的模型：
- 需要调整的参数：
```