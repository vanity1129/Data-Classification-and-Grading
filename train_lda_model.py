#!/usr/bin/env python3
"""
LDA模型训练脚本

用法：
    python3 train_lda_model.py --data-dir 提取文本/工业互联网行业/ \n        --output models/industry_lda.model \n        --num-topics 25

功能：
1. 从目录加载文档
2. 训练LDA模型
3. 保存模型和关键词映射表
"""

import argparse
import glob
import json
import logging
from pathlib import Path
from typing import List

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 导入LDA管理器
from lda_manager import LDATrainer, HAS_GENSIM


def load_documents_from_directory(data_dir: str, file_pattern: str = '*.txt') -> List[str]:
    """
    从目录加载所有文档
    
    Args:
        data_dir: 文档目录
        file_pattern: 文件匹配模式
        
    Returns:
        文档文本列表
    """
    documents = []
    
    # 递归查找所有txt文件
    pattern = Path(data_dir) / '**' / file_pattern
    files = sorted(glob.glob(str(pattern), recursive=True))
    
    logger.info(f"找到 {len(files)} 个文档文件")
    
    for i, file_path in enumerate(files):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                text = f.read().strip()
                if text:
                    documents.append(text)
                    
                    if (i + 1) % 10 == 0:
                        logger.info(f"  已加载: {i + 1}/{len(files)}")
        
        except Exception as e:
            logger.warning(f"加载文件失败 {file_path}: {e}")
    
    logger.info(f"✓ 成功加载 {len(documents)} 个文档")
    return documents


def optimize_num_topics(documents: List[str], 
                        k_range: tuple = (10, 50, 5),
                        sample_size: int = None) -> int:
    """
    优化主题数K（使用Coherence Score）
    
    Args:
        documents: 文档列表
        k_range: K值范围（start, end, step）
        sample_size: 采样大小（None表示使用全部）
        
    Returns:
        最优主题数K
    """
    if not HAS_GENSIM:
        raise ImportError("gensim未安装")
    
    from gensim.models import CoherenceModel
    from gensim import corpora
    import jieba
    
    logger.info("开始优化主题数K...")
    
    # 采样（可选）
    if sample_size and sample_size < len(documents):
        import random
        documents = random.sample(documents, sample_size)
        logger.info(f"  采样: {sample_size} 个文档")
    
    # 预处理
    logger.info("  预处理文档...")
    texts = []
    stopwords = {
        '进行', '可以', '需要', '通过', '规定', '应当', '按照', 
        '根据', '为了', '关于', '以及', '或者', '但是', '如果',
        '由于', '因此', '这样', '那么', '就是', '还有', '已',
        '的', '了', '在', '是', '和', '与', '或', '等', '及'
    }
    
    for doc in documents:
        words = jieba.lcut(doc)
        words = [w for w in words if len(w) >= 2 and w not in stopwords and not w.isdigit()]
        texts.append(words)
    
    # 构建词典和语料库
    dictionary = corpora.Dictionary(texts)
    dictionary.filter_extremes(no_below=5, no_above=0.5)
    corpus = [dictionary.doc2bow(text) for text in texts]
    
    # 测试不同的K值
    start, end, step = k_range
    coherence_scores = []
    
    for k in range(start, end + 1, step):
        logger.info(f"  测试 K={k}...")
        
        from lda_manager import LDATrainer
        trainer = LDATrainer()
        lda, _, _ = trainer.train(documents, num_topics=k, passes=5, save_model=False)
        
        coherence_model = CoherenceModel(
            model=lda,
            texts=texts,
            dictionary=dictionary,
            coherence='c_v'
        )
        coherence = coherence_model.get_coherence()
        coherence_scores.append((k, coherence))
        logger.info(f"    Coherence={coherence:.4f}")
    
    # 选择最优K
    optimal_k = max(coherence_scores, key=lambda x: x[1])[0]
    logger.info(f"✓ 最优主题数: K={optimal_k}")
    
    return optimal_k


def main():
    parser = argparse.ArgumentParser(description='训练LDA主题模型')
    
    parser.add_argument('--data-dir', required=True, 
                       help='文档目录路径')
    parser.add_argument('--output', default='models/industry_lda.model',
                       help='模型输出路径')
    parser.add_argument('--num-topics', type=int, default=25,
                       help='主题数量（默认25）')
    parser.add_argument('--passes', type=int, default=10,
                       help='迭代次数（默认10）')
    parser.add_argument('--optimize-k', action='store_true',
                       help='是否优化主题数K')
    parser.add_argument('--k-range', type=int, nargs=3, default=[10, 50, 5],
                       help='K值范围（start end step）')
    
    args = parser.parse_args()
    
    # 检查gensim
    if not HAS_GENSIM:
        logger.error("❌ gensim未安装，请先安装:")
        logger.error("   pip install gensim jieba")
        return
    
    # 加载文档
    logger.info(f"从目录加载文档: {args.data_dir}")
    documents = load_documents_from_directory(args.data_dir)
    
    if not documents:
        logger.error("❌ 未找到任何文档")
        return
    
    # 优化主题数（可选）
    if args.optimize_k:
        optimal_k = optimize_num_topics(
            documents, 
            k_range=tuple(args.k_range),
            sample_size=50  # 采样50个文档加速优化
        )
        args.num_topics = optimal_k
    
    # 训练模型
    trainer = LDATrainer(output_dir=Path(args.output).parent)
    
    model_name = Path(args.output).stem
    lda_model, dictionary, topic_keywords = trainer.train(
        documents=documents,
        num_topics=args.num_topics,
        passes=args.passes,
        save_model=True,
        model_name=model_name
    )
    
    # 输出主题信息
    logger.info("\n" + "=" * 80)
    logger.info("主题关键词预览:")
    logger.info("=" * 80)
    
    for topic_id in range(min(5, args.num_topics)):
        topic_key = f"topic_{topic_id}"
        keywords = topic_keywords[topic_key]['keywords'][:10]
        logger.info(f"主题{topic_id}: {', '.join(keywords)}")
    
    logger.info("\n✓ 训练完成")


if __name__ == '__main__':
    main()