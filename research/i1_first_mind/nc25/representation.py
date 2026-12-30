"""NC25: frozen local token and final-body representations; never authority."""
from __future__ import annotations

import hashlib
import math
import os
from pathlib import Path
import struct
import sys
import time
from importlib import metadata as package_metadata

# Reuse only the exact earlier static pins/offline environment/audit guard.
# Importing this module never calls the NC24 classifier or its neutral path.
_NC24 = Path(__file__).resolve().parent.parent / 'nc24'
sys.path.insert(0, str(_NC24))
from prior import (MODEL_PATH, MODEL_ID, REVISION, MODEL_SHA, VERSIONS,
                   _OFFLINE_ENV, _snapshot_pins, _rss_guard, _require)

DIM = 1024
MAX_TOKENS = 64
MAX_FORMAL = 54
MAX_QUALIFY = 3
NEUTRAL = tuple(' '.join(['The sky is blue.'] * n) for n in (1, 6, 12))
SPEC = 'Z0=FP32 L2-normalized mean of native input token embeddings; Z1=FP32 L2-normalized mean of Qwen3Model final normalized last_hidden_state; raw phrase only; no LM head, cache, label, generation, or classifier prompt'
SPEC_SHA = hashlib.sha256(SPEC.encode('utf-8')).hexdigest()


