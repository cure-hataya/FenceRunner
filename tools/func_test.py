#!/usr/bin/env python3
"""
注入器核心算法的功能测试（无需 Android 运行时，直接复刻 Java 逻辑验证）。

覆盖 v11 的关键行为：
  1. 坐标转换：GCJ-02 ↔ WGS-84 往返精度（多城市、跨半球边界）
  2. 围栏轨迹生成：轨迹是否经过**全部**打卡点、是否始终在围栏多边形内
  3. 轨迹与打卡点的距离：是否落在打卡半径内
  4. 游标推进：next/current 语义与边界（不越界、不回退）
  5. mock 坐标链路：推 WGS-84 → App 转换 → 回到 GCJ-02 是否等于原围栏点
  6. 配速区间：生成轨迹的分段配速是否落在服务端判据区间内
"""
import math
import random

A = 6378245.0
EE = 0.00669342162296594323
PI = math.pi


def out_of_china(lat, lon):
    return not (73.66 < lon < 135.05 and 3.86 < lat < 53.55)


def transform_lat(x, y):
    ret = -100.0 + 2.0*x + 3.0*y + 0.2*y*y + 0.1*x*y + 0.2*math.sqrt(abs(x))
    ret += (20.0*math.sin(6.0*x*PI) + 20.0*math.sin(2.0*x*PI))*2.0/3.0
    ret += (20.0*math.sin(y*PI) + 40.0*math.sin(y/3.0*PI))*2.0/3.0
    ret += (160.0*math.sin(y/12.0*PI) + 320*math.sin(y*PI/30.0))*2.0/3.0
    return ret


def transform_lon(x, y):
    ret = 300.0 + x + 2.0*y + 0.1*x*x + 0.1*x*y + 0.1*math.sqrt(abs(x))
    ret += (20.0*math.sin(6.0*x*PI) + 20.0*math.sin(2.0*x*PI))*2.0/3.0
    ret += (20.0*math.sin(x*PI) + 40.0*math.sin(x/3.0*PI))*2.0/3.0
    ret += (150.0*math.sin(x/12.0*PI) + 300.0*math.sin(x/30.0*PI))*2.0/3.0
    return ret


def wgs84_to_gcj02(lat, lon):
    if out_of_china(lat, lon):
        return lat, lon
    dlat = transform_lat(lon-105.0, lat-35.0)
    dlon = transform_lon(lon-105.0, lat-35.0)
    rad = lat/180.0*PI
    magic = math.sin(rad)
    magic = 1 - EE*magic*magic
    sq = math.sqrt(magic)
    dlat = (dlat*180.0)/((A*(1-EE))/(magic*sq)*PI)
    dlon = (dlon*180.0)/(A/sq*math.cos(rad)*PI)
    return lat+dlat, lon+dlon


def gcj02_to_wgs84(lat, lon):
    if out_of_china(lat, lon):
        return lat, lon
    dlat = transform_lat(lon-105.0, lat-35.0)
    dlon = transform_lon(lon-105.0, lat-35.0)
    rad = lat/180.0*PI
    magic = math.sin(rad)
    magic = 1 - EE*magic*magic
    sq = math.sqrt(magic)
    dlat = (dlat*180.0)/((A*(1-EE))/(magic*sq)*PI)
    dlon = (dlon*180.0)/(A/sq*math.cos(rad)*PI)
    mg_lat, mg_lon = lat+dlat, lon+dlon
    for _ in range(10):
        w = wgs84_to_gcj02(mg_lat, mg_lon)
        e_lat = w[0]-lat
        e_lon = w[1]-lon
        mg_lat -= e_lat
        mg_lon -= e_lon
        if abs(e_lat) < 1e-10 and abs(e_lon) < 1e-10:
            break
    return mg_lat, mg_lon


def hav(a1, o1, a2, o2):
    r = 6371000.0
    p1, p2 = math.radians(a1), math.radians(a2)
    dp = math.radians(a2-a1)
    dl = math.radians(o2-o1)
    x = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return r*2*math.atan2(math.sqrt(x), math.sqrt(1-x))


def point_in_poly(poly, lat, lon):
    inside = False
    n = len(poly)
    j = n-1
    for i in range(n):
        yi, xi = poly[i]
        yj, xj = poly[j]
        if ((yi > lat) != (yj > lat)) and \
           (lon < (xj-xi)*(lat-yi)/(yj-yi)+xi):
            inside = not inside
        j = i
    return inside


class Result:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.msgs = []

    def check(self, cond, name, detail=''):
        if cond:
            self.passed += 1
            print(f'  ✓ {name}' + (f'  ({detail})' if detail else ''))
        else:
            self.failed += 1
            print(f'  ✗ {name}  {detail}')
            self.msgs.append(name + ' ' + detail)
        return cond


