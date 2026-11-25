import numpy as np
from matplotlib import pyplot as plt
from matplotlib.collections import LineCollection
import pandas as pd
from skyfield.api import Star, load,wgs84
from skyfield.constants import GM_SUN_Pitjeva_2005_km3_s2 as GM_SUN
from skyfield.data import hipparcos, mpc, stellarium
from skyfield.positionlib import position_of_radec
import datetime
import ephem
import traceback
def decimal_to_hms(ra):
    """
    将赤经（RA）的小数点形式转换为时分秒（hms）格式
    :param ra: 赤经，单位为小时（0到24）
    :return: 时分秒格式的字符串，例如 "14h 21m 9s"
    """
    h = int(ra)
    m = int((ra - h) * 60)
    s = ((ra - h) * 60 - m) * 60
    return f"{h}h {m}m {s:.2f}s"

def decimal_to_dms(dec):
    """
    将赤纬（Dec）的小数点形式转换为度分秒（dms）格式
    :param dec: 赤纬，单位为度（-90到90）
    :return: 度分秒格式的字符串，例如 "-45° 40′ 44.04″"
    """
    deg = int(dec)
    min = int(abs(dec - deg) * 60)
    sec = (abs(dec - deg) * 60 - min) * 60
    return f"{deg}° {min}′ {sec:.2f}″"

def calculate_transit_time(comet, location, base_time, ts):
    """
    计算彗星在指定日期的过中天时间
    :param comet: 彗星对象
    :param location: 观测地点
    :param base_time: 基准时间（skyfield时间对象）
    :param ts: 时间尺度对象
    :return: 过中天时间（datetime对象）或None
    """
    try:
        # 获取基准日期
        base_dt = base_time.utc_datetime()
        
        # 使用简单的网格搜索方法寻找最高点
        max_altitude = -90.0
        best_time = None
        
        # 每5分钟检查一次，从00:00到23:55
        for hour in range(24):
            check_time = ts.utc(base_dt.year, base_dt.month, base_dt.day, hour, 0, 0)
            
            try:
                comet_positions = location.at(check_time).observe(comet).apparent()
                alt, az, _ = comet_positions.altaz()
                altitude = alt.degrees
                
                if altitude > max_altitude:
                    max_altitude = altitude
                    best_time = check_time
            except:
                continue
        
        if best_time is not None:
            # 在最佳时间附近进行精细搜索（每分钟检查一次）
            best_dt = best_time.utc_datetime()
            start_fine = ts.utc(best_dt.year, best_dt.month, best_dt.day, 
                               max(0, best_dt.hour - 1), 0, 0)
            end_fine = ts.utc(best_dt.year, best_dt.month, best_dt.day, 
                             min(23, best_dt.hour + 1), 59, 0)
            
            max_altitude_fine = -90.0
            best_time_fine = best_time
            
            # 精细搜索：每分钟检查一次
            current_time = start_fine
            while current_time.tt < end_fine.tt:
                try:
                    comet_positions = location.at(current_time).observe(comet).apparent()
                    alt, az, _ = comet_positions.altaz()
                    altitude = alt.degrees
                    
                    if altitude > max_altitude_fine:
                        max_altitude_fine = altitude
                        best_time_fine = current_time
                except:
                    pass
                
                # 增加1分钟
                current_dt = current_time.utc_datetime()
                current_time = ts.utc(current_dt.year, current_dt.month, current_dt.day,
                                    current_dt.hour, current_dt.minute + 3, 0)
            
            # 转换为北京时间
            transit_utc = best_time_fine.utc_datetime()
            transit_beijing = transit_utc + datetime.timedelta(hours=8)
            return transit_beijing
        else:
            return None
            
    except Exception as e:
        print(f"计算过中天时间出错: {e}")
        print(traceback.format_exc())
        return None


