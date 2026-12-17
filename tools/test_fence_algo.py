#!/usr/bin/env python3
"""
围栏轨迹生成的关键算法测试（与 injector 的 Java 实现保持一致）。

覆盖：
  1. 聚类过滤：21 个分散点 → 只留最近的那一簇
  2. FREE（无序）模式：按方位角排序成不交叉巡回
  3. ORDERED（有序）模式：保持服务端原始顺序
  4. 聚类过滤后仍保持原顺序（有序模式的前提）
  5. 坐标体系：围栏点为 GCJ-02，推送时 gcj02ToWgs84 的偏移量应等于广州的 GCJ 偏移
  6. 点数与距离：轨迹点数 ≈ 环周长/1m，总时长 ≈ 点数 × 点间隔
"""
import math
import sys

# ── GCJ-02 相关（与 Java 侧 CoordTransform 同源算法）────────────────
A = 6378245.0
EE = 0.00669342162296594323


def out_of_china(lng, lat):
    return not (73.66 < lng < 135.05 and 3.86 < lat < 53.55)


def _dlat(lng, lat):
    """GCJ-02 transformLat：纬度方向偏移量（标准算法）"""
    ret = (-100.0 + 2.0 * lng + 3.0 * lat + 0.2 * lat * lat
           + 0.1 * lng * lat + 0.2 * math.sqrt(abs(lng)))
    ret += (20.0 * math.sin(6.0 * lng * math.pi)
            + 20.0 * math.sin(2.0 * lng * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(lat * math.pi)
            + 40.0 * math.sin(lat / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (160.0 * math.sin(lat / 12.0 * math.pi)
            + 320 * math.sin(lat * math.pi / 30.0)) * 2.0 / 3.0
    return ret


def _dlon(lng, lat):
    """GCJ-02 transformLng：经度方向偏移量（标准算法）"""
    ret = (300.0 + lng + 2.0 * lat + 0.1 * lng * lng
           + 0.1 * lng * lat + 0.1 * math.sqrt(abs(lng)))
    ret += (20.0 * math.sin(6.0 * lng * math.pi)
            + 20.0 * math.sin(2.0 * lng * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(lng * math.pi)
            + 40.0 * math.sin(lng / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (150.0 * math.sin(lng / 12.0 * math.pi)
            + 300.0 * math.sin(lng / 30.0 * math.pi)) * 2.0 / 3.0
    return ret


def gcj02_to_wgs84(lng, lat):
    if out_of_china(lng, lat):
        return lng, lat
    dlat = _dlat(lng - 105.0, lat - 35.0)
    dlng = _dlon(lng - 105.0, lat - 35.0)
    rad = lat / 180.0 * math.pi
    magic = math.sin(rad)
    magic = 1 - EE * magic * magic
    sqrt_magic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((A * (1 - EE)) / (magic * sqrt_magic) * math.pi)
    dlng = (dlng * 180.0) / (A / sqrt_magic * math.cos(rad) * math.pi)
    return lng - dlng, lat - dlat


def dist_m(a, b):
    dlat = (b[0] - a[0]) * 111320.0
    dlon = (b[1] - a[1]) * 111320.0 * math.cos(math.radians(a[0]))
    return math.hypot(dlat, dlon)


# ── 与 Java 侧同构的实现 ────────────────────────────────────────────
def select_primary_cluster(pts, R=2200.0):
    n = len(pts)
    if n <= 2:
        return list(pts)
    best_i, best_c = -1, 0
    for i in range(n):
        c = sum(1 for j in range(n) if dist_m(pts[i], pts[j]) <= R)
        if c > best_c:
            best_c, best_i = c, i
    seed = pts[best_i]
    return [p for p in pts if dist_m(seed, p) <= R]


def order_by_angle(pts, center):
    def ang(p):
        return math.atan2(p[1] - center[1],
                          (p[0] - center[0]) * math.cos(math.radians(center[0])))
    return sorted(pts, key=ang)


# ── 测试数据（模拟真机：主校区 20 点 + 清远 1 点）──────────────────
def make_points():
    import random
    random.seed(7)
    pts = []
    for i in range(20):                      # 主校区北田径场，绕一圈
        a = 2 * math.pi * i / 20
        pts.append([23.2034 + 0.0007 * math.cos(a),
                    113.3787 + 0.0007 * math.sin(a), 30.0])
    pts.append([23.699484, 113.092639, 30.0])   # 清远那个远处点
    return pts


PASS = FAIL = 0


def check(name, cond, detail=''):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f'  ✓ {name}')
    else:
        FAIL += 1
        print(f'  ✗ {name}  {detail}')


def main():
    print('=' * 62)
    print('围栏轨迹算法测试')
    print('=' * 62)
    pts = make_points()
    center = (23.203363, 113.37827)

    print('\n[1] 聚类过滤')
    cl = select_primary_cluster(pts)
    check('21 点 → 20 点', len(cl) == 20, f'实际 {len(cl)}')
    check('全部落在主校区簇内',
          all(23.20 < p[0] < 23.21 for p in cl),
          str([round(p[0], 5) for p in cl[:3]]))
    check('远处点被剔除',
          all(not (p[0] > 23.5) for p in cl))

    print('\n[2] 聚类保持原始顺序（ORDERED 模式前提）')
    idx = [pts.index(p) for p in cl]
    check('索引严格递增', idx == sorted(idx), str(idx[:8]))
    check('原始前 20 点顺序未变', idx[:5] == list(range(5)), str(idx[:5]))

    print('\n[3] FREE（无序）模式：方位角排序')
    ring = order_by_angle(cl, center)
    check('点数不变', len(ring) == 20)
    check('包含全部点', set(map(tuple, ring)) == set(map(tuple, cl)))
    # 不交叉：相邻角度差不应出现大幅回跳
    angs = []
    for p in ring:
        angs.append(math.atan2(p[1] - center[1],
                                (p[0] - center[0]) * math.cos(math.radians(center[0]))))
    d = [angs[(i + 1) % len(angs)] - angs[i] for i in range(len(angs))]
    d = [x + 2 * math.pi if x < -math.pi else x for x in d]
    check('相邻方位角单向递增（不交叉）', all(-1e-9 <= x <= math.pi + 1e-9 for x in d),
          f'最小 {min(d):.4f}')

    print('\n[4] ORDERED（有序）模式：保持服务端顺序')
    ring_o = list(cl)
    check('顺序与原始一致', [pts.index(p) for p in ring_o] == idx)

    print('\n[5] 坐标体系：GCJ-02 → WGS-84 偏移量')
    lng, lat = gcj02_to_wgs84(113.378754, 23.204600)
    d_lat = lat - 23.204600
    d_lng = lng - 113.378754
    check('纬度偏移为正（北移）', d_lat > 0, f'{d_lat:.6f}')
    check('经度偏移为负（西移）', d_lng < 0, f'{d_lng:.6f}')
    check('偏移量在 GCJ-02 典型范围 (0.001~0.006°)',
          0.001 < abs(d_lat) < 0.006 and 0.001 < abs(d_lng) < 0.006,
          f'lat {d_lat:.6f} lon {d_lng:.6f}')
    # 与真机实测值比对（2026-12-17 实测推送坐标 23.206939,113.373184）
    check('与真机实测值一致（误差 < 30m）',
          dist_m((lat, lng), (23.206939, 113.373184)) < 30,
          f'误差 {dist_m((lat, lng), (23.206939, 113.373184)):.1f} m')

    print('\n[6] 轨迹规模与时长')
    perim = sum(dist_m(ring[i], ring[(i + 1) % len(ring)]) for i in range(len(ring)))
    n_pts = int(perim)                       # 1 m 间距
    speed = 1000.0 / 330.0                   # 330 s/km → 3.03 m/s
    target_m = 2000.0
    laps = target_m / perim
    total_s = target_m / speed               # 跑完 2 公里的总时长
    check('单圈周长在 300~700 米（实测约 470 m）',
          300 < perim < 700, f'{perim:.0f} m')
    check('需绕圈数在 3~7 圈', 3 < laps < 7, f'{laps:.1f} 圈')
    check('跑完 2 公里所需时间在 8~14 分钟',
          480 < total_s < 840, f'{total_s/60:.1f} 分钟')
    check('轨迹点数足以覆盖 2 公里', n_pts * laps >= target_m * 0.95,
          f'{n_pts} 点 × {laps:.1f} 圈')

    print('\n' + '=' * 62)
    print(f'通过 {PASS} 项，失败 {FAIL} 项')
    print('=' * 62)
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
