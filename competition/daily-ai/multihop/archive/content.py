import io
import re
import zipfile
from bisect import bisect_right, bisect_left

MAX_CHARS = 1_000_000
def sections(ext, body):
    stream = io.BytesIO(body)
    if ext in {"docx","xlsx"}:
        with zipfile.ZipFile(stream) as archive:
            members = archive.infolist()
            if len(members)>5000 or sum(i.file_size for i in members)>32_000_000:
                raise ValueError("archive too large")
        stream.seek(0)
    if ext == "pdf":
        from pypdf import PdfReader
        reader=PdfReader(stream)
        if reader.is_encrypted or len(reader.pages)>300:
            raise ValueError("unsupported PDF")
        for n,page in enumerate(reader.pages,1):
            yield 0,"",f"第{n}页",page.extract_text() or ""
    elif ext == "doc":
        import subprocess
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/"source.doc"
            src.write_bytes(body)
            result=subprocess.run(["antiword","-m","UTF-8.txt",str(src)],stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL,timeout=20,check=True)
            for n,line in enumerate(result.stdout.decode("utf8").splitlines(),1):
                yield 0,"",f"第{n}段",line
    elif ext == "xls":
        import xlrd
        book=xlrd.open_workbook(file_contents=body,on_demand=True)
        try:
            for name in book.sheet_names():
                sheet=book.sheet_by_name(name)
                if sheet.nrows>50000:raise ValueError("sheet too large")
                yield 1,name,name,""
                for i in range(sheet.nrows):
                    yield 0,"",f"{name} 第{i+1}行"," | ".join(str(v) for v in sheet.row_values(i) if v!="")
                book.unload_sheet(name)
        finally:book.release_resources()
    elif ext == "docx":
        from docx import Document
        from docx.table import Table
        for i,block in enumerate(Document(stream).iter_inner_content(),1):
            if isinstance(block,Table):
                for n,row in enumerate(block.rows,1):
                    yield 0,"",f"块{i}表格第{n}行"," | ".join(cell.text for cell in row.cells)
            else:
                match=re.match(r"Heading ([1-9])",block.style.name or "")
                yield int(match[1]) if match else 0,block.text,f"第{i}段",block.text
    elif ext == "xlsx":
        from openpyxl import load_workbook
        book=load_workbook(stream,read_only=True,data_only=True,keep_links=False)
        try:
            for sheet in book:
                yield 1,sheet.title,sheet.title,""
                for i,row in enumerate(sheet.values,1):
                    if i>50000: raise ValueError("sheet too large")
                    yield 0,"",f"{sheet.title} 第{i}行"," | ".join(str(v) for v in row if v is not None)
        finally: book.close()
    elif ext in {"txt","md"}:
        for i,line in enumerate(body.decode("utf-8-sig").splitlines(),1):
            m=re.match(r"^(#{1,6})\s+(.+)",line) if ext=="md" else None
            yield len(m[1]) if m else 0,m[2] if m else "",f"第{i}段",line
    else: raise ValueError("unsupported format")

def chunks(ext, body, width=880, overlap=120):
    if not 0<=overlap<width:raise ValueError("invalid window")
    hierarchy=[]
    parts=[]
    total=0
    def windows():
        text="\n".join(piece for _,piece in parts)
        starts=[];ends=[];at=0
        for _,piece in parts:
            starts.append(at);at+=len(piece);ends.append(at);at+=1
        for start in range(0,len(text),width-overlap):
            stop=min(start+width,len(text))
            left=min(bisect_right(ends,start),len(parts)-1)
            right=max(left,bisect_left(starts,stop)-1)
            location=parts[left][0] if left==right else parts[left][0]+" 至 "+parts[right][0]
            yield {"text":text[start:stop],"heading":" / ".join(t for _,t in hierarchy),"location":location}
            if stop==len(text):break
    for level,title,location,text in sections(ext,body):
        total+=len(text)
        if total>MAX_CHARS: raise ValueError("document text too large")
        if level:
            yield from windows()
            parts.clear()
            hierarchy=[entry for entry in hierarchy if entry[0]<level]+[(level,title)]
        elif text.strip():
            parts.append((location,text.strip()))
    yield from windows()

def keywords(text):
    return re.findall(r"[a-z0-9_]+|[\u3400-\u9fff]",text.lower())

def rrf(*rankings):
    scores={}
    for ranking in rankings:
        for rank,point in enumerate(dict.fromkeys(ranking),1):
            scores[point]=scores.get(point,0)+1/(60+rank)
    return sorted(scores,key=scores.get,reverse=True)
