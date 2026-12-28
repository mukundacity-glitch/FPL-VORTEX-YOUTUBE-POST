"""Append complete report data to the existing formula-linked FDR workbook."""
import csv
import json
import zipfile
from xml.etree import ElementTree as ET

from .excel import cell

NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
DOCREL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
CONTENT = 'http://schemas.openxmlformats.org/package/2006/content-types'


def flatten(value, prefix=''):
    if isinstance(value, dict) and value:
        for key, item in value.items():
            yield from flatten(item, f'{prefix}.{key}' if prefix else str(key))
    elif isinstance(value, list) and value:
        for index, item in enumerate(value):
            yield from flatten(item, f'{prefix}[{index}]')
    else:
        yield prefix, json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value


def sheet(rows):
    records = []
    for rn, values in enumerate(rows, 1):
        if rn > 1048576:
            raise ValueError('Report exceeds the Excel row limit')
        if any(isinstance(v, str) and len(v) > 32767 for v in values):
            raise ValueError('Report exceeds the Excel cell limit')
        records.append(f'<row r="{rn}">'+''.join(cell(rn, col, value) for col, value in enumerate(values))+'</row>')
    return (f'<worksheet xmlns="{NS}"><sheetViews><sheetView workbookViewId="0">'
            '<pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews>'
            '<cols><col min="1" max="1" width="60" customWidth="1"/>'
            '<col min="2" max="20" width="28" customWidth="1"/></cols>'
            f'<sheetData>{"".join(records)}</sheetData></worksheet>')


def build(source, destination, boards):
    with zipfile.ZipFile(source) as original:
        parts = {name: original.read(name) for name in original.namelist()}
    workbook = ET.fromstring(parts['xl/workbook.xml'])
    sheets = workbook.find(f'{{{NS}}}sheets')
    relations = ET.fromstring(parts['xl/_rels/workbook.xml.rels'])
    types = ET.fromstring(parts['[Content_Types].xml'])
    used = {r.attrib['Id'] for r in relations}
    index = max(int(s.attrib['sheetId']) for s in sheets)
    entries = [('Pack index', [['Number', 'Report', 'PNG', 'Post characters', 'Source GW']] +
               [[b['number'], b['label'], b['filename'], len(b['post']), b['gw']] for b in boards])]
    for board in boards:
        if not board.get('sources'):
            continue  # Original FDR worksheets and formulas are preserved intact.
        rows = [['FPL VORTEX', board['label']], ['Gameweek', board['gw']],
                ['Post', board['post']], ['Source field', 'Value']]
        for path in board['sources']:
            if path.suffix == '.csv':
                with path.open(newline='', encoding='utf-8') as stream:
                    rows.append([path.name])
                    rows.extend(csv.reader(stream))
            else:
                rows.extend(flatten(json.loads(path.read_text()), path.name))
        entries.append((f"{board['number']} {board['label']}"[:31], rows))
    for label, rows in entries:
        index += 1
        rid = f'pack{index}'
        if rid in used or f'xl/worksheets/pack{index}.xml' in parts:
            raise ValueError('Duplicate workbook relationship')
        used.add(rid)
        ET.SubElement(sheets, f'{{{NS}}}sheet', {'name': label, 'sheetId': str(index), f'{{{DOCREL}}}id': rid})
        target = f'worksheets/pack{index}.xml'
        ET.SubElement(relations, f'{{{REL}}}Relationship', {'Id': rid, 'Type': DOCREL+'/worksheet', 'Target': target})
        ET.SubElement(types, f'{{{CONTENT}}}Override', {'PartName': '/xl/'+target, 'ContentType': 'application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml'})
        parts['xl/'+target] = sheet(rows).encode()
    for name, root in (('xl/workbook.xml', workbook), ('xl/_rels/workbook.xml.rels', relations), ('[Content_Types].xml', types)):
        parts[name] = ET.tostring(root, encoding='utf-8', xml_declaration=True)
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as output:
        for name, content in parts.items():
            output.writestr(name, content)
