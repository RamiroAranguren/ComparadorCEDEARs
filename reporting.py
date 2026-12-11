"""Presentation-only helpers. No client files are written by the app."""
import io, math
import pandas as pd
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor

NAVY='#193B59'; BLUE='#285880'; LIGHT='#EAF1F7'; GRAY='#566779'; LINE='#D8E1EA'; GREEN='#18734F'; RED='#B44141'; MUTED='#91A9BC'

def finite(x):
    try: return math.isfinite(float(x))
    except (TypeError,ValueError): return False

def number(x, decimals=0):
    if not finite(x): return 'N/D'
    return f'{float(x):,.{decimals}f}'.replace(',','_').replace('.',',').replace('_','.')

def usd(x,signed=False):
    if not finite(x): return 'N/D'
    x=float(x); sign='-' if x<0 else '+' if signed and x>0 else ''
    return f'{sign}USD {number(abs(x))}'

def pct(x,signed=False):
    if not finite(x): return 'N/D'
    x=float(x); return ('+' if signed and x>0 else '')+number(x*100,2)+'%'

def period_irr(flows,end):
    """Money-weighted return in period units, not annualized."""
    import numpy as np
    from scipy.optimize import brentq
    s=flows.groupby('fecha').flujo.sum().sort_index()
    if s.empty: return float('nan')
    vals=s.to_numpy(dtype=float)
    days=(pd.Timestamp(end)-s.index[0]).days
    if days<=0 or not np.isfinite(vals).all() or not ((vals<0).any() and (vals>0).any()): return float('nan')
    times=(s.index-s.index[0]).days.to_numpy()/days
    def f(z): return np.sum(vals*np.exp(-z*times))
    grid=np.linspace(-12,12,481); roots=[]
    for a,b in zip(grid[:-1],grid[1:]):
        fa,fb=f(a),f(b)
        if fa==0: roots.append(a)
        elif np.sign(fa)!=np.sign(fb) and fb!=0: roots.append(brentq(f,a,b))
    if f(grid[-1])==0: roots.append(grid[-1])
    roots=np.unique(np.round(roots,9))
    return float(np.expm1(roots[0])) if len(roots)==1 else float('nan')

def period_metrics(result,ledger,audit,valuation,opening_date=None):
    """Compute period IRR directly using the same cash flows as the engine."""
    end=pd.Timestamp(valuation)
    trades=ledger[ledger.tipo.isin(['COMPRA','VENTA','DIVIDENDO'])]
    start=pd.Timestamp(opening_date) if opening_date is not None else (pd.Timestamp(trades.fecha.min()) if not trades.empty else end)
    out=result.copy(); vals=[]
    for _,row in out.iterrows():
        if row.estrategia=='Cartera real':
            flows=trades[['fecha','flujo_usd']].rename(columns={'flujo_usd':'flujo'}).copy()
        else:
            ticker,mode=row.estrategia.split(' · ',1)
            a=audit[(audit.benchmark==ticker)&(audit.modo==mode)&((audit.compra_usd!=0)|(audit.venta_usd!=0))]
            flows=pd.DataFrame({'fecha':a.fecha,'flujo':a.venta_usd-a.compra_usd})
        if float(row.capital_inicial)>0 and opening_date is not None:
            flows=pd.concat([pd.DataFrame({'fecha':[pd.Timestamp(opening_date)],'flujo':[-float(row.capital_inicial)]}),flows],ignore_index=True)
        flows=pd.concat([flows,pd.DataFrame({'fecha':[end],'flujo':[float(row.valor_final)]})],ignore_index=True)
        flows['fecha']=pd.to_datetime(flows.fecha); flows['flujo']=pd.to_numeric(flows.flujo)
        vals.append(period_irr(flows,end))
    out['tir_periodo']=vals
    return out,start

def leaders(attrib,n=3):
    s=pd.to_numeric(attrib.resultado_usd,errors='coerce').dropna(); s=s[s.map(finite)]
    return list(s[s>0].nlargest(n).items()),list(s[s<0].nsmallest(n).items())

