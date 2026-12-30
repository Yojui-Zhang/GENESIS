"""Bilingual phrase supervision for the small, explicitly scoped outfit tagger."""
from __future__ import annotations

import json
from pathlib import Path
import random

import numpy as np
import torch
from torch import nn

from .wear import CATEGORIES, STYLES

FORMAT = "outfit-tagger-v1"
WORDS = Path("configs/wardrobe_words.json")
LENGTH = 192


def vocabulary(path=WORDS):
    source = json.loads(path.read_text())
    if source["format"] != "outfit-training-words-v1" or tuple(source["attributes"]) != STYLES:
        raise ValueError("wrong clothing vocabulary")
    if tuple(source["items"])[:len(CATEGORIES)] != CATEGORIES:
        raise ValueError("item order must match the field labels")
    letters = set(" ".join(ch for k in ("items", "attributes", "colors")
                          for names in source[k].values() for variants in names for ch in variants))
    letters.update("在穿著請為她他製作男女人物角色建立造型佩戴配與加上身選搭套用有個一頂條副對枚件不要沒有去掉移除拿掉而且或者搭配以及含需要的和但帶搭著著裝設定給讓幫我想要換成只要再把全新好看簡單大小短可愛精緻細緻時尚經典漂亮運動復古皮革金屬棉質絲質亮深淺色寬鬆修身合身輕便日常特別其他放設計圖鞋套使並請做模型")
    letters.update("abcdefghijklmnopqrstuvwxyz ,\'./!?，。！？、；:+-0123456789")
    return source, dict(format=FORMAT, length=LENGTH, chars="".join(sorted(set("".join(letters).casefold()))),
                        items=list(source["items"]), colors=list(source["colors"]), attrs=list(STYLES))


def encode(prompt, cfg):
    prompt = prompt.casefold()
    if not prompt.strip() or len(prompt) > cfg["length"]:
        raise ValueError("invalid prompt length")
    alphabet = {char: i+2 for i, char in enumerate(cfg["chars"])}
    x = np.zeros(cfg["length"], dtype=np.int32)
    x[:len(prompt)] = [alphabet.get(char, 1) for char in prompt]
    return x


class Tagger(nn.Module):
    """Token-level item, color, design and negation heads. All labels learned."""
    def __init__(self, cfg):
        super().__init__()
        channels = cfg["width"]
        self.emb = nn.Embedding(2+len(cfg["chars"]), channels, padding_idx=0)
        self.body = nn.ModuleList([
            nn.Sequential(nn.Conv1d(channels, channels, 3, padding=d, dilation=d, bias=False),
                          nn.BatchNorm1d(channels), nn.SiLU(),
                          nn.Conv1d(channels, channels, 1)) for d in (1, 1, 2, 4, 8, 16, 8, 4, 2, 1)])
        k = 3+len(cfg["items"])+len(cfg["colors"])+len(cfg["attrs"])
        self.output = nn.Conv1d(channels, k, 1)

    def forward(self, tokens):
        x = self.emb(tokens.long()).transpose(1, 2)
        mask = (tokens > 0).to(dtype=x.dtype)[:, None]
        for block in self.body:
            x = (x+block(x))*mask
        return self.output(x).transpose(1, 2)


def load_model(path):
    data = torch.load(path, map_location="cpu", weights_only=True)
    if data["format"] != FORMAT or data["config"]["format"] != FORMAT:
        raise ValueError("invalid outfit tagger")
    model = Tagger(data["config"])
    model.load_state_dict(data["state"])
    return model.eval(), data["config"]


