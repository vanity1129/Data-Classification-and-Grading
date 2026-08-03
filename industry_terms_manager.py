#!/usr/bin/env python3
"""
行业术语动态管理系统

功能：
1. 自动识别行业（从大纲文件名）
2. 动态检测层级字段（支持任意级别）
3. 自动提取行业术语
4. 缓存到文件系统
5. 提供快速加载接口

改进：
- 支持动态层级识别（不硬编码）
- 适应不同行业的大纲结构（3级、4级、5级等）
"""
import json
import hashlib
from pathlib import Path
from typing import Dict, Set, List, Optional
from datetime import datetime


class IndustryTermsManager:
    """行业术语管理器"""
    
    def __init__(self, 
                 terms_cache_dir: str = 'industry_terms',
                 outlines_dir: str = 'parsed_outlines'):
        """
        初始化管理器
        
        Args:
            terms_cache_dir: 术语缓存目录
            outlines_dir: 大纲文件目录
        """
        self.terms_cache_dir = Path(terms_cache_dir)
        self.outlines_dir = Path(outlines_dir)
        
        # 创建缓存目录
        self.terms_cache_dir.mkdir(parents=True, exist_ok=True)
        
        # 内存缓存
        self._cache: Dict[str, Set[str]] = {}
    
    def detect_outline_levels(self, outline_data: dict) -> List[str]:
        """
        动态检测大纲的层级字段
        
        Args:
            outline_data: 大纲数据
            
        Returns:
            层级字段列表，如 ['一级子类', '二级子类', '三级子类']
            
        Examples:
            工业互联网：['一级子类', '二级子类', '三级子类']
            金融行业：['一级子类', '二级子类', '三级子类', '四级子类']
            电信行业：['一级子类', '二级子类', '三级子类', '四级子类', '五级子类']
        """
        if not outline_data:
            return []
        
        # 从第一个条目中提取所有字段
        first_entry = list(outline_data.values())[0]
        
        # 提取所有包含"级子类"的字段
        level_keys = [key for key in first_entry.keys() if '级子类' in key]
        
        # 中文数字排序映射
        chinese_num_order = {
            '一': 1, '二': 2, '三': 3, '四': 4, '五': 5,
            '六': 6, '七': 7, '八': 8, '九': 9, '十': 10
        }
        
        # 按中文数字排序
        def get_level_order(key):
            first_char = key[0]
            return chinese_num_order.get(first_char, 99)
        
        sorted_levels = sorted(level_keys, key=get_level_order)
        
        return sorted_levels
    
    def detect_industry_from_outline(self, outline_path: str) -> str:
        """
        从大纲文件名中识别行业名称
        
        Args:
            outline_path: 大纲文件路径
            
        Returns:
            行业名称
            
        Examples:
            'outline_template_industry_structured.json' → 'industry'
            'outline_template_finance_structured.json' → 'finance'
        """
        filename = Path(outline_path).stem
        
        if 'outline_template_' in filename:
            parts = filename.replace('outline_template_', '').replace('_structured', '')
            industry = parts
        else:
            industry = filename
        
        return industry
    
    def extract_terms_from_outline(self, outline_path: str) -> Set[str]:
        """
        从大纲文件中提取行业术语（动态层级识别）
        
        Args:
            outline_path: 大纲JSON文件路径
            
        Returns:
            行业术语集合
        """
        with open(outline_path, 'r', encoding='utf-8') as f:
            outline_data = json.load(f)
        
        terms = set()
        
        # 动态检测层级字段（不再硬编码）
        level_fields = self.detect_outline_levels(outline_data)
        
        print(f"  检测到 {len(level_fields)} 级分类：{', '.join(level_fields)}")
        
        for class_path, info in outline_data.items():
            # 1. 提取所有层级的分类名称（动态）
            for level in level_fields:
                if level in info:
                    terms.add(info[level])
            
            # 2. 提取"对应数据"中的关键词
            if '对应数据' in info and info['对应数据']:
                keywords = info['对应数据'].split('、')
                terms.update([k.strip() for k in keywords if k.strip()])
        
        return terms
    
    def get_terms_cache_path(self, industry: str) -> Path:
        """
        获取术语缓存文件路径
        
        Args:
            industry: 行业名称
            
        Returns:
            缓存文件路径
        """
        return self.terms_cache_dir / f"{industry}.json"
    
    def is_cache_valid(self, industry: str, outline_path: str) -> bool:
        """
        检查缓存是否有效
        
        Args:
            industry: 行业名称
            outline_path: 大纲文件路径
            
        Returns:
            缓存是否有效
        """
        cache_path = self.get_terms_cache_path(industry)
        
        if not cache_path.exists():
            return False
        
        # 检查大纲文件是否更新
        outline_mtime = Path(outline_path).stat().st_mtime
        cache_mtime = cache_path.stat().st_mtime
        
        return cache_mtime > outline_mtime
    
    def load_terms_from_cache(self, industry: str) -> Optional[Set[str]]:
        """
        从缓存文件加载术语
        
        Args:
            industry: 行业名称
            
        Returns:
            术语集合，如果缓存不存在则返回None
        """
        # 先检查内存缓存
        if industry in self._cache:
            return self._cache[industry]
        
        cache_path = self.get_terms_cache_path(industry)
        
        if not cache_path.exists():
            return None
        
        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            terms = set(data.get('terms', []))
            
            # 存入内存缓存
            self._cache[industry] = terms
            
            return terms
            
        except Exception as e:
            print(f"警告：加载缓存失败 - {e}")
            return None
    
    def save_terms_to_cache(self, industry: str, terms: Set[str], outline_path: str):
        """
        保存术语到缓存文件
        
        Args:
            industry: 行业名称
            terms: 术语集合
            outline_path: 大纲文件路径
        """
        cache_path = self.get_terms_cache_path(industry)
        
        # 加载大纲获取元数据
        with open(outline_path, 'r', encoding='utf-8') as f:
            outline_data = json.load(f)
        
        level_fields = self.detect_outline_levels(outline_data)
        
        data = {
            'metadata': {
                'industry': industry,
                'source_outline': str(outline_path),
                'created_at': datetime.now().isoformat(),
                'total_terms': len(terms),
                'levels': len(level_fields),
                'level_fields': level_fields
            },
            'terms': sorted(list(terms))
        }
        
        # 保存到文件
        with open(cache_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        # 更新内存缓存
        self._cache[industry] = terms
        
        print(f"✓ 行业术语已缓存：{industry} ({len(terms)}个术语，{len(level_fields)}级分类)")
    
    def get_industry_terms(self, outline_path: str, force_reload: bool = False) -> Set[str]:
        """
        获取行业术语（自动缓存机制）
        
        主要入口函数，自动处理：
        1. 识别行业
        2. 检查缓存
        3. 提取术语（如果需要）
        4. 返回术语集合
        
        Args:
            outline_path: 大纲文件路径
            force_reload: 是否强制重新提取（忽略缓存）
            
        Returns:
            行业术语集合
        """
        # 1. 识别行业
        industry = self.detect_industry_from_outline(outline_path)
        
        # 2. 尝试从缓存加载
        if not force_reload:
            cached_terms = self.load_terms_from_cache(industry)
            if cached_terms is not None:
                # 检查缓存是否过期
                if self.is_cache_valid(industry, outline_path):
                    print(f"✓ 使用缓存：{industry} ({len(cached_terms)}个术语)")
                    return cached_terms
        
        # 3. 从大纲提取术语
        print(f"→ 提取术语：{industry}")
        terms = self.extract_terms_from_outline(outline_path)
        
        # 4. 保存到缓存
        self.save_terms_to_cache(industry, terms, outline_path)
        
        return terms
    
    def extract_terms_from_text(self, text: str, outline_path: str) -> List[str]:
        """
        从文本中提取行业术语（便捷方法）
        
        Args:
            text: 文档文本
            outline_path: 大纲文件路径
            
        Returns:
            匹配的行业术语列表
        """
        # 获取行业术语库
        industry_terms = self.get_industry_terms(outline_path)
        
        # 在文本中匹配术语
        found_terms = []
        for term in industry_terms:
            if term in text:
                found_terms.append(term)
        
        return found_terms
    
    def list_cached_industries(self) -> List[str]:
        """
        列出所有已缓存的行业
        
        Returns:
            行业名称列表
        """
        cache_files = list(self.terms_cache_dir.glob('*.json'))
        return [f.stem for f in cache_files]
    
    def get_cache_stats(self) -> Dict[str, dict]:
        """
        获取缓存统计信息
        
        Returns:
            统计信息字典
        """
        stats = {}
        
        for cache_file in self.terms_cache_dir.glob('*.json'):
            try:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                industry = cache_file.stem
                stats[industry] = {
                    'total_terms': data['metadata']['total_terms'],
                    'levels': data['metadata']['levels'],
                    'created_at': data['metadata']['created_at']
                }
                
            except Exception:
                pass
        
        return stats


# ============================================
# 全局管理器实例（单例模式）
# ============================================

_manager_instance = None

def get_terms_manager() -> IndustryTermsManager:
    """
    获取全局管理器实例
    
    Returns:
        IndustryTermsManager实例
    """
    global _manager_instance
    
    if _manager_instance is None:
        _manager_instance = IndustryTermsManager()
    
    return _manager_instance


# ============================================
# 便捷函数（向后兼容）
# ============================================

def extract_industry_terms(text: str, outline_path: str) -> List[str]:
    """
    从文本中提取行业术语（便捷函数）
    
    Args:
        text: 文档文本
        outline_path: 大纲文件路径
        
    Returns:
        匹配的行业术语列表
    """
    manager = get_terms_manager()
    return manager.extract_terms_from_text(text, outline_path)


# ============================================
# 测试代码
# ============================================

if __name__ == '__main__':
    # 测试：支持不同层级的大纲
    manager = IndustryTermsManager()
    
    test_outlines = [
        'parsed_outlines/outline_template_industry_structured.json',     # 工业互联网 - 3级
        'parsed_outlines/outline_template_finance_structured.json',      # 金融 - 4级
        'parsed_outlines/outline_template_dianxin_structured.json',      # 电信 - 5级
    ]
    
    print("=" * 80)
    print("测试动态层级识别功能")
    print("=" * 80)
    
    for outline_path in test_outlines:
        if Path(outline_path).exists():
            print(f"\n大纲：{Path(outline_path).name}")
            terms = manager.get_industry_terms(outline_path)
            print(f"术语数：{len(terms)}")
    
    print("\n" + "=" * 80)
    print("缓存统计信息")
    print("=" * 80)
    stats = manager.get_cache_stats()
    for industry, info in stats.items():
        print(f"\n{industry}:")
        print(f"  术语数：{info['total_terms']}")
        print(f"  层级数：{info['levels']}")
        print(f"  创建时间：{info['created_at']}")