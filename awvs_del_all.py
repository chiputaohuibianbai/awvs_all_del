#!/usr/bin/python
# -*- coding: UTF-8 -*-
import sys
import requests
import json
import configparser
from requests.packages.urllib3.exceptions import InsecureRequestWarning
from concurrent.futures import ThreadPoolExecutor, as_completed
import time

# 检查Python版本
version = sys.version_info
if version < (3, 0):
    print('当前版本不支持，请使用Python3')
    sys.exit()

# 禁用SSL警告
requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

# 加载配置文件
cf = configparser.ConfigParser()
cf.read(r"config.ini", encoding='utf-8')
awvs_url = cf.get('awvs_url_key', 'awvs_url')
apikey = cf.get('awvs_url_key', 'api_key')
headers = {'Content-Type': 'application/json', "X-Auth": apikey}

# 配置参数
BATCH_SIZE = 100  # 每页获取的目标数量
MAX_WORKERS = 100  # 并发删除请求的最大数量
MIN_TARGETS_THRESHOLD = 10  # 退出循环的最小目标数量阈值

def delete_single_target(target):
    """删除单个目标并返回结果"""
    target_id = target['target_id']
    target_address = target['address']
    try:
        delete_url = f"{awvs_url}/api/v1/targets/{target_id}"
        response = requests.delete(delete_url, headers=headers, timeout=10, verify=False)
        if response.status_code == 204:
            return f"{target_address} 删除成功"
        else:
            return f"删除 {target_address} 失败，状态码: {response.status_code}"
    except Exception as e:
        return f"删除 {target_address} 出错: {str(e)}"

def delete_all_targets():
    """
    批量删除AWVS所有目标，使用并发请求，每批次处理BATCH_SIZE个目标。
    仅当返回的目标数量少于MIN_TARGETS_THRESHOLD时检查是否退出。
    """
    page = 0
    deleted_count = 0
    total_targets = float('inf')  # 初始假设有无限多目标

    while True:
        try:
            # 获取目标列表
            get_target_url = f"{awvs_url}/api/v1/targets?c={page}&l={BATCH_SIZE}"
            response = requests.get(get_target_url, headers=headers, timeout=30, verify=False)
            response.raise_for_status()
            result = json.loads(response.content.decode())
            
            targets = result.get('targets', [])
            targets_count = len(targets)
            print(f"当前分页获取 {targets_count} 个目标 (page={page})")

            # 检查目标数量是否少于阈值
            if targets_count < MIN_TARGETS_THRESHOLD:
                # 再次确认目标总数以避免分页问题
                total_response = requests.get(f"{awvs_url}/api/v1/targets?c=0&l=1", headers=headers, timeout=30, verify=False)
                total_response.raise_for_status()
                total_result = json.loads(total_response.content.decode())
                total_targets = total_result.get('pagination', {}).get('count', 0)
                print(f"当前剩余目标总数: {total_targets}")
                if total_targets == 0:
                    print(f"所有目标已删除，总计删除: {deleted_count}")
                    break

            if targets_count == 0:
                print(f"当前分页无目标，但可能仍有目标未删除，继续检查...")
                page += BATCH_SIZE
                continue

            # 并发删除目标
            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                future_to_target = {executor.submit(delete_single_target, target): target for target in targets}
                for future in as_completed(future_to_target):
                    result = future.result()
                    print(result)
                    if "删除成功" in result:
                        deleted_count += 1

            page += BATCH_SIZE
            
        except Exception as e:
            print(f"获取目标列表出错: {str(e)}，等待1秒后重试...")
            time.sleep(1)  # 短暂等待后重试，避免频繁失败
            continue

if __name__ == '__main__':
    print("开始批量删除所有AWVS目标...")
    delete_all_targets()