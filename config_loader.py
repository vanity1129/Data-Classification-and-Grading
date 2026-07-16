"""极简配置加载模块"""
import yaml
from pathlib import Path


def load_config(config_path='config.yaml'):
    """
    加载配置文件
    
    Args:
        config_path: 配置文件路径
        
    Returns:
        dict: 配置字典
    """
    path = Path(config_path)
    
    if not path.exists():
        print(f"警告: 配置文件不存在 {config_path}")
        print("使用默认配置")
        return {
            'api_url': 'http://10.5.225.21:18089/v1/chat/completions',
            'api_key': 'sk-AWpBSMUyNSx9yRcKUl6eVw',
            'model': 'secllm-v3.5-lite',
            'max_tokens': 4096
        }
    
    with open(path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    return config


if __name__ == '__main__':
    config = load_config()
    print("当前配置:")
    print(f"  API URL: {config['api_url']}")
    print(f"  Model: {config['model']}")
    print(f"  Max Tokens: {config['max_tokens']}")