STRATEGIES=['Cartera real','SPY · Flujos','SPY · Buy & Hold','RSP · Flujos','RSP · Buy & Hold']
def ordered_results(result):
    if result.estrategia.duplicated().any() or set(result.estrategia)!=set(STRATEGIES):
        raise ValueError('Estrategias incompletas o duplicadas')
    return result.set_index('estrategia').loc[STRATEGIES].reset_index()
def benchmark_rows(result):
    ordered=ordered_results(result)
    real=float(ordered.iloc[0].resultado)
    return [(str(r.estrategia),float(r.resultado),real-float(r.resultado)) for _,r in ordered.iloc[1:].iterrows()]
def performance_table(result):
    """One named row per strategy; the same values feed web and PDF."""
    ordered=ordered_results(result)
    real=float(ordered.iloc[0].resultado)
    return pd.DataFrame([
        {'Estrategia':r.estrategia,'Rendimiento del período':r.tir_periodo,'Resultado USD':r.resultado,'Diferencia de la cartera real':float('nan') if r.estrategia=='Cartera real' else real-r.resultado}
        for _,r in ordered.iterrows()
    ])

def real_deltas(result):
    return [(name,delta) for name,_,delta in benchmark_rows(result)]

def build_pdf(result,attrib,start,end,fee=.005,example=False):
    result=ordered_results(result)
    buf=io.BytesIO(); c=canvas.Canvas(buf,pagesize=A4); W,H=A4; margin=36; right=W-margin; width=right-margin
    c.setTitle('Comparador de carteras CEDEARs - Informe de rendimiento'); c.setAuthor('Comparador CEDEARs')
    def rect(x,y,w,h,fill,stroke=None,r=0):
        c.setFillColor(HexColor(fill)); c.setStrokeColor(HexColor(stroke or fill)); c.roundRect(x,H-y-h,w,h,r,stroke=int(stroke is not None),fill=1)
    def txt(x,y,s,size=10,color=NAVY,bold=False,align='left',maxw=None):
        s=str(s); font='Helvetica-Bold' if bold else 'Helvetica'; c.setFont(font,size)
        if maxw is not None:
            while c.stringWidth(s,font,size)>maxw and size>6: size-=.5
            c.setFont(font,size)
            if c.stringWidth(s,font,size)>maxw:
                while s and c.stringWidth(s+'...',font,size)>maxw: s=s[:-1]
                s+='...'
        c.setFillColor(HexColor(color)); y=H-y
        (c.drawRightString if align=='right' else c.drawString)(x,y,s)
    def rule(y):
        c.setStrokeColor(HexColor(LINE));c.setLineWidth(.6);c.line(margin,H-y,right,H-y)
    def shade(v): return GREEN if v>0 else RED if v<0 else GRAY
    def wrap(x,y,s,size=8,maxw=width,leading=11):
        words=s.split(); line=''; c.setFont('Helvetica',size)
        for word in words:
            candidate=(line+' '+word).strip()
            if c.stringWidth(candidate,'Helvetica',size)>maxw and line:
                txt(x,y,line,size,GRAY); y+=leading;line=word
            else: line=candidate
        if line: txt(x,y,line,size,GRAY);y+=leading
        return y
    r=result.iloc[0]
    rect(0,0,W,103,NAVY)
    txt(margin,27,'ANÁLISIS DE CARTERA',10,'#D6E5F2',True)
    txt(margin,54,'Comparador de carteras CEDEARs',21,'#FFFFFF',True,maxw=width)
    txt(margin,77,f'{pd.Timestamp(start):%d/%m/%Y} al {pd.Timestamp(end):%d/%m/%Y}  |  USD MEP',11,'#D6E5F2')
    if example: txt(right,94,'EJEMPLO FICTICIO',8,'#FFFFFF',True,'right')
    gap=10; tile=(width-gap)/2
    tiles=[('Capital neto invertido',usd(r.capital_neto),NAVY),('Tenencia final',usd(r.valor_final),NAVY),('Resultado económico',usd(r.resultado,True),shade(r.resultado)),('Rendimiento del período',pct(r.tir_periodo,True),shade(r.tir_periodo) if finite(r.tir_periodo) else GRAY)]
    for i,(label,value,color) in enumerate(tiles):
        x=margin+(i%2)*(tile+gap);y=116+(i//2)*58
        rect(x,y,tile,49,LIGHT,r=6);txt(x+10,y+15,label,9,GRAY);txt(x+10,y+37,value,18,color,True,maxw=tile-20)
    txt(margin,247,'Resultado económico por estrategia',12,NAVY,True)
    txt(margin,261,'Ganancia o pérdida acumulada en USD',8,GRAY)
    items=list(zip(result.estrategia,result.resultado)); vals=[float(v) for _,v in items]
    lo=min(0,*vals); hi=max(0,*vals); span=hi-lo or 1
    x0=margin+147; x1=right-97; chartw=x1-x0; zero=x0+(-lo/span)*chartw
    c.setStrokeColor(HexColor(LINE));c.line(zero,H-271,zero,H-391)
    for i,(label,v) in enumerate(items):
        y=279+i*24; value=float(v); vx=x0+(value-lo)/span*chartw
        txt(margin,y+6,label.replace(' · ',' / '),9,NAVY,i==0,maxw=141)
        if abs(vx-zero)>.2: rect(min(vx,zero),y-4,abs(vx-zero),13,BLUE if i==0 else MUTED,r=0)
        txt(right,y+6,usd(value,True),9,shade(value),True,'right',94)
    rule(409)
    txt(margin,427,'Rendimiento y resultado de los benchmarks',11,NAVY,True)
    txt(margin,440,'Rendimientos no anualizados. Diferencia: cartera real menos benchmark.',8,GRAY)
    for i,(_,row) in enumerate(performance_table(result).iloc[1:].iterrows()):
        name=row['Estrategia']; gain=row['Resultado USD']; d=row['Diferencia de la cartera real']; ret=row['Rendimiento del período']
        x=margin+(i%2)*(tile+gap); y=450+(i//2)*43
        rect(x,y,tile,39,'#F4F7FA',r=4);txt(x+9,y+11,name,8,GRAY,True,maxw=tile-18)
        txt(x+9,y+23,'Resultado: '+usd(gain,True),8,shade(gain),maxw=tile*.55)
        txt(x+tile-9,y+23,pct(ret,True),9,shade(ret) if finite(ret) else GRAY,True,'right',tile*.35)
        txt(x+9,y+35,'Diferencia: '+usd(d,True),10,shade(d),True,maxw=tile-18)
    rule(544)
    txt(margin,562,'Principales contribuciones al resultado',11,NAVY,True)
    pos,neg=leaders(attrib)
    for j,(name,data,color) in enumerate([('Mayores aportes',pos,GREEN),('Mayores detracciones',neg,RED)]):
        x=margin+j*(tile+gap);txt(x,580,name,9,color,True)
        if not data: txt(x,599,'Sin contribuciones de este signo',8,GRAY,maxw=tile)
        for i,(ticker,v) in enumerate(data):
            y=599+i*18;txt(x,y,ticker,9,NAVY,True,maxw=tile*.42);txt(x+tile-3,y,usd(v,True),9,color,False,'right',tile*.55)
    rule(650)
    txt(margin,667,'Metodología',10,NAVY,True)
    y=wrap(margin,682,'Valuación en USD MEP. El resultado incluye ventas y dividendos netos reales, descontando el capital invertido. El rendimiento del período (TIR no anualizada) tiene en cuenta cuándo se realizaron las compras, ventas y cobros. N/D: no se obtuvo una TIR única.',8)
    y=wrap(margin,y+4,f'SPY y RSP: simulaciones con dividendos brutos reinvertidos y comisión hipotética de {number(fee*100,2)}% por compra o venta, sin IVA adicional ni comisión sobre el capital inicial. Buy & Hold reutiliza ventas para reducir aportes nuevos. Los capitales netos pueden diferir; se comparan ganancias, no valores finales.',8)
    y=wrap(margin,y+4,'Resultados históricos e hipotéticos; no garantizan rendimientos futuros. Información ilustrativa de la cartera, no constituye una recomendación de inversión. Revisar con el asesor y la auditoría de movimientos.',8)
    rule(808);txt(margin,824,'Comparador CEDEARs  |  Informe de rendimiento',8,GRAY);txt(right,824,'1 / 1',8,GRAY,False,'right')
    c.showPage();c.save();return buf.getvalue()
