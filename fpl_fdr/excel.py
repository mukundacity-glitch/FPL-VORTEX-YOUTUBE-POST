"""Portable XLSX export using Python's OOXML/ZIP standard library only.

No Excel engine or Node runtime is required on the scheduled Python runner.
Formula caches are computed from the same source rows and Excel recalculates on open.
"""
from __future__ import annotations

import base64
import html
import io
import zipfile
from pathlib import Path
from statistics import mean
from xml.etree import ElementTree as ET

from PIL import Image

from .render import aggregate, ordered_teams
from .views import definitions, eligible


def column(index: int) -> str:
    """Convert a zero-based column index to an Excel column name."""
    result = ""
    index += 1
    while index:
        index, digit = divmod(index - 1, 26)
        result = chr(65 + digit) + result
    return result


def cell(row: int, col: int, value, style: int = 0, formula: str | None = None) -> str:
    """Escape literal strings and supply cached numeric results for formulas."""
    ref = f'{column(col)}{row}'
    if formula:
        return f'<c r="{ref}" s="{style}"><f>{html.escape(formula)}</f><v>{value}</v></c>'
    if value is None:
        return f'<c r="{ref}" s="{style}"/>'
    if isinstance(value, bool):
        value = int(value)
    if isinstance(value, (int, float)):
        return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{html.escape(str(value))}</t></is></c>'