def get_comet_location_by_time_and_lonlat(comet_name,lon,lat,start_time,time_steps=10,is_hour=True):
    # 加载天文历
    ts = load.timescale()
    t_comet=[]
    time_temp=datetime.datetime.strptime(start_time, '%Y%m%d%H')-datetime.timedelta(hours=8)
    for i in range(time_steps):
        t_comet.append(ts.utc(time_temp.year, time_temp.month, time_temp.day, time_temp.hour, 0, 0))
        if is_hour:
            time_temp=time_temp+datetime.timedelta(hours=1)
        else:
            time_temp=time_temp+datetime.timedelta(days=1)
    # t_comet = ts.utc(2025, 1, range(1, 32), 9, 0, 0)  # 晚上6点

    # t = t_comet[len(t_comet) // 2]  # middle date

    # 加载太阳系天体数据（行星及以上）
    eph = load('de440.bsp')
    sun = eph['sun']
    earth = eph['earth']
    print(mpc.COMET_URL)

    # 加载小行星中心数据，创建彗星对象
    with load.open('https://cobs.si/api/elements.api?format=mpc&mag=obs',reload=True) as f:
        comets = mpc.load_comets_dataframe(f).set_index("designation", drop=False)
    # n = 'C/2024 G3 (ATLAS)'
    # 删掉designation为空的行
    comets = comets[comets['designation'].notna()]
    #把comet的year改成float
    comets['perihelion_year'] = comets['perihelion_year'].astype(float)
    n = comet_name
    row = comets.loc[n]  # 提取 Tsuchinshan-ATLAS 彗星参数
    comet = sun + mpc.comet_orbit(row, ts, GM_SUN)
    mag_h=row.magnitude_g
    mag_n=row.magnitude_k
    # 计算彗星路径
    location = earth + wgs84.latlon(lat, lon)  # 观测地点位置
    
    # 根据is_hour参数决定DataFrame的列
    if is_hour:
        df_result = pd.DataFrame(columns=['time','alt','az','mag','ra','dec'])
    else:
        df_result = pd.DataFrame(columns=['time','alt','az','mag','ra','dec','transit_time'])
    
    # 计算彗星在图表上的方位角和高度
    for time in t_comet:
        comet_pos = comet.at(time)
        earth_pos = earth.at(time)
        r = comet_pos.distance().au
        d = (comet_pos - earth_pos).distance().au
        m = mag_h + 5 * np.log10(d) + 2.5 * mag_n * np.log10(r)
        comet_positions = location.at(time).observe(comet).apparent()
        comet_alt, comet_az,_ = comet_positions.altaz()
        ra, dec,_ = comet_positions.radec()
        dt=time.utc_datetime()
        dt=dt+datetime.timedelta(hours=8)
        
        if is_hour:
            # 按小时计算，不包含过中天时间
            df_result.loc[len(df_result)]=[dt, comet_alt.degrees, comet_az.degrees, m, decimal_to_hms(ra.hours), decimal_to_dms(dec.degrees)]
        else:
            # 按天计算，包含过中天时间
            try:
                # 计算当天的过中天时间
                transit_time = calculate_transit_time(comet, location, time, ts)
                transit_time_str = transit_time.strftime('%H:%M:%S') if transit_time else '无法计算'
            except Exception as e:
                print(f"计算过中天时间失败: {e}")
                transit_time_str = '计算失败'
            
            df_result.loc[len(df_result)]=[dt, comet_alt.degrees, comet_az.degrees, m, decimal_to_hms(ra.hours), decimal_to_dms(dec.degrees), transit_time_str]
    
    return df_result


