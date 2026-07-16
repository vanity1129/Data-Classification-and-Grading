"""分类引擎模块"""
import json
import re
import time
from typing import Dict, List

import requests

from utils import format_classification_path


class ClassificationEngine:
    """分类引擎"""
    
    def __init__(self, api_url: str, api_key: str, model: str, 
                 max_tokens: int = 4096, outline_matcher=None,
                 outline_levels: List[str] = None):
        self.api_url = api_url
        self.api_key = api_key
        self.model = model
        self.max_tokens = max_tokens
        self.outline_matcher = outline_matcher
        self.outline_levels = outline_levels
    
    @staticmethod
    def detect_outline_levels(outline_data: Dict) -> List[str]:
        """
        从大纲数据中检测层级结构
        
        Args:
            outline_data: 结构化大纲数据
        
        Returns:
            层级名称列表，如 ['一级子类', '二级子类', '三级子类', '四级子类']
        """
        if not outline_data:
            return []
        
        first_entry = list(outline_data.values())[0]
        
        levels = [k for k in first_entry.keys() if '级子类' in k]
        
        chinese_nums = ['一', '二', '三', '四', '五', '六']
        return sorted(levels, key=lambda x: chinese_nums.index(x[0]) if x[0] in chinese_nums else 99)
    
    def classify_single(self, doc_text: str, outline: str) -> Dict:
        """单次分类"""
        prompt = self.build_prompt(outline, doc_text)
        
        start_time = time.time()
        result = self.call_llm(prompt)
        elapsed = time.time() - start_time
        
        if not result['success']:
            return {
                'success': False,
                'error': result.get('error'),
                'elapsed_time': elapsed
            }
        
        parsed = self.parse_json_response(result['content'])
        
        if not parsed['success']:
            return {
                'success': False,
                'error': parsed.get('error'),
                'raw_response': result['content'],
                'elapsed_time': elapsed
            }
        
        return {
            'success': True,
            'classification': parsed['data'],
            'token_usage': result['usage'],
            'elapsed_time': elapsed
        }
    
    def classify_with_matching(self, doc_text: str, full_outline: str, 
                                use_matching: bool = True,
                                max_matched_classes: int = 20,
                                min_score_threshold: float = 5.0) -> Dict:
        """
        分类（支持基于对应数据的匹配筛选）
        
        Args:
            doc_text: 文档文本
            full_outline: 完整大纲文本
            use_matching: 是否使用匹配筛选
            max_matched_classes: 最大匹配分类数
            min_score_threshold: 最低匹配分数阈值
            
        Returns:
            分类结果字典
        """
        matched_classes = None
        filtered_outline = None
        
        if use_matching and self.outline_matcher:
            matched_classes = self.outline_matcher.match_classes(
                doc_text, top_k=max_matched_classes
            )
            
            if matched_classes and matched_classes[0][1] >= min_score_threshold:
                filtered_outline = self.outline_matcher.build_filtered_outline(
                    matched_classes, max_classes=max_matched_classes
                )
                
                print(f"  匹配到 {len(matched_classes)} 个相关分类")
                print(f"  最高匹配分数: {matched_classes[0][1]}")
                print(f"  使用精简大纲（{len(filtered_outline)} 字符）")
                
                result = self.classify_single(doc_text, filtered_outline)
                result['use_matching'] = True
                result['matched_classes'] = [
                    {'path': path, 'score': score} 
                    for path, score in matched_classes[:10]
                ]
                result['outline_length'] = len(filtered_outline)
                
                return result
        
        print("  使用全量大纲")
        result = self.classify_single(doc_text, full_outline)
        result['use_matching'] = False
        result['outline_length'] = len(full_outline)
        
        return result
    
    def classify_segments(self, segments: List[Dict], outline: str) -> List[Dict]:
        """分段分类"""
        results = []
        
        for i, segment in enumerate(segments):
            print(f"    处理段落 {i + 1}/{len(segments)}...")
            
            result = self.classify_single(segment['text'], outline)
            result['segment_index'] = segment.get('index', i)
            result['segment_length'] = segment.get('length', len(segment['text']))
            
            results.append(result)
        
        return results
    
    def merge_results(self, results: List[Dict], strategy: str = 'weighted') -> Dict:
        """合并分类结果"""
        successful = [r for r in results if r.get('success')]
        
        if not successful:
            return {
                'success': False,
                'error': '所有分段分类失败'
            }
        
        distribution = self._calculate_distribution(successful)
        
        if strategy == 'simple':
            primary = self._simple_voting(successful, distribution)
        elif strategy == 'weighted':
            primary = self._weighted_voting(successful, distribution)
        else:
            primary = self._simple_voting(successful, distribution)
        
        confidence = self._calculate_confidence_score(primary, distribution)
        
        return {
            'success': True,
            'primary_classification': primary,
            'distribution': distribution,
            'confidence_score': confidence,
            'total_segments': len(results),
            'successful_segments': len(successful)
        }
    
    def _simple_voting(self, results: List[Dict], distribution: Dict) -> Dict:
        """简单投票"""
        max_count = 0
        primary = None
        
        for class_path, stats in distribution.items():
            if stats['count'] > max_count:
                max_count = stats['count']
                primary = stats['classification']
        
        return primary
    
    def _weighted_voting(self, results: List[Dict], distribution: Dict) -> Dict:
        """加权投票"""
        weights = {}
        
        for r in results:
            if not r.get('success'):
                continue
            
            idx = r.get('segment_index', 0)
            if idx < 2:
                weight = 3
            elif idx < 5:
                weight = 2
            else:
                weight = 1
            
            class_path = format_classification_path(r['classification'])
            weights[class_path] = weights.get(class_path, 0) + weight
        
        max_weight = 0
        primary = None
        
        for class_path, weight in weights.items():
            if weight > max_weight:
                max_weight = weight
                primary = distribution.get(class_path, {}).get('classification')
        
        if not primary and distribution:
            first_key = list(distribution.keys())[0]
            primary = distribution[first_key]['classification']
        
        return primary
    
    def _calculate_distribution(self, results: List[Dict]) -> Dict:
        """计算分类分布"""
        distribution = {}
        
        for r in results:
            if not r.get('success'):
                continue
            
            class_path = format_classification_path(r['classification'])
            
            if class_path not in distribution:
                distribution[class_path] = {
                    'count': 0,
                    'percentage': 0.0,
                    'classification': r['classification'],
                    'segments': []
                }
            
            distribution[class_path]['count'] += 1
            distribution[class_path]['segments'].append(r.get('segment_index', 0))
        
        total = len(results)
        for stats in distribution.values():
            stats['percentage'] = round(stats['count'] / total * 100, 1)
        
        return distribution
    
    def _calculate_confidence_score(self, primary: Dict, distribution: Dict) -> float:
        """计算置信度得分"""
        if not primary:
            return 0.0
        
        class_path = format_classification_path(primary)
        stats = distribution.get(class_path, {})
        
        if not stats:
            return 0.0
        
        percentage = stats.get('percentage', 0)
        count = stats.get('count', 1)
        
        confidence = percentage / 100 * 0.7 + min(count / 10, 1.0) * 0.3
        
        return round(confidence, 2)
    
    def build_prompt(self, outline: str, doc_text: str) -> str:
        """构建提示词（动态适配层级）"""
        
        if not self.outline_levels:
            raise ValueError("未设置大纲层级信息(outline_levels)，请先初始化时传入")
        
        last_level = self.outline_levels[-1]
        level_count = len(self.outline_levels)
        
        json_fields = []
        for level in self.outline_levels:
            if level == last_level:
                json_fields.append(f'    "{level}": "从大纲中选择的具体分类名称"')
            else:
                json_fields.append(f'    "{level}": "从大纲中选择的具体分类名称"')
        
        json_fields.append(f'    "数据分级": "从大纲中选择的数据分级"')
        json_fields.append(f'    "分类理由": "一句话说明为什么分到这个类别（不超过50字）"')
        
        json_template = '{\n' + ',\n'.join(json_fields) + '\n  }'
        
