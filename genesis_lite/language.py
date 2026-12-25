from __future__ import annotations
from pathlib import Path
from typing import Any, Sequence
import gc, math, json, random
import torch
from torch import nn
from .config import Settings
from .memory import MemoryManager
from .planning import Plan, messages, plan_schema, compile_plan
from .world.contracts import World, Emotion
from .training import jsonl,write_jsonl

STUDENT='Qwen/Qwen3-0.6B'
TEACHER='Qwen/Qwen3-8B'


def dependencies() -> tuple[Any,Any,Any]:
    try:
        from transformers import AutoConfig,AutoModelForCausalLM,AutoTokenizer
        import accelerate
    except ImportError as exc:raise RuntimeError('Install genesis-lite-research[language] and download model weights locally.') from exc
    return AutoConfig,AutoModelForCausalLM,AutoTokenizer


def model_count(path: Path) -> int:
    AutoConfig,AutoModel,_=dependencies()
    from accelerate import init_empty_weights
    cfg=AutoConfig.from_pretrained(path,local_files_only=True,trust_remote_code=False)
    with init_empty_weights(): m=AutoModel.from_config(cfg,trust_remote_code=False)
    m.tie_weights();count=sum(p.numel() for p in m.parameters());del m;return count


def chat(tokenizer: Any, msgs: list[dict[str,str]]) -> str:
    return tokenizer.apply_chat_template(msgs,tokenize=False,add_generation_prompt=True,enable_thinking=False)


