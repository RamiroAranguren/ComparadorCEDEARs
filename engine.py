"""Motor independiente; valores en USD MEP, sin datos personales persistidos."""
import re, unicodedata
import numpy as np
import pandas as pd
from scipy.optimize import brentq

def norm(x):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(x).lower()) if not unicodedata.combining(c)).strip()

def parse_movements(raw):
    raw=raw.copy(); raw.columns=[norm(c) for c in raw.columns]
    required={'concertacion','tipo','descripcion','ticker','cantidad','precio','moneda','importe'}
    if not required.issubset(raw.columns): raise ValueError('Columnas faltantes: '+', '.join(sorted(required-set(raw.columns))))
    raw['fecha']=pd.to_datetime(raw.concertacion,errors='raise').dt.normalize()
    raw['ticker']=raw.ticker.fillna('').astype(str).str.upper().str.strip()
    raw['tipo']=raw.tipo.map(norm); raw['descripcion']=raw.descripcion.fillna('').astype(str)
    for col in ('cantidad','precio','importe'): raw[col]=pd.to_numeric(raw[col],errors='raise')
    if raw[['cantidad','importe']].isna().any().any(): raise ValueError('Hay cantidades o importes vacíos.')
    return raw

def candidates(raw):
    return sorted(set(raw.loc[raw.tipo.isin(['boleto','dividendo']),'ticker'])-{''})

def clean_series(s,name):
    s=pd.Series(s).copy(); s.index=pd.to_datetime(s.index).tz_localize(None).normalize(); s=pd.to_numeric(s,errors='raise').dropna().sort_index()
    if s.empty or s.index.has_duplicates or not np.isfinite(s).all() or (s<=0).any(): raise ValueError(f'Serie {name} vacía, duplicada o inválida.')
    return s

def lookup(s,d,name,max_gap=7):
    d=pd.Timestamp(d).normalize(); pos=s.index.searchsorted(d,side='right')-1
    if pos<0 or (d-s.index[pos]).days>max_gap: raise ValueError(f'{name}: falta dato cercano a {d.date()}')
    return float(s.iloc[pos]),s.index[pos]

def reconcile(raw,tickers,holdings,opening=None):
    subset=raw[raw.ticker.isin(tickers)]
    b=subset[subset.tipo.eq('boleto')].copy(); b['boleto']=b.descripcion.str.extract(r'(?i)Boleto\s*/\s*(\d+)')[0]
    if b.boleto.isna().any(): raise ValueError('Hay boletos sin número identificable.')
    rows=[]
    for (date,t,num),g in b.groupby(['fecha','ticker','boleto']):
        qty=g.cantidad.unique(); kinds=g.descripcion.str.extract(r'(?i)/\s*(COMPRA|VENTA)\s*/')[0].str.upper().dropna().unique()
        if len(qty)!=1 or len(kinds)!=1 or qty[0]==0 or (qty[0]>0)!=(kinds[0]=='COMPRA'): raise ValueError(f'Boleto {num}: cantidad o lado inconsistente.')
        rows.append((date,t,num,kinds[0],float(qty[0]),g))
    for (date,t,desc),g in subset[subset.tipo.eq('dividendo')].groupby(['fecha','ticker','descripcion']):
        if 'en efectivo' in norm(desc):
            if (g.cantidad!=0).any(): raise ValueError(f'Dividendo efectivo con nominales: {t} {date}')
            rows.append((date,t,desc,'DIVIDENDO',0.,g))
        elif 'en acciones' in norm(desc):
            if (g.importe!=0).any(): raise ValueError(f'Dividendo en acciones con importe: {t} {date}')
            q=g.cantidad[g.cantidad!=0].unique()
            if len(q)!=1: raise ValueError(f'Evento de nominales ambiguo: {t} {date}')
            rows.append((date,t,desc,'ACCIONES',float(q[0]),g))
        else: raise ValueError(f'Dividendo no reconocido: {desc}')
    for _,g in raw[raw.tipo.eq('tesoreria')].groupby(['fecha','descripcion']):
        desc=g.descripcion.iloc[0]; n=norm(desc)
        kind='RETIRO' if 'comprobante de pago' in n else 'INGRESO' if 'recibo de cobro' in n else None
        if kind: rows.append((g.fecha.iloc[0],'',desc,kind,0.,g))
    idx=sorted(set(tickers)|set(holdings.index)|(set(opening.index) if opening is not None else set()))
    initial=opening.nominales.reindex(idx,fill_value=0).astype(float) if opening is not None else pd.Series(0.,index=idx)
    pos=initial.copy()
    for d,t,num,k,q,g in rows:
        if t: pos.loc[t]+=q
    check=pd.DataFrame({'iniciales':initial,'variacion_nominales':pos-initial,'reconstruidos':pos,'declarados':holdings.nominales.reindex(pos.index,fill_value=0)})
    check['diferencia']=check.reconstruidos-check.declarados
    return rows,check

