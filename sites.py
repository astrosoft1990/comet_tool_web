"""观测点经纬度的读写。"""
import json
import math
import os
import threading
import uuid

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sites.json')
_lock = threading.Lock()


class SiteError(Exception):
    pass


def _read():
    with open(_PATH, encoding='utf-8') as handle:
        data = json.load(handle)
    if not isinstance(data, list):
        raise SiteError('观测点数据格式不正确')
    return data


def _write(sites):
    temporary = _PATH + '.tmp'
    with open(temporary, 'w', encoding='utf-8') as handle:
        json.dump(sites, handle, ensure_ascii=False, indent=2)
        handle.write('\n')
    os.replace(temporary, _PATH)


def list_sites():
    with _lock:
        return _read()


def _clean(payload, existing_id=None):
    name = str(payload.get('name', '')).strip()
    if not name or len(name) > 40:
        raise SiteError('名称不能为空，且不超过 40 个字')
    try:
        lon = float(payload.get('lon'))
        lat = float(payload.get('lat'))
    except (TypeError, ValueError):
        raise SiteError('经纬度必须是数字')
    if not math.isfinite(lon) or not math.isfinite(lat):
        raise SiteError('经纬度必须是数字')
    if lon < -180 or lon > 180:
        raise SiteError('经度需在 -180 到 180 之间')
    if lat < -90 or lat > 90:
        raise SiteError('纬度需在 -90 到 90 之间')
    return {
        'id': existing_id,
        'name': name,
        'lon': lon,
        'lat': lat,
    }


def add_site(payload):
    site = _clean(payload)
    site['id'] = uuid.uuid4().hex[:12]
    with _lock:
        sites = _read()
        if any(item['name'] == site['name'] for item in sites):
            raise SiteError('已经有同名观测点')
        sites.append(site)
        _write(sites)
    return site


def update_site(site_id, payload):
    site = _clean(payload, existing_id=site_id)
    with _lock:
        sites = _read()
        for index, item in enumerate(sites):
            if item['id'] == site_id:
                if any(other['name'] == site['name'] and other['id'] != site_id for other in sites):
                    raise SiteError('已经有同名观测点')
                sites[index] = site
                _write(sites)
                return site
    raise SiteError('观测点不存在')


def reorder_sites(ordered_ids):
    if not isinstance(ordered_ids, list) or any(not isinstance(item, str) for item in ordered_ids):
        raise SiteError('排序数据不正确')
    with _lock:
        sites = _read()
        by_id = {item['id']: item for item in sites}
        if len(ordered_ids) != len(sites) or set(ordered_ids) != set(by_id):
            raise SiteError('排序列表和现有观测点不一致')
        _write([by_id[site_id] for site_id in ordered_ids])


def delete_site(site_id):
    with _lock:
        sites = _read()
        kept = [item for item in sites if item['id'] != site_id]
        if len(kept) == len(sites):
            raise SiteError('观测点不存在')
        _write(kept)
