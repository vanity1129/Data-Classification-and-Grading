"""使用LLM对文档进行分类分级 - 支持三种处理方式"""
import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from classification_engine import ClassificationEngine
from text_processor import (
    AdaptiveClassificationProcessor, KeyExtractionProcessor,
    SegmentedProcessor, TruncateProcessor,
)
from outline_matcher import OutlineMatcher
from utils import PerformanceTracker
from config_loader import load_config


def load_outline(outline_path: str = 'outline.txt') -> str:
    """加载大纲文本"""
    with open(outline_path, 'r', encoding='utf-8') as f:
        return f.read()


def load_outline_matcher(outline_json_path: str = 'outline_structured.json',
                         retrieval_config_path: str = None):
    """加载大纲匹配器"""
    try:
        return OutlineMatcher.from_json_file(outline_json_path, retrieval_config_path)
    except FileNotFoundError:
        print(f"警告: 未找到结构化大纲文件 {outline_json_path}")
        print("请先运行: python3 parse_outline.py")
        return None


def detect_levels_from_outline(outline_json_path: str = 'outline_structured.json') -> list:
    """从大纲JSON文件中检测层级结构"""
    try:
        import json
        with open(outline_json_path, 'r', encoding='utf-8') as f:
            outline_data = json.load(f)
        
        if not outline_data:
            print(f"警告: 大纲文件 {outline_json_path} 为空")
            return None
        
        from classification_engine import ClassificationEngine
        levels = ClassificationEngine.detect_outline_levels(outline_data)
        
        print(f"检测到大纲层级: {len(levels)} 级 ({', '.join(levels)})")
        return levels
    
    except FileNotFoundError:
        print(f"警告: 未找到结构化大纲文件 {outline_json_path}")
        print("请先运行: python3 parse_outline.py")
        return None
    except Exception as e:
        print(f"警告: 检测大纲层级失败: {str(e)}")
        return None