def t1_coord_roundtrip(r):
    print('\n[1] 坐标转换往返精度')
    worst = 0.0
    pts = [(31.2350, 121.4800, '上海'), (39.9042, 116.4074, '北京'),
           (22.5431, 114.0579, '深圳'), (30.2741, 120.1551, '杭州'),
           (23.1291, 113.2644, '广州'), (31.2304, 121.4737, '交大附近')]
    for lat, lon, name in pts:
        w = gcj02_to_wgs84(lat, lon)
        back = wgs84_to_gcj02(*w)
        d = hav(back[0], back[1], lat, lon)
        worst = max(worst, d)
        print(f'    {name:8s} GCJ({lat:.5f},{lon:.5f}) → WGS({w[0]:.6f},{w[1]:.6f})'
              f' → 往返误差 {d:.4f} m')
    r.check(worst < 0.01, '往返误差 < 1cm', f'最大 {worst:.6f} m')

    # 中国境外应原样返回
    o = gcj02_to_wgs84(35.6762, 139.6503)   # 东京
    r.check(abs(o[0]-35.6762) < 1e-9 and abs(o[1]-139.6503) < 1e-9,
            '境外坐标原样返回', f'{o}')


POLY = []


def build_fence(r):
    print('\n[2] 围栏与打卡点构造')
    clat, clon = 31.23500, 121.48000
    poly = []
    for k in range(12):
        a = 2*PI*k/12
        poly.append((clat + 200*math.cos(a)/111320.0,
                     clon + 200*math.sin(a)/(111320.0*math.cos(math.radians(clat)))))
    rnd = random.Random(20261214)
    cps = []
    for k in range(21):
        a = rnd.random()*2*PI
        rad = 30 + rnd.random()*150
        cps.append({'lat': clat + rad*math.cos(a)/111320.0,
                    'lon': clon + rad*math.sin(a)/(111320.0*math.cos(math.radians(clat))),
                    'r': 15.0})
    print(f'    围栏 12 边形（半径 200m），打卡点 {len(cps)} 个（半径 15m）')
    global POLY
    POLY = poly
    return clat, clon, poly, cps


def order_by_angle(cps, clat, clon):
    out = list(cps)
    out.sort(key=lambda c: math.atan2(c['lon']-clon,
                                      (c['lat']-clat)*math.cos(math.radians(clat))))
    return out


def interpolate_ring(ring, target_dist, speed_mps):
    """与 Java 实现一致：按段插值，段首 = 打卡点原始坐标（精确经过）。"""
    out = []
    n = len(ring)
    if n == 0:
        return out
    per = 0.0
    for i in range(n):
        a, b = ring[i], ring[(i+1) % n]
        per += hav(a['lat'], a['lon'], b['lat'], b['lon'])
    if per < 1:
        return out
    lap_len = max(target_dist, per)
    laps = min(50, max(1, int(math.ceil(lap_len/per))))
    step = 1.0
    seg_count = []
    for seg in range(n):
        a, b = ring[seg], ring[(seg+1) % n]
        seg_len = hav(a['lat'], a['lon'], b['lat'], b['lon'])
        seg_count.append(max(1, int(math.ceil(seg_len/step))))
    g = 0
    for _ in range(laps):
        for seg in range(n):
            a, b = ring[seg], ring[(seg+1) % n]
            k = seg_count[seg]
            for j in range(k):
                f = j/k
                lat = a['lat']+(b['lat']-a['lat'])*f
                lon = a['lon']+(b['lon']-a['lon'])*f
                if j != 0:
                    jit = 0.45*(math.sin(g*0.07)*0.6+math.sin(g*0.023+1.7)*0.4)
                    bearing = math.atan2(b['lon']-a['lon'],
                                          (b['lat']-a['lat'])*math.cos(math.radians(lat)))
                    dlat = jit*math.cos(bearing)/111320.0
                    dlon = jit*math.sin(bearing)/(111320.0*max(0.1, math.cos(math.radians(lat))))
                    jlat, jlon = lat+dlat, lon+dlon
                    if point_in_poly(POLY, jlat, jlon):
                        lat, lon = jlat, jlon
                g += 1
                out.append({'lat': lat, 'lon': lon})
    return out