def usd_rows(rows,mep,valuation):
    out=[]
    for date,t,num,kind,qty,g in rows:
        if date>valuation: raise ValueError(f'Movimiento posterior a valuación: {date.date()}')
        ars=usd=0.
        for _,r in g.iterrows():
            if r.importe==0: continue
            currency=norm(r.moneda)
            if currency=='pesos': ars+=r.importe
            elif currency in ('dolares','dolares c.v. 7000','us dollar (cable)'): usd+=r.importe
            else: raise ValueError(f'Moneda no reconocida: {r.moneda}')
        rate,rd=lookup(mep,date,'MEP') if ars else (np.nan,pd.NaT)
        total=usd+(ars/rate if ars else 0.)
        if kind=='COMPRA' and total>=0 or kind in ('VENTA','INGRESO') and total<=0 or kind=='RETIRO' and total>=0: raise ValueError(f'Signo inesperado: {num}')
        out.append(dict(fecha=date,ticker=t,comprobante=num,tipo=kind,nominales=qty,ars=ars,usd_original=usd,mep=rate,fecha_mep=rd,flujo_usd=total))
    result=pd.DataFrame(out,columns=['fecha','ticker','comprobante','tipo','nominales','ars','usd_original','mep','fecha_mep','flujo_usd'])
    result['fecha']=pd.to_datetime(result.fecha); result['fecha_mep']=pd.to_datetime(result.fecha_mep)
    result['flujo_usd']=pd.to_numeric(result.flujo_usd)
    return result.sort_values(['fecha','tipo','comprobante']).reset_index(drop=True)

def xirr(flows):
    s=flows.groupby('fecha').flujo.sum().sort_index(); vals=s.to_numpy(); years=(s.index-s.index[0]).days.to_numpy()/365
    if not (np.any(vals<0) and np.any(vals>0)) or years[-1]==0: return np.nan
    # Search log(1+r); flag multiple roots, do not arbitrarily select.
    def f(z): return np.sum(vals*np.exp(-z*years))
    grid=np.linspace(-12,12,481); roots=[]
    for a,b in zip(grid[:-1],grid[1:]):
        if f(a)==0: roots.append(a)
        elif f(a)*f(b)<0: roots.append(brentq(f,a,b))
    roots=np.unique(np.round(roots,9)); return float(np.expm1(roots[0])) if len(roots)==1 else np.nan

