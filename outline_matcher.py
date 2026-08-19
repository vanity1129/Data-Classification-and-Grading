"""大纲匹配引擎 - 基于对应数据进行智能匹配"""
import hashlib
import json
import math
import re
from collections import Counter
from typing import Dict, List, Tuple
from pathlib import Path

from utils import extract_keywords
from retrieval_config import load_retrieval_config


class OutlineMatcher:
    """大纲匹配器"""
    
    def __init__(self, outline_data: Dict, retrieval_config: Dict = None):
        """
        初始化匹配器
        
        Args:
            outline_data: 结构化大纲数据
                {
                  "一级子类 > 二级子类 > 三级子类 > 四级子类": {
                    "一级子类": "...",
                    "二级子类": "...",
                    "三级子类": "...",
                    "四级子类": "...",
                    "对应数据": "关键词1、关键词2...",
                    "数据分级": "1/2/3/4"
                  }
                }
        """
        # 兼容旧版结构化大纲：加载时自动补充稳定分类ID。
        self.outline_data = outline_data.get('categories', outline_data)
        self.retrieval_config = retrieval_config or load_retrieval_config()
        self.generic_terms = set(self.retrieval_config.get('generic_terms', []))
        self.category_rules = self.retrieval_config.get('category_rules', {})
        self.synonyms = self.retrieval_config.get('synonyms', {})
        self.document_types = self.retrieval_config.get('document_types', {})
        self.id_to_path = {}
        for class_path, info in self.outline_data.items():
            category_id = info.get('分类ID') or self._generate_category_id(class_path)
            info['分类ID'] = category_id
            if category_id in self.id_to_path and self.id_to_path[category_id] != class_path:
                raise ValueError(f'分类ID冲突: {category_id}')
            self.id_to_path[category_id] = class_path
        self.inverted_index = self._build_inverted_index()
        self.search_documents = self._build_search_documents()
        self.document_frequencies = self._build_document_frequencies()
        lengths = [sum(tokens.values()) for tokens in self.search_documents.values()]
        self.average_document_length = sum(lengths) / len(lengths) if lengths else 1.0
        self.category_profiles = self._build_category_profiles()
        self.last_match_details = {}

    @staticmethod
    def _generate_category_id(class_path: str) -> str:
        normalized = ' > '.join(' '.join(part.strip().split()) for part in class_path.split('>'))
        digest = hashlib.sha256(normalized.encode('utf-8')).hexdigest()[:12].upper()
        return f'CAT-{digest}'
    
    def _build_inverted_index(self) -> Dict[str, List[str]]:
        """
        构建倒排索引：关键词 -> 分类列表
        
        Returns:
            {
              "银行账户": ["经营管理 > 综合管理 > ...", "业务 > ..."],
              "利率风险": ["经营管理 > ..."]
            }
        """
        index = {}
        
        for class_path, info in self.outline_data.items():
            data_items = info.get('对应数据', '')
            if not data_items:
                continue
            
            keywords = [k.strip() for k in data_items.split('、') if k.strip()]
            
            for keyword in keywords:
                if keyword not in index:
                    index[keyword] = []
                index[keyword].append(class_path)
        
        return index

    @staticmethod
    def _tokenize(text: str) -> List[str]:
        normalized = re.sub(r'\s+', '', str(text).lower())
        chinese_runs = re.findall(r'[\u4e00-\u9fff]+', normalized)
        tokens = re.findall(r'[a-z0-9_.+-]+', normalized)
        for run in chinese_runs:
            tokens.extend(run[index:index + 2] for index in range(max(1, len(run) - 1)))
            tokens.extend(run[index:index + 3] for index in range(max(0, len(run) - 2)))
        return [token for token in tokens if token]

    def _build_search_documents(self) -> Dict[str, Counter]:
        documents = {}
        for class_path, info in self.outline_data.items():
            searchable = ' '.join([
                class_path,
                str(info.get('对应数据', '')),
                str(info.get('分类说明', '')),
                str(info.get('定义', '')),
            ])
            documents[class_path] = Counter(self._tokenize(searchable))
        return documents

    def _build_document_frequencies(self) -> Counter:
        frequencies = Counter()
        for tokens in self.search_documents.values():
            frequencies.update(tokens.keys())
        return frequencies

    @staticmethod
    def _split_terms(value: str) -> List[str]:
        return [
            term.strip() for term in re.split(r'[、,，;；/\n]+', str(value or ''))
            if len(term.strip()) >= 2
        ]

    def _build_category_profiles(self) -> Dict[str, Dict]:
        """结合大纲自动画像和可选领域规则，构建本地重排特征。"""
        profiles = {}
        term_df = Counter()
        raw_terms = {}
        for path, info in self.outline_data.items():
            portrait = info.get('检索画像', {})
            terms = set(portrait.get('核心术语', []))
            terms.update(part.strip() for part in path.split(' > ') if len(part.strip()) >= 2)
            terms.update(self._split_terms(info.get('对应数据', '')))
            rule = self.category_rules.get(path, {})
            terms.update(rule.get('positive_terms', []))
            terms = {term for term in terms if term and term not in self.generic_terms}
            raw_terms[path] = terms
            term_df.update(terms)

        for path, terms in raw_terms.items():
            rule = self.category_rules.get(path, {})
            distinctive = sorted(
                terms,
                key=lambda term: (term_df[term], -len(term), term)
            )
            profiles[path] = {
                'core_terms': sorted(terms, key=lambda term: (-len(term), term)),
                'distinctive_terms': set(distinctive[:12]),
                'negative_terms': list(rule.get('negative_terms', [])),
                'document_types': list(rule.get('document_types', [])),
                'distinction': str(rule.get('distinction', '')).strip(),
            }
        return profiles

    def _term_variants(self, term: str) -> List[str]:
        variants = {term}
        for canonical, aliases in self.synonyms.items():
            group = {canonical, *aliases}
            normalized_term = re.sub(r'(基本)?信息$|数据$', '', term)
            if term in group or normalized_term in group:
                variants.update(group)
        return sorted(variants, key=len, reverse=True)

    @staticmethod
    def _normalize_fields(doc_text: str, document_fields: Dict = None) -> Dict[str, str]:
        fields = dict(document_fields or {})
        fields.setdefault('body', doc_text)
        fields.setdefault('title', '')
        fields.setdefault('filename', '')
        fields.setdefault('headings', '')
        fields.setdefault('table_fields', '')
        fields.setdefault('ending', '')
        return {
            key: re.sub(r'\s+', '', str(value or '')).lower()
            for key, value in fields.items()
        }

    def _rerank_candidate(self, path: str, base_score: float, best_base: float,
                          fields: Dict[str, str]) -> Tuple[float, Dict]:
        profile = self.category_profiles[path]
        options = self.retrieval_config.get('rerank', {})
        region_weights = self.retrieval_config.get('weights', {})
        base_component = options.get('base_score_weight', 40.0) * base_score / max(best_base, 1e-9)
        exact_component = 0.0
        distinctive_component = 0.0
        multi_region_component = 0.0
        negative_component = 0.0
        matched_terms = []

        for term in profile['core_terms']:
            variants = self._term_variants(term)
            matched_regions = []
            for region, text in fields.items():
                if region not in region_weights or not text:
                    continue
                hits = max((text.count(re.sub(r'\s+', '', variant).lower()) for variant in variants), default=0)
                if hits:
                    matched_regions.append(region)
                    specificity = min(2.4, 0.7 + len(term) * 0.22)
                    exact_component += region_weights[region] * specificity * min(hits, 3)
            if matched_regions:
                matched_terms.append(term)
                if term in profile['distinctive_terms']:
                    distinctive_component += options.get('distinctive_term_bonus', 2.0)
                if len(matched_regions) >= 2:
                    multi_region_component += options.get('multi_region_bonus', 2.0)

        for negative in profile['negative_terms']:
            normalized = re.sub(r'\s+', '', negative).lower()
            if normalized and any(normalized in text for text in fields.values()):
                negative_component -= options.get('negative_term_penalty', 7.0)

        document_type_component = 0.0
        matched_document_types = []
        for type_name in profile['document_types']:
            indicators = self.document_types.get(type_name, [])
            if any(re.sub(r'\s+', '', term).lower() in fields.get('title', '') or
                   re.sub(r'\s+', '', term).lower() in fields.get('filename', '')
                   for term in indicators):
                document_type_component += 5.0
                matched_document_types.append(type_name)

        total = (base_component + exact_component * options.get('exact_term_weight', 1.0)
                 + distinctive_component + multi_region_component
                 + document_type_component + negative_component)
        details = {
            'retrieval': round(base_component, 3),
            'region_terms': round(exact_component, 3),
            'distinctive_terms': round(distinctive_component, 3),
            'multi_region': round(multi_region_component, 3),
            'document_type': round(document_type_component, 3),
            'negative_penalty': round(negative_component, 3),
            'matched_terms': matched_terms[:12],
            'matched_document_types': matched_document_types,
        }
        return round(total, 3), details

    def _bm25_score(self, query_tokens: Counter, class_path: str) -> float:
        document = self.search_documents[class_path]
        document_length = sum(document.values()) or 1
        total_documents = max(1, len(self.search_documents))
        score = 0.0
        for token, query_frequency in query_tokens.items():
            term_frequency = document.get(token, 0)
            if not term_frequency:
                continue
            document_frequency = self.document_frequencies[token]
            idf = math.log(1 + (total_documents - document_frequency + 0.5) / (document_frequency + 0.5))
            denominator = term_frequency + 1.5 * (1 - 0.75 + 0.75 * document_length / self.average_document_length)
            score += idf * (term_frequency * 2.5 / denominator) * min(query_frequency, 3)
        return score
    
    def match_classes(self, doc_text: str, top_k: int = 20,
                      document_fields: Dict = None,
                      return_details: bool = False):
        """
        根据文档文本匹配相关分类
        
        Args:
            doc_text: 文档文本
            top_k: 返回前K个最相关的分类
            
        Returns:
            [(分类路径, 匹配分数), ...]
        """
        doc_keywords = extract_keywords(doc_text, top_n=80)
        all_keywords = set(doc_keywords)
        normalized_doc = re.sub(r'\s+', '', doc_text).lower()
        query_tokens = Counter(self._tokenize(doc_text))
        # BM25用于高召回，精确业务术语负责主要区分，避免短n-gram压过完整术语。
        class_scores = {path: self._bm25_score(query_tokens, path) * 1.5 for path in self.outline_data}
        
        for keyword in all_keywords:
            if keyword in self.inverted_index:
                for class_path in self.inverted_index[keyword]:
                    class_scores[class_path] += 10
            
            for outline_keyword in self.inverted_index.keys():
                if keyword in outline_keyword or outline_keyword in keyword:
                    for class_path in self.inverted_index[outline_keyword]:
                        class_scores[class_path] += 3

        for outline_keyword, class_paths in self.inverted_index.items():
            normalized_keyword = re.sub(r'\s+', '', outline_keyword).lower()
            if normalized_keyword and normalized_keyword in normalized_doc:
                occurrence_count = normalized_doc.count(normalized_keyword)
                for class_path in class_paths:
                    # 长术语比短词更能区分类别。
                    class_scores[class_path] += min(
                        45, 20 + len(normalized_keyword) * 2 + min(occurrence_count, 5) * 3
                    )

        # 分类路径本身命中也应贡献分数，解决“对应数据”描述过短时的漏召回。
        for class_path in self.outline_data:
            for part in class_path.split(' > '):
                normalized_part = re.sub(r'\s+', '', part).lower()
                if len(normalized_part) >= 2 and normalized_part in normalized_doc:
                    class_scores[class_path] += 12 + min(12, len(normalized_part))
        
        sorted_classes = sorted(
            class_scores.items(), 
            key=lambda x: x[1], 
            reverse=True
        )
        
        options = self.retrieval_config.get('rerank', {})
        if options.get('enabled', True):
            # 重排阶段允许基础分为0的类别凭标题、同义词和区分规则进入候选。
            positive = [(path, round(score, 3)) for path, score in sorted_classes]
        else:
            positive = [(path, round(score, 3)) for path, score in sorted_classes if score > 0]
        if not positive:
            return ([], {}) if return_details else []

        details = {}
        if options.get('enabled', True):
            pool_size = max(top_k, int(options.get('pool_size', 20)))
            pool = positive[:pool_size]
            normalized_fields = self._normalize_fields(doc_text, document_fields)
            best_base = pool[0][1]
            reranked = []
            for path, base_score in pool:
                score, score_details = self._rerank_candidate(
                    path, base_score, best_base, normalized_fields
                )
                details[path] = score_details
                reranked.append((path, score))
            positive = sorted(reranked, key=lambda item: item[1], reverse=True)

        # 动态候选：分数接近时扩大，高置信时收紧，top_k始终是硬上限。
        best_score = positive[0][1]
        relative_floor = float(options.get('relative_score_floor', 0.18))
        score_floor = max(0.0, best_score * relative_floor)
        selected = [item for item in positive if item[1] >= score_floor]
        minimum_candidates = min(int(options.get('minimum_candidates', 5)), len(positive), top_k)
        if len(selected) < minimum_candidates:
            selected = positive[:minimum_candidates]
        selected = selected[:top_k]
        match_details = {
            path: {'score': score, 'score_details': details.get(path, {})}
            for path, score in selected
        }
        # 仅为交互式调试保留最后一次结果；并发分类必须使用返回的局部明细。
        self.last_match_details = match_details
        if return_details:
            return selected, match_details
        return selected
    
    def build_filtered_outline(self, matched_classes: List[Tuple[str, float]],
                                max_classes: int = 20,
                                match_details: Dict = None) -> str:
        """
        根据匹配结果构建精简大纲
        
        Args:
            matched_classes: 匹配的分类列表
            max_classes: 最大分类数量
            
        Returns:
            精简的大纲文本
        """
        if not matched_classes:
            return ""
        
        lines = ["# 相关分类\n"]
        lines.append(f"（共匹配到 {len(matched_classes)} 个相关分类）\n")
        
        local_details = match_details if match_details is not None else self.last_match_details
        for class_path, score in matched_classes[:max_classes]:
            info = self.outline_data.get(class_path, {})
            
            parts = class_path.split(' > ')
            chinese_nums = ['一', '二', '三', '四', '五', '六']
            
            lines.append("\n## 候选分类")
            lines.append(f"分类ID: {info.get('分类ID', '')}")
            
            for idx, part in enumerate(parts):
                if idx < len(chinese_nums) and part:
                    level_name = f'{chinese_nums[idx]}级子类'
                    lines.append(f"{level_name}: {part}")
            
            if info.get('对应数据'):
                lines.append(f"对应数据: {info['对应数据']}")
            
            profile = self.category_profiles.get(class_path, {})
            if profile.get('distinction'):
                lines.append(f"区分要点: {profile['distinction']}")
            score_details = local_details.get(class_path, {}).get('score_details', {})
            if score_details.get('matched_terms'):
                lines.append(f"检索线索（仅供参考）: {'、'.join(score_details['matched_terms'][:6])}")
        
        return '\n'.join(lines)

    def build_full_outline(self) -> str:
        """从结构化大纲生成带分类ID的完整候选文本，兼容旧版txt大纲。"""
        matched = [(path, 0.0) for path in self.outline_data]
        return self.build_filtered_outline(matched, max_classes=len(matched))

    def resolve_category(self, category_id: str) -> Dict:
        """根据分类ID返回可信的大纲条目，供程序回填路径和分级。"""
        class_path = self.id_to_path.get(str(category_id).strip().upper())
        if not class_path:
            return {}
        return {'class_path': class_path, **self.outline_data[class_path]}

    def candidate_ids(self, matched_classes: List[Tuple[str, float]]) -> List[str]:
        return [self.outline_data[path]['分类ID'] for path, _ in matched_classes if path in self.outline_data]
    
    def get_statistics(self) -> Dict:
        """获取统计信息"""
        total_classes = len(self.outline_data)
        total_keywords = len(self.inverted_index)
        
        keywords_per_class = [
            len(info.get('对应数据', '').split('、'))
            for info in self.outline_data.values()
            if info.get('对应数据')
        ]
        
        avg_keywords = sum(keywords_per_class) / len(keywords_per_class) if keywords_per_class else 0
        
        classes_per_keyword = [
            len(classes) for classes in self.inverted_index.values()
        ]
        avg_classes_per_keyword = (
            sum(classes_per_keyword) / len(classes_per_keyword) 
            if classes_per_keyword else 0
        )
        
        return {
            'total_classes': total_classes,
            'total_keywords': total_keywords,
            'avg_keywords_per_class': round(avg_keywords, 1),
            'avg_classes_per_keyword': round(avg_classes_per_keyword, 1)
        }
    
    @classmethod
    def from_json_file(cls, json_path: str, retrieval_config_path: str = None):
        """从JSON文件加载并创建匹配器"""
        with open(json_path, 'r', encoding='utf-8') as f:
            outline_data = json.load(f)
        return cls(outline_data, load_retrieval_config(retrieval_config_path))


