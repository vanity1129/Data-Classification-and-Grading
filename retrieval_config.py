"""候选检索配置加载。

配置是可选的：文件不存在或字段缺失时使用内置默认值，不影响新行业大纲。
"""
from copy import deepcopy
from pathlib import Path
from typing import Dict

import yaml


DEFAULT_RETRIEVAL_CONFIG = {
    'weights': {
        'filename': 2.5,
        'title': 3.0,
        'headings': 1.8,
        'table_fields': 1.5,
        'body': 1.0,
        'ending': 0.6,
    },
    'rerank': {
        'enabled': True,
        'pool_size': 100,
        'base_score_weight': 40.0,
        'exact_term_weight': 1.0,
        'distinctive_term_bonus': 2.0,
        'multi_region_bonus': 2.0,
        'negative_term_penalty': 7.0,
        'minimum_candidates': 5,
        'relative_score_floor': 0.0,
    },
    'generic_terms': [
        '数据', '信息', '管理', '系统', '相关', '业务', '工业', '生产',
        '企业', '平台', '项目', '报告', '分析', '方案', '技术',
    ],
    'synonyms': {},
    'document_types': {},
    'category_rules': {},
}


def _deep_merge(base: Dict, override: Dict) -> Dict:
    result = deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_retrieval_config(path: str = None) -> Dict:
    if not path:
        return deepcopy(DEFAULT_RETRIEVAL_CONFIG)
    config_path = Path(path)
    if not config_path.exists():
        return deepcopy(DEFAULT_RETRIEVAL_CONFIG)
    with config_path.open('r', encoding='utf-8') as file:
        user_config = yaml.safe_load(file) or {}
    return _deep_merge(DEFAULT_RETRIEVAL_CONFIG, user_config)
