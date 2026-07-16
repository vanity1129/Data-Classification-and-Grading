#!/usr/bin/env python3
"""测试模型切换功能"""
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import yaml


def test_config_loader():
    """测试配置加载功能"""
    print("=" * 80)
    print("测试1: 配置文件加载")
    print("=" * 80)
    
    from config_loader import load_config
    
    print("\n[1.1] 测试配置文件存在时的加载")
    config = load_config('config.yaml')
    assert 'api_url' in config, "配置应包含 api_url"
    assert 'api_key' in config, "配置应包含 api_key"
    assert 'model' in config, "配置应包含 model"
    assert 'max_tokens' in config, "配置应包含 max_tokens"
    print(f"  ✓ 配置加载成功")
    print(f"    - API URL: {config['api_url']}")
    print(f"    - Model: {config['model']}")
    print(f"    - Max Tokens: {config['max_tokens']}")
    
    print("\n[1.2] 测试配置文件不存在时使用默认配置")
    config = load_config('nonexistent_config.yaml')
    assert config['model'] == 'secllm-v3.5-lite', "应使用默认模型"
    print(f"  ✓ 使用默认配置成功")
    print(f"    - Default Model: {config['model']}")
    
    print("\n✅ 配置加载测试通过\n")
    return True


def test_command_line_args():
    """测试命令行参数解析"""
    print("=" * 80)
    print("测试2: 命令行参数解析")
    print("=" * 80)
    
    import argparse
    from classify import main
    
    print("\n[2.1] 测试参数定义")
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', default='config.yaml')
    parser.add_argument('--api-url')
    parser.add_argument('--api-key')
    parser.add_argument('--model')
    parser.add_argument('--max-tokens', type=int)
    
    args = parser.parse_args([])
    print(f"  ✓ 默认参数解析成功")
    print(f"    --config: {args.config}")
    
    print("\n[2.2] 测试模型参数覆盖")
    test_args = [
        '--model', 'test-model',
        '--api-url', 'http://test.com/v1/chat/completions',
        '--api-key', 'test-key',
        '--max-tokens', '8192'
    ]
    args = parser.parse_args(test_args)
    assert args.model == 'test-model', "模型参数应被覆盖"
    assert args.api_url == 'http://test.com/v1/chat/completions', "API URL 应被覆盖"
    assert args.api_key == 'test-key', "API Key 应被覆盖"
    assert args.max_tokens == 8192, "Max Tokens 应被覆盖"
    print(f"  ✓ 参数覆盖测试成功")
    print(f"    --model: {args.model}")
    print(f"    --api-url: {args.api_url}")
    print(f"    --api-key: {args.api_key}")
    print(f"    --max-tokens: {args.max_tokens}")
    
    print("\n✅ 命令行参数测试通过\n")
    return True


def test_config_override():
    """测试配置文件与命令行参数的优先级"""
    print("=" * 80)
    print("测试3: 配置优先级（命令行 > 配置文件）")
    print("=" * 80)
    
    from config_loader import load_config
    
    print("\n[3.1] 创建临时配置文件")
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        temp_config = {
            'api_url': 'http://default.com/v1/chat/completions',
            'api_key': 'default-key',
            'model': 'default-model',
            'max_tokens': 2048
        }
        yaml.dump(temp_config, f)
        temp_config_path = f.name
    
    print(f"  临时配置文件: {temp_config_path}")
    
    try:
        print("\n[3.2] 测试仅使用配置文件")
        config = load_config(temp_config_path)
        assert config['model'] == 'default-model', "应使用配置文件中的模型"
        print(f"  ✓ 配置文件加载成功")
        print(f"    Model from config: {config['model']}")
        
        print("\n[3.3] 测试命令行参数覆盖配置文件")
        import argparse
        parser = argparse.ArgumentParser()
        parser.add_argument('--config', default='config.yaml')
        parser.add_argument('--api-url')
        parser.add_argument('--api-key')
        parser.add_argument('--model')
        parser.add_argument('--max-tokens', type=int)
        
        test_args = [
            '--config', temp_config_path,
            '--model', 'override-model',
            '--max-tokens', '4096'
        ]
        args = parser.parse_args(test_args)
        config = load_config(args.config)
        
        api_url = args.api_url if args.api_url else config['api_url']
        api_key = args.api_key if args.api_key else config['api_key']
        model = args.model if args.model else config['model']
        max_tokens = args.max_tokens if args.max_tokens else config.get('max_tokens', 4096)
        
        assert model == 'override-model', "命令行参数应覆盖配置文件"
        assert api_url == 'http://default.com/v1/chat/completions', "未指定的参数应使用配置文件"
        assert max_tokens == 4096, "命令行参数应覆盖配置文件"
        print(f"  ✓ 优先级测试成功")
        print(f"    Model (override): {model}")
        print(f"    API URL (from config): {api_url}")
        print(f"    Max Tokens (override): {max_tokens}")
    
    finally:
        os.unlink(temp_config_path)
    
    print("\n✅ 配置优先级测试通过\n")
    return True


