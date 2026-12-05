"""绘制完整框架的节点号、单元连接及单元号。

从仓库根目录运行：
    python "2.multy-layer model/PY/toolkit/ploter/plot_frame_geometry.py" --numbering <numbering.csv>
    python "2.multy-layer model/PY/toolkit/ploter/plot_frame_geometry.py" --brace bflp --numbering <numbering.csv>

读取已有 numbering.csv 中的坐标和连接关系，不调用 OpenSees。
"""
from __future__ import annotations

import argparse
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.transforms import Bbox


from toolkit.results import table
from toolkit.ploter import MODEL_DIR
NODE_COLOR = "#1763a6"
ELEMENT_COLOR = "#ad3328"


@dataclass
class Node:
    x: float  # mm
    z: float  # mm
    story: int


@dataclass
class Element:
    node_i: int
    node_j: int
    role: str


def find_numbering(brace: str) -> Path:
    """在日常批量结果与专项结果中选择最新编号，跳过检查及归档目录。"""
    output = MODEL_DIR / "output"
    patterns = (f"{brace}/*/numbering.csv", f"full_record/{brace}/*/numbering.csv",
                f"*/data/cases/*/{brace}/*/numbering.csv",
                f"*/*/data/cases/*/{brace}/*/numbering.csv")
    candidates = [path for pattern in patterns for path in output.glob(pattern)
                  if not {"_checks", "history", "_历史结果"}.intersection(path.relative_to(output).parts)]
    if not candidates:
        raise FileNotFoundError(f"没有找到 {brace} 的 numbering.csv，请用 --numbering 指定文件")
    return max(candidates, key=lambda path: path.stat().st_mtime)


def read_geometry(path: Path) -> tuple[dict[int, Node], dict[int, Element]]:
    """只取实际创建的 node/element；不把 reserved、equalDOF 画成单元。"""
    nodes, elements = {}, {}
    for row in table(path.parent, path.name):
        if row["role"].startswith("bflp-internal"):
            continue
        tag = int(row["tag"])
        if row["category"] == "node":
            coordinates = dict(re.findall(r"([xyz])=([^\s]+)", row["details"]))
            if abs(float(coordinates["y"])) > 1e-8:
                raise ValueError("本脚本用于 X-Z 平面的框架，检测到了非零 Y 坐标")
            nodes[tag] = Node(float(coordinates["x"]), float(coordinates["z"]),
                              int(row["owner"]))
        elif row["category"] == "element":
            connection = (re.search(r"physical_nodes=(\d+)\s+(\d+)", row["details"])
                          or re.search(r"nodes=(\d+)\s+(\d+)", row["details"]))
            if connection is None:
                raise ValueError(f"单元 {tag} 缺少端点信息")
            elements[tag] = Element(int(connection[1]), int(connection[2]), row["role"])
    if not nodes or not elements:
        raise ValueError("没有找到节点和单元，请提供完整的 numbering.csv")
    for tag, element in elements.items():
        if element.node_i not in nodes or element.node_j not in nodes:
            raise ValueError(f"单元 {tag} 引用了不存在的节点")
    return nodes, elements


def place_label(ax, renderer, occupied: list[Bbox], node_points, text: str,
                position: tuple[float, float], color: str, size: float,
                preferred: list[tuple[float, float]]):
    """在若干候选位置中选择空位；坐标不动，仅移动文字并添加引线。"""
    offsets = list(preferred)
    for distance in (12, 20, 30, 42, 56, 72, 90):
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1),
                       (1, 1), (-1, 1), (1, -1), (-1, -1)):
            offsets.append((dx * distance, dz * distance))
    label = ax.annotate(text, position, xytext=offsets[0], textcoords="offset points",
                        ha="center", va="center", color=color, fontsize=size,
                        linespacing=1.12, zorder=6,
                        bbox=dict(facecolor="white", edgecolor="none", alpha=0.94, pad=0.5))
    best, best_score = None, float("inf")
    for offset in offsets:
        label.set_position(offset)
        box = label.get_window_extent(renderer).padded(2)
        score = sum(box.overlaps(other) for other in occupied) * 1000
        score += sum(box.contains(x, z) for x, z in node_points) * 100
        if not ax.bbox.contains(box.x0, box.y0) or not ax.bbox.contains(box.x1, box.y1):
            score += 10000
        score += math.hypot(*offset) / 100
        if score < best_score:
            best, best_score = offset, score
        if score < 1:
            break
    label.set_position(best)
    occupied.append(label.get_window_extent(renderer).padded(2))
    # 文字中心用屏幕坐标转换回数据坐标，使引线不受楼层高度变化影响。
    anchor = ax.transData.transform(position)
    end = anchor + [best[0] * ax.figure.dpi / 72, best[1] * ax.figure.dpi / 72]
    end = ax.transData.inverted().transform(end)
    ax.plot([position[0], end[0]], [position[1], end[1]], color=color,
            linewidth=0.35, alpha=0.55, zorder=3)
    return label


