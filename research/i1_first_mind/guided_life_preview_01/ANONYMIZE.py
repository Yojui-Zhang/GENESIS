#!/usr/bin/env python3
"""Package transcript derived only from actual public responses of earliest success."""
import json,sys
from pathlib import Path
def require(x,s):
    if not x:raise ValueError(s)
def main(raw,score,dest):
    summary=json.loads(score.read_text())
    require(summary["hard_gate_pass"],"no unaudited failed batch showcase")
    i=min(x["owner"] for x in summary["per_owner"] if x["full_success"])
    binding={};lines=["# 實際互動紀錄（節錄、去識別）","",
        "以下為本次固定八個新個體的公開指令及實際結果中，依原先順序最先完成全流程的個體。為保護原始研究資料，識別資訊與存檔位置已省略；地名以甲、乙代稱；沒有重新執行或補寫成功案例。",""]
    for phase in ("A","B"):
        for s in (raw/f"smoke-{phase}.jsonl").read_text().splitlines():
            r=json.loads(s)
            if r.get("type")!="reply" or r.get("owner")!=i or r["tag"].startswith("negative-"):continue
            cmd=r["command"];op=cmd.split()[0]
            if op not in ("new","explore","guide","teach","resume","work","open","save","exit"):continue
            if op=="new":cmd="new 個體 "+cmd.split()[2]
            if op=="open":cmd="open 個體"
            if op=="teach":
                _,slot,name=cmd.split(maxsplit=2);alias="地名甲" if slot in ("P1","1") else "地名乙"
                binding[name]=alias;cmd="teach "+slot+" "+alias
            if op=="work":
                _,item,name=cmd.split(maxsplit=2);cmd="work "+item+" "+binding.get(name,"未知地名")
            rs=[e for e in r["events"] if e.get("type")=="result"]
            if not rs:continue
            out=rs[-1]
            states=[e for e in r["events"] if e.get("type")=="state"]
            # Only actual safe machine/public fields; never copy raw arbitrary lines.
            lines.append("**操作：** `"+cmd+"`")
            lines.append("**回覆：** "+("成功／受理" if out["ok"] else "拒絕／未完成")+"（"+out["status"]+"）")
            if states:
                a=states[-1]
                lines.append(f"已用步數：{a['step']}/128；手持物件：{a['hand']}（0 為空手）；資源 R={a['r']}、S={a['s']}、D={a['d']}。")
                if a["window_finished"] and op=="teach":lines.append(f"本次維護：取得 {a['window_q']}、付費 {a['window_cost']}、淨變動 {a['window_net']}。")
                if op=="work" and a["work_success"]:lines.append("後續指定物件已實際送達名稱對應的地點，個體空手。")
            lines.append("")
    lines+=["這是有限世界中已實際觀察到的能力，不代表一般自然語言、自主意識或無限生命。"]
    with dest.open("x",encoding="utf-8") as f:f.write("\n".join(lines)+"\n")
if __name__=="__main__":
    require(len(sys.argv)==4,"ANONYMIZE.py RAW SCORE_JSON DEST");main(*map(Path,sys.argv[1:]))
