"""待定彗星（MPC Possible Comet Confirmation Page）。

目标名单来自 pccp.txt。该文件给出的是发现信息、粗略当前位置和星等，
不是可外推的开普勒根数。按任意时刻计算高度时，使用同一临时编号在
MPC 上的名义轨道（NEOCPNomin）。
"""
import datetime
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import requests
from skyfield.api import load, wgs84
from skyfield.constants import GM_SUN_Pitjeva_2005_km3_s2 as GM_SUN
from skyfield.data import mpc

from comet_location import calculate_transit_time, decimal_to_dms, decimal_to_hms

PCCP_URL = 'https://www.minorplanetcenter.net/iau/NEO/pccp.txt'
ORBIT_URL = 'https://cgi.minorplanetcenter.net/cgi-bin/showobsorbs.cgi?Obj={desig}&obs=n'
_BSP = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'de421.bsp')
_CACHE_SECONDS = 900
_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (compatible; comet-tool/1.0; +https://www.minorplanetcenter.net/)'
}

_lock = threading.Lock()
_summary_cache = None  # (fetched_at, rows)
_orbit_cache = {}  # designation -> (fetched_at, elements or None)
_spice = None


class PccpError(Exception):
    pass


def _get(url):
    response = requests.get(url, headers=_HEADERS, timeout=25)
    response.raise_for_status()
    return response.text


def parse_pccp_text(text):
    """解析 pccp.txt。每行对应一颗待定彗星的摘要。"""
    rows = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or 'Temp' in line:
            continue
        match = re.match(
            r'^(?P<designation>\S+)\s+'
            r'(?P<score>\d+)\s+'
            r'(?P<discovery>\d{4}\s+\d{1,2}\s+[\d.]+)\s+'
            r'(?P<ra_hours>[+-]?\d+\.\d+)\s+'
            r'(?P<dec_deg>[+-]?\d+\.\d+)\s+'
            r'(?P<catalog_v>[+-]?\d+\.\d+)\s+'
            r'Updated\s+(?P<updated>.+?)\s+UT\s+'
            r'(?P<tail>.*)$',
            line,
        )
        if not match:
            continue
        tail = match.group('tail').split()
        if len(tail) < 4:
            continue
        nobs, arc, absolute_mag, not_seen = tail[-4:]
        note = ' '.join(tail[:-4])
        rows.append({
            'designation': match.group('designation'),
            'score': int(match.group('score')),
            'discovery': re.sub(r'\s+', ' ', match.group('discovery')),
            'catalog_ra_hours': float(match.group('ra_hours')),
            'catalog_dec_deg': float(match.group('dec_deg')),
            'catalog_v': float(match.group('catalog_v')),
            'updated': match.group('updated').strip(),
            'note': note,
            'nobs': int(nobs),
            'arc': float(arc),
            'H': float(absolute_mag),
            'not_seen': float(not_seen),
        })
    return rows


def parse_nominal_orbit(text, designation):
    """从 showobsorbs 页面取出 NEOCPNomin 那一行。"""
    for raw in text.splitlines():
        line = raw.strip()
        if designation not in line or 'NEOCPNomin' not in line:
            continue
        parts = line.split()
        if len(parts) < 11:
            continue
        return {
            'designation': parts[0],
            'H': float(parts[1]),
            'G': float(parts[2]),
            'epoch': parts[3],
            'M': float(parts[4]),
            'peri': float(parts[5]),
            'node': float(parts[6]),
            'incl': float(parts[7]),
            'e': float(parts[8]),
            'n': float(parts[9]),
            'a': float(parts[10]),
        }
    return None


def fetch_summaries(force=False):
    global _summary_cache
    now = datetime.datetime.utcnow()
    with _lock:
        if not force and _summary_cache is not None:
            fetched_at, rows = _summary_cache
            if (now - fetched_at).total_seconds() < _CACHE_SECONDS:
                return rows
    try:
        rows = parse_pccp_text(_get(PCCP_URL))
    except requests.RequestException as exc:
        raise PccpError('获取待定彗星列表失败: {}'.format(exc)) from exc
    with _lock:
        _summary_cache = (now, rows)
    return rows


def _fetch_one_orbit(designation):
    now = datetime.datetime.utcnow()
    with _lock:
        cached = _orbit_cache.get(designation)
        if cached and (now - cached[0]).total_seconds() < _CACHE_SECONDS:
            return designation, cached[1]
    try:
        elements = parse_nominal_orbit(_get(ORBIT_URL.format(desig=designation)), designation)
    except requests.RequestException:
        elements = None
    with _lock:
        _orbit_cache[designation] = (now, elements)
    return designation, elements


def fetch_orbits(designations):
    if not designations:
        return {}
    orbits = {}
    workers = min(6, len(designations))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for designation, elements in pool.map(_fetch_one_orbit, designations):
            orbits[designation] = elements
    return orbits


def get_spice():
    global _spice
    with _lock:
        if _spice is None:
            ts = load.timescale()
            eph = load(_BSP)
            _spice = (ts, eph['sun'], eph['earth'])
        return _spice


def _beijing_times(ts, start_time, time_steps, is_hour):
    start = datetime.datetime.strptime(start_time, '%Y%m%d%H')
    times = []
    beijing = []
    cursor = start
    for _ in range(time_steps):
        utc = cursor - datetime.timedelta(hours=8)
        times.append(ts.utc(utc.year, utc.month, utc.day, utc.hour, utc.minute, utc.second))
        beijing.append(cursor)
        cursor += datetime.timedelta(hours=1) if is_hour else datetime.timedelta(days=1)
    return times, beijing


