#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""定位销圆孔与腰型孔识别，支持可选三维可视化和详细耗时统计。

输入：定位销 MCP、螺母、压紧 MCP、合并钣金 STL。
核心输出：目标板层沿 MCP 法向最高侧孔口的中心、孔轴单位法向。
孔口方向：所有成功路径统一以输入 MCP 法向为“上”；双孔口直接选择最高侧，单孔口拟合通过当前板层两侧表面配对确认上孔口，再沿孔轴移动最终原点。
贯通验证：仅多层钣金回退强制要求另一侧孔口、至少 0.5 mm 柱高及上下等径；普通圆孔、腰型孔和单圆回退保持原接受规则。
拟合模式：multi 三圆拟合空间孔轴；joint 单三维圆；plane 单表面平面圆。
搜索策略：MCP 中心圆孔快速通道优先；随后按 20 → 30 mm 搜索圆孔，再按 20 → 35 mm 和候选距离选择孔位，XY／深度扩展由错误类型和边界证据控制。
圆孔路线：保持原方案，在 MCP 初始平面进行 32 方向、1 mm 门槛粗拟合，再拟合孔周板面并执行多圆／单圆精修。
腰型孔路线：仅在当前候选的圆孔原流程失败后启用；复用粗网格表面交点预校正板面，粗腰型孔通过后再拟合孔周精细板面。
后备触发：仅无候选或出现孔内起点被遮挡的证据时启用，先多层分离、后反向腰型孔；普通拟合质量失败不再无条件执行这两套回退。
螺母放宽：circle_only 仅执行圆孔搜索，不进入腰型孔、反向法向和多层回退。
两种孔形的最终孔口均使用 96 方向细化，粗网格预校正平面不参与圆孔拟合，也不直接作为腰型孔最终法向。
性能策略：圆孔候选总预算 8 个、正向和反向腰型孔各 4 个、多层最多 4 层；按 MCP 局部包络截取三角面子网格。
射线优化：材料与孔壁搜索取首命中，其余孔边和板面查询批量求交，精细扫描限制在粗轮廓附近。
批量求交异常时自动分块并定位到单射线重试；仍失败则报告操作阶段、异常射线和底层错误，不把异常当作无交点。
可视化复用：直接复用主流程成功的粗筛网格和最终拟合，不重复完整识别。
孔径规则：普通孔默认四舍五入为整数后再减 0.1 mm 得到销径；螺母销直接查型号前缀—销径表。
孔位筛选：圆孔直径或腰型孔短边宽度小于 5 mm 时不用于定位销布置，等于 5 mm 的孔保留。
孔形优先级：先在 30 mm 内寻找合适圆孔；若均不可用，再按候选中心距离由近到远选择可完整拟合的圆孔或腰型孔。
配对规则：配对MCP 为 null 时转动方向保持 null；为有效 ID 时，以两个最终定位销中心连线在当前销法向平面上的单位投影作为转动方向，并由当前销指向配对销。
切尖规则：以拟合圆心为底面圆心、定位销法向为轴线，用半径 R、高度 R/tan(15°)＋5 mm 的圆柱区域检测另一层钣金；仅当圆柱底面被遮挡的面积比例至少为 50% 时才切尖，输出字段 需切尖MCP钣金间距 取区域内最小法向层间净距，否则保留压紧 MCP 的固定切尖规则。
射线优化：径向矩阵采样和各轮二分使用批量射线，避免逐点调用。
孔口侧：最终输出前统一校正到目标板层上孔口；单侧拟合以当前拟合面为锚点配对同一板层的两侧表面，不以全局最高面或其他钣金层替代目标孔口。
距离优先：仅用于 30 mm 内没有合适圆孔后的第二阶段，候选中心由近到远，同一候选圆孔失败后尝试腰型孔。
耗时统计：输出粗筛、各拟合步骤、每个 MCP、STL 加载及可视化逐图渲染耗时。
依赖：numpy、scipy、trimesh、rtree；可视化额外需要 matplotlib。

命令行：
    python main.py
    python main.py 算法传入.json -o 算法传出.json --diagnostics
    python main.py 算法传入.json -o 算法传出.json --diagnostics --profile
    python main.py 算法传入.json --fit-mode plane --diagnostics
    python main.py 算法传入.json --visualize --visualization-dir 可视化结果
    python main.py 算法传入.json --nut-table 螺母销直径表.json
    python main.py --csharp  # 从标准输入读取 JSON 字符串，标准输出仅写结果 JSON

本地测试缺省输入为 算法传入.json，缺省输出为 算法传出.json。
本地模式相对 STL 路径优先按输入 JSON 所在目录解析；本地和 C# 均会继续查找 main.py 同目录及进程工作目录，仍找不到时报告全部尝试路径。
C# 也可直接调用 locationpin_csharp(json_text)，返回值同样是 JSON 字符串；线上仍建议传 STL 绝对路径。

螺母销直径表格式：{"型号前缀": 定位销直径}，型号采用最长前缀匹配，表中数值不再减间隙。
输入 JSON 提供 螺母销匹配表 时，本地和 C# 均优先使用该字典，不再读取外部表。
未提供输入内表时，本地可用 --nut-table 指定外部表，或依次查找输入 JSON 和 main.py 同目录的 螺母销直径表.json；C# 查找 main.py 同目录的默认表。
所有坐标、距离统一使用 mm；所有方向均为三维向量。
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import cProfile
import json
import math
import pstats
import sys
import time
from dataclasses import dataclass, field, replace
from functools import wraps
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from scipy import ndimage
from scipy.optimize import least_squares
import trimesh


EPS = 1.0e-9
DEFAULT_NUT_PIN_TABLE_FILENAME = "螺母销直径表.json"

# 可视化依赖按需加载，普通圆心识别不要求安装 matplotlib。
plt = None
font_manager = None
Poly3DCollection = None


def _ensure_visualization_dependencies() -> None:
    global plt, font_manager, Poly3DCollection
    if plt is not None:
        return
    try:
        import matplotlib.pyplot as pyplot
        from matplotlib import font_manager as mpl_font_manager
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection as MplPoly3DCollection
    except ImportError as exc:
        raise RuntimeError("开启可视化需要安装 matplotlib") from exc
    plt = pyplot
    font_manager = mpl_font_manager
    Poly3DCollection = MplPoly3DCollection


class HoleIdentificationError(RuntimeError):
    """目标孔无法可靠识别。"""


def _timed_method(name: str):
    """记录识别器内部步骤耗时；保留原函数签名和异常行为。"""
    def decorator(func):
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            with self._timed(name):
                return func(self, *args, **kwargs)
        return wrapper
    return decorator


def _vector(value: Any, name: str) -> np.ndarray:
    if isinstance(value, dict):
        value = [value["X"], value["Y"], value["Z"]]
    result = np.asarray(value, dtype=float)
    if result.shape != (3,) or not np.all(np.isfinite(result)):
        raise ValueError(f"{name}必须是包含 X、Y、Z 的有限三维坐标")
    return result


def _unit(value: Any, name: str) -> np.ndarray:
    result = _vector(value, name)
    length = np.linalg.norm(result)
    if length < EPS:
        raise ValueError(f"{name}不能是零向量")
    return result / length


def _json_vector(value: np.ndarray | None) -> dict[str, float] | None:
    if value is None:
        return None
    return {axis: round(float(component), 6) for axis, component in zip("XYZ", value)}


def _nearest_distance(point: np.ndarray, items: Iterable[dict[str, Any]], key: str) -> tuple[float, dict[str, Any] | None]:
    best_distance = math.inf
    best_item = None
    for item in items:
        reference = _vector(item[key], key)
        distance = float(np.linalg.norm(reference - point))
        if distance < best_distance:
            best_distance = distance
            best_item = item
    return best_distance, best_item


def _match_nut_pin_diameter(
    model: str, table: dict[str, float]
) -> tuple[str, float] | None:
    """螺母型号按前缀匹配；多个前缀命中时取最长者，表中数值直接作为销径。"""
    normalized_model = model.strip().upper()
    matches = []
    for prefix, value in table.items():
        normalized_prefix = str(prefix).strip().upper()
        if normalized_prefix and normalized_model.startswith(normalized_prefix):
            diameter = float(value)
            if not math.isfinite(diameter) or diameter <= 0.0:
                raise ValueError(f"螺母型号前缀 {prefix} 对应的定位销直径必须大于 0")
            matches.append((len(normalized_prefix), str(prefix).strip(), diameter))
    if not matches:
        return None
    _, prefix, diameter = max(matches, key=lambda item: item[0])
    return prefix, diameter


def _output_hole_diameter(fitted_diameter: float, config: AlgorithmConfig) -> float | int:
    """孔径默认四舍五入为 JSON 整数；原始拟合值仅保留在诊断字段中。"""
    if not config.round_hole_diameter:
        return float(fitted_diameter)
    return max(1, math.floor(fitted_diameter + 0.5))


@dataclass
class AlgorithmConfig:
    # 先使用固定小范围；只有当前范围未识别成功时才逐级扩展。
    search_radius: float = 20.0       # 首轮平面 XY 搜索范围
    max_search_radius: float = 35.0   # 失败后最大扩展到 35 mm
    search_expand_factor: float = 1.75 # 20→35 直接扩展，避免增加中间搜索层级
    search_depth: float = 12.0        # 首轮法向单侧搜索深度
    max_search_depth: float = 24.0    # 失败后的最大法向单侧搜索深度
    depth_expand_factor: float = 2.0  # 法向搜索深度扩展倍率
    grid_size: int = 21               # 20 mm 范围内为 21×21，XY 网格步长约 2.0 mm
    max_hole_candidates: int = 2      # 每个搜索层级最多进行后续精细拟合的候选孔数量
    max_circle_attempts: int = 8      # 单 MCP 全部阶段合计的圆孔完整候选预算
    max_slot_attempts: int = 4        # 正向和反向各自合计的腰型孔候选预算
    max_layer_candidates: int = 4     # 多层回退最多进行完整拟合的分离板面数量
    radius_expand_boundary_ratio: float = 0.85 # 候选距 MCP 达到当前半径该比例时才倾向扩大 XY
    candidate_aspect_penalty: float = 0.5      # 候选长宽比惩罚权重，距离仍占主导
    local_mesh_margin: float = 2.0   # 局部三角面 XY／法向包络额外余量
    local_mesh_full_ratio: float = 0.75 # 子网格面数达到原网格该比例时不值得新建索引
    max_slot_length: float = 80.0     # 腰型孔允许的最大总长
    min_slot_aspect_ratio: float = 1.2 # 总长／短边宽度低于该值时不按腰型孔接受
    max_slot_fit_rmse: float = 0.20   # 与圆孔一致；仍结合长宽比、角度覆盖和轮廓几何约束筛选
    boundary_angles: int = 96         # 精细阶段的轮廓采样数量
    middle_section_angles: int = 48   # 中间截面稳定拟合孔轴的采样数量
    radial_step: float = 1.2          # 精细阶段径向粗搜索步长；最终精度仍由二分 tolerance 决定
    radial_block_size: int = 8        # 分块向前扫描，某方向命中后不再计算该方向更远的半径
    boundary_tolerance: float = 0.03  # 精细孔边二分精度；结合整数孔径输出控制计算量
    coarse_boundary_angles: int = 32  # 候选粗筛方向数，仅用于定位与形状初判
    coarse_radial_step: float = 1.5   # 候选粗筛径向步长
    coarse_boundary_tolerance: float = 0.10 # 候选粗筛二分精度
    min_hole_diameter: float = 5.0     # 圆孔直径及腰型孔短边宽度小于 5 mm 时排除，等于 5 mm 保留
    max_hole_diameter: float = 35.0
    min_valid_angle_ratio: float = 0.65
    max_angular_gap_deg: float = 100.0
    max_fit_rmse: float = 0.20
    max_coarse_fit_rmse: float = 1.0  # 圆孔和腰型孔共用的粗轮廓完整拟合门槛
    min_surface_points: int = 12
    fit_mode: str = "multi"           # multi：多截面圆；joint：单三维圆；plane：单平面圆
    max_normal_correction_deg: float = 35.0
    max_axis_rmse: float = 0.30       # 多圆心到空间孔轴的垂直 RMS 上限
    surface_plane_tolerance: float = 0.12 # 鲁棒孔周表面平面的内点阈值
    max_radius_variation: float = 0.30 # 普通多圆超出时警告；多层回退双孔口超出时拒绝
    min_hole_depth: float = 0.50       # 仅多层钣金回退强制要求贯通孔柱高度至少 0.5 mm
    max_slot_direction_difference_deg: float = 10.0 # 腰型孔上下长轴方向允许偏差（无向角）
    pin_clearance: float = 0.1
    tip_cut_distance: float = 5.0
    tip_taper_angle_deg: float = 15.0 # 上层钣金切尖检测使用 R/tan(15°)
    tip_layer_clearance: float = 5.0  # 切尖检测在锥面高度之外再增加 5 mm
    tip_ray_start_offset: float = 0.05 # 目标孔口自命中过滤的数值余量
    tip_min_occluded_area_ratio: float = 0.50 # 圆柱底面被另一层钣金遮挡的面积比例至少达到 50%
    pressure_search_radius: float = 30.0  # 暂定：压紧 MCP 的“附近”阈值
    nut_mcp_search_radius: float = 5.0    # 暂定：MCP 距螺母此距离内直接按螺母销布置
    nut_search_radius: float = 20.0       # 暂定：拟合圆心距螺母此距离内按螺母销布置
    round_hole_diameter: bool = True      # 普通孔孔径圆整为整数后，再减 pin_clearance 得到销径

    def validate(self) -> None:
        if self.search_radius <= 0 or self.search_depth <= 0:
            raise ValueError("搜索半径和搜索深度必须大于 0")
        if self.max_search_radius <= 0 or self.max_search_depth <= 0:
            raise ValueError("最大搜索半径和最大搜索深度必须大于 0")
        if self.search_expand_factor <= 1.0 or self.depth_expand_factor <= 1.0:
            raise ValueError("搜索范围扩展倍率必须大于 1")
        if self.grid_size < 11 or self.grid_size % 2 == 0:
            raise ValueError("grid_size 必须是大于等于 11 的奇数")
        if self.max_hole_candidates < 1:
            raise ValueError("max_hole_candidates 必须大于等于 1")
        if min(self.max_circle_attempts, self.max_slot_attempts, self.max_layer_candidates) < 1:
            raise ValueError("圆孔、腰型孔和多层候选预算都必须大于等于 1")
        if not 0.0 < self.radius_expand_boundary_ratio <= 1.0:
            raise ValueError("半径扩展边界比例必须在 0～1 之间")
        if self.candidate_aspect_penalty < 0 or self.local_mesh_margin < 0:
            raise ValueError("候选形状惩罚和局部网格余量不能小于 0")
        if not 0.0 < self.local_mesh_full_ratio <= 1.0:
            raise ValueError("局部网格完整比例必须在 0～1 之间")
        if self.nut_mcp_search_radius < 0 or self.nut_search_radius < 0:
            raise ValueError("螺母搜索半径不能小于 0")
        if not 0.0 < self.tip_taper_angle_deg < 90.0:
            raise ValueError("tip_taper_angle_deg 必须在 0～90° 之间")
        if self.tip_layer_clearance < 0 or self.tip_ray_start_offset <= 0:
            raise ValueError("切尖附加检测距离不能小于 0，孔口自命中过滤余量必须大于 0")
        if not 0.0 < self.tip_min_occluded_area_ratio <= 1.0:
            raise ValueError("切尖圆柱遮挡面积比例必须在 0～1 之间")
        if self.max_slot_length <= self.max_hole_diameter:
            raise ValueError("max_slot_length 必须大于 max_hole_diameter")
        if self.min_slot_aspect_ratio < 1.0:
            raise ValueError("min_slot_aspect_ratio 不能小于 1")
        if self.max_slot_fit_rmse <= 0:
            raise ValueError("max_slot_fit_rmse 必须大于 0")
        if self.max_coarse_fit_rmse <= 0:
            raise ValueError("max_coarse_fit_rmse 必须大于 0")
        if self.boundary_angles < 48:
            raise ValueError("boundary_angles 不能小于 48")
        if self.middle_section_angles < 24:
            raise ValueError("middle_section_angles 不能小于 24")
        if self.radial_block_size < 1:
            raise ValueError("radial_block_size 必须大于等于 1")
        if self.coarse_boundary_angles < 24:
            raise ValueError("coarse_boundary_angles 不能小于 24")
        if self.coarse_radial_step <= 0 or self.coarse_boundary_tolerance <= 0:
            raise ValueError("粗筛径向步长和二分精度必须大于 0")
        if self.fit_mode not in {"multi", "joint", "plane"}:
            raise ValueError("fit_mode 必须是 multi、joint 或 plane")
        if self.min_surface_points < 6:
            raise ValueError("min_surface_points 不能小于 6")
        if self.surface_plane_tolerance <= 0:
            raise ValueError("surface_plane_tolerance 必须大于 0")
        if self.min_hole_diameter >= self.max_hole_diameter:
            raise ValueError("孔径上下限无效")
        if self.min_hole_depth <= 0:
            raise ValueError("min_hole_depth 必须大于 0")
        if not 0.0 < self.max_slot_direction_difference_deg <= 90.0:
            raise ValueError("腰型孔上下长轴方向偏差必须在 0～90° 之间")


@dataclass
class LocalPlane:
    origin: np.ndarray
    normal: np.ndarray
    u: np.ndarray = field(init=False)
    v: np.ndarray = field(init=False)

    def __post_init__(self) -> None:
        self.origin = np.asarray(self.origin, dtype=float)
        self.normal = np.asarray(self.normal, dtype=float)
        self.normal /= np.linalg.norm(self.normal)
        reference = np.array([1.0, 0.0, 0.0])
        if abs(float(np.dot(reference, self.normal))) > 0.9:
            reference = np.array([0.0, 1.0, 0.0])
        self.u = reference - np.dot(reference, self.normal) * self.normal
        self.u /= np.linalg.norm(self.u)
        self.v = np.cross(self.normal, self.u)
        self.v /= np.linalg.norm(self.v)

    def world(self, xy: np.ndarray) -> np.ndarray:
        xy = np.asarray(xy, dtype=float)
        return self.origin + xy[..., 0, None] * self.u + xy[..., 1, None] * self.v

    def project(self, point: np.ndarray) -> np.ndarray:
        delta = point - self.origin
        return np.array([np.dot(delta, self.u), np.dot(delta, self.v)])

    def project_point(self, point: np.ndarray) -> np.ndarray:
        return point - np.dot(point - self.origin, self.normal) * self.normal


@dataclass
class CircleFit:
    center: np.ndarray
    normal: np.ndarray
    radius: float
    rmse: float
    valid_angles: int
    angular_coverage_deg: float
    plane_rmse: float = 0.0
    radial_rmse: float = 0.0
    circle_plane_rmse: float = 0.0
    fit_method: str = "plane_2d"
    hole_shape: str = "圆孔"
    slot_length: float | None = None       # 腰型孔总长；圆孔为 None
    slot_straight_length: float | None = None # 中间矩形沿长轴的直线段长度
    slot_direction: np.ndarray | None = None  # 腰型孔长轴，正负方向等价
    axis_rmse: float = 0.0
    radius_variation: float = 0.0
    warnings: list[str] = field(default_factory=list)
    boundary_points: np.ndarray | None = field(default=None, repr=False)
    sections: list[SectionCircle] = field(default_factory=list, repr=False)
    search_radius: float | None = None
    search_depth: float | None = None
    coarse_xy: np.ndarray | None = field(default=None, repr=False)
    coarse_debug: dict[str, Any] | None = field(default=None, repr=False)


@dataclass
class SlotCandidate:
    """仅供新腰型孔流程使用的板面预校正与粗拟合结果。"""
    plane: LocalPlane
    center_xy: np.ndarray
    plane_rmse: float = 0.0
    surface_corrected: bool = False
    surface_warning: str | None = None
    slot_fit: CircleFit | None = None
    slot_error: str | None = None

@dataclass
class SectionCircle:
    name: str
    fit: CircleFit
    offset: float = 0.0


