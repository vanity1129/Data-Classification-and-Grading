#!/usr/bin/env python3
"""生成测试结果对比报告"""
import json
from pathlib import Path
from utils import format_classification_path

def load_result(file_path):
    """加载JSON结果"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except:
        return None

def main():
    print("="*100)
    print("测试结果对比报告")
    print("="*100)
    
    docs = [
        "信息披露报告(出口信用2010年度)",
        "金融行业融资担保公司担保流程及调查报告14页",
        "金融行业部门费用预算表"
    ]
    
    methods = [
        ("truncate", "results_test_truncate"),
        ("key-extraction", "results_test_key_extraction")
    ]
    
    # 读取所有结果
    all_results = {}
    for method_name, result_dir in methods:
        all_results[method_name] = {}
        for doc_name in docs:
            result_file = Path(result_dir) / f"{doc_name}_分类结果.json"
            result = load_result(result_file)
            if result:
                all_results[method_name][doc_name] = result
    
    # 打印对比表
    print("\n" + "="*100)
    print("性能对比表")
    print("="*100)
    
    print("\n| 文档 | 方式 | 原文长度 | 处理后长度 | Token消耗 | 分类结果 | 数据分级 |")
    print("|------|------|---------|-----------|----------|---------|---------|")
    
    for doc_name in docs:
        for method_name, _ in methods:
            result = all_results.get(method_name, {}).get(doc_name)
            if result and result.get('success'):
                doc_info = result.get('document_info', {})
                perf = result.get('performance', {})
                classification = result.get('classification', {})
                
                class_path = format_classification_path(classification)
                data_level = classification.get('数据分级', 'N/A')
                
                print(f"| {doc_name[:25]:25} | {method_name:15} | {doc_info.get('original_length', 0):7} | {doc_info.get('processed_length', 0):9} | {perf.get('total_tokens', 0):8} | {class_path[:30]:30} | {data_level} |")
    
    # 详细结果
    print("\n\n" + "="*100)
    print("详细分类结果")
    print("="*100)
    
    for doc_name in docs:
        print(f"\n【{doc_name}】")
        print("-" * 100)
        
        for method_name, _ in methods:
            result = all_results.get(method_name, {}).get(doc_name)
            if result and result.get('success'):
                classification = result.get('classification', {})
                perf = result.get('performance', {})
                
                print(f"\n  方式: {method_name}")
                print(f"  分类路径: {format_classification_path(classification)}")
                print(f"  数据分级: {classification.get('数据分级', 'N/A')}")
                print(f"  敏感分级: {classification.get('敏感分级', '-')}")
                print(f"  重要数据: {classification.get('重要数据', '-')}")
                print(f"  分类理由: {classification.get('分类理由', '-')}")
                print(f"  Token消耗: {perf.get('total_tokens', 0)}")
    
    # 统计信息
    print("\n\n" + "="*100)
    print("统计信息")
    print("="*100)
    
    for method_name, _ in methods:
        total_tokens = sum(
            all_results.get(method_name, {}).get(doc, {}).get('performance', {}).get('total_tokens', 0)
            for doc in docs
        )
        total_api_calls = sum(
            all_results.get(method_name, {}).get(doc, {}).get('performance', {}).get('api_calls', 0)
            for doc in docs
        )
        
        print(f"\n{method_name}:")
        print(f"  总Token消耗: {total_tokens}")
        print(f"  总API调用: {total_api_calls}次")
        print(f"  平均Token/文档: {total_tokens // len(docs)}")
    
    # 保存结果
    output_file = "test_comparison_report.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    
    print(f"\n详细结果已保存到: {output_file}")
    print("="*100)

if __name__ == '__main__':
    main()
