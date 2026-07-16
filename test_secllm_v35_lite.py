"""测试 secllm-v3.5-lite 文本对话"""
import requests, sys

# 解决 Windows GBK 编码问题
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

api_url = "http://10.5.225.21:18089/v1/chat/completions"
api_key = "sk-AWpBSMUyNSx9yRcKUl6eVw"
model = "secllm-v3.5-lite"

prompt = input("请输入问题: ")

resp = requests.post(
    api_url,
    headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    json={"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 1024},
    timeout=120,
)

data = resp.json()
content = data["choices"][0]["message"]["content"]
usage = data.get("usage", {})

print(f"\n{model}:")
print(content)
print(f"\nToken: {usage.get('total_tokens', '?')}")
