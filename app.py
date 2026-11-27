from flask import Flask, request, jsonify, render_template, session
import pandas as pd
import json
import os
import secrets
from functools import wraps
from comet_location import (
    get_comet_location_by_time_and_lonlat,
    get_comet_location_by_sunset_time_and_lonlat,
    get_brightest_comet_list_by_location_and_time,
    get_brightest_comet_list_by_location_and_timerange,
    get_brightest_comet_list_by_location_and_date_at_night,
    decimal_to_hms,
    decimal_to_dms
)
from skyfield.data import mpc
from skyfield.api import load
import requests
import re
from datetime import datetime
from weather import cloud_cover_forecast
from pccp import get_pccp_at_time, get_pccp_location_by_time
from sites import SiteError, add_site, delete_site, list_sites, reorder_sites, update_site

app = Flask(__name__)
app.json.sort_keys = False
app.secret_key = os.environ.get('COMET_SECRET_KEY', 'comet-tool-admin-session')
ADMIN_IP = '222.160.142.51' 
# 缓存观测数据，避免重复请求 
_observation_cache = {}

def get_comet_observation_data():
    """
    获取彗星观测数据从 https://britastro.org/cometobs/
    """
    global _observation_cache
    
    # 如果缓存存在且不为空，直接返回
    if _observation_cache:
        return _observation_cache
    
    try:
        url = "https://britastro.org/cometobs/"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        
        # 解析HTML表格数据
        html_content = response.text
        
        # 使用正则表达式提取表格行数据
        # 匹配类似这样的模式: <td><a href="1p/index.html">1p</a> <a href="1p/thumbnails.html">(gallery)</a></td>
        # 和对应的观测日期
        pattern = r'<tr[^>]*>.*?<td[^>]*>.*?<a href="([^"]+)/index\.html">([^<]+)</a>.*?</td>.*?<td[^>]*>([^<]+)</td>.*?<td[^>]*>([^<]+)</td>.*?<td[^>]*>([^<]+)</td>.*?</tr>'
        
        matches = re.findall(pattern, html_content, re.DOTALL | re.IGNORECASE)
        
        observation_data = {}
        for match in matches:
            comet_id = match[1].strip().lower()  # 彗星ID，如 1p, 2025d1
            last_obs = match[3].strip()  # 最后观测日期
            
            # 只取前10个字符（日期部分）
            if len(last_obs) >= 10:
                obs_date = last_obs[:10]
                observation_data[comet_id] = obs_date
        
        _observation_cache = observation_data
        return observation_data
        
    except Exception as e:
        print(f"获取彗星观测数据失败: {e}")
        return {}

def match_comet_name_to_id(comet_name):
    """
    将彗星名称转换为观测数据库中的ID
    例如: "C/2025 D1 (Groeller)" -> "2025d1"
    """
    try:
        # 移除空格并转为小写
        name_lower = comet_name.lower().replace(' ', '')
        
        # 匹配 C/YYYY XN 格式
        match = re.search(r'c/(\d{4})\s*([a-z])(\d+)', name_lower)
        if match:
            year = match.group(1)
            letter = match.group(2)
            number = match.group(3)
            return f"{year}{letter}{number}"
        
        # 匹配 P/YYYY XN 格式
        match = re.search(r'p/(\d{4})\s*([a-z])(\d+)', name_lower)
        if match:
            year = match.group(1)
            letter = match.group(2)
            number = match.group(3)
            return f"{year}{letter}{number}"
        
        # 匹配编号彗星，如 "1P Halley" -> "1p"
        match = re.search(r'(\d+)p', name_lower)
        if match:
            return f"{match.group(1)}p"
        
        # 匹配星际彗星，如 "2I/Borisov" -> "2i"
        match = re.search(r'(\d+)i', name_lower)
        if match:
            return f"{match.group(1)}i"
            
        return None
        
    except Exception as e:
        print(f"匹配彗星名称失败: {comet_name}, 错误: {e}")
        return None