class MeshRayCaster:
    """统一批量射线接口：材料判定取首命中，板面分析保留全部交点。"""

    def __init__(self, mesh: trimesh.Trimesh, config: AlgorithmConfig):
        self.mesh = mesh
        self.config = config
        self.ray = mesh.ray

    def _intersects_location(
        self, origins: np.ndarray, directions: np.ndarray, multiple_hits: bool,
        operation: str,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """批量求交失败时递归分块，隔离异常射线并保留可定位的错误上下文。"""
        origins = np.asarray(origins, dtype=float).reshape(-1, 3)
        directions = np.asarray(directions, dtype=float).reshape(-1, 3)
        if len(origins) != len(directions):
            raise HoleIdentificationError(
                f"STL 射线输入无效：{operation}，起点数与方向数不一致"
            )
        if not np.all(np.isfinite(origins)) or not np.all(np.isfinite(directions)):
            raise HoleIdentificationError(
                f"STL 射线输入无效：{operation}，起点或方向包含 NaN/Inf"
            )
        if len(origins) == 0:
            return (
                np.empty((0, 3), dtype=float),
                np.empty(0, dtype=np.int64),
                np.empty(0, dtype=np.int64),
            )

        def calculate(
            batch_origins: np.ndarray, batch_directions: np.ndarray,
        ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
            try:
                return self.ray.intersects_location(
                    ray_origins=batch_origins,
                    ray_directions=batch_directions,
                    multiple_hits=multiple_hits,
                )
            except Exception as exc:
                if len(batch_origins) == 1:
                    origin_text = np.array2string(
                        batch_origins[0], precision=6, separator=","
                    )
                    direction_text = np.array2string(
                        batch_directions[0], precision=6, separator=","
                    )
                    raise HoleIdentificationError(
                        f"STL 批量射线求交失败：{operation}；"
                        f"分块及单射线重试后仍失败；起点={origin_text}，方向={direction_text}；"
                        f"底层异常={type(exc).__name__}: {exc}"
                    ) from exc
                middle = len(batch_origins) // 2
                first = calculate(batch_origins[:middle], batch_directions[:middle])
                second = calculate(batch_origins[middle:], batch_directions[middle:])
                # 子批次的 ray_id 从 0 重新编号，合并前必须恢复为原批次索引。
                second = (second[0], second[1] + middle, second[2])
                return tuple(
                    np.concatenate([first[index], second[index]], axis=0)
                    for index in range(3)
                )

        return calculate(origins, directions)

    def _valid_intersections(
        self, points: np.ndarray, normal: np.ndarray, depth: float,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, int]:
        """统一完成批量求交、距离计算和有效范围过滤，供不同分组策略复用。"""
        points = np.asarray(points, dtype=float).reshape(-1, 3)
        if len(points) == 0:
            return (
                np.empty((0, 3)), np.empty(0, dtype=np.int64),
                np.empty(0, dtype=np.int64), np.empty(0), 0,
            )
        origins = points - normal * depth
        directions = np.repeat(normal[None, :], len(points), axis=0)
        locations, ray_ids, triangle_ids = self._intersects_location(
            origins, directions, multiple_hits=True, operation="板面全部交点"
        )
        if len(locations) == 0:
            return locations, ray_ids, triangle_ids, np.empty(0), len(points)
        distances = (locations - origins[ray_ids]) @ normal
        valid = (distances >= -1.0e-7) & (distances <= 2.0 * depth + 1.0e-7)
        return (
            locations[valid], ray_ids[valid], triangle_ids[valid],
            distances[valid], len(points),
        )

    def intersections_many(
        self, points: np.ndarray, normal: np.ndarray, depth: float | None = None,
    ) -> list[list[tuple[float, np.ndarray, int]]]:
        depth = self.config.search_depth if depth is None else float(depth)
        locations, ray_ids, triangle_ids, distances, point_count = self._valid_intersections(
            points, normal, depth
        )
        results: list[list[tuple[float, np.ndarray, int]]] = [[] for _ in range(point_count)]
        if len(locations) == 0:
            return results
        # 一次全局排序代替逐射线 Python 列表排序。
        order = np.lexsort((distances, ray_ids))
        for location, ray_id, triangle_id, distance in zip(
            locations[order], ray_ids[order], triangle_ids[order], distances[order]
        ):
            results[int(ray_id)].append((float(distance), location, int(triangle_id)))
        return results

    def intersections(
        self, point: np.ndarray, normal: np.ndarray, depth: float | None = None
    ) -> list[tuple[float, np.ndarray, int]]:
        return self.intersections_many(point[None, :], normal, depth)[0]

    def is_material(self, point: np.ndarray, normal: np.ndarray, depth: float | None = None) -> bool:
        return bool(self.material_mask(point[None, :], normal, depth)[0])

    def material_hit_locations(
        self, points: np.ndarray, normal: np.ndarray, depth: float | None = None,
        keep_locations: bool = True,
    ) -> tuple[np.ndarray, np.ndarray]:
        """材料判定；仅粗网格保留首个有效交点，供板面预校正复用。"""
        depth = self.config.search_depth if depth is None else float(depth)
        points = np.asarray(points, dtype=float).reshape(-1, 3)
        if len(points) == 0:
            return np.zeros(0, dtype=bool), np.empty((0, 3), dtype=float)
        origins = points - normal * depth
        directions = np.repeat(normal[None, :], len(points), axis=0)
        locations, ray_ids, _ = self._intersects_location(
            origins, directions, multiple_hits=False, operation="材料首命中"
        )
        mask = np.zeros(len(points), dtype=bool)
        hit_points = (
            np.full((len(points), 3), np.nan, dtype=float)
            if keep_locations else np.empty((0, 3), dtype=float)
        )
        if len(locations) == 0:
            return mask, hit_points
        distances = (locations - origins[ray_ids]) @ normal
        valid = (distances >= -1.0e-7) & (distances <= 2.0 * depth + 1.0e-7)
        valid_ray_ids = ray_ids[valid]
        mask[valid_ray_ids] = True
        if keep_locations:
            hit_points[valid_ray_ids] = locations[valid]
        return mask, hit_points

    def material_mask(
        self, points: np.ndarray, normal: np.ndarray, depth: float | None = None
    ) -> np.ndarray:
        """只需首个命中即可判断材料，避免为每条射线整理全部板面交点。"""
        return self.material_hit_locations(points, normal, depth, keep_locations=False)[0]

    def first_hits(
        self, points: np.ndarray, normal: np.ndarray, depth: float | None = None,
    ) -> list[tuple[np.ndarray, int] | None]:
        """直接选取各射线距查询平面最近的表面点，不先逐射线整理全部交点。"""
        ray_depth = self.config.search_depth if depth is None else float(depth)
        locations, ray_ids, triangle_ids, distances, point_count = self._valid_intersections(
            points, normal, ray_depth
        )
        results: list[tuple[np.ndarray, int] | None] = [None] * point_count
        if len(locations) == 0:
            return results
        scores = np.abs(distances - ray_depth)
        order = np.lexsort((scores, ray_ids))
        sorted_ids = ray_ids[order]
        first_mask = np.concatenate([
            np.array([True]), sorted_ids[1:] != sorted_ids[:-1]
        ])
        selected = order[first_mask]
        for index in selected:
            results[int(ray_ids[index])] = (
                locations[index], int(triangle_ids[index])
            )
        return results

    def first_hit(
        self, point: np.ndarray, normal: np.ndarray, depth: float | None = None
    ) -> tuple[np.ndarray, int] | None:
        return self.first_hits(point[None, :], normal, depth)[0]

    def radial_first_hits(
        self, origins: np.ndarray, directions: np.ndarray, max_distance: float,
    ) -> list[tuple[np.ndarray, int] | None]:
        """批量返回每条径向射线的第一个正向交点。"""
        origins = np.asarray(origins, dtype=float).reshape(-1, 3)
        directions = np.asarray(directions, dtype=float).reshape(-1, 3)
        if len(origins) == 0:
            return []
        locations, ray_ids, triangle_ids = self._intersects_location(
            origins, directions, multiple_hits=False, operation="截面孔壁首命中"
        )
        results: list[tuple[np.ndarray, int] | None] = [None] * len(origins)
        for location, ray_id, triangle_id in zip(locations, ray_ids, triangle_ids):
            distance = float(np.dot(location - origins[ray_id], directions[ray_id]))
            if 1.0e-5 < distance <= max_distance:
                results[int(ray_id)] = (location, int(triangle_id))
        return results

    def radial_first_hit(
        self, origin: np.ndarray, direction: np.ndarray, max_distance: float
    ) -> tuple[np.ndarray, int] | None:
        return self.radial_first_hits(origin[None, :], direction[None, :], max_distance)[0]


class HoleIdentifier:
    def __init__(self, mesh: trimesh.Trimesh, config: AlgorithmConfig | None = None):
        self.config = config or AlgorithmConfig()
        self.config.validate()
        self.full_mesh = mesh
        self.mesh = mesh
        self.full_ray_caster = MeshRayCaster(mesh, self.config)
        self.ray_caster = self.full_ray_caster
        self.local_mesh_stats: dict[str, Any] = {}
        self._timing_totals: dict[str, float] = {}
        self._timing_counts: dict[str, int] = {}
        self.last_timing: dict[str, dict[str, float | int]] = {}

    def _activate_local_mesh(self, plane: LocalPlane) -> None:
        """按当前 MCP 的搜索与切尖包络建立局部网格，避免所有射线搜索整版 STL。"""
        self.mesh = self.full_mesh
        self.ray_caster = self.full_ray_caster
        triangles = self.full_mesh.triangles
        original_count = len(triangles)
        self.local_mesh_stats = {
            "原始三角面数": original_count,
            "局部三角面数": original_count,
            "采用局部网格": False,
        }
        if original_count < 3:
            return
        cfg = self.config
        xy_limit = (
            max(cfg.search_radius, cfg.max_search_radius)
            + 0.5 * cfg.max_slot_length + cfg.local_mesh_margin
        )
        tip_height = (
            0.5 * cfg.max_hole_diameter
            / math.tan(math.radians(cfg.tip_taper_angle_deg))
            + cfg.tip_layer_clearance
        )
        normal_limit = max(
            cfg.search_depth, cfg.max_search_depth, tip_height
        ) + cfg.local_mesh_margin
        basis = np.row_stack([plane.u, plane.v, plane.normal])
        local_vertices = np.einsum(
            "tvi,ki->tvk", triangles - plane.origin[None, None, :], basis
        )
        minima = local_vertices.min(axis=1)
        maxima = local_vertices.max(axis=1)
        keep = (
            (minima[:, 0] <= xy_limit) & (maxima[:, 0] >= -xy_limit)
            & (minima[:, 1] <= xy_limit) & (maxima[:, 1] >= -xy_limit)
            & (minima[:, 2] <= normal_limit) & (maxima[:, 2] >= -normal_limit)
        )
        local_count = int(np.count_nonzero(keep))
        self.local_mesh_stats.update({
            "XY半宽_mm": round(xy_limit, 3),
            "法向半宽_mm": round(normal_limit, 3),
        })
        # 子网格没有明显缩小范围时，完整网格反而省去一次网格和索引构建。
        if local_count < 3 or local_count >= int(math.ceil(cfg.local_mesh_full_ratio * original_count)):
            return
        # 显式构造 Trimesh，避免不同 Trimesh 版本的 submesh() 返回列表。
        local_mesh = trimesh.Trimesh(
            vertices=self.full_mesh.vertices.copy(),
            faces=self.full_mesh.faces[keep].copy(),
            process=False,
        )
        if local_mesh.is_empty:
            return
        self.mesh = local_mesh
        self.ray_caster = MeshRayCaster(local_mesh, cfg)
        self.local_mesh_stats.update({
            "局部三角面数": local_count,
            "采用局部网格": True,
        })

    def reset_timing(self) -> None:
        self._timing_totals = {}
        self._timing_counts = {}
        self.last_timing = {}

    def _add_timing(self, name: str, elapsed: float) -> None:
        self._timing_totals[name] = self._timing_totals.get(name, 0.0) + elapsed
        self._timing_counts[name] = self._timing_counts.get(name, 0) + 1

    @contextmanager
    def _timed(self, name: str):
        start = time.perf_counter()
        try:
            yield
        finally:
            self._add_timing(name, time.perf_counter() - start)

    def timing_snapshot(self) -> dict[str, dict[str, float | int]]:
        """同时给出累计耗时和调用次数；候选总耗时与其子步骤是包含关系，不能横向相加。"""
        return {
            name: {
                "耗时_ms": round(elapsed * 1000.0, 3),
                "调用次数": self._timing_counts[name],
            }
            for name, elapsed in self._timing_totals.items()
        }

    def _search_radii(self) -> list[float]:
        """仅在识别失败时逐级扩大平面范围。"""
        cfg = self.config
        maximum = max(cfg.search_radius, cfg.max_search_radius)
        radii = [cfg.search_radius]
        while radii[-1] < maximum - EPS:
            next_radius = min(maximum, radii[-1] * cfg.search_expand_factor)
            if next_radius <= radii[-1] + EPS:
                break
            radii.append(next_radius)
        return radii

    def _search_depths(self) -> list[float]:
        """仅在识别失败时逐级扩大法向单侧深度。"""
        cfg = self.config
        maximum = max(cfg.search_depth, cfg.max_search_depth)
        depths = [cfg.search_depth]
        while depths[-1] < maximum - EPS:
            next_depth = min(maximum, depths[-1] * cfg.depth_expand_factor)
            if next_depth <= depths[-1] + EPS:
                break
            depths.append(next_depth)
        return depths

    def _grid_coordinates(self, search_radius: float) -> np.ndarray:
        """固定 21×21 首轮网格；扩大半径时仍保持首轮约 2 mm 网格步长。"""
        cfg = self.config
        base_step = 2.0 * cfg.search_radius / (cfg.grid_size - 1)
        half_steps = max((cfg.grid_size - 1) // 2, int(math.ceil(search_radius / base_step)))
        return np.arange(-half_steps, half_steps + 1, dtype=float) * base_step

    def identify(
        self, seed: np.ndarray, normal: np.ndarray, circle_only: bool = False,
    ) -> CircleFit:
        """识别孔位；circle_only 仅供螺母附近放宽，跳过全部非圆孔回退。"""
        self.reset_timing()
        identify_start = time.perf_counter()
        try:
            seed = _vector(seed, "MCP 原点")
            normal = _unit(normal, "MCP 法向")
            initial_plane = LocalPlane(seed, normal)
            with self._timed("局部三角面子网格构建"):
                self._activate_local_mesh(initial_plane)
            candidate_cache: dict[
                tuple[float, float], tuple[list[np.ndarray], dict[str, Any]]
            ] = {}
            # 同一深度扩大半径时，内部网格点和射线结果完全不变，只查询新增外圈。
            grid_material_cache: dict[
                float, dict[tuple[int, int], tuple[bool, np.ndarray | None]]
            ] = {}
            tried_keys: list[tuple[np.ndarray, float]] = []
            tried_slot_keys: list[tuple[np.ndarray, float]] = []
            tried_centers: list[np.ndarray] = []
            tried_slot_centers: list[np.ndarray] = []
            errors: list[str] = []
            slot_errors: list[str] = []
            dedup_tolerance = 2.0 * self.config.search_radius / (self.config.grid_size - 1)
            last_candidate_empty = False

            def candidates_for(
                radius: float, depth: float
            ) -> tuple[list[np.ndarray], dict[str, Any]]:
                key = (radius, depth)
                if key not in candidate_cache:
                    details: dict[str, Any] = {}
                    candidates = self._find_target_void_candidates(
                        initial_plane, radius, depth, grid_details=details,
                        material_cache=grid_material_cache.setdefault(depth, {}),
                    )
                    candidate_cache[key] = (candidates, details)
                return candidate_cache[key]

            def already_tried(
                center: np.ndarray, depth: float,
                keys: list[tuple[np.ndarray, float]],
            ) -> bool:
                return any(
                    abs(depth - old_depth) <= EPS
                    and np.linalg.norm(center - old_center) <= dedup_tolerance
                    for old_center, old_depth in keys
                )

            def complete_fit(
                fit: CircleFit, center: np.ndarray, radius: float, depth: float,
                details: dict[str, Any],
            ) -> CircleFit:
                fit = self._normalize_final_upper_mouth(fit, normal)
                fit.search_radius = radius
                fit.search_depth = depth
                fit.coarse_xy = center.copy()
                fit.coarse_debug = details
                if radius > self.config.search_radius + EPS:
                    fit.warnings.append(f"识别失败后，平面搜索半径已扩展至 {radius:.1f} mm")
                if depth > self.config.search_depth + EPS:
                    fit.warnings.append(f"识别失败后，法向单侧搜索深度已扩展至 {depth:.1f} mm")
                return fit

            def should_expand_depth() -> bool:
                if last_candidate_empty or (not tried_centers and not tried_slot_centers):
                    return True
                hints = (
                    "粗定位中心不在目标孔内", "有效孔边方向不足",
                    "孔周有效钣金表面点不足", "孔周表面", "未找到封闭孔洞",
                )
                return any(
                    hint in message
                    for hint in hints
                    for message in errors + slot_errors
                )

            def should_expand_radius(current_radius: float) -> bool:
                if last_candidate_empty or (not tried_centers and not tried_slot_centers):
                    return True
                hints = (
                    "粗定位中心不在目标孔内", "有效孔边方向不足", "未找到封闭孔洞",
                )
                if any(
                    hint in message
                    for hint in hints
                    for message in errors + slot_errors
                ):
                    return True
                # 最佳候选贴近当前边界时才倾向于扩大 XY；阈值属于启发式参数。
                return bool(
                    tried_centers
                    and np.linalg.norm(tried_centers[-1]) >= self.config.radius_expand_boundary_ratio * current_radius
                )

            # 快速通道：圆孔原始路线先直接检查 MCP 中心，成功则跳过全部粗网格。
            direct_depth = self.config.search_depth
            direct_center = np.zeros(2, dtype=float)
            tried_keys.append((direct_center.copy(), direct_depth))
            tried_centers.append(direct_center.copy())
            try:
                with self._timed("MCP中心圆孔快速通道"):
                    fit = self._identify_from_coarse(
                        initial_plane, direct_center, normal, direct_depth
                    )
                fit = self._normalize_final_upper_mouth(fit, normal)
                fit.search_radius = self.config.search_radius
                fit.search_depth = direct_depth
                fit.coarse_xy = direct_center.copy()
                fit.coarse_debug = None
                fit.warnings.append("MCP 中心圆孔快速通道成功，已跳过粗网格和其他候选")
                return fit
            except HoleIdentificationError as exc:
                errors.append(f"MCP 中心快速通道：{exc}")

            # 第一阶段只尝试 30 mm 内的圆孔；没有合适圆孔时才进入第二阶段，
            # 按候选距离由近到远尝试圆孔／腰型孔。跨阶段去重表会避免重复圆孔拟合。
            base_radii = self._search_radii()
            circle_radius_limit = min(
                30.0, max(self.config.search_radius, self.config.max_search_radius)
            )
            circle_priority_radii = [
                radius for radius in base_radii if radius < circle_radius_limit - EPS
            ]
            if (
                not circle_priority_radii
                or circle_priority_radii[-1] < circle_radius_limit - EPS
            ):
                circle_priority_radii.append(circle_radius_limit)
            search_phases = [
                (True, radius) for radius in circle_priority_radii
            ] + [
                (False, radius) for radius in base_radii
            ]
            previous_phase = None
            previous_radius = None
            for circle_priority_phase, search_radius in search_phases:
                if (
                    previous_phase == circle_priority_phase
                    and not should_expand_radius(previous_radius)
                ):
                    continue
                previous_phase = circle_priority_phase
                previous_radius = search_radius
                for depth_index, search_depth in enumerate(self._search_depths()):
                    if depth_index > 0 and not should_expand_depth():
                        break
                    candidates, details = candidates_for(search_radius, search_depth)
                    last_candidate_empty = not candidates
                    attempts = 0
                    for coarse_center in candidates:
                        if attempts >= self.config.max_hole_candidates:
                            break
                        circle_tried = already_tried(coarse_center, search_depth, tried_keys)
                        slot_tried = already_tried(coarse_center, search_depth, tried_slot_keys)
                        if circle_tried and (circle_priority_phase or circle_only or slot_tried):
                            continue
                        attempts += 1

                        if (
                            not circle_tried
                            and len(tried_centers) < self.config.max_circle_attempts
                        ):
                            tried_keys.append((coarse_center.copy(), search_depth))
                            tried_centers.append(coarse_center.copy())
                            candidate_index = len(tried_centers)
                            try:
                                with self._timed("圆孔候选流程_原始MCP平面"):
                                    fit = self._identify_from_coarse(
                                        initial_plane, coarse_center, normal, search_depth
                                    )
                                if circle_priority_phase:
                                    fit.warnings.append(
                                        "已优先采用 30 mm 范围内通过完整拟合的合适圆孔"
                                    )
                                if len(tried_centers) > 1:
                                    fit.warnings.append(
                                        f"前 {len(tried_centers) - 1} 个圆孔候选未通过完整拟合，"
                                        f"已采用第 {len(tried_centers)} 个候选"
                                    )
                                return complete_fit(
                                    fit, coarse_center, search_radius, search_depth, details
                                )
                            except HoleIdentificationError as exc:
                                errors.append(f"候选 {candidate_index}：原始圆孔流程：{exc}")

                        if circle_priority_phase or circle_only:
                            # 圆孔优先阶段及螺母放宽均不支付腰型孔拟合开销。
                            continue

                        # 第二阶段才按距离选择孔位；当前候选圆孔不可用后尝试新腰型孔流程。
                        if (
                            not slot_tried
                            and len(tried_slot_centers) < self.config.max_slot_attempts
                        ):
                            tried_slot_keys.append((coarse_center.copy(), search_depth))
                            tried_slot_centers.append(coarse_center.copy())
                            slot_index = len(tried_slot_centers)
                            try:
                                with self._timed("腰型孔候选流程_板面预校正"):
                                    prepared = self._prepare_slot_candidate(
                                        initial_plane, coarse_center, normal, search_depth, details
                                    )
                                    if prepared.slot_fit is None:
                                        raise HoleIdentificationError(
                                            prepared.slot_error or "腰型孔粗轮廓未通过 1 mm 拟合门槛"
                                        )
                                    fit = self._identify_slot_from_coarse(
                                        initial_plane, coarse_center, normal, search_depth,
                                        prepared=prepared,
                                    )
                                fit.warnings.append(
                                    "30 mm 范围内无合适圆孔，已按候选距离优先采用当前腰型孔；"
                                    "该候选的原始圆孔流程未通过"
                                )
                                if len(tried_slot_centers) > 1:
                                    fit.warnings.append(
                                        f"前 {len(tried_slot_centers) - 1} 个腰型孔候选未通过，"
                                        f"已采用第 {len(tried_slot_centers)} 个候选"
                                    )
                                return complete_fit(
                                    fit, coarse_center, search_radius, search_depth, details
                                )
                            except HoleIdentificationError as exc:
                                slot_errors.append(f"候选 {slot_index}：新腰型孔流程：{exc}")

            if circle_only:
                # 螺母放宽只接受圆孔，主圆孔搜索结束后立即返回，不再进入任何后备路线。
                if errors:
                    raise HoleIdentificationError(
                        f"圆孔专用搜索未通过：{errors[-1].split('：', 1)[-1]}"
                    )
                raise HoleIdentificationError("圆孔专用搜索未找到可拟合候选")

            maximum_radius = max(self.config.search_radius, self.config.max_search_radius)
            maximum_depth = max(self.config.search_depth, self.config.max_search_depth)
            fallback_hint = (
                not tried_centers
                or any(
                    "粗定位中心不在目标孔内" in message
                    for message in errors + slot_errors
                )
            )
            if fallback_hint:
                # 有明确遮挡迹象时先分离板层，避免先无条件执行一整套反向腰型孔。
                try:
                    fit = self._identify_layered_circle(initial_plane, normal)
                    fit.search_radius = maximum_radius
                    fit.search_depth = maximum_depth
                    if not (fit.coarse_debug and fit.coarse_debug.get("layered")):
                        fit.coarse_xy = initial_plane.project(fit.center)
                        fit.coarse_debug = None
                    fit.warnings.append(
                        "识别失败后已启用多层钣金层间圆孔回退，普通搜索顺序和候选限制未改变"
                    )
                    return self._normalize_final_upper_mouth(fit, normal)
                except HoleIdentificationError as exc:
                    errors.append(f"多层钣金层间圆孔回退：{exc}")
                try:
                    # 多层仍失败后才从 MCP 另一侧改变首命中顺序。
                    fit = self._identify_reversed_slot(initial_plane, normal)
                    return self._normalize_final_upper_mouth(fit, normal)
                except HoleIdentificationError as exc:
                    slot_errors.append(f"反向法向腰型孔回退：{exc}")

            if slot_errors:
                circle_reason = (
                    errors[-1].split("：", 1)[-1]
                    if errors else "未进入圆孔完整拟合"
                )
                slot_reason = slot_errors[-1].split("：", 1)[-1]
                raise HoleIdentificationError(
                    f"圆孔和腰型孔候选均未通过完整拟合；"
                    f"已分别尝试 {len(tried_centers)} 个圆孔候选、"
                    f"{len(tried_slot_centers)} 个腰型孔候选；"
                    f"最后圆孔失败原因：{circle_reason}；"
                    f"最后腰型孔失败原因：{slot_reason}"
                )
            if errors:
                raise HoleIdentificationError(
                    f"已尝试 {len(tried_centers)} 个候选孔，但均未通过完整圆孔拟合；"
                    f"最后一个失败原因：{errors[-1].split('：', 1)[-1]}"
                )
            maximum_radius = max(self.config.search_radius, self.config.max_search_radius)
            maximum_depth = max(self.config.search_depth, self.config.max_search_depth)
            raise HoleIdentificationError(
                f"在 {maximum_radius:.1f} mm 平面半径、±{maximum_depth:.1f} mm 法向范围内未找到封闭孔洞；"
                "粗网格未产生可进入完整拟合的候选；请检查 MCP 法向、STL 孔是否贯通，"
                "或手动调整搜索范围"
            )
        finally:
            self._add_timing("识别总耗时", time.perf_counter() - identify_start)
            self.last_timing = self.timing_snapshot()

    @_timed_method("腰型孔板面预校正与粗轮廓")
    def _prepare_slot_candidate(
        self, initial_plane: LocalPlane, coarse_center: np.ndarray, normal: np.ndarray,
        depth: float, grid_details: dict[str, Any],
    ) -> SlotCandidate:
        """仅供腰型孔使用：先预校正板面，再完成 1 mm 粗轮廓拟合。"""
        surface_plane = initial_plane
        plane_rmse = 0.0
        surface_corrected = False
        surface_warning = None
        try:
            surface_plane, plane_rmse = self._fit_surface_plane_from_grid(
                initial_plane, coarse_center, normal, grid_details
            )
            surface_corrected = True
        except HoleIdentificationError as exc:
            surface_warning = f"板面预校正未采用，保留 MCP 初始平面：{exc}"

        if surface_corrected:
            coarse_world = initial_plane.world(coarse_center)
            try:
                # 沿原搜索方向求交，消除 MCP 离板面较远时产生的横向投影偏移。
                coarse_world = self._line_plane_intersection(
                    coarse_world, initial_plane.normal, surface_plane
                )
            except HoleIdentificationError:
                coarse_world = surface_plane.project_point(coarse_world)
            center_xy = surface_plane.project(coarse_world)
        else:
            center_xy = coarse_center.copy()

        # 只有腰型孔使用这份预校正平面上的粗轮廓；圆孔完全不经过此函数。
        boundary_data = self._sample_boundary_on_plane(
            surface_plane, center_xy, ray_depth=depth, precision="coarse"
        )
        prepared = SlotCandidate(
            plane=surface_plane,
            center_xy=center_xy,
            plane_rmse=plane_rmse,
            surface_corrected=surface_corrected,
            surface_warning=surface_warning,
        )
        try:
            prepared.slot_fit = self._fit_slot_on_plane(
                surface_plane, center_xy, strict=False, precision="coarse",
                ray_depth=depth, boundary_data=boundary_data,
            )
        except HoleIdentificationError as exc:
            prepared.slot_error = str(exc)
        return prepared

    def _identify_from_coarse(
        self, initial_plane: LocalPlane, coarse_center: np.ndarray, normal: np.ndarray,
        search_depth: float | None = None,
    ) -> CircleFit:
        depth = self.config.search_depth if search_depth is None else float(search_depth)
        # 圆孔保持原方案：直接在 MCP 初始平面上粗拟合，不使用腰型孔的板面预校正。
        rough_fit = self._fit_on_plane(
            initial_plane, coarse_center, strict=False, precision="coarse", ray_depth=depth
        )
        radial_limit = self._fit_radial_limit(rough_fit)
        fallback_warning = None
        try:
            surface_plane, plane_rmse = self._fit_surface_plane(
                initial_plane, rough_fit, normal, ray_depth=depth, strict_normal=False
            )
        except HoleIdentificationError as exc:
            # 孔周表面不足时，用三维孔边自身估计平面，避免直接终止识别。
            # 原圆孔路线保持旧孔边平面回退；新法向附加门控仅用于腰型孔。
            surface_plane = self._boundary_fallback_plane(
                rough_fit, normal, enforce_normal_limit=False
            )
            plane_rmse = 0.0
            fallback_warning = f"孔周表面平面不可用，已改用孔边三维平面：{exc}"

        final_seed = surface_plane.project(rough_fit.center)
        if self.config.fit_mode == "multi":
            # 多圆流程只使用种子中心和表面误差，随后会重新拟合上下孔口；
            # 不再为种子额外执行一次完整的粗轮廓射线和三维圆联合优化。
            multi_seed = CircleFit(
                center=surface_plane.world(final_seed),
                normal=surface_plane.normal.copy(),
                radius=rough_fit.radius,
                rmse=rough_fit.rmse,
                valid_angles=rough_fit.valid_angles,
                angular_coverage_deg=rough_fit.angular_coverage_deg,
                plane_rmse=plane_rmse,
            )
            self._last_multi_near_fit = None
            self._last_multi_upper_fit = None
            try:
                result = self._fit_multi_circle_axis(
                    initial_plane, rough_fit, surface_plane, multi_seed, normal
                )
                if fallback_warning:
                    result.warnings.append(fallback_warning)
                return result
            except HoleIdentificationError as exc:
                # 普通圆孔恢复原来的单圆回退；严格双孔柱验证只用于多层回退。
                # 已有上下孔口时仍按 MCP 法向选择最高侧，保留方向修正。
                final_fit = self._last_multi_upper_fit
                if final_fit is None:
                    final_fit = self._last_multi_near_fit
                if final_fit is None:
                    final_fit = self._refine_surface_circle(
                        surface_plane, final_seed, "joint", radial_limit=radial_limit
                    )
                    final_fit.plane_rmse = plane_rmse
                if fallback_warning:
                    final_fit.warnings.append(fallback_warning)
                final_fit.fit_method = "single_fallback"
                final_fit.sections = [SectionCircle("上孔口", final_fit, 0.0)]
                final_fit.warnings.append(f"多截面圆识别失败，已退回单圆：{exc}")
                return final_fit

        # 普通 joint/plane 模式恢复单侧精修，不增加贯通柱高约束。
        final_fit = self._refine_surface_circle(
            surface_plane, final_seed, "plane" if self.config.fit_mode == "plane" else "joint",
            radial_limit=radial_limit,
        )
        final_fit.plane_rmse = plane_rmse
        if fallback_warning:
            final_fit.warnings.append(fallback_warning)
        return final_fit

    def _identify_slot_from_coarse(
        self, initial_plane: LocalPlane, coarse_center: np.ndarray, normal: np.ndarray,
        search_depth: float | None = None, prepared: SlotCandidate | None = None,
    ) -> CircleFit:
        depth = self.config.search_depth if search_depth is None else float(search_depth)
        if prepared is None:
            rough_fit = self._fit_slot_on_plane(
                initial_plane, coarse_center, strict=False, precision="coarse", ray_depth=depth
            )
        else:
            if prepared.slot_fit is None:
                raise HoleIdentificationError(
                    prepared.slot_error or "腰型孔粗轮廓未通过 1 mm 拟合门槛"
                )
            rough_fit = prepared.slot_fit
        fallback_warning = prepared.surface_warning if prepared is not None else None
        coarse_surface_plane = prepared.plane if prepared is not None else initial_plane
        # 预校正平面不能作为最终腰型孔法向；粗轮廓通过后必须在目标孔周重新精修板面。
        try:
            surface_plane, plane_rmse = self._fit_surface_plane(
                coarse_surface_plane, rough_fit, normal, ray_depth=depth
            )
        except HoleIdentificationError as exc:
            surface_plane = self._boundary_fallback_plane(rough_fit, normal)
            plane_rmse = 0.0
            fallback_warning = f"腰型孔孔周表面平面不可用，已改用孔边三维平面：{exc}"

        final_center = self._line_plane_intersection(
            rough_fit.center, rough_fit.normal, surface_plane
        )
        final_seed = surface_plane.project(final_center)
        final_fit = self._fit_slot_on_plane(
            surface_plane, final_seed, strict=True,
            max_radius=self._fit_radial_limit(rough_fit),
        )
        final_fit.plane_rmse = plane_rmse
        # 普通腰型孔保持原单侧精细拟合；贯通柱强约束不扩散到普通孔。
        plane_correction = math.degrees(math.acos(float(np.clip(
            np.dot(coarse_surface_plane.normal, surface_plane.normal), -1.0, 1.0
        ))))
        if plane_correction > 1.0:
            final_fit.warnings.append(
                f"孔周精细板面相对粗预校正平面修正了 {plane_correction:.2f}°；"
                "最终法向采用孔周精细板面"
            )
        if fallback_warning:
            final_fit.warnings.append(fallback_warning)
        return final_fit

    @_timed_method("反向法向腰型孔回退")
    def _identify_reversed_slot(
        self, initial_plane: LocalPlane, input_normal: np.ndarray,
    ) -> CircleFit:
        """普通腰型孔失败后，从 MCP 另一侧改变首命中顺序重新搜索。"""
        search_normal = -input_normal.copy()
        search_plane = LocalPlane(initial_plane.origin, search_normal)
        tried: list[tuple[np.ndarray, float]] = []
        errors = []
        dedup_tolerance = 2.0 * self.config.search_radius / (self.config.grid_size - 1)
        for radius in self._search_radii():
            for depth in self._search_depths():
                details: dict[str, Any] = {}
                candidates = self._find_target_void_candidates(
                    search_plane, radius, depth, grid_details=details
                )
                attempts = 0
                for coarse_center in candidates:
                    if len(tried) >= self.config.max_slot_attempts:
                        break
                    if attempts >= self.config.max_hole_candidates:
                        break
                    if any(
                        abs(depth - old_depth) <= EPS
                        and np.linalg.norm(coarse_center - old_center) <= dedup_tolerance
                        for old_center, old_depth in tried
                    ):
                        continue
                    attempts += 1
                    tried.append((coarse_center.copy(), depth))
                    try:
                        prepared = self._prepare_slot_candidate(
                            search_plane, coarse_center, search_normal, depth, details
                        )
                        if prepared.slot_fit is None:
                            raise HoleIdentificationError(
                                prepared.slot_error or "反向腰型孔粗轮廓未通过 1 mm 门槛"
                            )
                        fit = self._identify_slot_from_coarse(
                            search_plane, coarse_center, search_normal, depth,
                            prepared=prepared,
                        )
                        # 反向仅用于改变射线首命中顺序，输出法向仍以输入 MCP 为准。
                        if float(np.dot(fit.normal, input_normal)) < 0.0:
                            fit.normal = -fit.normal
                        fit.search_radius = radius
                        fit.search_depth = depth
                        fit.coarse_xy = coarse_center.copy()
                        details["working_plane"] = search_plane
                        fit.coarse_debug = details
                        fit.warnings.append(
                            "普通腰型孔搜索失败，已从 MCP 另一侧使用反向法向完成拟合；"
                            "最终定位销法向已恢复为输入 MCP 法向"
                        )
                        return fit
                    except HoleIdentificationError as exc:
                        errors.append(str(exc))
        detail = errors[-1] if errors else "反向法向未找到可用于腰型孔拟合的候选"
        raise HoleIdentificationError(f"反向法向腰型孔回退失败：{detail}")

    @_timed_method("多层钣金板面分离")
    def _layer_surface_planes(
        self, initial_plane: LocalPlane, depth: float,
    ) -> list[LocalPlane]:
        """从局部环带的全部交点中逐层提取板面，而不是只保留第一命中层。"""
        angles = np.linspace(0.0, 2.0 * math.pi, 24, endpoint=False)
        ring_xy = np.asarray([
            radius * np.array([math.cos(angle), math.sin(angle)])
            for radius in (3.0, 7.0, 12.0, 20.0)
            for angle in angles
        ])
        all_hits = self.ray_caster.intersections_many(
            initial_plane.world(ring_xy), initial_plane.normal, depth
        )
        points = np.asarray([
            location
            for hits in all_hits
            for _, location, _ in hits
        ], dtype=float)
        if len(points) < self.config.min_surface_points:
            raise HoleIdentificationError("多层钣金回退未获得足够的分层表面点")

        remaining = points.reshape(-1, 3)
        planes: list[LocalPlane] = []
        tolerance = self.config.surface_plane_tolerance
        minimum = self.config.min_surface_points
        # 三层钣金通常有六个表面；逐次提取并移除内点，避免只选择离 MCP 最近的一层。
        for layer_index in range(6):
            if len(remaining) < minimum:
                break
            rng = np.random.default_rng(20261215 + layer_index)
            best = None
            for _ in range(64):
                indices = rng.choice(len(remaining), size=3, replace=False)
                p0, p1, p2 = remaining[indices]
                normal = np.cross(p1 - p0, p2 - p0)
                length = float(np.linalg.norm(normal))
                if length < EPS:
                    continue
                normal = normal / length
                if float(np.dot(normal, initial_plane.normal)) < 0.0:
                    normal = -normal
                correction = math.degrees(math.acos(float(np.clip(
                    np.dot(normal, initial_plane.normal), -1.0, 1.0
                ))))
                if correction > self.config.max_normal_correction_deg:
                    continue
                distances = (remaining - p0) @ normal
                inliers = np.abs(distances) <= tolerance
                count = int(np.count_nonzero(inliers))
                if count < minimum:
                    continue
                rms = float(np.sqrt(np.mean(distances[inliers] ** 2)))
                if (
                    best is None or count > best[0]
                    or (count == best[0] and rms < best[1])
                ):
                    best = (count, rms, p0.copy(), normal.copy(), inliers)
            if best is None:
                break

            _, _, origin, normal, inliers = best
            selected = remaining[inliers]
            origin = selected.mean(axis=0)
            _, _, vh = np.linalg.svd(selected - origin, full_matrices=False)
            normal = vh[-1]
            normal /= np.linalg.norm(normal)
            if float(np.dot(normal, initial_plane.normal)) < 0.0:
                normal = -normal
            correction = math.degrees(math.acos(float(np.clip(
                np.dot(normal, initial_plane.normal), -1.0, 1.0
            ))))
            if correction > self.config.max_normal_correction_deg:
                break
            distances = (remaining - origin) @ normal
            inliers = np.abs(distances) <= tolerance
            if int(np.count_nonzero(inliers)) < minimum:
                break
            selected = remaining[inliers]
            planes.append(LocalPlane(selected.mean(axis=0), normal))
            remaining = remaining[~inliers]

        planes.sort(key=lambda plane: abs(float(np.dot(
            plane.origin - initial_plane.origin, initial_plane.normal
        ))))
        return planes

    @_timed_method("多层钣金层间圆孔回退")
    def _identify_layered_circle(
        self, initial_plane: LocalPlane, input_normal: np.ndarray,
    ) -> CircleFit:
        """在每一候选板面附近独立识别圆孔，局部小深度可屏蔽上下其他钣金。"""
        depth = max(self.config.search_depth, self.config.max_search_depth)
        planes = self._layer_surface_planes(initial_plane, depth)
        if not planes:
            raise HoleIdentificationError("多层钣金回退未能分离出有效板面")

        layer_ray_depth = 0.30
        candidates = []
        for plane in planes:
            try:
                center_world = self._line_plane_intersection(
                    initial_plane.origin, initial_plane.normal, plane
                )
            except HoleIdentificationError:
                continue
            center_xy = plane.project(center_world)
            # 优先尝试在该层投影处确实为空白的平面；实心上下层排在后面。
            is_material = self.ray_caster.is_material(
                plane.world(center_xy), plane.normal, layer_ray_depth
            )
            distance = abs(float(np.dot(
                plane.origin - initial_plane.origin, initial_plane.normal
            )))
            candidates.append((bool(is_material), distance, plane, center_xy))
        candidates.sort(key=lambda item: (item[0], item[1]))
        candidates = candidates[:self.config.max_layer_candidates]

        errors = []
        for _, _, layer_plane, center_xy in candidates:
            try:
                # 层间回退只执行单孔口圆拟合，不进入可能跨层取交点的多圆上下孔口流程。
                rough_fit = self._fit_on_plane(
                    layer_plane, center_xy, strict=False, precision="coarse",
                    ray_depth=layer_ray_depth,
                )
                try:
                    surface_plane, plane_rmse = self._fit_surface_plane(
                        layer_plane, rough_fit, input_normal,
                        ray_depth=layer_ray_depth, strict_normal=False,
                    )
                except HoleIdentificationError:
                    surface_plane = self._boundary_fallback_plane(
                        rough_fit, input_normal, enforce_normal_limit=False
                    )
                    plane_rmse = 0.0
                final_seed = surface_plane.project(rough_fit.center)
                near_fit = self._refine_surface_circle(
                    surface_plane, final_seed, "joint",
                    ray_depth=layer_ray_depth,
                    radial_limit=self._fit_radial_limit(rough_fit),
                )
                near_fit.plane_rmse = plane_rmse
                # 多层候选也必须验证对应远侧孔口，不能只凭半球局部近似圆返回。
                far_plane, thickness = self._estimate_far_plane(
                    rough_fit, surface_plane, strict_layered=True
                )
                mouth_depth = max(0.08, min(0.5, 0.05 * thickness))
                far_fit = self._refine_surface_circle(
                    far_plane, far_plane.project(near_fit.center), "joint",
                    ray_depth=mouth_depth,
                    radial_limit=self._fit_radial_limit(rough_fit),
                )
                pair_axis = self._validate_circle_mouth_pair(
                    near_fit, far_fit, thickness, input_normal
                )
                final_fit = self._two_mouth_circle_result(
                    near_fit, far_fit, pair_axis, input_normal,
                    "layered_two_circle",
                )
                if errors:
                    final_fit.warnings.append(
                        f"此前 {len(errors)} 个多层候选未通过贯通孔柱验证；"
                        f"最近拒绝原因：{errors[-1]}"
                    )
                final_fit.plane_rmse = final_fit.sections[0].fit.plane_rmse
                # 为可视化保留目标层和真实粗拟合；网格后续围绕最终孔口生成，
                # 不再回到被其他钣金遮挡的 MCP 原平面寻找候选。
                final_fit.coarse_xy = np.zeros(2, dtype=float)
                final_fit.coarse_debug = {
                    "layered": True,
                    "plane": LocalPlane(final_fit.center, final_fit.normal),
                    "center_xy": np.zeros(2, dtype=float),
                    "rough_fit": rough_fit,
                    "ray_depth": layer_ray_depth,
                    "thickness": thickness,
                    "mouth_radius_variation": abs(near_fit.radius - far_fit.radius),
                    "rejected_candidates": errors.copy(),
                    "search_radius": max(
                        8.0, min(self.config.search_radius, 3.0 * final_fit.radius)
                    ),
                }
                final_fit.warnings.append(
                    "普通首命中识别失败，已在多层钣金分离后的目标层完成圆孔拟合；"
                    f"层内局部射线深度为 {layer_ray_depth:.2f} mm；"
                    f"双孔口验证柱高为 {thickness:.3f} mm，"
                    f"上下半径差为 {abs(near_fit.radius - far_fit.radius):.3f} mm"
                )
                return final_fit
            except HoleIdentificationError as exc:
                errors.append(str(exc))
        detail = errors[-1] if errors else "没有可用于圆孔拟合的层间投影中心"
        raise HoleIdentificationError(
            f"已尝试 {len(candidates)} 个分离板面，均未识别出圆孔；最后原因：{detail}"
        )

    def _fit_radial_limit(self, fit: CircleFit) -> float:
        """精细拟合只扫描粗轮廓附近的局部范围，默认上限为 20×1.25＝25 mm。"""
        extent = 0.5 * fit.slot_length if fit.hole_shape == "腰型孔" else fit.radius
        if fit.boundary_points is not None and len(fit.boundary_points):
            plane = LocalPlane(fit.center, fit.normal)
            xy = np.asarray([plane.project(point) for point in fit.boundary_points])
            extent = max(extent, float(np.max(np.linalg.norm(xy, axis=1))))
        local_limit = max(4.0, 1.5 * extent + 1.0, fit.radius + 3.0)
        return min(self.config.search_radius * 1.25, local_limit)

    @_timed_method("圆孔表面精修")
    def _refine_surface_circle(
        self, plane: LocalPlane, center_xy: np.ndarray, mode: str,
        ray_depth: float | None = None, precision: str = "fine",
        radial_limit: float | None = None,
    ) -> CircleFit:
        if mode == "plane":
            return self._fit_on_plane(
                plane, center_xy, strict=True, ray_depth=ray_depth, precision=precision,
                max_radius=radial_limit,
            )
        preliminary = self._fit_on_plane(
            plane, center_xy, strict=False, ray_depth=ray_depth, precision=precision,
            max_radius=radial_limit,
        )
        try:
            return self._joint_circle_refine(preliminary)
        except HoleIdentificationError as exc:
            if preliminary.rmse > self.config.max_fit_rmse:
                raise
            preliminary.warnings.append(f"三维联合优化未采用，保留平面拟合：{exc}")
            return preliminary

    @_timed_method("中间截面圆拟合")
    def _fit_middle_section(
        self, plane: LocalPlane, max_distance: float | None = None
    ) -> CircleFit:
        """在孔轴垂直截面内直接批量打径向射线，拟合真实孔壁截面圆。"""
        cfg = self.config
        max_distance = cfg.search_radius * 1.25 if max_distance is None else max_distance
        angle_count = cfg.middle_section_angles
        angles = np.linspace(0.0, 2.0 * math.pi, angle_count, endpoint=False)
        directions = np.asarray([
            math.cos(angle) * plane.u + math.sin(angle) * plane.v for angle in angles
        ])
        origins = np.repeat(plane.origin[None, :], len(angles), axis=0)
        hits = self.ray_caster.radial_first_hits(origins, directions, max_distance)
        points = []
        valid_angles = []
        for angle, hit in zip(angles, hits):
            if hit is None:
                continue
            xy = plane.project(hit[0])
            if np.linalg.norm(xy) < 0.25 * cfg.min_hole_diameter:
                continue
            points.append(hit[0])
            valid_angles.append(float(angle))
        minimum = max(12, int(math.ceil(angle_count * cfg.min_valid_angle_ratio)))
        if len(points) < minimum:
            raise HoleIdentificationError(
                f"中间截面孔壁点不足：{len(points)}/{angle_count}"
            )
        points_array = np.asarray(points)
        xy_points = np.asarray([plane.project(point) for point in points_array])
        center, radius, residuals = self._robust_circle_fit(xy_points)
        diameter = 2.0 * radius
        if not (cfg.min_hole_diameter <= diameter <= cfg.max_hole_diameter):
            raise HoleIdentificationError(f"中间截面孔径 {diameter:.3f} mm 超出允许范围")
        coverage = self._angular_coverage(valid_angles)
        if coverage < 360.0 - cfg.max_angular_gap_deg:
            raise HoleIdentificationError("中间截面圆的角度覆盖不足")
        rmse = float(np.sqrt(np.mean(residuals ** 2)))
        if rmse > cfg.max_fit_rmse:
            raise HoleIdentificationError(f"中间截面圆拟合误差过大：RMS={rmse:.3f} mm")
        return CircleFit(
            center=plane.world(center),
            normal=plane.normal.copy(),
            radius=float(radius),
            rmse=rmse,
            valid_angles=len(points),
            angular_coverage_deg=coverage,
            radial_rmse=rmse,
            fit_method="section_radial_3d",
            boundary_points=points_array,
        )

    @_timed_method("远侧孔面估计")
    def _estimate_far_plane(
        self, rough_fit: CircleFit, near_plane: LocalPlane,
        ray_depth: float | None = None, strict_layered: bool = False,
    ) -> tuple[LocalPlane, float]:
        center_xy = near_plane.project(rough_fit.center)
        far_points = []
        thicknesses = []
        signed_thicknesses = []
        if ray_depth is not None:
            depth = float(ray_depth)
        elif strict_layered:
            depth = max(self.config.search_depth, self.config.max_search_depth)
        else:
            # 普通圆孔恢复旧远侧孔面搜索深度。
            depth = self.config.search_depth
        ring_xy = [
            center_xy + rough_fit.radius * radial_factor * np.array([math.cos(angle), math.sin(angle)])
            for radial_factor in (1.15, 1.40, 1.70)
            for angle in np.linspace(0.0, 2.0 * math.pi, 24, endpoint=False)
        ]
        all_hits = self.ray_caster.intersections_many(
            near_plane.world(np.asarray(ring_xy)), near_plane.normal, depth
        )
        near_tolerance = max(0.30, 2.0 * self.config.surface_plane_tolerance)
        for hits in all_hits:
            if not strict_layered:
                # 普通圆孔完全沿用旧逻辑：首个表面与下一表面估计远侧孔面。
                if len(hits) < 2:
                    continue
                near_location, far_location = hits[0][1], hits[1][1]
                signed_thickness = float(np.dot(
                    far_location - near_location, near_plane.normal
                ))
                thickness = signed_thickness
                if 0.05 < thickness < 2.0 * self.config.search_depth:
                    thicknesses.append(thickness)
                    signed_thicknesses.append(signed_thickness)
                    far_points.append(far_location)
                continue

            # 多层回退不能简单取 hits[0]/hits[1]。先找到当前目标孔口附近
            # 的交点，再找其两侧最近的对应孔面，上下其他层不会冒充目标层底面。
            signed_hits = [(distance - depth, location) for distance, location, _ in hits]
            near_candidates = [item for item in signed_hits if abs(item[0]) <= near_tolerance]
            if not near_candidates:
                continue
            near_offset, _ = min(near_candidates, key=lambda item: abs(item[0]))
            far_candidates = [
                item for item in signed_hits if abs(item[0] - near_offset) > 0.05
            ]
            if not far_candidates:
                continue
            far_offset, far_location = min(
                far_candidates, key=lambda item: abs(item[0] - near_offset)
            )
            signed_thickness = float(far_offset - near_offset)
            thickness = abs(signed_thickness)
            if 0.05 < thickness < 2.0 * depth:
                thicknesses.append(thickness)
                signed_thicknesses.append(signed_thickness)
                far_points.append(far_location)
        if not thicknesses:
            raise HoleIdentificationError("无法从目标层孔周射线确定对应远侧孔口")
        signed_thickness = float(np.median(signed_thicknesses))
        thickness = float(np.median(thicknesses))
        minimum_depth = self.config.min_hole_depth if strict_layered else 0.20
        if thickness < minimum_depth:
            if strict_layered:
                raise HoleIdentificationError(
                    f"多层候选贯通孔柱高度仅 {thickness:.3f} mm，小于 "
                    f"{minimum_depth:.3f} mm"
                )
            raise HoleIdentificationError(
                f"钣金有效厚度仅 {thickness:.3f} mm，不适合三圆截面拟合"
            )
        fallback_origin = near_plane.origin + near_plane.normal * signed_thickness
        far_normal = (
            -near_plane.normal if signed_thickness > 0.0 else near_plane.normal
        )
        if len(far_points) < self.config.min_surface_points:
            return LocalPlane(fallback_origin, far_normal), thickness
        try:
            far_plane, _ = self._robust_point_plane(
                np.asarray(far_points), far_normal, self.config.min_surface_points
            )
            signed_offset = float(np.dot(
                far_plane.origin - near_plane.origin, near_plane.normal
            ))
            if signed_offset * signed_thickness <= 0.0:
                raise HoleIdentificationError("远侧孔口平面方向异常")
            return far_plane, thickness
        except HoleIdentificationError:
            return LocalPlane(fallback_origin, -near_plane.normal), thickness

    @staticmethod
    def _robust_point_plane(
        points: np.ndarray, desired_normal: np.ndarray, minimum_points: int
    ) -> tuple[LocalPlane, float]:
        if len(points) < minimum_points:
            raise HoleIdentificationError("平面拟合点数量不足")
        working = points.copy()
        origin = points.mean(axis=0)
        normal = desired_normal.copy()
        for _ in range(3):
            origin = working.mean(axis=0)
            _, _, vh = np.linalg.svd(working - origin, full_matrices=False)
            normal = vh[-1]
            normal /= np.linalg.norm(normal)
            distances = (points - origin) @ normal
            median = float(np.median(distances))
            mad = float(np.median(np.abs(distances - median)))
            keep = np.abs(distances - median) <= max(0.5, 4.0 * 1.4826 * mad)
            if np.count_nonzero(keep) < minimum_points or np.all(keep):
                break
            working = points[keep]
        if float(np.dot(normal, desired_normal)) < 0.0:
            normal = -normal
        rmse = float(np.sqrt(np.mean(((points - origin) @ normal) ** 2)))
        return LocalPlane(origin, normal), rmse

    @staticmethod
    def _line_plane_intersection(point: np.ndarray, axis: np.ndarray, plane: LocalPlane) -> np.ndarray:
        denominator = float(np.dot(axis, plane.normal))
        if abs(denominator) < 1.0e-8:
            raise HoleIdentificationError("孔轴与孔口平面平行，无法计算表面交点")
        distance = float(np.dot(plane.origin - point, plane.normal)) / denominator
        return point + distance * axis

    @_timed_method("最终上孔口统一校正")
    def _normalize_final_upper_mouth(
        self, fit: CircleFit, input_normal: np.ndarray,
    ) -> CircleFit:
        """把最终原点固定到目标板层沿 MCP 法向的最高侧孔口。

        双孔口结果直接复用已经拟合的两个截面。单孔口结果以当前拟合面为锚点，
        对孔周每条射线保留全部交点，只配对锚点所在板层的两侧表面，避免把其他
        钣金层的最高面误作目标孔口。孔径、孔形和孔轴拟合结果不参与重新筛选。
        """
        if fit.hole_shape not in {"圆孔", "腰型孔"}:
            return fit
        axis = fit.normal.copy()
        axis /= np.linalg.norm(axis)
        if float(np.dot(axis, input_normal)) < 0.0:
            axis = -axis
        fit.normal = axis

        def move_origin(candidate: np.ndarray, plane_rmse: float | None = None) -> None:
            old_center = fit.center.copy()
            delta = candidate - old_center
            correction = float(np.dot(delta, input_normal))
            if np.linalg.norm(delta) <= max(0.05, self.config.surface_plane_tolerance):
                return
            fit.center = candidate
            if fit.boundary_points is not None and len(fit.boundary_points):
                fit.boundary_points = fit.boundary_points + delta
            if plane_rmse is not None:
                fit.plane_rmse = plane_rmse
            for section in fit.sections:
                section.offset = float(np.dot(section.fit.center - fit.center, axis))
            direction_text = "沿 MCP 法向上移" if correction > 0.0 else "沿 MCP 法向下移"
            fit.warnings.append(
                f"最终原点已{direction_text} {abs(correction):.3f} mm，"
                "固定到目标板层上孔口；孔径、轮廓和孔轴保持不变"
            )

        # 多圆和多层双孔口流程已经完成真实上下截面拟合，只需统一选侧，
        # 不再增加射线，也不把中间截面误当作孔口。
        section_fits = [
            section.fit for section in fit.sections
            if section.fit is not fit
        ]
        if len(section_fits) >= 2:
            upper_fit = max(
                section_fits,
                key=lambda item: float(np.dot(item.center, input_normal)),
            )
            upper_plane = LocalPlane(upper_fit.center, upper_fit.normal)
            move_origin(self._line_plane_intersection(fit.center, axis, upper_plane))
            return fit

        try:
            depth = max(self.config.search_depth, self.config.max_search_depth)
            query_plane = LocalPlane(fit.center, axis)
            ring_xy = np.asarray([
                xy
                for radial_factor in (1.15, 1.45)
                for xy in self._surface_ring_points(query_plane, fit, radial_factor)
            ])
            all_hits = self.ray_caster.intersections_many(
                query_plane.world(ring_xy), axis, depth
            )
            # 锚点必须靠近当前拟合孔面；在该锚点两侧再寻找同一板层的另一面。
            anchor_tolerance = max(0.35, 3.0 * self.config.surface_plane_tolerance)
            upper_points = []
            thicknesses = []
            for hits in all_hits:
                if len(hits) < 2:
                    continue
                signed_hits = [
                    (float(np.dot(location - fit.center, axis)), location)
                    for _, location, _ in hits
                ]
                near_index, (near_offset, near_location) = min(
                    enumerate(signed_hits), key=lambda item: abs(item[1][0])
                )
                if abs(near_offset) > anchor_tolerance:
                    continue
                other_candidates = [
                    item for index, item in enumerate(signed_hits)
                    if index != near_index and abs(item[0] - near_offset) > 0.05
                ]
                if not other_candidates:
                    continue
                other_offset, other_location = min(
                    other_candidates, key=lambda item: abs(item[0] - near_offset)
                )
                thickness = abs(other_offset - near_offset)
                if thickness > 2.0 * depth:
                    continue
                upper_location = max(
                    (near_location, other_location),
                    key=lambda point: float(np.dot(point, input_normal)),
                )
                upper_points.append(upper_location)
                thicknesses.append(thickness)

            minimum = self.config.min_surface_points
            if len(upper_points) < minimum:
                raise HoleIdentificationError(
                    f"目标板层上下表面配对点不足：{len(upper_points)}/{minimum}"
                )
            upper_plane, upper_rmse = self._robust_point_plane(
                np.asarray(upper_points), input_normal, minimum
            )
            candidate = self._line_plane_intersection(fit.center, axis, upper_plane)
            thickness = float(np.median(thicknesses))
            axial_correction = float(np.dot(candidate - fit.center, axis))
            # 当前面若在另一层附近，通常不会通过锚点配对；这里再限制异常跨层跳动。
            if abs(axial_correction) > thickness + 2.0 * anchor_tolerance:
                raise HoleIdentificationError(
                    f"候选上孔口轴向修正 {axial_correction:.3f} mm 超出当前板层厚度范围"
                )
            move_origin(candidate, upper_rmse)
        except HoleIdentificationError as exc:
            fit.warnings.append(
                f"最终上孔口统一校正未采用，保留原拟合孔口：{exc}"
            )
        return fit

    @staticmethod
    def _fit_center_axis(fits: list[CircleFit], input_normal: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
        if len(fits) < 2:
            raise HoleIdentificationError("有效截面圆不足，无法拟合空间孔轴")
        centers = np.asarray([fit.center for fit in fits])
        origin = centers.mean(axis=0)
        if len(fits) == 2:
            axis = centers[1] - centers[0]
        else:
            _, _, vh = np.linalg.svd(centers - origin, full_matrices=False)
            axis = vh[0]
        if np.linalg.norm(axis) < EPS:
            raise HoleIdentificationError("截面圆心过于重合，无法确定孔轴")
        axis = axis / np.linalg.norm(axis)
        if float(np.dot(axis, input_normal)) < 0.0:
            axis = -axis
        delta = centers - origin
        perpendicular = delta - (delta @ axis)[:, None] * axis
        axis_rmse = float(np.sqrt(np.mean(np.sum(perpendicular ** 2, axis=1))))
        return origin, axis, axis_rmse

    def _validate_circle_mouth_pair(
        self, first: CircleFit, second: CircleFit, thickness: float,
        input_normal: np.ndarray,
    ) -> np.ndarray:
        """两个孔口必须等径、具有最小柱高，且中心连线方向与 MCP 法向相容。"""
        if thickness < self.config.min_hole_depth:
            raise HoleIdentificationError("圆孔贯通高度不足 0.5 mm")
        radius_variation = abs(first.radius - second.radius)
        if radius_variation > self.config.max_radius_variation:
            raise HoleIdentificationError(
                f"上下孔口半径差 {radius_variation:.3f} mm 超过 "
                f"{self.config.max_radius_variation:.3f} mm，不是合格圆柱孔"
            )
        center_distance = float(np.linalg.norm(second.center - first.center))
        if center_distance < self.config.min_hole_depth:
            raise HoleIdentificationError("上下孔口中心间距不足 0.5 mm")
        _, axis, _ = self._fit_center_axis([first, second], input_normal)
        correction = math.degrees(math.acos(float(np.clip(
            np.dot(axis, input_normal), -1.0, 1.0
        ))))
        if correction > self.config.max_normal_correction_deg:
            raise HoleIdentificationError(
                f"圆柱孔轴相对 MCP 法向偏差过大：{correction:.2f}°"
            )
        normal_angle = math.degrees(math.acos(float(np.clip(
            abs(float(np.dot(first.normal, second.normal))), -1.0, 1.0
        ))))
        if normal_angle > self.config.max_normal_correction_deg:
            raise HoleIdentificationError(
                f"上下孔口平面方向不一致：{normal_angle:.2f}°"
            )
        return axis

    def _two_mouth_circle_result(
        self, first: CircleFit, second: CircleFit, axis: np.ndarray,
        input_normal: np.ndarray, fit_method: str,
    ) -> CircleFit:
        """由已验证双孔口生成结果，并始终按 MCP 法向选择最高侧孔口。"""
        upper_fit, lower_fit = sorted(
            (first, second),
            key=lambda fit: float(np.dot(fit.center, input_normal)),
            reverse=True,
        )
        upper_plane = LocalPlane(upper_fit.center, upper_fit.normal)
        axis_origin = 0.5 * (first.center + second.center)
        origin = self._line_plane_intersection(axis_origin, axis, upper_plane)
        warnings = list(first.warnings) + list(second.warnings)
        if upper_fit is not first:
            warnings.append("双孔口顺序已按 MCP 法向修正，最高侧作为上孔口")
        warnings = list(dict.fromkeys(warnings))
        return CircleFit(
            center=origin,
            normal=axis.copy(),
            radius=float(0.5 * (first.radius + second.radius)),
            rmse=float(np.sqrt(np.mean([first.rmse ** 2, second.rmse ** 2]))),
            valid_angles=min(first.valid_angles, second.valid_angles),
            angular_coverage_deg=min(
                first.angular_coverage_deg, second.angular_coverage_deg
            ),
            plane_rmse=upper_fit.plane_rmse,
            radial_rmse=float(np.sqrt(np.mean([
                first.radial_rmse ** 2, second.radial_rmse ** 2
            ]))),
            circle_plane_rmse=float(np.sqrt(np.mean([
                first.circle_plane_rmse ** 2, second.circle_plane_rmse ** 2
            ]))),
            fit_method=fit_method,
            axis_rmse=0.0,
            radius_variation=abs(first.radius - second.radius),
            warnings=warnings,
            boundary_points=upper_fit.boundary_points,
            sections=[
                SectionCircle("上孔口", upper_fit, 0.0),
                SectionCircle(
                    "下孔口", lower_fit,
                    float(np.dot(lower_fit.center - origin, axis)),
                ),
            ],
        )

    @_timed_method("腰型孔贯通柱验证")
    def _validate_slot_prism(
        self, rough_fit: CircleFit, near_plane: LocalPlane, near_fit: CircleFit,
        input_normal: np.ndarray,
    ) -> CircleFit:
        """腰型孔必须具有至少 0.5 mm 柱高，且上下 stadium 轮廓尺寸和方向一致。"""
        far_plane, thickness = self._estimate_far_plane(rough_fit, near_plane)
        mouth_depth = max(0.08, min(0.5, 0.05 * thickness))
        far_fit = self._fit_slot_on_plane(
            far_plane, far_plane.project(near_fit.center), strict=True,
            ray_depth=mouth_depth, max_radius=self._fit_radial_limit(rough_fit),
        )
        radius_variation = abs(near_fit.radius - far_fit.radius)
        if radius_variation > self.config.max_radius_variation:
            raise HoleIdentificationError(
                f"腰型孔上下短边半径差 {radius_variation:.3f} mm 超限，不是合格椭圆柱孔"
            )
        length_variation = abs(near_fit.slot_length - far_fit.slot_length)
        if length_variation > 2.0 * self.config.max_radius_variation:
            raise HoleIdentificationError(
                f"腰型孔上下总长差 {length_variation:.3f} mm 超限"
            )
        direction_angle = math.degrees(math.acos(float(np.clip(
            abs(float(np.dot(near_fit.slot_direction, far_fit.slot_direction))),
            -1.0, 1.0,
        ))))
        if direction_angle > self.config.max_slot_direction_difference_deg:
            raise HoleIdentificationError(
                f"腰型孔上下长轴方向差 {direction_angle:.2f}° 超限"
            )
        if float(np.linalg.norm(far_fit.center - near_fit.center)) < self.config.min_hole_depth:
            raise HoleIdentificationError("腰型孔上下孔口中心间距不足 0.5 mm")
        _, axis, _ = self._fit_center_axis([near_fit, far_fit], input_normal)
        correction = math.degrees(math.acos(float(np.clip(
            np.dot(axis, input_normal), -1.0, 1.0
        ))))
        if correction > self.config.max_normal_correction_deg:
            raise HoleIdentificationError(
                f"腰型孔柱轴相对 MCP 法向偏差过大：{correction:.2f}°"
            )

        upper_fit, lower_fit = sorted(
            (near_fit, far_fit),
            key=lambda fit: float(np.dot(fit.center, input_normal)),
            reverse=True,
        )
        axis_origin = 0.5 * (near_fit.center + far_fit.center)
        upper_plane = LocalPlane(upper_fit.center, upper_fit.normal)
        origin = self._line_plane_intersection(axis_origin, axis, upper_plane)
        warnings = list(near_fit.warnings) + list(far_fit.warnings)
        if upper_fit is not near_fit:
            warnings.append("腰型孔上下孔口顺序已按 MCP 法向修正")
        return CircleFit(
            center=origin,
            normal=axis.copy(),
            radius=float(0.5 * (near_fit.radius + far_fit.radius)),
            rmse=float(np.sqrt(np.mean([near_fit.rmse ** 2, far_fit.rmse ** 2]))),
            valid_angles=min(near_fit.valid_angles, far_fit.valid_angles),
            angular_coverage_deg=min(
                near_fit.angular_coverage_deg, far_fit.angular_coverage_deg
            ),
            plane_rmse=upper_fit.plane_rmse,
            radial_rmse=float(np.sqrt(np.mean([
                near_fit.radial_rmse ** 2, far_fit.radial_rmse ** 2
            ]))),
            fit_method="slot_prism_3d",
            hole_shape="腰型孔",
            slot_length=float(0.5 * (near_fit.slot_length + far_fit.slot_length)),
            slot_straight_length=float(0.5 * (
                near_fit.slot_straight_length + far_fit.slot_straight_length
            )),
            slot_direction=upper_fit.slot_direction.copy(),
            axis_rmse=0.0,
            radius_variation=radius_variation,
            warnings=list(dict.fromkeys(warnings)),
            boundary_points=upper_fit.boundary_points,
            sections=[
                SectionCircle("上孔口", upper_fit, 0.0),
                SectionCircle(
                    "下孔口", lower_fit,
                    float(np.dot(lower_fit.center - origin, axis)),
                ),
            ],
        )

    @_timed_method("多圆孔轴流程")
    def _fit_multi_circle_axis(
        self,
        initial_plane: LocalPlane,
        rough_fit: CircleFit,
        near_plane: LocalPlane,
        near_fit: CircleFit,
        input_normal: np.ndarray,
    ) -> CircleFit:
        far_plane, thickness = self._estimate_far_plane(rough_fit, near_plane)
        radial_limit = self._fit_radial_limit(rough_fit)
        mouth_depth = max(0.08, min(0.5, 0.05 * thickness))
        near_plane_rmse = near_fit.plane_rmse
        near_fit = self._refine_surface_circle(
            near_plane, near_plane.project(near_fit.center), "joint", ray_depth=mouth_depth,
            radial_limit=radial_limit,
        )
        near_fit.plane_rmse = near_plane_rmse
        self._last_multi_near_fit = near_fit
        far_seed = far_plane.project(near_fit.center)
        far_fit = self._refine_surface_circle(
            far_plane, far_seed, "joint", ray_depth=mouth_depth,
            radial_limit=radial_limit,
        )
        # 普通多圆保持原接受规则；严格双孔柱验证只在多层回退中执行。
        # MCP 法向指向为上：沿该方向投影更大的孔口才是上孔口。
        self._last_multi_upper_fit = max(
            (near_fit, far_fit),
            key=lambda fit: float(np.dot(fit.center, input_normal)),
        )

        def middle_circle(near: CircleFit, far: CircleFit, axis: np.ndarray) -> CircleFit:
            midpoint = 0.5 * (near.center + far.center)
            plane = LocalPlane(midpoint, axis)
            return self._fit_middle_section(plane, radial_limit)

        axis_origin, axis, _ = self._fit_center_axis([near_fit, far_fit], input_normal)
        middle_fit = middle_circle(near_fit, far_fit, axis)
        fits = [near_fit, middle_fit, far_fit]
        axis_origin, axis, first_axis_rmse = self._fit_center_axis(fits, input_normal)
        first_radii = np.asarray([fit.radius for fit in fits])
        first_radius_variation = float(np.max(first_radii) - np.min(first_radii))
        iteration_warning = None

        # 第一轮已经稳定时直接接受；锥孔、半径异常或圆心不共线时仍执行第二轮修正。
        needs_second_iteration = not (
            first_axis_rmse <= max(0.01, 0.1 * self.config.max_axis_rmse)
            and first_radius_variation <= self.config.max_radius_variation
        )
        if needs_second_iteration:
            try:
                near_point = self._line_plane_intersection(axis_origin, axis, near_plane)
                far_point = self._line_plane_intersection(axis_origin, axis, far_plane)
                near_second = self._refine_surface_circle(
                    near_plane, near_plane.project(near_point), "joint", ray_depth=mouth_depth,
                    radial_limit=radial_limit,
                )
                far_second = self._refine_surface_circle(
                    far_plane, far_plane.project(far_point), "joint", ray_depth=mouth_depth,
                    radial_limit=radial_limit,
                )
                middle_second = middle_circle(near_second, far_second, axis)
                fits = [near_second, middle_second, far_second]
                self._last_multi_upper_fit = max(
                    (near_second, far_second),
                    key=lambda fit: float(np.dot(fit.center, input_normal)),
                )
                axis_origin, axis, _ = self._fit_center_axis(fits, input_normal)
            except HoleIdentificationError as exc:
                iteration_warning = f"第二轮多截面修正未采用，保留第一轮三圆：{exc}"

        axis_origin, axis, axis_rmse = self._fit_center_axis(fits, input_normal)
        if axis_rmse > self.config.max_axis_rmse:
            raise HoleIdentificationError(
                f"多截面圆心不共线：孔轴 RMS={axis_rmse:.3f} mm"
            )
        radii = np.asarray([fit.radius for fit in fits])
        radius_variation = float(np.max(radii) - np.min(radii))
        radius = float(np.median(radii))
        # 不按 near/far 拟合顺序命名，而是以 MCP 法向为“上”重新排列三个截面。
        ordered_fits = sorted(
            fits,
            key=lambda fit: float(np.dot(fit.center, input_normal)),
            reverse=True,
        )
        upper_fit, middle_fit, lower_fit = ordered_fits
        upper_plane = LocalPlane(upper_fit.center, upper_fit.normal)
        origin = self._line_plane_intersection(axis_origin, axis, upper_plane)
        warnings = []
        if upper_fit is not fits[0]:
            warnings.append("原 near/far 孔口顺序与 MCP 法向相反，已修正上下孔口及输出原点")
        for fit in fits:
            warnings.extend(fit.warnings)
        if iteration_warning:
            warnings.append(iteration_warning)
        if radius_variation > self.config.max_radius_variation:
            warnings.append(
                f"各截面半径差为 {radius_variation:.3f} mm，可能存在锥孔、倒角或异常截面；"
                "普通多圆流程按原规则保留结果"
            )
        warnings = list(dict.fromkeys(warnings))
        names = ["上孔口", "孔壁中间截面", "下孔口"]
        sections = [
            SectionCircle(name, fit, float(np.dot(fit.center - origin, axis)))
            for name, fit in zip(names, ordered_fits)
        ]
        return CircleFit(
            center=origin,
            normal=axis,
            radius=radius,
            rmse=float(np.sqrt(np.mean([fit.rmse ** 2 for fit in fits]))),
            valid_angles=min(fit.valid_angles for fit in fits),
            angular_coverage_deg=min(fit.angular_coverage_deg for fit in fits),
            plane_rmse=upper_fit.plane_rmse,
            radial_rmse=float(np.sqrt(np.mean([fit.radial_rmse ** 2 for fit in fits]))),
            circle_plane_rmse=float(np.sqrt(np.mean([fit.circle_plane_rmse ** 2 for fit in fits]))),
            fit_method="multi_circle_3d",
            axis_rmse=axis_rmse,
            radius_variation=radius_variation,
            warnings=warnings,
            boundary_points=upper_fit.boundary_points,
            sections=sections,
        )

    def _find_target_void(self, plane: LocalPlane) -> np.ndarray:
        """兼容原有调用：只在首轮范围内返回最近的候选孔。"""
        candidates = self._find_target_void_candidates(plane, self.config.search_radius)
        if not candidates:
            raise HoleIdentificationError(
                "首轮搜索范围内未找到封闭孔洞；完整识别流程会自动扩大搜索半径"
            )
        return candidates[0]

    def _find_target_void_candidates(
        self, plane: LocalPlane, search_radius: float, search_depth: float | None = None,
        grid_details: dict[str, Any] | None = None,
        material_cache: dict[tuple[int, int], tuple[bool, np.ndarray | None]] | None = None,
    ) -> list[np.ndarray]:
        """在固定范围内用真实射线粗筛封闭空白区域；可复用同深度的内部网格结果。"""
        with self._timed("粗筛_网格射线与候选提取"):
            cfg = self.config
            coordinates = self._grid_coordinates(search_radius)
            grid_size = len(coordinates)
            xx, yy = np.meshgrid(coordinates, coordinates, indexing="xy")
            xy = np.column_stack([xx.ravel(), yy.ravel()])
            depth = cfg.search_depth if search_depth is None else float(search_depth)
            if material_cache is None:
                material_flat, hit_points = self.ray_caster.material_hit_locations(
                    plane.world(xy), plane.normal, depth
                )
            else:
                base_step = 2.0 * cfg.search_radius / (cfg.grid_size - 1)
                integer_xy = np.rint(xy / base_step).astype(np.int64)
                keys = [(int(ix), int(iy)) for ix, iy in integer_xy]
                missing = [index for index, key in enumerate(keys) if key not in material_cache]
                if missing:
                    new_material, new_hits = self.ray_caster.material_hit_locations(
                        plane.world(xy[missing]), plane.normal, depth
                    )
                    for index, is_material, hit_point in zip(missing, new_material, new_hits):
                        material_cache[keys[index]] = (
                            bool(is_material),
                            hit_point.copy() if is_material else None,
                        )
                cached = [material_cache[key] for key in keys]
                material_flat = np.fromiter(
                    (item[0] for item in cached), dtype=bool, count=len(keys)
                )
                hit_points = np.asarray([
                    item[1] if item[1] is not None else np.full(3, np.nan)
                    for item in cached
                ], dtype=float)
            material = material_flat.reshape((grid_size, grid_size))
            if grid_details is not None:
                grid_details.clear()
                grid_details.update({
                    "points": plane.world(xy),
                    "material": material.ravel().copy(),
                    "xy": xy,
                    "surface_points": hit_points.copy(),
                    "grid_size": grid_size,
                    "search_radius": search_radius,
                    "search_depth": depth,
                })
            empty = ~material
            labels, count = ndimage.label(empty, structure=np.ones((3, 3), dtype=int))
            if count == 0:
                return []
            seed_index = int(np.argmin(np.abs(coordinates)))
            seed_label = labels[seed_index, seed_index]
            candidates = []
            grid_area = (coordinates[1] - coordinates[0]) ** 2

            for label_id in range(1, count + 1):
                rows, cols = np.where(labels == label_id)
                # 1～2 个网格点的小区域也保留给几何拟合验证，避免小圆孔在粗筛阶段被误删。
                touches_border = bool(
                    np.any(rows == 0) or np.any(rows == grid_size - 1)
                    or np.any(cols == 0) or np.any(cols == grid_size - 1)
                )
                if touches_border:
                    # 外部背景仍排除；但 MCP 本身所在的空白区域允许从种子点直接尝试，
                    # 由后续有效方向、角度覆盖、圆 RMS 和孔径门控确认是否为封闭孔。
                    if label_id == seed_label:
                        candidates.append((0, 0.0, np.zeros(2, dtype=float), 1.0))
                    continue
                region_points = np.column_stack([coordinates[cols], coordinates[rows]])
                center_xy = region_points.mean(axis=0)
                equivalent_diameter = 2.0 * math.sqrt(len(rows) * grid_area / math.pi)
                if not (0.4 * cfg.min_hole_diameter <= equivalent_diameter <= 1.5 * cfg.max_hole_diameter):
                    continue
                if len(region_points) >= 2:
                    _, eigenvalues, _ = np.linalg.svd(region_points - center_xy, full_matrices=False)
                    aspect_ratio = math.sqrt(float(
                        max(eigenvalues[0], EPS) / max(eigenvalues[1], EPS)
                    ))
                else:
                    aspect_ratio = 1.0
                distance = float(np.linalg.norm(center_xy))
                priority = 0 if label_id == seed_label else 1
                candidates.append((priority, distance, center_xy, aspect_ratio))

            if not candidates:
                # 所有连通域都被粗筛规则过滤时，仍给距 MCP 最近的实际空白网格点
                # 一次完整几何验证机会，避免“可识别孔”在拟合前被直接判死。
                empty_flat = empty.ravel()
                empty_xy = xy[empty_flat]
                if len(empty_xy):
                    nearest = int(np.argmin(np.linalg.norm(empty_xy, axis=1)))
                    fallback_center = empty_xy[nearest].copy()
                    candidates.append((0, float(np.linalg.norm(fallback_center)), fallback_center, 1.0))
                    if grid_details is not None:
                        grid_details["candidate_fallback"] = "最近空白网格点完整拟合回退"

            # 距离为主，粗网格长宽比只做轻度惩罚，避免明显狭长空白抢占真实孔位。
            candidates.sort(key=lambda item: (
                item[1] + self.config.candidate_aspect_penalty * min(2.0, max(0.0, item[3] - 1.0)), item[0]
            ))
            return [item[2] for item in candidates]

    def _find_empty_start(
        self, plane: LocalPlane, center_xy: np.ndarray, ray_depth: float | None = None
    ) -> np.ndarray:
        if not self.ray_caster.is_material(plane.world(center_xy), plane.normal, ray_depth):
            return center_xy
        # 粗网格中心落在孔边时，一次性批量检查螺旋候选点，避免逐点调用射线。
        candidates = []
        for radius in np.linspace(0.25, 3.0, 12):
            for angle in np.linspace(0.0, 2.0 * math.pi, 24, endpoint=False):
                candidates.append(center_xy + radius * np.array([math.cos(angle), math.sin(angle)]))
        candidates_array = np.asarray(candidates)
        material = self.ray_caster.material_mask(
            plane.world(candidates_array), plane.normal, ray_depth
        )
        empty = np.flatnonzero(~material)
        if len(empty):
            return candidates_array[int(empty[0])]
        raise HoleIdentificationError("粗定位中心不在目标孔内，无法开始孔边搜索")

    @_timed_method("孔边射线采样与二分")
    def _sample_boundary_on_plane(
        self, plane: LocalPlane, center_xy: np.ndarray,
        section_points: bool = False, ray_depth: float | None = None,
        precision: str = "fine", max_radius: float | None = None,
    ) -> tuple[np.ndarray, np.ndarray, list[float]]:
        """低精度粗筛或高精度细化；径向扫描与二分均按批次计算射线。"""
        cfg = self.config
        center_xy = self._find_empty_start(plane, center_xy, ray_depth)
        coarse = precision == "coarse"
        angle_count = cfg.coarse_boundary_angles if coarse else cfg.boundary_angles
        radial_step = cfg.coarse_radial_step if coarse else cfg.radial_step
        tolerance = cfg.coarse_boundary_tolerance if coarse else cfg.boundary_tolerance
        angles = np.linspace(0.0, 2.0 * math.pi, angle_count, endpoint=False)
        directions = np.column_stack([np.cos(angles), np.sin(angles)])
        max_radius = cfg.search_radius * 1.25 if max_radius is None else float(max_radius)
        radii = np.arange(radial_step, max_radius + radial_step, radial_step)

        # 分块向外扫描，并在每个方向首次命中后立即停止该方向的更远采样。
        # 与一次性计算完整“方向 × 半径”矩阵相比，首个材料边界和后续二分结果不变。
        first_indices = np.full(angle_count, -1, dtype=int)
        block_size = cfg.radial_block_size
        for block_start in range(0, len(radii), block_size):
            active_directions = np.flatnonzero(first_indices < 0)
            if len(active_directions) == 0:
                break
            block_radii = radii[block_start:block_start + block_size]
            sample_xy = (
                center_xy[None, None, :]
                + block_radii[:, None, None] * directions[active_directions][None, :, :]
            ).reshape(-1, 2)
            block_material = self.ray_caster.material_mask(
                plane.world(sample_xy), plane.normal, ray_depth
            ).reshape(len(block_radii), len(active_directions))
            has_hit = np.any(block_material, axis=0)
            if np.any(has_hit):
                hit_directions = active_directions[has_hit]
                first_indices[hit_directions] = (
                    block_start + np.argmax(block_material[:, has_hit], axis=0)
                )

        valid_indices = np.flatnonzero(first_indices >= 0)
        minimum = max(12, int(math.ceil(angle_count * cfg.min_valid_angle_ratio)))
        if len(valid_indices) < minimum:
            raise HoleIdentificationError(
                f"有效孔边方向不足：{len(valid_indices)}/{angle_count}，目标可能不是完整封闭孔"
            )

        valid_first_indices = first_indices[valid_indices]
        high = radii[valid_first_indices].astype(float)
        low = np.where(
            valid_first_indices > 0,
            radii[np.maximum(valid_first_indices - 1, 0)],
            0.0,
        ).astype(float)
        valid_directions = directions[valid_indices]

        # 各方向同步二分；每一轮只批量计算当前尚未达到精度的方向。
        while True:
            active = np.flatnonzero(high - low > tolerance)
            if len(active) == 0:
                break
            middle = 0.5 * (low[active] + high[active])
            xy = center_xy + middle[:, None] * valid_directions[active]
            is_material = self.ray_caster.material_mask(
                plane.world(xy), plane.normal, ray_depth
            )
            material_indices = active[is_material]
            empty_indices = active[~is_material]
            high[material_indices] = middle[is_material]
            low[empty_indices] = middle[~is_material]

        boundary_radius = 0.5 * (low + high)
        boundary_points = center_xy + boundary_radius[:, None] * valid_directions
        fallback_world = plane.world(boundary_points)
        if section_points:
            boundary_points_world = fallback_world
        else:
            high_points = center_xy + high[:, None] * valid_directions
            edge_hits = self.ray_caster.first_hits(
                plane.world(high_points), plane.normal, ray_depth
            )
            boundary_points_world = np.asarray([
                hit[0] if hit is not None else fallback_world[index]
                for index, hit in enumerate(edge_hits)
            ])

        return (
            boundary_points,
            boundary_points_world,
            [float(angle) for angle in angles[valid_indices]],
        )

    @_timed_method("圆孔轮廓拟合")
    def _fit_on_plane(
        self, plane: LocalPlane, center_xy: np.ndarray, strict: bool,
        section_points: bool = False, ray_depth: float | None = None,
        precision: str = "fine", max_radius: float | None = None,
        boundary_data: tuple[np.ndarray, np.ndarray, list[float]] | None = None,
    ) -> CircleFit:
        cfg = self.config
        if boundary_data is None:
            boundary_data = self._sample_boundary_on_plane(
                plane, center_xy, section_points, ray_depth, precision, max_radius
            )
        points, boundary_points_world, valid_angles = boundary_data
        center, radius, residuals = self._robust_circle_fit(points)
        diameter = 2.0 * radius
        if not (cfg.min_hole_diameter <= diameter <= cfg.max_hole_diameter):
            raise HoleIdentificationError(f"拟合孔径 {diameter:.3f} mm 超出允许范围")

        coverage = self._angular_coverage(valid_angles)
        if coverage < 360.0 - cfg.max_angular_gap_deg:
            raise HoleIdentificationError(f"圆孔有效角度覆盖不足，最大缺口约为 {360.0 - coverage:.1f}°")

        rmse = float(np.sqrt(np.mean(residuals ** 2)))
        tolerance = cfg.max_fit_rmse if strict else cfg.max_coarse_fit_rmse
        if rmse > tolerance:
            raise HoleIdentificationError(f"圆拟合误差过大：RMS={rmse:.3f} mm")

        return CircleFit(
            center=plane.world(center),
            normal=plane.normal.copy(),
            radius=float(radius),
            rmse=rmse,
            valid_angles=len(points),
            angular_coverage_deg=coverage,
            radial_rmse=rmse,
            fit_method="plane_2d",
            boundary_points=boundary_points_world,
        )

    @_timed_method("腰型孔轮廓拟合")
    def _fit_slot_on_plane(
        self, plane: LocalPlane, center_xy: np.ndarray, strict: bool,
        precision: str = "fine", ray_depth: float | None = None,
        max_radius: float | None = None,
        boundary_data: tuple[np.ndarray, np.ndarray, list[float]] | None = None,
    ) -> CircleFit:
        """拟合两端半圆、中间两条平行直线构成的腰型孔（stadium 轮廓）。"""
        cfg = self.config
        if boundary_data is None:
            boundary_data = self._sample_boundary_on_plane(
                plane, center_xy, precision=precision, ray_depth=ray_depth, max_radius=max_radius
            )
        points, boundary_points_world, valid_angles = boundary_data
        center, radius, half_straight, theta, residuals = self._robust_slot_fit(points)
        width = 2.0 * radius
        length = 2.0 * (radius + half_straight)
        if not (cfg.min_hole_diameter <= width <= cfg.max_hole_diameter):
            raise HoleIdentificationError(f"腰型孔短边宽度 {width:.3f} mm 超出允许范围")
        if length > cfg.max_slot_length:
            raise HoleIdentificationError(f"腰型孔总长 {length:.3f} mm 超出允许范围")
        if length < width * cfg.min_slot_aspect_ratio:
            raise HoleIdentificationError("轮廓长宽比不足，不能作为腰型孔接受")

        coverage = self._angular_coverage(valid_angles)
        if coverage < 360.0 - cfg.max_angular_gap_deg:
            raise HoleIdentificationError(f"腰型孔有效角度覆盖不足，最大缺口约为 {360.0 - coverage:.1f}°")
        rmse = float(np.sqrt(np.mean(residuals ** 2)))
        tolerance = cfg.max_slot_fit_rmse if strict else cfg.max_coarse_fit_rmse
        if rmse > tolerance:
            raise HoleIdentificationError(f"腰型孔拟合误差过大：RMS={rmse:.3f} mm")

        direction = math.cos(theta) * plane.u + math.sin(theta) * plane.v
        return CircleFit(
            center=plane.world(center),
            normal=plane.normal.copy(),
            radius=float(radius),
            rmse=rmse,
            valid_angles=len(points),
            angular_coverage_deg=coverage,
            radial_rmse=rmse,
            fit_method="slot_2d",
            hole_shape="腰型孔",
            slot_length=float(length),
            slot_straight_length=float(2.0 * half_straight),
            slot_direction=direction / np.linalg.norm(direction),
            boundary_points=boundary_points_world,
        )

    @staticmethod
    def _robust_circle_fit(points: np.ndarray) -> tuple[np.ndarray, float, np.ndarray]:
        # 代数圆拟合提供初值，再用几何距离和鲁棒损失优化。
        x, y = points[:, 0], points[:, 1]
        matrix = np.column_stack([2.0 * x, 2.0 * y, np.ones(len(points))])
        target = x ** 2 + y ** 2
        try:
            solution = np.linalg.lstsq(matrix, target, rcond=None)[0]
            initial_center = solution[:2]
            initial_radius = math.sqrt(max(float(solution[2] + initial_center @ initial_center), EPS))
        except np.linalg.LinAlgError:
            initial_center = points.mean(axis=0)
            initial_radius = float(np.mean(np.linalg.norm(points - initial_center, axis=1)))

        def residual(parameters: np.ndarray) -> np.ndarray:
            return np.linalg.norm(points - parameters[:2], axis=1) - parameters[2]

        result = least_squares(
            residual,
            np.array([initial_center[0], initial_center[1], initial_radius]),
            loss="soft_l1",
            f_scale=0.1,
            bounds=([-np.inf, -np.inf, EPS], [np.inf, np.inf, np.inf]),
        )
        center, radius = result.x[:2], float(result.x[2])
        raw = np.abs(residual(result.x))
        median = float(np.median(raw))
        mad = float(np.median(np.abs(raw - median)))
        threshold = max(0.08, 4.0 * 1.4826 * mad, 3.0 * median)
        inliers = raw <= threshold
        if np.count_nonzero(inliers) >= max(12, int(0.7 * len(points))):
            selected = points[inliers]

            def selected_residual(parameters: np.ndarray) -> np.ndarray:
                return np.linalg.norm(selected - parameters[:2], axis=1) - parameters[2]

            refined = least_squares(
                selected_residual, result.x, loss="soft_l1", f_scale=0.05,
                bounds=([-np.inf, -np.inf, EPS], [np.inf, np.inf, np.inf]),
            )
            center, radius = refined.x[:2], float(refined.x[2])
            return center, radius, selected_residual(refined.x)
        return center, radius, raw

    @staticmethod
    def _robust_slot_fit(
        points: np.ndarray,
    ) -> tuple[np.ndarray, float, float, float, np.ndarray]:
        """以点到 stadium 边界的符号距离拟合 C、长轴角、半径和半直线段长。"""
        initial_center = points.mean(axis=0)
        _, _, vh = np.linalg.svd(points - initial_center, full_matrices=False)
        axis = vh[0]
        perpendicular = vh[1]
        longitudinal = (points - initial_center) @ axis
        transverse = (points - initial_center) @ perpendicular
        # 长腰型孔端部采样占比很低，不能用 95% 分位数，否则初值会削短两端。
        # 先在 PCA 包围框中取对称中心，再用完整几何范围初始化长轴和短轴尺寸。
        longitudinal_mid = 0.5 * (float(np.min(longitudinal)) + float(np.max(longitudinal)))
        transverse_mid = 0.5 * (float(np.min(transverse)) + float(np.max(transverse)))
        initial_center = initial_center + longitudinal_mid * axis + transverse_mid * perpendicular
        longitudinal = longitudinal - longitudinal_mid
        transverse = transverse - transverse_mid
        initial_radius = max(
            0.5 * (float(np.max(transverse)) - float(np.min(transverse))), 0.1
        )
        half_extent = max(
            0.5 * (float(np.max(longitudinal)) - float(np.min(longitudinal))),
            initial_radius,
        )
        initial_half_straight = max(half_extent - initial_radius, 0.05)
        initial_theta = math.atan2(axis[1], axis[0])

        def residual(parameters: np.ndarray, selected: np.ndarray) -> np.ndarray:
            center = parameters[:2]
            theta = parameters[2]
            radius = parameters[3]
            half_straight = parameters[4]
            direction = np.array([math.cos(theta), math.sin(theta)])
            perpendicular_direction = np.array([-math.sin(theta), math.cos(theta)])
            delta = selected - center
            x = delta @ direction
            y = delta @ perpendicular_direction
            nearest_x = np.clip(x, -half_straight, half_straight)
            return np.hypot(x - nearest_x, y) - radius

        x0 = np.array([
            initial_center[0], initial_center[1], initial_theta,
            initial_radius, initial_half_straight,
        ])
        lower = np.array([-np.inf, -np.inf, -np.inf, EPS, 0.0])
        upper = np.full(5, np.inf)
        result = least_squares(
            lambda parameters: residual(parameters, points), x0,
            loss="soft_l1", f_scale=0.1, bounds=(lower, upper), max_nfev=400,
        )
        raw = np.abs(residual(result.x, points))
        median = float(np.median(raw))
        mad = float(np.median(np.abs(raw - median)))
        threshold = max(0.08, 4.0 * 1.4826 * mad, 3.0 * median)
        inliers = raw <= threshold
        if np.count_nonzero(inliers) >= max(12, int(0.7 * len(points))):
            selected = points[inliers]
            refined = least_squares(
                lambda parameters: residual(parameters, selected), result.x,
                loss="soft_l1", f_scale=0.05, bounds=(lower, upper), max_nfev=400,
            )
            parameters = refined.x
            selected_residuals = residual(parameters, selected)
            return (
                parameters[:2], float(parameters[3]), float(parameters[4]),
                float(parameters[2]), selected_residuals,
            )
        parameters = result.x
        return (
            parameters[:2], float(parameters[3]), float(parameters[4]),
            float(parameters[2]), raw,
        )


    @staticmethod
    def _angular_coverage(angles: list[float]) -> float:
        if len(angles) < 2:
            return 0.0
        degrees = np.sort(np.degrees(angles))
        gaps = np.diff(np.concatenate([degrees, [degrees[0] + 360.0]]))
        return float(360.0 - np.max(gaps))

    def _boundary_fallback_plane(
        self, fit: CircleFit, input_normal: np.ndarray,
        enforce_normal_limit: bool = True,
    ) -> LocalPlane:
        points = fit.boundary_points
        if points is None or len(points) < 12:
            raise HoleIdentificationError("真实三维孔边点不足，无法执行孔边平面回退")
        working = points.copy()
        normal = fit.normal.copy()
        origin = points.mean(axis=0)
        for _ in range(3):
            origin = working.mean(axis=0)
            _, _, vh = np.linalg.svd(working - origin, full_matrices=False)
            normal = vh[-1]
            normal /= np.linalg.norm(normal)
            distances = (points - origin) @ normal
            median = float(np.median(distances))
            mad = float(np.median(np.abs(distances - median)))
            keep = np.abs(distances - median) <= max(0.3, 4.0 * 1.4826 * mad)
            if np.count_nonzero(keep) < 12 or np.all(keep):
                break
            working = points[keep]
        if float(np.dot(normal, input_normal)) < 0.0:
            normal = -normal
        correction = math.degrees(math.acos(float(np.clip(
            np.dot(normal, input_normal), -1.0, 1.0
        ))))
        if enforce_normal_limit and correction > self.config.max_normal_correction_deg:
            raise HoleIdentificationError(
                f"孔边三维平面法向修正过大：{correction:.2f}°，不能用于安全回退"
            )
        plane_rmse = float(np.sqrt(np.mean(((points - origin) @ normal) ** 2)))
        if plane_rmse > self.config.max_fit_rmse:
            raise HoleIdentificationError(
                f"孔边三维平面不可靠：RMS={plane_rmse:.3f} mm，不能用于安全回退"
            )
        return LocalPlane(origin, normal)

    @_timed_method("三维圆联合优化")
    def _joint_circle_refine(self, initial: CircleFit) -> CircleFit:
        """联合优化 C、n、R，残差为点到空间圆的真实最近距离分量。"""
        points = initial.boundary_points
        if points is None or len(points) < 12:
            raise HoleIdentificationError("三维圆联合优化缺少有效孔边点")
        # 与平面拟合一致，先排除落在孔壁、异常三角面或其他面上的明显离群点。
        delta0 = points - initial.center
        axial0 = delta0 @ initial.normal
        radial0 = np.linalg.norm(delta0 - axial0[:, None] * initial.normal, axis=1) - initial.radius
        distance0 = np.abs(np.hypot(axial0, radial0))
        median0 = float(np.median(distance0))
        mad0 = float(np.median(np.abs(distance0 - median0)))
        threshold0 = max(0.10, 4.0 * 1.4826 * mad0, 3.0 * median0)
        inliers0 = distance0 <= threshold0
        if np.count_nonzero(inliers0) >= max(12, int(0.7 * len(points))):
            points = points[inliers0]
        base = LocalPlane(initial.center, initial.normal)

        def residual(parameters: np.ndarray) -> np.ndarray:
            center = parameters[:3]
            normal = base.normal + parameters[3] * base.u + parameters[4] * base.v
            normal /= max(float(np.linalg.norm(normal)), EPS)
            radius = parameters[5]
            delta = points - center
            axial = delta @ normal
            radial_vectors = delta - axial[:, None] * normal
            radial = np.linalg.norm(radial_vectors, axis=1) - radius
            return np.column_stack([axial, radial]).ravel()

        x0 = np.concatenate([initial.center, [0.0, 0.0, initial.radius]])
        result = least_squares(
            residual,
            x0,
            loss="soft_l1",
            f_scale=0.05,
            bounds=(
                np.concatenate([np.full(3, -np.inf), [-2.0, -2.0, EPS]]),
                np.concatenate([np.full(3, np.inf), [2.0, 2.0, np.inf]]),
            ),
            max_nfev=300,
        )
        if not result.success:
            raise HoleIdentificationError(f"三维圆优化未收敛：{result.message}")

        center = result.x[:3]
        normal = base.normal + result.x[3] * base.u + result.x[4] * base.v
        normal /= np.linalg.norm(normal)
        if float(np.dot(normal, initial.normal)) < 0.0:
            normal = -normal
        radius = float(result.x[5])
        diameter = 2.0 * radius
        if not (self.config.min_hole_diameter <= diameter <= self.config.max_hole_diameter):
            raise HoleIdentificationError(f"三维拟合孔径 {diameter:.3f} mm 超出允许范围")
        angle = math.degrees(math.acos(float(np.clip(np.dot(normal, initial.normal), -1.0, 1.0))))
        if angle > self.config.max_normal_correction_deg:
            raise HoleIdentificationError(f"三维拟合法向修正过大：{angle:.2f}°")

        delta = points - center
        axial = delta @ normal
        radial_vectors = delta - axial[:, None] * normal
        radial = np.linalg.norm(radial_vectors, axis=1) - radius
        rmse_3d = float(np.sqrt(np.mean(axial ** 2 + radial ** 2)))
        if rmse_3d > self.config.max_fit_rmse:
            raise HoleIdentificationError(f"三维圆拟合误差过大：RMS={rmse_3d:.3f} mm")
        return CircleFit(
            center=center,
            normal=normal,
            radius=radius,
            rmse=rmse_3d,
            valid_angles=initial.valid_angles,
            angular_coverage_deg=initial.angular_coverage_deg,
            plane_rmse=initial.plane_rmse,
            radial_rmse=float(np.sqrt(np.mean(radial ** 2))),
            circle_plane_rmse=float(np.sqrt(np.mean(axial ** 2))),
            fit_method="joint_3d",
            warnings=list(initial.warnings),
            boundary_points=points,
        )

    @staticmethod
    def _slot_outline_points_2d(
        center: np.ndarray, direction: np.ndarray, radius: float,
        half_straight: float, count: int = 72, offset: float = 0.0,
    ) -> np.ndarray:
        """生成腰型孔轮廓或其等距外扩环带，用于表面采样和可视化。"""
        direction = np.asarray(direction, dtype=float)
        direction /= max(float(np.linalg.norm(direction)), EPS)
        r = radius + offset
        d = half_straight
        arc_count = max(6, count // 4)
        line_count = max(4, count // 4)
        right_angles = np.linspace(-math.pi / 2.0, math.pi / 2.0, arc_count, endpoint=False)
        left_angles = np.linspace(math.pi / 2.0, 3.0 * math.pi / 2.0, arc_count, endpoint=False)
        local = np.vstack([
            np.column_stack([d + r * np.cos(right_angles), r * np.sin(right_angles)]),
            np.column_stack([np.linspace(d, -d, line_count, endpoint=False), np.full(line_count, r)]),
            np.column_stack([-d + r * np.cos(left_angles), r * np.sin(left_angles)]),
            np.column_stack([np.linspace(-d, d, line_count, endpoint=False), np.full(line_count, -r)]),
        ])
        rotation = np.array([
            [direction[0], -direction[1]],
            [direction[1], direction[0]],
        ])
        return local @ rotation.T + center

    def _surface_ring_points(
        self, plane: LocalPlane, fit: CircleFit, radial_factor: float
    ) -> np.ndarray:
        center_xy = plane.project(fit.center)
        if fit.hole_shape == "腰型孔" and fit.slot_direction is not None:
            direction = np.array([
                float(np.dot(fit.slot_direction, plane.u)),
                float(np.dot(fit.slot_direction, plane.v)),
            ])
            return self._slot_outline_points_2d(
                center_xy, direction, fit.radius, 0.5 * fit.slot_straight_length,
                count=36, offset=(radial_factor - 1.0) * fit.radius,
            )
        angles = np.linspace(0.0, 2.0 * math.pi, 36, endpoint=False)
        return center_xy + fit.radius * radial_factor * np.column_stack([
            np.cos(angles), np.sin(angles),
        ])

    @_timed_method("板面预校正_复用粗网格")
    def _fit_surface_plane_from_grid(
        self, plane: LocalPlane, center_xy: np.ndarray, input_normal: np.ndarray,
        grid_details: dict[str, Any],
    ) -> tuple[LocalPlane, float]:
        """直接使用候选粗网格已命中的表面点，在孔形拟合前校正 MCP 平面。"""
        xy = np.asarray(grid_details.get("xy"), dtype=float)
        hit_points = np.asarray(grid_details.get("surface_points"), dtype=float)
        if xy.ndim != 2 or hit_points.shape != (len(xy), 3):
            raise HoleIdentificationError("粗网格未保留可用于板面预校正的表面交点")
        finite = np.all(np.isfinite(hit_points), axis=1)
        distances = np.linalg.norm(xy - center_xy[None, :], axis=1)
        points = np.empty((0, 3), dtype=float)
        # 优先使用目标孔近旁表面；仅在点数不足时逐步扩大，禁止直接退化为整块
        # 35 mm 搜索网格拟合，避免远处邻板或不同朝向钣金决定目标孔法向。
        for local_radius in (10.0, 15.0, 20.0):
            points = hit_points[finite & (distances <= local_radius)]
            if len(points) >= self.config.min_surface_points:
                break
        if len(points) < self.config.min_surface_points:
            raise HoleIdentificationError(
                f"板面预校正有效表面点不足：{len(points)}/{self.config.min_surface_points}"
            )
        return self._surface_plane_from_points(points, plane, input_normal)

    @_timed_method("孔周表面平面拟合")
    def _fit_surface_plane(
        self, plane: LocalPlane, rough_fit: CircleFit, input_normal: np.ndarray,
        ray_depth: float | None = None, strict_normal: bool = True,
    ) -> tuple[LocalPlane, float]:
        surface_points = []
        # 三环带共 108 个查询点一次性求交，保留上下板面全部交点。
        ring_xy = [
            xy
            for radial_factor in (1.15, 1.45, 1.85)
            for xy in self._surface_ring_points(plane, rough_fit, radial_factor)
        ]
        all_hits = self.ray_caster.intersections_many(
            plane.world(np.asarray(ring_xy)), plane.normal, ray_depth
        )
        for hits in all_hits:
            surface_points.extend(location for _, location, _ in hits)
        if len(surface_points) < self.config.min_surface_points:
            raise HoleIdentificationError(
                f"孔周有效钣金表面点不足：{len(surface_points)}/{self.config.min_surface_points}"
            )

        return self._surface_plane_from_points(
            np.asarray(surface_points), plane, input_normal, strict_normal=strict_normal
        )

    def _surface_plane_from_points(
        self, points: np.ndarray, plane: LocalPlane, input_normal: np.ndarray,
        strict_normal: bool = True,
    ) -> tuple[LocalPlane, float]:
        """从已有点云分离平行板面，并选择 MCP 所在一侧的可靠平面。"""
        if len(points) < self.config.min_surface_points:
            raise HoleIdentificationError(
                f"板面拟合有效点不足：{len(points)}/{self.config.min_surface_points}"
            )
        def input_correction(candidate_normal: np.ndarray) -> float:
            return math.degrees(math.acos(float(np.clip(
                np.dot(candidate_normal, input_normal), -1.0, 1.0
            ))))

        # 普通单一平面占绝大多数，数值上近似零 RMS 时直接返回，保留快速路径。
        fast_origin = points.mean(axis=0)
        _, _, fast_vh = np.linalg.svd(points - fast_origin, full_matrices=False)
        fast_normal = fast_vh[-1]
        fast_normal /= np.linalg.norm(fast_normal)
        if float(np.dot(fast_normal, input_normal)) < 0.0:
            fast_normal = -fast_normal
        fast_distances = (points - fast_origin) @ fast_normal
        fast_rmse = float(np.sqrt(np.mean(fast_distances ** 2)))
        if fast_rmse <= 0.02 and (
            not strict_normal
            or input_correction(fast_normal) <= self.config.max_normal_correction_deg
        ):
            return LocalPlane(fast_origin, fast_normal), fast_rmse

        # 长腰型孔或较大法向误差可能使环带同时命中上下板面。用确定性 RANSAC
        # 分离平行表面，再选择离 MCP 查询平面最近的一面，不能对两面直接做 PCA。
        rng = np.random.default_rng(20261207)
        models: list[tuple[np.ndarray, np.ndarray, int, float, float]] = []
        tolerance = self.config.surface_plane_tolerance
        for _ in range(48):
            indices = rng.choice(len(points), size=3, replace=False)
            p0, p1, p2 = points[indices]
            normal = np.cross(p1 - p0, p2 - p0)
            length = float(np.linalg.norm(normal))
            if length < EPS:
                continue
            normal = normal / length
            if float(np.dot(normal, input_normal)) < 0.0:
                normal = -normal
            if strict_normal:
                correction = input_correction(normal)
            else:
                # 原始圆孔路线保持旧行为：三点模型只相对 MCP 查询平面限角。
                correction = math.degrees(math.acos(float(np.clip(
                    np.dot(normal, plane.normal), -1.0, 1.0
                ))))
            if correction > self.config.max_normal_correction_deg:
                continue
            distances = (points - p0) @ normal
            inliers = np.abs(distances) <= tolerance
            count = int(np.count_nonzero(inliers))
            if count < self.config.min_surface_points:
                continue
            rms = float(np.sqrt(np.mean(distances[inliers] ** 2)))
            mcp_distance = abs(float(np.dot(plane.origin - p0, normal)))
            models.append((p0.copy(), normal.copy(), count, rms, mcp_distance))

        if not models:
            raise HoleIdentificationError("孔周表面无法形成可靠平面，可能存在双板面混杂或严重噪声")

        # 用各模型内点重新做 PCA，消除随机三点带来的数值波动。
        refined_models = []
        for origin, normal, _, _, _ in models:
            distances = (points - origin) @ normal
            selected = points[np.abs(distances) <= tolerance]
            if len(selected) < self.config.min_surface_points:
                continue
            origin = selected.mean(axis=0)
            _, _, vh = np.linalg.svd(selected - origin, full_matrices=False)
            normal = vh[-1]
            normal /= np.linalg.norm(normal)
            if float(np.dot(normal, input_normal)) < 0.0:
                normal = -normal
            # 新腰型孔路线在 PCA 细化后再次限角；原圆孔路线保持旧拟合行为。
            if (
                strict_normal
                and input_correction(normal) > self.config.max_normal_correction_deg
            ):
                continue
            distances = (points - origin) @ normal
            inliers = np.abs(distances) <= tolerance
            count = int(np.count_nonzero(inliers))
            if count < self.config.min_surface_points:
                continue
            rms = float(np.sqrt(np.mean(distances[inliers] ** 2)))
            mcp_distance = abs(float(np.dot(plane.origin - origin, normal)))
            refined_models.append((origin, normal, count, rms, mcp_distance))

        if not refined_models:
            raise HoleIdentificationError("孔周表面平面细化后有效点不足")
        best_count = max(model[2] for model in refined_models)
        # 点数多不代表就是 MCP 侧。保留有足够支撑的两侧板面，再优先选择离 MCP 最近者。
        required_count = max(self.config.min_surface_points, int(math.ceil(0.15 * best_count)))
        eligible = [model for model in refined_models if model[2] >= required_count]
        precise = [model for model in eligible if model[3] <= min(0.03, self.config.max_fit_rmse)]
        if precise:
            eligible = precise
        origin, normal, _, plane_rmse, _ = min(
            eligible, key=lambda model: (model[4], model[3], -model[2])
        )
        correction = input_correction(normal)
        if strict_normal and correction > self.config.max_normal_correction_deg:
            raise HoleIdentificationError(
                f"孔周表面法向修正过大：{correction:.2f}°，不能用于最终拟合"
            )
        if plane_rmse > self.config.max_fit_rmse:
            raise HoleIdentificationError(
                f"孔周表面平面不可靠：RMS={plane_rmse:.3f} mm，不能用于精细拟合"
            )
        return LocalPlane(origin, normal), plane_rmse


class LocatingPinProcessor:
    def __init__(
        self,
        config: AlgorithmConfig | None = None,
        nut_pin_diameter_table: dict[str, float] | None = None,
        include_diagnostics: bool = False,
    ):
        self.config = config or AlgorithmConfig()
        self.config.validate()
        self.nut_pin_diameter_table = nut_pin_diameter_table or {}
        self.include_diagnostics = include_diagnostics
        self.last_successful_fits: dict[str, CircleFit] = {}

    def _nut_placement(self, nut: dict[str, Any]) -> dict[str, Any]:
        model = str(nut.get("型号") or "").strip()
        match = _match_nut_pin_diameter(model, self.nut_pin_diameter_table)
        if match is None:
            raise ValueError(
                f"螺母型号 {model or '<空>'} 未在螺母销直径表中匹配到型号前缀"
            )
        prefix, pin_diameter = match
        return {
            "model": model,
            "prefix": prefix,
            "pin_diameter": pin_diameter,
            "reference": _vector(nut["参考位置"], "螺母参考位置"),
        }

    def _layer_tip_cut_distance(
        self, identifier: HoleIdentifier, fit: CircleFit,
    ) -> tuple[float | None, float | None, float | None]:
        """用圆柱区域和面积覆盖率检测上层钣金，返回净距、高度及遮挡比例。"""
        if fit.hole_shape != "圆孔" or fit.radius <= 0.0:
            return None, None, None
        cfg = self.config
        reach = (
            fit.radius / math.tan(math.radians(cfg.tip_taper_angle_deg))
            + cfg.tip_layer_clearance
        )
        # 在半径 R 的圆形底面内布置中心＋多环射线，覆盖整个圆柱高度，而不是只测圆心。
        # 最外环向内留 0.05 mm 数值余量，避免目标孔壁自身被误判为上方另一层钣金。
        radial_inset = min(0.05, 0.05 * fit.radius)
        sample_radius = max(fit.radius - radial_inset, 0.5 * fit.radius)
        base = LocalPlane(fit.center, fit.normal)
        offsets = [np.zeros(3, dtype=float)]
        # 每条射线代表其所在环带扇区的面积，不能直接按射线条数计算覆盖率。
        total_area = math.pi * fit.radius ** 2
        sample_weights = [total_area * 0.175 ** 2]
        ring_bounds = ((0.175, 0.525), (0.525, 0.85), (0.85, 1.00))
        for radial_factor, angle_count, (inner, outer) in zip(
            (0.35, 0.70, 1.00), (12, 20, 32), ring_bounds
        ):
            radius = sample_radius * radial_factor
            weight = total_area * (outer ** 2 - inner ** 2) / angle_count
            for angle in np.linspace(0.0, 2.0 * math.pi, angle_count, endpoint=False):
                offsets.append(radius * (
                    math.cos(angle) * base.u + math.sin(angle) * base.v
                ))
                sample_weights.append(weight)
        sample_points = fit.center[None, :] + np.asarray(offsets)
        sample_weights = np.asarray(sample_weights, dtype=float)
        # 每条圆柱采样线保留全部交点，用目标孔口附近是否有交点识别“采样线落在目标层
        # 实体上”的情况；这种线整条剔除，避免继续把目标层下表面当作另一层钣金。
        all_hits = identifier.ray_caster.intersections_many(
            sample_points, fit.normal, reach
        )
        target_surface_tolerance = max(
            0.30, 4.0 * cfg.tip_ray_start_offset,
            2.0 * cfg.surface_plane_tolerance,
        )
        distances = []
        occluded_area = 0.0
        for weight, hits in zip(sample_weights, all_hits):
            signed_hits = [(distance - reach, location, triangle_id) for distance, location, triangle_id in hits]
            if any(abs(distance) <= target_surface_tolerance for distance, _, _ in signed_hits):
                continue
            ray_distances = []
            for distance, _, triangle_id in signed_hits:
                if not target_surface_tolerance < distance <= reach + EPS:
                    continue
                # 目标孔壁通常近似垂直于定位销法向；这类面不能作为上方水平板面。
                face_normal = identifier.mesh.face_normals[int(triangle_id)]
                if not np.all(np.isfinite(face_normal)):
                    continue
                if abs(float(np.dot(face_normal, fit.normal))) < 0.5:
                    continue
                ray_distances.append(distance)
            if ray_distances:
                # 同一采样线可能命中多层，面积只计算一次；层间净距仍取最小值。
                occluded_area += float(weight)
                distances.extend(ray_distances)
        coverage = min(1.0, occluded_area / total_area)
        if coverage + EPS < cfg.tip_min_occluded_area_ratio or not distances:
            return None, reach, coverage
        return min(distances), reach, coverage

    def process(self, payload: dict[str, Any]) -> dict[str, Any]:
        process_start = time.perf_counter()
        sheet = payload.get("钣金", {})
        stl_path = sheet.get("STL路径")
        if not stl_path:
            raise ValueError("输入缺少 钣金.STL路径")
        if not Path(stl_path).is_file():
            raise FileNotFoundError(f"STL 文件不存在或不可读：{stl_path}")
        mesh_start = time.perf_counter()
        mesh = trimesh.load_mesh(stl_path, process=True)
        if isinstance(mesh, trimesh.Scene):
            mesh = mesh.to_mesh()
        if not isinstance(mesh, trimesh.Trimesh) or mesh.is_empty:
            raise ValueError("STL 未包含有效三角网格")
        mesh_elapsed = time.perf_counter() - mesh_start

        identifier_start = time.perf_counter()
        identifier = HoleIdentifier(mesh, self.config)
        identifier_elapsed = time.perf_counter() - identifier_start
        mcp_items = payload.get("定位销MCP", [])
        nuts = payload.get("螺母", [])
        pressure_items = payload.get("压紧MCP", [])
        # 仅普通识别失败且附近存在螺母时使用；放宽结果仍须回查螺母距离。
        relaxed_identifier = None
        if nuts:
            relaxed_config = replace(
                self.config,
                min_valid_angle_ratio=max(0.35, self.config.min_valid_angle_ratio - 0.20),
                max_angular_gap_deg=min(180.0, self.config.max_angular_gap_deg + 60.0),
                max_fit_rmse=max(self.config.max_fit_rmse, 0.80),
                max_axis_rmse=max(self.config.max_axis_rmse, 0.80),
                max_normal_correction_deg=max(self.config.max_normal_correction_deg, 45.0),
                max_radius_variation=max(self.config.max_radius_variation, 0.80),
                surface_plane_tolerance=max(self.config.surface_plane_tolerance, 0.25),
            )
            relaxed_identifier = HoleIdentifier(mesh, relaxed_config)
        results: list[dict[str, Any]] = []
        successful: dict[str, CircleFit] = {}
        pins_start = time.perf_counter()

        for index, mcp in enumerate(mcp_items):
            pin_start = time.perf_counter()
            pin_id = str(mcp.get("ID") or f"pin_{index}")
            shape = str(mcp.get("类型") or "圆形销")
            result: dict[str, Any] = {
                "MCP_ID": pin_id,
                "原点位置": None,
                "定位销法向": None,
                "转动方向": None,
                "定位销直径": None,
                "定位销形状": shape,
                "需切尖MCP钣金间距": 0.0,
                "定位段的长度": None,
            }
            warnings: list[str] = []
            timing_identifier = identifier
            identifier.reset_timing()
            nut_placement = None
            nut_source = None
            nut_distance = None
            fitted_center = None
            fitted_hole_diameter = None
            hole_diameter = None
            layer_tip_distance = None
            tip_layer_search_distance = None
            tip_layer_coverage = None
            try:
                seed = _vector(mcp["原点"], "MCP 原点")
                input_normal = _unit(mcp["法向"], "MCP 法向")
                mcp_nut_distance, mcp_nut = _nearest_distance(seed, nuts, "参考位置")

                if mcp_nut is not None and mcp_nut_distance <= self.config.nut_mcp_search_radius:
                    # 情况一：MCP 本身非常接近螺母，直接摆到螺母上，不再做钣金孔拟合。
                    nut_placement = self._nut_placement(mcp_nut)
                    nut_source = "MCP近螺母"
                    nut_distance = mcp_nut_distance
                    pin_diameter = nut_placement["pin_diameter"]
                    fit = CircleFit(
                        center=nut_placement["reference"].copy(),
                        normal=input_normal,
                        radius=0.5 * pin_diameter,
                        rmse=0.0,
                        valid_angles=0,
                        angular_coverage_deg=0.0,
                        fit_method="nut_reference",
                        hole_shape="螺母",
                    )
                    warnings.append(
                        f"MCP 距螺母 {mcp_nut_distance:.3f} mm，已直接按螺母参考位置布置"
                    )
                else:
                    try:
                        fit = identifier.identify(seed, input_normal)
                    except HoleIdentificationError as original_exc:
                        # 情况二的识别补充：只对 MCP 搜索范围内存在螺母的对象放宽一次。
                        can_relax = (
                            relaxed_identifier is not None
                            and mcp_nut is not None
                            and mcp_nut_distance <= (
                                max(self.config.search_radius, self.config.max_search_radius)
                                + self.config.nut_search_radius
                            )
                        )
                        if not can_relax:
                            raise
                        try:
                            relaxed_fit = relaxed_identifier.identify(
                                seed, input_normal, circle_only=True
                            )
                            if relaxed_fit.hole_shape != "圆孔":
                                raise HoleIdentificationError("放宽结果不是近似圆孔")
                            relaxed_nut_distance, relaxed_nut = _nearest_distance(
                                relaxed_fit.center, nuts, "参考位置"
                            )
                            if (
                                relaxed_nut is None
                                or relaxed_nut_distance > self.config.nut_search_radius
                            ):
                                raise HoleIdentificationError("放宽拟合结果未靠近任何螺母")
                            fit = relaxed_fit
                            timing_identifier = relaxed_identifier
                            warnings.append("普通圆拟合失败，已采用螺母附近的放宽圆拟合")
                        except HoleIdentificationError as relaxed_exc:
                            raise HoleIdentificationError(
                                f"普通识别失败：{original_exc}；螺母放宽识别仍失败：{relaxed_exc}"
                            ) from original_exc

                    warnings.extend(fit.warnings)
                    fitted_center = fit.center.copy()
                    fitted_hole_diameter = 2.0 * fit.radius
                    hole_diameter = _output_hole_diameter(fitted_hole_diameter, self.config)
                    pin_diameter = hole_diameter - self.config.pin_clearance
                    if fit.hole_shape == "腰型孔":
                        warnings.append(
                            f"腰型孔销径暂按短边宽度 {hole_diameter:.3f} mm 减 "
                            f"{self.config.pin_clearance:.1f} mm 计算"
                        )

                    if fit.hole_shape == "圆孔":
                        fit_nut_distance, fit_nut = _nearest_distance(
                            fitted_center, nuts, "参考位置"
                        )
                        if fit_nut is not None and fit_nut_distance <= self.config.nut_search_radius:
                            # 情况二：近似圆实际为螺母，最终原点替换为螺母参考位置。
                            nut_placement = self._nut_placement(fit_nut)
                            nut_source = "拟合圆近螺母"
                            nut_distance = fit_nut_distance
                            pin_diameter = nut_placement["pin_diameter"]
                            fit.center = nut_placement["reference"].copy()
                            warnings.append(
                                f"拟合圆心距螺母 {fit_nut_distance:.3f} mm，"
                                "已改用螺母参考位置和型号对应销径"
                            )

                successful[pin_id] = fit
                result["原点位置"] = _json_vector(fit.center)
                result["定位销法向"] = _json_vector(fit.normal)
                result["定位销直径"] = round(pin_diameter, 6)

                if shape == "圆形销":
                    pressure_distance, pressure = _nearest_distance(fit.center, pressure_items, "压紧面形心")
                    if pressure is not None and pressure_distance <= self.config.pressure_search_radius:
                        result["需切尖MCP钣金间距"] = self.config.tip_cut_distance

                # 上层钣金干涉距离优先于固定压紧切尖值；没有命中时保留原压紧规则结果。
                try:
                    (
                        layer_tip_distance,
                        tip_layer_search_distance,
                        tip_layer_coverage,
                    ) = self._layer_tip_cut_distance(timing_identifier, fit)
                except HoleIdentificationError as exc:
                    warnings.append(f"上层钣金切尖距离检测失败，保留原切尖结果：{exc}")
                if layer_tip_distance is not None:
                    result["需切尖MCP钣金间距"] = round(layer_tip_distance, 6)
                    warnings.append(
                        f"半径 {fit.radius:.3f} mm、高度 {tip_layer_search_distance:.3f} mm 的"
                        f"圆柱底面有 {100.0 * tip_layer_coverage:.1f}% 面积被另一层钣金遮挡，"
                        "已达到 50% 切尖门槛；"
                        f"需切尖MCP钣金间距采用最小层间净距 {layer_tip_distance:.3f} mm"
                    )
                elif tip_layer_coverage is not None and tip_layer_coverage > 0.0:
                    warnings.append(
                        f"圆柱底面遮挡面积比例为 {100.0 * tip_layer_coverage:.1f}%，"
                        "未达到 50%，不按上层钣金干涉切尖"
                    )

                if self.include_diagnostics:
                    result["识别信息"] = {
                        "孔形": fit.hole_shape,
                        "孔径": round(hole_diameter, 6) if hole_diameter is not None else None,
                        "原始拟合孔径": (
                            round(fitted_hole_diameter, 6)
                            if fitted_hole_diameter is not None else None
                        ),
                        "孔径圆整": self.config.round_hole_diameter if nut_placement is None else False,
                        "拟合方式": fit.fit_method,
                        "定位方式": "螺母参考位置" if nut_placement is not None else "钣金孔拟合",
                        "圆拟合RMS": round(fit.rmse, 6),
                        "轮廓拟合RMS": round(fit.rmse, 6),
                        "径向RMS": round(fit.radial_rmse, 6),
                        "孔边平面RMS": round(fit.circle_plane_rmse, 6),
                        "表面平面RMS": round(fit.plane_rmse, 6),
                        "孔轴RMS": round(fit.axis_rmse, 6),
                        "截面半径差": round(fit.radius_variation, 6),
                        "有效截面数": len(fit.sections),
                        "有效方向数": fit.valid_angles,
                        "角度覆盖": round(fit.angular_coverage_deg, 3),
                        "截面圆列表": [
                            {
                                "名称": section.name,
                                "轴向位置": round(section.offset, 6),
                                "圆心": _json_vector(section.fit.center),
                                "法向": _json_vector(section.fit.normal),
                                "原始拟合孔径": round(2.0 * section.fit.radius, 6),
                                "拟合RMS": round(section.fit.rmse, 6),
                                "角度覆盖": round(section.fit.angular_coverage_deg, 3),
                            }
                            for section in fit.sections
                        ],
                    }
                    result["识别信息"]["候选预算"] = {
                        "圆孔": self.config.max_circle_attempts,
                        "腰型孔_正向和反向各自": self.config.max_slot_attempts,
                        "多层": self.config.max_layer_candidates,
                    }
                    result["识别信息"]["搜索启发式参数"] = {
                        "XY扩展边界比例": self.config.radius_expand_boundary_ratio,
                        "候选长宽比惩罚权重": self.config.candidate_aspect_penalty,
                        "局部网格包络余量_mm": self.config.local_mesh_margin,
                        "局部网格完整比例上限": self.config.local_mesh_full_ratio,
                    }
                    result["识别信息"]["局部三角网格"] = dict(
                        timing_identifier.local_mesh_stats
                    )
                    if tip_layer_search_distance is not None:
                        result["识别信息"].update({
                            "切尖锥面半角": self.config.tip_taper_angle_deg,
                            "切尖检测圆柱半径": round(fit.radius, 6),
                            "切尖层间检测范围": round(tip_layer_search_distance, 6),
                            "切尖圆柱遮挡面积比例": (
                                round(tip_layer_coverage, 6)
                                if tip_layer_coverage is not None else None
                            ),
                            "切尖遮挡面积门槛": self.config.tip_min_occluded_area_ratio,
                            "层间切尖距离": (
                                round(layer_tip_distance, 6)
                                if layer_tip_distance is not None else None
                            ),
                            "切尖依据": (
                                "圆柱遮挡面积达到 50%，按层间钣金切尖"
                                if layer_tip_distance is not None
                                else (
                                    "圆柱遮挡面积不足 50%，不按上层钣金切尖"
                                    if tip_layer_coverage is not None and tip_layer_coverage > 0.0
                                    else "圆柱检测区域内未命中另一层钣金"
                                )
                            ),
                        })
                    if nut_placement is not None:
                        result["识别信息"].update({
                            "螺母判定依据": nut_source,
                            "螺母判定距离": round(nut_distance, 6),
                            "螺母型号": nut_placement["model"],
                            "匹配型号前缀": nut_placement["prefix"],
                        })
                        if fitted_center is not None:
                            result["识别信息"]["原拟合圆心"] = _json_vector(fitted_center)
                    if fit.hole_shape == "腰型孔":
                        result["识别信息"].update({
                            "腰型孔宽度": round(hole_diameter, 6),
                            "腰型孔原始拟合宽度": round(fitted_hole_diameter, 6),
                            "腰型孔总长": round(fit.slot_length, 6),
                            "腰型孔直线段长度": round(fit.slot_straight_length, 6),
                            "腰型孔长轴方向": _json_vector(fit.slot_direction),
                        })
            except Exception as exc:
                result["错误"] = f"{type(exc).__name__}: {exc}"

            pin_elapsed = time.perf_counter() - pin_start
            identify_ms = float(timing_identifier.last_timing.get("识别总耗时", {}).get("耗时_ms", 0.0))
            result["性能计时"] = {
                "总耗时_ms": round(pin_elapsed * 1000.0, 3),
                "孔位识别_ms": round(identify_ms, 3),
                "识别外后处理_ms": round(max(0.0, pin_elapsed * 1000.0 - identify_ms), 3),
                "识别步骤": timing_identifier.last_timing,
            }
            coarse_ms = timing_identifier.last_timing.get("粗筛_网格射线与候选提取", {}).get("耗时_ms", 0.0)
            print(
                f"[计时 {index + 1}/{len(mcp_items)}] {pin_id}："
                f"总计 {pin_elapsed * 1000.0:.1f} ms，识别 {identify_ms:.1f} ms，粗筛 {coarse_ms} ms",
                file=sys.stderr,
            )
            if warnings:
                result["警告"] = warnings
            results.append(result)

        pins_elapsed = time.perf_counter() - pins_start
        # 第二遍计算配对关系，避免配对销在列表中尚未处理的问题。
        pairing_start = time.perf_counter()
        by_id = {str(item.get("ID")): item for item in mcp_items}
        for mcp, result in zip(mcp_items, results):
            if result.get("错误") or result.get("原点位置") is None:
                continue
            pair_value = mcp.get("配对MCP")
            # null 或空字符串表示无配对，转动方向保持 null；有 ID 时不限定当前销的形状。
            if pair_value is None or not str(pair_value).strip():
                continue
            pair_id = str(pair_value).strip()
            pair_mcp = by_id.get(pair_id)
            if pair_mcp is None:
                result.setdefault("警告", []).append(f"未找到配对 MCP：{pair_id}")
                continue
            pair_fit = successful.get(pair_id)
            if pair_fit is None:
                result.setdefault("警告", []).append(
                    f"配对销 {pair_id} 未识别成功，无法使用两个定位销中心计算转动方向"
                )
                continue

            own_origin = _vector(result["原点位置"], "原点位置")
            pair_origin = pair_fit.center
            normal = _unit(result["定位销法向"], "定位销法向")
            # 方向由当前销指向配对销；通常为菱形销指向配对圆形销。
            # 两中心空间连线投影到当前销法向平面，得到菱形销对角线所在的单位方向。
            connection = pair_origin - own_origin
            projected = connection - np.dot(connection, normal) * normal
            if np.linalg.norm(projected) < EPS:
                result.setdefault("警告", []).append("配对位置连线与销轴平行，无法确定转动方向")
            else:
                result["转动方向"] = _json_vector(projected / np.linalg.norm(projected))

        pairing_elapsed = time.perf_counter() - pairing_start
        total_elapsed = time.perf_counter() - process_start
        performance = {
            "总耗时_ms": round(total_elapsed * 1000.0, 3),
            "STL加载与网格检查_ms": round(mesh_elapsed * 1000.0, 3),
            "识别器初始化_ms": round(identifier_elapsed * 1000.0, 3),
            "定位销处理总耗时_ms": round(pins_elapsed * 1000.0, 3),
            "配对方向计算_ms": round(pairing_elapsed * 1000.0, 3),
            "定位销数量": len(mcp_items),
            "成功数量": sum("错误" not in result for result in results),
            "失败数量": sum("错误" in result for result in results),
            "说明": "各识别步骤包含父子层级，不能直接全部相加；请结合调用次数分析。",
        }
        print(
            f"[计时汇总] 算法总计 {total_elapsed:.3f} s，"
            f"STL 加载 {mesh_elapsed:.3f} s，定位销处理 {pins_elapsed:.3f} s",
            file=sys.stderr,
        )
        self.last_successful_fits = successful
        return {"定位销列表": results, "性能统计": performance}


def _read_json(path: str | Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8-sig") as stream:
        return json.load(stream)


def _read_nut_pin_diameter_table(
    explicit_path: str | Path | None = None,
    input_json_path: str | Path | None = None,
) -> dict[str, float]:
    """显式路径优先；否则依次查输入 JSON 和主程序同目录，未找到时返回空表。"""
    if explicit_path:
        table = _read_json(explicit_path)
    else:
        candidates = []
        if input_json_path is not None:
            candidates.append(
                Path(input_json_path).resolve().parent / DEFAULT_NUT_PIN_TABLE_FILENAME
            )
        candidates.append(Path(__file__).resolve().parent / DEFAULT_NUT_PIN_TABLE_FILENAME)
        table_path = next((path for path in candidates if path.is_file()), None)
        table = _read_json(table_path) if table_path is not None else {}
    if not isinstance(table, dict):
        raise ValueError("螺母销直径表顶层必须是 {型号前缀: 定位销直径} 对象")
    return _validate_nut_pin_diameter_table(table, "外部螺母销直径表")


def _validate_nut_pin_diameter_table(
    table: Any, source: str = "螺母销匹配表",
) -> dict[str, float]:
    """校验并标准化 {型号前缀: 定位销直径}，表中数值直接作为销径。"""
    if not isinstance(table, dict):
        raise ValueError(f"{source} 顶层必须是 {{型号前缀: 定位销直径}} 对象")
    validated: dict[str, float] = {}
    for prefix, value in table.items():
        normalized_prefix = str(prefix).strip()
        if not normalized_prefix:
            raise ValueError(f"{source} 包含空型号前缀")
        try:
            diameter = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{source} 中 {normalized_prefix} 的销径不是有效数值") from exc
        if not math.isfinite(diameter) or diameter <= 0.0:
            raise ValueError(f"{source} 中 {normalized_prefix} 的销径必须是有限正数")
        validated[normalized_prefix] = diameter
    return validated


def _resolve_nut_pin_diameter_table(
    payload: dict[str, Any],
    explicit_path: str | Path | None = None,
    input_json_path: str | Path | None = None,
) -> dict[str, float]:
    """输入内 螺母销匹配表 优先；未提供该词条时才读取外部 JSON 表。"""
    if "螺母销匹配表" in payload:
        return _validate_nut_pin_diameter_table(
            payload["螺母销匹配表"], "输入 JSON 的 螺母销匹配表"
        )
    return _read_nut_pin_diameter_table(explicit_path, input_json_path)


def _resolve_payload_stl_path(payload: dict[str, Any], base_dir: Path) -> dict[str, Any]:
    """按输入目录、main.py 目录、进程工作目录依次查找 STL，并报告全部尝试路径。"""
    stl_value = payload.get("钣金", {}).get("STL路径")
    if not stl_value:
        return payload
    stl_path = Path(stl_value)
    if stl_path.is_absolute():
        candidates = [stl_path]
    else:
        candidates = [
            base_dir / stl_path,
            Path(__file__).resolve().parent / stl_path,
            Path.cwd() / stl_path,
        ]
    unique_candidates = []
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved not in unique_candidates:
            unique_candidates.append(resolved)
    for candidate in unique_candidates:
        if candidate.is_file():
            payload["钣金"]["STL路径"] = str(candidate)
            return payload
    attempted = "；".join(str(path) for path in unique_candidates)
    raise FileNotFoundError(f"STL 文件不存在：{stl_value}；已尝试路径：{attempted}")



# ======================== 可选三维可视化 ========================

@dataclass
class PinDebugData:
    pin_id: str
    sequence: int
    shape: str
    seed: np.ndarray
    normal: np.ndarray
    pair_id: str = ""
    initial_plane: LocalPlane | None = None
    search_plane: LocalPlane | None = None
    search_normal: np.ndarray | None = None
    grid_points: np.ndarray | None = None
    grid_material: np.ndarray | None = None
    grid_target: np.ndarray | None = None
    coarse_center: np.ndarray | None = None
    rough_fit: CircleFit | None = None
    surface_plane: LocalPlane | None = None
    surface_points: np.ndarray | None = None
    final_fit: CircleFit | None = None
    layer_validation: dict[str, Any] | None = None
    boundary_points: np.ndarray | None = None
    error: str | None = None
    search_points: np.ndarray | None = None
    search_radius: float | None = None
    search_depth: float | None = None
    grid_size: int | None = None
    timing: dict[str, float] = field(default_factory=dict)


@dataclass
class RenderOptions:
    dpi: int = 160
    elev: float = 28.0
    azim: float = -58.0
    max_faces: int = 30000
    max_ray_lines: int = 80
    show: bool = False


def _v(value: np.ndarray) -> np.ndarray:
    return np.asarray(value, dtype=float)


def _chinese_font(size: float) -> font_manager.FontProperties:
    """按本机已安装字体显示中文，不修改用户的全局 Matplotlib 配置。"""
    for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "WenQuanYi Zen Hei"):
        try:
            path = font_manager.findfont(name, fallback_to_default=False)
            return font_manager.FontProperties(fname=path, size=size)
        except ValueError:
            pass
    for path in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
    ):
        if Path(path).exists():
            return font_manager.FontProperties(fname=path, size=size)
    return font_manager.FontProperties(size=size)


def _load_input(path: str | Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8-sig") as stream:
        return json.load(stream)


def _load_mesh(path: str | Path) -> trimesh.Trimesh:
    mesh = trimesh.load_mesh(path, process=True)
    if isinstance(mesh, trimesh.Scene):
        mesh = mesh.to_mesh()
    if not isinstance(mesh, trimesh.Trimesh) or mesh.is_empty:
        raise ValueError("STL 未包含有效三角网格")
    return mesh


def _target_grid_mask(
    xy: np.ndarray,
    material: np.ndarray,
    coarse_center: np.ndarray,
    grid_size: int,
) -> np.ndarray:
    empty = (~material).reshape(grid_size, grid_size)
    labels, _ = ndimage.label(empty, structure=np.ones((3, 3), dtype=int))
    flat_index = int(np.argmin(np.linalg.norm(xy - coarse_center, axis=1)))
    row, col = divmod(flat_index, grid_size)
    target_label = labels[row, col]
    target = labels == target_label if target_label > 0 else np.zeros_like(empty, dtype=bool)
    return target.ravel()


def _surface_samples(
    identifier: HoleIdentifier, plane: LocalPlane, rough_fit: CircleFit,
    search_depth: float | None = None,
) -> np.ndarray:
    ring_xy = [
        xy
        for radial_factor in (1.12, 1.30, 1.55, 1.85, 2.20)
        for xy in identifier._surface_ring_points(plane, rough_fit, radial_factor)
    ]
    hits = identifier.ray_caster.first_hits(
        plane.world(np.asarray(ring_xy)), plane.normal, search_depth
    )
    points = [hit[0] for hit in hits if hit is not None]
    return np.asarray(points)


def capture_pin(
    identifier: HoleIdentifier, mcp: dict[str, Any], index: int, stage: str = "all",
    final_fit: CircleFit | None = None, allow_identify: bool = True,
) -> PinDebugData:
    capture_start = time.perf_counter()
    pin_id = str(mcp.get("ID") or f"pin_{index}")
    data = PinDebugData(
        pin_id=pin_id,
        sequence=index + 1,
        shape=str(mcp.get("类型") or "圆形销"),
        seed=_vector(mcp["原点"], "MCP 原点"),
        normal=_unit(mcp["法向"], "MCP 法向"),
        pair_id=str(mcp.get("配对MCP") or ""),
    )
    try:
        data.initial_plane = LocalPlane(data.seed, data.normal)
        if stage == "input":
            return data

        coarse_xy = None
        grid_xy = None
        working_plane = data.initial_plane
        layered_details = (
            final_fit.coarse_debug
            if final_fit is not None
            and final_fit.coarse_debug is not None
            and final_fit.coarse_debug.get("layered")
            else None
        )
        if layered_details is not None:
            # 多层回退直接显示实际目标层；候选提取返回值可为空，但网格仍会完整保留。
            working_plane = layered_details["plane"]
            details = {}
            candidate_start = time.perf_counter()
            identifier._find_target_void_candidates(
                working_plane,
                layered_details["search_radius"],
                layered_details["ray_depth"],
                grid_details=details,
            )
            coarse_xy = layered_details["center_xy"].copy()
            data.search_radius = layered_details["search_radius"]
            data.search_depth = layered_details["ray_depth"]
            data.grid_points = details["points"]
            data.grid_material = details["material"]
            grid_xy = details["xy"]
            data.grid_size = details["grid_size"]
            data.rough_fit = layered_details["rough_fit"]
            data.layer_validation = layered_details
            data.timing["候选粗筛_ms"] = round(
                (time.perf_counter() - candidate_start) * 1000.0, 3
            )
            data.timing["搜索网格重复采样_ms"] = 0.0
        elif final_fit is not None and final_fit.coarse_debug is not None:
            # 主流程成功的候选网格和最终拟合全部复用，可视化不再重复射线计算。
            details = final_fit.coarse_debug
            working_plane = details.get("working_plane", data.initial_plane)
            coarse_xy = final_fit.coarse_xy
            data.search_radius = final_fit.search_radius or identifier.config.search_radius
            data.search_depth = final_fit.search_depth or identifier.config.search_depth
            data.grid_points = details["points"]
            data.grid_material = details["material"]
            grid_xy = details["xy"]
            data.grid_size = details["grid_size"]
            data.timing["候选粗筛_ms"] = 0.0
            data.timing["搜索网格重复采样_ms"] = 0.0
        else:
            if final_fit is not None:
                levels = [(
                    final_fit.search_radius or identifier.config.search_radius,
                    final_fit.search_depth or identifier.config.search_depth,
                )]
            else:
                levels = [
                    (radius, depth)
                    for radius in identifier._search_radii()
                    for depth in identifier._search_depths()
                ]
            candidate_start = time.perf_counter()
            for radius, depth in levels:
                details = {}
                candidates = identifier._find_target_void_candidates(
                    data.initial_plane, radius, depth, grid_details=details
                )
                if not candidates:
                    continue
                if final_fit is not None:
                    target_xy = data.initial_plane.project(final_fit.center)
                    coarse_xy = min(candidates, key=lambda xy: np.linalg.norm(xy - target_xy))
                else:
                    coarse_xy = candidates[0]
                data.search_radius = radius
                data.search_depth = depth
                data.grid_points = details["points"]
                data.grid_material = details["material"]
                grid_xy = details["xy"]
                data.grid_size = details["grid_size"]
                break
            data.timing["候选粗筛_ms"] = round(
                (time.perf_counter() - candidate_start) * 1000.0, 3
            )
            data.timing["搜索网格重复采样_ms"] = 0.0

        if coarse_xy is None or grid_xy is None:
            raise HoleIdentificationError("搜索范围内未找到可用于可视化的候选孔")
        data.search_plane = working_plane
        data.search_normal = working_plane.normal.copy()
        data.coarse_center = working_plane.world(coarse_xy)
        data.grid_target = _target_grid_mask(
            grid_xy, data.grid_material, coarse_xy, data.grid_size
        )

        rough_start = time.perf_counter()
        if data.rough_fit is not None:
            # 多层回退复用主流程真实粗圆，不重复射线拟合。
            data.timing["粗轮廓拟合_ms"] = 0.0
        else:
            try:
                data.rough_fit = identifier._fit_on_plane(
                    working_plane, coarse_xy, strict=False, precision="coarse",
                    ray_depth=data.search_depth,
                )
            except HoleIdentificationError:
                try:
                    data.rough_fit = identifier._fit_slot_on_plane(
                        working_plane, coarse_xy, strict=False, precision="coarse",
                        ray_depth=data.search_depth,
                    )
                except HoleIdentificationError:
                    if final_fit is None or stage == "search":
                        raise
                    # 主流程已有可靠结果时，粗轮廓仅用于展示，不能阻断最终拟合图。
                    data.rough_fit = final_fit
            data.timing["粗轮廓拟合_ms"] = round((time.perf_counter() - rough_start) * 1000.0, 3)
        if stage == "search":
            return data

        final_start = time.perf_counter()
        if final_fit is not None:
            data.final_fit = final_fit
        elif allow_identify:
            data.final_fit = identifier.identify(data.seed, data.normal)
        else:
            raise HoleIdentificationError("主流程未识别成功，可视化不再重复完整识别")
        data.timing["最终完整识别_ms"] = round((time.perf_counter() - final_start) * 1000.0, 3)
        data.boundary_points = data.final_fit.boundary_points
        data.surface_plane = LocalPlane(data.final_fit.center, data.final_fit.normal)
        surface_start = time.perf_counter()
        try:
            data.surface_points = _surface_samples(
                identifier, data.surface_plane, data.final_fit, data.search_depth
            )
        except HoleIdentificationError:
            data.surface_points = np.empty((0, 3))
        data.timing["孔周表面点采样_ms"] = round((time.perf_counter() - surface_start) * 1000.0, 3)
    except Exception as exc:
        data.error = f"{type(exc).__name__}: {exc}"
    finally:
        data.timing["总耗时_ms"] = round((time.perf_counter() - capture_start) * 1000.0, 3)
    return data


def _draw_mesh(
    ax: plt.Axes,
    mesh: trimesh.Trimesh,
    options: RenderOptions,
    center: np.ndarray | None = None,
    radius: float | None = None,
    alpha: float = 0.30,
) -> None:
    triangles = mesh.triangles
    if center is not None and radius is not None:
        centroids = triangles.mean(axis=1)
        keep = np.linalg.norm(centroids - center, axis=1) <= radius * 1.5
        triangles = triangles[keep]
    if len(triangles) == 0:
        return
    if len(triangles) > options.max_faces:
        indices = np.linspace(0, len(triangles) - 1, options.max_faces, dtype=int)
        triangles = triangles[indices]
    collection = Poly3DCollection(
        triangles, facecolor="#93a8b5", edgecolor="#60717c", linewidth=0.03, alpha=alpha
    )
    ax.add_collection3d(collection)


def _scatter(
    ax: plt.Axes,
    points: np.ndarray,
    color: str,
    size: float,
    label: str | None = None,
    marker: str = "o",
    alpha: float = 1.0,
) -> None:
    points = np.asarray(points)
    if points.size == 0:
        return
    points = points.reshape(-1, 3)
    ax.scatter(
        points[:, 0], points[:, 1], points[:, 2], c=color, s=size,
        label=label, marker=marker, alpha=alpha, depthshade=False,
    )


def _line(ax: plt.Axes, points: np.ndarray, color: str, width: float = 1.5, style: str = "-", label: str | None = None) -> None:
    points = np.asarray(points)
    ax.plot(points[:, 0], points[:, 1], points[:, 2], color=color, lw=width, ls=style, label=label)


def _arrow(ax: plt.Axes, origin: np.ndarray, direction: np.ndarray, length: float, color: str, label: str | None = None) -> None:
    direction = direction / np.linalg.norm(direction)
    ax.quiver(
        origin[0], origin[1], origin[2],
        direction[0] * length, direction[1] * length, direction[2] * length,
        color=color, arrow_length_ratio=0.18, linewidth=2.0, label=label,
    )


def _plane_corners(plane: LocalPlane, radius: float, offset: float = 0.0) -> np.ndarray:
    center = plane.origin + plane.normal * offset
    return np.asarray([
        center - radius * plane.u - radius * plane.v,
        center + radius * plane.u - radius * plane.v,
        center + radius * plane.u + radius * plane.v,
        center - radius * plane.u + radius * plane.v,
        center - radius * plane.u - radius * plane.v,
    ])


def _draw_search_volume(ax: plt.Axes, plane: LocalPlane, radius: float, depth: float) -> None:
    near = _plane_corners(plane, radius, -depth)
    far = _plane_corners(plane, radius, depth)
    _line(ax, near, "#7a7a7a", 0.8, "--")
    _line(ax, far, "#7a7a7a", 0.8, "--")
    for index in range(4):
        _line(ax, np.asarray([near[index], far[index]]), "#7a7a7a", 0.6, ":")


def _circle_points(fit: CircleFit, count: int = 181) -> np.ndarray:
    plane = LocalPlane(fit.center, fit.normal)
    angles = np.linspace(0.0, 2.0 * math.pi, count)
    xy = fit.radius * np.column_stack([np.cos(angles), np.sin(angles)])
    return plane.world(xy)


def _fit_outline_points(fit: CircleFit, count: int = 181) -> np.ndarray:
    if fit.hole_shape != "腰型孔" or fit.slot_direction is None:
        return _circle_points(fit, count)
    normal = fit.normal / np.linalg.norm(fit.normal)
    direction = fit.slot_direction - np.dot(fit.slot_direction, normal) * normal
    direction /= np.linalg.norm(direction)
    across = np.cross(normal, direction)
    xy = HoleIdentifier._slot_outline_points_2d(
        np.zeros(2), np.array([1.0, 0.0]), fit.radius,
        0.5 * fit.slot_straight_length, count=count,
    )
    points = fit.center + xy[:, 0, None] * direction + xy[:, 1, None] * across
    return np.vstack([points, points[0]])


def _set_limits(ax: plt.Axes, center: np.ndarray, radius: float, options: RenderOptions) -> None:
    center = np.asarray(center, dtype=float)
    ax.set_xlim(center[0] - radius, center[0] + radius)
    ax.set_ylim(center[1] - radius, center[1] + radius)
    ax.set_zlim(center[2] - radius, center[2] + radius)
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=options.elev, azim=options.azim)
    ax.set_xlabel("X / mm")
    ax.set_ylabel("Y / mm")
    ax.set_zlabel("Z / mm")


def _valid_global_pins(pins: list[PinDebugData], stage: str) -> list[PinDebugData]:
    """整体图只展示当前阶段数据完整的 MCP；局部图仍保留失败诊断。"""
    valid = []
    for pin in pins:
        if pin.error:
            continue
        if stage == "search" and pin.initial_plane is None:
            continue
        if stage == "fit" and pin.final_fit is None:
            continue
        valid.append(pin)
    return valid


def _global_limits(
    pins: list[PinDebugData], stage: str, config: AlgorithmConfig
) -> tuple[np.ndarray, float]:
    """整体视野由有效 MCP 和搜索结果决定，不再由整个合并 STL 的包围盒决定。"""
    points = []
    for pin in pins:
        points.append(pin.seed[None, :])
        if pin.coarse_center is not None:
            points.append(pin.coarse_center[None, :])
        if pin.final_fit is not None:
            points.append(pin.final_fit.center[None, :])
        if stage == "search" and pin.initial_plane is not None:
            # 搜索阶段同时保住搜索线框，避免只注意 MCP 而把搜索范围裁掉。
            search_radius = pin.search_radius or config.search_radius
            search_depth = pin.search_depth or config.search_depth
            points.append(_plane_corners(pin.initial_plane, search_radius, -search_depth))
            points.append(_plane_corners(pin.initial_plane, search_radius, search_depth))
    if not points:
        return np.zeros(3), 10.0
    all_points = np.vstack(points)
    low, high = all_points.min(axis=0), all_points.max(axis=0)
    center = 0.5 * (low + high)
    radius = max(float(np.max(high - low)) * 0.56, 10.0)
    return center, radius


def _draw_global_mesh(
    ax: plt.Axes,
    mesh: trimesh.Trimesh,
    pins: list[PinDebugData],
    config: AlgorithmConfig,
    options: RenderOptions,
) -> None:
    """只绘制有效 MCP 附近的钣金三角面，无关联的远端钣金不参与整体图。"""
    triangles = mesh.triangles
    if len(triangles) == 0 or not pins:
        return
    centroids = triangles.mean(axis=1)
    keep = np.zeros(len(triangles), dtype=bool)
    for pin in pins:
        references = [(pin.seed, max(25.0, pin.search_radius or config.search_radius))]
        if pin.coarse_center is not None:
            references.append((pin.coarse_center, max(20.0, config.search_radius * 0.6)))
        if pin.final_fit is not None:
            references.append((
                pin.final_fit.center,
                max(20.0, pin.final_fit.radius * 4.0),
            ))
        for point, context_radius in references:
            delta = centroids - point
            keep |= np.einsum("ij,ij->i", delta, delta) <= context_radius ** 2
    triangles = triangles[keep]
    if len(triangles) == 0:
        return
    if len(triangles) > options.max_faces:
        indices = np.linspace(0, len(triangles) - 1, options.max_faces, dtype=int)
        triangles = triangles[indices]
    collection = Poly3DCollection(
        triangles, facecolor="#93a8b5", edgecolor="#60717c", linewidth=0.025, alpha=0.24
    )
    ax.add_collection3d(collection)


def _draw_input(ax: plt.Axes, pins: list[PinDebugData], arrow_length: float, global_view: bool) -> None:
    marker_size = 85 if global_view else 55
    label_size = 11 if global_view else 9
    for pin in pins:
        _scatter(ax, pin.seed, "#e15759", marker_size, "MCP 原点" if pin is pins[0] else None, marker="D")
        _arrow(ax, pin.seed, pin.normal, arrow_length, "#d62728", "MCP 法向" if pin is pins[0] else None)
        ax.text(pin.seed[0], pin.seed[1], pin.seed[2], f" {pin.sequence}", fontsize=label_size)
    if global_view:
        by_id = {pin.pin_id: pin for pin in pins}
        drawn_pairs = set()
        for pin in pins:
            if not pin.pair_id or pin.pair_id not in by_id:
                continue
            pair_key = tuple(sorted([pin.pin_id, pin.pair_id]))
            if pair_key in drawn_pairs:
                continue
            pair = by_id[pin.pair_id]
            _line(ax, np.asarray([pin.seed, pair.seed]), "#9467bd", 1.2, ":", "配对 MCP")
            drawn_pairs.add(pair_key)


def _draw_problem_pins(
    ax: plt.Axes, pins: list[PinDebugData], arrow_length: float
) -> None:
    """在整体图中保留失败点的空间位置，用独立标记与正常 MCP 区分。"""
    for index, pin in enumerate(pins):
        _scatter(
            ax, pin.seed, "#d00000", 155,
            "问题 MCP" if index == 0 else None, marker="X",
        )
        _arrow(
            ax, pin.seed, pin.normal, arrow_length, "#d00000",
            "问题点法向" if index == 0 else None,
        )
        ax.text(
            pin.seed[0], pin.seed[1], pin.seed[2], f" 问题 {pin.sequence}",
            color="#b00000", fontsize=11, fontweight="bold",
        )


def _draw_search(ax: plt.Axes, pin: PinDebugData, config: AlgorithmConfig, global_view: bool) -> None:
    plane = pin.search_plane or pin.initial_plane
    if plane is None:
        return
    search_radius = pin.search_radius or config.search_radius
    search_depth = pin.search_depth or config.search_depth
    search_normal = pin.search_normal if pin.search_normal is not None else pin.normal
    _draw_search_volume(ax, plane, search_radius, search_depth)
    _arrow(ax, pin.seed, search_normal, min(10.0, search_radius * 0.5), "#1f77b4", "搜索方向")
    if pin.coarse_center is not None:
        _scatter(
            ax, pin.coarse_center, "#2ca02c", 95 if global_view else 70,
            "目标孔粗中心", marker="*",
        )
    if global_view:
        return

    if pin.grid_points is None or pin.grid_material is None or pin.grid_target is None:
        return
    material = pin.grid_material
    target = pin.grid_target
    other_empty = (~material) & (~target)
    _scatter(ax, pin.grid_points[material], "#4c78a8", 7, "命中钣金", alpha=0.55)
    _scatter(ax, pin.grid_points[other_empty], "#f2cf5b", 5, "其他空白", alpha=0.22)
    _scatter(ax, pin.grid_points[target], "#59a14f", 12, "目标空白区域", alpha=0.80)

    grid_count = len(pin.grid_points)
    ray_count = min(config.grid_size * 2, 100)
    ray_indices = np.linspace(0, grid_count - 1, min(ray_count, grid_count), dtype=int)
    for index in ray_indices:
        point = pin.grid_points[index]
        _line(ax, np.asarray([
            point - search_normal * search_depth,
            point + search_normal * search_depth,
        ]), "#606060", 0.35, ":", None)
    if pin.rough_fit is not None:
        _line(ax, _fit_outline_points(pin.rough_fit), "#17becf", 1.4, "--", "初次拟合轮廓")


def _draw_fit(ax: plt.Axes, pin: PinDebugData, global_view: bool) -> None:
    fit = pin.final_fit
    if fit is None:
        return
    if fit.fit_method == "multi_circle_3d" and len(fit.sections) >= 2:
        colors = ["#ff7f0e", "#17becf", "#9467bd"]
        for index, section in enumerate(fit.sections):
            color = colors[index % len(colors)]
            _line(ax, _circle_points(section.fit), color, 1.8, "-", section.name)
            _scatter(ax, section.fit.center, color, 45, f"{section.name}圆心", marker="o")
            if not global_view:
                label_plane = LocalPlane(section.fit.center, section.fit.normal)
                label_angle = math.radians(30.0 + 120.0 * index)
                label_point = section.fit.center + 1.12 * section.fit.radius * (
                    math.cos(label_angle) * label_plane.u
                    + math.sin(label_angle) * label_plane.v
                )
                ax.text(
                    label_point[0], label_point[1], label_point[2],
                    f" {section.name}", color=color, fontproperties=_chinese_font(8),
                )
        offsets = [section.offset for section in fit.sections]
        start = fit.center + fit.normal * (min(offsets) - 0.6 * fit.radius)
        end = fit.center + fit.normal * (max(offsets) + 0.6 * fit.radius)
        _line(ax, np.asarray([start, end]), "#d4af37", 2.4, "-", "多圆心拟合孔轴")
    elif fit.hole_shape == "腰型孔":
        _line(ax, _fit_outline_points(fit), "#2ca02c", 2.2, "-", "腰型孔拟合轮廓")
        half_length = 0.5 * fit.slot_length
        _line(
            ax,
            np.asarray([
                fit.center - half_length * fit.slot_direction,
                fit.center + half_length * fit.slot_direction,
            ]),
            "#9467bd", 1.4, "--", "腰型孔长轴",
        )
    else:
        _line(ax, _circle_points(fit), "#2ca02c", 2.2, "-", "拟合圆")
    _scatter(ax, fit.center, "#d62728", 125 if global_view else 85, "最终输出原点", marker="*")
    _arrow(ax, fit.center, fit.normal, max(6.0, fit.radius), "#2ca02c", "拟合法向")
    if global_view:
        ax.text(fit.center[0], fit.center[1], fit.center[2], f" {pin.sequence}", fontsize=11)
        return

    if pin.surface_points is not None:
        _scatter(ax, pin.surface_points, "#4c78a8", 15, "孔周表面点", alpha=0.45)
    if pin.boundary_points is not None:
        _scatter(ax, pin.boundary_points, "#ff7f0e", 28, "实测孔边点")
        if fit.hole_shape == "圆孔":
            plane = LocalPlane(fit.center, fit.normal)
            center_xy = np.zeros(2)
            for point in pin.boundary_points:
                xy = plane.project(point)
                radial = xy - center_xy
                length = np.linalg.norm(radial)
                if length > 1.0e-9:
                    nearest = plane.world(center_xy + radial / length * fit.radius)
                    _line(ax, np.asarray([point, nearest]), "#e15759", 0.55, "-")
    _scatter(ax, pin.seed, "#9467bd", 45, "原始 MCP", marker="D")


def render_scene(
    mesh: trimesh.Trimesh,
    pins: list[PinDebugData],
    config: AlgorithmConfig,
    options: RenderOptions,
    stage: str,
    view: str,
    output_path: Path,
    selected: PinDebugData | None = None,
) -> dict[str, float]:
    render_start = time.perf_counter()
    _ensure_visualization_dependencies()
    global_view = view == "global"
    # 整体图使用更大的画布，局部图尺寸保持不变。
    fig = plt.figure(figsize=(14, 11) if global_view else (11, 9))
    ax = fig.add_subplot(111, projection="3d")
    local_pin = selected

    if global_view:
        shown_pins = _valid_global_pins(pins, stage)
        valid_ids = {id(pin) for pin in shown_pins}
        problem_pins = [pin for pin in pins if id(pin) not in valid_ids]
        # 视野和钣金上下文包含问题点，但正常阶段图形只使用有效数据。
        center, radius = _global_limits(pins, stage, config)
        _draw_global_mesh(ax, mesh, pins, config, options)
    else:
        problem_pins = []
        assert local_pin is not None
        center = local_pin.seed
        if stage == "fit" and local_pin.final_fit is not None:
            center = local_pin.final_fit.center
            radius = max(12.0, local_pin.final_fit.radius * 2.4)
        else:
            search_radius = local_pin.search_radius or config.search_radius
            radius = search_radius * 1.08
        _draw_mesh(ax, mesh, options, center=center, radius=radius, alpha=0.23)
        shown_pins = [local_pin]

    if stage == "input":
        _draw_input(ax, shown_pins, min(12.0, radius * 0.35), global_view)
        stage_title = "第一步：二开输入"
    elif stage == "search":
        _draw_input(ax, shown_pins, min(10.0, radius * 0.25), global_view=False)
        for pin in shown_pins:
            _draw_search(ax, pin, config, global_view)
        stage_title = "第二步：搜索方向、范围与粗定位"
    else:
        for pin in shown_pins:
            _draw_fit(ax, pin, global_view)
        stage_title = "第三步：孔边、拟合轮廓与中心"

    if global_view and problem_pins:
        _draw_problem_pins(ax, problem_pins, min(12.0, radius * 0.25))

    title = f"{stage_title}｜{'整体' if global_view else f'局部：{local_pin.sequence}'}"
    if global_view:
        title += f"｜有效 MCP {len(shown_pins)} 个｜问题点 {len(problem_pins)} 个"
    if not global_view and local_pin.error:
        title += "\n识别中断：" + local_pin.error
    elif not global_view and stage == "search" and local_pin.search_radius is not None:
        title += (
            f"\n实际搜索半径 {local_pin.search_radius:.1f} mm｜"
            f"单侧深度 {(local_pin.search_depth or config.search_depth):.1f} mm｜"
            f"网格 {local_pin.grid_size} × {local_pin.grid_size}"
        )
    elif not global_view and stage == "fit" and local_pin.final_fit is not None:
        fit = local_pin.final_fit
        if fit.fit_method == "multi_circle_3d":
            title += (
                f"\n三圆孔轴｜孔径 {_output_hole_diameter(2 * fit.radius, config):.3f} mm｜孔轴 RMS {fit.axis_rmse:.4f} mm｜"
                f"截面半径差 {fit.radius_variation:.4f} mm｜有效截面 {len(fit.sections)}"
            )
        elif fit.hole_shape == "腰型孔":
            title += (
                f"\n腰型孔后备拟合｜总长 {fit.slot_length:.3f} mm｜"
                f"短边宽度 {_output_hole_diameter(2 * fit.radius, config):.3f} mm｜轮廓 RMS {fit.rmse:.4f} mm"
            )
        else:
            title += (
                f"\n{fit.fit_method}｜孔径 {_output_hole_diameter(2 * fit.radius, config):.3f} mm｜"
                f"三维 RMS {fit.rmse:.4f} mm｜径向 RMS {fit.radial_rmse:.4f} mm｜有效方向 {fit.valid_angles}"
            )
    if not global_view and local_pin.layer_validation is not None:
        validation = local_pin.layer_validation
        title += (
            f"\n多层贯通验证｜全局分层深度 ≤ {config.max_search_depth:.1f} mm｜"
            f"柱高 {validation['thickness']:.3f} mm｜"
            f"上下半径差 {validation['mouth_radius_variation']:.3f} mm｜"
            f"此前拒绝候选层 {len(validation['rejected_candidates'])} 个"
        )
    ax.set_title(title, fontproperties=_chinese_font(14 if global_view else 13))
    _set_limits(ax, center, radius, options)
    handles, labels = ax.get_legend_handles_labels()
    unique = dict(zip(labels, handles))
    if unique:
        ax.legend(
            unique.values(), unique.keys(), loc="upper left",
            prop=_chinese_font(9 if global_view else 8),
        )
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    draw_elapsed = time.perf_counter() - render_start
    save_start = time.perf_counter()
    fig.savefig(output_path, dpi=options.dpi, bbox_inches="tight")
    save_elapsed = time.perf_counter() - save_start
    show_start = time.perf_counter()
    if options.show:
        plt.show()
    show_elapsed = time.perf_counter() - show_start
    plt.close(fig)
    return {
        "图形构建_ms": round(draw_elapsed * 1000.0, 3),
        "PNG保存_ms": round(save_elapsed * 1000.0, 3),
        "交互窗口等待_ms": round(show_elapsed * 1000.0, 3),
        "总耗时_ms": round((time.perf_counter() - render_start) * 1000.0, 3),
    }


def _generate_visualizations(
    payload: dict[str, Any], mesh: trimesh.Trimesh, config: AlgorithmConfig,
    args: argparse.Namespace, final_fits: dict[str, CircleFit] | None = None,
) -> tuple[list[Path], dict[str, Any]]:
    total_start = time.perf_counter()
    _ensure_visualization_dependencies()
    identifier = HoleIdentifier(mesh, config)
    indexed_mcp_items = list(enumerate(payload.get("定位销MCP", [])))
    if args.pin_id:
        indexed_mcp_items = [
            (index, item) for index, item in indexed_mcp_items
            if str(item.get("ID")) == args.pin_id
        ]
        if not indexed_mcp_items:
            raise ValueError(f"输入中不存在 MCP ID：{args.pin_id}")
    if not indexed_mcp_items:
        raise ValueError("输入中没有定位销 MCP")

    options = RenderOptions(
        dpi=args.dpi, elev=args.elev, azim=args.azim,
        max_faces=args.max_faces, show=args.show,
    )
    stages = ["input", "search", "fit"] if args.stage == "all" else [args.stage]
    views = ["global", "local"] if args.view == "all" else [args.view]
    stage_names = {"input": "01_输入", "search": "02_搜索", "fit": "03_拟合"}
    output_dir = Path(args.visualization_dir)
    initialization_elapsed = time.perf_counter() - total_start

    pins = []
    capture_timings = []
    capture_start_total = time.perf_counter()
    for index, mcp in indexed_mcp_items:
        capture_start = time.perf_counter()
        pin = capture_pin(
            identifier, mcp, index, args.stage,
            final_fit=final_fits.get(str(mcp.get("ID") or f"pin_{index}")) if final_fits is not None else None,
            allow_identify=final_fits is None,
        )
        elapsed_ms = (time.perf_counter() - capture_start) * 1000.0
        pins.append(pin)
        capture_timings.append({
            "序号": pin.sequence,
            "MCP_ID": pin.pin_id,
            "耗时_ms": round(elapsed_ms, 3),
            "步骤": pin.timing,
            "错误": pin.error,
        })
        print(
            f"[可视化数据采集 {pin.sequence}] {pin.pin_id}：{elapsed_ms:.1f} ms",
            file=sys.stderr,
        )
    capture_elapsed = time.perf_counter() - capture_start_total

    generated = []
    image_timings = []
    stage_totals: dict[str, float] = {}
    render_start_total = time.perf_counter()

    def render_and_record(
        stage: str, view: str, output_path: Path, selected: PinDebugData | None = None
    ) -> None:
        image_timing = render_scene(mesh, pins, config, options, stage, view, output_path, selected)
        record = {
            "文件": output_path.name,
            "阶段": stage,
            "视图": view,
            "序号": selected.sequence if selected is not None else None,
            **image_timing,
        }
        image_timings.append(record)
        stage_totals[stage] = stage_totals.get(stage, 0.0) + image_timing["总耗时_ms"]
        generated.append(output_path)

    for stage in stages:
        if "global" in views:
            render_and_record(stage, "global", output_dir / f"{stage_names[stage]}_整体.png")
        if "local" in views:
            for pin in pins:
                render_and_record(
                    stage, "local", output_dir / f"{stage_names[stage]}_局部_{pin.sequence}.png", pin
                )
    render_elapsed = time.perf_counter() - render_start_total

    for pin in pins:
        if pin.error:
            print(f"[可视化 {pin.pin_id}] {pin.error}", file=sys.stderr)
    total_elapsed = time.perf_counter() - total_start
    timing = {
        "总耗时_ms": round(total_elapsed * 1000.0, 3),
        "初始化_ms": round(initialization_elapsed * 1000.0, 3),
        "数据采集总耗时_ms": round(capture_elapsed * 1000.0, 3),
        "图片渲染总耗时_ms": round(render_elapsed * 1000.0, 3),
        "图片数量": len(generated),
        "按阶段渲染耗时_ms": {name: round(value, 3) for name, value in stage_totals.items()},
        "逐MCP数据采集": capture_timings,
        "逐图片渲染": image_timings,
    }
    print(
        f"[可视化计时汇总] 总计 {total_elapsed:.3f} s，"
        f"数据采集 {capture_elapsed:.3f} s，图片渲染 {render_elapsed:.3f} s",
        file=sys.stderr,
    )
    for record in sorted(image_timings, key=lambda item: item["总耗时_ms"], reverse=True)[:5]:
        print(
            f"[慢图片] {record['文件']}：总计 {record['总耗时_ms']:.1f} ms，"
            f"构建 {record['图形构建_ms']:.1f} ms，保存 {record['PNG保存_ms']:.1f} ms",
            file=sys.stderr,
        )
    print(f"已生成 {len(generated)} 张可视化图片：{output_dir.resolve()}", file=sys.stderr)
    return generated, timing


def locationpin_csharp(json_text: str) -> str:
    """面向二开 C#：接收一个 JSON 字符串，返回一个 JSON 字符串。

    成功时与本地文件输出结构一致；致命错误也转换为 JSON，便于 C# 统一解析。
    相对 STL 路径以 Python 进程当前工作目录为基准，线上建议传绝对路径。
    """
    try:
        payload = json.loads(json_text)
        if not isinstance(payload, dict):
            raise ValueError("输入 JSON 顶层必须是对象")
        payload = _resolve_payload_stl_path(payload, Path.cwd())
        nut_table = _resolve_nut_pin_diameter_table(payload)
        processor = LocatingPinProcessor(
            AlgorithmConfig(), nut_table, include_diagnostics=False
        )
        result = processor.process(payload)
    except Exception as exc:
        result = {
            "定位销列表": [],
            "错误": f"{type(exc).__name__}: {exc}",
        }
    return json.dumps(result, ensure_ascii=False, indent=2)


def _write_function_profile(profiler: cProfile.Profile, output_path: str, top: int) -> None:
    """输出完整函数级耗时：自身耗时用于找计算热点，累计耗时用于看调用链。"""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        stream.write(
            "定位销函数级性能分析\n"
            "tottime：函数自身耗时，不包含其调用的子函数，优先用于定位真正热点。\n"
            "cumtime：函数及其子函数的累计耗时，父子调用存在包含关系，不能相加。\n"
            "性能分析本身会增加函数调用开销，因此本报告用于比较热点，不代表正常运行的绝对耗时。\n\n"
        )
        stats = pstats.Stats(profiler, stream=stream).strip_dirs()
        stream.write("========== 按函数自身耗时排序 ==========\n")
        stats.sort_stats("tottime").print_stats(max(1, top))
        stream.write("\n========== 按函数累计耗时排序 ==========\n")
        stats.sort_stats("cumtime").print_stats(max(1, top))
    print(f"函数级性能分析已保存：{path.resolve()}", file=sys.stderr)


def locationpin_local(argv: list[str] | None = None) -> int:
    """本地文件测试入口：读取 JSON 文件并写出 JSON 文件，可选可视化。"""
    parser = argparse.ArgumentParser(description="本地文件模式：根据定位销 MCP 和钣金 STL 识别圆孔或腰型孔中心")
    parser.add_argument("input", nargs="?", default="算法传入.json", help="输入 JSON 路径，默认 算法传入.json")
    parser.add_argument("-o", "--output", default="算法传出.json", help="输出 JSON 路径，默认 算法传出.json")
    parser.add_argument("--nut-table", help="外部螺母型号前缀—定位销直径 JSON 表；输入 JSON 的 螺母销匹配表 优先，未提供时才使用该外部表")
    parser.add_argument("--search-radius", type=float, help="平面 XY 搜索范围，默认 20 mm")
    parser.add_argument("--max-search-radius", type=float, help="失败后的最大平面搜索半径，默认 35 mm")
    parser.add_argument("--search-depth", type=float, help="首轮法向单侧搜索深度，默认 12 mm")
    parser.add_argument("--max-search-depth", type=float, help="失败后的最大法向单侧搜索深度，默认 24 mm")
    parser.add_argument("--pressure-radius", type=float, help="压紧 MCP 附近阈值，暂定 30 mm")
    parser.add_argument("--nut-mcp-radius", type=float, help="MCP 直接判定为螺母销的距离，暂定 5 mm")
    parser.add_argument("--nut-radius", type=float, help="拟合圆心判定为螺母的距离，暂定 20 mm")
    parser.add_argument("--fit-mode", choices=["multi", "joint", "plane"], default="multi", help="multi 为三圆孔轴，joint 为单三维圆，plane 为单平面圆")
    parser.add_argument("--diagnostics", action="store_true", help="输出孔径、拟合误差等诊断信息；耗时统计始终输出")
    parser.add_argument("--profile", action="store_true", help="启用完整函数级性能分析，仅建议本地诊断时使用")
    parser.add_argument("--profile-output", default="定位销函数耗时.txt", help="函数级性能分析报告路径")
    parser.add_argument("--profile-top", type=int, default=80, help="每种排序输出的函数数量，默认 80")
    parser.add_argument(
        "--no-round-hole-diameter", dest="round_hole_diameter", action="store_false",
        help="关闭孔径整数圆整，直接按原始拟合孔径计算销径",
    )
    parser.set_defaults(round_hole_diameter=True)
    parser.add_argument("--visualize", action="store_true", help="识别后生成输入、搜索和拟合三维图")
    parser.add_argument("--visualization-dir", default="定位销可视化结果", help="可视化图片输出目录")
    parser.add_argument("--pin-id", help="可视化时只处理指定 MCP")
    parser.add_argument("--stage", choices=["all", "input", "search", "fit"], default="all", help="可视化阶段")
    parser.add_argument("--view", choices=["all", "global", "local"], default="all", help="整体或局部视图")
    parser.add_argument("--elev", type=float, default=28.0, help="三维观察俯仰角")
    parser.add_argument("--azim", type=float, default=-58.0, help="三维观察方位角")
    parser.add_argument("--dpi", type=int, default=160)
    parser.add_argument("--max-faces", type=int, default=30000, help="每张图最多绘制的三角面数")
    parser.add_argument("--show", action="store_true", help="保存后弹出可旋转的交互窗口")
    args = parser.parse_args(argv)

    config = AlgorithmConfig()
    if args.search_radius is not None:
        config.search_radius = args.search_radius
    if args.max_search_radius is not None:
        config.max_search_radius = args.max_search_radius
    if args.search_depth is not None:
        config.search_depth = args.search_depth
    if args.max_search_depth is not None:
        config.max_search_depth = args.max_search_depth
    config.round_hole_diameter = args.round_hole_diameter
    if args.pressure_radius is not None:
        config.pressure_search_radius = args.pressure_radius
    if args.nut_mcp_radius is not None:
        config.nut_mcp_search_radius = args.nut_mcp_radius
    if args.nut_radius is not None:
        config.nut_search_radius = args.nut_radius
    config.fit_mode = args.fit_mode

    profiler = cProfile.Profile() if args.profile else None
    if profiler is not None:
        profiler.enable()
    try:
        try:
            payload = _read_json(args.input)
            nut_table = _resolve_nut_pin_diameter_table(
                payload, args.nut_table, args.input
            )
            processor = LocatingPinProcessor(config, nut_table, args.diagnostics)
            payload = _resolve_payload_stl_path(payload, Path(args.input).resolve().parent)
            result = processor.process(payload)
        except Exception as exc:
            print(f"处理失败：{type(exc).__name__}: {exc}", file=sys.stderr)
            return 2

        exit_code = 0
        if args.visualize:
            visualization_mesh_start = time.perf_counter()
            try:
                visualization_mesh = _load_mesh(payload["钣金"]["STL路径"])
                visualization_mesh_elapsed = time.perf_counter() - visualization_mesh_start
                _, visualization_timing = _generate_visualizations(
                    payload, visualization_mesh, config, args, processor.last_successful_fits
                )
                visualization_timing["STL重新加载_ms"] = round(visualization_mesh_elapsed * 1000.0, 3)
                result["可视化性能统计"] = visualization_timing
            except Exception as exc:
                result["可视化错误"] = f"{type(exc).__name__}: {exc}"
                print(f"可视化失败：{type(exc).__name__}: {exc}", file=sys.stderr)
                exit_code = 3

        # 可视化完成后再写 JSON，确保逐 MCP 和逐图片耗时也进入输出文件。
        text = json.dumps(result, ensure_ascii=False, indent=2)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as stream:
                stream.write(text + "\n")
        else:
            print(text)
        return exit_code
    finally:
        if profiler is not None:
            profiler.disable()
            try:
                _write_function_profile(profiler, args.profile_output, args.profile_top)
            except Exception as exc:
                print(f"性能分析报告保存失败：{type(exc).__name__}: {exc}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    """入口分发：默认本地文件测试；--csharp 时使用标准输入输出 JSON。"""
    arguments = sys.argv[1:] if argv is None else list(argv)
    if arguments == ["--csharp"]:
        json_text = sys.stdin.read()
        sys.stdout.write(locationpin_csharp(json_text) + "\n")
        return 0
    return locationpin_local(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
