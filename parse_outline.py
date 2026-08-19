"""解析行业分类分级大纲Excel文件 - 支持批量处理"""
import xml.etree.ElementTree as ET
import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List


def normalize_class_path(parts: List[str]) -> str:
    """规范化分类路径，确保同一路径始终生成相同ID。"""
    return ' > '.join(' '.join(str(part).strip().split()) for part in parts if str(part).strip())


def generate_category_id(parts: List[str]) -> str:
    """根据完整末级路径生成稳定、与Excel行顺序无关的分类ID。"""
    normalized_path = normalize_class_path(parts)
    digest = hashlib.sha256(normalized_path.encode('utf-8')).hexdigest()[:12].upper()
    return f'CAT-{digest}'


def parse_xlsx(xlsx_path: str) -> list:
    """使用openpyxl解析活动工作表，兼容inline string、公式结果和合并单元格。"""
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter

    workbook = load_workbook(xlsx_path, data_only=True)
    sheet = workbook.active
    merged_values = {}
    for merged_range in sheet.merged_cells.ranges:
        value = sheet.cell(merged_range.min_row, merged_range.min_col).value
        for row in range(merged_range.min_row, merged_range.max_row + 1):
            for col in range(merged_range.min_col, merged_range.max_col + 1):
                merged_values[(row, col)] = value

    rows_data = []
    for row in range(1, sheet.max_row + 1):
        cells = {}
        for col in range(1, sheet.max_column + 1):
            value = merged_values.get((row, col), sheet.cell(row, col).value)
            cells[get_column_letter(col)] = '' if value is None else str(value).strip()
        rows_data.append((row, cells))
    workbook.close()
    return rows_data


def parse_header(rows_data: list) -> tuple:
    """查找表头行并解析，返回(字段名到列字母的映射, 表头行号, 数据起始行号)"""
    for row_num, cells in rows_data:
        for value in cells.values():
            if '一级子类' in value:
                column_map = {}
                for col_letter, val in cells.items():
                    clean_name = val.replace('*', '').strip()
                    column_map[clean_name] = col_letter
                # 后续由提取逻辑识别并跳过说明/示例行，不依赖固定模板偏移。
                data_start_row = row_num + 1
                return column_map, row_num, data_start_row
    
    return {}, 0, 7


def detect_class_levels(column_map: Dict[str, str]) -> List[str]:
    """检测存在的分类级别，返回级别名称列表"""
    levels = []
    chinese_nums = ['一', '二', '三', '四', '五', '六']
    for num in chinese_nums:
        level_name = f'{num}级子类'
        if level_name in column_map:
            levels.append(level_name)
    return levels


def extract_classification_data(rows_data: list, column_map: Dict[str, str], data_start_row: int) -> list:
    """从解析的数据中提取分类信息（动态适配不同层级）"""
    classifications = []
    levels = detect_class_levels(column_map)
    
    if not levels:
        print("警告: 未检测到分类级别")
        return classifications
    
    data_items_col = column_map.get('对应数据', '')
    data_level_col = column_map.get('数据分级', '') or column_map.get('安全级别', '')
    sensitive_level_col = column_map.get('敏感分级', '')
    important_data_col = column_map.get('重要数据', '')
    config_col = column_map.get('配置项', '')
    last_level_values = {level: '' for level in levels}
    
    for row_num, cells in rows_data:
        if row_num < data_start_row:
            continue
        marker = cells.get(config_col, '').strip() if config_col else ''
        if marker.startswith(('说明', '示例')):
            continue
        relevant_columns = [column_map.get(level, '') for level in levels]
        relevant_columns += [data_items_col, data_level_col, sensitive_level_col, important_data_col]
        if not any(cells.get(col, '').strip() for col in relevant_columns if col):
            continue
        
        classification = {}
        
        for level_index, level in enumerate(levels):
            col = column_map.get(level, '')
            raw_value = cells.get(col, '').strip()
            if raw_value:
                last_level_values[level] = raw_value
                for lower_level in levels[level_index + 1:]:
                    last_level_values[lower_level] = ''
            classification[level] = raw_value or last_level_values[level]
        
        if not classification.get(levels[0]) or not classification.get(levels[-1]):
            continue
        
        if data_items_col:
            classification['对应数据'] = cells.get(data_items_col, '').strip()
        if data_level_col:
            classification['数据分级'] = cells.get(data_level_col, '').strip()
        if sensitive_level_col:
            classification['敏感分级'] = cells.get(sensitive_level_col, '').strip()
        if important_data_col:
            classification['重要数据'] = cells.get(important_data_col, '').strip()
        
        classifications.append(classification)
    
    return classifications