def get_comet_location_by_sunset_time_and_lonlat(comet_name,lon,lat,start_day,end_day,is_set=True):
    observer = ephem.Observer()
    observer.lat = str(lat)
    observer.lon = str(lon)
    observer.elevation = 0 
    # 加载天文历
    ts = load.timescale()
    t_comet=[]
    time_temp=datetime.datetime.strptime(start_day, '%Y%m%d')
    date_end=datetime.datetime.strptime(end_day, '%Y%m%d')
    while time_temp <= date_end:
        observer.date = time_temp  # 日期格式如 '2023/10/15'

        # 获取日落时间
        sunset = observer.next_setting(ephem.Sun())
        observer.date = sunset

        # 定义太阳高度阈值
        threshold = ephem.degrees('-12')

        # 从日落时间开始，寻找太阳降到-12°的时间
        sun = ephem.Sun()
        time_step = datetime.timedelta(seconds=1)
        dt = datetime.datetime.strptime(str(observer.date), '%Y/%m/%d %H:%M:%S')
        dt += time_step
        observer.date = dt.strftime('%Y/%m/%d %H:%M:%S')
        while True:
            sun.compute(observer)
            if sun.alt < threshold:
                time1 = observer.date
                break
            dt += time_step
            observer.date = dt.strftime('%Y/%m/%d %H:%M:%S')

        # 继续寻找太阳升到-12°的时间
        while True:
            dt += time_step
            observer.date = dt.strftime('%Y/%m/%d %H:%M:%S')
            sun.compute(observer)
            if sun.alt > threshold:
                time2 = observer.date
                break

        # 计算时间差
        time1_utc = datetime.datetime.strptime(str(time1), '%Y/%m/%d %H:%M:%S')#傍晚
        time2_utc = datetime.datetime.strptime(str(time2), '%Y/%m/%d %H:%M:%S')#清晨
        duration = time2_utc - time1_utc
        if is_set:
            t_comet.append(ts.utc(time1_utc.year, time1_utc.month, time1_utc.day, time1_utc.hour, time1_utc.minute, time1_utc.second))
        else:
            t_comet.append(ts.utc(time2_utc.year, time2_utc.month, time2_utc.day, time2_utc.hour, time2_utc.minute, time2_utc.second))
        time_temp=time_temp+datetime.timedelta(days=1)

    # 加载太阳系天体数据（行星及以上）
    eph = load('de421.bsp')
    sun = eph['sun']
    earth = eph['earth']

    # 加载小行星中心数据，创建彗星对象
    with load.open('https://cobs.si/api/elements.api?format=mpc&mag=obs') as f:
        comets = mpc.load_comets_dataframe(f).set_index("designation", drop=False)
    # n = 'C/2024 G3 (ATLAS)'
    # 删掉designation为空的行
    comets = comets[comets['designation'].notna()]
    #把comet的year改成float
    comets['perihelion_year'] = comets['perihelion_year'].astype(float)
    n = comet_name
    row = comets.loc[n]  # 提取 Tsuchinshan-ATLAS 彗星参数
    print(row)
    comet = sun + mpc.comet_orbit(row, ts, GM_SUN)
    mag_h=row.magnitude_g
    mag_n=row.magnitude_k
    # 计算彗星路径
    location = earth + wgs84.latlon(lat, lon)  # 北京的地理位置
    df_result=pd.DataFrame(columns=['time','alt','az','mag','ra','dec'])
    # 计算彗星在图表上的方位角和高度
    for time in t_comet:
        comet_pos = comet.at(time)
        earth_pos = earth.at(time)
        r = comet_pos.distance().au
        d = (comet_pos - earth_pos).distance().au
        m = mag_h + 5 * np.log10(d) + 2.5 * mag_n * np.log10(r)
        comet_positions = location.at(time).observe(comet).apparent()
        comet_alt, comet_az,_ = comet_positions.altaz()
        ra, dec,_ = comet_positions.radec()
        dt=time.utc_datetime()
        dt=dt+datetime.timedelta(hours=8)
        
        df_result.loc[len(df_result)]=[dt, comet_alt.degrees, comet_az.degrees, m, decimal_to_hms(ra.hours), decimal_to_dms(dec.degrees)]
    return df_result


def get_brightest_comet_list_by_location_and_time(lon,lat,time,mag_threhold=15):
    # 加载天文历
    ts = load.timescale()
    t_comet=[]
    time_0=datetime.datetime.strptime(time, '%Y%m%d%H')
    time_0=time_0-datetime.timedelta(hours=8)
    for i in range(8):
        t_comet.append(ts.utc(time_0.year, time_0.month, time_0.day, time_0.hour, 0, 0))
        time_0=time_0+datetime.timedelta(hours=1)
    # 加载太阳系天体数据（行星及以上）
    eph = load('de421.bsp')
    sun = eph['sun']
    earth = eph['earth']
    df_comet=pd.DataFrame(columns=['time','comet','alt','az','mag','ra','dec'])
    # 加载小行星中心数据，创建彗星对象
    with load.open('https://cobs.si/api/elements.api?format=mpc&mag=obs') as f:
        comets = mpc.load_comets_dataframe(f).set_index("designation", drop=False)
        print('第一步：在第一个时间点筛选亮度符合条件的彗星...')
    # 删掉designation为空的行
    comets = comets[comets['designation'].notna()]
    #把comet的year改成float
    comets['perihelion_year'] = comets['perihelion_year'].astype(float)
    first_time = t_comet[0]
    bright_comets = []  # 存储符合亮度条件的彗星信息
    
    # 第一次循环：筛选出亮度符合条件的彗星
    for row in comets.iterrows():
        try:
            comet = sun + mpc.comet_orbit(row[1], ts, GM_SUN)
            mag_h = row[1].magnitude_g
            mag_n = row[1].magnitude_k
            name = row[1].designation
            
            # 计算第一个时间点的亮度
            comet_pos = comet.at(first_time)
            earth_pos = earth.at(first_time)
            r = comet_pos.distance().au
            d = (comet_pos - earth_pos).distance().au
            m = mag_h + 5 * np.log10(d) + 2.5 * mag_n * np.log10(r)
            
            # 如果亮度符合条件，保存彗星信息
            if m <= mag_threhold:
                bright_comets.append(row)
            
        except Exception as e:
            print(f"计算彗星 {row[1].designation} 时出错: {e}")
            continue
    print(f"筛选出 {len(bright_comets)} 个亮度符合条件的彗星（原总数：{len(comets)}）")
    for row in bright_comets:
        comet = sun + mpc.comet_orbit(row[1], ts, GM_SUN)
        mag_h=row[1].magnitude_g
        mag_n=row[1].magnitude_k
        # 计算彗星路径
        location = earth + wgs84.latlon(lat, lon)  # 北京的地理位置
        time=t_comet[0]
        name=row[1].designation
        comet_pos = comet.at(time)
        earth_pos = earth.at(time)
        r = comet_pos.distance().au
        d = (comet_pos - earth_pos).distance().au
        m = mag_h + 5 * np.log10(d) + 2.5 * mag_n * np.log10(r)
        comet_positions = location.at(time).observe(comet).apparent()
        comet_alt, comet_az,_ = comet_positions.altaz()
        ra, dec,_ = comet_positions.radec()
        ra=decimal_to_hms(ra.hours)
        dec=decimal_to_dms(dec.degrees)
        dt=time.utc_datetime()
        dt=dt+datetime.timedelta(hours=8)
        df_comet.loc[len(df_comet)]=[dt, name,comet_alt.degrees, comet_az.degrees, m, ra, dec]
    df_comet=df_comet[df_comet['mag']<=mag_threhold]
    df_comet=df_comet.sort_values(by='mag',ascending=True)

    return df_comet

