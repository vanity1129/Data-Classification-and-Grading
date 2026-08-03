"""工具函数模块"""
import re
import time
from collections import Counter
from typing import Dict, List, Tuple

# 导入行业术语管理器
from industry_terms_manager import extract_industry_terms


FINANCIAL_TERMS = {
    '保险', '承保', '赔付', '理赔', '保单', '保费', '投保', '被保险人', '保险人',
    '担保', '抵押', '质押', '保证', '反担保', '担保人',
    '贷款', '借款', '信贷', '授信', '放款', '还款', '逾期',
    '存款', '储蓄', '账户', '开户', '销户',
    '投资', '理财', '基金', '证券', '股票', '债券',
    '资产', '负债', '净资产', '资产负债率',
    '利润', '收入', '成本', '费用', '净利润', '营业收入',
    '风险', '风控', '合规', '监管', '审计',
    '合同', '协议', '签约', '履约', '违约',
    '利率', '汇率', '利息', '本金', '收益率',
    '银行', '金融机构', '信用社', '保险公司', '担保公司',
    '出口', '进口', '信用证', '托收', '汇款',
    '准备金', '公积金', '风险准备金',
    '核保', '承保', '理赔', '保全',
    '信息披露', '年报', '季报', '公告'
}


def extract_keywords(text: str, top_n: int = 20) -> List[str]:
    """提取高频关键词"""
    words = []
    
    for word in re.findall(r'[\u4e00-\u9fa5]{2,4}', text):
        if len(word) >= 2:
            words.append(word)
    
    word_freq = Counter(words)
    
    keywords = [word for word, freq in word_freq.most_common(top_n)]
    
    return keywords


def extract_keywords_lda(text: str, lda_manager, top_n: int = 20, top_k_topics: int = 3) -> List[str]:
    """
    基于LDA主题模型提取关键词
    
    Args:
        text: 文档文本
        lda_manager: LDAManager实例
        top_n: 返回关键词数量
        top_k_topics: 选择前K个主题
        
    Returns:
        关键词列表
        
    Examples:
        >>> from lda_manager import LDAManager
        >>> manager = LDAManager('models/industry_lda.model')
        >>> keywords = extract_keywords_lda(text, manager, top_n=20)
    """
    if lda_manager is None:
        # 如果未提供lda_manager，降级使用高频词方法
        return extract_keywords(text, top_n)
    
    try:
        return lda_manager.extract_keywords(text, top_n=top_n, top_k_topics=top_k_topics)
    except Exception as e:
        # 如果LDA提取失败，降级使用高频词方法
        import logging
        logging.warning(f"LDA关键词提取失败，使用高频词方法: {e}")
        return extract_keywords(text, top_n)


def extract_financial_terms(text: str) -> List[str]:
    """【已废弃】提取金融专业术语"""
    found_terms = []
    
    for term in FINANCIAL_TERMS:
        if term in text:
            found_terms.append(term)
    
    found_terms = list(set(found_terms))
    
    return found_terms[:15]


def extract_industry_terms_dynamic(text: str, outline_json_path: str) -> List[str]:
    """
    从文本中动态提取行业术语
    
    Args:
        text: 文档文本
        outline_json_path: 大纲JSON路径
        
    Returns:
        匹配的行业术语列表
        
    Examples:
        工业互联网行业：提取"生产计划"、"质量管理"、"供应链"等术语
        金融行业：提取"贷款"、"存款"、"理财"等术语
    """
    return extract_industry_terms(text, outline_json_path)


def extract_entities(text: str) -> Dict[str, List[str]]:
    """提取实体信息"""
    entities = {
        'amounts': [],
        'dates': [],
        'organizations': [],
        'percentages': []
    }
    
    amount_pattern = r'(\d+(?:\.\d+)?(?:万|亿|千万|百万|十亿)?(?:元|美元|欧元|港币|日元))'
    amounts = re.findall(amount_pattern, text)
    entities['amounts'] = list(set(amounts))[:10]
    
    date_pattern = r'(\d{4}年\d{1,2}月\d{1,2}日|\d{4}年\d{1,2}月|\d{4}年度)'
    dates = re.findall(date_pattern, text)
    entities['dates'] = list(set(dates))[:10]
    
    percentage_pattern = r'(\d+(?:\.\d+)?%)'
    percentages = re.findall(percentage_pattern, text)
    entities['percentages'] = list(set(percentages))[:5]
    
    return entities


def extract_document_title(text: str) -> str:
    """提取文档标题"""
    lines = text.strip().split('\n')
    
    for line in lines[:5]:
        line = line.strip()
        if not line:
            continue
        
        if '===' in line or '---' in line:
            continue
        
        if len(line) > 50:
            continue
        
        if re.match(r'第[一二三四五六七八九十\d]+[章部节]', line):
            return line
        
        return line
    
    return "未知文档"