def format_ra_dec(ra_value, dec_value):
    """
    格式化赤经赤纬显示
    ra_value: 可能是tuple、float或其他格式的赤经值
    dec_value: 可能是tuple、float或其他格式的赤纬值
    """
    try:
        # 处理赤经 - 如果是tuple格式，取第一个值（小时）
        if isinstance(ra_value, tuple) and len(ra_value) >= 1:
            ra_hours = float(ra_value[0])
        elif hasattr(ra_value, '__iter__') and not isinstance(ra_value, str):
            # 处理numpy数组或其他可迭代对象
            ra_hours = float(list(ra_value)[0])
        else:
            ra_hours = float(ra_value)
        
        # 处理赤纬 - 如果是tuple格式，取第一个值（度）
        if isinstance(dec_value, tuple) and len(dec_value) >= 1:
            dec_degrees = float(dec_value[0])
        elif hasattr(dec_value, '__iter__') and not isinstance(dec_value, str):
            # 处理numpy数组或其他可迭代对象
            dec_degrees = float(list(dec_value)[0])
        else:
            dec_degrees = float(dec_value)
        
        # 转换为标准格式
        ra_formatted = decimal_to_hms(ra_hours)
        dec_formatted = decimal_to_dms(dec_degrees)
        
        return ra_formatted, dec_formatted
    
    except (ValueError, TypeError, AttributeError) as e:
        # 如果转换失败，返回原始值的字符串形式
        return str(ra_value), str(dec_value)

def is_admin_request():
    return request.remote_addr == ADMIN_IP


