"""Render one Markdown source to PDF. No report prose or diagram labels live here."""
import argparse
import html
import json
import math
from pathlib import Path
import re
import textwrap

import reportlab
from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Frame, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle, XPreformatted
from reportlab.platypus.tableofcontents import TableOfContents
from pypdf import PdfReader

PAGE_W,PAGE_H=A4
MARGIN=22*mm
WIDTH=PAGE_W-2*MARGIN
INK=colors.HexColor('#163347')
ACCENT=colors.HexColor('#147d83')
MUTED=colors.HexColor('#52616b')


def register_fonts():
    win=Path('C:/Windows/Fonts')
    if (win/'arial.ttf').exists():
        files={'Text':win/'arial.ttf','TextBold':win/'arialbd.ttf','TextItalic':win/'ariali.ttf','Code':win/'consola.ttf'}
    else:
        bundled=Path(reportlab.__file__).parent/'fonts'
        files={'Text':bundled/'Vera.ttf','TextBold':bundled/'VeraBd.ttf','TextItalic':bundled/'VeraIt.ttf','Code':bundled/'Vera.ttf'}
    for name,file in files.items():pdfmetrics.registerFont(TTFont(name,str(file)))
    pdfmetrics.registerFontFamily('Text',normal='Text',bold='TextBold',italic='TextItalic',boldItalic='TextBold')


def make_styles():
    return {
        'cover':ParagraphStyle('Cover',fontName='TextBold',fontSize=28,leading=34,textColor=INK,spaceAfter=18),
        'subtitle':ParagraphStyle('Subtitle',fontName='Text',fontSize=14,leading=20,textColor=MUTED,spaceAfter=22),
        'h1':ParagraphStyle('Heading1',fontName='TextBold',fontSize=16,leading=21,textColor=INK,spaceBefore=15,spaceAfter=10,keepWithNext=True),
        'h2':ParagraphStyle('Heading2',fontName='TextBold',fontSize=11.5,leading=16,textColor=ACCENT,spaceBefore=11,spaceAfter=6,keepWithNext=True),
        'toc_title':ParagraphStyle('TOCTitle',fontName='TextBold',fontSize=18,leading=23,textColor=INK,spaceAfter=12),
        'body':ParagraphStyle('Body',fontName='Text',fontSize=9.6,leading=14,spaceAfter=7,splitLongWords=True),
        'table':ParagraphStyle('Cell',fontName='Text',fontSize=8,leading=11,splitLongWords=True),
        'code':ParagraphStyle('Code',fontName='Code',fontSize=7.4,leading=10,spaceAfter=9),
    }


def inline_chunks(source):
    return re.split(r'(`[^`]+`|\[[^\]\n]+\]\(https://[^\s)]+\))',source)


def inline(source):
    # Escape prose, then apply only formatting explicitly requested in Markdown.
    chunks=inline_chunks(source)
    rendered=[]
    for chunk in chunks:
        link=re.fullmatch(r'\[([^\]\n]+)\]\((https://[^\s)]+)\)',chunk)
        if chunk.startswith('`') and chunk.endswith('`'):
            rendered.append('<font name="Code">'+html.escape(chunk[1:-1])+'</font>')
        elif link:
            rendered.append('<link color="#147d83" href="'+html.escape(link[2],quote=True)+'">'+html.escape(link[1])+'</link>')
        else:
            chunk=html.escape(chunk)
            chunk=re.sub(r'\*\*([^*]+)\*\*',r'<b>\1</b>',chunk)
            chunk=re.sub(r'(https://[^\s<]+)',r'<link color="#147d83" href="\1">\1</link>',chunk)
            rendered.append(chunk)
    return ''.join(rendered)


def draw_arrow(d,x1,y1,x2,y2,dashed=False):
    d.add(Line(x1,y1,x2,y2,strokeColor=ACCENT,strokeWidth=1,strokeDashArray=[3,3] if dashed else None))
    angle=math.atan2(y2-y1,x2-x1)
    d.add(Polygon([x2,y2,x2-5*math.cos(angle-.45),y2-5*math.sin(angle-.45),x2-5*math.cos(angle+.45),y2-5*math.sin(angle+.45)],fillColor=ACCENT,strokeColor=ACCENT))


