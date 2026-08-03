"""文本处理模块 - 支持三种处理方式"""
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


class SegmentedProcessor(TextProcessor):
    """方式3：分段处理"""
    
    def __init__(self, segment_size: int = 5000, overlap: int = 500, 
                 max_segments: int = 10):
        self.segment_size = segment_size
        self.overlap = overlap
        self.max_segments = max_segments
    
    def process(self, text: str) -> Dict:
        """分段处理文本"""
        original_length = len(text)
        
        segments = split_into_segments(text, self.segment_size, self.overlap)
        
        segment_count = len(segments)
        
        if segment_count > self.max_segments:
            fallback_processor = KeyExtractionProcessor(
                max_chars=self.segment_size * self.max_segments
            )
            fallback_result = fallback_processor.process(text)
            
            return {
                'segments': [{'text': fallback_result['text'], 'fallback': True}],
                'original_length': original_length,
                'segment_count': 1,
                'fallback': True,
                'fallback_reason': f'段落数量({segment_count})超过限制({self.max_segments})，已切换为关键信息提取'
            }
        
        return {
            'segments': segments,
            'original_length': original_length,
            'segment_count': segment_count,
            'fallback': False
        }