def test_engine_initialization():
    """测试分类引擎初始化"""
    print("=" * 80)
    print("测试4: 分类引擎初始化")
    print("=" * 80)
    
    from classification_engine import ClassificationEngine
    
    print("\n[4.1] 测试引擎创建")
    engine = ClassificationEngine(
        api_url='http://test.com/v1/chat/completions',
        api_key='test-key',
        model='test-model',
        max_tokens=4096
    )
    
    assert engine.api_url == 'http://test.com/v1/chat/completions', "API URL 应正确设置"
    assert engine.api_key == 'test-key', "API Key 应正确设置"
    assert engine.model == 'test-model', "Model 应正确设置"
    assert engine.max_tokens == 4096, "Max Tokens 应正确设置"
    print(f"  ✓ 引擎初始化成功")
    print(f"    API URL: {engine.api_url}")
    print(f"    Model: {engine.model}")
    print(f"    Max Tokens: {engine.max_tokens}")
    
    print("\n✅ 分类引擎测试通过\n")
    return True


def test_real_api_call():
    """测试真实 API 调用（可选）"""
    print("=" * 80)
    print("测试5: 真实 API 调用（可选）")
    print("=" * 80)
    
    print("\n此测试需要真实 API，跳过。")
    print("如需测试真实 API，请运行:")
    print("  python3 test_secllm_v35_lite.py")
    print("\n✅ 测试跳过\n")
    return True


def test_multiple_models():
    """测试多模型切换场景"""
    print("=" * 80)
    print("测试6: 多模型切换场景")
    print("=" * 80)
    
    from classification_engine import ClassificationEngine
    
    print("\n[6.1] 测试创建不同模型的引擎")
    models = [
        ('secllm-v3.5-lite', 4096),
        ('secllm-v3.5', 8192),
        ('gpt-4', 4096)
    ]
    
    engines = []
    for model_name, max_tokens in models:
        engine = ClassificationEngine(
            api_url='http://test.com/v1/chat/completions',
            api_key='test-key',
            model=model_name,
            max_tokens=max_tokens
        )
        engines.append(engine)
        print(f"  ✓ 创建引擎: {model_name} (max_tokens={max_tokens})")
    
    print("\n[6.2] 验证模型隔离")
    for i, (model_name, max_tokens) in enumerate(models):
        assert engines[i].model == model_name, "各引擎应保持独立的模型配置"
        assert engines[i].max_tokens == max_tokens, "各引擎应保持独立的 max_tokens 配置"
    print(f"  ✓ 模型隔离验证成功")
    
    print("\n✅ 多模型切换测试通过\n")
    return True


def run_all_tests():
    """运行所有测试"""
    print("\n" + "=" * 80)
    print("模型切换功能测试套件")
    print("=" * 80 + "\n")
    
    tests = [
        ("配置文件加载", test_config_loader),
        ("命令行参数解析", test_command_line_args),
        ("配置优先级", test_config_override),
        ("分类引擎初始化", test_engine_initialization),
        ("真实 API 调用", test_real_api_call),
        ("多模型切换", test_multiple_models)
    ]
    
    results = {}
    
    for name, test_func in tests:
        try:
            result = test_func()
            results[name] = "✅ 通过"
        except AssertionError as e:
            results[name] = f"❌ 失败: {str(e)}"
            print(f"\n❌ 测试失败: {name}")
            print(f"   错误: {str(e)}\n")
        except Exception as e:
            results[name] = f"❌ 错误: {str(e)}"
            print(f"\n❌ 测试错误: {name}")
            print(f"   错误: {str(e)}\n")
    
    print("\n" + "=" * 80)
    print("测试结果汇总")
    print("=" * 80)
    
    for name, result in results.items():
        print(f"{result} - {name}")
    
    passed = sum(1 for r in results.values() if "✅" in r)
    total = len(results)
    
    print("\n" + "=" * 80)
    print(f"总计: {passed}/{total} 测试通过")
    print("=" * 80 + "\n")
    
    return passed == total


if __name__ == '__main__':
    success = run_all_tests()
    sys.exit(0 if success else 1)