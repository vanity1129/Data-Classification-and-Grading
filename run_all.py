"""一键运行：解析用户大纲、提取多格式文件、使用单一配置模型分类。"""
import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from pipeline_cache import prepare_documents, prepare_outline, write_run_manifest
from utils import resolve_results_output


PROJECT_DIR = Path(__file__).parent


def run_command(args):
    print(f"\n执行: {' '.join(str(arg) for arg in args)}")
    result = subprocess.run(args, cwd=PROJECT_DIR)
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def main():
    parser = argparse.ArgumentParser(description='数据分类分级完整流水线')
    parser.add_argument('--outline', required=True, help='用户提供的行业分类分级大纲xlsx')
    parser.add_argument('--input', required=True, help='待分类文件或目录')
    parser.add_argument('--output', help='results 下的输出目录名；默认按时间创建')
    parser.add_argument('--work-dir', help='中间文件目录；默认按时间创建新目录')
    parser.add_argument('--cache-dir', default='pipeline_cache',
                        help='大纲解析和文本提取缓存目录（默认：pipeline_cache）')
    parser.add_argument('--no-cache', action='store_true',
                        help='忽略已有缓存，强制重新解析和提取并刷新缓存')
    parser.add_argument('--config', default='config.yaml', help='唯一模型配置文件')
    parser.add_argument('--retrieval-config', default='retrieval_terms/default.yaml',
                        help='候选检索和重排配置')
    parser.add_argument('--method', choices=['adaptive', 'truncate', 'key-extraction', 'segmented'],
                        default='adaptive')
    parser.add_argument('--max-chars', type=int, default=15000)
    parser.add_argument('--short-threshold', type=int, default=6000)
    parser.add_argument('--medium-threshold', type=int, default=30000)
    parser.add_argument('--evidence-sentences', type=int, default=36)
    parser.add_argument('--max-matched-classes', type=int, default=20)
    parser.add_argument('--max-retries', type=int, default=1)
    parser.add_argument('--workers', type=int, default=1, help='分类并发数，建议2-4')
    parser.add_argument('--resume', action='store_true', help='跳过已有成功结果，安全续跑')
    args = parser.parse_args()

    outline_path = Path(args.outline)
    input_path = Path(args.input)
    if not outline_path.is_file():
        parser.error(f'大纲不存在: {outline_path}')
    if outline_path.suffix.lower() != '.xlsx':
        parser.error('当前大纲解析器要求xlsx格式')
    if not input_path.exists():
        parser.error(f'输入不存在: {input_path}')

    run_id = datetime.now().strftime('%Y%m%d_%H%M%S')
    work_dir = Path(args.work_dir or f'pipeline_work/run_{run_id}')
    try:
        output_dir = resolve_results_output(args.output, run_id)
    except ValueError as exc:
        parser.error(str(exc))
    cache_dir = Path(args.cache_dir)
    parsed_dir = work_dir / 'parsed_outline'
    extracted_dir = work_dir / 'extracted_text'
    parsed_dir.mkdir(parents=True, exist_ok=True)
    extracted_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f'\n分类结果输出目录: {output_dir.resolve()}')

    print("\n准备行业大纲")
    outline_cache = prepare_outline(
        outline_path, parsed_dir, cache_dir, force=args.no_cache
    )
    print(f"  {'命中缓存' if outline_cache['cache_hit'] else '重新解析'}: {outline_path.name}")

    print("\n准备待分类文档")
    document_cache = prepare_documents(
        input_path, extracted_dir, cache_dir, force=args.no_cache
    )
    print(
        f"  文档总数: {document_cache['total']}，"
        f"缓存复用: {document_cache['cache_hits']}，"
        f"重新提取: {document_cache['cache_misses']}"
    )
    write_run_manifest(
        work_dir, outline_cache, document_cache, cache_dir, args.no_cache
    )

    outline_txt = parsed_dir / f'{outline_path.stem}.txt'
    outline_json = parsed_dir / f'{outline_path.stem}_structured.json'
    classify_input = extracted_dir if input_path.is_dir() else extracted_dir / f'{input_path.stem}.txt'
    classify_command = [
        sys.executable, 'classify.py', str(classify_input),
        '--config', args.config,
        '--outline', str(outline_txt),
        '--outline-json', str(outline_json),
        '--retrieval-config', args.retrieval_config,
        '--method', args.method,
        '--max-chars', str(args.max_chars),
        '--short-threshold', str(args.short_threshold),
        '--medium-threshold', str(args.medium_threshold),
        '--evidence-sentences', str(args.evidence_sentences),
        '--use-matching',
        '--max-matched-classes', str(args.max_matched_classes),
        '--max-retries', str(args.max_retries),
        '--workers', str(max(1, args.workers)),
        '--output', str(output_dir)
    ]
    if args.resume:
        classify_command.append('--resume')
    run_command(classify_command)

    print(f'\n处理完成，分类结果位于: {output_dir.resolve()}')


if __name__ == '__main__':
    main()
