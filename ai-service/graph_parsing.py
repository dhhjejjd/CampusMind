import json
import re

def _strip_trailing_commas(text):
    out=[]
    in_str=False
    escape=False
    n=len(text)
    for i,ch in enumerate(text):
        if in_str:
            out.append(ch)
            if escape:
                escape=False
            elif ch=="\\":
                escape=True
            elif ch=='"':
                in_str=False
            continue
        if ch=='"':
            in_str=True
            out.append(ch)
            continue
        if ch==",":
            j=i+1
            while j<n and text[j] in " \t\r\n":
                j+=1
            if j<n and text[j] in "]}":
                continue
        out.append(ch)
    return "".join(out)

def _extract_balanced_arrays(text):
    candidates=[]
    n=len(text)
    i=0
    while i<n:
        start=text.find("[",i)
        if start==-1:
            break
        depth=0
        in_str=False
        escape=False
        for j in range(start,n):
            ch=text[j]
            if in_str:
                if escape:
                    escape=False
                elif ch=="\\":
                    escape=True
                elif ch=='"':
                    in_str=False
                continue
            if ch=='"':
                in_str=True
            elif ch=="[":
                depth+=1
            elif ch=="]":
                depth-=1
                if depth==0:
                    candidates.append(text[start:j+1])
                    i=start+1
                    break
        else:
            break
    return candidates

def parse_triples(raw_text):
    """Accept fenced triples, never confuse nested conditions=[] with the result."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("invalid extraction")
    blocks = re.findall(r"```(?:json)?\s*([\s\S]*?)```", raw_text, re.I)
    for block in [*blocks, raw_text]:
        for candidate in [block, *_extract_balanced_arrays(block)]:
            try:
                data = json.loads(_strip_trailing_commas(candidate))
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict):
                data = data.get("triples")
            if isinstance(data, list) and all(isinstance(t, (dict, list)) for t in data):
                return data
    raise ValueError("invalid extraction")\n