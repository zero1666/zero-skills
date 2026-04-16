#!/usr/bin/env python3
"""
企业微信文档下载脚本
支持下载文档(DOCX)、表格(XLSX)、演示(PPTX)
"""

import sys
import json
import time
import argparse
import requests
from pathlib import Path


def parse_cookie_file(cookie_file):
    """解析 cookie 文件，返回 cookie 字典"""
    with open(cookie_file, 'r') as f:
        cookie_str = f.read().strip()
    
    cookies = {}
    for item in cookie_str.split(';'):
        item = item.strip()
        if '=' in item:
            key, value = item.split('=', 1)
            cookies[key] = value
    return cookies


def get_doc_type(doc_id):
    """根据文档ID判断文档类型"""
    if doc_id.startswith('w3_'):
        return 'doc', 'docx'
    elif doc_id.startswith('e3_'):
        return 'sheet', 'xlsx'
    elif doc_id.startswith('p3_'):
        return 'slide', 'pptx'
    else:
        return 'unknown', 'bin'


def export_document(doc_id, doc_type, session):
    """发起文档导出请求"""
    from urllib.parse import urlencode
    
    url = "https://doc.weixin.qq.com/v1/export/export_office"
    
    # 使用表单格式(application/x-www-form-urlencoded)
    data = urlencode({
        'docId': doc_id,  # 注意：使用驼峰命名 docId
        'version': '2',
        'content': '',
        'comments': '',
        'objectMapping': '{"hinaMappings":[]}',
        'switches': '{"embedFonts":false}',
        'captchaTicket': '',
        'captchaRandstr': ''
    })
    
    headers = {
        'accept': '*/*',
        'content-type': 'application/x-www-form-urlencoded',
        'origin': 'https://doc.weixin.qq.com',
        'referer': f'https://doc.weixin.qq.com/{doc_type}/{doc_id}',
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
    }
    
    response = session.post(url, data=data, headers=headers)
    
    if response.status_code != 200:
        raise Exception(f"导出请求失败: HTTP {response.status_code}")
    
    result = response.json()
    
    if result.get('ret') != 0:
        raise Exception(f"导出请求失败: {result.get('msg', '未知错误')}")
    
    operation_id = result.get('operationId')
    if not operation_id:
        raise Exception("导出请求未返回operationId")
    
    return operation_id


def query_export_progress(operation_id, doc_type, doc_id, session):
    """查询导出进度"""
    url = "https://doc.weixin.qq.com/v1/export/query_progress"
    
    timestamp = int(time.time() * 1000)
    
    headers = {
        'accept': 'application/json, text/plain, */*',
        'referer': f'https://doc.weixin.qq.com/{doc_type}/{doc_id}',
        'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
    }
    
    params = {
        'operationId': operation_id,
        'timestamp': timestamp
    }
    
    response = session.get(url, params=params, headers=headers)
    
    if response.status_code != 200:
        raise Exception(f"查询进度失败: HTTP {response.status_code}")
    
    result = response.json()
    
    if result.get('ret') != 0:
        raise Exception(f"查询进度失败: {result.get('msg', '未知错误')}")
    
    return result


def download_file(download_url, output_path):
    """下载文件"""
    response = requests.get(download_url, stream=True)
    response.raise_for_status()
    
    total_size = int(response.headers.get('content-length', 0))
    downloaded = 0
    
    with open(output_path, 'wb') as f:
        for chunk in response.iter_content(chunk_size=8192):
            if chunk:
                f.write(chunk)
                downloaded += len(chunk)
                if total_size > 0:
                    progress = downloaded / total_size * 100
                    print(f"\r下载进度: {progress:.1f}% ({downloaded}/{total_size} bytes)", end='')
    
    print()  # 换行


def main():
    parser = argparse.ArgumentParser(description='企业微信文档下载工具')
    parser.add_argument('doc_id', help='文档ID，例如: e3_xxx')
    parser.add_argument('--output', '-o', required=True, help='输出文件路径')
    parser.add_argument('--cookies-file', '-c', required=True, help='Cookie文件路径')
    parser.add_argument('--max-wait', type=int, default=60, help='最大等待时间（秒），默认60秒')
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("企业微信文档下载工具")
    print("=" * 60)
    print(f"文档ID: {args.doc_id}")
    
    # 解析 cookie 并创建 session
    try:
        cookies = parse_cookie_file(args.cookies_file)
        session = requests.Session()
        for key, value in cookies.items():
            session.cookies.set(key, value)
    except Exception as e:
        print(f"❌ Cookie文件读取失败: {e}")
        return 1
    
    # 判断文档类型
    doc_type, file_ext = get_doc_type(args.doc_id)
    print(f"文档类型: {doc_type}")
    
    if doc_type == 'unknown':
        print("❌ 无法识别的文档ID格式")
        return 1
    
    # 确保输出文件有正确的扩展名
    output_path = Path(args.output)
    if output_path.suffix.lower() != f'.{file_ext}':
        output_path = output_path.with_suffix(f'.{file_ext}')
    
    try:
        # 第一步：发起导出请求
        print(f"\n📤 [1/3] 发起导出请求...")
        operation_id = export_document(args.doc_id, doc_type, session)
        print(f"✅ 导出请求已提交")
        print(f"操作ID: {operation_id}")
        
        # 第二步：轮询查询进度
        print(f"\n📡 [2/3] 查询导出进度...")
        
        start_time = time.time()
        download_url = None
        file_name = None
        
        while time.time() - start_time < args.max_wait:
            time.sleep(2)  # 每2秒查询一次
            
            result = query_export_progress(operation_id, doc_type, args.doc_id, session)
            status = result.get('status')
            
            if status == 'Done':
                download_url = result.get('file_url')
                file_name = result.get('file_name', f'document.{file_ext}')
                print(f"\n✅ 导出完成!")
                print(f"文件名: {file_name}")
                print(f"下载链接: {download_url[:80]}...")
                break
            elif status == 'Failed':
                print(f"\n❌ 导出失败")
                return 1
            else:
                elapsed = int(time.time() - start_time)
                print(f"\r⏳ 等待中... ({elapsed}秒)", end='')
        
        if not download_url:
            print(f"\n❌ 导出超时（超过{args.max_wait}秒）")
            return 1
        
        # 第三步：下载文件
        print(f"\n⬇️  [3/3] 下载文件...")
        download_file(download_url, output_path)
        
        file_size = output_path.stat().st_size
        print(f"\n✅ 文件下载成功!")
        print(f"保存位置: {output_path}")
        print(f"文件大小: {file_size / 1024:.2f} KB")
        
        print("\n" + "=" * 60)
        print("✅ 下载成功!")
        print("=" * 60)
        
        return 0
        
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
