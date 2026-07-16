#!/usr/bin/env python3
"""批量分类脚本 - 递归处理所有txt文件"""
import subprocess
import sys
from pathlib import Path
from datetime import datetime


def batch_classify(input_dir: str, output_dir: str, outline_txt: str, 
                   outline_json: str, method: str = 'key-extraction',
                   use_matching: bool = False):
    """
    批量分类所有txt文件
    
    Args:
        input_dir: 输入目录
        output_dir: 输出目录
        outline_txt: 大纲txt文件
        outline_json: 大纲JSON文件
        method: 分类方法
        use_matching: 是否启用智能匹配
    """
    input_path = Path(input_dir)
    
    # 递归查找所有txt文件
    txt_files = sorted(input_path.rglob('*.txt'))
    
    print("=" * 80)
    print("批量分类任务")
    print("=" * 80)
    print(f"输入目录: {input_dir}")
    print(f"输出目录: {output_dir}")
    print(f"大纲文件: {outline_txt}")
    print(f"大纲JSON: {outline_json}")
    print(f"分类方法: {method}")
    print(f"智能匹配: {'启用' if use_matching else '禁用'}")
    print(f"找到文件: {len(txt_files)} 个")
    print("=" * 80)
    
    if not txt_files:
        print("错误: 未找到任何txt文件")
        return
    
    # 开始时间
    start_time = datetime.now()
    
    success_count = 0
    fail_count = 0
    
    for i, txt_file in enumerate(txt_files, 1):
        print(f"\n[{i}/{len(txt_files)}] 处理: {txt_file.name}")
        
        # 构建命令
        cmd = [
            'python3', 'classify.py',
            str(txt_file),
            '--outline', outline_txt,
            '--outline-json', outline_json,
            '--method', method,
            '--output', output_dir
        ]
        
        # 如果启用智能匹配，添加参数
        if use_matching:
            cmd.append('--use-matching')
        
        try:
            # 运行分类
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120,
                cwd=Path(__file__).parent
            )
            
            if result.returncode == 0:
                success_count += 1
                print(f"  ✓ 成功")
            else:
                fail_count += 1
                print(f"  ✗ 失败: {result.stderr[:100]}")
        
        except subprocess.TimeoutExpired:
            fail_count += 1
            print(f"  ✗ 超时")
        
        except Exception as e:
            fail_count += 1
            print(f"  ✗ 异常: {e}")
        
        # 每10个文件打印一次进度
        if i % 10 == 0:
            elapsed = (datetime.now() - start_time).total_seconds()
            avg_time = elapsed / i
            remaining = (len(txt_files) - i) * avg_time
            print(f"\n  进度: {i}/{len(txt_files)} ({i/len(txt_files)*100:.1f}%)")
            print(f"  成功: {success_count}, 失败: {fail_count}")
            print(f"  已用时: {elapsed:.1f}秒")
            print(f"  预计剩余: {remaining:.1f}秒\n")
    
    # 总结
    elapsed = (datetime.now() - start_time).total_seconds()
    
    print("\n" + "=" * 80)
    print("批量分类完成")
    print("=" * 80)
    print(f"总文件数: {len(txt_files)}")
    print(f"成功数量: {success_count}")
    print(f"失败数量: {fail_count}")
    print(f"成功率: {success_count/len(txt_files)*100:.2f}%")
    print(f"总耗时: {elapsed:.1f}秒")
    print(f"平均耗时: {elapsed/len(txt_files):.2f}秒/文件")
    print("=" * 80)


def main():
    """主函数"""
    input_dir = '提取文本/工业互联网行业'
    output_dir = 'results_industry_qwen_full_key_extraction'
    outline_txt = 'parsed_outlines/outline_template_industry.txt'
    outline_json = 'parsed_outlines/outline_template_industry_structured.json'
    
    batch_classify(input_dir, output_dir, outline_txt, outline_json, 
                   method='key-extraction',
                   use_matching=True)


if __name__ == '__main__':
    main()