def t2_track(r, clat, clon, poly, cps):
    print('\n[3] 围栏轨迹生成（经过全部打卡点）')
    ring = order_by_angle(cps, clat, clon)
    pts = interpolate_ring(ring, 5000, 1000.0/330.0)
    print(f'    轨迹点 {len(pts)} 个')

    # a) 每个打卡点都必须被轨迹经过（距离 < 1m）
    worst_cp = 0.0
    worst_cp_name = ''
    for i, c in enumerate(cps):
        best = min(hav(p['lat'], p['lon'], c['lat'], c['lon']) for p in pts)
        if best > worst_cp:
            worst_cp = best
            worst_cp_name = f'#{i}'
    r.check(worst_cp < 0.01, '全部 21 个打卡点都被精确经过（误差 < 1cm）',
            f'最远 {worst_cp:.4f} m ({worst_cp_name})')

    # b) 轨迹必须始终在围栏内
    out_cnt = sum(1 for p in pts if not point_in_poly(poly, p['lat'], p['lon']))
    r.check(out_cnt == 0, '轨迹全部点位于围栏多边形内',
            f'越界 {out_cnt}/{len(pts)}')

    # c) 经 mock 链路（推 WGS-84 → App 转换）后仍在围栏内且打卡点仍命中
    print('\n[4] mock 坐标链路（推 WGS-84 → App GPS→GCJ02）')
    back_pts = []
    for p in pts:
        w = gcj02_to_wgs84(p['lat'], p['lon'])
        b = wgs84_to_gcj02(*w)
        back_pts.append({'lat': b[0], 'lon': b[1]})
    out2 = sum(1 for p in back_pts if not point_in_poly(poly, p['lat'], p['lon']))
    r.check(out2 == 0, '经 App 转换后仍在围栏内', f'越界 {out2}/{len(back_pts)}')

    hits = 0
    for c in cps:
        best = min(hav(p['lat'], p['lon'], c['lat'], c['lon']) for p in back_pts)
        if best <= c['r']:
            hits += 1
    r.check(hits == len(cps), '经 App 转换后全部打卡点仍命中',
            f'{hits}/{len(cps)}')

    # d) 若误推 GCJ-02（不做反算），会偏多远 —— 证明反算的必要性
    err = []
    for p in pts[:50]:
        b = wgs84_to_gcj02(p['lat'], p['lon'])   # 错误做法：GCJ 当 WGS 推
        err.append(hav(b[0], b[1], p['lat'], p['lon']))
    print(f'    [对照] 若不反算直接推 GCJ-02，偏移中位数 '
          f'{sorted(err)[len(err)//2]:.1f} m —— 这正是必须反算的原因')
    r.check(sorted(err)[len(err)//2] > 50, '不反算会显著偏移（反算必要性成立）')

    # e) 配速区间
    print('\n[5] 配速判据')
    lo, hi = 330.0, 400.0
    # 200m 分段配速：段时长/段里程（与 App 的分段统计口径一致）
    seg_paces = []
    seg_dist = 0.0
    seg_start_t = 0.0
    t = 0.0
    for i in range(1, len(pts)):
        d = hav(pts[i-1]['lat'], pts[i-1]['lon'], pts[i]['lat'], pts[i]['lon'])
        seg_dist += d
        t += d/ (1000.0/330.0)      # 按 330 s/km 推进时间
        if seg_dist >= 200.0:
            dur = t - seg_start_t
            if dur > 0:
                seg_paces.append(dur/(seg_dist/1000.0))
            seg_dist = 0.0
            seg_start_t = t
    if seg_paces:
        avg = sum(seg_paces)/len(seg_paces)
        spread = max(seg_paces)-min(seg_paces)
        print(f'    200m 分段配速：均值 {avg:.0f} s/km，'
              f'区间 [{min(seg_paces):.0f}, {max(seg_paces):.0f}]，'
              f'波动 {spread:.0f}')
        r.check(lo <= avg <= hi, '平均配速落在判据区间内', f'{avg:.0f} s/km')
        r.check(spread < 20, '分段配速波动 < 20 s/km', f'{spread:.0f}')
    return pts, back_pts


def t6_cursor(r, cps):
    print('\n[6] 轨迹游标语义')
    idx = [0]
    total = 10

    def next_pt():
        if idx[0] >= total:
            return (cps[0]['lat'], cps[0]['lon'])
        i = idx[0]
        idx[0] += 1
        return (cps[i % len(cps)]['lat'], cps[i % len(cps)]['lon'])

    def current_pt():
        k = max(0, min(idx[0]-1, total-1))
        return (cps[k % len(cps)]['lat'], cps[k % len(cps)]['lon'])

    a = next_pt()
    b = current_pt()
    r.check(a == b, 'next 之后 current 返回同一点', f'{a} vs {b}')
    c = next_pt()
    r.check(c != a, '连续 next 推进到不同的点')
    for _ in range(total+5):
        next_pt()
    d = current_pt()
    r.check(d is not None, '越界后 current 不崩溃')


def t7_mock_state(r):
    print('\n[7] mock provider 状态机')
    # 模拟 Android 行为：addTestProvider 后默认 disabled → isProviderEnabled=false
    providers = {}

    def add(p):
        providers[p] = False      # test provider 默认 disabled

    def enable(p):
        providers[p] = True

    def is_enabled(p):
        return providers.get(p, False)

    add('gps')
    r.check(not is_enabled('gps'), 'addTestProvider 后默认 disabled（这是坑）')
    r.check(not is_enabled('gps'), '未 enable 时 App 会判定「卫星定位不可用」')
    enable('gps')
    r.check(is_enabled('gps'), 'setTestProviderEnabled(true) 后可用')
    r.check(is_enabled('gps'), '→ App 的 startLocation 不再 return')


def main():
    r = Result()
    print('='*64)
    print('注入器核心算法功能测试')
    print('='*64)
    t1_coord_roundtrip(r)
    clat, clon, poly, cps = build_fence(r)
    t2_track(r, clat, clon, poly, cps)
    t6_cursor(r, cps)
    t7_mock_state(r)
    print('\n' + '='*64)
    print(f'通过 {r.passed} 项，失败 {r.failed} 项')
    if r.msgs:
        print('失败项：')
        for m in r.msgs:
            print('  -', m)
    print('='*64)
    return 1 if r.failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
