"""绘制当前 Tcl 模型的 fix、equalDOF 及梁端转动弹簧。

默认只新建模型并导出编号，不加载地震、不进行重力或时程分析，也不读写已有算例。
    python "2.multy-layer model/PY/toolkit/ploter/plot_frame_constraints.py"
    python "2.multy-layer model/PY/toolkit/ploter/plot_frame_constraints.py" --brace bflp
也可用 --numbering 指定已有的 numbering.csv（此时以该文件的状态为准）。
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from toolkit.ploter.plot_frame_geometry import MODEL_DIR, Element, Node, read_geometry


DOFS = ("UX", "UY", "UZ", "RX", "RY", "RZ")
INK, STRUCTURE = "#243346", "#8b929c"
TIE, SPRING = "#c5760b", "#8050a5"
STYLES = {
    "base": ("^", "#274c77"),
    "plane": ("s", "#ba4149"),
    "middle": ("D", "#168575"),
    "support": ("v", "#287cba"),
}
ROLE_GROUP = {
    "base": "base", "gravity-base": "base",
    "lateral-floor": "plane", "gravity-floor": "plane",
    "gravity-beam-joint": "plane", "beam-middle": "middle",
    "gravity-beam-support": "support",
}
BUILD_SCRIPT = r"""
set scriptDir $env(FRAME_CONSTRAINT_TCL_DIR)
set outputDir $env(FRAME_CONSTRAINT_OUTPUT_DIR)
set braceType $env(FRAME_CONSTRAINT_BRACE)
source [file join $scriptDir function.tcl]
source [file join $scriptDir 0.parameters.tcl]
set numberingFile [open [file join $outputDir numbering.csv] w]
csvRow $numberingFile {category tag owner role details}
array set usedTags {}
set failed [catch {
    validateParameters
    wipe
    model BasicBuilder -ndm 3 -ndf 6
    source [file join $scriptDir 1.node.tcl]
    source [file join $scriptDir 2.element.tcl]
    source [file join $scriptDir 4.brace.tcl]
    # Geometry-only export also includes cores deferred by staged construction.
    foreach core $deferredBraces {addBraceCore {*}$core before_gravity}
    writeBraceInfo
    puts "CONSTRAINT_SNAPSHOT_OK [llength [getNodeTags]] [llength [getEleTags]]"
} message]
close $numberingFile
if {$failed} {puts stderr $message; exit 1}
wipe
exit 0
"""


@dataclass(frozen=True)
class Fix:
    node: int
    story: int
    role: str
    flags: tuple[int, ...]


@dataclass(frozen=True)
class Tie:
    master: int
    slave: int
    story: int
    dofs: tuple[int, ...]


def build_snapshot(brace: str, opensees: Path, destination: Path) -> None:
    """在独立临时目录执行当前建模源文件，成功后保存可核对的完整编号清单。"""
    with tempfile.TemporaryDirectory(prefix="frame-constraints-") as folder:
        temporary = Path(folder)
        script = temporary / "snapshot.tcl"
        script.write_text(BUILD_SCRIPT, encoding="utf-8")
        env = os.environ.copy()
        env.update(FRAME_CONSTRAINT_TCL_DIR=str(MODEL_DIR / "TCL"),
                   FRAME_CONSTRAINT_OUTPUT_DIR=folder, FRAME_CONSTRAINT_BRACE=brace)
        result = subprocess.run([str(opensees), str(script)], cwd=MODEL_DIR.parent,
                                env=env, capture_output=True, text=True, errors="replace",
                                timeout=60)
        if result.returncode or "CONSTRAINT_SNAPSHOT_OK" not in result.stdout + result.stderr:
            raise RuntimeError(f"当前模型导出失败：\n{result.stdout}\n{result.stderr}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(temporary / "numbering.csv", destination)


def read_constraints(path: Path) -> tuple[dict[int, Fix], list[Tie]]:
    fixes, ties = {}, []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["role"].startswith("bflp-internal") or "internal=1" in row["details"]:
                continue
            if row["category"] == "fix":
                node = int(row["tag"])
                if node in fixes:
                    raise ValueError(f"节点 {node} 有重复 fix，请先核对建模文件")
                flags = tuple(map(int, row["details"].split()))
                if len(flags) != 6 or any(value not in (0, 1) for value in flags):
                    raise ValueError(f"节点 {node} 的 fix 不是六项 0/1 标志")
                fixes[node] = Fix(node, int(row["owner"]), row["role"], flags)
            elif row["category"] == "equalDOF":
                master = re.fullmatch(r"master=(\d+)", row["role"])
                dofs = re.fullmatch(r"dofs=([1-6](?:\s+[1-6])*)", row["details"])
                if master is None or dofs is None:
                    raise ValueError(f"无法读取 equalDOF：{row}")
                ties.append(Tie(int(master[1]), int(row["tag"]), int(row["owner"]),
                                tuple(map(int, dofs[1].split()))))
    return fixes, ties


def validate_diagram(nodes: dict[int, Node], elements: dict[int, Element],
                     fixes: dict[int, Fix], ties: list[Tie]) -> int:
    """详图按本模型的节点角色绘制；结构规则改变时拒绝输出过时示意。"""
    layers = max(node.story for node in nodes.values())
    expected_ties = set()
    joint_pairs = set()
    for story in range(1, layers + 1):
        n = 10000 + 100 * story
        left, right = (n + 101, n + 104) if story < layers else (n + 3, n + 6)
        expected_ties.update({(n + 50, left, (1,)), (n + 50, right, (1,))})
        joint_pairs.update({(n + 50, n + 52), (n + 50, n + 53)})
    roof = 10000 + 100 * layers
    expected_ties.update({(roof + 7, roof + 47, (1, 2, 3, 4, 6)),
                          (roof + 9, roof + 48, (1, 2, 3, 4, 6))})
    actual_ties = {(tie.master, tie.slave, tie.dofs) for tie in ties}
    # Current joints tie every DOF except spring-controlled RY. Older exports
    # fixed the out-of-plane DOFs directly and tied only UX/UZ.
    joint_dofs = next((dofs for dofs in ((1, 2, 3, 4, 6), (1, 3))
                       if actual_ties == expected_ties | {
                           (master, slave, dofs) for master, slave in joint_pairs}), None)
    if joint_dofs is None or len(ties) != len(actual_ties):
        raise ValueError("equalDOF 规则已改变，需要同步更新详图")
    masters = {tie.master for tie in ties}
    if masters & {tie.slave for tie in ties}:
        raise ValueError("出现多级 equalDOF 主从传递")
    for tie in ties:
        if tie.master not in nodes or tie.slave not in nodes:
            raise ValueError("equalDOF 引用了不存在的节点")
        if tie.slave in fixes and any(fixes[tie.slave].flags[dof - 1] for dof in tie.dofs):
            raise ValueError("equalDOF 与从节点的 fix 冲突")
    expected_counts = {"base": 3, "plane": (3 if len(joint_dofs) == 5 else 5) * layers,
                       "middle": layers, "support": 2 * layers}
    groups = Counter()
    for fix in fixes.values():
        if fix.node not in nodes or fix.role not in ROLE_GROUP:
            raise ValueError(f"无法分类的 fix：{fix}")
        group = ROLE_GROUP[fix.role]
        groups[group] += 1
        expected = {"plane": (0, 1, 0, 1, 0, 1), "middle": (0, 1, 0, 0, 0, 0),
                    "support": (0, 1, 1, 1, 0, 1)}
        if group in expected and fix.flags != expected[group]:
            raise ValueError(f"{fix.role} 的 fix 规则已改变，请更新图例")
        if group == "base" and fix.flags[:4] + fix.flags[5:] != (1, 1, 1, 1, 1):
            raise ValueError("柱脚 fix 规则已改变")
    if groups != expected_counts:
        raise ValueError(f"fix 节点分组已改变：{groups}")
    springs = [element for element in elements.values() if "spring" in element.role]
    if len(springs) != 2 * layers + 2:
        raise ValueError("转动弹簧数量已改变，请更新详图")
    return layers


def label(ax, x, y, text, dx=0, dy=0, **kwargs):
    return ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points",
                       fontsize=10, color=INK, ha="center", va="center",
                       bbox=dict(facecolor="white", edgecolor="none", alpha=0.92, pad=0.5),
                       zorder=8, **kwargs)


def marker(ax, x, y, group, size=7):
    shape, color = STYLES[group]
    ax.plot(x, y, marker=shape, ms=size, mfc="white", mec=color,
            mew=1.6, linestyle="none", zorder=6)


def arrow(ax, start, end, color=TIE, connection="arc3,rad=0"):
    ax.annotate("", xy=end, xytext=start,
                arrowprops=dict(arrowstyle="-|>", color=color, lw=1.2,
                                linestyle=(0, (4, 3)), connectionstyle=connection),
                zorder=4)


def spring(ax, x1, x2, y, tag):
    span = x2 - x1
    xs = [x1, x1 + span * .18]
    ys = [y, y]
    for i in range(7):
        xs.append(x1 + span * (.22 + i * .09))
        ys.append(y + (2 if i % 2 == 0 else -2))
    xs.extend([x2 - span * .16, x2])
    ys.extend([y, y])
    ax.plot(xs, ys, color=SPRING, lw=1.8)
    ax.text((x1 + x2) / 2, y - 10, str(tag), ha="center", color=SPRING, fontsize=10)


def detail_axes(fig, bounds, title):
    ax = fig.add_axes(bounds, xlim=(0, 100), ylim=(0, 100))
    ax.axis("off")
    ax.text(0, 100, title, fontsize=14, weight="bold", color=INK, va="top")
    return ax


def plot_constraints(nodes, elements, fixes, ties, brace, output, source, dpi=180,
                     fresh_snapshot=False, formats=("png", "svg")):
    layers = validate_diagram(nodes, elements, fixes, ties)
    plt.rcParams.update({"font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
                         "axes.unicode_minus": False, "svg.fonttype": "none"})
    fig = plt.figure(figsize=(23, 16), dpi=dpi, facecolor="white")
    fig.text(.04, .958, "九层框架 · 当前约束总图" if layers == 9 else f"{layers}层框架 · 当前约束总图",
             fontsize=26, weight="bold", color=INK)
    sp = sum(sum(fix.flags) for fix in fixes.values())
    mp = sum(len(tie.dofs) for tie in ties)
    ns = sum("spring" in element.role for element in elements.values())
    fig.text(.04, .928,
             f"{len(fixes)} 个 fix 节点（{sp} 个标量约束）   ·   "
             f"{len(ties)} 条 equalDOF（{mp} 个标量关系）   ·   {ns} 个 RY 转动弹簧",
             fontsize=13, color=INK)
    fig.text(.04, .900, f"X–Z 立面，Y 为面外方向  |  斜撑示例：{brace.upper()}  |  "
             "五类支撑使用相同的边界及 equalDOF 规则", fontsize=11, color="#586577")

    # 总图用真实坐标绘制；节点只标出有 fix、equalDOF 或转动弹簧的对象。
    ax = fig.add_axes([.045, .155, .455, .705])
    width = nodes[10104].x / 1000
    height = max(node.z for node in nodes.values()) / 1000
    ax.set(xlim=(-.38 * width, 2.88 * width), ylim=(-2, height + 2.7))
    ax.axis("off")
    ax.text(0, height + 2.5, "01 / 全楼约束位置与节点号", color=INK, fontsize=14,
            weight="bold", ha="left")
    ax.text(0, height + 1.65, "橙色虚线：各层 50 → 左右柱，仅 UX 等置", color=TIE, fontsize=10)
    for element in elements.values():
        a, b = nodes[element.node_i], nodes[element.node_j]
        if "spring" in element.role:
            ax.plot(a.x / 1000, a.z / 1000, "o", ms=13, mfc="none", mec=SPRING,
                    mew=1.4, zorder=4)
        else:
            ax.plot([a.x / 1000, b.x / 1000], [a.z / 1000, b.z / 1000],
                    color="#c1c7ce" if element.role in {"brace-A", "brace-B"} else STRUCTURE,
                    lw=.85 if "brace" in element.role else 1.25, zorder=1)
    for story in range(1, layers + 1):
        n = 10000 + 100 * story
        gravity = nodes[n + 50]
        z = gravity.z / 1000
        ax.text(-.32 * width, z, "屋面" if story == layers else f"{story} 层",
                fontsize=11, color=INK, ha="right", va="center")
        for tie in ties:
            if tie.master == n + 50 and tie.dofs == (1,):
                slave = nodes[tie.slave]
                # 两条等 UX 关系分两条虚线路径，箭头指向从节点。
                lift = .95 if slave.x == 0 else .55
                route = [(gravity.x / 1000, z), (gravity.x / 1000, z + lift),
                         (slave.x / 1000, z + lift)]
                ax.plot([p[0] for p in route], [p[1] for p in route], color=TIE,
                        lw=.9, ls=(0, (4, 3)), zorder=2)
                arrow(ax, route[-1], (slave.x / 1000, z + .08))
        ax.plot(gravity.x / 1000, z, "*", ms=9, mfc="white", mec=TIE, mew=1.2, zorder=7)
        label(ax, gravity.x / 1000, z, f"{n + 50}\n{n + 52} / {n + 53}", dy=-21)
        for order in (8, 51, 54):
            node = nodes[n + order]
            label(ax, node.x / 1000, z, str(n + order), dy=-14)
        floor_nodes = [tie.slave for tie in ties if tie.master == n + 50 and tie.dofs == (1,)]
        for tag in floor_nodes:
            node = nodes[tag]
            label(ax, node.x / 1000, z, str(tag), dx=-24 if node.x == 0 else 24, dy=-5)
    for fix in fixes.values():
        node = nodes[fix.node]
        marker(ax, node.x / 1000, node.z / 1000, ROLE_GROUP[fix.role])
    for tag in (10101, 10104, 10149):
        node = nodes[tag]
        label(ax, node.x / 1000, 0, str(tag), dy=-20)
    ax.text(.5 * width, -1.75, "抗侧框架", ha="center", fontsize=12, color=INK)
    ax.text(2 * width, -1.75, "重力框架", ha="center", fontsize=12, color=INK)
    # 坐标方向。
    arrow(ax, (-.2 * width, -.6), (-.02 * width, -.6), color=INK)
    arrow(ax, (-.2 * width, -.6), (-.2 * width, 1.3), color=INK)
    ax.text(-.01 * width, -.6, "X", color=INK, va="center")
    ax.text(-.2 * width, 1.45, "Z", color=INK, ha="center")

    # fix 类型直接从已执行模型的清单生成，柱脚转动开关亦反映当前值。
    table = detail_axes(fig, [.535, .670, .43, .194], "fix 图例 / 六自由度顺序：UX  UY  UZ  RX  RY  RZ")
    table.text(0, 80, "符号与节点位置", fontsize=11, color=INK)
    table.text(53, 80, "fix 标志（1=固定，0=未直接固定）", fontsize=11, color=INK)
    table.plot([0, 100], [74, 74], color="#cbd2d9", lw=.8)
    rows = [("base", "A  柱脚", 60), ("plane", "B  楼面柱及平面约束节点", 41),
            ("middle", "C  抗侧梁跨中 08", 22), ("support", "D  重力梁外端 51 / 54", 3)]
    for group, name, y in rows:
        members = [fix for fix in fixes.values() if ROLE_GROUP[fix.role] == group]
        marker(table, 1, y, group, 8)
        table.text(5, y, f"{name}（{len(members)}节点）", fontsize=11, color=INK, va="center")
        patterns = sorted({fix.flags for fix in members})
        table.text(56, y, " / ".join(" ".join(map(str, flags)) for flags in patterns),
                   fontsize=12, family="DejaVu Sans Mono", color=INK, va="center")

    grav = detail_axes(fig, [.535, .352, .43, .277], "02 / 重力梁接头 · 每层相同（以第1层为例）")
    grav.text(0, 86, "50、52、53 实际同坐标；下图展开节点以显示主从与弹簧", fontsize=11, color=INK)
    gy = 52
    grav.plot([50, 50], [24, 73], color=STRUCTURE, lw=2)
    grav.plot([5, 30], [gy, gy], color=STRUCTURE, lw=2)
    grav.plot([70, 95], [gy, gy], color=STRUCTURE, lw=2)
    spring(grav, 30, 50, gy, 20153)
    spring(grav, 50, 70, gy, 20154)
    for x, tag, group in [(5, 10151, "support"), (30, 10152, "plane"),
                           (50, 10150, "plane"), (70, 10153, "plane"), (95, 10154, "support")]:
        if tag in fixes:
            marker(grav, x, gy, group, 9)
        else:
            grav.plot(x, gy, "o", ms=8, mfc="white", mec=TIE, mew=1.5, zorder=6)
        label(grav, x, 31, str(tag))
    grav.plot(50, gy, "*", ms=9, mfc="white", mec=TIE, mew=1.3, zorder=7)
    arrow(grav, (49, 57), (31, 57), connection="arc3,rad=.7")
    arrow(grav, (51, 57), (69, 57), connection="arc3,rad=-.7")
    joint_dofs = next(tie.dofs for tie in ties if tie.master == 10150 and tie.slave == 10152)
    joint_label = "、".join(DOFS[dof - 1] for dof in joint_dofs)
    grav.text(39, 73, joint_label, color=TIE, fontsize=9, ha="center", rotation=15)
    grav.text(61, 73, joint_label, color=TIE, fontsize=9, ha="center", rotation=-15)
    grav.text(50, 19, "主节点", fontsize=10, color=TIE, ha="center")
    grav.text(0, 8, "equalDOF 10150 → 10152 / 10153：" + "、".join(map(str, joint_dofs)) +
              "；RY 由弹簧连接。",
              color=INK, fontsize=10.5)
    grav.text(0, 0, "外端 51 / 54 的 UZ=0；楼面左右抗侧柱仅 UX 等于 50，UZ 不互绑。",
              color=INK, fontsize=10.5)

    roof = detail_axes(fig, [.535, .105, .43, .205], "03 / 屋面梁端 · 两组重合节点与 RY 弹簧")
    n = 10000 + 100 * layers
    e = 20000 + 100 * layers
    for x1, x2, master, slave, tag in [(7, 38, n + 7, n + 47, e + 47),
                                      (62, 93, n + 9, n + 48, e + 48)]:
        spring(roof, x1, x2, 49, tag)
        for x, node in [(x1, master), (x2, slave)]:
            roof.plot(x, 49, "o", ms=7, mfc="white", mec=SPRING, mew=1.5, zorder=5)
            label(roof, x, 25, str(node))
        arrow(roof, (x1, 55), (x2, 55), connection="arc3,rad=-.4")
        roof.text((x1 + x2) / 2, 76, "1、2、3、4、6 等置", fontsize=11, color=TIE, ha="center")
    roof.text(0, 6, f"箭头：{n+7}→{n+47}，{n+9}→{n+48}；RY 不等置，由弹簧（dir 5）控制。",
              fontsize=10.5, color=INK)
    roof.text(0, -5, f"屋面 {n+3} / {n+6} 仍采用 B；跨中 {n+8} 采用 C。",
              fontsize=10.5, color=INK)

    legend = [Line2D([], [], color=TIE, ls="--", marker=">", markersize=5,
                     label="equalDOF：主 → 从（虚线不是构件）"),
              Line2D([], [], color=SPRING, marker="o", mfc="white", ls="none",
                     label="RY 转动弹簧：具有刚度，不属于 fix / equalDOF")]
    fig.legend(handles=legend, loc="lower left", bbox_to_anchor=(.04, .062),
               frameon=False, ncol=2, fontsize=11, columnspacing=3)
    base_lateral = fixes[10101].flags[4]
    base_gravity = fixes[10149].flags[4]
    fig.text(.04, .046, f"当前柱脚：抗侧柱 RY={'固定' if base_lateral else '自由（铰接）'}；"
             f"重力柱 RY={'固定' if base_gravity else '自由（铰接）'}。"
             "未标记的内部节点未直接施加 fix；刚性段用梁柱刚度模拟。",
             fontsize=11, color=INK)
    fig.text(.04, .026, "自由度：1 UX · 2 UY · 3 UZ · 4 RX · 5 RY · 6 RZ。"
             "0 仅指未直接 fix，仍可能参与 equalDOF 或弹簧。约束处理器：Plain。",
             fontsize=10, color="#586577")
    fig.text(.04, .010, f"来源：{source.name}（当前 Tcl 新建快照）" if fresh_snapshot
             else f"来源：{source}", fontsize=9, color="#586577")
    output.parent.mkdir(parents=True, exist_ok=True)
    paths = [output.with_suffix("." + suffix) for suffix in formats]
    for path in paths:
        fig.savefig(path, dpi=dpi, facecolor="white")
    plt.close(fig)
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--brace", choices=("brb", "csc", "tsc", "lpsc", "bflp"), default="brb")
    parser.add_argument("--numbering", type=Path, help="使用已有清单；默认新建当前 Tcl 模型导出")
    parser.add_argument("--output", type=Path, help="输出前缀；默认 figures/frame_constraints_支撑类型")
    parser.add_argument("--opensees", type=Path, default=MODEL_DIR.parent / "OpenSeesChuckv2.exe")
    parser.add_argument("--dpi", type=int, default=180)
    args = parser.parse_args()
    if args.dpi <= 0:
        parser.error("DPI 必须大于 0")
    output = (args.output or MODEL_DIR / "figures" / f"frame_constraints_{args.brace}").resolve()
    try:
        source = args.numbering.resolve() if args.numbering else output.with_name(output.name + "_numbering.csv")
        if args.numbering is None:
            build_snapshot(args.brace, args.opensees.resolve(), source)
        nodes, elements = read_geometry(source)
        fixes, ties = read_constraints(source)
        for path in plot_constraints(nodes, elements, fixes, ties, args.brace, output, source,
                                     args.dpi, fresh_snapshot=args.numbering is None):
            print(f"Saved: {path}")
        print(f"Source: {source}")
        print(f"Nodes: {len(nodes)}; elements: {len(elements)}; fix: {len(fixes)}; equalDOF: {len(ties)}")
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        parser.error(str(error))


if __name__ == "__main__":
    from toolkit import configure_console
    configure_console()
    main()
