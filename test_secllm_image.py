"""
测试 Secllm-image-Detection 模型连通性
发送图片进行内容识别
"""

import base64
import json
import os
import argparse
import sys

# 解决 Windows 终端 GBK 编码无法打印 emoji 的问题
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]

import requests


def encode_image(image_path: str) -> str:
    """将图片文件编码为 base64 字符串"""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def build_payload(
    model: str,
    image_path: str,
    prompt: str = "请详细描述这张图片里的所有内容，包括文字和物体。",
    max_tokens: int = 1024,
) -> dict:
    """构建 Chat Completions 请求体"""
    b64_image = encode_image(image_path)
    return {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{b64_image}"},
                    },
                ],
            }
        ],
        "max_tokens": max_tokens,
    }


def main():
    parser = argparse.ArgumentParser(description="测试 Secllm-image-Detection 模型连通性")
    parser.add_argument(
        "--image",
        default=r"C:\Users\nsfocus\Desktop\智能体icon\错别字.png",
        help="图片文件路径",
    )
    parser.add_argument(
        "--api-url",
        default="http://10.5.225.21:18089/v1/chat/completions",
        help="API 地址",
    )
    parser.add_argument(
        "--api-key",
        default="sk-AWpBSMUyNSx9yRcKUl6eVw",
        help="API Key",
    )
    parser.add_argument(
        "--model",
        default="Secllm-image-Detection",
        help="模型名称",
    )
    parser.add_argument(
        "--prompt",
        default="请详细描述这张图片里的所有内容，包括文字和物体。",
        help="输入的文本提示词",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=1024,
        help="最大输出 token 数",
    )
    parser.add_argument(
        "--output", "-o",
        default=None,
        help="将响应保存到指定 JSON 文件（可选）",
    )
    args = parser.parse_args()

    # 检查图片是否存在
    if not os.path.isfile(args.image):
        print(f"❌ 图片文件不存在: {args.image}", file=sys.stderr)
        sys.exit(1)

    # 构建请求
    print(f"📎 图片: {args.image}")
    print(f"🌐 API:  {args.api_url}")
    print(f"🤖 模型: {args.model}")
    print(f"⏳ 正在发送请求...")

    payload = build_payload(args.model, args.image, args.prompt, args.max_tokens)

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {args.api_key}",
    }

    try:
        resp = requests.post(
            args.api_url,
            headers=headers,
            json=payload,
            timeout=120,
        )
    except requests.exceptions.Timeout:
        print("❌ 请求超时（120秒）", file=sys.stderr)
        sys.exit(1)
    except requests.exceptions.ConnectionError as e:
        print(f"❌ 连接失败: {e}", file=sys.stderr)
        sys.exit(1)
    except requests.exceptions.RequestException as e:
        print(f"❌ 请求异常: {e}", file=sys.stderr)
        sys.exit(1)

    # 输出结果
    print(f"\n📋 HTTP 状态码: {resp.status_code}")

    if resp.status_code == 200:
        data = resp.json()
        content = (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
        )
        usage = data.get("usage", {})

        print("✅ 请求成功！\n")
        print("=" * 60)
        print("📝 模型回答:")
        print("=" * 60)
        print(content)

        if usage:
            print("\n" + "=" * 60)
            print("📊 Token 使用统计:")
            print(f"   prompt_tokens:     {usage.get('prompt_tokens', 'N/A')}")
            print(f"   completion_tokens: {usage.get('completion_tokens', 'N/A')}")
            print(f"   total_tokens:      {usage.get('total_tokens', 'N/A')}")

        # 保存响应
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print(f"\n💾 响应已保存到: {args.output}")
    else:
        print(f"❌ 请求失败")
        try:
            error_data = resp.json()
            error_msg = error_data.get("error", {}).get("message", str(error_data))
            print(f"   错误信息: {error_msg}")
        except Exception:
            print(f"   响应内容: {resp.text}")


if __name__ == "__main__":
    main()
