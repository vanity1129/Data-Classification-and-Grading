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
                 outline_levels: List[str] = None,
                 request_options: Dict = None,
                 retry_request_options: Dict = None,
                 max_retries: int = 1):
        self.api_url = api_url
        self.api_key = api_key
        self.model = model
        self.max_tokens = max_tokens
        self.outline_matcher = outline_matcher
        self.outline_levels = outline_levels
        self.request_options = request_options or {}
        self.retry_request_options = retry_request_options or {}
        self.max_retries = max(0, max_retries)
    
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
        allowed_category_ids = set(re.findall(r'CAT-[0-9A-F]{12}', outline.upper()))
        
        start_time = time.time()
        result = None
        parsed = None
        attempts = []
        for attempt in range(self.max_retries + 1):
            current_prompt = prompt if attempt == 0 else self.build_retry_prompt(outline, doc_text)
            options = self.request_options if attempt == 0 else {
                **self.request_options, **self.retry_request_options
            }
            result = self.call_llm(current_prompt, options)
            attempts.append({
                'attempt': attempt + 1,
                'success': result.get('success', False),
                'finish_reason': result.get('finish_reason'),
                'reasoning_content_length': result.get('reasoning_content_length', 0),
                'usage': result.get('usage', {})
            })
            if not result['success']:
                continue
            parsed = self.parse_json_response(result['content'])
            if parsed['success']:
                resolved = self.resolve_classification(parsed['data'], allowed_category_ids)
                if resolved['success']:
                    parsed = {'success': True, 'data': resolved['data']}
                    break
                parsed = resolved
            if result.get('finish_reason') != 'length' and attempt >= self.max_retries:
                break
        elapsed = time.time() - start_time
        aggregate_usage = {}
        for attempt_info in attempts:
            for key, value in attempt_info.get('usage', {}).items():
                if isinstance(value, (int, float)):
                    aggregate_usage[key] = aggregate_usage.get(key, 0) + value
        
        if not result['success']:
            return {
                'success': False,
                'error': result.get('error'),
                'elapsed_time': elapsed,
                'attempts': attempts
            }
        
        if not parsed or not parsed['success']:
            return {
                'success': False,
                'error': parsed.get('error') if parsed else '模型未返回可解析结果',
                'raw_response': result['content'],
                'elapsed_time': elapsed,
                'finish_reason': result.get('finish_reason'),
                'attempts': attempts
            }
        
        return {
            'success': True,
            'classification': parsed['data'],
            'token_usage': aggregate_usage or result.get('usage', {}),
            'elapsed_time': elapsed,
            'finish_reason': result.get('finish_reason'),
            'attempts': attempts
        }
    
    def classify_with_matching(self, doc_text: str, full_outline: str, 
                                use_matching: bool = True,
                                max_matched_classes: int = 20,
                                min_score_threshold: float = 5.0,
                                document_fields: Dict = None) -> Dict:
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
            matched_classes, match_details = self.outline_matcher.match_classes(
                doc_text, top_k=max_matched_classes,
                document_fields=document_fields,
                return_details=True
            )
            
            if matched_classes and matched_classes[0][1] >= min_score_threshold:
                filtered_outline = self.outline_matcher.build_filtered_outline(
                    matched_classes, max_classes=max_matched_classes,
                    match_details=match_details
                )
                
                print(f"  匹配到 {len(matched_classes)} 个相关分类")
                print(f"  最高匹配分数: {matched_classes[0][1]}")
                print(f"  使用精简大纲（{len(filtered_outline)} 字符）")
                
                result = self.classify_single(doc_text, filtered_outline)
                result['use_matching'] = True
                result['matched_classes'] = [
                    {
                        'path': path,
                        'score': score,
                        'score_details': match_details.get(
                            path, {}
                        ).get('score_details', {})
                    }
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

    def classify_aggregated_segments(self, segments: List[Dict], full_outline: str,
                                     max_matched_classes: int = 20,
                                     max_evidence_chars: int = 15000) -> Dict:
        """本地聚合分段候选和代表证据，最终只调用一次当前配置模型。"""
        aggregate_scores = {}
        evidence_parts = []
        for index, segment in enumerate(segments):
            text = segment.get('text', '')
            if not text:
                continue
            # 每段保留开头、中部、尾部，覆盖不同位置的业务证据。
            if len(text) <= 1800:
                sample = text
            else:
                middle = max(0, len(text) // 2 - 300)
                sample = text[:700] + '\n...\n' + text[middle:middle + 600] + '\n...\n' + text[-500:]
            evidence_parts.append(f'【分段{index + 1}证据】\n{sample}')
            if self.outline_matcher:
                for path, score in self.outline_matcher.match_classes(text, top_k=max_matched_classes):
                    aggregate_scores[path] = aggregate_scores.get(path, 0.0) + score

        ranked = sorted(aggregate_scores.items(), key=lambda item: item[1], reverse=True)
        if ranked and self.outline_matcher:
            outline = self.outline_matcher.build_filtered_outline(
                ranked[:max_matched_classes], max_classes=max_matched_classes
            )
        else:
            outline = full_outline
        evidence_text = '\n\n'.join(evidence_parts)[:max_evidence_chars]
        result = self.classify_single(evidence_text, outline)
        result['use_matching'] = bool(ranked)
        result['matched_classes'] = [
            {'path': path, 'score': round(score, 3)} for path, score in ranked[:10]
        ]
        result['outline_length'] = len(outline)
        result['aggregated_segments'] = len(evidence_parts)
        return result
    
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
        """构建简洁、用途优先的分类提示词。"""
        
        if not self.outline_levels:
            raise ValueError("未设置大纲层级信息(outline_levels)，请先初始化时传入")
        
        last_level = self.outline_levels[-1]
        json_template = '''{
  "category_id": "从候选大纲中选择的CAT-分类ID",
  "confidence": 0.00,
  "分类理由": "不超过50字，说明主要用途或核心数据对象"
}'''
        return f"""从候选分类中选择一个最符合文档主要用途和核心数据对象的最末级分类（{last_level}）。

【候选分类】
{outline}

【文档内容】
{doc_text}

【判断规则】
1. 先判断文档在做什么，再判断它谈到什么；以主要用途、核心业务对象和关键字段为准。
2. 以贯穿标题和主体内容的持续证据为准，不得因偶然词语选择分类。
3. 产品介绍、解决方案和应用案例不能仅因描述某个应用场景，就归入该场景的业务数据。
4. 重点比较“对应数据”和“区分要点”；候选顺序与检索线索仅供参考。
5. 若多个候选均匹配，选择能同时解释文档标题、主体内容和关键字段的候选。

【置信度】
0.90–1.00：主题、业务对象和关键字段均明确匹配；
0.70–0.89：主题明确，但存在相近候选；
0.50–0.69：只有部分证据；低于0.50：证据不足。

【输出】
只输出以下JSON，不得输出分析、Markdown或其他字段：
{json_template}

category_id必须逐字复制候选中的完整CAT-XXXXXXXXXXXX；禁止输出候选序号、分类名称或省略号。"""

    def build_retry_prompt(self, outline: str, doc_text: str) -> str:
        """失败后使用独立短提示，仍由同一模型在相同候选中选择。"""
        return f"""从下列候选中选择唯一一个最符合文档主要用途和核心数据对象的分类。

候选：
{outline}

文档：
{doc_text}

只输出一个不超过120字的合法JSON：
{{"category_id":"候选中的完整CAT-XXXXXXXXXXXX","confidence":0.00,"分类理由":"不超过50字"}}
category_id必须逐字来自候选；禁止输出分析、Markdown、分类名称、候选序号或省略号。"""
    
    def call_llm(self, prompt: str, request_options: Dict = None) -> Dict:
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
        payload.update(request_options if request_options is not None else self.request_options)
        
        try:
            response = requests.post(
                self.api_url,
                headers=headers,
                json=payload,
                timeout=120
            )
            response.raise_for_status()
            
            data = response.json()
            message = data["choices"][0].get("message", {})
            content = message.get("content") or ""
            reasoning_content = message.get("reasoning_content") or ""
            finish_reason = data["choices"][0].get("finish_reason")
            usage = data.get("usage", {})
            
            return {
                "content": content,
                "usage": usage,
                "finish_reason": finish_reason,
                "reasoning_content_length": len(reasoning_content),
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
        except (ValueError, KeyError, IndexError, TypeError) as e:
            return {
                "content": "响应格式异常",
                "success": False,
                "error": f"invalid_api_response: {e}"
            }

    def resolve_classification(self, model_data: Dict, allowed_category_ids=None) -> Dict:
        """严格校验分类ID，并由大纲回填路径及所有分级字段。"""
        if not isinstance(model_data, dict):
            return {'success': False, 'error': '模型结果不是JSON对象'}
        category_id = str(model_data.get('category_id') or model_data.get('分类ID') or '').strip().upper()
        if not category_id or category_id in {'...', '…'} or '从大纲' in category_id:
            return {'success': False, 'error': '缺少有效category_id'}
        if allowed_category_ids and category_id not in allowed_category_ids:
            return {'success': False, 'error': f'category_id不在本次候选集中: {category_id}'}
        if not self.outline_matcher:
            return {'success': False, 'error': '缺少结构化大纲，无法校验category_id'}
        entry = self.outline_matcher.resolve_category(category_id)
        if not entry:
            return {'success': False, 'error': f'category_id不在大纲中: {category_id}'}

        result = {'分类ID': category_id}
        for level in self.outline_levels or []:
            value = entry.get(level, '')
            if not value:
                return {'success': False, 'error': f'大纲条目缺少{level}: {category_id}'}
            result[level] = value
        for field in ('数据分级', '敏感分级', '重要数据'):
            if field in entry:
                result[field] = entry[field]
        reason = str(model_data.get('分类理由') or model_data.get('reason') or '').strip()
        result['分类理由'] = reason[:50]
        try:
            confidence = float(model_data.get('confidence', 0))
            result['置信度'] = max(0.0, min(1.0, confidence))
        except (TypeError, ValueError):
            result['置信度'] = 0.0
        return {'success': True, 'data': result}
    
    def parse_json_response(self, content: str) -> Dict:
        """解析模型返回的JSON"""
        if not isinstance(content, str) or not content.strip():
            return {"success": False, "error": "模型content为空，可能thinking耗尽了输出预算"}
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
                    if 'category_id' in result or '分类ID' in result or '一级子类' in result:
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
                    if 'category_id' in result or '分类ID' in result or '一级子类' in result:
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