def build_outline_text(classifications: list, levels: List[str], industry_name: str = "行业") -> str:
    """构建供模型理解的文本格式大纲（动态适配不同层级）"""
    lines = [f"# {industry_name}数据分类分级大纲\n"]
    
    if not classifications or not levels:
        return '\n'.join(lines)
    
    level_map = {}
    for i, level in enumerate(levels):
        level_map[level] = i
    
    def get_item_level(item, level_idx):
        if level_idx < len(levels):
            return item.get(levels[level_idx], '')
        return ''
    
    hierarchy = {}
    
    for item in classifications:
        current = hierarchy
        for i, level in enumerate(levels):
            val = item.get(level, '')
            if not val:
                break
            if val not in current:
                current[val] = {}
            current = current[val]
    
    level_marks = {
        0: ('## ', ''),
        1: ('  ### ', ''),
        2: ('    #### ', ''),
        3: ('      ##### ', ''),
        4: ('        ###### ', ''),
        5: ('          ####### ', '')
    }
    
    def build_text_recursive(node, level_idx, path):
        if level_idx >= len(levels):
            return
        
        level_name = levels[level_idx]
        prefix, _ = level_marks.get(level_idx, ('', ''))
        
        for name in sorted(node.keys()):
            level_num = level_idx + 1
            chinese_num = ['一', '二', '三', '四', '五', '六'][level_idx]
            lines.append(f"{prefix}{chinese_num}级子类：{name}")
            
            child_node = node[name]
            
            if not child_node:
                for item in classifications:
                    match = True
                    for i in range(level_idx + 1):
                        if item.get(levels[i], '') != path.get(i, '') if i < level_idx else item.get(levels[i], '') != name:
                            match = False
                            break
                    
                    if match:
                        indent = '  ' * (level_idx + 1)
                        path_parts = [item.get(level, '') for level in levels if item.get(level, '')]
                        lines.append(f"{indent}分类ID：{generate_category_id(path_parts)}")
                        
                        if item.get('对应数据'):
                            data = item['对应数据']
                            data_preview = data[:100] if len(data) > 100 else data
                            if len(data) > 100:
                                data_preview += "..."
                            lines.append(f"{indent}对应数据：{data_preview}")
                        
                        if item.get('数据分级'):
                            lines.append(f"{indent}数据分级：{item['数据分级']}")
                        
                        if item.get('敏感分级'):
                            lines.append(f"{indent}敏感分级：{item['敏感分级']}")
                        
                        if item.get('重要数据'):
                            lines.append(f"{indent}重要数据：{item['重要数据']}")
                        break
                lines.append("")
            else:
                new_path = path.copy()
                new_path[level_idx] = name
                build_text_recursive(child_node, level_idx + 1, new_path)
    
    build_text_recursive(hierarchy, 0, {})
    
    return '\n'.join(lines)


def build_structured_data(classifications: list, levels: List[str]) -> dict:
    """构建结构化JSON数据（用于匹配引擎，动态适配不同层级）"""
    structured_data = {}
    
    if not classifications or not levels:
        return structured_data
    
    for item in classifications:
        parts = []
        for level in levels:
            val = item.get(level, '')
            if val:
                parts.append(val)
        
        if not parts:
            continue
        
        class_path = normalize_class_path(parts)
        
        entry = {}
        entry['分类ID'] = generate_category_id(parts)
        for level in levels:
            entry[level] = item.get(level, '')
        
        if item.get('对应数据'):
            entry['对应数据'] = item['对应数据']
        if item.get('数据分级'):
            entry['数据分级'] = item['数据分级']
        if item.get('敏感分级'):
            entry['敏感分级'] = item['敏感分级']
        if item.get('重要数据'):
            entry['重要数据'] = item['重要数据']
        
        structured_data[class_path] = entry

    # 从大纲自动构建轻量标签画像，供候选重排使用。这一过程不调用模型。
    term_documents = Counter()
    category_terms = {}
    for class_path, entry in structured_data.items():
        terms = set(part.strip() for part in class_path.split(' > ') if len(part.strip()) >= 2)
        terms.update(
            value.strip() for value in re.split(r'[、,，;；/\n]+', entry.get('对应数据', ''))
            if len(value.strip()) >= 2
        )
        category_terms[class_path] = terms
        term_documents.update(terms)

    total_categories = max(1, len(structured_data))
    for class_path, entry in structured_data.items():
        terms = category_terms[class_path]
        distinctive = sorted(
            terms,
            key=lambda term: (term_documents[term] / total_categories, -len(term), term)
        )
        entry['检索画像'] = {
            '核心术语': sorted(terms, key=lambda term: (-len(term), term)),
            '区分术语': distinctive[:12],
            '业务对象': [
                value.strip() for value in re.split(r'[、,，;；/\n]+', entry.get('对应数据', ''))
                if len(value.strip()) >= 2
            ],
        }

    category_ids = [entry['分类ID'] for entry in structured_data.values()]
    if len(category_ids) != len(set(category_ids)):
        raise ValueError('分类ID发生冲突，请增加ID哈希长度')
    
    return structured_data


