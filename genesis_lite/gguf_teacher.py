"""Offline output distillation from a local llama.cpp server."""
from copy import deepcopy
from http.client import HTTPConnection
import json
from pathlib import Path

from .config import Settings
from .language import LanguageModel


def relation_schema(schema: dict) -> dict:
    """Express the same relation/anchor invariant as Group.valid in the grammar."""
    schema = deepcopy(schema)
    independent = schema['$defs']['Group']
    anchored = deepcopy(independent)
    independent['properties']['relation'] = {'const':'independent'}
    independent['properties']['anchor'] = {'type':'null'}
    rel = anchored['properties']['relation']
    rel['enum'] = [v for v in rel['enum'] if v != 'independent']
    rel.pop('default', None)
    anchored['properties']['anchor'] = {'type':'string','minLength':1}
    schema['$defs']['Group'] = {'anyOf':[independent, anchored]}
    return schema


class GGUFTeacher:
    teacher = True
    plan = LanguageModel.plan
    emotion = LanguageModel.emotion

    def __init__(self, path: Path, settings: Settings, port: int):
        if not 1 <= port <= 65535 or not path.is_file():
            raise ValueError('invalid local GGUF path or port')
        self.settings = settings
        self.path = path.resolve()
        self.port = port
        props = self._request('/props')
        if Path(props.get('model_path', '')).resolve() != self.path:
            raise ValueError('llama-server model path differs from requested teacher')

    def _request(self, route: str, payload: dict | None = None) -> dict:
        conn = HTTPConnection('127.0.0.1', self.port, timeout=600)
        try:
            body = None if payload is None else json.dumps(payload).encode()
            conn.request('GET' if body is None else 'POST', route, body,
                         {'Content-Type': 'application/json'})
            response = conn.getresponse()
            data = response.read()
            if response.status != 200:
                raise RuntimeError(f'local teacher HTTP {response.status}: {data[:300]!r}')
            return json.loads(data)
        finally:
            conn.close()

    def structured(self, msgs: list[dict[str,str]], schema: dict) -> str:
        if 'groups' in schema.get('properties', {}):
            schema = relation_schema(schema)
            msgs = [dict(m) for m in msgs]
            msgs[0]['content'] += (
                ' For creation in an empty scene use replace. Preserve full material descriptions,'
                ' including any finish. Use pure RGB primaries for plain primary color names.'
                ' Static means dynamic is false. Repeat a uniform scale on all three axes.'
            )
        result = self.complete(msgs,schema)
        choice = result['choices'][0]
        if choice['finish_reason'] != 'stop':
            raise ValueError('incomplete GGUF teacher response')
        return choice['message']['content']

    def complete(self, msgs, schema):
        return self._request('/v1/chat/completions', dict(
            messages=msgs, temperature=0, seed=42, max_tokens=self.settings.output_tokens,
            chat_template_kwargs={'enable_thinking': False}, json_schema=schema))

    def close(self):
        # The caller owns the server and can reuse it for another dataset.
        pass


class StrataTeacher(GGUFTeacher):
    """Training-only adapter for an explicitly identified local Strata API."""
    def __init__(self, model_id: str, settings: Settings, port: int):
        if not model_id or not 1 <= port <= 65535:
            raise ValueError('invalid Strata teacher or port')
        self.port, self.settings, self.model_id = port, settings, model_id
        if model_id not in [r['id'] for r in self._request('/v1/models')['data']]:
            raise ValueError('Strata did not advertise requested model')
        self.path = 'strata/' + model_id

    def complete(self, msgs, schema):
        return self._request('/v1/chat/completions', dict(
            model=self.model_id, messages=msgs, temperature=0,
            max_tokens=self.settings.output_tokens, reasoning_effort='off',
            response_format={'type':'json_schema','json_schema':{
                'name':'genesis','schema':schema}}))