def test_matcher():
    """测试匹配器"""
    print("="*80)
    print("大纲匹配器测试")
    print("="*80)
    
    matcher = OutlineMatcher.from_json_file('outline_structured.json')
    
    stats = matcher.get_statistics()
    print(f"\n统计信息:")
    print(f"  分类总数: {stats['total_classes']}")
    print(f"  关键词总数: {stats['total_keywords']}")
    print(f"  平均每个分类的关键词数: {stats['avg_keywords_per_class']}")
    print(f"  平均每个关键词对应的分类数: {stats['avg_classes_per_keyword']}")
    
    test_docs = [
        ("信息披露报告", "extracted_texts_new/信息披露报告(出口信用2010年度).txt"),
        ("担保流程报告", "extracted_texts_new/金融行业融资担保公司担保流程及调查报告14页.txt"),
        ("费用预算表", "extracted_texts_new/金融行业部门费用预算表.txt")
    ]
    
    print("\n" + "="*80)
    print("匹配测试")
    print("="*80)
    
    for doc_name, doc_path in test_docs:
        print(f"\n【{doc_name}】")
        
        with open(doc_path, 'r', encoding='utf-8') as f:
            text = f.read()
        
        matched = matcher.match_classes(text, top_k=10)
        
        print(f"  匹配到 {len(matched)} 个相关分类")
        
        for i, (class_path, score) in enumerate(matched[:5], 1):
            short_path = ' > '.join(class_path.split(' > ')[-2:])
            print(f"  {i}. {short_path} ({score}分)")
    
    print("\n" + "="*80)


if __name__ == '__main__':
    test_matcher()
