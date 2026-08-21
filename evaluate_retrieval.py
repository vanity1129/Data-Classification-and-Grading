#!/usr/bin/env python3
"""离线候选检索评估：不调用模型，用于调整召回与重排权重。"""
import argparse
import json
from pathlib import Path

from evaluate_classification import extract_ground_truth, load_outline
from outline_matcher import OutlineMatcher
from text_processor import AdaptiveClassificationProcessor


LEVEL_NAMES = ['一级子类', '二级子类', '三级子类', '四级子类', '五级子类', '六级子类']


def evaluate(args):
    level_count, valid_paths = load_outline(args.outline_json)
    matcher = OutlineMatcher.from_json_file(args.outline_json, args.retrieval_config)
    processor = AdaptiveClassificationProcessor(
        max_chars=args.max_chars, outline_json_path=args.outline_json,
        short_threshold=args.short_threshold, medium_threshold=args.medium_threshold,
        evidence_sentences=args.evidence_sentences,
    )
    rows = []
    for path in sorted(Path(args.input).rglob('*.txt')):
        text = path.read_text(encoding='utf-8')
        truth_data = extract_ground_truth(str(path), args.base_dir, level_count, valid_paths)
        if not truth_data:
            continue
        truth = ' > '.join(truth_data[name] for name in LEVEL_NAMES[:level_count])
        processed = processor.process(text)
        fields = dict(processed.get('retrieval_fields', {}))
        fields['filename'] = path.stem
        candidates = matcher.match_classes(processed['text'], top_k=args.top_k, document_fields=fields)
        candidate_paths = [candidate for candidate, _ in candidates]
        rank = candidate_paths.index(truth) + 1 if truth in candidate_paths else None
        rows.append({
            'file': path.name, 'truth': truth, 'rank': rank,
            'candidates': [{
                'path': candidate, 'score': score,
                'score_details': matcher.last_match_details.get(candidate, {}).get('score_details', {}),
            } for candidate, score in candidates],
        })

    total = len(rows)
    metrics = {'total': total}
    for k in dict.fromkeys((1, 3, 5, 10, args.top_k)):
        metrics[f'recall@{k}'] = round(sum(
            row['rank'] is not None and row['rank'] <= k for row in rows
        ) / total, 6) if total else 0.0
    metrics['mrr'] = round(sum(
        1.0 / row['rank'] for row in rows if row['rank']
    ) / total, 6) if total else 0.0
    metrics['not_recalled'] = sum(row['rank'] is None for row in rows)
    return {'metrics': metrics, 'documents': rows}


def main():
    parser = argparse.ArgumentParser(description='离线候选检索评估')
    parser.add_argument('--input', required=True, help='提取后的文本目录')
    parser.add_argument('--outline-json', required=True)
    parser.add_argument('--retrieval-config', default='retrieval_terms/default.yaml')
    parser.add_argument('--base-dir', default='.')
    parser.add_argument('--top-k', type=int, default=20)
    parser.add_argument('--max-chars', type=int, default=15000)
    parser.add_argument('--short-threshold', type=int, default=6000)
    parser.add_argument('--medium-threshold', type=int, default=30000)
    parser.add_argument('--evidence-sentences', type=int, default=36)
    parser.add_argument('--output')
    args = parser.parse_args()
    report = evaluate(args)
    print(json.dumps(report['metrics'], ensure_ascii=False, indent=2))
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'详细报告已保存: {output}')


if __name__ == '__main__':
    main()