def plot_geometry(nodes: dict[int, Node], elements: dict[int, Element], brace: str,
                  output: Path, font_size: float = 8, dpi: int = 180,
                  formats: tuple[str, ...] = ("png", "svg")) -> list[Path]:
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["svg.fonttype"] = "none"  # SVG 中保留文字，放大和查找编号更方便。
    layers = max(node.story for node in nodes.values())
    height = max(node.z for node in nodes.values()) / 1000
    width = (max(node.x for node in nodes.values()) - min(node.x for node in nodes.values())) / 1000
    fig_height = max(8, layers * 2.6 + 2)
    fig_width = max(12, fig_height * (width / height) + 2)
    fig, ax = plt.subplots(figsize=(fig_width, fig_height), dpi=dpi)
    fig.subplots_adjust(left=0.04, right=0.98, bottom=0.045, top=0.955)
    ax.set(xlim=(-0.10 * width, 1.10 * width), ylim=(-1.3, height + 1.4))
    ax.set_aspect("equal")
    ax.axis("off")
    fig.suptitle(f"完整框架节点与单元编号 · {brace.upper()}", fontsize=17, y=0.987)
    fig.text(0.5, 0.968, f"{layers} 层  ·  {len(nodes)} 个节点  ·  {len(elements)} 个单元"
             "     蓝色：节点号    红色：单元号", ha="center", fontsize=10)

    # 1. 先画实际单元。零长度弹簧的两端坐标重合，用橙色圆圈表示。
    springs = []
    for tag, element in sorted(elements.items()):
        ni, nj = nodes[element.node_i], nodes[element.node_j]
        x = [ni.x / 1000, nj.x / 1000]
        z = [ni.z / 1000, nj.z / 1000]
        if math.hypot(x[1] - x[0], z[1] - z[0]) < 1e-10:
            springs.append(tag)
            ax.plot(x[0], z[0], "o", ms=8, mfc="none", mec="#c08a25", mew=1.3, zorder=4)
        else:
            color = "#888888" if element.role in {"brace-A", "brace-B"} else "#333333"
            line_width = 2.3 if "rigid" in element.role else 1.0
            ax.plot(x, z, color=color, linewidth=line_width, zorder=2)

    # 2. 同坐标节点合并显示编号，节点本身不人为错开。
    groups = defaultdict(list)
    for tag, node in sorted(nodes.items()):
        groups[(round(node.x / 1000, 9), round(node.z / 1000, 9))].append(tag)
    for x, z in groups:
        ax.plot(x, z, "o", ms=3, mfc="white", mec=NODE_COLOR, mew=0.8, zorder=5)
    elevations = sorted({node.z / 1000 for tag, node in nodes.items() if tag % 100 == 50})
    for story, elevation in enumerate([0] + elevations):
        ax.text(-0.075 * width, elevation, "地面" if story == 0 else f"{story} 层",
                ha="right", va="center", fontsize=11, color="#444444")
    ax.text(0.2 * width, -0.95, "支撑跨框架", ha="center", fontsize=12)
    ax.text(0.8 * width, -0.95, "重力跨框架", ha="center", fontsize=12)

    # 3. 按显示位置避让文字，所有真实节点和单元各标一次。
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    node_points = ax.transData.transform(list(groups))
    occupied = []
    for position, tags in groups.items():
        label = place_label(ax, renderer, occupied, node_points,
                            "\n".join(map(str, tags)), position, NODE_COLOR, font_size,
                            [(0, 10), (-20, 0), (20, 0), (0, -10)])
        label.set_gid("nodes-" + "-".join(map(str, tags)))
    # 短刚性段最拥挤，先给它们安排标签，再标较长的梁、柱和支撑。
    def length(tag):
        element = elements[tag]
        ni, nj = nodes[element.node_i], nodes[element.node_j]
        return math.hypot(nj.x - ni.x, nj.z - ni.z)
    for tag in sorted(elements, key=length):
        element = elements[tag]
        ni, nj = nodes[element.node_i], nodes[element.node_j]
        middle = ((ni.x + nj.x) / 2000, (ni.z + nj.z) / 2000)
        text = str(tag)
        if tag in springs:
            # 坐标重合时普通线段不可见，因此同时注明单元两端节点。
            text += f" [{element.node_i}–{element.node_j}]"
            preferred = [(70, 22), (-70, -22), (70, -22), (-70, 22)]
        elif abs(ni.x - nj.x) < 1e-8:
            preferred = [(-18, 0), (18, 0)]
        else:
            preferred = [(0, -9), (0, 9)]
        label = place_label(ax, renderer, occupied, node_points, text, middle,
                            ELEMENT_COLOR, font_size, preferred)
        label.set_gid(f"element-{tag}-nodes-{element.node_i}-{element.node_j}")

    fig.text(0.5, 0.015, "同坐标节点的编号合并列出；橙色圆圈表示零长度弹簧，"
             "其单元号后方括号注明两端节点。", ha="center", fontsize=9, color="#555555")
    output.parent.mkdir(parents=True, exist_ok=True)
    paths = [output.with_suffix("." + suffix) for suffix in formats]
    for path in paths:
        fig.savefig(path, dpi=dpi, facecolor="white")
    plt.close(fig)
    return paths


