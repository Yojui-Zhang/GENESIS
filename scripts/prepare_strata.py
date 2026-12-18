"""Training setup for the exact downloaded text GGUF and Strata 0.1.79."""
from pathlib import Path
import json
import subprocess
import sys

root=Path('workspace/strata').resolve()
sys.path.insert(0,str(root/'control'))
from strata_control.qwen4_family import write_uniform_profile

source=Path('models/qwen4-35b-a3b-uncensored/qwen4-35b-a3b-uncensored-NU-IQ2_XS.gguf').resolve()
trunk=root/'trunk40.gguf'
pack=root/'pack'
profile=root/'profile.bin'
write_uniform_profile(profile)
args=['--pack',str(pack),'--native',str(trunk),'--native-dense-gguf',str(trunk),
      '--ple-gguf',str(source),'--expert-profile',str(profile),'--expert-cache','auto',
      '--prefill','256','--vram-reserve-mib','1024','--max-context','4096','--kv','fp16','--spec','2']
config=dict(exe=str(Path('scripts/strata_engine.sh').resolve()),cwd=str(Path.cwd()),
            arch='qwen4exp_q4_lite',args=args,tokenizer=str(pack/'tokenizer'),
            model_name='genesis-q4-uncensored-iq2-xs',effort='off')
if '--convert' in sys.argv:
    for tool,options in [('qwen4_split_gguf.py',['--gguf',source,'--out',trunk]),
                         ('iq_pack.py',['--gguf',trunk,'--out',pack,'--compat-bf16'])]:
        subprocess.run([sys.executable,root/'control/tools'/tool,*options],check=True)
(root/'server.json').write_text(json.dumps(config,indent=2))
if '--probe' in sys.argv:
    subprocess.run([config['exe'],*args,'--tokens','1,2,3','--max-new','4'],check=True)
