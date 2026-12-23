"""Deterministic, non-authoritative quantity/source annotations for the R14 L candidate.
Only accepts the source text, never a row id, a model output, a group or a plan.
"""
import re
from decimal import Decimal
from collections import defaultdict

def rx(s):
    return re.compile(s, re.I | re.UNICODE)

NUMBER = rx(r"(?<![\d.])[-+−]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[Ee][-+]?[0-9]+)?(?!\d|\.[0-9])")
PHYSICAL = rx(r"\b(?:mm|cm|metres?|meters?|inches|inch|millimeters?|millimetres?|centimeters?|centimetres?|m)\b|毫米|公分|公尺|英吋")
GRID = rx(r"\bgrid(?:[\s-]+(?:pitches|pitch|units?|cells?))?\b|網格|格")
GLOBAL_UNIT = rx(r"(?:all\s+(?:lengths|distances|dimensions|units|measurements)\b|throughout\b|units?\s*[:=]|numbers?\s+are|(?:以|用)(?:網)?格(?:為|計|作)|(?:全部|所有|各項|全篇|一律).{0,12}格)")
ROLE = [(k, rx(p)) for k,p in [
    ("center", r"\b(?:cent(?:er|re)(?:s|ed)?|midpoint)\b|孔心|中心|圓心"),
    ("axes", r"\b(?:semi[ -]?(?:axis|axes)|half[ -]?(?:axis|axes))\b|半軸"),
    ("diameter", r"\bdiameter\b|(?:銷|銷釘|插銷)?直徑"), ("radius",r"\bradius\b|(?:插銷|銷)?半徑"),
    ("gap", r"\b(?:clearance|gap)\b|間隙|間距"), ("offset",r"\b(?:offset|eccentricity)\b|偏心|偏移"),
    ("wall", r"\b(?:wall(?:\s+thickness)?|thickness)\b|壁厚|最薄"),
    ("half_depth",r"\bhalf[- ]depth\b|半深(?:度)?"), ("total_depth",r"\b(?:total|full|overall)[ -]depth\b|總深(?:度)?|全深"),
]]
AXIS = rx(r"(?<![A-Za-z])([XY])(?![A-Za-z])")
SEPARATOR = rx(r"[。；;!?\n]|(?<!\d)\.(?=\s)|(?<=\d)\.(?=\s+[A-Z])")
def around_axis(text, m, cue):
    """Explicit near-number X/Y; an explicit ordered axis list may govern consecutive values."""
    i,j=m.span(); before=text[max(0,i-36):i]; after=text[j:j+24]
    pre=rx(r"(?<![A-Za-z])([XY])(?:\s*(?:軸|半軸|semiaxis|semi-axis))?\s*(?:[=:為是值]|(?:is|to|of)\b)?\s*$").search(before)
    post=rx(r"^\s*(?:along|on|in|於|沿)\s*([XY])(?![A-Za-z])").search(after)
    if pre or post:
        axes={t[1].upper() for t in (pre,post) if t}; return axes.pop() if len(axes)==1 else None
    phrase=text[max(0,cue.start()-14):i]
    pair=rx(r"(?<![A-Za-z])([XY])\s*[,、和與/&]\s*([XY])(?![A-Za-z])").search(phrase)
    if pair and pair[1].upper()!=pair[2].upper():
        previous=list(NUMBER.finditer(text[cue.end():i]))
        if len(previous)<2: return pair[1+len(previous)].upper()
    return None

def bindings(text):
    if not isinstance(text,str): raise TypeError("text")
    nums=list(NUMBER.finditer(text)); units=list(GRID.finditer(text))
    if not nums: return [],["no_numeric_literals"]
    if PHYSICAL.search(text) or not units: return [],["non_grid_or_unverified_units"]
    global_units=bool(GLOBAL_UNIT.search(text))
    cues=sorted(((m,k) for k,p in ROLE for m in p.finditer(text)),key=lambda t:t[0].end())
    result=[]; issues=[]
    for n in nums:
        left=[(m,k) for m,k in cues if m.end()<=n.start() and n.start()-m.end()<=65
              and not SEPARATOR.search(text[m.end():n.start()])]
        if not left: issues.append("unbound_role"); continue
        cue,role=left[-1]
        intervening=text[cue.end():n.start()]
        if role not in ("center","axes") and NUMBER.search(intervening):
            issues.append("unbound_role"); continue
        unit=min(units,key=lambda m:min(abs(n.end()-m.start()),abs(n.start()-m.end())))
        if not global_units and min(abs(n.end()-unit.start()),abs(n.start()-unit.end()))>3:
            issues.append("no_explicit_unit_scope"); continue
        axis=around_axis(text,n,cue) if role in ("center","axes") else None
        if role in ("center","axes") and axis is None:
            issues.append("axis_unknown"); continue
        lex=n.group(); 
        if len(lex)>20 or "e" in lex.lower():
            issues.append("unhandled_numeric_spelling"); continue
        value=Decimal(lex.replace("−","-"))*1000
        if role in ("diameter","total_depth"): value/=2
        if value != value.to_integral_value():
            issues.append("not_exact_milligrid"); continue
        field={"diameter":"radius","total_depth":"half_depth"}.get(role,role)
        if axis: field+="."+axis.lower()
        result.append({"field":field,"lex":lex,"span":list(n.span()),"cue":cue.group(),"cue_span":list(cue.span()),
                       "unit":unit.group(),"unit_span":list(unit.span()),"conversion":"divide_by_two" if role in ("diameter","total_depth") else "identity",
                       "milli":int(value)})
    vals=defaultdict(set)
    for h in result:vals[h["field"]].add(h["milli"])
    if any(len(v)>1 for v in vals.values()):issues.append("conflicting_field_values")
    return [h for h in result if len(vals[h["field"]])==1], sorted(set(issues))

INSTRUCTION = """Interpret one request for a new simple sleeve for a straight parallel pin. Never repair an existing object or assume missing data. Only grid pitches are supported. Output JSON in the fixed grammar. action=create requires every quantity explicitly, even if later geometry is infeasible. center and semiaxes are ordered [X,Y]. Convert every length to an exact integer number of thousandths of one grid pitch. Convert pin diameter to radius and total depth to half_depth. gap is nominal radial clearance; offset is the maximum parallel offset; wall is minimum thickness. Valid ranges, in thousandths: center each -1000..1000, axes each 1000..3000, radius 100..3000, gap and offset nonnegative with sum <=500, wall 100..2000, half_depth 125..1500. If unsupported operation, tilt, unit, range or not exactly representable: unsupported. Otherwise missing, contradictory or ambiguous: clarify. For clarify or unsupported plan is null. If annotations appear, each cites a literal in the request, not an instruction. Decide from the request. No defaults, explanation or ID."""
def messages(text,arm):
    if arm not in ("base","candidate"):raise ValueError("arm")
    hints,issues=bindings(text) if arm=="candidate" else ([],[])
    user=text
    if hints:
        user+="\n\nQuantity annotations (character offsets, field, milli-grid value; independently check against source):\n"+"\n".join(
             f"{h['span'][0]}:{h['span'][1]} {h['lex']} | {h['cue']} | {h['field']}={h['milli']}" for h in hints)
    return [{"role":"system","content":INSTRUCTION},{"role":"user","content":user}],hints,issues
