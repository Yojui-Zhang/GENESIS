"""Build an offline comparison page beside the C++ mesh and view outputs."""
import argparse
from html import escape
import json
from pathlib import Path

from genesis_lite.io import atomic_bytes


def main() -> None:
    parser=argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    root=parser.parse_args().root
    cases=json.loads((root/'results.json').read_text())['cases']
    origins={r['id']:r for r in json.loads(Path('configs/gso_shells.lock.json').read_text())}
    data={}
    for name,case in cases.items():
        if name not in origins:
            raise ValueError('unknown asset')
        data[name]=dict(source=origins[name]['url'],pieces=case['pieces'],euler=case['euler'],runs=[])
        for key,m in case['native'].items():
            path=root/name/key
            if path.resolve().parent!=(root/name).resolve() or not key.isidentifier():
                raise ValueError('invalid model name')
            scores=case['metrics'][key]
            data[name]['runs'].append(dict(key=key,f=round(100*scores['f0.5'],2),
                angle=round(scores['degrees'],1),euler=m.get('obj_euler'),pieces=m.get('obj_pieces'),
                match=m['obj_match']))
    options=''.join(f'<option value="{escape(k)}">{escape(k.replace("_"," "))}</option>' for k in data)
    page="""<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GENESIS · G2 深度重建對照</title>
<style>
body{background:#121921;color:#e5ebf1;margin:4%;font:16px/1.7 system-ui}
header{color:#7ee1c1;letter-spacing:2px}h1{font-size:1.65rem;margin:.3em 0}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px}
article{padding:15px;background:#202c37;border-radius:10px}img{display:block;width:100%;border-radius:5px}
a{color:#8ad8fa}select{padding:9px;border-radius:6px;max-width:100%;font:inherit}
footer,p{color:#b8c8d6}footer{margin-top:2rem}strong{color:#ffba94}
</style><header>GENESIS / G2 · DEPTH V1</header>
<h1>六面深度重建對照</h1>
<label>物件 <select id="asset">OPTIONS</select></label>
<label>視角 <select id="view"><option>0</option><option>1</option><option>2</option><option>3</option></select></label>
<p id="reference"></p><main id="cards"></main>
<footer>F 為最長邊 0.5% 容差的場重建分數。連通塊和 Euler 取自實際 OBJ，兩值相符仍可能有局部錯誤。<br>
原始掃描 © 2020 Google LLC · Google Scanned Objects · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>。此處展示正規化後的重建灰模。</footer>
<script>
const data=DATA,asset=document.querySelector('#asset'),view=document.querySelector('#view');
const labels={hull:'深度包絡',wall_support:'薄壁補點',keep_hull:'保留包絡內外',s17:'學習式修正 · 17'};
function update(){
 const id=asset.value,r=data[id];
 document.querySelector('#reference').innerHTML='<a href="'+r.source+'">原始掃描</a>　連通塊 '+r.pieces+'　Euler '+r.euler;
 document.querySelector('#cards').innerHTML=r.runs.map(m=>{
 const dir=id+'/'+m.key+'/';
 return '<article><b>'+(labels[m.key]||m.key)+'</b><p>F '+m.f+'%　法線 '+m.angle+'°</p>'+
 (m.pieces===null?'<strong>拒絕抽面</strong>':'<img alt="重建灰模" src="'+dir+'view_000'+view.value+'.png"><p>連通塊 '+m.pieces+'　Euler '+m.euler+'<br>'+(m.match?'兩項符合':'<strong>拓撲偏差</strong>')+'</p><a href="'+dir+'mesh.obj" download>下載 OBJ</a>')+'</article>';
 }).join('');
}
asset.onchange=update;view.onchange=update;update();
</script></html>"""
    atomic_bytes(root/'index.html',page.replace('OPTIONS',options).replace('DATA',json.dumps(data)).encode())


if __name__=='__main__':
    main()