def sequence_diagram(lines):
    participants={};messages=[]
    for line in lines[1:]:
        participant=re.fullmatch(r'participant (\w+) as (.+)',line)
        message=re.fullmatch(r'(\w+)(-->>|->>)(\w+):\s*(.+)',line)
        if participant:participants[participant[1]]=participant[2]
        elif message:messages.append((message[1],message[3],message[4],message[2]=='-->>'))
        else:raise ValueError('Unsupported sequence statement: '+line)
    if not participants:raise ValueError('Sequence has no participants')
    for sender,receiver,_,_ in messages:
        if sender not in participants or receiver not in participants or sender==receiver:
            raise ValueError('Invalid sequence participant')
    height=76+24*len(messages);drawing=Drawing(WIDTH,height)
    positions={name:WIDTH*(i+.5)/len(participants) for i,name in enumerate(participants)}
    box_width=min(96,WIDTH/len(participants)-10)
    for name,label in participants.items():
        x=positions[name]
        drawing.add(Rect(x-box_width/2,height-30,box_width,24,rx=3,strokeColor=ACCENT,fillColor=colors.HexColor('#f2f7f8')))
        drawing.add(String(x,height-21,label,fontName='TextBold',fontSize=8,textAnchor='middle',fillColor=INK))
        drawing.add(Line(x,18,x,height-30,strokeColor=colors.HexColor('#b7c8ce'),strokeDashArray=[3,3]))
    for i,(sender,receiver,label,dashed) in enumerate(messages):
        x1,x2=positions[sender],positions[receiver];y=height-52-i*24
        draw_arrow(drawing,x1,y,x2,y,dashed)
        font_size=7.2
        while pdfmetrics.stringWidth(label,'Text',font_size)>abs(x2-x1)-6:
            font_size-=.2
            if font_size<5.4:raise ValueError('Sequence label too long')
        drawing.add(String((x1+x2)/2,y+5,label,fontName='Text',fontSize=font_size,textAnchor='middle',fillColor=INK))
    return drawing


