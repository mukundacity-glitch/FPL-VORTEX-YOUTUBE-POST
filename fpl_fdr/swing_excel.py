"""Native OOXML formula-linked swing sheets; no extra runner dependencies."""
from html import escape
from .fixture_swing import VIEWS, view, group_rows, valid, GREEN, GREY, RED, FOOTER

NS="http://schemas.openxmlformats.org/spreadsheetml/2006/main"

def formula(row,col,value,expr,style=0):
    from .excel import column
    string=isinstance(value,str) or value is None
    cached=escape(str(value if value is not None else ""))
    return f'<c r="{column(col)}{row}" s="{style}" t="{"str" if string else "n"}"><f>{escape(expr)}</f><v>{cached}</v></c>'

def add_styles(xml):
    # The original five cell styles remain unchanged; only append new styles.
    if '<cellXfs count="5">' not in xml:raise ValueError("Unexpected FDR workbook style contract")
    xml=xml.replace('<fonts count="2">','<fonts count="4">',1).replace('</fonts>',
        '<font><b/><sz val="18"/><color rgb="FFFFFFFF"/><name val="Arial"/></font>'
        '<font><b/><sz val="11"/><color rgb="FF60EAFF"/><name val="Arial"/></font></fonts>',1)
    xml=xml.replace('<cellXfs count="5">','<cellXfs count="7">',1).replace('</cellXfs>',
        '<xf numFmtId="0" fontId="2" fillId="2" borderId="0" xfId="0" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf>'
        '<xf numFmtId="0" fontId="3" fillId="2" borderId="0" xfId="0" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf></cellXfs>',1)
    dxfs=''.join(f'<dxf><font><b/><color rgb="FF{fg[1:]}"/></font><fill><patternFill patternType="solid"><fgColor rgb="FF{bg[1:]}"/><bgColor rgb="FF{bg[1:]}"/></patternFill></fill></dxf>' for bg,fg in (GREEN,GREY,RED))
    return xml.replace('</styleSheet>',f'<dxfs count="3">{dxfs}</dxfs></styleSheet>')

