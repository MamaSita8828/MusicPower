import json
import os
from pathlib import Path
import subprocess
import sys

from experiments.magc.calibration.search import calibrate
from experiments.magc.calibration.synthetic import synthetic_dataset
from experiments.magc.replay import canonical, run_all
from test_magc_calibration_data import dataset


def test_supported_synthetic_calibration_validates_and_yields_frozen_d():
    raw=synthetic_dataset()
    result=calibrate(raw)
    assert result.report['status']=='VALIDATED'
    assert not result.report['fallback']['global_zero']
    assert any(v!=0 for v in result.report['chosen_offsets'].values())
    assert len(result.report['calibration_A']['candidates'])==81
    assert all(s['n_A']==10 and s['n_B']==10 for s in result.report['support'].values())
    rows=raw['recordings'][0]['events']
    first=run_all(rows,offsets=result.offsets)
    second=run_all(rows,offsets=result.offsets)
    assert canonical(first)==canonical(second)
    assert first['A']==run_all(rows)['A']
    assert first['B']==run_all(rows)['B']
    assert first['C']==run_all(rows)['C']


def test_cli_separate_processes_identical_report_offsets_and_d_logs(tmp_path):
    source=tmp_path/'input.json'; source.write_bytes(canonical(dataset()))
    output=[]
    for i in range(2):
        target=tmp_path/str(i)
        p=subprocess.run([sys.executable,'-B','-m','experiments.magc.calibration',
                          str(source),'--output',str(target)],capture_output=True,text=True)
        assert p.returncode==0,p.stderr
        output.append({f.name:f.read_bytes() for f in target.iterdir()})
    assert output[0]==output[1]
    assert len([n for n in output[0] if n.startswith('D-')])==3
    report=json.loads(output[0]['report.json'])
    assert report['fallback']['global_zero']


def test_cli_corrupt_b_writes_no_partial_report(tmp_path):
    raw=dataset();raw['recordings'][2]['events'][1]['label']='BROKEN'
    source=tmp_path/'bad.json';source.write_bytes(canonical(raw));target=tmp_path/'out'
    p=subprocess.run([sys.executable,'-B','-m','experiments.magc.calibration',
                      str(source),'--output',str(target)],capture_output=True,text=True)
    assert p.returncode==2
    assert not target.exists()


def test_all_candidates_screened_out_is_global_zero_not_unreported_failure():
    raw=dataset(); rec=raw['recordings'][0]
    # Insert an explicit late timer before final stop, after last observation 1.74.
    rec['events'][-1]['r']=1.99
    result=calibrate(raw)
    assert result.report['calibration_A']['selected'] is None
    assert result.report['fallback']['global_zero']
    assert 'A_NO_ELIGIBLE_CANDIDATE' in result.report['fallback']['reasons']