def calculate(ledger,holdings,mep,benchmarks,valuation,attribute_withdrawals=True,fee=0.,opening=None,opening_date=None):
    valuation=pd.Timestamp(valuation).normalize(); rate,rd=lookup(mep,valuation,'MEP')
    if rd!=valuation: raise ValueError('Se requiere MEP de la fecha de valuación (o elegir una fecha con cierre disponible).')
    if not 0<=fee<1: raise ValueError('Costo operativo inválido.')
    h=holdings.copy(); h['valor_ars']=h.nominales*h.precio_ars; h['valor_usd']=h.valor_ars/rate
    h['peso']=h.valor_usd/h.valor_usd.sum() if h.valor_usd.sum() else 0
    initial_by_ticker=pd.Series(dtype=float)
    initial=0.
    if (opening is None)!=(opening_date is None): raise ValueError('Se requieren fecha y tenencia inicial juntas.')
    if opening is not None:
        opening_date=pd.Timestamp(opening_date).normalize()
        if opening_date>=valuation: raise ValueError('La fecha inicial debe ser anterior a la final.')
        if not ledger.empty and (ledger.fecha<=opening_date).any(): raise ValueError('Hay movimientos de fecha inicial o anterior.')
        rate0,d0=lookup(mep,opening_date,'MEP inicial')
        if d0!=opening_date: raise ValueError('Falta MEP exacto de la fecha inicial.')
        initial_by_ticker=opening.nominales*opening.precio_ars/rate0
        initial=float(initial_by_ticker.sum())
        if not np.isfinite(initial) or initial<0: raise ValueError('Valuación inicial inválida.')
    trades=ledger[ledger.tipo.isin(['COMPRA','VENTA','DIVIDENDO'])]
    buys=-trades.loc[trades.tipo=='COMPRA','flujo_usd'].sum(); sales=trades.loc[trades.tipo=='VENTA','flujo_usd'].sum(); div=trades.loc[trades.tipo=='DIVIDENDO','flujo_usd'].sum()
    real=float(h.valor_usd.sum()); net=initial+buys-sales
    if initial<=0 and buys<=0: raise ValueError('No hay capital inicial ni compras seleccionadas.')
    pool=0.; bh=[]
    for date,g in ledger.groupby('fecha'):
        sale=float(g.loc[g.tipo=='VENTA','flujo_usd'].sum()); buy=float(-g.loc[g.tipo=='COMPRA','flujo_usd'].sum()); withdrawal=float(-g.loc[g.tipo=='RETIRO','flujo_usd'].sum())
        pool+=sale; w=min(pool,withdrawal) if attribute_withdrawals else 0.; pool-=w; reused=min(pool,buy); pool-=reused; new=buy-reused
        bh.append(dict(fecha=date,ventas=sale,compras=buy,retiro_cuenta=withdrawal,retiro_atribuido=w,reutilizado=reused,aporte_nuevo=new,caja_residual=pool))
    cash=pd.DataFrame(bh,columns=['fecha','ventas','compras','retiro_cuenta','retiro_atribuido','reutilizado','aporte_nuevo','caja_residual']); bhnet=initial+cash.aporte_nuevo.sum()-cash.retiro_atribuido.sum()
    if not np.isclose(bhnet,net+pool): raise AssertionError('Identidad de caja')
    def irr(df,terminal):
        f=df[['fecha','flujo']].copy()
        if initial>0: f=pd.concat([pd.DataFrame({'fecha':[opening_date],'flujo':[-initial]}),f],ignore_index=True)
        f=pd.concat([f,pd.DataFrame({'fecha':[valuation],'flujo':[terminal]})],ignore_index=True)
        f['fecha']=pd.to_datetime(f.fecha); f['flujo']=pd.to_numeric(f.flujo)
        return xirr(f)
    rf=trades[['fecha','flujo_usd']].rename(columns={'flujo_usd':'flujo'})
    results=[dict(estrategia='Cartera real',capital_inicial=initial,capital_neto=net,valor_final=real,dividendos=div,resultado=real+div-net,tir=irr(rf,real))]
    audit=[]
    for t,s in benchmarks.items():
        final,fd=lookup(s,valuation,t)
        if fd!=valuation: raise ValueError(f'{t}: se requiere cierre de la misma fecha de valuación.')
        for mode in ('Flujos','Buy & Hold'):
            units=0.; flows=[]
            if opening_date is not None:
                p0,pdate0=lookup(s,opening_date,t+' inicial')
                if pdate0!=opening_date: raise ValueError(f'{t}: falta cierre exacto de la fecha inicial.')
                units=initial/p0
                audit.append(dict(benchmark=t,modo=mode,fecha=opening_date,fecha_precio=pdate0,precio_ajustado=p0,compra_usd=0.,venta_usd=0.,capital_inicial_usd=initial,unidades_sinteticas=units))
            for _,r in cash.iterrows():
                buy=r.compras if mode=='Flujos' else r.aporte_nuevo; sell=r.ventas if mode=='Flujos' else r.retiro_atribuido
                if not (buy or sell): continue
                p,pdte=lookup(s,r.fecha,t); delta=(buy/(1+fee)-sell/(1-fee))/p; units+=delta
                if units < -1e-7: raise ValueError(f'{t} {mode}: saldo hipotético negativo el {r.fecha.date()}; requiere definir financiación.')
                flows.append({'fecha':r.fecha,'flujo':sell-buy})
                audit.append(dict(benchmark=t,modo=mode,fecha=r.fecha,fecha_precio=pdte,precio_ajustado=p,compra_usd=buy,venta_usd=sell,unidades_sinteticas=units))
            terminal=units*final; n=net if mode=='Flujos' else bhnet
            results.append(dict(estrategia=f'{t} · {mode}',capital_inicial=initial,capital_neto=n,valor_final=terminal,dividendos=0.,resultado=terminal-n,tir=irr(pd.DataFrame(flows,columns=['fecha','flujo']),terminal)))
    result=pd.DataFrame(results); result['retorno_simple']=result.resultado/result.capital_neto.replace(0,np.nan); result['diferencia_vs_real']=result.resultado-result.resultado.iloc[0]; result['valor_equivalente']=net+result.resultado
    attrib=trades.groupby('ticker').flujo_usd.sum().add(h.valor_usd,fill_value=0).sub(initial_by_ticker,fill_value=0).rename('resultado_usd').sort_values(ascending=False).to_frame()
    return result,h,attrib,cash,pd.DataFrame(audit,columns=['benchmark','modo','fecha','fecha_precio','precio_ajustado','compra_usd','venta_usd','capital_inicial_usd','unidades_sinteticas'])

def extend_mep(base,other,end):
    """Compare trailing overlap; never overwrite a supplied historical quote."""
    base=clean_series(base,'MEP base'); other=clean_series(other,'MEP nueva fuente')
    end=pd.Timestamp(end).normalize(); cutoff=base.index.max()
    if end<=cutoff: return base.loc[:end], 'sin extensión'
    overlap=pd.concat([base.rename('base'),other.rename('new')],axis=1).dropna()
    overlap=overlap.loc[cutoff-pd.Timedelta(days=45):cutoff].tail(20)
    if len(overlap)<10: raise ValueError('Solapamiento insuficiente entre fuentes.')
    error=(overlap['new']/overlap.base-1).abs()
    if error.median()>0.01 or error.max()>0.03: raise ValueError('Diferencia entre fuentes fuera de tolerancia.')
    extra=other.loc[(other.index>cutoff)&(other.index<=end)]
    if extra.empty or extra.index.max()!=end: raise ValueError('No hay dato de la fecha final.')
    # Never overwrite the reference series; no artificial interpolation.
    return pd.concat([base,extra]).sort_index(),f'{len(overlap)} fechas; mediana {error.median():.2%}, máximo {error.max():.2%}'