def sheet(payload,spec):
    from .excel import cell,column
    d=view(payload,spec);first,last=d["first"],d["last"]
    weeks=list(range(first,last+1));teams=sorted(payload["teams"],key=lambda t:t["id"])
    grouped=group_rows(payload);start=d["start"];cutoff=d["cutoff"];minimum=d["minimum"]
    # One audit row per team/GW. Explicit source cells are rebuilt every refresh,
    # so manual changes to the numeric FDR also update the workbook immediately.
    base=45;end=base+len(teams)*len(weeks)-1
    by_id={r["team"]["id"]:r for r in d["grid"]}
    candidates={(r["team_id"],r["start"]):r for r in d["all_runs"]}
    winners={};global_rank={}
    for r in d["all_runs"]:winners.setdefault(r["team_id"],r)
    for i,r in enumerate(winners.values(),1):global_rank[(r["team_id"],r["start"])]=i
    within={}
    for run in d["all_runs"]:
        tid=run["team_id"];within.setdefault(tid,[]).append(run["start"])
    rid={(t["id"],w):base+i*len(weeks)+j for i,t in enumerate(teams) for j,w in enumerate(weeks)}
    records=[]
    def literal_row(n,values,style=0,height=24):
        records.append(f'<row r="{n}" ht="{height}" customHeight="1">'+''.join(cell(n,i,v,style) for i,v in enumerate(values))+'</row>')
    literal_row(1,[f"FPL VORTEX | {d['headline']}"],5,35)
    literal_row(2,[f"GW{first}–{last} · Forecast as of {d['as_of']}"],6,25)
    literal_row(3,["Start GW",start,"FDR cutoff",cutoff,"Min run",minimum],6,28)
    literal_row(4,["Rank by longest streak, then lowest fixture-weighted mean FDR, earliest start, club ID. Change B3 / D3 / F3."])
    literal_row(5,["Top 10 distinct clubs · only qualifying runs; empty slots are intentional."],6)
    literal_row(6,["Rank","Club","Start GW","End GW","Streak GWs","Avg FDR","Opponents in run","Fixtures"],1,32)
    for i in range(1,11):
        n=6+i;r=d["targets"][i-1] if i<=len(d["targets"]) else None
        m=f'MATCH(A{n},$O${base}:$O${end},0)'
        def lookup(c):return f'INDEX(${c}${base}:${c}${end},{m})'
        def get(c):return f'IFERROR({lookup(c)},"")'
        fields=[("B",r["team"] if r else ""),("C",r["start"] if r else ""),("end",r["end"] if r else ""),
                ("I",r["length"] if r else ""),("L",r["average"] if r else ""),("P",r["opponents"] if r else ""),("K",r["fixtures"] if r else "")]
        pieces=[cell(n,0,i,6)]
        for j,(c,value) in enumerate(fields,1):
            expr=f'IFERROR({lookup("C")}+{lookup("I")}-1,"")' if c=="end" else get(c)
            pieces.append(formula(n,j,value,expr,2 if c=="L" else 0))
        records.append(f'<row r="{n}" ht="58" customHeight="1">{"".join(pieces)}</row>')
    literal_row(18,["ALL CLUBS · WEEKLY WORST FDR (DGW: all fixtures must qualify). BGW / missing values break the run."],6,30)
    literal_row(19,["Club"]+[f"GW{w}" for w in weeks],1,24)
    for i,t in enumerate(teams):
        n=20+i;pieces=[cell(n,0,t["name"],0)]
        for j,w in enumerate(weeks,1):
            rr=rid[t["id"],w];games=grouped[t["id"],w]
            values=[x.get("overall_fdr") for _,x in games]
            v=max(values) if values and all(valid(x) for x in values) else ""
            pieces.append(formula(n,j,v,f'IF(ISNUMBER(F{rr}),F{rr},"")',2))
        records.append(f'<row r="{n}" ht="26" customHeight="1">{"".join(pieces)}</row>')
    literal_row(40,["Dark green ≤2.0 · grey >2.0–3.0 · red >3.0. Planning cutoff 3.5 includes some red fixtures; not all are strictly easy."],6,32)
    literal_row(41,[FOOTER],0,34)
    literal_row(42,["Formula source: Fixture data!I = overall model-adjusted FDR; F = opponent; W = venue. Source rows rebuilt each scheduled run."],0,32)
    literal_row(43,["AUDIT · filter Candidate length > 0 to see every qualifying window; rank columns show each club's best run."],6,28)
    literal_row(44,["Club ID","Club","GW","Fixture count","FDR sum","Worst FDR","Opponents","Easy flag","Run length","Run FDR sum","Run fixtures","Run avg FDR","Candidate length","Club rank","Overall rank","Run opponents"],1,28)
    for t in teams:
        tid=t["id"];cells=by_id[tid]["cells"]
        for w in weeks:
            n=rid[tid,w];games=grouped[tid,w]
            vals=[r["overall_fdr"] for _,r in games if valid(r.get("overall_fdr"))]
            complete=bool(games) and len(vals)==len(games)
            source=[f"'Fixture data'!I{i}" for i,_ in games]
            args=",".join(source)
            count=f"COUNT({args})" if args else "0"
            condition=f'AND({count}={len(games)},MIN({args})>=1,MAX({args})<=5)' if args else "FALSE"
            worst=f'IF({condition},MAX({args}),"")' if args else '""'
            sumf=f'IF({condition},SUM({args}),0)' if args else '0'
            labelparts=[f"'Fixture data'!F{i}&\"[\"&'Fixture data'!W{i}&\"]\"" for i,_ in games]
            labelf='&" · "&'.join(labelparts) if labelparts else '""'
            label=" · ".join(f"{r['opponent']}[{r.get('venue','?')}]" for _,r in games)
            runweeks=[];j=w
            while j<=last and cells[j]["easy"]:runweeks.append(j);j+=1
            rf=[r for q in runweeks for _,r in grouped[tid,q]]
            length=len(runweeks);rsum=sum(r["overall_fdr"] for r in rf)
            rcount=len(rf);avg=rsum/rcount if rcount else ""
            easy=int(cells[w]["easy"]);can=length if (tid,w) in candidates else 0
            rank=within[tid].index(w)+1 if can else 0;grank=global_rank.get((tid,w),0)
            R=lambda c:f'${c}${base}:${c}${end}'
            nex=lambda c:f"{c}{n+1}" if w<last else "0"
            prev=f"H{n-1}" if w>first else "0"
            clubrank=(f'IF(M{n}=0,0,1+COUNTIFS({R("A")},A{n},{R("M")},">"&M{n})'
                      f'+COUNTIFS({R("A")},A{n},{R("M")},M{n},{R("L")},"<"&L{n})'
                      f'+COUNTIFS({R("A")},A{n},{R("M")},M{n},{R("L")},L{n},{R("C")},"<"&C{n}))')
            globalrank=(f'IF(N{n}<>1,0,1+COUNTIFS({R("N")},1,{R("M")},">"&M{n})'
                        f'+COUNTIFS({R("N")},1,{R("M")},M{n},{R("L")},"<"&L{n})'
                        f'+COUNTIFS({R("N")},1,{R("M")},M{n},{R("L")},L{n},{R("C")},"<"&C{n})'
                        f'+COUNTIFS({R("N")},1,{R("M")},M{n},{R("L")},L{n},{R("C")},C{n},{R("A")},"<"&A{n}))')
            opp=" · ".join(f"{r['opponent']}[{r.get('venue','?')}]" for r in rf)
            oppf=f'IF(H{n}=0,"",G{n}&IF(H{n+1}=1," · "&P{n+1},""))' if w<last else f'IF(H{n}=1,G{n},"")'
            values=[(len(games),str(len(games)),0),(sum(vals) if complete else 0,sumf,2),
                    (max(vals) if complete else "",worst,2),(label,labelf,0),
                    (easy,f'IF(AND(C{n}>=$B$3,ISNUMBER(F{n}),F{n}<=$D$3),1,0)',0),
                    (length,f'IF(H{n}=1,1+{nex("I")},0)',0),
                    (rsum,f'IF(H{n}=1,E{n}+{nex("J")},0)',2),
                    (rcount,f'IF(H{n}=1,D{n}+{nex("K")},0)',0),
                    (avg,f'IF(K{n}>0,J{n}/K{n},"")',2),
                    (can,f'IF(AND(H{n}=1,{prev}=0,I{n}>=$F$3),I{n},0)',0),
                    (rank,clubrank,0),(grank,globalrank,0),(opp,oppf,0)]
            pieces=[cell(n,0,tid),cell(n,1,t["name"]),cell(n,2,w)]
            pieces.extend(formula(n,i,v,expr,st) for i,(v,expr,st) in enumerate(values,3))
            records.append(f'<row r="{n}" ht="26" customHeight="1">{"".join(pieces)}</row>')
    grid_end=column(len(weeks))
    cf=[]
    for ref,anchor in ((f"B20:{grid_end}{19+len(teams)}","B20"),("F7:F16","F7"),(f"F{base}:F{end}",f"F{base}"),(f"L{base}:L{end}",f"L{base}")):
        rules=[f'AND(ISNUMBER({anchor}),{anchor}<=2)',f'AND(ISNUMBER({anchor}),{anchor}>2,{anchor}<=3)',f'AND(ISNUMBER({anchor}),{anchor}>3)']
        cf.append(f'<conditionalFormatting sqref="{ref}">'+''.join(f'<cfRule type="expression" dxfId="{i}" priority="{len(cf)*3+i+1}"><formula>{escape(rule)}</formula></cfRule>' for i,rule in enumerate(rules))+'</conditionalFormatting>')
    # All rows are visible and audit is filterable. Merged title/note rows preserve width.
    merged=[f"A{r}:{grid_end}{r}" for r in (1,2,4,5,18,40,41,42,43)]
    merge='<mergeCells count="'+str(len(merged))+'">'+''.join(f'<mergeCell ref="{r}"/>' for r in merged)+'</mergeCells>'
    # A compact summary with opponents wrapping across merged G:K would collide
    # with audit columns; instead keep wide G and P, and retain per-GW numeric cells.
    cols='<col min="1" max="1" width="23" customWidth="1"/><col min="2" max="6" width="16" customWidth="1"/><col min="7" max="7" width="54" customWidth="1"/><col min="8" max="15" width="14" customWidth="1"/><col min="16" max="16" width="54" customWidth="1"/><col min="17" max="25" width="14" customWidth="1"/>'
    validation=f'<dataValidations count="3"><dataValidation type="whole" operator="between" sqref="B3" showErrorMessage="1"><formula1>{first}</formula1><formula2>39</formula2></dataValidation><dataValidation type="decimal" operator="between" sqref="D3" showErrorMessage="1"><formula1>1</formula1><formula2>5</formula2></dataValidation><dataValidation type="whole" operator="between" sqref="F3" showErrorMessage="1"><formula1>5</formula1><formula2>24</formula2></dataValidation></dataValidations>'
    return f'<worksheet xmlns="{NS}"><sheetViews><sheetView workbookViewId="0" showGridLines="0"><pane ySplit="6" topLeftCell="A7" state="frozen"/></sheetView></sheetViews><cols>{cols}</cols><sheetData>{"".join(records)}</sheetData><autoFilter ref="A44:P{end}"/>{merge}{"".join(cf)}{validation}<pageMargins left="0.25" right="0.25" top="0.5" bottom="0.5" header="0.2" footer="0.2"/></worksheet>'
