#!/usr/bin/env python3
"""对比三种文本处理方式的效果"""

import subprocess
import sys
from pathlib import Path

def run_test(method: str, doc: str, output_dir: str, extra_args: list = None):
    """运行单个测试"""
    cmd = [
        'python3', 'classify.py',
        doc,
        '--method', method,
        '--output', output_dir
    ]
    
    if extra_args:
        cmd.extend(extra_args)
    
    print(f"\n{'='*80}")
    print(f"测试方式: {method}")
    print(f"命令: {' '.join(cmd)}")
    print('='*80)
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
            cwd=Path(__file__).parent
        )
        
        print(result.stdout)
        
        if result.returncode != 0:
            print(f"错误: {result.stderr}")
            return False
        
        return True
    
    except subprocess.TimeoutExpired:
        print("超时（120秒）")
        return False
    except Exception as e:
        print(f"异常: {e}")
        return False


def main():
    print("="*80)
    print("三种文本处理方式对比测试")
    print("="*80)
    
    doc = input("请输入测试文档路径（默认：extracted_texts/金融行业融资担保公司担保流程及调查报告14页.txt）: ").strip()
    if not doc:
        doc = "extracted_texts/金融行业融资担保公司担保流程及调查报告14页.txt"
    
    if not Path(doc).exists():
        print(f"错误：文件不存在 {doc}")
        sys.exit(1)
    
    print(f"\n测试文档: {doc}")
    
    results = {}
    
    # 测试方式1：截断处理
    print("\n" + "="*80)
    print("测试 1/3: 截断处理")
    print("="*80)
    results['truncate'] = run_test(
        'truncate',
        doc,
        'results_test_truncate',
        ['--max-chars', '15000']
    )
    
    # 测试方式2：关键信息提取
    print("\n" + "="*80)
    print("测试 2/3: 关键信息提取")
    print("="*80)
    results['key-extraction'] = run_test(
        'key-extraction',
        doc,
        'results_test_key_extraction',
        ['--max-chars', '15000']
    )
    
    # 测试方式3：分段处理（使用小段大小以快速测试）
    print("\n" + "="*80)
    print("测试 3/3: 分段处理")
    print("="*80)
    print("注意：分段处理可能较慢，使用较小的段大小进行快速测试...")
    results['segmented'] = run_test(
        'segmented',
        doc,
        'results_test_segmented',
        ['--segment-size', '3000', '--max-segments', '5', '--output-format', 'simple']
    )
    
    # 汇总结果
    print("\n" + "="*80)
    print("测试结果汇总")
    print("="*80)
    
    for method, success in results.items():
        status = "✓ 成功" if success else "✗ 失败"
        print(f"{method:20s} {status}")
    
    # 提示查看结果
    print("\n" + "="*80)
    print("详细结果请查看：")
    print("  - results_test_truncate/")
    print("  - results_test_key_extraction/")
    print("  - results_test_segmented/")
    print("="*80)


if __name__ == '__main__':
    main()
