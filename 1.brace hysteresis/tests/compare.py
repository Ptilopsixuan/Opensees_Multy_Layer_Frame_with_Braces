"""Run the BFLP Series/explicit comparison and save it under the model's output."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import shutil
import subprocess

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / '1.brace hysteresis'
OUT = MODEL / 'output/bflp_formulation_comparison'
CURRENT = MODEL / 'TCL'
EXE = ROOT / 'OpenSeesChuckv2.exe'


def run(formulation):
    model = OUT / formulation
    tcl = model / 'TCL'
    shutil.copytree(CURRENT, tcl, dirs_exist_ok=True)
    (model/'output/bflp/status.csv').unlink(missing_ok=True)
    # Both formulations use identical step limits, algorithm order and tolerance.
    for name in ['4.analysis.tcl', 'function.tcl']:
        path = tcl / name
        source = path.read_text(encoding='utf-8')
        condition = 'if {$braceType eq "bflp" && $bflpFormulation eq "explicit"}'
        if condition not in source:
            raise RuntimeError(f'Cannot apply common solver settings to {path}')
        source = source.replace(condition,
                                'if {$braceType eq "bflp"}')
        if name == 'function.tcl':
            # Compare work with the same small-strain axial projection.
            source = source.replace('return [trussDeformation $ni $nj $length]', '''return [expr {
        ([nodeDisp $nj 1]-[nodeDisp $ni 1])*([nodeCoord $nj 1]-[nodeCoord $ni 1])/$length+
        ([nodeDisp $nj 2]-[nodeDisp $ni 2])*([nodeCoord $nj 2]-[nodeCoord $ni 2])/$length}]''')
        path.write_text(source, encoding='utf-8')
    with (model / 'opensees.log').open('w', encoding='utf-8') as log:
        result = subprocess.run([str(EXE), str(tcl/'4.analysis.tcl'), 'bflp', '700000',
                                 str(model/'output'), formulation], cwd=ROOT, stdout=log,
                                stderr=subprocess.STDOUT, timeout=60)
    case = model/'output/bflp'
    with (case/'status.csv').open(newline='') as stream:
        status = {r['key']:r['value'] for r in csv.DictReader(stream)}
    if result.returncode or status.get('status') != 'completed':
        raise RuntimeError(f'{formulation}: incomplete; see {model / "opensees.log"}')
    print(formulation, status, flush=True)
    return case


def load(case, filename):
    return np.genfromtxt(case/filename, delimiter=',', names=True)


def bounds(data):
    indices = [0]
    u = data['story_displacement_mm']
    for drift in [.005, .01, .015, .02, .025, .03]:
        for target in [5490*drift, -5490*drift, 0]:
            hits = np.flatnonzero((np.arange(len(u)) > indices[-1]) & (abs(u-target)<1e-7))
            if not len(hits):
                raise AssertionError(f'Missing target {target}')
            indices.append(int(hits[0]))
    assert indices[-1] == len(u)-1
    return indices


def metrics(case):
    data=load(case,'bflp_combined_hysteresis.csv')
    individual=load(case,'brace_individual_response.csv')
    result={'horizontal_positive_peak_kN':float(data['projected_resistance_N'].max()/1000),
            'horizontal_negative_peak_magnitude_kN':float(-data['projected_resistance_N'].min()/1000),
            'horizontal_loop_integral_kJ':float(np.trapezoid(data['projected_resistance_N'],data['story_displacement_mm'])/1e6)}
    axial_work=0
    for tag in [3002,3005]:
        rows=individual[individual['brace_tag']==tag]
        result[f'brace_{tag}_tension_peak_kN']=float(rows['brace_force_N'].max()/1000)
        result[f'brace_{tag}_compression_peak_magnitude_kN']=float(-rows['brace_force_N'].min()/1000)
        axial_work+=np.trapezoid(rows['brace_force_N'],rows['brace_deformation_mm'])/1e6
    result['sum_axial_work_kJ']=float(axial_work)
    return data,individual,result


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        new_future=pool.submit(run,'explicit')
        old_future=pool.submit(run,'series')
        new_case,old_case=new_future.result(),old_future.result()
    new,new_ind,new_metrics=metrics(new_case)
    old,old_ind,old_metrics=metrics(old_case)
    bn,bo=bounds(new),bounds(old)
    interpolated=[]
    for j in range(18):
        nn=new[bn[j]:bn[j+1]+1]; oo=old[bo[j]:bo[j+1]+1]
        x=np.linspace(nn['story_displacement_mm'][0],nn['story_displacement_mm'][-1],1001)
        values=[]
        for rows in [nn,oo]:
            order=np.argsort(rows['story_displacement_mm'])
            values.append(np.interp(x,rows['story_displacement_mm'][order],rows['projected_resistance_N'][order]))
        interpolated.append((x,values[0],values[1]))
    diffs=np.concatenate([n-o for _,n,o in interpolated])
    peak=max(abs(old['projected_resistance_N']))
    error={'maximum_force_difference_kN':float(max(abs(diffs))/1000),
           'maximum_force_difference_percent_of_old_peak':float(max(abs(diffs))/peak*100),
           'rms_force_difference_kN':float(np.sqrt(np.mean(diffs**2))/1000),
           'rms_force_difference_percent_of_old_peak':float(np.sqrt(np.mean(diffs**2))/peak*100)}
    rows=[]
    for name in old_metrics:
        old_value,new_value=old_metrics[name],new_metrics[name]
        rows.append({'metric':name,'old_series':old_value,'new_explicit':new_value,
                     'change_percent':(new_value/old_value-1)*100})
    with (OUT/'metrics.csv').open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader();writer.writerows(rows)
    summary={'conditions':{'Fy_N':700000,'drift_levels_percent':[.5,1,1.5,2,2.5,3],
                          'maximum_step_mm':.25,'minimum_step_mm':.0025,'NormDispIncr_tolerance':1e-7,
                          'algorithms':['NewtonLineSearch','Newton','KrylovNewton'],
                          'penalty_factor':10000,'regularization_factor':10000,
                          'comparison_axial_deformation':'initial-axis projection in both models'},
             'metrics':rows,'curve_error':error}
    (OUT/'comparison.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    for row in rows: print(row)
    print(error)
    plt.rcParams.update({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':10})
    fig,axes=plt.subplots(1,2,figsize=(11,4.5),layout='constrained')
    for data,label,color,style in [(old,'原 Series','#df8334','-'),(new,'新显式网络','#246ba0','--')]:
        axes[0].plot(data['story_displacement_mm'],data['projected_resistance_N']/1000,
                     color=color,ls=style,lw=1.15,label=label)
    axes[0].set(xlabel='层间水平位移（mm）',ylabel='双撑合成水平力（kN）',title='相同参数、0.25 mm 最大步长')
    axes[0].legend()
    for j,(x,n,o) in enumerate(interpolated):
        axes[1].plot(x,(n-o)/1000,lw=.8,color=plt.cm.viridis((j//3)/6),alpha=.9)
    axes[1].set(xlabel='层间水平位移（mm）',ylabel='新方法 − 原方法（kN）',title='按每个加载段对齐后的力差')
    for ax in axes: ax.grid(alpha=.2)
    fig.savefig(OUT/'hysteresis_comparison.png',dpi=180)
    plt.close(fig)
    notes='''# BFLP 显式网络与原 Series 的同工况对比

从项目根目录运行 `python "1.brace hysteresis/tests/compare.py"` 可复现本目录结果。脚本直接使用正式 Tcl 代码的 `series` 与 `explicit` 模式，不依赖历史诊断目录。生产模型和既有默认算例结果不被修改。

对比使用当前 Tcl 源文件的独立副本，统一最大步长 0.25 mm、最小步长 0.0025 mm、算法顺序 NewtonLineSearch/Newton/KrylovNewton 与 NormDispIncr 1e-7。材料参数保持不变，Fy=700 kN，原有 10000 系数，完成 ±0.5%～±3% 单次分级循环。两种方法各自允许失败缩步，因此按每个单调加载段的层间位移插值对齐，不按行号相减。

两种方法的轴向变形均取实际端点位移在初始轴线上的投影，避免原 Series 后处理使用几何长度增量造成定义差异。此项仅改变本目录副本的输出计算，不改变求解。`horizontal_loop_integral_kJ` 为 ∫H du，`sum_axial_work_kJ` 为两根支撑 ∑∫F dΔ；后者是累计轴向功，包含终态储能，不能全部解释为纯耗散能。

`explicit/`、`series/` 分别保存实际运行的 Tcl 副本、日志及响应。`metrics.csv` 与 `comparison.json` 保存指标和误差，`hysteresis_comparison.png` 展示叠加曲线及逐加载段差值。重新运行脚本会更新本目录结果。此处结论仅针对当前单层循环，不代表多层地震时程差异。
'''
    (OUT/'README.md').write_text(notes,encoding='utf-8')
    print(f'Saved comparison: {OUT}')


if __name__=='__main__': main()
