"""不访问模型服务的核心流水线回归测试。"""
import json
import shutil
import tempfile
from pathlib import Path

from classification_engine import ClassificationEngine
from evaluate_classification import extract_ground_truth
from extract_text import extract_document, extract_text
from outline_matcher import OutlineMatcher
from parse_outline import generate_category_id, process_single_outline
from pipeline_cache import prepare_documents, prepare_outline, write_run_manifest
from text_processor import AdaptiveClassificationProcessor
from utils import RESULTS_ROOT, resolve_results_output


def test_stable_category_id():
    parts = ['生产相关', '供销数据', '物流数据']
    assert generate_category_id(parts) == generate_category_id(parts)
    assert generate_category_id(parts).startswith('CAT-')
    assert generate_category_id(parts) != generate_category_id(parts[:-1] + ['供应链数据'])


def test_old_outline_compatibility_and_resolution():
    outline = {
        '生产相关 > 供销数据 > 物流数据': {
            '一级子类': '生产相关', '二级子类': '供销数据', '三级子类': '物流数据',
            '对应数据': '物流数据', '数据分级': '二级'
        }
    }
    matcher = OutlineMatcher(outline)
    category_id = next(iter(matcher.id_to_path))
    engine = ClassificationEngine(
        'http://invalid', '', 'test', outline_matcher=matcher,
        outline_levels=['一级子类', '二级子类', '三级子类']
    )
    resolved = engine.resolve_classification({
        'category_id': category_id, 'confidence': 0.8, '分类理由': '物流业务数据'
    }, {category_id})
    assert resolved['success']
    result = resolved['data']
    assert result['三级子类'] == '物流数据'
    assert result['数据分级'] == '二级'
    assert result['置信度'] == 0.8
    assert not engine.resolve_classification({'category_id': '...'}, {category_id})['success']


def test_outline_parse_and_plain_text_extract():
    source = Path('outline_document/outline_template_industry.xlsx')
    with tempfile.TemporaryDirectory() as temp_dir:
        result = process_single_outline(source, Path(temp_dir))
        assert result['success'] and result['classifications'] > 0
        data = json.loads((Path(temp_dir) / f'{source.stem}_structured.json').read_text('utf-8'))
        ids = [entry['分类ID'] for entry in data.values()]
        assert len(ids) == len(set(ids))
        assert all(category_id.startswith('CAT-') for category_id in ids)
        assert all(entry.get('检索画像', {}).get('核心术语') for entry in data.values())

        text_file = Path(temp_dir) / 'sample.txt'
        text_file.write_text('生产计划测试', encoding='utf-8')
        assert extract_text(str(text_file)) == '生产计划测试'
        document = extract_document(str(text_file))
        assert document['quality']['char_count'] == 6


def test_adaptive_preprocessing_and_hybrid_retrieval():
    source = Path('outline_document/outline_template_industry.xlsx')
    with tempfile.TemporaryDirectory() as temp_dir:
        result = process_single_outline(source, Path(temp_dir))
        assert result['success']
        outline_path = Path(temp_dir) / f'{source.stem}_structured.json'
        processor = AdaptiveClassificationProcessor(
            max_chars=3000, outline_json_path=str(outline_path),
            short_threshold=20, medium_threshold=100
        )
        long_text = ('本制度规定生产计划编制、生产排程、产能安排和交付日期。' * 30)
        processed = processor.process(long_text)
        assert processed['adaptive_mode'] == 'hierarchical_evidence'
        assert '分类证据' in processed['text']
        assert len(processed['text']) <= 3000

        matcher = OutlineMatcher.from_json_file(str(outline_path))
        matches = matcher.match_classes('生产计划排程表包含计划数量、开工日期和完工日期', top_k=20)
        assert matches
        assert any('生产计划数据' in path for path, _ in matches[:5])
        assert len(matches) <= 20

        fields = processed['retrieval_fields']
        assert {'title', 'headings', 'table_fields', 'body', 'ending'} <= set(fields)


