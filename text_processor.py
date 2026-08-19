"""文本处理模块 - 支持截断、关键信息、分段和自适应分类导向处理。"""
import json
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List
from utils import (
    extract_document_title, extract_chapter_titles, get_text_summary,
    extract_keywords, extract_keywords_lda, extract_financial_terms, extract_entities,
    extract_numbers_and_amounts, extract_table_titles, split_into_segments,
    extract_industry_terms_dynamic
)


class TextProcessor:
    """文本处理基类"""
    
    def process(self, text: str):
        """处理文本，返回处理结果"""
        raise NotImplementedError


class TruncateProcessor(TextProcessor):
    """方式1：截断处理"""
    
    def __init__(self, max_chars: int = 15000):
        self.max_chars = max_chars
    
    def process(self, text: str) -> Dict:
        """截断文本"""
        original_length = len(text)
        
        if original_length <= self.max_chars:
            return {
                'text': text,
                'original_length': original_length,
                'processed_length': original_length,
                'truncated': False
            }
        
        truncated_text = text[:self.max_chars]
        truncated_text += f"\n\n[...文档已截断，原文共{original_length}字符...]"
        
        return {
            'text': truncated_text,
            'original_length': original_length,
            'processed_length': len(truncated_text),
            'truncated': True
        }


class KeyExtractionProcessor(TextProcessor):
    """方式2：关键信息提取"""
    
    def __init__(self, max_chars: int = 15000, outline_json_path: str = None,
                 use_lda: bool = False, lda_model_path: str = None):
        """
        初始化关键信息提取处理器
        
        Args:
            max_chars: 最大字符数
            outline_json_path: 大纲JSON路径
            use_lda: 是否使用LDA关键词提取
            lda_model_path: LDA模型路径
        """
        self.max_chars = max_chars
        self.outline_json_path = outline_json_path
        self.use_lda = use_lda
        self.lda_model_path = lda_model_path
        
        # LDA管理器（懒加载）
        self._lda_manager = None
    
    @property
    def lda_manager(self):
        """LDA管理器（懒加载）"""
        if self._lda_manager is None and self.use_lda and self.lda_model_path:
            try:
                from lda_manager import LDAManager
                self._lda_manager = LDAManager(self.lda_model_path)
            except Exception as e:
                import logging
                logging.warning(f"加载LDA模型失败: {e}")
                self._lda_manager = None
        
        return self._lda_manager
    
    def process(self, text: str) -> Dict:
        """提取关键信息"""
        original_length = len(text)
        
        info = {}
        
        info['title'] = extract_document_title(text)
        
        info['summary'] = get_text_summary(text, max_chars=1000)
        
        chapters = extract_chapter_titles(text)
        info['chapters'] = []
        for chapter in chapters[:10]:
            chapter_text_start = chapter['position']
            chapter_text_end = min(chapter_text_start + 1000, len(text))
            chapter_text = text[chapter_text_start:chapter_text_end]
            chapter_summary = get_text_summary(chapter_text, max_chars=200)
            
            info['chapters'].append({
                'title': chapter['title'],
                'summary': chapter_summary
            })
        
        keywords = extract_keywords(text, top_n=20)
        
        # 根据配置选择关键词提取方法
        if self.use_lda and self.lda_manager:
            keywords = extract_keywords_lda(text, self.lda_manager, top_n=20)
        else:
            keywords = extract_keywords(text, top_n=20)
        
        info['keywords'] = keywords
        
        # 动态提取行业术语（替代硬编码金融术语）
        if self.outline_json_path:
            industry_terms = extract_industry_terms_dynamic(text, self.outline_json_path)
            info['industry_terms'] = industry_terms
        # else:
        #     # 【已废弃】金融术语提取（保留作为参考）
        #     financial_terms = extract_financial_terms(text)
        #     info['financial_terms'] = financial_terms
        
        entities = extract_entities(text)
        info['entities'] = entities
        
        amounts = extract_numbers_and_amounts(text)
        info['amounts'] = amounts
        
        tables = extract_table_titles(text)
        info['tables'] = tables
        
        ending = text[-500:] if len(text) > 500 else text
        info['ending'] = ending
        
        info['original_sample'] = text[:5000]
        
        formatted_text = self._format_key_info(info)
        
        if len(formatted_text) > self.max_chars:
            formatted_text = self._adjust_length(info, self.max_chars)
        
        return {
            'text': formatted_text,
            'original_length': original_length,
            'processed_length': len(formatted_text),
            'truncated': False,
            'extraction_method': 'key_info'
        }
    
    def _format_key_info(self, info: Dict) -> str:
        """格式化关键信息"""
        lines = []
        
        if info.get('title'):
            lines.append(f"【文档标题】{info['title']}\n")
        
        if info.get('summary'):
            lines.append("【文档摘要】")
            lines.append(info['summary'] + "\n")
        
        if info.get('chapters'):
            lines.append("\n【章节结构】")
            for chapter in info['chapters']:
                lines.append(f"{chapter['title']}")
                if chapter.get('summary'):
                    lines.append(f"  {chapter['summary'][:100]}...")
        
        if info.get('keywords'):
            lines.append("\n【关键词】")
            lines.append('、'.join(info['keywords'][:20]))
        
        if info.get('industry_terms'):
            lines.append("\n\n【行业专业术语】")
            lines.append('、'.join(info['industry_terms']))
        # elif info.get('financial_terms'):
        #     # 【已废弃】金融术语（保留作为参考）
        #     lines.append("\n\n【金融专业术语】")
        #     lines.append('、'.join(info['financial_terms']))
        
        if info.get('entities', {}).get('amounts'):
            lines.append("\n\n【关键金额】")
            for amount in info['entities']['amounts'][:10]:
                lines.append(f"  - {amount}")
        
        if info.get('amounts'):
            lines.append("\n\n【数字数据】")
            lines.append('、'.join(info['amounts'][:10]))
        
        if info.get('tables'):
            lines.append("\n\n【表格标题】")
            for i, table in enumerate(info['tables'][:5], 1):
                lines.append(f"{i}. {table}")
        
        if info.get('ending'):
            lines.append("\n\n【文档结尾】")
            lines.append("..." + info['ending'][-300:])
        
        if info.get('original_sample'):
            lines.append("\n\n【原文片段】")
            lines.append(info['original_sample'])
        
        return '\n'.join(lines)
    
    def _adjust_length(self, info: Dict, max_chars: int) -> str:
        """调整长度到指定限制"""
        parts = []
        current_length = 0
        
        title_part = f"【文档标题】{info.get('title', '')}\n"
        parts.append(title_part)
        current_length += len(title_part)
        
        if info.get('summary') and current_length < max_chars * 0.7:
            summary_part = f"\n【文档摘要】\n{info['summary']}\n"
            if current_length + len(summary_part) <= max_chars:
                parts.append(summary_part)
                current_length += len(summary_part)
        
        if info.get('keywords') and current_length < max_chars * 0.8:
            keywords_part = f"\n【关键词】\n{'、'.join(info['keywords'][:15])}\n"
            if current_length + len(keywords_part) <= max_chars:
                parts.append(keywords_part)
                current_length += len(keywords_part)
        
        if info.get('industry_terms') and current_length < max_chars * 0.85:
            terms_part = f"\n【行业术语】\n{'、'.join(info['industry_terms'])}\n"
            if current_length + len(terms_part) <= max_chars:
                parts.append(terms_part)
                current_length += len(terms_part)
        # elif info.get('financial_terms') and current_length < max_chars * 0.85:
        #     # 【已废弃】金融术语（保留作为参考）
        #     terms_part = f"\n【金融术语】\n{'、'.join(info['financial_terms'])}\n"
        #     if current_length + len(terms_part) <= max_chars:
        #         parts.append(terms_part)
        #         current_length += len(terms_part)
        
        if info.get('entities', {}).get('amounts') and current_length < max_chars * 0.9:
            amounts_part = "\n【关键金额】\n" + '\n'.join([f"  - {a}" for a in info['entities']['amounts'][:5]]) + "\n"
            if current_length + len(amounts_part) <= max_chars:
                parts.append(amounts_part)
                current_length += len(amounts_part)
        
        remaining = max_chars - current_length - 50
        if remaining > 500 and info.get('original_sample'):
            sample_part = f"\n【原文片段】\n{info['original_sample'][:remaining]}"
            parts.append(sample_part)
        
        result = '\n'.join(parts)
        return result