def get_brightest_comet_list_by_location_and_timerange(lon,lat,time,mag_threhold=15,alt_threhold=30):
    # 加载天文历
    ts = load.timescale()
    t_comet=[]
    time_0=datetime.datetime.strptime(time, '%Y%m%d%H')
    time_0=time_0-datetime.timedelta(hours=8)
    for i in range(8):
        t_comet.append(ts.utc(time_0.year, time_0.month, time_0.day, time_0.hour, 0, 0))
        time_0=time_0+datetime.timedelta(hours=1)
    
    # 加载太阳系天体数据（行星及以上）
    eph = load('de421.bsp')
    sun = eph['sun']
    earth = eph['earth']
    location = earth + wgs84.latlon(lat, lon)
    
    # 加载小行星中心数据，创建彗星对象
    with load.open('https://cobs.si/api/elements.api?format=mpc&mag=obs') as f:
        comets = mpc.load_comets_dataframe(f).set_index("designation", drop=False)
    # 删掉designation为空的行
    comets = comets[comets['designation'].notna()]
    #把comet的year改成float
    comets['perihelion_year'] = comets['perihelion_year'].astype(float)
    print('第一步：在第一个时间点筛选亮度符合条件的彗星...')
    first_time = t_comet[0]
    bright_comets = []  # 存储符合亮度条件的彗星信息
    
    # 第一次循环：筛选出亮度符合条件的彗星
    for row in comets.iterrows():
        try:
            comet = sun + mpc.comet_orbit(row[1], ts, GM_SUN)
            mag_h = row[1].magnitude_g
            mag_n = row[1].magnitude_k
            name = row[1].designation
            
            # 计算第一个时间点的亮度
            comet_pos = comet.at(first_time)
            earth_pos = earth.at(first_time)
            r = comet_pos.distance().au
            d = (comet_pos - earth_pos).distance().au
            m = mag_h + 5 * np.log10(d) + 2.5 * mag_n * np.log10(r)
            
            # 如果亮度符合条件，保存彗星信息
            if m <= mag_threhold:
                bright_comets.append({
                    'row': row[1],
                    'comet': comet,
                    'name': name,
                    'mag_h': mag_h,
                    'mag_n': mag_n
                })
        except Exception as e:
            print(f"计算彗星 {row[1].designation} 时出错: {e}")
            continue
    
    print(f'筛选出 {len(bright_comets)} 个亮度符合条件的彗星（原总数：{len(comets)}）')
    
    # 第二步：对筛选出的彗星计算所有时间点的位置
    df_res_list = []
    for time_idx, time in enumerate(t_comet):
        print(f'计算时间点 {time_idx+1}/{len(t_comet)}: {time}')
        df_comet = pd.DataFrame(columns=['time','comet','alt','az','mag','ra','dec'])
        
        for comet_info in bright_comets:
            try:
                comet = comet_info['comet']
                name = comet_info['name']
                mag_h = comet_info['mag_h']
                mag_n = comet_info['mag_n']
                
                # 计算当前时间点的位置和亮度
                comet_pos = comet.at(time)
                earth_pos = earth.at(time)
                r = comet_pos.distance().au
                d = (comet_pos - earth_pos).distance().au
                m = mag_h + 5 * np.log10(d) + 2.5 * mag_n * np.log10(r)
                
                comet_positions = location.at(time).observe(comet).apparent()
                comet_alt, comet_az, _ = comet_positions.altaz()
                ra, dec, _ = comet_positions.radec()
                ra_formatted = decimal_to_hms(ra.hours)
                dec_formatted = decimal_to_dms(dec.degrees)
                
                dt = time.utc_datetime()
                dt = dt + datetime.timedelta(hours=8)
                
                df_comet.loc[len(df_comet)] = [dt, name, comet_alt.degrees, comet_az.degrees, m, ra_formatted, dec_formatted]
            
            except Exception as e:
                print(f"计算彗星 {name} 在时间 {time} 时出错: {e}")
                continue
        
        # 应用高度角和亮度筛选
        df_comet = df_comet[df_comet['mag'] <= mag_threhold]
        df_comet = df_comet[df_comet['alt'] >= alt_threhold]
        df_comet = df_comet.sort_values(by='mag', ascending=True)
        
        if not df_comet.empty:
            df_res_list.append(df_comet)
        print(f'该时间点找到 {len(df_comet)} 个符合条件的彗星')
    
    if df_res_list:
        df_res = pd.concat(df_res_list, ignore_index=True)
        print(f'总共找到 {len(df_res)} 条记录')
        return df_res
    else:
        print('未找到符合条件的彗星')
        return pd.DataFrame(columns=['time','comet','alt','az','mag','ra','dec'])