class LanguageModel:
    """Local pretrained semantic backbone. Teachers are offline; student needs no teacher at inference."""
    def __init__(self,path: Path,settings: Settings,adapter: Path|None=None,*,teacher: bool=False,allow_offload: bool=False,training: bool=False,quant4: bool=False) -> None:
        if not path.is_dir():raise ValueError('local model directory required')
        if training and allow_offload:raise ValueError('inference sharding is not a training offload strategy')
        self.teacher=teacher;self.settings=settings;self.manager=MemoryManager(settings.memory);self.path=path
        _,AutoModel,AutoTokenizer=dependencies();self.parameters=model_count(path)
        if not teacher and self.parameters>settings.parameter_budget:raise ValueError('student parameter budget exceeded')
        if quant4 and (not torch.cuda.is_available() or allow_offload):raise ValueError('4-bit requires CUDA, single device; no CPU or inference offload')
        # Leave KV/activation headroom. This is a soft budget, not a prediction of peak memory.
        required=int(self.parameters*(.75 if quant4 else 2.)*(2.2 if training else 1.35))+settings.token_budget*16384
        kwargs:dict[str,Any]={'local_files_only':True,'trust_remote_code':False,'use_safetensors':True,'low_cpu_mem_usage':True}
        if allow_offload:
            if settings.memory.device=='cpu':raise ValueError('offload requires automatic or CUDA placement')
            if not torch.cuda.is_available():raise ValueError('offload requires CUDA; use CPU mode instead')
            indices=list(range(torch.cuda.device_count())) if settings.memory.device=='auto' else [torch.device(settings.memory.device).index or 0]
            budgets={i:self.manager.report(torch.device(f'cuda:{i}'))['vram_budget'] for i in indices}
            budgets['cpu']=self.manager.report(torch.device('cpu'))['ram_available'] if settings.memory.cpu_fallback else 0
            if sum(budgets.values())<required:raise MemoryError('combined memory budget insufficient')
            kwargs.update(device_map='auto',max_memory=budgets,torch_dtype=torch.float16,offload_state_dict=True)
        else:
            d=self.manager.choose(required)
            if d.type=='cpu' and self.manager.report(d)['ram_available']<self.parameters*5+settings.token_budget*16384:raise MemoryError('host budget insufficient for FP32 model')
            if quant4 and d.type!='cuda':raise MemoryError('4-bit CUDA budget insufficient')
            kwargs.update(device_map={'':str(d)},torch_dtype=self.manager.dtype(d))
            if quant4:
                from transformers import BitsAndBytesConfig
                kwargs['quantization_config']=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=self.manager.dtype(d))
        self.tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True,trust_remote_code=False)
        self.model=AutoModel.from_pretrained(path,**kwargs)
        if adapter is not None:
            from peft import PeftModel
            self.model=PeftModel.from_pretrained(self.model,adapter,local_files_only=True,is_trainable=training)
        self.model.eval();self.quant4=quant4
        self.parameters=sum(p.numel() for p in self.model.parameters()) if not quant4 else self.parameters+sum(p.numel() for n,p in self.model.named_parameters() if 'lora_' in n)
        if not teacher and self.parameters>settings.parameter_budget:raise ValueError('student plus adapters exceeds parameter budget')

    @property
    def device(self)->torch.device:return self.model.get_input_embeddings().weight.device

    def input(self,msgs:list[dict[str,str]])->dict[str,torch.Tensor]:
        x=self.tokenizer(chat(self.tokenizer,msgs),return_tensors='pt',add_special_tokens=False)
        if x.input_ids.shape[1]+self.settings.output_tokens>self.settings.token_budget:raise ValueError('context exceeds token budget, select registry subset or increase budget')
        return {k:v.to(self.device) for k,v in x.items()}

    @torch.inference_mode()
    def structured(self,msgs:list[dict[str,str]],schema:dict)->str:
        from lmformatenforcer import JsonSchemaParser
        from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
        x=self.input(msgs);n=x['input_ids'].shape[1]
        allowed=build_transformers_prefix_allowed_tokens_fn(self.tokenizer,JsonSchemaParser(schema))
        out=self.model.generate(**x,max_new_tokens=self.settings.output_tokens,do_sample=False,prefix_allowed_tokens_fn=allowed,pad_token_id=self.tokenizer.pad_token_id if self.tokenizer.pad_token_id is not None else self.tokenizer.eos_token_id)
        return self.tokenizer.decode(out[0,n:],skip_special_tokens=True).strip()

    def plan(self,prompt:str,world:World,budget:int)->Plan:
        request=messages(prompt,world,budget)
        if self.teacher:
            request[0]["content"] += (
                " Use normalized RGB floats from 0.0 to 1.0 for each channel, never 0-255."
                " Use English material names in lower case, translating other languages."
                " For standalone groups use independent and null anchor."
            )
        raw=json.loads(self.structured(request,plan_schema(world)))
        if not isinstance(raw,dict) or not {'mode','groups'}<=raw.keys() or not isinstance(raw['groups'],list):raise ValueError('incomplete neural plan')
        from .planning import Group
        if any(not isinstance(g,dict) or not set(Group.model_fields)<=g.keys() for g in raw['groups']):raise ValueError('incomplete neural group')
        p=Plan.model_validate(raw);compile_plan(p,world,budget);return p

    def emotion(self,event:str,prior:Emotion)->Emotion:
        m=[{'role':'system','content':'Return seven fictional character emotion scores [0,1] as JSON using keys joy,sadness,anger,fear,surprise,stress,trust. Update state from event, not medical inference.'},
           {'role':'user','content':json.dumps({'event':event,'previous':prior.model_dump()})}]
        return Emotion.model_validate_json(self.structured(m,Emotion.model_json_schema()))

    def sequence(self,msgs:list[dict[str,str]],answer:str)->tuple[torch.Tensor,torch.Tensor]:
        prefix=self.tokenizer(chat(self.tokenizer,msgs),add_special_tokens=False)['input_ids']
        target=self.tokenizer(answer,add_special_tokens=False)['input_ids']+[self.tokenizer.eos_token_id]
        if len(prefix)+len(target)>self.settings.token_budget or not target:raise ValueError('SFT row exceeds token budget')
        ids=torch.tensor([prefix+target],device=self.device);labels=torch.tensor([[-100]*len(prefix)+target],device=self.device)
        return ids,labels

    @torch.inference_mode()
    def nll(self,prompt:str,world:World,budget:int,expected:Plan)->tuple[float,int]:
        ids,y=self.sequence(messages(prompt,world,budget),expected.model_dump_json())
        n=int((y[:,1:]!=-100).sum());return float(self.model(input_ids=ids,labels=y,use_cache=False).loss)*n,n

    def close(self)->None:
        del self.model;gc.collect();self.manager.release()


def check_splits(rows:Sequence[dict])->None:
    seen={}
    for r in rows:
        group=r['family'];split=r['split']
        if split not in ('train','val','test') or not group:raise ValueError('invalid split or family')
        if group in seen and seen[group]!=split:raise ValueError('scenario family leaks across splits')
        seen[group]=split


def distillation_rows(path: Path, out: Path) -> list[dict]:
    rows = jsonl(path)
    check_splits(rows)
    if any(r["split"] == "test" for r in rows):
        raise ValueError("test split must not enter distillation")
    for target in (out, out.with_suffix('.rejected.jsonl')):
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
    return rows