def phrase_bytes(text):
    _require(isinstance(text, str), 'NC25 phrase must be text')
    raw = text.encode('utf-8', errors='strict')
    _require(0 < len(raw) <= 256 and bool(text.strip()) and
             all(ord(ch) >= 32 and not 127 <= ord(ch) <= 159 for ch in text), 'NC25 invalid phrase')
    return raw


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class Representation:
    """One frozen CPU load. Body only, independently for each raw expression."""
    def __init__(self):
        begin_cpu, begin_wall = time.process_time_ns(), time.monotonic_ns()
        _require(not any(x in sys.modules for x in ('torch','transformers','tokenizers','safetensors')),
                 'NC25 must initialize before ML imports')
        _require(all(os.environ.get(k) == v for k, v in _OFFLINE_ENV.items()), 'NC25 offline environment changed')
        self._affinity = sorted(os.sched_getaffinity(0))
        _require(1 <= len(self._affinity) <= 4, 'NC25 requires externally bounded CPU affinity (1..4)')
        self._versions = {k: package_metadata.version(k) for k in VERSIONS}
        _require(self._versions == VERSIONS, 'NC25 existing package version mismatch')
        self._pins = _snapshot_pins()
        _rss_guard()
        import torch
        from transformers import AutoTokenizer, AutoModelForCausalLM
        self._torch = torch
        torch.set_num_threads(len(self._affinity))
        torch.set_num_interop_threads(1)
        self._tokenizer = AutoTokenizer.from_pretrained(str(MODEL_PATH), local_files_only=True,
                                                        trust_remote_code=False, use_fast=True)
        self._model, info = AutoModelForCausalLM.from_pretrained(
            str(MODEL_PATH), local_files_only=True, trust_remote_code=False,
            use_safetensors=True, dtype=torch.bfloat16, attn_implementation='eager',
            device_map=None, output_loading_info=True,
        )
        _require(not any(info.get(k) for k in ('missing_keys','unexpected_keys','mismatched_keys','error_msgs')),
                 'NC25 load information not exact')
        _require(type(self._model).__name__ == 'Qwen3ForCausalLM' and
                 self._model.config.model_type == 'qwen3' and self._model.config.hidden_size == DIM,
                 'NC25 model or representation dimension mismatch')
        self._model.eval()
        self._model.requires_grad_(False)
        self._model.config.use_cache = False
        _require(all(p.device.type == 'cpu' and p.dtype == torch.bfloat16 for p in self._model.parameters()),
                 'NC25 model parameters not CPU BF16')
        self._parameters = sum(p.numel() for p in self._model.parameters())
        # Same exact frozen model, but only Qwen3Model body called; final
        # last_hidden_state already follows its native final RMSNorm.
        self._body = self._model.model
        _require(type(self._body).__name__ == 'Qwen3Model' and hasattr(self._body,'embed_tokens'),
                 'NC25 expected native model body unavailable')
        _require(torch.get_num_threads() <= 4 and torch.get_num_interop_threads() == 1, 'NC25 thread cap mismatch')
        self._count = 0
        self._mode = None
        self._seen = set()  # bounded exact input SHA, prevents repeat body calls
        self._load_cpu_ns = time.process_time_ns() - begin_cpu
        self._load_wall_ns = time.monotonic_ns() - begin_wall
        _rss_guard()

    @property
    def forward_count(self):
        return self._count

    def metadata(self):
        return {
            'model_id': MODEL_ID, 'revision': REVISION, 'model_sha': MODEL_SHA,
            'model_path': str(MODEL_PATH), 'license': 'Apache-2.0', 'files': self._pins,
            'versions': self._versions, 'python': sys.version.split()[0], 'device': 'cpu',
            'parameter_dtype': 'bfloat16', 'parameters': self._parameters,
            'representation_dtype': 'float32_le', 'dim': DIM, 'representation_spec': SPEC,
            'representation_spec_sha': SPEC_SHA, 'attention': 'eager',
            'body_class': type(self._body).__name__, 'lm_head_forward': False,
            'no_generation': True, 'no_cache': True, 'no_classifier_prompt': True,
            'local_files_only': True, 'trust_remote_code': False, 'socket_audit_block': True,
            'cpu_affinity': self._affinity, 'torch_threads': self._torch.get_num_threads(),
            'torch_interop_threads': self._torch.get_num_interop_threads(),
            'load_cpu_ns': self._load_cpu_ns, 'load_wall_ns': self._load_wall_ns,
            'peak_rss_kib': _rss_guard(), 'max_tokens': MAX_TOKENS,
            'max_formal_forwards': MAX_FORMAL, 'max_qualification_forwards': MAX_QUALIFY,
        }

    def _unit(self, tensor, tokens):
        torch = self._torch
        _require(tuple(tensor.shape) == (1,tokens,DIM) and tensor.device.type == 'cpu' and
                 bool(torch.isfinite(tensor).all().item()), 'NC25 invalid finite representation tensor')
        mean = tensor.float().mean(dim=1).reshape(DIM)
        norm = torch.linalg.vector_norm(mean)
        _require(bool(torch.isfinite(norm).item()) and float(norm.item()) > 0, 'NC25 zero/nonfinite representation norm')
        unit = mean / norm
        values = unit.tolist()
        _require(len(values) == DIM and all(math.isfinite(v) for v in values), 'NC25 nonfinite normalized vector')
        raw = struct.pack('<' + str(DIM) + 'f', *values)
        # Check encoded output itself, not merely intermediate tensor.
        actual = struct.unpack('<' + str(DIM) + 'f', raw)
        unit_norm = math.sqrt(sum(v*v for v in actual))
        _require(len(raw) == 4*DIM and abs(unit_norm-1.0) <= 1e-5,
                 'NC25 output FP32 vector not unit-normalized')
        return raw, unit_norm

    def _extract(self, text, mode):
        raw_text = phrase_bytes(text)
        h = sha(raw_text)
        _require(self._mode in (None,mode), 'NC25 qualification and extraction must be separate instances')
        limit = MAX_QUALIFY if mode == 'qualification' else MAX_FORMAL
        _require(self._count < limit and h not in self._seen, 'NC25 unique body-forward bound/duplicate')
        _require(all(os.environ.get(k) == v for k,v in _OFFLINE_ENV.items()) and
                 sorted(os.sched_getaffinity(0)) == self._affinity, 'NC25 execution boundary changed')
        _rss_guard()
        torch = self._torch
        start_cpu, start_wall = time.process_time_ns(), time.monotonic_ns()
        enc = self._tokenizer(text, add_special_tokens=False, return_tensors='pt',
                              truncation=False, return_attention_mask=True)
        ids, mask = enc['input_ids'], enc['attention_mask']
        n = int(ids.shape[-1])
        _require(tuple(ids.shape) == (1,n) and tuple(mask.shape) == (1,n) and
                 ids.device.type == 'cpu' and mask.device.type == 'cpu' and
                 0 < n <= MAX_TOKENS and bool((mask == 1).all().item()), 'NC25 input token cap/shape (no truncation)')
        token_ids = [int(i) for i in ids[0].tolist()]
        _require(len(token_ids) == n and all(0 <= i < self._model.config.vocab_size for i in token_ids),
                 'NC25 invalid actual token IDs')
        self._mode = mode
        self._seen.add(h)
        with torch.inference_mode():
            z0, n0 = self._unit(self._body.embed_tokens(ids), n)
            self._count += 1  # actual body attempt consumed even on failure
            result = self._body(input_ids=ids, attention_mask=mask,
                                use_cache=False, past_key_values=None, return_dict=True)
            _require(result.past_key_values is None, 'NC25 unexpected retained model cache')
            z1, n1 = self._unit(result.last_hidden_state, n)
        return {
            'input_sha': h, 'model_sha': MODEL_SHA, 'dim': DIM,
            'token_count': n, 'tokens': token_ids, 'z0_sha': sha(z0), 'z1_sha': sha(z1),
            'z0_norm': n0, 'z1_norm': n1, 'finite': True,
            'cpu_ns': time.process_time_ns()-start_cpu, 'wall_ns': time.monotonic_ns()-start_wall,
            'peak_rss_kib': _rss_guard(), 'forward_count': self.forward_count,
        },z0,z1

    def qualify_neutral(self, repeats):
        _require(repeats in (1,6,12) and self.forward_count == (1,6,12).index(repeats),
                 'NC25 neutral qualification exact fixed order')
        result,_,_ = self._extract(NEUTRAL[(1,6,12).index(repeats)], 'qualification')
        # No actual vectors/token IDs, classifier, private or research data.
        return {k: result[k] for k in ('input_sha','model_sha','dim','token_count','finite','cpu_ns','wall_ns','peak_rss_kib','forward_count')} | {'repetitions': repeats, 'semantic_evidence': False}

    def extract(self, text):
        return self._extract(text,'formal')