def synthesize(source, cfg, count, seed):
    rng = random.Random(seed)
    chars = {char: i+2 for i, char in enumerate(cfg["chars"])}
    shapes = cfg["items"][:len(CATEGORIES)]
    extras = cfg["items"][len(CATEGORIES):]
    tokens = np.zeros((count, LENGTH), dtype=np.uint16)
    targets = np.zeros((count, LENGTH, 3+len(STYLES)), dtype=np.uint8)
    pick = rng.choice
    for i in range(count):
        lang = rng.randrange(2)
        def word(k, name):
            return pick(source[k][name][lang])
        def variation(zh, en):
            return pick((zh, en)[lang])
        main = [pick(shapes)] if rng.random() < .78 else []
        if main and main[0] in ("upper_garment", "pants", "skirt") and rng.random() < .37:
            main = ["upper_garment", pick(["pants", "skirt"])]
        num = rng.randint(0 if main else 1, 6 if not lang else 4)
        items = main+rng.sample(extras, num)
        rng.shuffle(items)
        text = variation(["", "讓人物穿著", "請幫我建立", "角色有", "設計一個", "請製作", "造型為", "穿", "給她"],
                         ["", "make ", "wearing ", "a character with ", "design ", "please add ", "create ", "outfit: "])
        if rng.random() < .04:
            items = []
            text = variation(["一個人", "這是一個杯子", "沒有配件", "製作一隻貓", "紙箱", "你好", "紅色桌子", "飛翔的鳥"],
                             ["no accessories", "a cup", "make a chair", "unrelated", "a blue table", "an empty room"])
        for j, item in enumerate(items):
            if j:
                text += variation(["、", "，", "與", "和", "並搭配", "加上", "配上", "；", "還有", " ", ", ", "搭配", "和一個"],
                                  [" and ", ", ", " with ", " plus ", "; ", " paired with ", " + "])
            neg = rng.random() < .15
            if neg:
                text += variation(["不要", "沒有", "不戴", "不穿", "不需要", "去掉", "不含", "移除", "拿掉"],
                                  ["without ", "no ", "remove ", "exclude ", "not wearing ", "do not add "])
            elif rng.random() < .35:
                text += variation(["配", "穿著", "戴著", "戴", "帶著", "加", "要", "搭配", "穿", "選用"],
                                  ["add ", "wear ", "a ", "wearing ", "include ", "the "])
            name = word("items", item)
            attrs = set()
            if item in ("upper_garment", "dress", "jumpsuit") and rng.random() < .75:
                attrs.add(pick(STYLES[:3]))
            if item in ("upper_garment", "dress", "jumpsuit"):
                if rng.random() < .2:
                    attrs.add("hoodie")
                if rng.random() < .12:
                    attrs.add("asymmetric_top")
            if item in ("skirt", "pants", "dress", "jumpsuit") and rng.random() < .69:
                attrs.add(pick(STYLES[5:]))
            if name in ("長裙", "長褲", "短裙", "短褲", "長洋裝", "shorts"):
                attrs -= set(STYLES[5:])
                attrs.add("maxi" if name.startswith("長") else "mini")
            if name in ("連帽衫", "hoodie"):
                attrs.add("hoodie")
            if name in ("背心", "vest"):
                attrs -= set(STYLES[:3])
                attrs.add("sleeveless")
            color = rng.randint(1, len(cfg["colors"])) if rng.random() < .76 else 0
            mods = [word("attributes", key) for key in sorted(attrs)]
            if color:
                mods.append(word("colors", cfg["colors"][color-1]))
            if rng.random() < .28:
                mods.append(variation(["可愛", "精緻的", "合身", "簡單", "時尚", "復古", "皮革", "日常", "寬鬆", "漂亮"],
                                      ["fancy", "silk", "plain", "sporty", "casual", "classic", "simple", "fitted", "small"]))
            rng.shuffle(mods)
            joiner = " " if lang else pick(["", "", "", "的", " "])
            left = joiner.join(mods+[name])
            if len(text)+len(left) > LENGTH-1:
                break
            text += left
            stop = len(text)
            start = stop-len(name)
            targets[i, start:stop, 0] = cfg["items"].index(item)+1
            targets[i, start:stop, 1] = color
            targets[i, start:stop, 2] = int(neg)
            targets[i, start:stop, 3:] = [int(k in attrs) for k in STYLES]
        if len(text) < LENGTH-2 and rng.random() < .35:
            text += variation(["。", "！", ".", " "], [".", "!", ". "])
        text = text.casefold()[:LENGTH]
        tokens[i, :len(text)] = [chars.get(ch, 1) for ch in text]
    return tokens, targets