def publish_distillation(out: Path, accepted: list[dict], rejected: list[dict]) -> None:
    import tempfile
    # Stage both before publishing. Exclusive links protect against a concurrent
    # run during inference. Only the accepted file marks completion.
    out.parent.mkdir(parents=True, exist_ok=True)
    errors = out.with_suffix('.rejected.jsonl')
    with tempfile.TemporaryDirectory(dir=out.parent) as folder:
        ok, bad = Path(folder)/'accepted', Path(folder)/'rejected'
        write_jsonl(ok, accepted)
        write_jsonl(bad, rejected)
        errors.hardlink_to(bad)
        try:
            out.hardlink_to(ok)
        except OSError:
            if errors.exists() and errors.samefile(bad):
                errors.unlink()
            raise


def distill(path:Path,out:Path,teacher:LanguageModel,settings:Settings)->dict:
    rows = distillation_rows(path, out)
    accepted, rejected = [], []
    for r in rows:
        try:
            w=World.model_validate(r['world']);p=teacher.plan(r['prompt'],w,settings.object_budget)
            if 'expected' in r:
                from .benchmark import compare_plan
                if not compare_plan(Plan.model_validate(r['expected']),p)['exact']:
                    rejected.append(dict(family=r['family'],prompt=r['prompt'],
                                         reason='teacher differs from curated label',
                                         candidate=p.model_dump(mode='json')))
                    continue
            accepted.append({**r,'expected':p.model_dump(mode='json'),'teacher':str(teacher.path),'verified':'curated' if 'expected' in r else 'structure_and_spatial_only'})
        except (ValueError,RuntimeError) as exc:rejected.append({'family':r['family'],'prompt':r['prompt'],'reason':str(exc)})
    publish_distillation(out, accepted, rejected)
    return {'accepted':len(accepted),'rejected':len(rejected)}


def train_lora(path:Path,base:Path,out:Path,settings:Settings,epochs:int=2,lr:float=1e-4,accum:int=8,quant4:bool=False)->dict:
    if min(epochs,accum)<1 or lr<=0 or out.exists():raise ValueError('invalid training configuration or output exists')
    from peft import LoraConfig,get_peft_model,prepare_model_for_kbit_training
    rows=jsonl(path);check_splits(rows);train=[r for r in rows if r['split']=='train'];val=[r for r in rows if r['split']=='val']
    if not train or not val:raise ValueError('train/val rows required')
    for r in train+val:compile_plan(Plan.model_validate(r['expected']),World.model_validate(r['world']),settings.object_budget)
    torch.manual_seed(42)
    lm=LanguageModel(base,settings,training=True,quant4=quant4);m=lm.model
    if quant4:m=prepare_model_for_kbit_training(m,use_gradient_checkpointing=True)
    else:m.gradient_checkpointing_enable();m.enable_input_require_grads()
    m=get_peft_model(m,LoraConfig(r=8,lora_alpha=16,lora_dropout=.05,target_modules=['q_proj','k_proj','v_proj','o_proj'],task_type='CAUSAL_LM'))
    lm.model=m;m.config.use_cache=False;params=[p for p in m.parameters() if p.requires_grad]
    if lm.parameters+sum(p.numel() for p in params)>settings.parameter_budget:raise ValueError('student+LoRA exceeds parameter budget')
    opt=torch.optim.AdamW(params,lr=lr);rng=random.Random(42);history=[]
    def run(r:dict)->torch.Tensor:
        w=World.model_validate(r['world']);p=Plan.model_validate(r['expected']);ids,y=lm.sequence(messages(r['prompt'],w,settings.object_budget),p.model_dump_json())
        return m(input_ids=ids,labels=y,use_cache=False).loss
    for ep in range(epochs):
        m.train();rng.shuffle(train);values=[]
        for i in range(0,len(train),accum):
            batch=train[i:i+accum];opt.zero_grad(set_to_none=True)
            for row in batch:
                loss=run(row)
                if not torch.isfinite(loss):raise FloatingPointError('nonfinite SFT loss')
                (loss/len(batch)).backward();values.append(float(loss.detach()))
            torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step()
        m.eval()
        with torch.no_grad():valid=[float(run(r)) for r in val]
        history.append({'epoch':ep+1,'train_nll':sum(values)/len(values),'val_nll':sum(valid)/len(valid)})
        print(history[-1],flush=True)
    out.mkdir(parents=True,exist_ok=False);m.save_pretrained(out,safe_serialization=True);lm.tokenizer.save_pretrained(out)
    (out/'training.json').write_text(json.dumps({'history':history,'base':str(base),'parameters':lm.parameters+sum(p.numel() for p in params)},indent=2),encoding='utf-8');return {'history':history}
