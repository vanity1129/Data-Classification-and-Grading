#!/usr/bin/env python3
"""
LDA主题模型管理器

功能：
1. 训练LDA模型（离线）
2. 加载预训练模型（在线）
3. 提取文档主题关键词
4. 管理主题-关键词映射表

依赖：
- gensim: LDA模型实现
- jieba: 中文分词
"""

import json
import pickle
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 延迟导入gensim（避免未安装时报错）
try:
    from gensim import corpora, models
    import jieba
    HAS_GENSIM = True
except ImportError:
    HAS_GENSIM = False
    logger.warning("gensim或jieba未安装，LDA功能不可用")


class LDAManager:
    """LDA主题模型管理器"""
    
    def __init__(self, model_path: str = None):
        """
        初始化LDA管理器
        
        Args:
            model_path: 模型文件路径（.model文件）
        """
        self.model = None
        self.dictionary = None
        self.topic_keywords = {}
        self.num_topics = 0
        
        if model_path:
            self.load_model(model_path)
    
    def load_model(self, model_path: str):
        """
        加载预训练的LDA模型
        
        Args:
            model_path: 模型文件路径
        """
        if not HAS_GENSIM:
            raise ImportError("gensim未安装，无法使用LDA功能")
        
        model_file = Path(model_path)
        if not model_file.exists():
            raise FileNotFoundError(f"模型文件不存在: {model_path}")
        
        try:
            # 加载LDA模型
            self.model = models.LdaModel.load(model_path)
            
            # 加载词典
            dict_path = model_file.with_suffix('').with_name(model_file.stem + '.dict')
            if dict_path.exists():
                self.dictionary = corpora.Dictionary.load(str(dict_path))
            
            # 加载主题-关键词映射表
            keywords_path = model_file.with_suffix('.json')
            if keywords_path.exists():
                with open(keywords_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.topic_keywords = data.get('topic_keywords', {})
                    self.num_topics = data.get('num_topics', 0)
            
            logger.info(f"✓ LDA模型已加载: {model_path}")
            logger.info(f"  主题数: {self.num_topics}")
            logger.info(f"  词典大小: {len(self.dictionary) if self.dictionary else 0}")
            
        except Exception as e:
            logger.error(f"加载LDA模型失败: {e}")
            raise
    
    def preprocess_text(self, text: str, stopwords: set = None) -> List[str]:
        """
        文本预处理（分词、去停用词）
        
        Args:
            text: 原始文本
            stopwords: 停用词集合
            
        Returns:
            分词后的词列表
        """
        if stopwords is None:
            # 默认停用词（可根据需要扩展）
            stopwords = {
                '进行', '可以', '需要', '通过', '规定', '应当', '按照', 
                '根据', '为了', '关于', '以及', '或者', '但是', '如果',
                '由于', '因此', '这样', '那么', '就是', '还有', '已',
                '的', '了', '在', '是', '和', '与', '或', '等', '及'
            }
        
        # 分词
        words = jieba.lcut(text)
        
        # 过滤
        words = [
            w for w in words 
            if len(w) >= 2 
            and w not in stopwords
            and not w.isdigit()
            and not w.isalpha()  # 过滤纯字母（可选）
        ]
        
        return words
    
    def extract_keywords(self, text: str, top_n: int = 20, top_k_topics: int = 3) -> List[str]:
        """
        基于LDA提取文档关键词
        
        Args:
            text: 文档文本
            top_n: 返回关键词数量
            top_k_topics: 选择前K个主题
            
        Returns:
            关键词列表
        """
        if not self.model or not self.dictionary:
            raise ValueError("模型未加载，请先调用load_model()")
        
        # 1. 预处理文本
        words = self.preprocess_text(text)
        
        # 2. 转换为词袋模型
        bow = self.dictionary.doc2bow(words)
        
        # 3. 推断文档的主题分布
        topic_dist = self.model.get_document_topics(bow, minimum_probability=0.0)
        
        # 4. 选择主题概率最高的K个主题
        topic_dist_sorted = sorted(topic_dist, key=lambda x: x[1], reverse=True)
        top_topics = topic_dist_sorted[:top_k_topics]
        
        # 5. 合并关键词（加权）
        keyword_scores = {}
        for topic_id, prob in top_topics:
            topic_key = f"topic_{topic_id}"
            
            if topic_key in self.topic_keywords:
                keywords_data = self.topic_keywords[topic_key]
                keywords = keywords_data.get('keywords', [])
                weights = keywords_data.get('weights', [])
                
                # 关键词加权：主题概率 × 词权重
                for word, weight in zip(keywords, weights):
                    if word in keyword_scores:
                        keyword_scores[word] += prob * weight
                    else:
                        keyword_scores[word] = prob * weight
        
        # 6. 排序返回top N
        sorted_keywords = sorted(keyword_scores.items(), key=lambda x: x[1], reverse=True)
        return [word for word, score in sorted_keywords[:top_n]]
    
    def get_topic_info(self, topic_id: int) -> Dict:
        """
        获取主题信息
        
        Args:
            topic_id: 主题ID
            
        Returns:
            主题信息字典
        """
        topic_key = f"topic_{topic_id}"
        return self.topic_keywords.get(topic_key, {})
    
    def list_topics(self) -> List[Dict]:
        """
        列出所有主题信息
        
        Returns:
            主题列表
        """
        topics = []
        for topic_id in range(self.num_topics):
            info = self.get_topic_info(topic_id)
            if info:
                topics.append({
                    'id': topic_id,
                    'keywords': info.get('keywords', [])[:10],
                    'label': info.get('label', f"主题{topic_id}")
                })
        return topics


class LDATrainer:
    """LDA模型训练器"""
    
    def __init__(self, output_dir: str = 'models'):
        """
        初始化训练器
        
        Args:
            output_dir: 模型输出目录
        """
        if not HAS_GENSIM:
            raise ImportError("gensim未安装，无法训练LDA模型")
        
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def train(self, 
              documents: List[str],
              num_topics: int = 25,
              passes: int = 10,
              save_model: bool = True,
              model_name: str = 'industry_lda') -> Tuple['models.LdaModel', 'corpora.Dictionary', Dict]:
        """
        训练LDA模型
        
        Args:
            documents: 文档列表
            num_topics: 主题数量
            passes: 迭代次数
            save_model: 是否保存模型
            model_name: 模型名称
            
        Returns:
            (lda_model, dictionary, topic_keywords)
        """
        logger.info(f"开始训练LDA模型...")
        logger.info(f"  文档数: {len(documents)}")
        logger.info(f"  主题数: {num_topics}")
        
        # 1. 文本预处理
        logger.info("  [1/5] 文本预处理...")
        texts = []
        for i, doc in enumerate(documents):
            if i % 100 == 0:
                logger.info(f"    处理进度: {i}/{len(documents)}")
            words = self.preprocess_text(doc)
            texts.append(words)
        
        # 2. 构建词典
        logger.info("  [2/5] 构建词典...")
        dictionary = corpora.Dictionary(texts)
        
        # 过滤极高频词和极低频词
        dictionary.filter_extremes(no_below=5, no_above=0.5)
        logger.info(f"    词典大小: {len(dictionary)}")
        
        # 3. 构建语料库
        logger.info("  [3/5] 构建语料库...")
        corpus = [dictionary.doc2bow(text) for text in texts]
        
        # 4. 训练LDA模型
        logger.info("  [4/5] 训练LDA模型（可能需要几分钟）...")
        lda_model = models.LdaModel(
            corpus=corpus,
            id2word=dictionary,
            num_topics=num_topics,
            passes=passes,
            alpha='auto',
            eta='auto',
            random_state=42
        )
        
        # 5. 提取主题关键词
        logger.info("  [5/5] 提取主题关键词...")
        topic_keywords = {}
        for topic_id in range(num_topics):
            words = lda_model.show_topic(topic_id, topn=20)
            topic_keywords[f"topic_{topic_id}"] = {
                'keywords': [w for w, _ in words],
                'weights': [float(p) for _, p in words]
            }
        
        # 6. 保存模型（可选）
        if save_model:
            model_path = self.output_dir / f"{model_name}.model"
            dict_path = self.output_dir / f"{model_name}.dict"
            keywords_path = self.output_dir / f"{model_name}.json"
            
            lda_model.save(str(model_path))
            dictionary.save(str(dict_path))
            
            with open(keywords_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'num_topics': num_topics,
                    'topic_keywords': topic_keywords,
                    'metadata': {
                        'num_docs': len(documents),
                        'vocab_size': len(dictionary),
                        'passes': passes
                    }
                }, f, ensure_ascii=False, indent=2)
            
            logger.info(f"✓ 模型已保存:")
            logger.info(f"    模型: {model_path}")
            logger.info(f"    词典: {dict_path}")
            logger.info(f"    关键词: {keywords_path}")
        
        logger.info(f"✓ LDA模型训练完成")
        return lda_model, dictionary, topic_keywords
    
    def preprocess_text(self, text: str) -> List[str]:
        """文本预处理"""
        stopwords = {
            '进行', '可以', '需要', '通过', '规定', '应当', '按照', 
            '根据', '为了', '关于', '以及', '或者', '但是', '如果',
            '由于', '因此', '这样', '那么', '就是', '还有', '已',
            '的', '了', '在', '是', '和', '与', '或', '等', '及'
        }
        
        words = jieba.lcut(text)
        words = [
            w for w in words 
            if len(w) >= 2 
            and w not in stopwords
            and not w.isdigit()
        ]
        
        return words


def create_lda_manager(model_path: str = None) -> LDAManager:
    """
    创建LDA管理器实例（便捷函数）
    
    Args:
        model_path: 模型文件路径
        
    Returns:
        LDAManager实例
    """
    return LDAManager(model_path)


if __name__ == '__main__':
    # 测试代码
    print("=" * 80)
    print("LDA管理器测试")
    print("=" * 80)
    
    if not HAS_GENSIM:
        print("❌ gensim未安装，请先安装:")
        print("   pip install gensim jieba")
        exit(1)
    
    print("✓ gensim已安装")
    print("✓ LDA功能可用")