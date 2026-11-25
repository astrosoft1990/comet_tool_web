from typing import List, Optional
import requests
from datetime import datetime, timezone

def cloud_cover_forecast(lat: float,
                         lon: float,
                         times: List[datetime]) -> List[Optional[float]]:
    """
    获取指定经纬度、指定时间列表的云覆盖率预报（%）。

    参数
    ----
    lat : float
        纬度
    lon : float
        经度
    times : List[datetime]
        任意时区、任意顺序的 datetime 对象列表

    返回
    ----
    List[Optional[float]]
        与输入列表顺序一一对应的云覆盖率（0–100），
        若时刻超出 API 返回范围则对应位置为 None
    """
    # 1. 计算需要拉取的日期范围
    if not times:
        return []
    # 如果 times 中的元素类型是 pandas 的 Timestamp，则转换为 datetime
    from pandas import Timestamp
    times = [t.to_pydatetime() if isinstance(t, Timestamp) else t for t in times]
    # INSERT_YOUR_CODE
    # 删掉times元素中的tzinfo
    times = [t.replace(tzinfo=None) for t in times]
    # utc_times = [t.astimezone(timezone.utc) for t in times]
    utc_times = [t for t in times]
    min_day = min(utc_times).date()
    max_day = max(utc_times).date()
    days = (max_day - min_day).days + 1

    # 2. 调 Open-Meteo Forecast API
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "cloud_cover",
        "start_date": min_day.isoformat(),
        "end_date": max_day.isoformat(),
        "timezone": "auto",
        "models": ["ecmwf_ifs", "gfs_seamless","jma_seamless"],
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    j = resp.json()
    # print(j)

    # 3. 建立 UTC 整点 -> cloud_cover 的映射
    stamps = [datetime.fromisoformat(t)
              for t in j["hourly"]["time"]]
    ec_cover_map = dict(zip(stamps, j["hourly"]["cloud_cover_ecmwf_ifs"]))
    gfs_cover_map = dict(zip(stamps, j["hourly"]["cloud_cover_gfs_seamless"]))
    jma_cover_map = dict(zip(stamps, j["hourly"]["cloud_cover_jma_seamless"]))
    # print(ec_cover_map)

    # 4. 对齐用户时刻（也截断到整点 UTC）
    result = []
    print(utc_times)
    for t in utc_times:
        t_key = t.replace(minute=0, second=0, microsecond=0)
        result.append([ec_cover_map.get(t_key),gfs_cover_map.get(t_key),jma_cover_map.get(t_key)])   # 找不到返回 None
    return result


# ------------------ 使用示例 ------------------
if __name__ == "__main__":
    from datetime import datetime, timedelta
    # 生成未来几个“整点”时刻（按乱序排列）
    base = datetime.now().replace(minute=0, second=0, microsecond=0)
    wanted = [
        base + timedelta(hours=k)
        for k in [3, 8, 15, 24, 48]
    ]
    lat, lon = 31.2304, 121.4737   # 上海
    cover = cloud_cover_forecast(lat, lon, wanted)
    for t, c in zip(wanted, cover):
        print(f"{t.isoformat()} -> {c}%")