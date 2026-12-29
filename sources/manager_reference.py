"""Shortcut reference sheets and their PDF output."""
from __future__ import annotations

import json
import time
from pathlib import Path

import manager_actions
import manager_catalog
import manager_components
import manager_controllers
import manager_core as core
import manager_keyboard


def controller_reference_entries(which, live_actions, *, include_inactive=False):
    rows=[]
    for binding in manager_controllers.controller_bindings(which):
        enabled=binding.get('enabled',True)
        available=binding.get('action') in live_actions
        if not include_inactive and not (enabled and available):
            continue
        buttons=list(binding['buttons'])
        row={'buttons':' + '.join(buttons),'tokens':buttons,
             'action':binding['name'] or binding['action'],
             'hold':f"{int(binding.get('hold_ms',0)) / 1000:.2f}s"}
        if include_inactive:
            row.update(enabled=enabled,available=available)
        rows.append(row)
    return rows


def shortcut_reference():
    """Saved enabled bindings only, with hardware-independent button identities."""
    sections=[]
    live_actions=set(manager_actions.selectable_actions())
    hot=manager_keyboard.get_hotkeys()
    keyboard=[]
    for binding in hot['bindings']:
        if binding.get('enabled',True) and binding.get('action') in live_actions:
            mods=[m.title() for m in ('CTRL','ALT','SHIFT') if m in binding['modifiers']]
            keyboard.append({'buttons':' + '.join([*mods,binding['key']]),
                             'tokens':[], 'action':binding.get('name') or binding['action'], 'hold':f"{binding['hold_ms']/1000:.2f}s"})
    state=manager_components.installed_components()
    if state['keyboard']:
        sections.append({'id':'keyboard','title':'Keyboard','entries':keyboard})
    for which in manager_controllers.controller_order() if core.installed_universal() else ():
        sections.append({'id':which,'title':manager_controllers.CONTROLLER_LABELS[which],
                         'entries':controller_reference_entries(which,live_actions)})
    ssh=manager_catalog.ssh_command_catalog() if state['ssh'] else {'groups':[]}
    ssh_entries=[]
    for group in ssh['groups']:
        for entry in group['entries']:
            ssh_entries.append({'buttons':entry.get('shortCommand') or entry['command'], 'tokens':[],
                'action':group['title']+' · '+entry['name'], 'hold':'',
                'group':group['title'], 'description':entry['description'],
                'input':entry['input'], 'risk':entry['risk'],
                'fallback': entry['command'] if entry.get('shortCommand') else ''})
    if state['ssh']:
        sections.append({'id':'ssh','title':'SSH Commands', 'entries':ssh_entries})
    return {'title':'Bazzite Companion — Current Configuration','sections':sections,
            'generated':time.strftime('%Y-%m-%d %H:%M')}


def select_reference_sections(doc,keys):
    allowed={s['id'] for s in doc['sections']}
    if (not isinstance(keys,list) or not keys
            or any(not isinstance(k,str) or k not in allowed for k in keys)
            or len(keys)!=len(set(keys))):
        raise ValueError('Select one or more valid, unique reference sections')
    return {**doc,'sections':[s for s in doc['sections'] if s['id'] in keys]}


def controller_glyphs():
    return json.loads(Path(__file__).with_name('button_glyphs.json').read_text(encoding='utf-8'))


