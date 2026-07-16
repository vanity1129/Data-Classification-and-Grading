#!/usr/bin/env python3
"""批量测试三种处理方式"""
import json
import subprocess
import sys
from pathlib import Path
from datetime import datetime
from utils import format_classification_path


def run_test(method: str, doc_path: str, output_dir: str, extra_args: list = None):
    """运行单个测试"""
    cmd = [
        'python3', 'classify.py',
        doc_path,
        '--method', method,
        '--output', output_dir
    ]
    
    if extra_args:
        cmd.extend(extra_args)
    
    print(f"\n{'='*80}")
    print(f"测试: {Path(doc_path).name}")
    print(f"方式: {method}")
    print('='*80)
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=180,
            cwd=Path(__file__).parent
        )
        
        print(result.stdout)
        
        if result.returncode != 0:
            print(f"错误: {result.stderr}")
            return None
        
        result_file = Path(output_dir) / f"{Path(doc_path).stem}_分类结果.json"
        if result_file.exists():
            with open(result_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        
        return None
    
    except subprocess.TimeoutExpired:
        print("❌ 超时（180秒）")
        return None
    except Exception as e:
        print(f"❌ 异常: {e}")
        return None


def main():
    print("="*80)
    print("批量测试三种文本处理方式")
    print("="*80)
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*80)
    
    docs = [
        "extracted_texts_new/信息披露报告(出口信用2010年度).txt",
        "extracted_texts_new/金融行业融资担保公司担保流程及调查报告14页.txt",
        "extracted_texts_new/金融行业部门费用预算表.txt"
    ]
    
    methods = [
        {
            'name': 'truncate',
            'args': ['--max-chars', '15000'],
            'output': 'results_test_truncate'
        },
        {
            'name': 'key-extraction',
            'args': ['--max-chars', '15000'],
            'output': 'results_test_key_extraction'
        },
        {
            'name': 'segmented',
            'args': ['--segment-size', '5000', '--overlap', '500', '--max-segments', '10'],
            'output': 'results_test_segmented'
        }
    ]
    
    all_results = {}
    
    for method_info in methods:
        method_name = method_info['name']
        all_results[method_name] = {}
        
        print(f"\n\n{'#'*80}")
        print(f"# 测试方式: {method_name}")
        print(f"{'#'*80}")
        
        for doc_path in docs:
            doc_name = Path(doc_path).stem
            
            result = run_test(
                method_name,
                doc_path,
                method_info['output'],
                method_info['args']
            )
            
            if result:
                all_results[method_name][doc_name] = {
                    'success': result.get('success'),
                    'classification': result.get('classification'),
                    'performance': result.get('performance'),
                    'processing_method': result.get('processing_method')
                }
    
    print("\n\n" + "="*80)
    print("测试结果汇总")
    print("="*80)
    
    for method_name, docs_results in all_results.items():
        print(f"\n【{method_name}】")
        print("-" * 80)
        
        for doc_name, result in docs_results.items():
            if result and result.get('success'):
                perf = result.get('performance', {})
                classification = result.get('classification', {})
                
                print(f"\n文档: {doc_name}")
                print(f"  分类: {format_classification_path(classification)}")
                print(f"  数据分级: {classification.get('数据分级', 'N/A')}")
                print(f"  时间: {perf.get('processing_time', 0):.1f}秒")
                print(f"  API调用: {perf.get('api_calls', 0)}次")
                print(f"  Token: {perf.get('total_tokens', 0)}")
            else:
                print(f"\n文档: {doc_name} - ❌ 失败")
    
    print("\n\n" + "="*80)
    print("性能对比表")
    print("="*80)
    
    print("\n| 文档 | 方式 | 时间 | API调用 | Token | 分类结果 |")
    print("|------|------|------|---------|-------|---------|")
    
    for doc_name in [Path(d).stem for d in docs]:
        for method_name in ['truncate', 'key-extraction', 'segmented']:
            result = all_results.get(method_name, {}).get(doc_name)
            if result and result.get('success'):
                perf = result.get('performance', {})
                classification = result.get('classification', {})
                class_path = format_classification_path(classification)
                
                print(f"| {doc_name[:20]} | {method_name[:10]} | {perf.get('processing_time', 0):.1f}s | {perf.get('api_calls', 0)} | {perf.get('total_tokens', 0)} | {class_path[:30]} |")
    
    print("\n" + "="*80)
    print(f"完成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*80)
    
    with open('test_results_summary.json', 'w', encoding='utf-8') as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    
    print("\n详细结果已保存到: test_results_summary.json")


if __name__ == '__main__':
    main()