def test_reranking_uses_filename_and_negative_terms():
    outline = {
        '生产相关 > 供销数据 > 物流数据': {
            '一级子类': '生产相关', '二级子类': '供销数据', '三级子类': '物流数据',
            '对应数据': '物流数据'
        },
        '生产相关 > 供销数据 > 供应链数据': {
            '一级子类': '生产相关', '二级子类': '供销数据', '三级子类': '供应链数据',
            '对应数据': '采购订单、供应商、物料价格'
        }
    }
    config = {
        'weights': {'filename': 3, 'title': 3, 'body': 1},
        'rerank': {'enabled': True, 'pool_size': 10, 'base_score_weight': 20,
                   'minimum_candidates': 2, 'relative_score_floor': 0},
        'generic_terms': ['数据'], 'synonyms': {}, 'document_types': {},
        'category_rules': {
            '生产相关 > 供销数据 > 物流数据': {
                'positive_terms': ['物流', '运输'], 'negative_terms': ['采购订单']
            }
        }
    }
    matcher = OutlineMatcher(outline, config)
    matches = matcher.match_classes(
        '本文包含采购订单和供应商价格', top_k=2,
        document_fields={'filename': '供应链分析', 'title': '采购供应链', 'body': '采购订单供应商'}
    )
    assert matches[0][0].endswith('供应链数据')
    assert matcher.last_match_details[matches[0][0]]['score_details']

    first_matches, first_details = matcher.match_classes(
        '物流运输配送', top_k=2,
        document_fields={'filename': '物流运输', 'title': '物流', 'body': '运输配送'},
        return_details=True
    )
    matcher.match_classes('采购订单供应商', top_k=2)
    prompt_outline = matcher.build_filtered_outline(
        first_matches, max_classes=2, match_details=first_details
    )
    assert '匹配度' not in prompt_outline
    assert '数据分级:' not in prompt_outline
    assert '检索线索（仅供参考）' in prompt_outline


def test_prompt_is_concise_and_purpose_first():
    engine = ClassificationEngine(
        'http://invalid', '', 'test',
        outline_levels=['一级子类', '二级子类', '三级子类']
    )
    prompt = engine.build_prompt('候选\n分类ID: CAT-1234567890AB', '解决方案文档')
    assert '先判断文档在做什么' in prompt
    assert '候选顺序与检索线索仅供参考' in prompt
    assert '出现频次最高' not in prompt
    assert len(prompt) < 1500
    retry = engine.build_retry_prompt('候选', '文档')
    assert '上一次' not in retry
    assert '不超过120字' in retry


def test_ground_truth_uses_outline_path_not_trailing_folders():
    valid_paths = {'生产相关 > 生产管理数据 > 质量管理数据'}
    truth = extract_ground_truth(
        'work/extracted/生产相关/生产管理数据/质量管理数据/质量管理数据/sample.txt',
        '.', 3, valid_paths
    )
    assert truth == {
        '一级子类': '生产相关',
        '二级子类': '生产管理数据',
        '三级子类': '质量管理数据',
    }


def test_content_hash_cache_reuses_and_invalidates():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        cache_dir = root / 'cache'
        outline_source = root / 'industry.xlsx'
        shutil.copy2('outline_document/outline_template_industry.xlsx', outline_source)

        first_outline = prepare_outline(outline_source, root / 'run1' / 'outline', cache_dir)
        second_outline = prepare_outline(outline_source, root / 'run2' / 'outline', cache_dir)
        assert not first_outline['cache_hit']
        assert second_outline['cache_hit']
        assert first_outline['cache_key'] == second_outline['cache_key']

        source_dir = root / 'documents'
        source_dir.mkdir()
        source_file = source_dir / 'sample.txt'
        source_file.write_text('生产计划测试内容', encoding='utf-8')
        first_documents = prepare_documents(source_dir, root / 'run1' / 'text', cache_dir)
        second_documents = prepare_documents(source_dir, root / 'run2' / 'text', cache_dir)
        assert first_documents['cache_misses'] == 1
        assert second_documents['cache_hits'] == 1

        source_file.write_text('生产计划测试内容已经修改', encoding='utf-8')
        changed_documents = prepare_documents(source_dir, root / 'run3' / 'text', cache_dir)
        assert changed_documents['cache_misses'] == 1
        assert (root / 'run3' / 'text' / 'sample.txt').read_text('utf-8').endswith('已经修改')

        write_run_manifest(root / 'run3', second_outline, changed_documents, cache_dir, False)
        manifest = json.loads((root / 'run3' / 'cache_manifest.json').read_text('utf-8'))
        assert manifest['document_summary']['cache_misses'] == 1


def test_result_output_is_normalized_under_results():
    assert resolve_results_output('demo') == RESULTS_ROOT / 'demo'
    assert resolve_results_output('results/demo') == RESULTS_ROOT / 'demo'
    assert resolve_results_output(None, '20260820_120000') == (
        RESULTS_ROOT / 'run_20260820_120000'
    )
    try:
        resolve_results_output('../outside')
    except ValueError:
        pass
    else:
        raise AssertionError('父目录跳转必须被拒绝')
    try:
        resolve_results_output('/tmp/outside')
    except ValueError:
        pass
    else:
        raise AssertionError('绝对输出路径必须被拒绝')


if __name__ == '__main__':
    test_stable_category_id()
    test_old_outline_compatibility_and_resolution()
    test_outline_parse_and_plain_text_extract()
    test_adaptive_preprocessing_and_hybrid_retrieval()
    test_reranking_uses_filename_and_negative_terms()
    test_prompt_is_concise_and_purpose_first()
    test_ground_truth_uses_outline_path_not_trailing_folders()
    test_content_hash_cache_reuses_and_invalidates()
    test_result_output_is_normalized_under_results()
    print('核心流水线测试通过')
