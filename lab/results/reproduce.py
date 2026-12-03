"""Re-run Lab 19 checks and generate evidence from the current student code.

Usage from repo root: .venv/bin/python lab/results/reproduce.py
Each run replaces evidence logs; temporary warehouses are removed afterwards.
"""
import json, subprocess, sys, tempfile, shutil
from pathlib import Path
root=Path(__file__).resolve().parents[2]
import os
os.chdir(root)
out=root/'lab/results'
cases=[('frozen.txt',['lab/tools/check_frozen.py']),('smoke.txt',['lab/src/template.py']),('pytest-core.txt',['lab/tools/test_lab.py','lab/tests/autograder','-q','-m','not stretch']),('pytest-edge.txt',['lab/tools/test_lab.py','lab/tests/test_edge_cases.py','lab/tests/test_frozen.py','-q']),('pytest-stretch.txt',['lab/tools/test_lab.py','lab/tests/autograder','-q','-m','stretch']),('pytest-all.txt',['lab/tools/test_lab.py','lab/tests','-q'])]
for filename,args in cases:
    result=subprocess.run([sys.executable,*args],capture_output=True,text=True)
    (out/filename).write_text(result.stdout+result.stderr,encoding='utf-8')
    print(filename, 'exit=',result.returncode, (result.stdout+result.stderr).strip().splitlines()[-1])
    if result.returncode: sys.exit(result.returncode)
sys.path.insert(0,str(root/'lab/src')); import template as lab
with tempfile.TemporaryDirectory(prefix='lab19_evidence_') as tmp:
    base=Path(tmp)
    observations={key:fn(base/key) for key,fn in [('m1',lab.run_time_travel_proof),('m2',lab.run_direct_vs_catalog_drill),('m3',lab.run_delete_but_still_there_drill),('m5',lab.run_partition_pruning_drill),('s1',lab.run_v2_to_v3_upgrade_drill)]}
    observations['m4']=lab.run_hash_keyed_reembed_drill()
    shutil.copyfile(observations['m1']['manifest_path'],out/'run_manifest.json')
    # Store a portable reference to the byte-identical copy, not a deleted temporary path.
    observations['m1']['manifest_path']='lab/results/run_manifest.json'
    (out/'observations.json').write_text(json.dumps(observations,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
# Additional functional audit of student code, independent of the fixed corpus counts.
e=lab.DeterministicMrlEmbedder(); chunks=[{'chunk_id':'A','text':'same'},{'chunk_id':'B','text':'same'}]
old=lab.reembed_incremental(chunks,[],e,'model-a',64)
assert len(old)==1 and e.call_count==1
before=json.dumps(old,sort_keys=True)
e.reset_counter(); same=lab.reembed_incremental(chunks,old,e,'model-a',64)
assert e.call_count==0 and same==old and json.dumps(old,sort_keys=True)==before
changed=lab.reembed_incremental([{'chunk_id':'A','text':'changed'}],old,e,'model-a',64)
assert len(changed)==2 and e.call_count==1 and len(old)==1
calls=e.call_count; other=lab.reembed_incremental(chunks,old,e,'model-b',64)
assert len(other)==2 and e.call_count==calls+1
assert lab.reembed_incremental([],old,e,'model-a',64)==old
v=lab.build_run_manifest('custom','test.table','42',dimension='128')
assert v['table']=='test.table' and type(v['snapshot_id']) is int and type(v['dimension']) is int
(out/'audit-functional.txt').write_text('PASS: duplicate content embedded once within a batch\nPASS: unchanged rerun makes zero embed calls\nPASS: changed content adds one vector, preserves input\nPASS: changed model creates a separate key\nPASS: empty batch preserves previous embeddings\nPASS: manifest uses table and integer snapshot/dimension\n',encoding='utf-8')
print(json.dumps(observations,ensure_ascii=False,indent=2))

# Tie the logs to the exact source bytes without inventing a submission commit.
import hashlib, platform
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy, pytest
files = [root/'lab/src/template.py', Path(__file__).resolve()]
files += [p for p in sorted(out.iterdir()) if p.suffix in {'.txt', '.json'} and p.name != 'audit-provenance.json']
provenance = {
    'checked_at': datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).isoformat(),
    'base_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
    'state': 'working tree; no submission commit created by this script',
    'python': platform.python_version(), 'platform': platform.platform(),
    'numpy': numpy.__version__, 'pytest': pytest.__version__,
    'sha256': {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
}
(out/'audit-provenance.json').write_text(json.dumps(provenance, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