def admin_only(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not is_admin_request():
            if request.path.startswith('/api/'):
                return jsonify({'success': False, 'error': '无权访问'}), 403
            return render_template('forbidden.html'), 403
        return view(*args, **kwargs)
    return wrapped


def csrf_token():
    token = session.get('csrf_token')
    if not token:
        token = secrets.token_hex(16)
        session['csrf_token'] = token
    return token


def require_csrf():
    expected = session.get('csrf_token', '')
    sent = request.headers.get('X-CSRF-Token', '')
    if not expected or not secrets.compare_digest(expected, sent):
        return jsonify({'success': False, 'error': '页面已过期，请刷新后再试'}), 403
    return None


# 主页路由
@app.route('/')
def index():
    return render_template('index.html', show_admin=is_admin_request())


@app.route('/api/sites', methods=['GET'])
def api_sites():
    try:
        return jsonify({'success': True, 'data': list_sites()})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/admin')
@admin_only
def admin_page():
    return render_template('admin.html', csrf_token=csrf_token())


@app.route('/api/admin/sites', methods=['POST'])
@admin_only
def api_admin_add_site():
    rejected = require_csrf()
    if rejected:
        return rejected
    try:
        site = add_site(request.json or {})
        return jsonify({'success': True, 'data': site})
    except SiteError as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/api/admin/sites/order', methods=['PUT'])
@admin_only
def api_admin_reorder_sites():
    rejected = require_csrf()
    if rejected:
        return rejected
    try:
        payload = request.json or {}
        reorder_sites(payload.get('ids'))
        return jsonify({'success': True, 'data': list_sites()})
    except SiteError as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/api/admin/sites/<site_id>', methods=['PUT'])
@admin_only
def api_admin_update_site(site_id):
    rejected = require_csrf()
    if rejected:
        return rejected
    try:
        site = update_site(site_id, request.json or {})
        return jsonify({'success': True, 'data': site})
    except SiteError as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/api/admin/sites/<site_id>', methods=['DELETE'])
@admin_only
def api_admin_delete_site(site_id):
    rejected = require_csrf()
    if rejected:
        return rejected
    try:
        delete_site(site_id)
        return jsonify({'success': True})
    except SiteError as e:
        return jsonify({'success': False, 'error': str(e)}), 400

@app.route('/sho')
def sho_index():
    return render_template('sho.html')

# API路由：获取彗星列表用于搜索
@app.route('/api/comet-list', methods=['GET'])
def api_comet_list():
    try:
        search_term = request.args.get('search', '').lower()
        
        # 加载彗星数据
        with load.open('https://cobs.si/api/elements.api?format=mpc&mag=obs', reload=False) as f:
            comets = mpc.load_comets_dataframe(f)
        # 删掉designation为空的行
        comets = comets[comets['designation'].notna()]
        #把comet的year改成float
        comets['perihelion_year'] = comets['perihelion_year'].astype(float)
        
        # 获取彗星名称列表
        comet_names = comets['designation'].tolist()
        
        # 如果有搜索词，进行模糊匹配
        if search_term:
            filtered_names = [name for name in comet_names if search_term in name.lower()]
            # 限制返回数量，避免太多结果
            filtered_names = filtered_names[:50]
        else:
            # 如果没有搜索词，返回前50个
            filtered_names = comet_names[:50]
        
        return jsonify({'success': True, 'data': filtered_names})
    
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

# API路由：根据时间和经纬度获取彗星位置
@app.route('/api/comet-location-by-time', methods=['POST'])
def api_comet_location_by_time():
    try:
        data = request.json
        comet_name = data.get('comet_name')
        lon = float(data.get('lon'))
        lat = float(data.get('lat'))
        start_time = data.get('start_time')
        time_steps = int(data.get('time_steps', 10))
        is_hour = data.get('is_hour', True)
        
        df = get_comet_location_by_time_and_lonlat(
            comet_name, lon, lat, start_time, time_steps, is_hour
        )
        
        # 将DataFrame转换为JSON格式
        result = []
        for _, row in df.iterrows():
            ra_formatted, dec_formatted = format_ra_dec(row['ra'], row['dec'])
            row_data = {
                'time': row['time'].strftime('%Y-%m-%d %H:%M:%S'),
                'alt': float(row['alt']),
                'az': float(row['az']),
                'mag': float(row['mag']),
                'ra': ra_formatted,
                'dec': dec_formatted
            }
            
            # 如果包含过中天时间列，则添加到结果中
            if 'transit_time' in df.columns:
                row_data['transit_time'] = str(row['transit_time'])
            
            result.append(row_data)
        
        return jsonify({'success': True, 'data': result})
    
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

# API路由：根据日落时间和经纬度获取彗星位置
@app.route('/api/comet-location-by-sunset', methods=['POST'])
def api_comet_location_by_sunset():
    try:
        data = request.json
        comet_name = data.get('comet_name')
        lon = float(data.get('lon'))
        lat = float(data.get('lat'))
        start_day = data.get('start_day')
        end_day = data.get('end_day')
        is_set = data.get('is_set', True)
        
        df = get_comet_location_by_sunset_time_and_lonlat(
            comet_name, lon, lat, start_day, end_day, is_set
        )
        
        # 将DataFrame转换为JSON格式
        result = []
        for _, row in df.iterrows():
            result.append({
                'time': row['time'].strftime('%Y-%m-%d %H:%M:%S'),
                'alt': float(row['alt']),
                'az': float(row['az']),
                'mag': float(row['mag']),
                'ra': row['ra'],
                'dec': row['dec']
            })
        
        return jsonify({'success': True, 'data': result})
    
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

# API路由：根据位置和时间获取最亮彗星列表
@app.route('/api/brightest-comets-by-time', methods=['POST'])
def api_brightest_comets_by_time():
    try:
        data = request.json
        lon = float(data.get('lon'))
        lat = float(data.get('lat'))
        time = data.get('time')
        mag_threshold = float(data.get('mag_threshold', 15))
        
        df = get_brightest_comet_list_by_location_and_time(
            lon, lat, time, mag_threshold
        )
        
        # 获取观测数据
        observation_data = get_comet_observation_data()
        
        # 将DataFrame转换为JSON格式
        result = []
        for _, row in df.iterrows():
            comet_name = str(row['comet'])
            comet_id = match_comet_name_to_id(comet_name)
            last_obs = observation_data.get(comet_id, '无数据') if comet_id else '无数据'
            
            result.append({
                'time': row['time'].strftime('%Y-%m-%d %H:%M:%S'),
                'comet': comet_name,
                'alt': float(row['alt']),
                'az': float(row['az']),
                'mag': float(row['mag']),
                'ra': str(row['ra']),  # 已经是格式化的字符串
                'dec': str(row['dec']),  # 已经是格式化的字符串
                'last_obs': last_obs  # 最后观测日期
            })
        
        return jsonify({'success': True, 'data': result})
    
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

# API路由：根据位置和时间范围获取最亮彗星列表
@app.route('/api/brightest-comets-by-timerange', methods=['POST'])
def api_brightest_comets_by_timerange():
    try:
        data = request.json
        lon = float(data.get('lon'))
        lat = float(data.get('lat'))
        time = data.get('time')
        mag_threshold = float(data.get('mag_threshold', 15))
        alt_threshold = float(data.get('alt_threshold', 30))
        
        df = get_brightest_comet_list_by_location_and_date_at_night(
            lon, lat, time, mag_threshold, alt_threshold
        )
        
        # 获取观测数据
        observation_data = get_comet_observation_data()
        
        # 获取云量预报数据
        try:
            # 提取所有时间点
            times = [row['time'] for _, row in df.iterrows()]
            unique_times = list(set(times))  # 去重
            
            if unique_times:
                # 获取云量预报
                cloud_forecasts = cloud_cover_forecast(lat, lon, unique_times)
                # 创建时间到云量预报的映射
                cloud_map = dict(zip(unique_times, cloud_forecasts))
            else:
                cloud_map = {}
        except Exception as e:
            print(f"获取云量预报失败: {e}")
            cloud_map = {}
        
        # 将DataFrame转换为JSON格式
        result = []
        for _, row in df.iterrows():
            comet_name = str(row['comet'])
            comet_id = match_comet_name_to_id(comet_name)
            last_obs = observation_data.get(comet_id, '无数据') if comet_id else '无数据'
            
            # 获取云量预报
            time_key = row['time']
            cloud_data = cloud_map.get(time_key, [None, None, None])
            
            result.append({
                'time': row['time'].strftime('%Y-%m-%d %H:%M:%S'),
                'comet': comet_name,
                'alt': float(row['alt']),
                'az': float(row['az']),
                'mag': float(row['mag']),
                'ra': str(row['ra']),  # 已经是格式化的字符串
                'dec': str(row['dec']),  # 已经是格式化的字符串
                'last_obs': last_obs,  # 最后观测日期
                'cloud_ec': cloud_data[0] if cloud_data[0] is not None else '无数据',  # EC模式云量
                'cloud_gfs': cloud_data[1] if cloud_data[1] is not None else '无数据',  # GFS模式云量
                'cloud_jma': cloud_data[2] if cloud_data[2] is not None else '无数据'   # JMA模式云量
            })
        
        return jsonify({'success': True, 'data': result})
    
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

# API路由：指定时刻的待定彗星位置
@app.route('/api/pccp-at-time', methods=['POST'])
def api_pccp_at_time():
    try:
        data = request.json
        lon = float(data.get('lon'))
        lat = float(data.get('lat'))
        time = data.get('time')
        rows = get_pccp_at_time(lon, lat, time)
        return jsonify({'success': True, 'data': rows})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


# API路由：按时间序列定位一颗待定彗星
@app.route('/api/pccp-location-by-time', methods=['POST'])
def api_pccp_location_by_time():
    try:
        data = request.json
        designation = data.get('designation')
        lon = float(data.get('lon'))
        lat = float(data.get('lat'))
        start_time = data.get('start_time')
        time_steps = int(data.get('time_steps', 10))
        is_hour = data.get('is_hour', True)
        rows = get_pccp_location_by_time(
            designation, lon, lat, start_time, time_steps, is_hour
        )
        return jsonify({'success': True, 'data': rows})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


if __name__ == '__main__':
    app.run(debug=False, host='0.0.0.0', port=5006)
