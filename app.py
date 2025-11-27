#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sora2 图生视频 Web 应用
单文件 Flask 应用，支持图片上传和视频生成
"""

import os
import json
import base64
import requests
from flask import Flask, render_template_string, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
import time

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['UPLOAD_FOLDER'] = 'uploads'

# 确保上传目录存在
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# 允许的图片扩展名
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

CONFIG_FILE = 'config.json'
TASKS_FILE = 'tasks.json'
BASE_URL = 'https://api.bltcy.ai'


def allowed_file(filename):
    """检查文件扩展名是否允许"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def load_config():
    """加载配置文件"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {'api_key': '', 'base_url': BASE_URL}
    return {'api_key': '', 'base_url': BASE_URL}


def save_config(config):
    """保存配置文件"""
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def load_tasks():
    """加载任务历史"""
    if os.path.exists(TASKS_FILE):
        try:
            with open(TASKS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return []
    return []


def save_tasks(tasks):
    """保存任务历史"""
    with open(TASKS_FILE, 'w', encoding='utf-8') as f:
        json.dump(tasks, f, ensure_ascii=False, indent=2)


def save_task(task_data):
    """保存单个任务到历史记录"""
    tasks = load_tasks()
    # 检查任务是否已存在
    task_id = task_data.get('task_id')
    if task_id:
        # 更新已存在的任务
        for i, task in enumerate(tasks):
            if task.get('task_id') == task_id:
                tasks[i] = {**task, **task_data}
                save_tasks(tasks)
                return
    # 添加新任务
    tasks.append(task_data)
    save_tasks(tasks)


def get_task(task_id):
    """获取单个任务"""
    tasks = load_tasks()
    for task in tasks:
        if task.get('task_id') == task_id:
            return task
    return None


def update_task(task_id, updates):
    """更新任务信息"""
    tasks = load_tasks()
    for i, task in enumerate(tasks):
        if task.get('task_id') == task_id:
            tasks[i] = {**task, **updates}
            save_tasks(tasks)
            return True
    return False


def submit_task(prompt, model, images, api_key, base_url=BASE_URL, **kwargs):
    """提交视频生成任务"""
    url = f"{base_url}/v2/videos/generations"
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json'
    }
    
    data = {
        'prompt': prompt,
        'model': model,
        'images': images if isinstance(images, list) else [images]
    }
    
    # 添加可选参数
    if 'aspect_ratio' in kwargs:
        data['aspect_ratio'] = kwargs['aspect_ratio']
    if 'duration' in kwargs:
        data['duration'] = kwargs.get('duration', '10')
    if 'hd' in kwargs:
        data['hd'] = kwargs['hd']
    if 'watermark' in kwargs:
        data['watermark'] = kwargs['watermark']
    
    try:
        # 打印调试信息
        print(f"[DEBUG] 请求 URL: {url}")
        print(f"[DEBUG] 请求头: {headers}")
        print(f"[DEBUG] 请求数据: {json.dumps(data, ensure_ascii=False, indent=2)}")
        
        response = requests.post(url, json=data, headers=headers, timeout=30)
        
        # 打印响应信息
        print(f"[DEBUG] 响应状态码: {response.status_code}")
        print(f"[DEBUG] 响应头 Content-Type: {response.headers.get('Content-Type', 'N/A')}")
        print(f"[DEBUG] 响应内容前 500 字符: {response.text[:500]}")
        
        # 检查响应状态
        if response.status_code != 200:
            error_msg = f"API 返回错误状态码: {response.status_code}"
            
            # 检查是否是 HTML 响应（通常是错误页面）
            content_type = response.headers.get('Content-Type', '').lower()
            if 'text/html' in content_type:
                error_msg += " (服务器返回了 HTML 页面，可能是端点 URL 不正确或需要认证)"
                # 尝试从 HTML 中提取有用信息
                if '404' in response.text or 'Not Found' in response.text:
                    error_msg += " - 端点不存在 (404)"
                elif '401' in response.text or 'Unauthorized' in response.text:
                    error_msg += " - 认证失败 (401)"
                elif '403' in response.text or 'Forbidden' in response.text:
                    error_msg += " - 访问被拒绝 (403)"
            else:
                try:
                    error_detail = response.json()
                    if isinstance(error_detail, dict) and 'error' in error_detail:
                        error_msg += f" - {error_detail['error']}"
                    elif isinstance(error_detail, dict) and 'message' in error_detail:
                        error_msg += f" - {error_detail['message']}"
                    else:
                        error_msg += f" - {json.dumps(error_detail, ensure_ascii=False)}"
                except:
                    # 如果不是 JSON，尝试获取文本内容
                    error_msg += f" - {response.text[:200]}"
            
            return {'error': error_msg}
        
        # 检查响应内容类型
        content_type = response.headers.get('Content-Type', '').lower()
        if 'text/html' in content_type:
            return {'error': f'API 返回了 HTML 页面而不是 JSON，可能是端点 URL 不正确。实际 URL: {url}'}
        
        # 尝试解析 JSON
        try:
            result = response.json()
            print(f"[DEBUG] 解析成功，返回数据: {json.dumps(result, ensure_ascii=False, indent=2)}")
            return result
        except ValueError as e:
            return {'error': f'API 返回了无效的 JSON 响应: {str(e)}. 响应内容类型: {content_type}, 内容前 500 字符: {response.text[:500]}'}
            
    except requests.exceptions.Timeout:
        return {'error': '请求超时，请稍后重试'}
    except requests.exceptions.ConnectionError as e:
        return {'error': f'无法连接到 API 服务器: {str(e)}，请检查网络连接和 API 地址是否正确'}
    except requests.exceptions.RequestException as e:
        return {'error': f'请求失败: {str(e)}'}


def get_task_status(task_id, api_key, base_url=BASE_URL):
    """查询任务状态"""
    url = f"{base_url}/v2/videos/generations/{task_id}"
    headers = {
        'Authorization': f'Bearer {api_key}'
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=30)
        
        # 检查响应状态
        if response.status_code != 200:
            error_msg = f"API 返回错误状态码: {response.status_code}"
            
            # 检查是否是 HTML 响应
            content_type = response.headers.get('Content-Type', '').lower()
            if 'text/html' in content_type:
                error_msg += " (服务器返回了 HTML 页面，可能是端点 URL 不正确)"
            else:
                try:
                    error_detail = response.json()
                    if isinstance(error_detail, dict) and 'error' in error_detail:
                        error_msg += f" - {error_detail['error']}"
                    elif isinstance(error_detail, dict) and 'message' in error_detail:
                        error_msg += f" - {error_detail['message']}"
                except:
                    error_msg += f" - {response.text[:200]}"
            return {'error': error_msg}
        
        # 检查响应内容类型
        content_type = response.headers.get('Content-Type', '').lower()
        if 'text/html' in content_type:
            return {'error': f'API 返回了 HTML 页面而不是 JSON，可能是端点 URL 不正确。实际 URL: {url}'}
        
        # 尝试解析 JSON
        try:
            return response.json()
        except ValueError as e:
            return {'error': f'API 返回了无效的 JSON 响应: {str(e)}. 响应内容类型: {content_type}, 内容前 500 字符: {response.text[:500]}'}
            
    except requests.exceptions.Timeout:
        return {'error': '请求超时，请稍后重试'}
    except requests.exceptions.ConnectionError as e:
        return {'error': f'无法连接到 API 服务器: {str(e)}，请检查网络连接和 API 地址是否正确'}
    except requests.exceptions.RequestException as e:
        return {'error': f'请求失败: {str(e)}'}


def generate_image(prompt, model, api_key, base_url=BASE_URL, image_file=None, response_format='url', aspect_ratio=None, image_size=None):
    """生成图片（Edits兼容格式）"""
    url = f"{base_url}/v1/images/edits"
    headers = {
        'Authorization': f'Bearer {api_key}'
    }
    
    # 准备 multipart/form-data 数据
    data = {
        'model': model,
        'prompt': prompt,
        'response_format': response_format
    }
    
    if aspect_ratio:
        data['aspect_ratio'] = aspect_ratio
    if image_size:
        data['image_size'] = image_size
    
    files = {}
    if image_file:
        # 如果提供了参考图片，需要确保文件对象正确
        # 重置文件指针到开头
        if hasattr(image_file, 'seek'):
            image_file.seek(0)
        # 获取文件名和内容类型
        filename = getattr(image_file, 'filename', 'image.jpg')
        # 根据文件扩展名确定 MIME 类型
        ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else 'jpg'
        mime_types = {
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'png': 'image/png',
            'gif': 'image/gif',
            'webp': 'image/webp'
        }
        content_type = mime_types.get(ext, 'image/jpeg')
        files['image'] = (filename, image_file, content_type)
        print(f"[DEBUG] 参考图片: filename={filename}, content_type={content_type}")
    
    try:
        print(f"[DEBUG] 生图请求 URL: {url}")
        print(f"[DEBUG] 生图参数: model={model}, prompt={prompt[:50]}..., aspect_ratio={aspect_ratio}, image_size={image_size}")
        print(f"[DEBUG] 是否有参考图片: {image_file is not None}, files={list(files.keys())}")
        
        # 使用 requests-toolbelt 的 MultipartEncoder 来确保正确的 multipart/form-data 格式
        # 这样可以更精确地控制格式，特别是当没有图片时
        try:
            from requests_toolbelt.multipart.encoder import MultipartEncoder
            
            # 构建 multipart 字段
            multipart_fields = {
                'model': model,
                'prompt': prompt,
                'response_format': response_format
            }
            
            if aspect_ratio:
                multipart_fields['aspect_ratio'] = aspect_ratio
            if image_size:
                multipart_fields['image_size'] = image_size
            
            # 只有当有图片时才添加 image 字段
            if image_file:
                if hasattr(image_file, 'seek'):
                    image_file.seek(0)
                filename = getattr(image_file, 'filename', 'image.jpg')
                ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else 'jpg'
                mime_types = {
                    'jpg': 'image/jpeg', 'jpeg': 'image/jpeg',
                    'png': 'image/png', 'gif': 'image/gif', 'webp': 'image/webp'
                }
                content_type = mime_types.get(ext, 'image/jpeg')
                multipart_fields['image'] = (filename, image_file, content_type)
                print(f"[DEBUG] 使用 MultipartEncoder，包含参考图片: {filename}")
            else:
                print(f"[DEBUG] 使用 MultipartEncoder，不包含 image 字段")
            
            # 创建 MultipartEncoder
            encoder = MultipartEncoder(fields=multipart_fields)
            headers['Content-Type'] = encoder.content_type
            
            # 发送请求
            response = requests.post(url, data=encoder, headers=headers, timeout=60)
            
        except ImportError:
            # 如果没有安装 requests-toolbelt，回退到标准方法
            print(f"[DEBUG] requests-toolbelt 未安装，使用标准方法")
            if files:
                response = requests.post(url, data=data, files=files, headers=headers, timeout=60)
            else:
                # 没有图片时，使用空的 files 字典来触发 multipart/form-data
                response = requests.post(url, data=data, files={}, headers=headers, timeout=60)
                print(f"[DEBUG] 没有参考图片，使用空的 files 字典来确保 multipart/form-data 格式")
        
        print(f"[DEBUG] 生图响应状态码: {response.status_code}")
        print(f"[DEBUG] 生图响应头 Content-Type: {response.headers.get('Content-Type', 'N/A')}")
        
        if response.status_code != 200:
            error_msg = f"API 返回错误状态码: {response.status_code}"
            content_type = response.headers.get('Content-Type', '').lower()
            if 'text/html' in content_type:
                error_msg += " (服务器返回了 HTML 页面，可能是端点 URL 不正确)"
            else:
                try:
                    error_detail = response.json()
                    if isinstance(error_detail, dict) and 'error' in error_detail:
                        error_msg += f" - {error_detail['error']}"
                    elif isinstance(error_detail, dict) and 'message' in error_detail:
                        error_msg += f" - {error_detail['message']}"
                except:
                    error_msg += f" - {response.text[:200]}"
            return {'error': error_msg}
        
        content_type = response.headers.get('Content-Type', '').lower()
        if 'text/html' in content_type:
            return {'error': f'API 返回了 HTML 页面而不是 JSON，可能是端点 URL 不正确。实际 URL: {url}'}
        
        try:
            result = response.json()
            print(f"[DEBUG] 生图成功，返回数据: {json.dumps(result, ensure_ascii=False, indent=2)}")
            return result
        except ValueError as e:
            return {'error': f'API 返回了无效的 JSON 响应: {str(e)}. 响应内容前 500 字符: {response.text[:500]}'}
            
    except requests.exceptions.Timeout:
        return {'error': '请求超时，请稍后重试'}
    except requests.exceptions.ConnectionError as e:
        return {'error': f'无法连接到 API 服务器: {str(e)}，请检查网络连接和 API 地址是否正确'}
    except requests.exceptions.RequestException as e:
        return {'error': f'请求失败: {str(e)}'}


@app.route('/generate-image')
def generate_image_page():
    """生图页面"""
    html_template = '''
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI 生图 - Nano-banana</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 1000px;
            margin: 0 auto;
            background: white;
            border-radius: 12px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
            padding: 30px;
        }
        h1 {
            color: #333;
            margin-bottom: 10px;
            text-align: center;
        }
        .nav {
            text-align: center;
            margin-bottom: 30px;
        }
        .nav a {
            color: #667eea;
            text-decoration: none;
            margin: 0 15px;
            padding: 8px 16px;
            border-radius: 6px;
            transition: background 0.3s;
        }
        .nav a:hover {
            background: #f0f0f0;
        }
        .section {
            margin-bottom: 30px;
            padding: 20px;
            background: #f8f9fa;
            border-radius: 8px;
        }
        .section h2 {
            color: #555;
            margin-bottom: 15px;
            font-size: 18px;
        }
        .form-group {
            margin-bottom: 15px;
        }
        label {
            display: block;
            margin-bottom: 5px;
            color: #666;
            font-weight: 500;
        }
        input[type="text"],
        input[type="file"],
        textarea,
        select {
            width: 100%;
            padding: 10px;
            border: 1px solid #ddd;
            border-radius: 6px;
            font-size: 14px;
        }
        textarea {
            min-height: 80px;
            resize: vertical;
        }
        button {
            background: #667eea;
            color: white;
            border: none;
            padding: 12px 24px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 16px;
            font-weight: 500;
            transition: background 0.3s;
        }
        button:hover {
            background: #5568d3;
        }
        button:disabled {
            background: #ccc;
            cursor: not-allowed;
        }
        .btn-secondary {
            background: #6c757d;
        }
        .btn-secondary:hover {
            background: #5a6268;
        }
        .loading {
            display: none;
            margin-top: 20px;
            padding: 15px;
            background: #e7f3ff;
            border-radius: 6px;
            border-left: 4px solid #2196F3;
            text-align: center;
        }
        .loading.show {
            display: block;
        }
        .result {
            display: none;
            margin-top: 20px;
            padding: 20px;
            background: #f0f8f0;
            border-radius: 8px;
            border-left: 4px solid #4CAF50;
        }
        .result.show {
            display: block;
        }
        .result img {
            max-width: 100%;
            border-radius: 8px;
            margin-bottom: 15px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.1);
        }
        .error {
            display: none;
            margin-top: 20px;
            padding: 15px;
            background: #ffebee;
            border-radius: 6px;
            border-left: 4px solid #f44336;
            color: #c62828;
        }
        .error.show {
            display: block;
        }
        .image-preview {
            margin-top: 10px;
            max-width: 300px;
            border-radius: 6px;
        }
        .image-preview img {
            max-width: 100%;
            border-radius: 6px;
        }
        .checkbox-group {
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .checkbox-group input[type="checkbox"] {
            width: auto;
        }
        .image-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
            gap: 20px;
            margin-top: 20px;
        }
        .image-item {
            position: relative;
            border-radius: 8px;
            overflow: hidden;
            box-shadow: 0 4px 12px rgba(0,0,0,0.1);
        }
        .image-item img {
            width: 100%;
            height: auto;
            display: block;
        }
        .image-item .download-btn {
            position: absolute;
            bottom: 10px;
            right: 10px;
            background: rgba(102, 126, 234, 0.9);
            color: white;
            border: none;
            padding: 8px 16px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 14px;
        }
        .image-item .download-btn:hover {
            background: rgba(102, 126, 234, 1);
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>🎨 AI 生图 - Nano-banana</h1>
        <div class="nav">
            <a href="/">视频生成</a>
            <a href="/generate-image">图片生成</a>
        </div>
        
        <!-- API Key 配置 -->
        <div class="section">
            <h2>API 配置</h2>
            <div class="form-group">
                <label for="apiKey">API Key:</label>
                <input type="text" id="apiKey" placeholder="请输入您的 API Key">
            </div>
            <button onclick="saveConfig()" class="btn-secondary">保存配置</button>
            <span id="configStatus"></span>
        </div>
        
        <!-- 参考图片（可选） -->
        <div class="section">
            <h2>参考图片（可选）</h2>
            <div class="form-group">
                <label>上传参考图片（可选，支持多图）</label>
                <input type="file" id="referenceImage" accept="image/*" multiple onchange="handleFileSelect(event)">
                <div id="filePreview" class="image-preview"></div>
            </div>
        </div>
        
        <!-- 生成参数 -->
        <div class="section">
            <h2>生成参数</h2>
            <div class="form-group">
                <label for="prompt">提示词 (Prompt):</label>
                <textarea id="prompt" placeholder="描述您希望生成的图片内容，例如：一只可爱的猫咪在花园里玩耍"></textarea>
            </div>
            <div class="form-group">
                <label for="model">模型:</label>
                <select id="model">
                    <option value="nano-banana">nano-banana（标准版）</option>
                    <option value="nano-banana-hd">nano-banana-hd（高清4K）</option>
                    <option value="nano-banana-2">nano-banana-2（支持4K尺寸）</option>
                </select>
            </div>
            <div class="form-group">
                <label for="aspectRatio">画面比例:</label>
                <select id="aspectRatio">
                    <option value="">默认</option>
                    <option value="1:1">1:1 正方形</option>
                    <option value="2:3">2:3 竖屏</option>
                    <option value="3:2">3:2 横屏</option>
                    <option value="3:4">3:4 竖屏</option>
                    <option value="4:3">4:3 横屏</option>
                    <option value="4:5">4:5 竖屏</option>
                    <option value="5:4">5:4 横屏</option>
                    <option value="9:16">9:16 竖屏</option>
                    <option value="16:9">16:9 横屏</option>
                    <option value="21:9">21:9 超宽屏</option>
                </select>
            </div>
            <div class="form-group">
                <label for="imageSize">图片尺寸（仅 nano-banana-2）:</label>
                <select id="imageSize">
                    <option value="">默认</option>
                    <option value="1K">1K</option>
                    <option value="2K">2K</option>
                    <option value="4K">4K</option>
                </select>
            </div>
            <div class="form-group">
                <label for="responseFormat">返回格式:</label>
                <select id="responseFormat">
                    <option value="url">URL（推荐）</option>
                    <option value="b64_json">Base64</option>
                </select>
            </div>
            <button onclick="generateImage()" id="generateBtn">生成图片</button>
        </div>
        
        <!-- 加载提示 -->
        <div id="loading" class="loading">
            <div>正在生成图片，请稍候...</div>
        </div>
        
        <!-- 错误显示 -->
        <div id="error" class="error"></div>
        
        <!-- 结果显示 -->
        <div id="result" class="result">
            <h2>生成结果</h2>
            <div id="imageContainer"></div>
        </div>
    </div>
    
    <script>
        // 页面加载时读取配置
        window.onload = function() {
            loadConfig();
        };
        
        // 加载配置
        async function loadConfig() {
            try {
                const response = await fetch('/api/config');
                const data = await response.json();
                if (data.api_key) {
                    document.getElementById('apiKey').value = data.api_key;
                }
            } catch (error) {
                console.error('加载配置失败:', error);
            }
        }
        
        // 保存配置
        async function saveConfig() {
            const apiKey = document.getElementById('apiKey').value.trim();
            if (!apiKey) {
                alert('请输入 API Key');
                return;
            }
            
            try {
                const response = await fetch('/api/config', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ api_key: apiKey })
                });
                
                const data = await response.json();
                if (data.success) {
                    document.getElementById('configStatus').innerHTML = 
                        '<span style="color: green; margin-left: 10px;">✓ 配置已保存</span>';
                    setTimeout(() => {
                        document.getElementById('configStatus').innerHTML = '';
                    }, 3000);
                } else {
                    alert('保存失败: ' + (data.error || '未知错误'));
                }
            } catch (error) {
                alert('保存失败: ' + error.message);
            }
        }
        
        // 处理文件选择
        function handleFileSelect(event) {
            const files = event.target.files;
            const preview = document.getElementById('filePreview');
            preview.innerHTML = '';
            
            if (files.length > 0) {
                Array.from(files).forEach(file => {
                    const reader = new FileReader();
                    reader.onload = function(e) {
                        const img = document.createElement('img');
                        img.src = e.target.result;
                        img.style.maxWidth = '200px';
                        img.style.margin = '5px';
                        img.style.borderRadius = '6px';
                        preview.appendChild(img);
                    };
                    reader.readAsDataURL(file);
                });
            }
        }
        
        // 生成图片
        async function generateImage() {
            const apiKey = document.getElementById('apiKey').value.trim();
            if (!apiKey) {
                alert('请先配置 API Key');
                return;
            }
            
            const prompt = document.getElementById('prompt').value.trim();
            if (!prompt) {
                alert('请输入提示词');
                return;
            }
            
            const model = document.getElementById('model').value;
            const aspectRatio = document.getElementById('aspectRatio').value;
            const imageSize = document.getElementById('imageSize').value;
            const responseFormat = document.getElementById('responseFormat').value;
            const referenceFiles = document.getElementById('referenceImage').files;
            
            // 准备 FormData
            const formData = new FormData();
            formData.append('prompt', prompt);
            formData.append('model', model);
            formData.append('response_format', responseFormat);
            
            if (aspectRatio) {
                formData.append('aspect_ratio', aspectRatio);
            }
            if (imageSize) {
                formData.append('image_size', imageSize);
            }
            
            // 添加参考图片（如果有）
            if (referenceFiles.length > 0) {
                Array.from(referenceFiles).forEach(file => {
                    formData.append('image', file);
                });
            }
            
            // 显示加载状态
            document.getElementById('loading').classList.add('show');
            document.getElementById('result').classList.remove('show');
            document.getElementById('error').classList.remove('show');
            document.getElementById('generateBtn').disabled = true;
            
            try {
                const response = await fetch('/api/generate-image', {
                    method: 'POST',
                    body: formData
                });
                
                if (!response.ok) {
                    let errorMsg = `服务器错误 (${response.status})`;
                    try {
                        const errorData = await response.json();
                        if (errorData.error) {
                            errorMsg = errorData.error;
                        }
                    } catch (e) {
                        const text = await response.text();
                        errorMsg += ': ' + (text.substring(0, 200) || '未知错误');
                    }
                    throw new Error(errorMsg);
                }
                
                const data = await response.json();
                
                if (data.error) {
                    throw new Error(data.error);
                }
                
                // 显示结果
                showResult(data);
                
            } catch (error) {
                showError('生成图片失败: ' + error.message);
            } finally {
                document.getElementById('loading').classList.remove('show');
                document.getElementById('generateBtn').disabled = false;
            }
        }
        
        // 显示结果
        function showResult(data) {
            const container = document.getElementById('imageContainer');
            container.innerHTML = '';
            
            // 处理返回的图片数据
            let images = [];
            
            if (data.data && Array.isArray(data.data)) {
                // 如果是数组格式
                images = data.data;
            } else if (data.data && data.data.url) {
                // 如果是单个对象
                images = [data.data];
            } else if (data.url) {
                // 直接是 URL
                images = [{ url: data.url }];
            } else if (data.b64_json) {
                // Base64 格式
                images = [{ b64_json: data.b64_json }];
            }
            
            if (images.length === 0) {
                showError('未找到生成的图片数据');
                return;
            }
            
            // 创建图片网格
            images.forEach((img, index) => {
                const item = document.createElement('div');
                item.className = 'image-item';
                
                if (img.url) {
                    // URL 格式
                    const imgEl = document.createElement('img');
                    imgEl.src = img.url;
                    imgEl.alt = `生成的图片 ${index + 1}`;
                    item.appendChild(imgEl);
                    
                    const downloadBtn = document.createElement('button');
                    downloadBtn.className = 'download-btn';
                    downloadBtn.textContent = '下载';
                    downloadBtn.onclick = () => downloadImage(img.url, `generated-image-${index + 1}.png`);
                    item.appendChild(downloadBtn);
                } else if (img.b64_json) {
                    // Base64 格式
                    const imgEl = document.createElement('img');
                    imgEl.src = 'data:image/png;base64,' + img.b64_json;
                    imgEl.alt = `生成的图片 ${index + 1}`;
                    item.appendChild(imgEl);
                    
                    const downloadBtn = document.createElement('button');
                    downloadBtn.className = 'download-btn';
                    downloadBtn.textContent = '下载';
                    downloadBtn.onclick = () => downloadBase64Image(img.b64_json, `generated-image-${index + 1}.png`);
                    item.appendChild(downloadBtn);
                }
                
                container.appendChild(item);
            });
            
            document.getElementById('result').classList.add('show');
        }
        
        // 下载图片（URL）
        function downloadImage(url, filename) {
            const a = document.createElement('a');
            a.href = url;
            a.download = filename;
            a.target = '_blank';
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
        }
        
        // 下载图片（Base64）
        function downloadBase64Image(b64Data, filename) {
            const link = document.createElement('a');
            link.href = 'data:image/png;base64,' + b64Data;
            link.download = filename;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
        }
        
        // 显示错误
        function showError(message) {
            document.getElementById('error').textContent = message;
            document.getElementById('error').classList.add('show');
        }
    </script>
</body>
</html>
    '''
    return render_template_string(html_template)


@app.route('/api/generate-image', methods=['POST'])
def api_generate_image():
    """API：生成图片"""
    try:
        config = load_config()
        api_key = config.get('api_key', '')
        base_url = config.get('base_url', BASE_URL)
        
        if not api_key:
            return jsonify({'error': '请先配置 API Key'}), 400
        
        prompt = request.form.get('prompt', '').strip()
        if not prompt:
            return jsonify({'error': '提示词不能为空'}), 400
        
        model = request.form.get('model', 'nano-banana')
        response_format = request.form.get('response_format', 'url')
        aspect_ratio = request.form.get('aspect_ratio', '').strip() or None
        image_size = request.form.get('image_size', '').strip() or None
        
        # 处理参考图片
        reference_files = request.files.getlist('image')
        image_file = None
        if reference_files and len(reference_files) > 0:
            # 如果有多张图片，使用第一张
            image_file = reference_files[0]
            # 确保文件对象有效
            if image_file.filename == '':
                image_file = None
        
        print(f"[DEBUG] 收到请求: prompt={prompt[:50]}..., model={model}, 有参考图片={image_file is not None}")
        
        # 调用 API
        result = generate_image(
            prompt=prompt,
            model=model,
            api_key=api_key,
            base_url=base_url,
            image_file=image_file,
            response_format=response_format,
            aspect_ratio=aspect_ratio,
            image_size=image_size
        )
        
        if 'error' in result:
            print(f"[ERROR] 生图失败: {result['error']}")
            return jsonify({'error': result['error']}), 500
        
        print(f"[INFO] 生图成功")
        return jsonify(result)
        
    except Exception as e:
        error_msg = f'服务器内部错误: {str(e)}'
        print(f"[ERROR] {error_msg}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': error_msg}), 500


@app.route('/')
def index():
    """主页面"""
    html_template = '''
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Sora2 图生视频</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 900px;
            margin: 0 auto;
            background: white;
            border-radius: 12px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
            padding: 30px;
        }
        h1 {
            color: #333;
            margin-bottom: 30px;
            text-align: center;
        }
        .section {
            margin-bottom: 30px;
            padding: 20px;
            background: #f8f9fa;
            border-radius: 8px;
        }
        .section h2 {
            color: #555;
            margin-bottom: 15px;
            font-size: 18px;
        }
        .form-group {
            margin-bottom: 15px;
        }
        label {
            display: block;
            margin-bottom: 5px;
            color: #666;
            font-weight: 500;
        }
        input[type="text"],
        input[type="file"],
        textarea,
        select {
            width: 100%;
            padding: 10px;
            border: 1px solid #ddd;
            border-radius: 6px;
            font-size: 14px;
        }
        textarea {
            min-height: 80px;
            resize: vertical;
        }
        button {
            background: #667eea;
            color: white;
            border: none;
            padding: 12px 24px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 16px;
            font-weight: 500;
            transition: background 0.3s;
        }
        button:hover {
            background: #5568d3;
        }
        button:disabled {
            background: #ccc;
            cursor: not-allowed;
        }
        .btn-secondary {
            background: #6c757d;
        }
        .btn-secondary:hover {
            background: #5a6268;
        }
        .progress {
            display: none;
            margin-top: 20px;
            padding: 15px;
            background: #e7f3ff;
            border-radius: 6px;
            border-left: 4px solid #2196F3;
        }
        .progress.show {
            display: block;
        }
        .progress-text {
            margin-bottom: 10px;
            color: #1976D2;
            font-weight: 500;
        }
        .progress-bar {
            width: 100%;
            height: 20px;
            background: #e0e0e0;
            border-radius: 10px;
            overflow: hidden;
        }
        .progress-fill {
            height: 100%;
            background: linear-gradient(90deg, #2196F3, #21CBF3);
            transition: width 0.3s;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-size: 12px;
            font-weight: bold;
        }
        .result {
            display: none;
            margin-top: 20px;
            padding: 20px;
            background: #f0f8f0;
            border-radius: 8px;
            border-left: 4px solid #4CAF50;
        }
        .result.show {
            display: block;
        }
        .result video {
            width: 100%;
            max-width: 800px;
            border-radius: 8px;
            margin-bottom: 15px;
        }
        .error {
            display: none;
            margin-top: 20px;
            padding: 15px;
            background: #ffebee;
            border-radius: 6px;
            border-left: 4px solid #f44336;
            color: #c62828;
        }
        .error.show {
            display: block;
        }
        .image-preview {
            margin-top: 10px;
            max-width: 300px;
            border-radius: 6px;
        }
        .image-preview img {
            max-width: 100%;
            border-radius: 6px;
        }
        .checkbox-group {
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .checkbox-group input[type="checkbox"] {
            width: auto;
        }
        .status-badge {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 500;
            margin-left: 10px;
        }
        .status-success {
            background: #4CAF50;
            color: white;
        }
        .status-progress {
            background: #2196F3;
            color: white;
        }
        .status-failure {
            background: #f44336;
            color: white;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>🎬 Sora2 图生视频生成器</h1>
        <div style="text-align: center; margin-bottom: 20px;">
            <a href="/" style="color: #667eea; text-decoration: none; margin: 0 15px; padding: 8px 16px; border-radius: 6px; background: #f0f0f0;">视频生成</a>
            <a href="/generate-image" style="color: #667eea; text-decoration: none; margin: 0 15px; padding: 8px 16px; border-radius: 6px;">图片生成</a>
            <a href="/history" style="color: #667eea; text-decoration: none; margin: 0 15px; padding: 8px 16px; border-radius: 6px;">📋 历史任务</a>
        </div>
        
        <!-- API Key 配置 -->
        <div class="section">
            <h2>API 配置</h2>
            <div class="form-group">
                <label for="apiKey">API Key:</label>
                <input type="text" id="apiKey" placeholder="请输入您的 API Key">
            </div>
            <button onclick="saveConfig()" class="btn-secondary">保存配置</button>
            <span id="configStatus"></span>
        </div>
        
        <!-- 图片输入 -->
        <div class="section">
            <h2>图片输入（支持多张）</h2>
            <div class="form-group">
                <label>方式一：上传本地图片（可多选）</label>
                <input type="file" id="imageFile" accept="image/*" multiple onchange="handleFileSelect(event)">
                <div id="filePreview" class="image-preview" style="display: flex; flex-wrap: wrap; gap: 10px; margin-top: 10px;"></div>
            </div>
            <div class="form-group">
                <label>方式二：输入图片 URL（每行一个，支持多个）</label>
                <textarea id="imageUrl" placeholder="https://example.com/image1.jpg&#10;https://example.com/image2.jpg" rows="3"></textarea>
            </div>
        </div>
        
        <!-- 生成参数 -->
        <div class="section">
            <h2>生成参数</h2>
            <div class="form-group">
                <label for="prompt">提示词 (Prompt):</label>
                <textarea id="prompt" placeholder="描述您希望生成的视频内容，例如：A cat surfing in sunset, cinematic"></textarea>
            </div>
            <div class="form-group">
                <label for="model">模型:</label>
                <select id="model">
                    <option value="sora-2">sora-2</option>
                    <option value="sora-2-pro">sora-2-pro (支持HD、15s、25s)</option>
                </select>
            </div>
            <div class="form-group">
                <label for="aspectRatio">画面比例:</label>
                <select id="aspectRatio">
                    <option value="16:9">16:9 横屏</option>
                    <option value="9:16">9:16 竖屏</option>
                </select>
            </div>
            <div class="form-group">
                <label for="duration">视频时长 (仅 sora-2-pro):</label>
                <select id="duration">
                    <option value="10">10秒</option>
                    <option value="15">15秒</option>
                    <option value="25">25秒</option>
                </select>
            </div>
            <div class="form-group">
                <div class="checkbox-group">
                    <input type="checkbox" id="hd">
                    <label for="hd" style="display: inline; margin: 0;">高清模式 (HD) - 仅 sora-2-pro，生成速度较慢</label>
                </div>
            </div>
            <div class="form-group">
                <div class="checkbox-group">
                    <input type="checkbox" id="watermark" checked>
                    <label for="watermark" style="display: inline; margin: 0;">添加水印</label>
                </div>
            </div>
            <button onclick="submitTask()" id="submitBtn">提交生成任务</button>
        </div>
        
        <!-- 进度显示 -->
        <div id="progress" class="progress">
            <div class="progress-text" id="progressText">任务提交中...</div>
            <div class="progress-bar">
                <div class="progress-fill" id="progressFill" style="width: 0%">0%</div>
            </div>
            <div id="taskStatus" style="margin-top: 10px; color: #666;"></div>
        </div>
        
        <!-- 错误显示 -->
        <div id="error" class="error"></div>
        
        <!-- 结果显示 -->
        <div id="result" class="result">
            <h2>生成结果</h2>
            <video id="videoPlayer" controls></video>
            <div>
                <button onclick="downloadVideo()" class="btn-secondary">下载视频</button>
            </div>
        </div>
    </div>
    
    <script>
        let currentTaskId = null;
        let currentVideoUrl = null;
        let pollInterval = 2000; // 初始2秒
        let pollTimer = null;
        let startTime = null;
        const MAX_TIMEOUT = 30 * 60 * 1000; // 30分钟
        
        // 页面加载时读取配置
        window.onload = function() {
            loadConfig();
        };
        
        // 加载配置
        async function loadConfig() {
            try {
                const response = await fetch('/api/config');
                const data = await response.json();
                if (data.api_key) {
                    document.getElementById('apiKey').value = data.api_key;
                }
            } catch (error) {
                console.error('加载配置失败:', error);
            }
        }
        
        // 保存配置
        async function saveConfig() {
            const apiKey = document.getElementById('apiKey').value.trim();
            if (!apiKey) {
                alert('请输入 API Key');
                return;
            }
            
            try {
                const response = await fetch('/api/config', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ api_key: apiKey })
                });
                
                const data = await response.json();
                if (data.success) {
                    document.getElementById('configStatus').innerHTML = 
                        '<span class="status-badge status-success">配置已保存</span>';
                    setTimeout(() => {
                        document.getElementById('configStatus').innerHTML = '';
                    }, 3000);
                } else {
                    alert('保存失败: ' + (data.error || '未知错误'));
                }
            } catch (error) {
                alert('保存失败: ' + error.message);
            }
        }
        
        // 存储选中的文件
        let selectedFiles = [];
        
        // 处理文件选择
        function handleFileSelect(event) {
            const files = Array.from(event.target.files);
            selectedFiles = files;
            const preview = document.getElementById('filePreview');
            preview.innerHTML = '';
            
            files.forEach((file, index) => {
                const reader = new FileReader();
                reader.onload = function(e) {
                    const div = document.createElement('div');
                    div.style.position = 'relative';
                    div.style.display = 'inline-block';
                    div.style.margin = '5px';
                    div.innerHTML = `
                        <img src="${e.target.result}" alt="预览" style="max-width: 150px; max-height: 150px; border-radius: 6px; border: 2px solid #ddd;">
                        <button onclick="removeFile(${index})" style="position: absolute; top: 5px; right: 5px; background: #f44336; color: white; border: none; border-radius: 50%; width: 24px; height: 24px; cursor: pointer; font-size: 16px; line-height: 1;">×</button>
                    `;
                    preview.appendChild(div);
                };
                reader.readAsDataURL(file);
            });
        }
        
        // 移除文件
        function removeFile(index) {
            selectedFiles.splice(index, 1);
            const input = document.getElementById('imageFile');
            const dt = new DataTransfer();
            selectedFiles.forEach(file => dt.items.add(file));
            input.files = dt.files;
            handleFileSelect({target: input});
        }
        
        // 提交任务
        async function submitTask() {
            const apiKey = document.getElementById('apiKey').value.trim();
            if (!apiKey) {
                alert('请先配置 API Key');
                return;
            }
            
            const prompt = document.getElementById('prompt').value.trim();
            if (!prompt) {
                alert('请输入提示词');
                return;
            }
            
            // 获取图片
            let images = [];
            const imageFiles = Array.from(document.getElementById('imageFile').files);
            const imageUrlText = document.getElementById('imageUrl').value.trim();
            
            // 处理本地文件上传
            if (imageFiles.length > 0) {
                for (const file of imageFiles) {
                    const formData = new FormData();
                    formData.append('file', file);
                    
                    try {
                        const uploadResponse = await fetch('/api/upload', {
                            method: 'POST',
                            body: formData
                        });
                        const uploadData = await uploadResponse.json();
                        if (uploadData.success) {
                            images.push(uploadData.url);
                        } else {
                            alert('图片上传失败: ' + (uploadData.error || '未知错误'));
                            return;
                        }
                    } catch (error) {
                        alert('图片上传失败: ' + error.message);
                        return;
                    }
                }
            }
            
            // 处理URL输入（支持多行，每行一个URL）
            if (imageUrlText) {
                const urls = imageUrlText.split('\n')
                    .map(url => url.trim())
                    .filter(url => url.length > 0);
                images.push(...urls);
            }
            
            if (images.length === 0) {
                alert('请上传图片或输入图片 URL');
                return;
            }
            
            // 准备参数
            const model = document.getElementById('model').value;
            const aspectRatio = document.getElementById('aspectRatio').value;
            const duration = document.getElementById('duration').value;
            const hd = document.getElementById('hd').checked;
            const watermark = document.getElementById('watermark').checked;
            
            const params = {
                prompt: prompt,
                model: model,
                images: images,
                aspect_ratio: aspectRatio,
                watermark: watermark
            };
            
            // 仅 sora-2-pro 支持这些参数
            if (model === 'sora-2-pro') {
                params.duration = duration;
                if (hd) {
                    params.hd = true;
                }
            }
            
            // 显示进度
            document.getElementById('progress').classList.add('show');
            document.getElementById('result').classList.remove('show');
            document.getElementById('error').classList.remove('show');
            document.getElementById('submitBtn').disabled = true;
            document.getElementById('progressFill').style.width = '10%';
            document.getElementById('progressText').textContent = '正在提交任务...';
            
            try {
                const response = await fetch('/api/submit', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify(params)
                });
                
                // 检查响应状态
                if (!response.ok) {
                    let errorMsg = `服务器错误 (${response.status})`;
                    try {
                        const errorData = await response.json();
                        if (errorData.error) {
                            errorMsg = errorData.error;
                        }
                    } catch (e) {
                        const text = await response.text();
                        errorMsg += ': ' + (text.substring(0, 200) || '未知错误');
                    }
                    throw new Error(errorMsg);
                }
                
                // 尝试解析 JSON
                let data;
                try {
                    data = await response.json();
                } catch (e) {
                    const text = await response.text();
                    throw new Error('服务器返回了无效的响应: ' + text.substring(0, 200));
                }
                
                if (data.error) {
                    throw new Error(data.error);
                }
                
                if (data.task_id) {
                    currentTaskId = data.task_id;
                    startTime = Date.now();
                    pollInterval = 2000; // 重置为2秒
                    document.getElementById('progressText').textContent = '任务已提交，正在处理...';
                    document.getElementById('progressFill').style.width = '20%';
                    startPolling();
                } else {
                    throw new Error('未收到任务ID，响应: ' + JSON.stringify(data));
                }
            } catch (error) {
                showError('提交任务失败: ' + error.message);
                document.getElementById('progress').classList.remove('show');
                document.getElementById('submitBtn').disabled = false;
            }
        }
        
        // 开始轮询
        function startPolling() {
            if (pollTimer) {
                clearTimeout(pollTimer);
            }
            
            pollTimer = setTimeout(async () => {
                if (!currentTaskId) return;
                
                // 检查超时
                if (Date.now() - startTime > MAX_TIMEOUT) {
                    showError('任务超时（超过30分钟）');
                    stopPolling();
                    return;
                }
                
                try {
                    const response = await fetch(`/api/status/${currentTaskId}`);
                    const data = await response.json();
                    
                    if (data.error) {
                        throw new Error(data.error);
                    }
                    
                    const status = data.status;
                    const progress = data.progress || '0%';
                    const progressNum = parseInt(progress) || 0;
                    
                    document.getElementById('progressFill').style.width = progressNum + '%';
                    document.getElementById('progressFill').textContent = progress;
                    document.getElementById('taskStatus').innerHTML = 
                        `状态: <span class="status-badge status-${status.toLowerCase()}">${status}</span>`;
                    
                    if (status === 'SUCCESS') {
                        stopPolling();
                        if (data.data && data.data.output) {
                            currentVideoUrl = data.data.output;
                            showResult(data.data.output);
                        } else if (data.data && data.data.outputs && data.data.outputs.length > 0) {
                            currentVideoUrl = data.data.outputs[0];
                            showResult(data.data.outputs[0]);
                        } else {
                            showError('任务成功但未找到视频URL');
                        }
                    } else if (status === 'FAILURE') {
                        stopPolling();
                        showError('任务失败: ' + (data.fail_reason || '未知原因'));
                    } else {
                        // 继续轮询，指数退避
                        document.getElementById('progressText').textContent = 
                            `处理中... (${progress})`;
                        pollInterval = Math.min(pollInterval * 2, 8000); // 2s -> 4s -> 8s
                        startPolling();
                    }
                } catch (error) {
                    console.error('查询状态失败:', error);
                    // 继续轮询
                    pollInterval = Math.min(pollInterval * 2, 8000);
                    startPolling();
                }
            }, pollInterval);
        }
        
        // 停止轮询
        function stopPolling() {
            if (pollTimer) {
                clearTimeout(pollTimer);
                pollTimer = null;
            }
            document.getElementById('submitBtn').disabled = false;
            document.getElementById('progress').classList.remove('show');
        }
        
        // 显示结果
        function showResult(videoUrl) {
            document.getElementById('videoPlayer').src = videoUrl;
            document.getElementById('result').classList.add('show');
            document.getElementById('progressText').textContent = '生成完成！';
            document.getElementById('progressFill').style.width = '100%';
            document.getElementById('progressFill').textContent = '100%';
        }
        
        // 显示错误
        function showError(message) {
            document.getElementById('error').textContent = message;
            document.getElementById('error').classList.add('show');
            document.getElementById('progress').classList.remove('show');
            document.getElementById('submitBtn').disabled = false;
        }
        
        // 下载视频
        function downloadVideo() {
            if (currentVideoUrl) {
                const a = document.createElement('a');
                a.href = currentVideoUrl;
                a.download = `sora2-video-${currentTaskId || Date.now()}.mp4`;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
            }
        }
    </script>
</body>
</html>
    '''
    return render_template_string(html_template)


@app.route('/api/config', methods=['GET'])
def get_config():
    """获取配置"""
    config = load_config()
    return jsonify(config)


@app.route('/api/config', methods=['POST'])
def set_config():
    """保存配置"""
    data = request.json
    config = load_config()
    
    if 'api_key' in data:
        config['api_key'] = data['api_key']
    if 'base_url' in data:
        config['base_url'] = data.get('base_url', BASE_URL)
    
    save_config(config)
    return jsonify({'success': True})


@app.route('/api/upload', methods=['POST'])
def upload_file():
    """上传图片文件"""
    if 'file' not in request.files:
        return jsonify({'success': False, 'error': '没有文件'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'success': False, 'error': '文件名为空'}), 400
    
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        # 添加时间戳避免重名
        timestamp = int(time.time())
        filename = f"{timestamp}_{filename}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        # 返回可访问的URL
        url = f"/uploads/{filename}"
        return jsonify({'success': True, 'url': url, 'filename': filename})
    
    return jsonify({'success': False, 'error': '不支持的文件类型'}), 400


@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """访问上传的文件"""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)


@app.route('/api/submit', methods=['POST'])
def submit():
    """提交视频生成任务"""
    try:
        config = load_config()
        api_key = config.get('api_key', '')
        base_url = config.get('base_url', BASE_URL)
        
        if not api_key:
            return jsonify({'error': '请先配置 API Key'}), 400
        
        if not request.json:
            return jsonify({'error': '请求数据格式错误，需要 JSON 格式'}), 400
        
        data = request.json
        prompt = data.get('prompt', '')
        model = data.get('model', 'sora-2')
        images = data.get('images', [])
        
        if not prompt:
            return jsonify({'error': '提示词不能为空'}), 400
        
        if not images:
            return jsonify({'error': '请提供至少一张图片'}), 400
        
        # 处理图片：本地文件转换为 base64，URL 保持不变
        processed_images = []
        for img in images:
            if img.startswith('/uploads/'):
                # 本地文件：读取并转换为 base64
                filename = img.replace('/uploads/', '')
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                
                if not os.path.exists(filepath):
                    return jsonify({'error': f'图片文件不存在: {filename}'}), 400
                
                try:
                    # 读取文件并转换为 base64
                    with open(filepath, 'rb') as f:
                        image_data = f.read()
                        # 根据文件扩展名确定 MIME 类型
                        ext = filename.rsplit('.', 1)[-1].lower()
                        mime_types = {
                            'jpg': 'image/jpeg',
                            'jpeg': 'image/jpeg',
                            'png': 'image/png',
                            'gif': 'image/gif',
                            'webp': 'image/webp'
                        }
                        mime_type = mime_types.get(ext, 'image/jpeg')
                        # 转换为 base64 格式：data:image/jpeg;base64,xxxxx
                        base64_str = base64.b64encode(image_data).decode('utf-8')
                        base64_url = f'data:{mime_type};base64,{base64_str}'
                        processed_images.append(base64_url)
                        print(f"[INFO] 本地图片已转换为 base64: {filename} ({len(base64_str)} 字符)")
                except Exception as e:
                    return jsonify({'error': f'读取图片文件失败: {str(e)}'}), 500
            else:
                # 外部 URL：直接使用
                processed_images.append(img)
        
        # 准备参数
        kwargs = {}
        if 'aspect_ratio' in data:
            kwargs['aspect_ratio'] = data['aspect_ratio']
        if 'duration' in data:
            kwargs['duration'] = data['duration']
        if 'hd' in data:
            kwargs['hd'] = data['hd']
        if 'watermark' in data:
            kwargs['watermark'] = data['watermark']
        
        # 调用 API
        result = submit_task(prompt, model, processed_images, api_key, base_url, **kwargs)
        
        if 'error' in result:
            # 记录错误日志
            print(f"[ERROR] 提交任务失败: {result['error']}")
            return jsonify({'error': result['error']}), 500
        
        # 记录成功日志并保存到历史
        if 'task_id' in result:
            print(f"[INFO] 任务提交成功: task_id={result['task_id']}")
            # 保存任务到历史记录
            task_data = {
                'task_id': result['task_id'],
                'prompt': prompt,
                'model': model,
                'images': images,  # 保存原始图片列表
                'aspect_ratio': data.get('aspect_ratio'),
                'duration': data.get('duration'),
                'hd': data.get('hd', False),
                'watermark': data.get('watermark', False),
                'submit_time': int(time.time()),
                'status': 'SUBMITTED',
                'progress': '0%',
                'result': None
            }
            save_task(task_data)
        
        return jsonify(result)
        
    except Exception as e:
        # 捕获所有未预期的错误
        error_msg = f'服务器内部错误: {str(e)}'
        print(f"[ERROR] {error_msg}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': error_msg}), 500


@app.route('/api/status/<task_id>', methods=['GET'])
def status(task_id):
    """查询任务状态"""
    config = load_config()
    api_key = config.get('api_key', '')
    base_url = config.get('base_url', BASE_URL)
    
    if not api_key:
        return jsonify({'error': '请先配置 API Key'}), 400
    
    result = get_task_status(task_id, api_key, base_url)
    
    if 'error' in result:
        return jsonify({'error': result['error']}), 500
    
    # 更新任务历史记录
    if 'task_id' in result:
        updates = {
            'status': result.get('status', 'UNKNOWN'),
            'progress': result.get('progress', '0%'),
            'fail_reason': result.get('fail_reason', ''),
            'submit_time': result.get('submit_time'),
            'start_time': result.get('start_time'),
            'finish_time': result.get('finish_time')
        }
        if result.get('data'):
            if result['data'].get('output'):
                updates['result'] = result['data']['output']
            elif result['data'].get('outputs'):
                updates['result'] = result['data']['outputs']
        update_task(task_id, updates)
    
    return jsonify(result)


@app.route('/api/tasks', methods=['GET'])
def get_tasks():
    """获取所有任务列表"""
    tasks = load_tasks()
    # 按提交时间倒序排列
    tasks.sort(key=lambda x: x.get('submit_time', 0), reverse=True)
    return jsonify({'tasks': tasks})


@app.route('/api/task/<task_id>', methods=['GET'])
def get_task_api(task_id):
    """获取单个任务详情"""
    task = get_task(task_id)
    if task:
        return jsonify(task)
    return jsonify({'error': '任务不存在'}), 404


@app.route('/api/task/<task_id>/delete', methods=['POST'])
def delete_task_api(task_id):
    """删除任务"""
    tasks = load_tasks()
    tasks = [t for t in tasks if t.get('task_id') != task_id]
    save_tasks(tasks)
    return jsonify({'success': True})


@app.route('/history')
def history():
    """历史任务列表页面"""
    html_template = '''
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>任务历史 - Sora2 图生视频</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            border-radius: 12px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
            padding: 30px;
        }
        h1 {
            color: #333;
            margin-bottom: 20px;
        }
        .nav {
            margin-bottom: 20px;
        }
        .nav a {
            color: #667eea;
            text-decoration: none;
            margin-right: 20px;
        }
        .nav a:hover {
            text-decoration: underline;
        }
        .task-item {
            border: 1px solid #ddd;
            border-radius: 8px;
            padding: 20px;
            margin-bottom: 15px;
            background: #f8f9fa;
        }
        .task-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
        }
        .task-id {
            font-family: monospace;
            color: #666;
            font-size: 14px;
        }
        .task-status {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 500;
        }
        .status-success { background: #4CAF50; color: white; }
        .status-progress { background: #2196F3; color: white; }
        .status-failure { background: #f44336; color: white; }
        .status-submitted { background: #ff9800; color: white; }
        .task-prompt {
            margin: 10px 0;
            color: #333;
            font-weight: 500;
        }
        .task-info {
            display: flex;
            gap: 20px;
            margin: 10px 0;
            font-size: 14px;
            color: #666;
        }
        .task-actions {
            margin-top: 15px;
        }
        .task-actions button {
            background: #667eea;
            color: white;
            border: none;
            padding: 8px 16px;
            border-radius: 6px;
            cursor: pointer;
            margin-right: 10px;
            font-size: 14px;
        }
        .task-actions button:hover {
            background: #5568d3;
        }
        .btn-danger {
            background: #f44336;
        }
        .btn-danger:hover {
            background: #d32f2f;
        }
        .empty {
            text-align: center;
            padding: 40px;
            color: #999;
        }
        .task-images {
            display: flex;
            gap: 10px;
            margin: 10px 0;
            flex-wrap: wrap;
        }
        .task-images img {
            max-width: 100px;
            max-height: 100px;
            border-radius: 6px;
            border: 1px solid #ddd;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>📋 任务历史</h1>
        <div class="nav">
            <a href="/">← 返回首页</a>
        </div>
        <div id="tasksList"></div>
    </div>
    
    <script>
        async function loadTasks() {
            try {
                const response = await fetch('/api/tasks');
                const data = await response.json();
                displayTasks(data.tasks || []);
            } catch (error) {
                document.getElementById('tasksList').innerHTML = 
                    '<div class="empty">加载任务列表失败: ' + error.message + '</div>';
            }
        }
        
        function displayTasks(tasks) {
            const container = document.getElementById('tasksList');
            if (tasks.length === 0) {
                container.innerHTML = '<div class="empty">暂无任务历史</div>';
                return;
            }
            
            container.innerHTML = tasks.map(task => {
                const status = task.status || 'UNKNOWN';
                const statusClass = 'status-' + status.toLowerCase().replace('_', '-');
                const statusText = {
                    'SUBMITTED': '已提交',
                    'QUEUED': '队列中',
                    'IN_PROGRESS': '处理中',
                    'SUCCESS': '成功',
                    'FAILURE': '失败'
                }[status] || status;
                
                const submitTime = task.submit_time ? 
                    new Date(task.submit_time * 1000).toLocaleString('zh-CN') : '未知';
                
                const images = Array.isArray(task.images) ? task.images : [];
                const imagesHtml = images.length > 0 ? `
                    <div class="task-images">
                        ${images.map(img => {
                            if (img.startsWith('data:')) {
                                return `<img src="${img}" alt="图片">`;
                            } else if (img.startsWith('/uploads/')) {
                                return `<img src="${img}" alt="图片">`;
                            } else {
                                return `<img src="${img}" alt="图片" onerror="this.style.display='none'">`;
                            }
                        }).join('')}
                    </div>
                ` : '';
                
                return `
                    <div class="task-item">
                        <div class="task-header">
                            <div>
                                <div class="task-id">任务ID: ${task.task_id || 'N/A'}</div>
                                <div class="task-prompt">${task.prompt || '无提示词'}</div>
                            </div>
                            <span class="task-status ${statusClass}">${statusText}</span>
                        </div>
                        ${imagesHtml}
                        <div class="task-info">
                            <span>模型: ${task.model || 'N/A'}</span>
                            <span>比例: ${task.aspect_ratio || 'N/A'}</span>
                            <span>提交时间: ${submitTime}</span>
                            ${task.progress ? `<span>进度: ${task.progress}</span>` : ''}
                        </div>
                        ${task.result ? `
                            <div style="margin: 10px 0;">
                                <video src="${task.result}" controls style="max-width: 100%; border-radius: 6px;"></video>
                            </div>
                        ` : ''}
                        ${task.fail_reason ? `
                            <div style="color: #f44336; margin: 10px 0;">失败原因: ${task.fail_reason}</div>
                        ` : ''}
                        <div class="task-actions">
                            <button onclick="viewTask('${task.task_id}')">查看详情</button>
                            <button onclick="deleteTask('${task.task_id}')" class="btn-danger">删除</button>
                        </div>
                    </div>
                `;
            }).join('');
        }
        
        function viewTask(taskId) {
            window.location.href = '/task/' + taskId;
        }
        
        async function deleteTask(taskId) {
            if (!confirm('确定要删除这个任务吗？')) {
                return;
            }
            try {
                const response = await fetch('/api/task/' + taskId + '/delete', {
                    method: 'POST'
                });
                const data = await response.json();
                if (data.success) {
                    loadTasks();
                } else {
                    alert('删除失败');
                }
            } catch (error) {
                alert('删除失败: ' + error.message);
            }
        }
        
        window.onload = loadTasks;
    </script>
</body>
</html>
    '''
    return render_template_string(html_template)


@app.route('/task/<task_id>')
def task_detail(task_id):
    """任务详情页面"""
    task = get_task(task_id)
    if not task:
        return "任务不存在", 404
    
    html_template = '''
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>任务详情 - Sora2 图生视频</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 1000px;
            margin: 0 auto;
            background: white;
            border-radius: 12px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
            padding: 30px;
        }
        h1 {
            color: #333;
            margin-bottom: 20px;
        }
        .nav {
            margin-bottom: 20px;
        }
        .nav a {
            color: #667eea;
            text-decoration: none;
            margin-right: 20px;
        }
        .nav a:hover {
            text-decoration: underline;
        }
        .detail-section {
            margin-bottom: 30px;
            padding: 20px;
            background: #f8f9fa;
            border-radius: 8px;
        }
        .detail-section h2 {
            color: #555;
            margin-bottom: 15px;
            font-size: 18px;
        }
        .detail-item {
            margin-bottom: 10px;
        }
        .detail-label {
            font-weight: 500;
            color: #666;
            display: inline-block;
            width: 120px;
        }
        .detail-value {
            color: #333;
        }
        .task-images {
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
            margin-top: 10px;
        }
        .task-images img {
            max-width: 200px;
            max-height: 200px;
            border-radius: 6px;
            border: 1px solid #ddd;
        }
        .task-video {
            margin-top: 10px;
        }
        .task-video video {
            max-width: 100%;
            border-radius: 6px;
        }
        .status-badge {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 500;
        }
        .status-success { background: #4CAF50; color: white; }
        .status-progress { background: #2196F3; color: white; }
        .status-failure { background: #f44336; color: white; }
        .status-submitted { background: #ff9800; color: white; }
    </style>
</head>
<body>
    <div class="container">
        <h1>📄 任务详情</h1>
        <div class="nav">
            <a href="/">← 返回首页</a>
            <a href="/history">← 返回历史列表</a>
        </div>
        
        <div class="detail-section">
            <h2>基本信息</h2>
            <div class="detail-item">
                <span class="detail-label">任务ID:</span>
                <span class="detail-value" id="taskId"></span>
            </div>
            <div class="detail-item">
                <span class="detail-label">状态:</span>
                <span class="detail-value" id="taskStatus"></span>
            </div>
            <div class="detail-item">
                <span class="detail-label">进度:</span>
                <span class="detail-value" id="taskProgress"></span>
            </div>
            <div class="detail-item">
                <span class="detail-label">提交时间:</span>
                <span class="detail-value" id="submitTime"></span>
            </div>
            <div class="detail-item">
                <span class="detail-label">开始时间:</span>
                <span class="detail-value" id="startTime"></span>
            </div>
            <div class="detail-item">
                <span class="detail-label">完成时间:</span>
                <span class="detail-value" id="finishTime"></span>
            </div>
        </div>
        
        <div class="detail-section">
            <h2>生成参数</h2>
            <div class="detail-item">
                <span class="detail-label">提示词:</span>
                <span class="detail-value" id="prompt"></span>
            </div>
            <div class="detail-item">
                <span class="detail-label">模型:</span>
                <span class="detail-value" id="model"></span>
            </div>
            <div class="detail-item">
                <span class="detail-label">画面比例:</span>
                <span class="detail-value" id="aspectRatio"></span>
            </div>
            <div class="detail-item">
                <span class="detail-label">视频时长:</span>
                <span class="detail-value" id="duration"></span>
            </div>
            <div class="detail-item">
                <span class="detail-label">高清模式:</span>
                <span class="detail-value" id="hd"></span>
            </div>
            <div class="detail-item">
                <span class="detail-label">水印:</span>
                <span class="detail-value" id="watermark"></span>
            </div>
        </div>
        
        <div class="detail-section">
            <h2>输入图片</h2>
            <div class="task-images" id="taskImages"></div>
        </div>
        
        <div class="detail-section" id="resultSection" style="display: none;">
            <h2>生成结果</h2>
            <div class="task-video" id="taskVideo"></div>
        </div>
        
        <div class="detail-section" id="errorSection" style="display: none;">
            <h2>错误信息</h2>
            <div style="color: #f44336;" id="errorMessage"></div>
        </div>
    </div>
    
    <script>
        const taskData = {{ task_data | safe }};
        
        function formatTime(timestamp) {
            if (!timestamp) return 'N/A';
            return new Date(timestamp * 1000).toLocaleString('zh-CN');
        }
        
        function displayTask() {
            document.getElementById('taskId').textContent = taskData.task_id || 'N/A';
            
            const status = taskData.status || 'UNKNOWN';
            const statusText = {
                'SUBMITTED': '已提交',
                'QUEUED': '队列中',
                'IN_PROGRESS': '处理中',
                'SUCCESS': '成功',
                'FAILURE': '失败'
            }[status] || status;
            const statusClass = 'status-' + status.toLowerCase().replace('_', '-');
            document.getElementById('taskStatus').innerHTML = 
                `<span class="status-badge ${statusClass}">${statusText}</span>`;
            
            document.getElementById('taskProgress').textContent = taskData.progress || '0%';
            document.getElementById('submitTime').textContent = formatTime(taskData.submit_time);
            document.getElementById('startTime').textContent = formatTime(taskData.start_time);
            document.getElementById('finishTime').textContent = formatTime(taskData.finish_time);
            
            document.getElementById('prompt').textContent = taskData.prompt || 'N/A';
            document.getElementById('model').textContent = taskData.model || 'N/A';
            document.getElementById('aspectRatio').textContent = taskData.aspect_ratio || 'N/A';
            document.getElementById('duration').textContent = (taskData.duration || '10') + '秒';
            document.getElementById('hd').textContent = taskData.hd ? '是' : '否';
            document.getElementById('watermark').textContent = taskData.watermark ? '是' : '否';
            
            // 显示图片
            const images = Array.isArray(taskData.images) ? taskData.images : [];
            const imagesContainer = document.getElementById('taskImages');
            if (images.length > 0) {
                imagesContainer.innerHTML = images.map(img => {
                    if (img.startsWith('data:')) {
                        return `<img src="${img}" alt="图片">`;
                    } else if (img.startsWith('/uploads/')) {
                        return `<img src="${img}" alt="图片">`;
                    } else {
                        return `<img src="${img}" alt="图片" onerror="this.style.display='none'">`;
                    }
                }).join('');
            } else {
                imagesContainer.innerHTML = '<div>无图片</div>';
            }
            
            // 显示结果
            if (taskData.result) {
                document.getElementById('resultSection').style.display = 'block';
                document.getElementById('taskVideo').innerHTML = 
                    `<video src="${taskData.result}" controls style="max-width: 100%;"></video>`;
            }
            
            // 显示错误
            if (taskData.fail_reason) {
                document.getElementById('errorSection').style.display = 'block';
                document.getElementById('errorMessage').textContent = taskData.fail_reason;
            }
        }
        
        window.onload = displayTask;
    </script>
</body>
</html>
    '''
    return render_template_string(html_template, task_data=json.dumps(task, ensure_ascii=False))


if __name__ == '__main__':
    print("=" * 50)
    print("Sora2 图生视频 Web 应用")
    print("=" * 50)
    print("访问地址: http://127.0.0.1:5050")
    print("=" * 50)
    app.run(debug=True, host='0.0.0.0', port=5050)

