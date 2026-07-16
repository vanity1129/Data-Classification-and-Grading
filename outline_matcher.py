"""大纲匹配引擎 - 基于对应数据进行智能匹配"""
import json
from typing import Dict, List, Tuple
from pathlib import Path

from utils import extract_keywords, extract_financial_terms


class OutlineMatcher:
    """大纲匹配器"""
    
    def __init__(self, outline_data: Dict):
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
        self.outline_data = outline_data
        self.inverted_index = self._build_inverted_index()
    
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
    
    def match_classes(self, doc_text: str, top_k: int = 20) -> List[Tuple[str, float]]:
        """
        根据文档文本匹配相关分类
        
        Args:
            doc_text: 文档文本
            top_k: 返回前K个最相关的分类
            
        Returns:
            [(分类路径, 匹配分数), ...]
        """
        doc_keywords = extract_keywords(doc_text, top_n=50)
        financial_terms = extract_financial_terms(doc_text)
        all_keywords = list(set(doc_keywords + financial_terms))
        
        class_scores = {}
        
        for keyword in all_keywords:
            if keyword in self.inverted_index:
                for class_path in self.inverted_index[keyword]:
                    class_scores[class_path] = class_scores.get(class_path, 0) + 10
            
            for outline_keyword in self.inverted_index.keys():
                if keyword in outline_keyword or outline_keyword in keyword:
                    for class_path in self.inverted_index[outline_keyword]:
                        class_scores[class_path] = class_scores.get(class_path, 0) + 3
        
        sorted_classes = sorted(
            class_scores.items(), 
            key=lambda x: x[1], 
            reverse=True
        )
        
        return sorted_classes[:top_k]
    
    def build_filtered_outline(self, matched_classes: List[Tuple[str, float]], 
                                max_classes: int = 20) -> str:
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
        
        for i, (class_path, score) in enumerate(matched_classes[:max_classes], 1):
            info = self.outline_data.get(class_path, {})
            
            parts = class_path.split(' > ')
            chinese_nums = ['一', '二', '三', '四', '五', '六']
            
            lines.append(f"\n## 分类{i}（匹配度：{score}分）")
            
            for idx, part in enumerate(parts):
                if idx < len(chinese_nums) and part:
                    level_name = f'{chinese_nums[idx]}级子类'
                    lines.append(f"{level_name}: {part}")
            
            if info.get('对应数据'):
                lines.append(f"对应数据: {info['对应数据']}")
            
            if info.get('数据分级'):
                lines.append(f"数据分级: {info['数据分级']}")
        
        return '\n'.join(lines)
    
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
    def from_json_file(cls, json_path: str):
        """从JSON文件加载并创建匹配器"""
        with open(json_path, 'r', encoding='utf-8') as f:
            outline_data = json.load(f)
        return cls(outline_data)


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