def process_single_outline(xlsx_path: Path, output_dir: Path) -> Dict:
    """
    处理单个大纲文件
    
    Args:
        xlsx_path: 输入xlsx文件路径
        output_dir: 输出目录
        
    Returns:
        处理结果统计信息
    """
    print(f"\n{'='*80}")
    print(f"处理文件: {xlsx_path.name}")
    print(f"{'='*80}")
    
    try:
        rows_data = parse_xlsx(str(xlsx_path))
        print(f"  读取到 {len(rows_data)} 行数据")
        
        column_map, header_row, data_start_row = parse_header(rows_data)
        levels = detect_class_levels(column_map)
        print(f"  表头行: {header_row}, 数据起始行: {data_start_row}")
        print(f"  检测到分类级别: {len(levels)} 级 ({', '.join(levels)})")
        
        classifications = extract_classification_data(rows_data, column_map, data_start_row)
        print(f"  提取到 {len(classifications)} 条分类记录")
        
        industry_name = xlsx_path.stem.replace('outline_template_', '').replace('_', '')
        
        outline_text = build_outline_text(classifications, levels, industry_name)
        structured_data = build_structured_data(classifications, levels)
        
        base_name = xlsx_path.stem
        txt_output = output_dir / f"{base_name}.txt"
        json_output = output_dir / f"{base_name}_structured.json"
        
        with open(txt_output, 'w', encoding='utf-8') as f:
            f.write(outline_text)
        
        with open(json_output, 'w', encoding='utf-8') as f:
            json.dump(structured_data, f, ensure_ascii=False, indent=2)
        
        keywords_count = sum(
            len(info['对应数据'].split('、')) if info.get('对应数据') else 0
            for info in structured_data.values()
        )
        
        print(f"  ✓ 分类总数: {len(structured_data)}")
        print(f"  ✓ 关键词总数: {keywords_count}")
        print(f"  ✓ 输出文件:")
        print(f"    - {txt_output.name}")
        print(f"    - {json_output.name}")
        
        return {
            'file': xlsx_path.name,
            'success': True,
            'classifications': len(structured_data),
            'keywords': keywords_count,
            'levels': len(levels)
        }
    
    except Exception as e:
        print(f"  ✗ 处理失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return {
            'file': xlsx_path.name,
            'success': False,
            'error': str(e),
            'classifications': 0,
            'keywords': 0
        }


def main():
    parser = argparse.ArgumentParser(
        description='解析行业分类分级大纲 - 支持批量处理',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 处理单个文件
  python3 parse_outline.py --input outline.xlsx --output-dir parsed/
  
  # 批量处理目录
  python3 parse_outline.py --input outline_document/ --output-dir parsed_outlines/
"""
    )
    
    parser.add_argument(
        '--input',
        default='outline_template_finance.xlsx',
        help='输入xlsx文件或目录路径（默认：outline_template_finance.xlsx）'
    )
    
    parser.add_argument(
        '--output-dir',
        default='.',
        help='输出目录路径（默认：当前目录）'
    )
    
    parser.add_argument(
        '--pattern',
        default='*.xlsx',
        help='文件匹配模式（默认：*.xlsx）'
    )
    
    args = parser.parse_args()
    
    input_path = Path(args.input)
    output_dir = Path(args.output_dir)
    
    # 创建输出目录
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print("=" * 80)
    print("行业分类分级大纲批量解析工具")
    print("=" * 80)
    print(f"输入路径: {input_path}")
    print(f"输出目录: {output_dir}")
    
    # 判断是文件还是目录
    if input_path.is_file():
        # 处理单个文件
        print(f"\n模式: 单文件处理")
        results = [process_single_outline(input_path, output_dir)]
    
    elif input_path.is_dir():
        # 批量处理目录
        xlsx_files = sorted(input_path.glob(args.pattern))
        
        if not xlsx_files:
            print(f"\n错误: 在 {input_path} 中未找到匹配 {args.pattern} 的文件")
            sys.exit(1)
        
        print(f"\n模式: 批量处理")
        print(f"找到 {len(xlsx_files)} 个xlsx文件")
        
        results = []
        for i, xlsx_file in enumerate(xlsx_files, 1):
            print(f"\n[{i}/{len(xlsx_files)}] ", end='')
            result = process_single_outline(xlsx_file, output_dir)
            results.append(result)
    
    else:
        print(f"\n错误: 路径不存在 {input_path}")
        sys.exit(1)
    
    # 总结报告
    print("\n" + "=" * 80)
    print("处理完成")
    print("=" * 80)
    
    success_count = sum(1 for r in results if r['success'])
    fail_count = len(results) - success_count
    
    print(f"\n处理结果:")
    print(f"  ✓ 成功: {success_count} 个文件")
    if fail_count > 0:
        print(f"  ✗ 失败: {fail_count} 个文件")
    
    total_classifications = sum(r['classifications'] for r in results)
    total_keywords = sum(r['keywords'] for r in results)
    
    print(f"\n统计数据:")
    print(f"  总分类数: {total_classifications}")
    print(f"  总关键词数: {total_keywords}")
    print(f"  输出目录: {output_dir.absolute()}")
    
    # 列出生成的文件
    output_files = list(output_dir.glob('*.txt')) + list(output_dir.glob('*.json'))
    print(f"\n生成文件数: {len(output_files)} 个")
    print(f"  - txt文件: {len(list(output_dir.glob('*.txt')))} 个")
    print(f"  - json文件: {len(list(output_dir.glob('*.json')))} 个")
    
    print("\n" + "=" * 80)


if __name__ == '__main__':
    main()