#         prompt = f"""你是一个数据分类分级专家。请根据以下文档内容，判断其属于大纲中的哪个最末级分类。

# # 行业分类分级大纲

# {outline}

# # 文档内容

# {doc_text}

# # 任务要求

# 请仔细分析文档内容，判断该文档最符合大纲中的哪一个最末级分类（{last_level}）。如果文档内容涉及多个分类，请选择最主要、最核心的分类。

# 请严格按照以下JSON格式输出（直接输出JSON，不要输出思考过程，不要使用Markdown代码块）：

# {json_template}

# 注意：
# 1. 请从上面的"行业分类分级大纲"中选择最合适的分类名称，不要输出示例文本
# 2. "数据分级"填写从大纲中对应分类获取的分级字段内容
# 3. 输出必须是纯JSON格式，不要包含任何额外的说明或思考过程

# """
        
        prompt = f"""你是一个数据分类分级专家。请根据给定的“行业分类分级大纲”和“文档内容”，判断该文档最符合大纲中的哪一个最末级分类。

        # 行业分类分级大纲

        {outline}

        # 文档内容

        {doc_text}

        # 分类任务

        请仔细分析文档内容，并从上方“行业分类分级大纲”中选择唯一一个最符合的最末级分类（{last_level}）。

        如果文档内容涉及多个分类，请按照以下优先级选择：
        1. 优先选择与文档主题最核心、出现频次最高、语义覆盖范围最大的分类；
        2. 优先选择与文档中业务流程、业务对象、关键字段最直接匹配的分类；
        3. 如果同时命中多个候选分类，选择“对应数据”字段与文档内容最一致的分类；
        4. 不要因为文档中偶然出现的个别词语而选择非核心分类；
        5. 如果文档整体是制度、流程、报告、方案类内容，应根据其主要业务对象和核心数据内容归类，而不是根据文档格式归类。

        # 严格约束

        1. “一级子类”“二级子类”“三级子类”“四级子类”等必须逐级来自上方行业分类分级大纲，禁止自行编造、改写或概括分类名称。
        2. “数据分级”必须严格填写所选分子类在大纲中对应的分级字段内容，禁止根据经验自行判断。
        3. “分类理由”必须基于文档内容与大纲中“对应数据”的匹配关系进行说明，不超过50字。
        4. 不允许输出候选分类列表，不允许输出分析过程，不允许输出Markdown代码块。
        5. 输出必须是合法JSON，字段名和字段数量必须与模板完全一致。

        # 输出格式

        请严格按照以下JSON格式输出，直接输出JSON，不要输出任何额外文字：

        {json_template}

        # 输出前自检

        在生成最终JSON前，请在内部完成以下检查，但不要输出检查过程：
        - 分类路径是否完整来自大纲；
        - 所分子类是否为最末级分类；
        - 数据分级是否来自最末级子类对应字段；
        - JSON是否可以被程序直接解析。
        """

        return prompt
    
    def call_llm(self, prompt: str) -> Dict:
        """调用LLM API"""
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "max_tokens": self.max_tokens,
            "temperature": 0.3
        }
        
        try:
            response = requests.post(
                self.api_url,
                headers=headers,
                json=payload,
                timeout=120
            )
            response.raise_for_status()
            
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            usage = data.get("usage", {})
            
            return {
                "content": content,
                "usage": usage,
                "success": True
            }
        
        except requests.exceptions.Timeout:
            return {
                "content": "请求超时",
                "success": False,
                "error": "timeout"
            }
        
        except requests.exceptions.RequestException as e:
            return {
                "content": f"请求失败: {str(e)}",
                "success": False,
                "error": str(e)
            }
    
    def parse_json_response(self, content: str) -> Dict:
        """解析模型返回的JSON"""
        content = content.strip()
        
        # 处理 ```json 代码块
        if '```json' in content:
            json_start = content.find('```json') + 7
            json_end = content.find('```', json_start)
            if json_end > json_start:
                content = content[json_start:json_end].strip()
        elif content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]
        
        content = content.strip()
        
        try:
            result = json.loads(content)
            return {
                "success": True,
                "data": result
            }
        except json.JSONDecodeError as e:
            # 改进的正则匹配，能够处理嵌套大括号
            # 方法1: 匹配包含 "一级子类" 的 JSON 对象
            json_match = re.search(r'\{(?:[^{}]|(?:\{[^{}]*\}))*\}', content, re.DOTALL)
            if json_match:
                try:
                    result = json.loads(json_match.group())
                    # 验证是否包含必要的字段
                    if '一级子类' in result or '二级子类' in result:
                        return {
                            "success": True,
                            "data": result,
                            "warning": "从文本中提取的JSON"
                        }
                except:
                    pass
            
            # 方法2: 查找最后一个完整的 JSON 对象
            last_json_start = content.rfind('{')
            last_json_end = content.rfind('}')
            if last_json_start < last_json_end:
                try:
                    json_str = content[last_json_start:last_json_end+1]
                    result = json.loads(json_str)
                    if '一级子类' in result or '二级子类' in result:
                        return {
                            "success": True,
                            "data": result,
                            "warning": "从文本末尾提取的JSON"
                        }
                except:
                    pass
            
            return {
                "success": False,
                "error": f"JSON解析失败: {str(e)}",
                "raw_content": content[:500]  # 限制长度避免输出过长
            }