def get_brightest_comet_list_by_location_and_date_at_night(lon,lat,date,mag_threhold=15,alt_threhold=30):
    ts = load.timescale()
    observer = ephem.Observer()
    observer.lat = str(lat)
    observer.lon = str(lon)
    observer.elevation = 0 
    time_temp=datetime.datetime.strptime(date, '%Y%m%d')
    observer.date = time_temp  # 日期格式如 '2023/10/15'

    # 获取日落时间
    sunset = observer.next_setting(ephem.Sun())
    observer.date = sunset

    # 定义太阳高度阈值
    threshold = ephem.degrees('-12')

    # 从日落时间开始，寻找太阳降到-12°的时间
    sun = ephem.Sun()
    time_step = datetime.timedelta(seconds=1)
    dt = datetime.datetime.strptime(str(observer.date), '%Y/%m/%d %H:%M:%S')
    dt += time_step
    observer.date = dt.strftime('%Y/%m/%d %H:%M:%S')
    while True:
        sun.compute(observer)
        if sun.alt < threshold:
            time1 = observer.date
            break
        dt += time_step
        observer.date = dt.strftime('%Y/%m/%d %H:%M:%S')

    # 继续寻找太阳升到-12°的时间
    while True:
        dt += time_step
        observer.date = dt.strftime('%Y/%m/%d %H:%M:%S')
        sun.compute(observer)
        if sun.alt > threshold:
            time2 = observer.date
            break

    # 计算时间差
    time1_utc = datetime.datetime.strptime(str(time1), '%Y/%m/%d %H:%M:%S')#傍晚
    time2_utc = datetime.datetime.strptime(str(time2), '%Y/%m/%d %H:%M:%S')#清晨

    t_comet=[]
    t_comet.append(ts.utc(time1_utc.year, time1_utc.month, time1_utc.day, time1_utc.hour, time1_utc.minute, time1_utc.second))
    #t_temp设置为time1_utc后的第一个整点
    t_temp=time1_utc+datetime.timedelta(hours=1)
    t_temp=t_temp.replace(minute=0,second=0)
    while t_temp<=time2_utc:
        t_comet.append(ts.utc(t_temp.year, t_temp.month, t_temp.day, t_temp.hour, t_temp.minute, t_temp.second))
        t_temp=t_temp+datetime.timedelta(hours=1)
    t_comet.append(ts.utc(time2_utc.year, time2_utc.month, time2_utc.day, time2_utc.hour, time2_utc.minute, time2_utc.second))

    
    # 加载太阳系天体数据（行星及以上）
    eph = load('de421.bsp')
    sun = eph['sun']
    earth = eph['earth']
    location = earth + wgs84.latlon(lat, lon)
    
    # 加载小行星中心数据，创建彗星对象
    with load.open('https://cobs.si/api/elements.api?format=mpc&mag=obs') as f:
        comets = mpc.load_comets_dataframe(f).set_index("designation", drop=False)
    # 删掉designation为空的行
    comets = comets[comets['designation'].notna()]
    #把comet的year改成float
    comets['perihelion_year'] = comets['perihelion_year'].astype(float)
    # print('第一步：在第一个时间点筛选亮度符合条件的彗星...')
    first_time = t_comet[0]
    bright_comets = []  # 存储符合亮度条件的彗星信息
    
    # 第一次循环：筛选出亮度符合条件的彗星
    for row in comets.iterrows():
        try:
            comet = sun + mpc.comet_orbit(row[1], ts, GM_SUN)
            mag_h = row[1].magnitude_g
            mag_n = row[1].magnitude_k
            name = row[1].designation
            
            # 计算第一个时间点的亮度
            comet_pos = comet.at(first_time)
            earth_pos = earth.at(first_time)
            r = comet_pos.distance().au
            d = (comet_pos - earth_pos).distance().au
            m = mag_h + 5 * np.log10(d) + 2.5 * mag_n * np.log10(r)
            
            # 如果亮度符合条件，保存彗星信息
            if m <= mag_threhold:
                bright_comets.append({
                    'row': row[1],
                    'comet': comet,
                    'name': name,
                    'mag_h': mag_h,
                    'mag_n': mag_n
                })
        except Exception as e:
            print(f"计算彗星 {row[1].designation} 时出错: {e}")
            continue
    
    # print(f'筛选出 {len(bright_comets)} 个亮度符合条件的彗星（原总数：{len(comets)}）')
    
    # 第二步：对筛选出的彗星计算所有时间点的位置
    df_res_list = []
    for time_idx, time in enumerate(t_comet):
        # print(f'计算时间点 {time_idx+1}/{len(t_comet)}: {time}')
        df_comet = pd.DataFrame(columns=['time','comet','alt','az','mag','ra','dec'])
        
        for comet_info in bright_comets:
            try:
                comet = comet_info['comet']
                name = comet_info['name']
                mag_h = comet_info['mag_h']
                mag_n = comet_info['mag_n']
                
                # 计算当前时间点的位置和亮度
                comet_pos = comet.at(time)
                earth_pos = earth.at(time)
                r = comet_pos.distance().au
                d = (comet_pos - earth_pos).distance().au
                m = mag_h + 5 * np.log10(d) + 2.5 * mag_n * np.log10(r)
                
                comet_positions = location.at(time).observe(comet).apparent()
                comet_alt, comet_az, _ = comet_positions.altaz()
                ra, dec, _ = comet_positions.radec()
                ra_formatted = decimal_to_hms(ra.hours)
                dec_formatted = decimal_to_dms(dec.degrees)
                
                dt = time.utc_datetime()
                dt = dt + datetime.timedelta(hours=8)
                
                df_comet.loc[len(df_comet)] = [dt, name, comet_alt.degrees, comet_az.degrees, m, ra_formatted, dec_formatted]
            
            except Exception as e:
                print(f"计算彗星 {name} 在时间 {time} 时出错: {e}")
                continue
        
        # 应用高度角和亮度筛选
        df_comet = df_comet[df_comet['mag'] <= mag_threhold]
        df_comet = df_comet[df_comet['alt'] >= alt_threhold]
        df_comet = df_comet.sort_values(by='mag', ascending=True)
        
        if not df_comet.empty:
            df_res_list.append(df_comet)
        # print(f'该时间点找到 {len(df_comet)} 个符合条件的彗星')
    
    if df_res_list:
        df_res = pd.concat(df_res_list, ignore_index=True)
        print(f'总共找到 {len(df_res)} 条记录')
        return df_res
    else:
        print('未找到符合条件的彗星')
        return pd.DataFrame(columns=['time','comet','alt','az','mag','ra','dec'])
# df=get_brightest_comet_list_by_location_and_date_at_night(125,45,'20250823',15,30)
# df=get_comet_location_by_sunset_time_and_lonlat('C/2024 G3 (ATLAS)',116.391,39.904,'20250101','20250130',True)
# df=get_brightest_comet_list_by_location_and_time(125.917397,41.716997,'2025041023')
# df=get_brightest_comet_list_by_location_and_timerange(125.917397,41.716997,'2025042219')
# print(df)
# 