def plot_case_geometry(case_dir: Path, brace: str, output_root: Path) -> list[Path]:
    """Draw geometry and constraints from this run's successful model export."""
    from toolkit.ploter.plot_frame_constraints import plot_constraints, read_constraints

    status = {row["key"]: row["value"] for row in table(case_dir, "status.csv")}
    if status.get("status") not in {"completed", "built"}:
        raise ValueError(f"Cannot draw an incomplete model: {case_dir}")
    source = case_dir / "numbering.csv"
    nodes, elements = read_geometry(source)
    suffix = "bflp" if brace == "bflp" else "single_diagonal"
    paths = plot_geometry(nodes, elements, brace, output_root / f"frame_geometry_{suffix}", formats=("png",))
    fixes, ties = read_constraints(source)
    paths.extend(plot_constraints(nodes, elements, fixes, ties, brace,
                                  output_root / f"frame_constraints_{suffix}", source, formats=("png",)))
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--brace", choices=["brb", "csc", "tsc", "lpsc", "bflp"], default="brb")
    parser.add_argument("--numbering", type=Path, help="指定 numbering.csv；默认查找对应支撑的已有输出")
    parser.add_argument("--output", type=Path, help="输出文件名前缀，默认 figures/frame_支撑类型")
    parser.add_argument("--font-size", type=float, default=8, help="编号字号，默认 8")
    parser.add_argument("--dpi", type=int, default=180, help="PNG 分辨率，默认 180")
    args = parser.parse_args()
    if args.font_size <= 0 or args.dpi <= 0:
        parser.error("字号和 DPI 必须大于 0")
    try:
        numbering = args.numbering.resolve() if args.numbering else find_numbering(args.brace)
        nodes, elements = read_geometry(numbering)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Reading: {numbering}")
    output = args.output or MODEL_DIR / "figures" / f"frame_{args.brace}"
    for path in plot_geometry(nodes, elements, args.brace, output.resolve(), args.font_size, args.dpi):
        print(f"Saved: {path}")
    print(f"Nodes: {len(nodes)}; elements: {len(elements)}")


if __name__ == "__main__":
    from toolkit import configure_console
    configure_console()
    main()