class AdaptiveClassificationProcessor(TextProcessor):
    """按文档规模自适应构建分类导向证据，不额外调用任何模型。"""

    def __init__(self, max_chars: int = 15000, outline_json_path: str = None,
                 short_threshold: int = 6000, medium_threshold: int = 30000,
                 evidence_sentences: int = 36):
        self.max_chars = max_chars
        self.outline_json_path = outline_json_path
        self.short_threshold = short_threshold
        self.medium_threshold = medium_threshold
        self.evidence_sentences = evidence_sentences
        self.outline_terms = self._load_outline_terms(outline_json_path)

    @staticmethod
    def _load_outline_terms(outline_json_path: str) -> List[str]:
        if not outline_json_path or not Path(outline_json_path).exists():
            return []
        with open(outline_json_path, 'r', encoding='utf-8') as file:
            raw = json.load(file)
        data = raw.get('categories', raw)
        terms = set()
        for path, info in data.items():
            terms.update(part.strip() for part in path.split('>') if len(part.strip()) >= 2)
            for value in re.split(r'[、,，;；/\n]+', str(info.get('对应数据', ''))):
                value = value.strip()
                if len(value) >= 2:
                    terms.add(value)
        return sorted(terms, key=lambda term: (-len(term), term))

    @staticmethod
    def _clean_text(text: str) -> str:
        text = text.replace('\x00', '')
        text = re.sub(r'[ \t]+', ' ', text)
        text = re.sub(r'\n{3,}', '\n\n', text)
        # 连续重复行常见于PDF页眉页脚，只保留一次。
        lines = []
        previous = None
        for line in (line.strip() for line in text.splitlines()):
            if line and line != previous:
                lines.append(line)
            previous = line
        return '\n'.join(lines)

    @staticmethod
    def _split_units(text: str) -> List[str]:
        units = []
        for part in re.split(r'(?<=[。！？!?；;])|\n+', text):
            part = part.strip()
            if 8 <= len(part) <= 800:
                units.append(part)
            elif len(part) > 800:
                units.extend(part[i:i + 500] for i in range(0, len(part), 500))
        return units

    def _rank_evidence(self, text: str) -> List[Dict]:
        units = self._split_units(text)
        if not units:
            return []
        term_document_frequency = Counter()
        for term in self.outline_terms:
            term_document_frequency[term] = sum(1 for unit in units if term in unit)

        evidence = []
        total = len(units)
        for index, unit in enumerate(units):
            matched_terms = [term for term in self.outline_terms if term in unit]
            exact_score = sum(min(8.0, 1.5 + len(term) * 0.7) for term in matched_terms)
            rarity_score = sum(1.0 / max(1, term_document_frequency[term]) for term in matched_terms)
            structure_score = 2.0 if re.match(r'^(【|第.{0,8}[章节页]|\d+[.、])', unit) else 0.0
            table_score = 1.5 if ('|' in unit or '[表格]' in unit or '工作表' in unit) else 0.0
            position_score = 1.0 if index < max(3, total // 10) or index >= total * 9 // 10 else 0.0
            score = exact_score + rarity_score + structure_score + table_score + position_score
            evidence.append({
                'index': index,
                'text': unit,
                'terms': matched_terms[:8],
                'score': round(score, 3)
            })

        # 兼顾高分证据与全文覆盖，避免只保留文档开头。
        ranked = sorted(evidence, key=lambda item: (-item['score'], item['index']))
        selected = ranked[:self.evidence_sentences]
        bucket_count = min(10, total)
        for bucket in range(bucket_count):
            start = bucket * total // bucket_count
            end = max(start + 1, (bucket + 1) * total // bucket_count)
            bucket_items = evidence[start:end]
            if bucket_items:
                selected.append(max(bucket_items, key=lambda item: item['score']))
        unique = {item['index']: item for item in selected}
        return sorted(unique.values(), key=lambda item: item['index'])

    def _build_profile(self, text: str, mode: str) -> Dict:
        title = extract_document_title(text)
        chapters = extract_chapter_titles(text)
        evidence = self._rank_evidence(text)
        term_hits = Counter()
        for item in evidence:
            term_hits.update(item['terms'])
        profile = {
            'title': title,
            'mode': mode,
            'chapters': [chapter['title'] for chapter in chapters[:20]],
            'outline_term_hits': [term for term, _ in term_hits.most_common(30)],
            'keywords': extract_keywords(text, top_n=25),
            'tables': extract_table_titles(text)[:10],
            'numbers': extract_numbers_and_amounts(text)[:10],
            'evidence': evidence,
        }
        return profile

    @staticmethod
    def _build_retrieval_fields(text: str) -> Dict:
        """为检索器保留结构化区域，避免文件标题和表格字段被正文词频淹没。"""
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        title = extract_document_title(text)
        headings = [item['title'] for item in extract_chapter_titles(text)[:20]]
        table_lines = [
            line for line in lines
            if '|' in line or line.startswith('[表格]') or line.startswith('【工作表：')
        ][:80]
        ending = '\n'.join(lines[-20:])[-2000:]
        return {
            'title': title,
            'headings': '\n'.join(headings),
            'table_fields': '\n'.join(table_lines),
            'body': text,
            'ending': ending,
        }

    def _format_profile(self, profile: Dict) -> str:
        parts = [f"【文档标题】{profile['title']}", f"【预处理模式】{profile['mode']}"]
        if profile['chapters']:
            parts.append('【章节结构】\n' + '\n'.join(profile['chapters']))
        if profile['outline_term_hits']:
            parts.append('【大纲术语命中】\n' + '、'.join(profile['outline_term_hits']))
        if profile['keywords']:
            parts.append('【统计关键词】\n' + '、'.join(profile['keywords']))
        if profile['tables']:
            parts.append('【表格线索】\n' + '\n'.join(profile['tables']))
        if profile['numbers']:
            parts.append('【关键数字】\n' + '、'.join(profile['numbers']))
        if profile['evidence']:
            evidence_lines = []
            for item in profile['evidence']:
                terms = f"；命中：{'、'.join(item['terms'])}" if item['terms'] else ''
                evidence_lines.append(f"[证据{item['index'] + 1}{terms}] {item['text']}")
            parts.append('【分类证据】\n' + '\n'.join(evidence_lines))
        return '\n\n'.join(parts)

    def process(self, text: str) -> Dict:
        original_length = len(text)
        cleaned = self._clean_text(text)
        if len(cleaned) <= self.short_threshold and len(cleaned) <= self.max_chars:
            processed = f"【文档标题】{extract_document_title(cleaned)}\n【预处理模式】短文档全文\n\n{cleaned}"
            mode = 'full_text'
            evidence_count = 0
        else:
            mode_name = '中等文档分类导向压缩' if len(cleaned) <= self.medium_threshold else '超长文档分区证据压缩'
            profile = self._build_profile(cleaned, mode_name)
            processed = self._format_profile(profile)
            mode = 'classification_profile' if len(cleaned) <= self.medium_threshold else 'hierarchical_evidence'
            evidence_count = len(profile['evidence'])

        if len(processed) > self.max_chars:
            processed = processed[:self.max_chars]
            truncated = True
        else:
            truncated = False
        return {
            'text': processed,
            'original_length': original_length,
            'processed_length': len(processed),
            'truncated': truncated,
            'extraction_method': 'adaptive_classification',
            'adaptive_mode': mode,
            'evidence_count': evidence_count,
            'retrieval_fields': self._build_retrieval_fields(cleaned),
        }


class SegmentedProcessor(TextProcessor):
    """方式3：分段处理"""
    
    def __init__(self, segment_size: int = 5000, overlap: int = 500, 
                 max_segments: int = 10, outline_json_path: str = None):
        self.segment_size = segment_size
        self.overlap = overlap
        self.max_segments = max_segments
        self.outline_json_path = outline_json_path
    
    def process(self, text: str) -> Dict:
        """分段处理文本"""
        original_length = len(text)
        
        segments = split_into_segments(text, self.segment_size, self.overlap)
        
        segment_count = len(segments)
        
        if segment_count > self.max_segments:
            fallback_processor = AdaptiveClassificationProcessor(
                max_chars=self.segment_size * self.max_segments,
                outline_json_path=self.outline_json_path
            )
            fallback_result = fallback_processor.process(text)
            
            return {
                'segments': [{'text': fallback_result['text'], 'fallback': True}],
                'original_length': original_length,
                'segment_count': 1,
                'fallback': True,
                'fallback_reason': f'段落数量({segment_count})超过限制({self.max_segments})，已切换为自适应证据压缩'
            }
        
        return {
            'segments': segments,
            'original_length': original_length,
            'segment_count': segment_count,
            'fallback': False
        }