def extract_chapter_titles(text: str) -> List[Dict[str, int]]:
    """提取章节标题及位置"""
    chapters = []
    
    patterns = [
        r'第[一二三四五六七八九十\d]+[章部节][\s\S]{0,20}',
        r'[一二三四五六七八九十]+、[\s\S]{0,20}',
        r'\d+\.[\d\s]*[^\d\n]{2,20}',
    ]
    
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            title = match.group().strip()
            if len(title) > 2 and len(title) < 30:
                chapters.append({
                    'title': title,
                    'position': match.start()
                })
    
    seen = set()
    unique_chapters = []
    for chapter in chapters:
        if chapter['title'] not in seen:
            seen.add(chapter['title'])
            unique_chapters.append(chapter)
    
    unique_chapters.sort(key=lambda x: x['position'])
    
    return unique_chapters[:15]


def get_text_summary(text: str, max_chars: int = 500) -> str:
    """获取文本摘要"""
    if len(text) <= max_chars:
        return text.strip()
    
    summary = text[:max_chars]
    
    last_period = max(
        summary.rfind('。'),
        summary.rfind('！'),
        summary.rfind('？'),
        summary.rfind('\n')
    )
    
    if last_period > max_chars * 0.7:
        summary = summary[:last_period + 1]
    
    return summary.strip()


def extract_numbers_and_amounts(text: str) -> List[str]:
    """提取数字和金额"""
    amounts = []
    
    patterns = [
        r'\d+(?:\.\d+)?(?:万|亿|千万|百万|十亿)?(?:元|美元|欧元|港币|日元)',
        r'\d+(?:\.\d+)?%',
        r'\d{4}年(?:\d{1,2}月)?',
        r'\d+(?:\.\d+)?(?:万元|亿元)'
    ]
    
    for pattern in patterns:
        matches = re.findall(pattern, text)
        amounts.extend(matches)
    
    amounts = list(set(amounts))
    
    return amounts[:10]


def extract_table_titles(text: str) -> List[str]:
    """提取表格标题"""
    tables = []
    
    patterns = [
        r'表[\d一二三四五六七八九十]+[：:\s][^\n]{2,30}',
        r'[表图表][^\n]{3,30}(?:表|图)?',
    ]
    
    for pattern in patterns:
        matches = re.findall(pattern, text)
        tables.extend(matches)
    
    tables = [t.strip() for t in tables if len(t.strip()) > 3]
    tables = list(set(tables))
    
    return tables[:10]


def split_by_chapters(text: str) -> List[Dict[str, str]]:
    """按章节分割文本"""
    chapters = extract_chapter_titles(text)
    
    if not chapters:
        return [{'title': '全文', 'content': text}]
    
    segments = []
    
    for i, chapter in enumerate(chapters):
        start = chapter['position']
        
        if i < len(chapters) - 1:
            end = chapters[i + 1]['position']
        else:
            end = len(text)
        
        content = text[start:end].strip()
        
        if content:
            segments.append({
                'title': chapter['title'],
                'content': content
            })
    
    return segments


def split_into_segments(text: str, segment_size: int = 5000, overlap: int = 500) -> List[Dict]:
    """将文本分段"""
    segments = []
    start = 0
    index = 0
    
    while start < len(text):
        end = min(start + segment_size, len(text))
        
        if end < len(text):
            search_start = max(start + segment_size - 200, start)
            
            for i in range(end, search_start, -1):
                if text[i] in '。！？\n':
                    end = i + 1
                    break
        
        segment_text = text[start:end].strip()
        
        if segment_text:
            segments.append({
                'index': index,
                'text': segment_text,
                'start_pos': start,
                'end_pos': end,
                'length': len(segment_text)
            })
            index += 1
        
        start = end - overlap
        
        if start < 0:
            start = 0
    
    return segments


class PerformanceTracker:
    """性能统计追踪器"""
    
    def __init__(self):
        self.start_time = None
        self.end_time = None
        self.api_calls = 0
        self.token_usage = {
            'total_tokens': 0,
            'prompt_tokens': 0,
            'completion_tokens': 0
        }
    
    def start(self):
        """开始计时"""
        self.start_time = time.time()
    
    def record_api_call(self, usage: Dict):
        """记录API调用"""
        self.api_calls += 1
        if usage:
            self.token_usage['total_tokens'] += usage.get('total_tokens', 0)
            self.token_usage['prompt_tokens'] += usage.get('prompt_tokens', 0)
            self.token_usage['completion_tokens'] += usage.get('completion_tokens', 0)
    
    def stop(self):
        """停止计时"""
        self.end_time = time.time()
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        elapsed = 0
        if self.start_time and self.end_time:
            elapsed = round(self.end_time - self.start_time, 2)
        
        return {
            'processing_time': elapsed,
            'api_calls': self.api_calls,
            'total_tokens': self.token_usage['total_tokens'],
            'prompt_tokens': self.token_usage['prompt_tokens'],
            'completion_tokens': self.token_usage['completion_tokens']
        }


def format_classification_path(classification: Dict) -> str:
    """格式化分类路径（动态适配层级）"""
    chinese_nums = ['一', '二', '三', '四', '五', '六']
    parts = []
    
    for num in chinese_nums:
        level_name = f'{num}级子类'
        value = classification.get(level_name, '')
        if value:
            parts.append(value)
    
    return ' > '.join(parts)