def reference_pdf(doc):
    """Produce a printable, searchable A4 PDF using only Python's stdlib."""
    import unicodedata

    def ascii_text(value):
        chars=unicodedata.normalize('NFKD',str(value))
        return ''.join(c if 32<=ord(c)<127 else '-' for c in chars)

    def pdf_string(value):
        return (ascii_text(value).replace('\\','\\\\')
                .replace('(','\\(').replace(')','\\)'))

    streams=[]
    commands=[]
    y=0
    page_num=0
    def txt(text,x,y,size=10,bold=False,rgb=(0.10,0.17,0.28)):
        col=' '.join(f'{n:.3f}' for n in rgb)
        font='F2' if bold else 'F1'
        commands.extend([f'{col} rg',f'BT /{font} {size} Tf 1 0 0 1 {x:.1f} {y:.1f} Tm ({pdf_string(text)}) Tj ET'])

    def rect(x,y,w,h,rgb):
        col=' '.join(f'{n:.3f}' for n in rgb)
        commands.append(f'{col} rg {x:.1f} {y:.1f} {w:.1f} {h:.1f} re f')

    def stroke_line(x1,y1,x2,y2,rgb=(0.10,0.23,0.39),width=1.6):
        col=' '.join(f'{n:.3f}' for n in rgb)
        commands.append(f'{col} RG {width:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S')

    def circle(cx,cy,r,filled=False):
        # Four cubic arcs; no external fonts or image assets required.
        c=r*0.552284749831
        commands.append((f'{cx+r:.2f} {cy:.2f} m '
            f'{cx+r:.2f} {cy+c:.2f} {cx+c:.2f} {cy+r:.2f} {cx:.2f} {cy+r:.2f} c '
            f'{cx-c:.2f} {cy+r:.2f} {cx-r:.2f} {cy+c:.2f} {cx-r:.2f} {cy:.2f} c '
            f'{cx-r:.2f} {cy-c:.2f} {cx-c:.2f} {cy-r:.2f} {cx:.2f} {cy-r:.2f} c '
            f'{cx+c:.2f} {cy-r:.2f} {cx+r:.2f} {cy-c:.2f} {cx+r:.2f} {cy:.2f} c '+('f' if filled else 'S')))

    # Use the exact 32x32 vectors exported to both browser interfaces.
    # PDF uses the same controller symbols as the KDE and Remote previews.
    glyph_catalog=controller_glyphs()

    def glyph(which,token,x,y):
        ops=glyph_catalog.get(which,{}).get(token)
        if ops is None:
            ops=[['r',5,9,22,14],['t',str(token)]]
        width=28
        rect(x,y-7,width,21,(0.88,0.93,0.99))
        commands.append('0.08 0.22 0.40 RG 0.08 0.22 0.40 rg 1.45 w')
        xx=lambda n:x+2+float(n)/32*24
        yy=lambda n:y+13-float(n)/32*20
        for op in ops:
            if op[0]=='l':
                stroke_line(xx(op[1]),yy(op[2]),xx(op[3]),yy(op[4]),width=1.5)
            elif op[0]=='r':
                commands.append(f'{xx(op[1]):.2f} {yy(op[2]+op[4]):.2f} {op[3]/32*24:.2f} {op[4]/32*20:.2f} re S')
            elif op[0]=='c':
                circle(xx(op[1]),yy(op[2]),op[3]/32*20,False)
            elif op[0]=='p':
                points=[(xx(op[i]),yy(op[i+1])) for i in range(1,len(op),2)]
                commands.append(' '.join(([f'{points[0][0]:.2f} {points[0][1]:.2f} m'] +
                            [f'{px:.2f} {py:.2f} l' for px,py in points[1:]] + ['h S'])))
            elif op[0]=='t':
                text=str(op[1])
                sz=6 if len(text)>2 else 8
                # Helvetica Bold is embedded in the reference PDF resource table.
                txt(text,x+width/2-len(text)*sz*.32,y+1,sz,True)
        return width

    def button_chord(row,which,x,y):
        if which=='keyboard' or not row.get('tokens'):
            txt(row['buttons'][:36],x,y,10,True)
            return
        for index,token in enumerate(row.get('tokens',[])):
            if index:
                txt('+',x+2,y,10,True)
                x+=14
            x+=glyph(which,token,x,y)+4

    def new_page():
        nonlocal page_num, commands, y
        if commands:
            streams.append(('\n'.join(commands)+'\n').encode('ascii'))
        page_num+=1
        commands=[]
        rect(0,769,595,73,(0.10,0.17,0.28))
        txt('BAZZITE COMPANION',42,805,17,True,(1,1,1))
        txt('Current saved configuration  |  '+doc['generated'],42,785,9,False,(0.73,0.85,0.99))
        txt('Page '+str(page_num),522,785,9,False,(0.73,0.85,0.99))
        y=743

    new_page()
    for section in doc['sections']:
        rows=section['entries'] or [{'buttons':'No shortcuts assigned','tokens':[], 'action':'','hold':''}]
        if section['id']=='ssh':
            # SSH commands are not controller chords. Print full commands on
            # separate lines; never truncate arguments or substitute glyphs.
            import textwrap
            if y<112:
                new_page()
            rect(42,y-13,511,28,(0.85,0.91,0.98))
            txt(section['title'],52,y-4,12,True,(0.11,0.27,0.48))
            y-=43
            for row_index,row in enumerate(rows):
                command=str(row['buttons'])
                input_note=str(row.get('input','')).strip()
                # Full literal command, plus explicit phone input mode (iOS vs Android).
                # Wrapping avoids clipping long user-customized display commands.
                lines=textwrap.wrap(command,width=87,break_long_words=True,break_on_hyphens=False) or ['']
                note_lines=textwrap.wrap('Input: '+input_note,width=98,break_long_words=True,break_on_hyphens=False) if input_note else []
                if row.get('fallback'):
                    note_lines+=textwrap.wrap('Full command: '+row['fallback'],width=98,break_long_words=True,break_on_hyphens=False)
                height=21+(len(lines)+len(note_lines))*12
                if y-height<54:
                    new_page()
                    rect(42,y-13,511,26,(0.85,0.91,0.98))
                    txt(section['title']+' (continued)',52,y-4,11,True,(0.11,0.27,0.48))
                    y-=39
                if row_index%2==0:
                    rect(42,y-height+12,511,height+5,(0.967,0.976,0.992))
                txt(row['action'][:78],52,y-3,9,True,(0.11,0.27,0.48))
                y-=13
                for line in lines:
                    txt(line,59,y-3,8,False)
                    y-=12
                for line in note_lines:
                    txt(line,59,y-3,7,False,(0.34,0.43,0.54))
                    y-=12
                y-=8
            y-=9
            continue
        if y - (42 + len(rows)*23 + 12) < 54:
            new_page()
        rect(42,y-13,511,28,(0.85,0.91,0.98))
        txt(section['title'],52,y-4,12,True,(0.11,0.27,0.48))
        y-=42
        for i,row in enumerate(rows):
            if y-19<54:
                new_page()
                rect(42,y-13,511,26,(0.85,0.91,0.98))
                txt(section['title']+' (continued)',52,y-4,11,True,(0.11,0.27,0.48))
                y-=40
            if i%2==0:
                rect(42,y-10,511,21,(0.967,0.976,0.992))
            button_chord(row,section['id'],52,y-3)
            txt(row['action'][:42],245,y-3,10,False)
            txt(row['hold'],517,y-3,9,False,(0.35,0.43,0.53))
            y-=23
        y-=12
    streams.append(('\n'.join(commands)+'\n').encode('ascii'))

    objects=[]
    def obj(data):
        objects.append(data)
        return len(objects)
    obj(b'<< /Type /Catalog /Pages 2 0 R >>')
    pages_id=obj(b'')
    regular_id=obj(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    bold_id=obj(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>')
    page_numbers=[]
    for stream in streams:
        content_id=obj(b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'endstream')
        page_id=obj((f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] '
                     f'/Resources << /Font << /F1 {regular_id} 0 R /F2 {bold_id} 0 R >> >> '
                     f'/Contents {content_id} 0 R >>').encode())
        page_numbers.append(page_id)
    objects[pages_id-1]=(f'<< /Type /Pages /Count {len(page_numbers)} /Kids ['.encode()+
                        b' '.join(str(i).encode()+b' 0 R' for i in page_numbers)+b'] >>')
    pdf=bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets=[]
    for i,item in enumerate(objects,1):
        offsets.append(len(pdf))
        pdf.extend(f'{i} 0 obj\n'.encode()+item+b'\nendobj\n')
    xref=len(pdf)
    pdf.extend(f'xref\n0 {len(objects)+1}\n0000000000 65535 f \n'.encode())
    for pos in offsets:
        pdf.extend(f'{pos:010d} 00000 n \n'.encode())
    pdf.extend(f'trailer << /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(pdf)