def _orbit_body(elements, ts, sun):
    if elements['e'] >= 1:
        raise PccpError('{} 的名义轨道不是椭圆（e={}），无法用当前模型外推'.format(
            elements['designation'], elements['e']))

    class Row(object):
        pass

    row = Row()
    row.semimajor_axis_au = elements['a']
    row.eccentricity = elements['e']
    row.inclination_degrees = elements['incl']
    row.longitude_of_ascending_node_degrees = elements['node']
    row.argument_of_perihelion_degrees = elements['peri']
    row.mean_anomaly_degrees = elements['M']
    row.epoch_packed = elements['epoch']
    row.designation = elements['designation']
    return sun + mpc.mpcorb_orbit(row, ts, GM_SUN)


def _apparent_magnitude(H, G, body_au, sun_au, earth_au):
    r_vec = body_au - sun_au
    delta_vec = body_au - earth_au
    r = float(np.linalg.norm(r_vec))
    delta = float(np.linalg.norm(delta_vec))
    to_sun = -r_vec
    to_earth = earth_au - body_au
    cos_beta = float(np.dot(to_sun, to_earth) / (np.linalg.norm(to_sun) * np.linalg.norm(to_earth)))
    cos_beta = float(np.clip(cos_beta, -1.0, 1.0))
    half = np.arccos(cos_beta) / 2.0
    tan_half = np.tan(half)
    phi1 = np.exp(-3.33 * np.power(tan_half, 0.63))
    phi2 = np.exp(-1.87 * np.power(tan_half, 1.22))
    phase = (1.0 - G) * phi1 + G * phi2
    phase = max(float(phase), 1e-12)
    return float(H + 5.0 * np.log10(r * delta) - 2.5 * np.log10(phase))


def _observe(body, elements, earth, sun, location, time):
    apparent = location.at(time).observe(body).apparent()
    alt, az, _ = apparent.altaz()
    ra, dec, _ = apparent.radec()
    body_au = body.at(time).position.au
    sun_au = sun.at(time).position.au
    earth_au = earth.at(time).position.au
    mag = _apparent_magnitude(elements['H'], elements['G'], body_au, sun_au, earth_au)
    return {
        'alt': float(alt.degrees),
        'az': float(az.degrees),
        'mag': mag,
        'ra': decimal_to_hms(float(ra.hours)),
        'dec': decimal_to_dms(float(dec.degrees)),
    }


def _summary_fields(summary):
    return {
        'designation': summary['designation'],
        'score': summary['score'],
        'discovery': summary['discovery'],
        'catalog_v': summary['catalog_v'],
        'updated': summary['updated'],
        'nobs': summary['nobs'],
        'arc': summary['arc'],
        'H': summary['H'],
        'not_seen': summary['not_seen'],
    }


def get_pccp_at_time(lon, lat, time_text):
    """指定地点、北京时间（YYYYMMDDHH），返回每颗待定彗星的位置。"""
    datetime.datetime.strptime(time_text, '%Y%m%d%H')
    summaries = fetch_summaries()
    orbits = fetch_orbits([item['designation'] for item in summaries])
    ts, sun, earth = get_spice()
    times, beijing = _beijing_times(ts, time_text, 1, True)
    location = earth + wgs84.latlon(float(lat), float(lon))
    rows = []
    for summary in summaries:
        row = _summary_fields(summary)
        row['time'] = beijing[0].strftime('%Y-%m-%d %H:%M:%S')
        elements = orbits.get(summary['designation'])
        if not elements:
            row['error'] = '未获取到 {} 的名义轨道'.format(summary['designation'])
            rows.append(row)
            continue
        try:
            body = _orbit_body(elements, ts, sun)
            row.update(_observe(body, elements, earth, sun, location, times[0]))
        except Exception as exc:
            row['error'] = str(exc)
        rows.append(row)
    rows.sort(key=lambda item: item.get('mag', 99))
    return rows


def get_pccp_location_by_time(designation, lon, lat, start_time, time_steps=10, is_hour=True):
    """对一颗待定彗星做与「时间定位」相同的时间序列。"""
    datetime.datetime.strptime(start_time, '%Y%m%d%H')
    time_steps = int(time_steps)
    if time_steps < 1 or time_steps > 100:
        raise PccpError('时间步数需在 1 到 100 之间')
    designation = designation.strip()
    if not designation:
        raise PccpError('未指定待定彗星')
    _, elements = _fetch_one_orbit(designation)
    if not elements:
        raise PccpError('未获取到 {} 的名义轨道'.format(designation))

    ts, sun, earth = get_spice()
    body = _orbit_body(elements, ts, sun)
    location = earth + wgs84.latlon(float(lat), float(lon))
    times, beijing = _beijing_times(ts, start_time, time_steps, is_hour)
    rows = []
    for time, local_dt in zip(times, beijing):
        item = _observe(body, elements, earth, sun, location, time)
        item['time'] = local_dt.strftime('%Y-%m-%d %H:%M:%S')
        item['designation'] = designation
        if not is_hour:
            transit = calculate_transit_time(body, location, time, ts)
            item['transit_time'] = transit.strftime('%H:%M:%S') if transit else '无法计算'
        rows.append(item)
    return rows