def load_document_text(doc_path: str) -> tuple:
    """加载文档文本，返回（文件名，文本内容）"""
    with open(doc_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    # 尝试从文件中提取文件名
    file_name = None
    for line in lines:
        if line.startswith('文件名:'):
            file_name = line.split(':', 1)[1].strip()
            break
    
    # 如果文件中没有"文件名:"这一行，使用文件本身的名称
    if not file_name:
        file_name = Path(doc_path).stem
    
    text_start = 0
    for i, line in enumerate(lines):
        if '=' * 20 in line:
            text_start = i + 2
            break
    
    text = ''.join(lines[text_start:])
    
    return file_name, text


def process_single_document(doc_path: Path, args, engine: ClassificationEngine, 
                           outline: str, use_lda: bool = False, 
                           lda_model_path: str = None) -> dict:
    """处理单个文档"""
    file_name, doc_text = load_document_text(str(doc_path))
    
    print(f"\n正在分类: {file_name}")
    print(f"  文档长度: {len(doc_text)} 字符")
    
    performance = PerformanceTracker()
    performance.start()
    
    if args.method == 'adaptive':
        processor = AdaptiveClassificationProcessor(
            max_chars=args.max_chars,
            outline_json_path=args.outline_json,
            short_threshold=args.short_threshold,
            medium_threshold=args.medium_threshold,
            evidence_sentences=args.evidence_sentences
        )
        print(f"  处理方式: 自适应分类导向处理（最大{args.max_chars}字符）")
        processed = processor.process(doc_text)
        processed_text = processed['text']
        retrieval_fields = dict(processed.get('retrieval_fields', {}))
        retrieval_fields['filename'] = file_name
        print(f"  自适应模式: {processed['adaptive_mode']}，证据数: {processed['evidence_count']}")
        print(f"  处理后长度: {len(processed_text)} 字符")
        result = engine.classify_with_matching(
            processed_text, outline,
            use_matching=args.use_matching,
            max_matched_classes=args.max_matched_classes,
            document_fields=retrieval_fields
        )
        performance.record_api_call(result.get('token_usage', {}))
        full_result = build_result_structure(
            file_name, doc_path, doc_text, processed_text,
            args.method, result, performance
        )
        full_result['preprocessing'] = {
            'adaptive_mode': processed['adaptive_mode'],
            'evidence_count': processed['evidence_count'],
            'truncated': processed['truncated']
        }

    elif args.method == 'truncate':
        processor = TruncateProcessor(max_chars=args.max_chars)
        print(f"  处理方式: 截断处理（最大{args.max_chars}字符）")
        
        processed = processor.process(doc_text)
        processed_text = processed['text']
        print(f"  处理后长度: {len(processed_text)} 字符")
        
        result = engine.classify_with_matching(
            processed_text, outline, 
            use_matching=args.use_matching,
            max_matched_classes=args.max_matched_classes
        )
        performance.record_api_call(result.get('token_usage', {}))
        
        full_result = build_result_structure(
            file_name, doc_path, doc_text, processed_text,
            args.method, result, performance
        )
    
    elif args.method == 'key-extraction':
        processor = KeyExtractionProcessor(
            max_chars=args.max_chars,
            outline_json_path=args.outline_json,
            use_lda=use_lda,
            lda_model_path=lda_model_path
        )
        print(f"  处理方式: 关键信息提取（最大{args.max_chars}字符）")
        if use_lda:
            print(f"  关键词提取: LDA主题模型（{lda_model_path}）")
        else:
            print(f"  关键词提取: 高频词统计")
        
        processed = processor.process(doc_text)
        processed_text = processed['text']
        print(f"  处理后长度: {len(processed_text)} 字符")
        
        result = engine.classify_with_matching(
            processed_text, outline,
            use_matching=args.use_matching,
            max_matched_classes=args.max_matched_classes
        )
        performance.record_api_call(result.get('token_usage', {}))
        
        full_result = build_result_structure(
            file_name, doc_path, doc_text, processed_text,
            args.method, result, performance
        )
    
    elif args.method == 'segmented':
        processor = SegmentedProcessor(
            segment_size=args.segment_size,
            overlap=args.overlap,
            max_segments=args.max_segments,
            outline_json_path=args.outline_json
        )
        print(f"  处理方式: 分段处理（段大小{args.segment_size}，重叠{args.overlap}，最大{args.max_segments}段）")
        
        processed = processor.process(doc_text)
        segments = processed['segments']
        
        if processed.get('fallback'):
            print(f"  {processed['fallback_reason']}")
            processed_text = segments[0]['text']
            print(f"  处理后长度: {len(processed_text)} 字符")
            
            result = engine.classify_with_matching(
                processed_text, outline,
                use_matching=args.use_matching,
                max_matched_classes=args.max_matched_classes
            )
            performance.record_api_call(result.get('token_usage', {}))
            
            full_result = build_result_structure(
                file_name, doc_path, doc_text, processed_text,
                'adaptive (segmented fallback)', result, performance
            )
            full_result['fallback'] = True
            full_result['fallback_reason'] = processed['fallback_reason']
        else:
            print(f"  分段数量: {len(segments)}")
            result = engine.classify_aggregated_segments(
                segments, outline,
                max_matched_classes=args.max_matched_classes,
                max_evidence_chars=args.max_chars
            )
            performance.record_api_call(result.get('token_usage', {}))
            aggregated_text = '\n\n'.join(segment['text'] for segment in segments)[:args.max_chars]
            full_result = build_result_structure(
                file_name, doc_path, doc_text, aggregated_text,
                'segmented-evidence-aggregation', result, performance
            )
            full_result['segment_details'] = {
                'total_segments': len(segments),
                'aggregation': 'local_candidate_and_evidence',
                'model_calls': 1
            }
    
    performance.stop()
    full_result['performance'] = performance.get_stats()
    
    return full_result


def build_result_structure(file_name: str, doc_path: Path, doc_text: str, 
                          processed_text: str, method: str, 
                          result: dict, performance: PerformanceTracker) -> dict:
    """构建结果结构"""
    full_result = {
        'success': result['success'],
        'file_name': file_name,
        'document_info': {
            'file_path': str(doc_path),
            'original_length': len(doc_text),
            'processed_length': len(processed_text)
        },
        'processing_method': method,
        'performance': performance.get_stats(),
        'finish_reason': result.get('finish_reason'),
        'attempts': result.get('attempts', []),
        'retrieval': {
            'used': result.get('use_matching', False),
            'outline_length': result.get('outline_length'),
            'matched_classes': result.get('matched_classes', [])
        }
    }
    
    if result['success']:
        full_result['classification'] = result['classification']
        if result['classification'].get('分类理由'):
            pass
        else:
            full_result['classification']['分类理由'] = ''
    else:
        full_result['error'] = result.get('error')
        if result.get('raw_response'):
            full_result['raw_response'] = result['raw_response']
    
    return full_result


def build_segmented_result_structure(file_name: str, doc_path: Path, doc_text: str,
                                    segments: list, args, merged: dict,
                                    segment_results: list, performance: PerformanceTracker) -> dict:
    """构建分段处理结果结构"""
    full_result = {
        'success': merged['success'],
        'file_name': file_name,
        'document_info': {
            'file_path': str(doc_path),
            'original_length': len(doc_text),
            'segment_count': len(segments)
        },
        'processing_method': 'segmented',
        'performance': performance.get_stats()
    }
    
    if merged['success']:
        full_result['classification'] = merged['primary_classification']
        full_result['segment_details'] = {
            'total_segments': merged['total_segments'],
            'successful_segments': merged['successful_segments'],
            'confidence_score': merged['confidence_score'],
            'merge_strategy': args.merge_strategy
        }
        
        if args.output_format == 'detailed':
            full_result['classification_distribution'] = merged['distribution']
    else:
        full_result['error'] = merged.get('error')
    
    return full_result


def save_result(result: dict, output_dir: str = 'results'):
    """保存分类结果到JSON文件"""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    file_name = Path(result.get('file_name', 'unknown')).stem
    output_file = output_path / f"{file_name}_分类结果.json"
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    print(f"  结果已保存: {output_file}")
    return str(output_file)


def main():
    parser = argparse.ArgumentParser(description='文档分类分级系统 - 支持三种处理方式')
    
    parser.add_argument('input', nargs='?', default='extracted_texts',
                       help='输入文件或目录路径（默认：extracted_texts）')
    
    # 配置相关参数
    parser.add_argument('--config', default='config.yaml',
                       help='配置文件路径（默认：config.yaml）')
    parser.add_argument('--api-url', help='API URL（覆盖配置文件）')
    parser.add_argument('--api-key', help='API Key（覆盖配置文件）')
    parser.add_argument('--model', help='模型名称（覆盖配置文件）')
    parser.add_argument('--max-tokens', type=int, help='最大Token数（覆盖配置文件）')
    parser.add_argument('--max-retries', type=int, default=1,
                       help='无效JSON、非法分类ID或截断时的重试次数（默认：1）')
    parser.add_argument('--workers', type=int, default=1,
                       help='并发处理文件数（默认：1；批量任务建议2-4）')
    parser.add_argument('--resume', action='store_true',
                       help='结果文件已存在时跳过，用于安全续跑')
    
    parser.add_argument('--outline', default='outline.txt',
                       help='大纲文件路径（默认：outline.txt）')
    parser.add_argument('--output', default='results',
                       help='输出目录路径（默认：results）')
    
    parser.add_argument('--method',
                       choices=['adaptive', 'truncate', 'key-extraction', 'segmented'],
                       default='adaptive',
                       help='文本处理方式（默认：adaptive）')
    
    parser.add_argument('--max-chars', type=int, default=15000,
                       help='最大字符数（方式1和2使用，默认：15000）')
    parser.add_argument('--short-threshold', type=int, default=6000,
                       help='自适应模式短文档全文阈值（默认：6000字符）')
    parser.add_argument('--medium-threshold', type=int, default=30000,
                       help='自适应模式中等文档阈值（默认：30000字符）')
    parser.add_argument('--evidence-sentences', type=int, default=36,
                       help='自适应模式最多选择的高分证据句数（默认：36）')
    
    parser.add_argument('--segment-size', type=int, default=5000,
                       help='段落大小（方式3使用，默认：5000）')
    parser.add_argument('--overlap', type=int, default=500,
                       help='段落重叠字符数（方式3使用，默认：500）')
    parser.add_argument('--max-segments', type=int, default=10,
                       help='最大段落数，超过自动切换为关键信息提取（默认：10）')
    parser.add_argument('--merge-strategy',
                       choices=['simple', 'weighted'],
                       default='weighted',
                       help='合并策略（方式3使用，默认：weighted）')
    
    parser.add_argument('--output-format',
                       choices=['simple', 'detailed'],
                       default='simple',
                       help='输出格式（默认：simple）')
    
    parser.add_argument('--use-matching',
                       action='store_true',
                       default=False,
                       help='启用基于对应数据的智能匹配（推荐）')
    
    parser.add_argument('--max-matched-classes',
                       type=int,
                       default=20,
                       help='最大匹配分类数（默认：20）')
    
    parser.add_argument('--outline-json',
                       default='outline_structured.json',
                       help='结构化大纲JSON文件路径（默认：outline_structured.json）')
    parser.add_argument('--retrieval-config', default='retrieval_terms.yaml',
                       help='检索权重、同义词和类别区分规则配置')
    
    # 关键词提取相关参数
    parser.add_argument('--keyword-method',
                       choices=['freq', 'lda'],
                       help='关键词提取方法：freq（高频词）或 lda（主题模型），覆盖配置文件')
    parser.add_argument('--lda-model',
                       help='LDA模型路径（仅当keyword-method=lda时使用）')
    parser.add_argument('--top-k-topics',
                       type=int,
                       default=3,
                       help='选择前K个主题（仅当keyword-method=lda时使用，默认：3）')
    
    args = parser.parse_args()
    
    # 加载配置
    config = load_config(args.config)
    
    # 从配置或命令行参数获取值（命令行优先）
    api_url = args.api_url if args.api_url else config['api_url']
    api_key = args.api_key if args.api_key else config['api_key']
    model = args.model if args.model else config['model']
    max_tokens = args.max_tokens if args.max_tokens else config.get('max_tokens', 4096)
    
    # 关键词提取配置（命令行优先）
    lda_config = config.get('keyword_extraction', {})
    
    # 确定关键词提取方法
    if args.keyword_method:
        # 命令行指定
        keyword_method = args.keyword_method
        use_lda = (keyword_method == 'lda')
    else:
        # 使用配置文件
        keyword_method = lda_config.get('method', 'freq')
        use_lda = (keyword_method == 'lda')
    
    # 确定LDA模型路径
    if args.lda_model:
        lda_model_path = args.lda_model
    else:
        lda_model_path = lda_config.get('lda_model_path', 'models/industry_lda.model')
    
    # 确定主题数
    if args.top_k_topics:
        top_k_topics = args.top_k_topics
    else:
        top_k_topics = lda_config.get('top_k_topics', 3)
    
    print("=" * 80)
    print("文档分类分级系统")
    print("=" * 80)
    print(f"模型: {model}")
    print(f"处理方式: {args.method}")
    print(f"智能匹配: {'启用' if args.use_matching else '禁用'}")
    print(f"大纲: {args.outline}")
    print(f"输入: {args.input}")
    print(f"输出: {args.output}")
    
    if args.method == 'adaptive':
        print(f"最大字符: {args.max_chars}")
        print(f"自适应阈值: 短文档≤{args.short_threshold}, 中等文档≤{args.medium_threshold}")
    elif args.method == 'truncate':
        print(f"最大字符: {args.max_chars}")
    elif args.method == 'key-extraction':
        print(f"最大字符: {args.max_chars}")
        # 显示关键词提取方法
        print(f"关键词提取方法: {keyword_method}")
        if use_lda:
            print(f"  LDA模型: {lda_model_path}")
            print(f"  主题数: {top_k_topics}")
    elif args.method == 'segmented':
        print(f"段大小: {args.segment_size}, 重叠: {args.overlap}, 最大段数: {args.max_segments}")
        print(f"合并策略: {args.merge_strategy}")
    
    print("=" * 80)
    
    outline = load_outline(args.outline)
    print(f"\n大纲加载完成: {len(outline)} 字符")
    
    # 即使禁用候选筛选，也必须加载结构化大纲以校验ID并可靠回填路径/分级。
    outline_matcher = load_outline_matcher(args.outline_json, args.retrieval_config)
    if outline_matcher:
        stats = outline_matcher.get_statistics()
        print(f"结构化大纲初始化完成:")
        print(f"  分类总数: {stats['total_classes']}")
        print(f"  关键词总数: {stats['total_keywords']}")
        if 'CAT-' not in outline:
            outline = outline_matcher.build_full_outline()
            print("  已从旧版结构化大纲动态生成带分类ID的完整大纲")
    else:
        print("错误: 分类ID模式必须提供有效的 --outline-json", file=sys.stderr)
        sys.exit(1)
    
    outline_levels = detect_levels_from_outline(args.outline_json)
    
    engine = ClassificationEngine(
        api_url, api_key, model, max_tokens,
        outline_matcher=outline_matcher,
        outline_levels=outline_levels,
        request_options=config.get('request_options', {}),
        retry_request_options=config.get('retry_request_options', {}),
        max_retries=args.max_retries
    )
    
    input_path = Path(args.input)
    
    if input_path.is_file():
        results = [process_single_document(input_path, args, engine, outline, use_lda, lda_model_path)]
        save_result(results[0], args.output)
    
    elif input_path.is_dir():
        results = []
        txt_files = sorted(input_path.rglob('*.txt'))
        if args.resume:
            output_path = Path(args.output)
            pending_files = []
            for txt_file in txt_files:
                expected = output_path / f'{txt_file.stem}_分类结果.json'
                if expected.exists():
                    try:
                        existing = json.loads(expected.read_text(encoding='utf-8'))
                        if existing.get('success'):
                            results.append(existing)
                            continue
                    except (OSError, json.JSONDecodeError):
                        pass
                pending_files.append(txt_file)
            print(f"续跑模式: 跳过 {len(txt_files) - len(pending_files)} 个成功结果")
            txt_files = pending_files
        
        print(f"\n找到 {len(txt_files)} 个文本文件")
        workers = max(1, args.workers)

        def process_and_save(txt_file):
            result = process_single_document(txt_file, args, engine, outline, use_lda, lda_model_path)
            save_result(result, args.output)
            return result

        if workers == 1:
            for txt_file in txt_files:
                results.append(process_and_save(txt_file))
        else:
            print(f"并发处理: {workers} workers")
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = {executor.submit(process_and_save, path): path for path in txt_files}
                for future in as_completed(futures):
                    try:
                        results.append(future.result())
                    except Exception as exc:
                        path = futures[future]
                        print(f"  ✗ 未捕获异常 {path.name}: {exc}", file=sys.stderr)
    
    else:
        print(f"错误: 路径不存在 {args.input}", file=sys.stderr)
        sys.exit(1)
    
    print("\n" + "=" * 80)
    success_count = sum(1 for r in results if r["success"])
    print(f"处理完成！成功: {success_count}/{len(results)}")
    
    if results:
        total_time = sum(r.get('performance', {}).get('processing_time', 0) for r in results)
        total_tokens = sum(r.get('performance', {}).get('total_tokens', 0) for r in results)
        total_calls = sum(r.get('performance', {}).get('api_calls', 0) for r in results)
        print(f"总时间: {total_time:.1f}秒")
        print(f"API调用: {total_calls}次")
        print(f"总Token: {total_tokens}")
    
    print("=" * 80)


if __name__ == '__main__':
    main()