def export(payload: dict, output: Path, config: dict, assets: dict) -> Path:
    """Create five full-range views plus traceable fixture, schedule and metric data."""
    views = definitions(payload,config)
    names = ['Full season','Rolling 8','Schedule'] + ['Fixture data', 'Calendar', 'Backtest']
    ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    sheets, drawings = [], []
    for view in views:
        weeks = view['weeks']; kind = view['kind']
        first, last = (weeks[0],weeks[-1]) if weeks else (0,0)
        rows = [r for r in payload['rows'] if r['gameweek'] in weeks]
        teams = ordered_teams(payload,weeks,kind)
        records, merges = [], []
        def add(rn, values, styles=None, height=28):
            records.append(f'<row r="{rn}" ht="{height}" customHeight="1">' + ''.join(cell(rn, i, v, styles[i] if styles else 0) for i, v in enumerate(values)) + '</row>')
        add(1, ['FPL VORTEX', f"{payload['season']} GW{first}–{last}", payload['as_of_utc'], payload['model_version']], height=32)
        add(2, ['FT = actual score; past FDR = reconstructed forecast. Season Avg excludes played. Rest PL-only unless ALL CLUB.'])
        headers = ['Logo', 'Team']
        for week in weeks:
            headers += [f'GW{week} FDR', 'Proj Goals', 'CS Odds %'] if kind=='rolling' else [f'GW{week} fixture / FDR' if kind=='season' else f'GW{week} schedule / rest']
        headers += ['Avg FDR'] + (['Avg Proj Goals', 'Avg CS Odds %'] if kind=='rolling' else [])
        add(4, headers, [1] * len(headers), height=30)
        draw = []
        for index, team in enumerate(teams):
            rn = index + 5
            teamrows = [r for r in rows if r['team_id'] == team['id']]
            values = ['', team['name']]
            styles = [0, 0]
            for week in weeks:
                games = [r for r in teamrows if r['gameweek'] == week]
                def label(r):
                    text = f"{r['opponent']}[{r['venue']}]\n{r['overall_fdr']:g} (A{r['attack_fdr']} D{r['defence_fdr']})"
                    if r.get('finished'):
                        text += f"\nFT {r.get('actual_goals_for','?')}–{r.get('actual_goals_against','?')}"
                    if kind=='schedule':
                        days=r.get('rest_days')
                        text += f"\n{r.get('kickoff') or 'DATE TBC'}\nRest {days if days is not None else '?'} days / {r.get('rest_basis','unknown')}"
                        text += ''.join(f"\n{e['type']} {e.get('opponent','')} {e['start_utc']}" for e in r.get('schedule_events',[]))
                    return text
                fdr = '\n'.join(label(r) for r in games) or 'BLANK / check unassigned fixtures'
                values += [fdr]
                styles += [4 if games and max(r['overall_fdr'] for r in games) >= config['hard_band'] else 0]
                if kind=='rolling':
                    values += [sum(r['projected_goals'] for r in games), mean(r['cs_probability'] for r in games) if games else None]
                    styles += [2,3]
            counted = eligible(teamrows,kind)
            avg = aggregate(counted, weeks) if weeks else {'fdr':None,'goals':0,'cs':None}
            avg['goals'] = mean(r['projected_goals'] for r in counted) if counted else None
            count = 3 if kind=='rolling' else 1
            values += [avg['fdr']] + ([avg['goals'],avg['cs']] if kind=='rolling' else [])
            styles += [2] + ([2,3] if kind=='rolling' else [])
            body = ''.join(cell(rn, col, v, styles[col]) for col, v in enumerate(values[:-count]))
            end = len(payload['rows']) + 1
            criteria = f"'Fixture data'!$D$2:$D${end},{team['id']},'Fixture data'!$C$2:$C${end},\">={first}\",'Fixture data'!$C$2:$C${end},\"<={last}\""
            if kind=='season':
                criteria += f",'Fixture data'!$Q$2:$Q${end},0"
            for offset, key, sourcecol in ([(0,'fdr','I'), (1,'goals','J'), (2,'cs','K')] if kind=='rolling' else [(0,'fdr','I')]):
                if avg[key] is None:
                    body += cell(rn, len(values)-count+offset, None, styles[-count+offset])
                else:
                    formula = f"AVERAGEIFS('Fixture data'!${sourcecol}$2:${sourcecol}${end},{criteria})"
                    body += cell(rn, len(values)-count+offset, avg[key], styles[-count+offset], formula)
            records.append(f'<row r="{rn}" ht="{(120 if kind=="schedule" else 60 if kind=="season" else 42) * max(1,max((len([r for r in teamrows if r["gameweek"]==w]) for w in weeks),default=1))}" customHeight="1">{body}</row>')
            uri = assets['badges'].get(str(team['id']))
            if uri:
                draw.append((uri, rn - 1, 0, 30, 30))
        sheet = f'<worksheet xmlns="{ns}" xmlns:r="{rel}"><sheetViews><sheetView workbookViewId="0" showGridLines="0"><pane xSplit="2" ySplit="4" topLeftCell="C5" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="1" width="6" customWidth="1"/><col min="2" max="2" width="23" customWidth="1"/><col min="3" max="{len(headers)}" width="15" customWidth="1"/></cols><sheetData>{"".join(records)}</sheetData><autoFilter ref="A4:{column(len(headers)-1)}{len(teams)+4}"/><pageMargins left="0.25" right="0.25" top="0.5" bottom="0.5" header="0.2" footer="0.2"/><pageSetup orientation="landscape" paperSize="9"/>'
        if draw:
            sheet += '<drawing r:id="rId1"/>'
        sheets.append(sheet + '</worksheet>')
        drawings.append(draw)
    source_headers = ['season','fixture_id','gameweek','team_id','team','opponent','attack_fdr','defence_fdr','overall_fdr','projected_goals','cs_probability','as_of_utc','source','model_version','status','market_weight','finished','actual_goals_for','actual_goals_against','rest_days','rest_basis','market_as_of_utc','venue']
    raw_tables = [[source_headers] + [[r.get(k) for k in source_headers] for r in payload['rows']]]
    cal_headers = ['gameweek','team','fixtures_in_gw','gw_type','reason_code','reason_detail','first_detected_utc','last_confirmed_utc','schedule_confidence']
    raw_tables += [[cal_headers] + [[r.get(k) for k in cal_headers] for r in payload['calendar']]]
    metric_rows = [['Metric','Baseline','Challenger raw','Challenger calibrated']]
    for key in ('goals_mae','goals_rmse','cs_brier','cs_log_loss','home_goal_bias','away_goal_bias','expected_vs_actual_league_points_spearman'):
        metric_rows.append([key]+[payload['backtest'].get('metrics',{}).get(m,{}).get(key) for m in ('baseline','challenger_raw','challenger_calibrated')])
    metric_rows += [['Selected',payload['backtest']['selected']],['Evaluation',payload['backtest']['status']]]
    raw_tables.append(metric_rows)
    for values in raw_tables:
        rows_xml = ''.join(f'<row r="{ri+1}">' + ''.join(cell(ri+1, ci, v, 1 if ri==0 else 0) for ci,v in enumerate(row)) + '</row>' for ri,row in enumerate(values))
        sheets.append(f'<worksheet xmlns="{ns}"><sheetViews><sheetView workbookViewId="0" showGridLines="0"><pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="20" width="24" customWidth="1"/></cols><sheetData>{rows_xml}</sheetData></worksheet>')
        drawings.append([])
    from .fixture_swing import VIEWS as swing_views
    from .swing_excel import sheet as swing_sheet, add_styles
    for spec in swing_views:
        names.append(spec[1])
        sheets.append(swing_sheet(payload,spec))
        drawings.append([])
    workbook = f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets>' + ''.join(f'<sheet name="{name}" sheetId="{i+1}" r:id="rId{i+1}"/>' for i,name in enumerate(names)) + '</sheets><calcPr calcMode="auto" fullCalcOnLoad="1" forceFullCalc="1"/></workbook>'
    styles = f'''<styleSheet xmlns="{ns}"><numFmts count="2"><numFmt numFmtId="164" formatCode="0.00"/><numFmt numFmtId="165" formatCode="0%"/></numFmts><fonts count="2"><font><sz val="10"/><color rgb="FFF6F5FA"/><name val="Arial"/></font><font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Arial"/></font></fonts><fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF000000"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFAB173D"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="5">''' + ''.join(f'<xf numFmtId="{fmt}" fontId="{font}" fillId="{fill}" borderId="0" xfId="0" applyAlignment="1" applyNumberFormat="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>' for fmt,font,fill in [(0,0,2),(0,1,3),(164,0,2),(165,0,2),(0,1,3)]) + '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'
    styles = add_styles(styles)
    types = '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' + ''.join(f'<Override PartName="/xl/worksheets/sheet{i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(len(sheets))) + ''.join(f'<Override PartName="/xl/drawings/drawing{i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>' for i,d in enumerate(drawings) if d) + '</Types>'
    output.mkdir(parents=True, exist_ok=True)
    path = output / 'FPL-FDR.xlsx'
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',types)
        z.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr('xl/workbook.xml',workbook)
        z.writestr('xl/styles.xml',styles)
        z.writestr('xl/_rels/workbook.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(f'<Relationship Id="rId{i+1}" Type="{rel}/worksheet" Target="worksheets/sheet{i+1}.xml"/>' for i in range(len(sheets)))+f'<Relationship Id="rId{len(sheets)+1}" Type="{rel}/styles" Target="styles.xml"/></Relationships>')
        image_index = 0
        for index, xml in enumerate(sheets,1):
            z.writestr(f'xl/worksheets/sheet{index}.xml',xml)
            if not drawings[index-1]:
                continue
            z.writestr(f'xl/worksheets/_rels/sheet{index}.xml.rels',f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{rel}/drawing" Target="../drawings/drawing{index}.xml"/></Relationships>')
            anchors, relationships = [], []
            for j,(uri,row,col,width,height) in enumerate(drawings[index-1],1):
                image_index += 1
                image = Image.open(io.BytesIO(base64.b64decode(uri.split(',',1)[1]))).convert('RGBA')
                buf = io.BytesIO(); image.save(buf,format='PNG')
                z.writestr(f'xl/media/image{image_index}.png',buf.getvalue())
                relationships.append(f'<Relationship Id="rId{j}" Type="{rel}/image" Target="../media/image{image_index}.png"/>')
                anchors.append(f'<xdr:oneCellAnchor><xdr:from><xdr:col>{col}</xdr:col><xdr:colOff>60000</xdr:colOff><xdr:row>{row}</xdr:row><xdr:rowOff>60000</xdr:rowOff></xdr:from><xdr:ext cx="{width*9525}" cy="{height*9525}"/><xdr:pic><xdr:nvPicPr><xdr:cNvPr id="{j}" name="Club badge {j}"/><xdr:cNvPicPr/></xdr:nvPicPr><xdr:blipFill><a:blip r:embed="rId{j}"/><a:stretch><a:fillRect/></a:stretch></xdr:blipFill><xdr:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{width*9525}" cy="{height*9525}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr></xdr:pic><xdr:clientData/></xdr:oneCellAnchor>')
            z.writestr(f'xl/drawings/drawing{index}.xml',f'<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="{rel}">'+''.join(anchors)+'</xdr:wsDr>')
            z.writestr(f'xl/drawings/_rels/drawing{index}.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(relationships)+'</Relationships>')
    with zipfile.ZipFile(path) as z:
        if z.testzip():
            raise ValueError('Invalid XLSX ZIP')
        for name in z.namelist():
            if name.endswith('.xml') or name.endswith('.rels'):
                ET.fromstring(z.read(name))
    return path
