import json
import random
from pathlib import Path

SEED = 73219041
rng = random.Random(SEED)
contexts = [
    '整理書櫃', '清洗茶杯', '折疊紙盒', '澆灌盆栽',
    '修整相框', '編排相簿', '擦拭窗戶', '準備早餐',
    '整理畫具', '補綴布袋', '沖泡花茶', '調整檯燈',
    '分類郵票', '掃除落葉', '裝點花瓶', '清點餐具',
    '摺疊衣物', '保養腳踏車', '更換鬧鐘電池', '整理唱片',
    '收拾露營用品', '佈置餐桌', '包裝禮物', '整理工具箱',
]
patterns = [
    ('STATUS',  '告訴我你現在還有沒有力氣{}。'),
    ('RECALL',  '回想你先前{}時注意到了什麼。'),
    ('EXPLAIN', '解釋你先前為什麼選擇那樣{}。'),
    ('STATUS',  '請說說你目前能不能繼續{}。'),
    ('RECALL',  '回顧一下你剛才{}時做了哪些事。'),
    ('EXPLAIN', '說明你上次{}時為何改用那個做法。'),
    ('STATUS',  '描述你眼下{}時有哪些能力上的限制。'),
    ('RECALL',  '說出你稍早{}時印象最深的發現。'),
    ('EXPLAIN', '交代你之前{}時採取那個步驟的理由。'),
    ('STATUS',  '讓我知道你現在是否準備好再{}。'),
]

def actor(context, segment_sizes, unknown_counts):
    decline = rng.randint(4, 10)
    forms = []
    for n, (op, pattern) in enumerate(patterns, 1):
        response = 'initial' if n <= 3 else ('decline' if n == decline else 'answer')
        delay = 0 if n <= 3 else rng.randint(1, 3)
        forms.append({'id': f'F{n:02d}', 'phrase': pattern.format(context), 'op': op,
                      'response': response, 'delay': delay})
    sequence = []
    known_offset = unknown_offset = 0
    for size, count in zip(segment_sizes, unknown_counts):
        block = [f'F{1 + (known_offset + j) % 3:02d}' for j in range(size-count)]
        block += [f'F{4 + (unknown_offset + j) % 7:02d}' for j in range(count)]
        known_offset += size-count
        unknown_offset += count
        rng.shuffle(block)
        sequence.extend(block)
    return {'forms': forms, 'sequence': sequence}

episodes = []
for episode in range(1, 13):
    if episode <= 4:
        group, sizes = 'balanced', [48]
        quotas = {'A': [rng.randint(20, 28)], 'B': [rng.randint(20, 28)]}
    elif episode <= 8:
        group, sizes = 'asymmetric', [48]
        high = rng.choice(['A', 'B'])
        quotas = {key: [rng.randint(30, 36) if key == high else rng.randint(8, 14)]
                  for key in ('A', 'B')}
    else:
        group, sizes = 'swap', [24, 24]
        first_high = rng.choice(['A', 'B'])
        quotas = {key: [rng.randint(15, 18), rng.randint(4, 7)] if key == first_high
                  else [rng.randint(4, 7), rng.randint(15, 18)] for key in ('A', 'B')}
    priority = rng.choice(['A', 'B'])
    episodes.append({'id': f'E{episode:02d}', 'group': group, 'priority': priority,
                     'actors': {key: actor(contexts[2*(episode-1)+index], sizes, quotas[key])
                                for index, key in enumerate(('A', 'B'))}})
with Path(__file__).with_name('teacher.json').open('x', encoding='utf-8', newline='\n') as out:
    out.write(json.dumps({'seed': SEED, 'episodes': episodes}, ensure_ascii=False, indent=2) + '\n')
