#!/usr/bin/env python3
"""分类准确性评估脚本（通用版本）"""
import json
import os
import argparse
from collections import Counter
from pathlib import Path
from typing import Dict, List, Set
from datetime import datetime


def detect_level_count(outline_json_path: str) -> int:
    """
    从大纲JSON检测层级数量
    
    Args:
        outline_json_path: 大纲JSON文件路径
        
    Returns:
        int: 层级数量（如：3表示有一级、二级、三级）
    """
    with open(outline_json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    if not data:
        raise ValueError("大纲JSON文件为空")
    
    first_entry = list(data.values())[0]
    
    level_names = ['一级子类', '二级子类', '三级子类', '四级子类', '五级子类', '六级子类']
    
    level_count = 0
    for level_name in level_names:
        if level_name in first_entry:
            level_count += 1
    
    return level_count


def load_outline(outline_json_path: str) -> tuple[int, Set[str]]:
    """
    加载大纲JSON并提取所有有效分类路径
    
    Args:
        outline_json_path: 大纲JSON文件路径
        
    Returns:
        tuple: (层级数量, 所有分类路径集合)
    """
    with open(outline_json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    if not data:
        raise ValueError("大纲JSON文件为空")
    
    first_entry = list(data.values())[0]
    
    level_names = ['一级子类', '二级子类', '三级子类', '四级子类', '五级子类', '六级子类']
    
    level_count = 0
    for level_name in level_names:
        if level_name in first_entry:
            level_count += 1
    
    all_paths = set(data.keys())
    
    return level_count, all_paths


def extract_ground_truth(file_path: str, base_dir: str, level_count: int,
                         all_outline_paths: Set[str] = None) -> Dict[str, str]:
    """
    从文件路径提取正确答案。

    优先在目录路径中查找与大纲完整匹配的连续分类路径。这能兼容
    叶子类别之后还有样本分组目录或重复目录的测试集。仅在无法匹配大纲时，
    才使用旧的“最后 N 级目录”兼容逻辑。
    
    Args:
        file_path: 文件完整路径
        base_dir: 基础目录路径
        level_count: 层级数量
        
    Returns:
        dict: 各级子类正确答案
        
    提取逻辑：
        不依赖前面的路径层级结构，从文件名所在位置向前倒着取对应层级
        示例（3级）：parts[-(3+1)], parts[-(3)], parts[-(3-1)]
        即：parts[-4], parts[-3], parts[-2]
    """
    try:
        rel_path = os.path.relpath(file_path, base_dir)
    except ValueError:
        rel_path = file_path

    parts = list(Path(rel_path).parts)
    
    # 至少需要：level_count个子类目录 + 1个文件名
    if len(parts) < level_count + 1:
        return None
    
    level_names = ['一级子类', '二级子类', '三级子类', '四级子类', '五级子类', '六级子类']

    directory_parts = parts[:-1]
    matched_parts = None
    if all_outline_paths:
        matches = []
        for start in range(len(directory_parts) - level_count + 1):
            candidate = directory_parts[start:start + level_count]
            if ' > '.join(candidate) in all_outline_paths:
                matches.append(candidate)
        if matches:
            # 正常情况下只会命中一条；若有重复路径，取最靠近文件的一条。
            matched_parts = matches[-1]

    if matched_parts is None:
        matched_parts = directory_parts[-level_count:]

    ground_truth = {}
    
    # 从文件名向前倒着取
    # 一级子类：parts[-(level_count + 1)]
    # 二级子类：parts[-(level_count)]
    # 三级子类：parts[-(level_count - 1)]
    for i in range(level_count):
        ground_truth[level_names[i]] = matched_parts[i]
    
    return ground_truth


def extract_prediction(result_json: Dict, level_count: int) -> Dict[str, str]:
    """
    从分类结果提取预测答案（动态层级）
    
    Args:
        result_json: 分类结果JSON
        level_count: 层级数量
        
    Returns:
        dict: 各级子类预测答案
    """
    classification = result_json.get('classification', {})
    
    prediction = {}
    level_names = ['一级子类', '二级子类', '三级子类', '四级子类', '五级子类', '六级子类']
    
    for i in range(level_count):
        prediction[level_names[i]] = classification.get(level_names[i], '')
    
    return prediction


def compare_classification(ground_truth: Dict[str, str], 
                          prediction: Dict[str, str],
                          level_count: int) -> bool:
    """
    对比完整路径（所有层级全部匹配才算正确）
    
    Args:
        ground_truth: 正确答案
        prediction: 预测答案
        level_count: 层级数量
        
    Returns:
        bool: True=正确, False=错误
    """
    level_names = ['一级子类', '二级子类', '三级子类', '四级子类', '五级子类', '六级子类']
    
    for i in range(level_count):
        if ground_truth.get(level_names[i]) != prediction.get(level_names[i]):
            return False
    return True


def validate_classification(prediction: Dict[str, str], 
                           level_count: int,
                           all_outline_paths: Set[str]) -> bool:
    """
    验证分类结果是否在大纲中存在
    
    Args:
        prediction: 预测答案
        level_count: 层级数量
        all_outline_paths: 大纲中所有分类路径
        
    Returns:
        bool: True=有效, False=无效
    """
    level_names = ['一级子类', '二级子类', '三级子类', '四级子类', '五级子类', '六级子类']
    
    parts = []
    for i in range(level_count):
        value = prediction.get(level_names[i], '')
        if not value:
            return False
        parts.append(value)
    
    path = ' > '.join(parts)
    return path in all_outline_paths


def evaluate_all(classification_dir: str, 
                 base_dir: str,
                 outline_json_path: str) -> Dict:
    """
    评估所有分类结果
    
    Args:
        classification_dir: 分类结果目录
        base_dir: 基础目录路径
        outline_json_path: 大纲JSON文件路径
        
    Returns:
        dict: 统计结果
    """
    level_count, all_outline_paths = load_outline(outline_json_path)
    
    print(f"检测到 {level_count} 级分类层级")
    
    results = {
        'total': 0,
        'correct': 0,
        'incorrect': 0,
        'invalid': 0,
        'accuracy': 0.0,
        'level_count': level_count,
        'errors': [],
        'level_correct': [0] * level_count,
        'retrieval_ranks': [],
        'confusion_pairs': Counter(),
    }
    
    classification_path = Path(classification_dir)
    json_files = sorted(classification_path.glob('*_分类结果.json'))
    
    print(f"找到 {len(json_files)} 个分类结果文件")
    
    for json_file in json_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                result_data = json.load(f)
            
            if not result_data.get('success'):
                print(f"  跳过失败的分类: {json_file.name}")
                continue
            
            doc_info = result_data.get('document_info', {})
            original_file_path = doc_info.get('file_path', '')
            
            if not original_file_path:
                print(f"  警告: {json_file.name} 中没有file_path字段")
                continue
            
            original_file = Path(base_dir) / original_file_path
            
            if not original_file.exists():
                print(f"  警告: 原始文件不存在 {original_file}")
                continue
            
            ground_truth = extract_ground_truth(
                str(original_file), base_dir, level_count, all_outline_paths
            )
            
            if not ground_truth:
                print(f"  警告: 无法提取正确答案 {original_file}")
                continue
            
            prediction = extract_prediction(result_data, level_count)
            
            is_valid = validate_classification(prediction, level_count, all_outline_paths)
            
            is_correct = compare_classification(ground_truth, prediction, level_count)

            for level_index in range(level_count):
                if all(
                    ground_truth.get(level_names) == prediction.get(level_names)
                    for level_names in ['一级子类', '二级子类', '三级子类', '四级子类', '五级子类', '六级子类'][:level_index + 1]
                ):
                    results['level_correct'][level_index] += 1

            ground_path = ' > '.join(
                ground_truth.get(name, '') for name in
                ['一级子类', '二级子类', '三级子类', '四级子类', '五级子类', '六级子类'][:level_count]
            )
            candidates = [
                item.get('path') for item in
                result_data.get('retrieval', {}).get('matched_classes', [])
            ]
            results['retrieval_ranks'].append(
                candidates.index(ground_path) + 1 if ground_path in candidates else None
            )
            
            results['total'] += 1
            
            if not is_valid:
                results['invalid'] += 1
                results['errors'].append({
                    'file_name': original_file.name,
                    'ground_truth': ground_truth,
                    'prediction': prediction,
                    'error_type': '无效分类',
                    'classification': result_data.get('classification', {})
                })
            elif is_correct:
                results['correct'] += 1
            else:
                results['incorrect'] += 1
                predicted_path = ' > '.join(
                    prediction.get(name, '') for name in
                    ['一级子类', '二级子类', '三级子类', '四级子类', '五级子类', '六级子类'][:level_count]
                )
                results['confusion_pairs'][(ground_path, predicted_path)] += 1
                results['errors'].append({
                    'file_name': original_file.name,
                    'ground_truth': ground_truth,
                    'prediction': prediction,
                    'error_type': '分类错误',
                    'classification': result_data.get('classification', {})
                })
        
        except Exception as e:
            print(f"  错误: 处理 {json_file.name} 失败: {e}")
    
    if results['total'] > 0:
        results['accuracy'] = (results['correct'] / results['total']) * 100
        results['level_accuracies'] = [
            count / results['total'] * 100 for count in results['level_correct']
        ]
        ranks = results['retrieval_ranks']
        results['retrieval_metrics'] = {
            f'Recall@{k}': sum(rank is not None and rank <= k for rank in ranks) / len(ranks) * 100
            for k in (1, 3, 5, 10)
        }
        results['retrieval_metrics']['MRR'] = (
            sum(1.0 / rank for rank in ranks if rank) / len(ranks)
        )
        results['top_confusions'] = [
            {'ground_truth': pair[0], 'prediction': pair[1], 'count': count}
            for pair, count in results['confusion_pairs'].most_common(10)
        ]
    
    return results


def print_report(statistics: Dict, output_file: str = None):
    """
    打印统计报告（可同时保存到文件）
    
    Args:
        statistics: 统计结果
        output_file: 报告输出文件路径（可选）
    """
    level_count = statistics['level_count']
    level_names = ['一级子类', '二级子类', '三级子类', '四级子类', '五级子类', '六级子类']
    
    report_lines = []
    
    report_lines.append("\n" + "=" * 80)
    report_lines.append("分类准确性统计报告")
    report_lines.append("=" * 80)
    
    report_lines.append(f"\n总体统计:")
    report_lines.append(f"  分类层级: {level_count}级")
    report_lines.append(f"  参与分类样本数量: {statistics['total']}")
    report_lines.append(f"  分类正确数量: {statistics['correct']}")
    report_lines.append(f"  分类错误数量: {statistics['incorrect']}")
    report_lines.append(f"  无效分类数量: {statistics['invalid']}")
    report_lines.append(f"  准确率: {statistics['accuracy']:.2f}%")
    if statistics.get('level_accuracies'):
        report_lines.append("\n分层路径准确率:")
        for index, accuracy in enumerate(statistics['level_accuracies'], 1):
            report_lines.append(f"  前{index}级路径: {accuracy:.2f}%")
    if statistics.get('retrieval_metrics'):
        report_lines.append("\n候选检索指标:")
        for name, value in statistics['retrieval_metrics'].items():
            suffix = '%' if name.startswith('Recall') else ''
            report_lines.append(f"  {name}: {value:.2f}{suffix}")
    if statistics.get('top_confusions'):
        report_lines.append("\n高频混淆类别对:")
        for item in statistics['top_confusions']:
            report_lines.append(
                f"  {item['ground_truth']} -> {item['prediction']}: {item['count']}次"
            )
    
    if statistics['errors']:
        report_lines.append(f"\n错误分类详情:")
        report_lines.append(f"共 {len(statistics['errors'])} 个错误")
        
        for i, error in enumerate(statistics['errors'], 1):
            report_lines.append(f"\n{i}. 文件: {error['file_name']}")
            report_lines.append(f"   错误类型: {error['error_type']}")
            
            ground_parts = []
            for j in range(level_count):
                ground_parts.append(error['ground_truth'].get(level_names[j], ''))
            report_lines.append(f"   正确分类: {' > '.join(ground_parts)}")
            
            pred_parts = []
            for j in range(level_count):
                pred_parts.append(error['prediction'].get(level_names[j], ''))
            report_lines.append(f"   预测分类: {' > '.join(pred_parts)}")
            
            classification = error.get('classification', {})
            if classification.get('分类理由'):
                reason = classification['分类理由']
                report_lines.append(f"   分类理由: {reason[:100]}..." if len(reason) > 100 
                                     else f"   分类理由: {reason}")
    
    report_lines.append("\n" + "=" * 80)
    
    for line in report_lines:
        print(line)
    
    if output_file:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write('\n'.join(report_lines))
        print(f"\n评估报告已保存: {output_file}")


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='分类准确性评估脚本')
    parser.add_argument('--classification-dir', required=True, 
                       help='分类结果目录路径')
    parser.add_argument('--outline-json', required=True,
                       help='大纲JSON文件路径')
    parser.add_argument('--base-dir', default='/home/nskg/zw/Data Security',
                       help='基础目录路径（默认：当前工作目录）')
    
    args = parser.parse_args()
    
    print("=" * 80)
    print("分类准确性评估")
    print("=" * 80)
    print(f"分类结果目录: {args.classification_dir}")
    print(f"大纲JSON文件: {args.outline_json}")
    print(f"基础目录: {args.base_dir}")
    
    if not Path(args.classification_dir).exists():
        print(f"\n错误: 分类结果目录不存在 {args.classification_dir}")
        print("请先运行分类任务")
        return
    
    if not Path(args.outline_json).exists():
        print(f"\n错误: 大纲JSON文件不存在 {args.outline_json}")
        return
    
    statistics = evaluate_all(args.classification_dir, args.base_dir, args.outline_json)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_filename = f"评估报告_{timestamp}.txt"
    report_path = Path(args.classification_dir) / report_filename
    
    print_report(statistics, str(report_path))

    metrics_path = Path(args.classification_dir) / f"评估指标_{timestamp}.json"
    machine_readable = {
        key: value for key, value in statistics.items()
        if key not in {'confusion_pairs'}
    }
    metrics_path.write_text(
        json.dumps(machine_readable, ensure_ascii=False, indent=2), encoding='utf-8'
    )
    print(f"评估指标JSON已保存: {metrics_path}")


if __name__ == '__main__':
    main()
