"""Compare BFLP Series and explicit models using the same numerical settings."""
import argparse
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

from plot_brace_hysteresis import frame_height_mm

# Resolve from the script location, independently of the launch directory.
MODEL = Path(__file__).resolve().parents[1]
ROOT = MODEL.parent
OUTPUT_ROOT = MODEL / 'output'
CURRENT = MODEL / 'TCL'
EXE = ROOT / 'OpenSeesChuckv2.exe'


def run(formulation, comparison_dir, yield_force, opensees):
    model = comparison_dir / formulation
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
        result = subprocess.run([str(opensees), str(tcl/'4.analysis.tcl'), 'bflp', str(yield_force),
                                 str(model/'output'), formulation], cwd=ROOT, stdout=log,
                                stderr=subprocess.STDOUT, timeout=60)
    case = model/'output/bflp'
    status = {}
    if (case/'status.csv').is_file():
        with (case/'status.csv').open(newline='', encoding='utf-8') as stream:
            status = {r['key']:r['value'] for r in csv.DictReader(stream)}
    if result.returncode or status.get('status') != 'completed':
        raise RuntimeError(f'{formulation}: incomplete; see {model / "opensees.log"}')
    print(f'BFLP {formulation}: completed ({status["accepted_steps"]} accepted steps)', flush=True)
    return case


def load(case, filename):
    return np.genfromtxt(case/filename, delimiter=',', names=True)


def bounds(data, targets):
    indices = [0]
    u = data['story_displacement_mm']
    for target in targets:
        hits = np.flatnonzero((np.arange(len(u)) > indices[-1]) & (abs(u-target)<1e-7))
        if not len(hits):
            raise RuntimeError(f'Missing loading target {target}')
        indices.append(int(hits[0]))
    if indices[-1] != len(u)-1:
        raise RuntimeError('Comparison did not reach the final loading target')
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


def compare_methods(output_root=OUTPUT_ROOT, yield_force=700e3, opensees=EXE):
    output_root = Path(output_root).resolve()
    opensees = Path(opensees).resolve()
    comparison_dir = output_root / 'bflp' / 'formulation_comparison'
    comparison_dir.mkdir(parents=True, exist_ok=True)
    print('Comparing BFLP Series and explicit formulations...', flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        new_future=pool.submit(run,'explicit',comparison_dir,yield_force,opensees)
        old_future=pool.submit(run,'series',comparison_dir,yield_force,opensees)
        new_case,old_case=new_future.result(),old_future.result()
    new,_,new_metrics=metrics(new_case)
    old,_,old_metrics=metrics(old_case)
    height = frame_height_mm(new_case)
    if height != frame_height_mm(old_case):
        raise RuntimeError('BFLP formulations used different frame heights')
    targets = np.atleast_1d(np.loadtxt(new_case/'loading_targets.csv', delimiter=',', skiprows=1))
    old_targets = np.atleast_1d(np.loadtxt(old_case/'loading_targets.csv', delimiter=',', skiprows=1))
    if not np.array_equal(targets, old_targets):
        raise RuntimeError('BFLP formulations used different loading targets')
    bn,bo=bounds(new,targets),bounds(old,targets)
    interpolated=[]
    for j in range(len(targets)):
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
    with (comparison_dir/'metrics.csv').open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader();writer.writerows(rows)
    summary={'conditions':{'Fy_N':yield_force,'loading_targets_mm':targets.tolist(),
                          'maximum_step_mm':.25,'minimum_step_mm':.0025,'NormDispIncr_tolerance':1e-7,
                          'algorithms':['NewtonLineSearch','Newton','KrylovNewton'],
                          'penalty_factor':10000,'regularization_factor':10000,
                          'comparison_axial_deformation':'initial-axis projection in both models'},
             'metrics':rows,'curve_error':error}
    (comparison_dir/'comparison.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(f'BFLP maximum force difference: {error["maximum_force_difference_kN"]:.3f} kN', flush=True)
    plt.rcParams.update({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':10})
    fig,axes=plt.subplots(1,2,figsize=(11,4.5),layout='constrained')
    for data,label,color,style in [(old,'原 Series','#df8334','-'),(new,'新显式网络','#246ba0','--')]:
        axes[0].plot(data['story_displacement_mm']/height*100,data['projected_resistance_N']/1000,
                     color=color,ls=style,lw=1.15,label=label)
    axes[0].set(xlabel='层间位移角（%）',ylabel='双撑合成水平力（kN）',title='相同参数、0.25 mm 最大步长')
    axes[0].legend()
    for j,(x,n,o) in enumerate(interpolated):
        axes[1].plot(x/height*100,(n-o)/1000,lw=.8,color=plt.cm.viridis(j/max(1,len(interpolated)-1)),alpha=.9)
    axes[1].set(xlabel='层间位移角（%）',ylabel='新方法 − 原方法（kN）',title='按每个加载段对齐后的力差')
    for ax in axes: ax.grid(alpha=.2)
    figure_path = output_root/'bflp_formulation_comparison.png'
    fig.savefig(figure_path,dpi=180)
    plt.close(fig)
    return figure_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-root', type=Path, default=OUTPUT_ROOT)
    parser.add_argument('--yield-force', type=float, default=700e3)
    parser.add_argument('--opensees', type=Path, default=EXE)
    args = parser.parse_args()
    if not 0 < args.yield_force < float('inf'):
        parser.error('--yield-force must be finite and positive')
    if not args.opensees.is_file():
        parser.error(f'OpenSees executable not found: {args.opensees}')
    print(f'Saved: {compare_methods(args.output_root, args.yield_force, args.opensees)}')


if __name__=='__main__': main()