def mermaid_diagram(source):
    """Render declared flowcharts and sequences; all labels originate in Markdown."""
    lines=[line.strip() for line in source.splitlines() if line.strip()]
    if lines and lines[0]=='sequenceDiagram':return sequence_diagram(lines)
    if not lines or not re.fullmatch(r'flowchart (TB|LR)',lines[0]):
        raise ValueError('Supported Mermaid syntax is flowchart TB or LR')
    direction=lines[0].split()[1]
    nodes={};edges=[];grid_columns=None
    for line in lines[1:]:
        grid=re.fullmatch(r'%% layout: grid ([1-6])',line)
        if grid:
            grid_columns=int(grid[1]);continue
        node=re.fullmatch(r'(\w+)\["([^"]+)"\]',line)
        edge=re.fullmatch(r'(\w+)\s*-->(?:\|([^|]+)\|)?\s*(\w+)',line)
        if node:nodes[node[1]]=node[2]
        elif edge:edges.append((edge[1],edge[3],edge[2]))
        else:raise ValueError('Unsupported diagram statement: '+line)
    for a,b,_ in edges:
        if a not in nodes or b not in nodes:raise ValueError('Undefined diagram node')
    indegree={n:0 for n in nodes};levels={n:0 for n in nodes}
    for _,b,_ in edges:indegree[b]+=1
    queue=[n for n in nodes if indegree[n]==0];visited=[]
    while queue:
        node=queue.pop(0);visited.append(node)
        for a,b,_ in edges:
            if a==node:
                levels[b]=max(levels[b],levels[a]+1);indegree[b]-=1
                if indegree[b]==0:queue.append(b)
    if len(visited)!=len(nodes):raise ValueError('Diagram must be acyclic')
    layers={level:[n for n in nodes if levels[n]==level] for level in sorted(set(levels.values()))}
    box_h=42;gap=25
    if grid_columns:
        height=math.ceil(len(nodes)/grid_columns)*80+60
        box_w=min(126,(WIDTH-24)/grid_columns-16)
        pitch=(WIDTH-6-box_w)/(grid_columns-1) if grid_columns>1 else 0
        positions={n:((3+(i%grid_columns)*pitch) if grid_columns>1 else (WIDTH-box_w)/2,height-71-(i//grid_columns)*80) for i,n in enumerate(nodes)}
    elif direction=='LR':
        height=145;box_w=min(132,(WIDTH-24)/len(layers)-14)
        positions={n:((level+.5)*WIDTH/len(layers)-box_w/2,80-index*56) for level,group in layers.items() for index,n in enumerate(group)}
    else:
        height=len(layers)*(box_h+gap)+18
        box_w=min(190,(WIDTH-24)/max(map(len,layers.values()))-16)
        positions={n:((index+.5)*WIDTH/len(group)-box_w/2,height-10-box_h-level*(box_h+gap)) for level,group in layers.items() for index,n in enumerate(group)}
    drawing=Drawing(WIDTH,height)
    for a,b,label in edges:
        x1,y1=positions[a];x2,y2=positions[b]
        if grid_columns and abs(y1-y2)<1:
            start=(x1+box_w if x2>x1 else x1,y1+box_h/2)
            end=(x2 if x2>x1 else x2+box_w,y2+box_h/2)
        elif grid_columns:
            start=(x1+box_w/2,y1 if y2<y1 else y1+box_h)
            end=(x2+box_w/2,y2+box_h if y2<y1 else y2)
        elif direction=='LR':start=(x1+box_w,y1+box_h/2);end=(x2,y2+box_h/2)
        else:start=(x1+box_w/2,y1);end=(x2+box_w/2,y2+box_h)
        draw_arrow(drawing,*start,*end)
        if label:drawing.add(String((start[0]+end[0])/2+4,(start[1]+end[1])/2+3,label,fontName='Text',fontSize=7,fillColor=INK))
    for node,label in nodes.items():
        x,y=positions[node]
        drawing.add(Rect(x,y,box_w,box_h,rx=4,strokeColor=ACCENT,fillColor=colors.HexColor('#f2f7f8')))
        if '<br' in label:
            parts=re.split(r'<br\s*/?>',label)
            if len(parts)!=2:raise ValueError('Node requires title and subtitle')
            for value,face,size,offset in [(parts[0],'TextBold',9,25),(parts[1],'Text',7.5,11)]:
                if pdfmetrics.stringWidth(value,face,size)>box_w-8:
                    raise ValueError('Node label too long')
                drawing.add(String(x+box_w/2,y+offset,value,fontName=face,fontSize=size,textAnchor='middle',fillColor=INK))
            continue
        wrap_width=max(8,int(box_w/4.2))
        lines=textwrap.wrap(label,width=wrap_width)
        while any(pdfmetrics.stringWidth(line,'TextBold',8)>box_w-12 for line in lines):
            wrap_width-=1
            if wrap_width<4:raise ValueError('Diagram box is too narrow')
            lines=textwrap.wrap(label,width=wrap_width)
        if len(lines)>3:raise ValueError('Diagram label too long for layout')
        for index,line in enumerate(lines):
            drawing.add(String(x+box_w/2,y+box_h/2+(len(lines)-1)*5-index*10,line,fontName='TextBold',fontSize=8,textAnchor='middle',fillColor=INK))
    return drawing


class MarkdownDocument(BaseDocTemplate):
    def __init__(self,path,title,author):
        super().__init__(str(path),pagesize=A4,leftMargin=MARGIN,rightMargin=MARGIN,topMargin=20*mm,bottomMargin=20*mm,title=title,author=author)
        frame=Frame(MARGIN,20*mm,WIDTH,PAGE_H-40*mm,id='body',leftPadding=0,rightPadding=0,topPadding=0,bottomPadding=0)
        self.addPageTemplates(PageTemplate(id='main',frames=[frame],onPage=self.decorate))
    def decorate(self,canvas,doc):
        if doc.page>1:
            canvas.saveState();canvas.setFillColor(MUTED);canvas.setFont('Text',8)
            canvas.drawString(MARGIN,PAGE_H-11*mm,self.title)
            canvas.drawRightString(PAGE_W-MARGIN,12*mm,str(doc.page))
            canvas.restoreState()
    def afterFlowable(self,item):
        if isinstance(item,Paragraph) and item.style.name=='Heading1':
            self.notify('TOCEntry',(0,item.getPlainText(),self.page))


def render(source,styles):
    result=[];lines=source.splitlines();index=0;cover=True
    def para(text,key='body'):return Paragraph(inline(text),styles[key])
    while index<len(lines):
        line=lines[index].strip()
        if not line:index+=1;continue
        if line=='<!-- pagebreak -->':
            result.append(PageBreak());cover=False;index+=1;continue
        if line=='[TOC]':
            toc=TableOfContents();toc.levelStyles=[ParagraphStyle('TOC0',fontName='TextBold',fontSize=9.2,leading=12,spaceBefore=3),ParagraphStyle('TOC1',fontName='Text',fontSize=8.3,leading=10.6,leftIndent=12)]
            result.append(toc);index+=1;continue
        if line.startswith('```'):
            language=line[3:];block=[];index+=1
            while index<len(lines) and not lines[index].strip().startswith('```'):
                block.append(lines[index]);index+=1
            if index==len(lines):raise ValueError('Unclosed code block')
            content='\n'.join(block)
            if language=='mermaid':result.append(mermaid_diagram(content))
            else:
                wrapped='\n'.join('\n'.join(textwrap.wrap(row,86,replace_whitespace=False,drop_whitespace=False)) if len(row)>86 else row for row in block)
                result.append(XPreformatted(html.escape(wrapped),styles['code']))
            index+=1;continue
        heading=re.match(r'^(#{1,3}) (.+)$',line)
        if heading:
            level=len(heading[1]);title=heading[2]
            key=('cover' if level==1 else 'subtitle') if cover else ('h1' if level==1 else 'h2')
            following=next((x.strip() for x in lines[index+1:] if x.strip()),'')
            if following=='[TOC]':key='toc_title'
            if cover and level==1:result.append(Spacer(1,28*mm))
            result.append(para(title,key));index+=1;continue
        if line.startswith('|'):
            rows=[]
            while index<len(lines) and lines[index].strip().startswith('|'):
                row=[x.strip() for x in lines[index].strip().strip('|').split('|')]
                if not all(re.fullmatch(r':?-+:?',x or '-') for x in row):rows.append(row)
                index+=1
            columns=max(map(len,rows))
            data=[[para(cell,'table') for cell in row]+['']*(columns-len(row)) for row in rows]
            widths=[WIDTH/columns]*columns
            table=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
            table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#eaf2f4')),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.4,colors.HexColor('#dce5e9')),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
            result.extend([table,Spacer(1,8)]);continue
        if line.startswith('- '):result.append(para('• '+line[2:]));index+=1;continue
        paragraph=[line];index+=1
        while index<len(lines) and lines[index].strip() and not lines[index].lstrip().startswith(('#','|','```','- ','<!--','[TOC]')):
            paragraph.append(lines[index].strip());index+=1
        result.append(para(' '.join(paragraph)))
        if cover:result.append(Spacer(1,4*mm))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    source=args.source.read_text(encoding='utf-8')
    title=next(line[2:] for line in source.splitlines() if line.startswith('# '))
    author=re.search(r'^\*\*Nombre:\*\* (.+)$',source,re.MULTILINE)
    register_fonts();styles=make_styles()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    MarkdownDocument(args.output,title,author[1] if author else '').multiBuild(render(source,styles))
    reader=PdfReader(str(args.output));texts=[p.extract_text() or '' for p in reader.pages]
    assert all(t.strip() for t in texts) and not reader.attachments
    # Cover values and literal text must originate in the input, never sidecar metadata.
    cover_source=source.split('<!-- pagebreak -->')[0]
    for value in re.findall(r'^\*\*[^\n]+?:\*\* (.+)$',cover_source,re.MULTILINE):
        visible=Paragraph(inline(value),styles['body']).getPlainText()
        assert visible in texts[0], 'Cover value missing from PDF'
    targets=[a.get_object().get('/A',{}).get('/URI') for a in reader.pages[0].get('/Annots',[])]
    for chunk in inline_chunks(cover_source):
        link=re.fullmatch(r'\[([^\]\n]+)\]\((https://[^\s)]+)\)',chunk)
        if link:
            assert link[2] in targets, 'Cover link target missing or changed in PDF'
    print(json.dumps({'source':str(args.source),'pdf':str(args.output),'pages':len(texts),'bytes':args.output.stat().st_size,'input_documents':1,'embedded_attachments':0},ensure_ascii=False))


if __name__=='__main__':main()
