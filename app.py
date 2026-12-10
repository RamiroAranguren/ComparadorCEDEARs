import os, io, hashlib
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pandas as pd
import numpy as np
import streamlit as st
from engine import parse_movements,candidates,reconcile,usd_rows,calculate,clean_series
from providers import mep_history,etf_history
from holdings_ocr import recognize_holdings

st.set_page_config(page_title='CEDEARs | Comparador',layout='wide',initial_sidebar_state='collapsed')
st.markdown('''<style>.block-container{max-width:1100px;padding-top:2rem} [data-testid="stMetric"]{border:1px solid #dbe2ea;border-radius:10px;padding:14px} h1{letter-spacing:-.035em} [data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],[data-testid="collapsedControl"]{display:none!important}</style>''',unsafe_allow_html=True)
st.title('Comparador de carteras CEDEARs')
st.caption('Cartera real vs. SPY y RSP · USD MEP · v0.6 · Piloto web')
st.caption('Solo archivos anonimizados. La aplicación procesa los datos en la sesión del servidor y no guarda los archivos en una base de clientes. No cargar información identificatoria.')

def secret(name):
    try: return st.secrets.get(name,os.getenv(name,''))
    except Exception: return os.getenv(name,'')

def read_table(f):
    if f.name.lower().endswith('.xlsx'): return pd.read_excel(f)
    return pd.read_csv(f,sep=None,engine='python')

def money(v): return f'USD {v:,.0f}'.replace(',','.')

fee=0.005
attribute=True
tiingo=secret('TIINGO_API_KEY')
period=st.radio('Tipo de análisis',['Desde el inicio de la inversión','Desde una fecha específica'],horizontal=True).startswith('Desde una fecha')
today=datetime.now(ZoneInfo('America/Argentina/Buenos_Aires')).date()
last=today if datetime.now(ZoneInfo('America/Argentina/Buenos_Aires')).hour>=19 else today-timedelta(days=1)
while last.weekday()>4: last-=timedelta(days=1)
min_date=pd.Timestamp('2020-01-02').date()
opening_date=None
if period:
    c1,c2=st.columns(2)
    opening_date=pd.Timestamp(c1.date_input('Fecha inicial (cierre)',value=max(min_date,last-timedelta(days=90)),min_value=min_date,max_value=last))
    valuation=pd.Timestamp(c2.date_input('Fecha final (cierre)',value=last,min_value=min_date,max_value=last))
    if opening_date>=valuation: st.error('La fecha inicial debe ser anterior a la final.');st.stop()
    st.caption('Se incluyen movimientos posteriores al cierre inicial y hasta la fecha final inclusive.')
else:
    valuation=pd.Timestamp(st.date_input('Fecha de valuación (cierre)',value=last,min_value=min_date,max_value=last))
st.caption('Las tenencias deben corresponder a los cierres de las fechas elegidas.')
st.subheader('1 · Movimientos')
no_moves=st.checkbox('No hubo movimientos durante el período') if period else False
file=st.file_uploader('Excel de movimientos Balanz',type=['xlsx'],disabled=no_moves)
if file is None and not no_moves:
    st.info('Cargá el Excel completo. La herramienta filtra las fechas automáticamente.')
    st.stop()
try:
    raw=parse_movements(pd.DataFrame(columns=['Concertacion','Tipo','Descripcion','Ticker','Cantidad','Precio','Moneda','Importe']) if no_moves else pd.read_excel(file))
    total_rows=len(raw); all_candidates=candidates(raw)
    raw=raw[raw.fecha<=valuation].copy()
    if period: raw=raw[raw.fecha>opening_date].copy()
except Exception as e: st.error(str(e));st.stop()
st.caption(f'{len(raw):,} filas dentro del período · {total_rows-len(raw):,} filas excluidas por fecha')
st.subheader('2 · Tenencias')
cols=['ticker','nominales','precio_ars']
def empty_holdings():
    return pd.DataFrame({'ticker':pd.Series(dtype=str),'nominales':pd.Series(dtype=float),'precio_ars':pd.Series(dtype=float)})
account_key=hashlib.sha256(((hashlib.sha256(file.getvalue()).hexdigest() if file is not None and not no_moves else 'no_moves')+'|'+str(opening_date)+'|'+str(valuation)).encode()).hexdigest()[:20]
def holdings_input(label,slot,date):
    st.markdown(f'**{label} · {date:%d/%m/%Y}**')
    k=account_key+'_'+slot
    base=empty_holdings(); editor_key='holdings_'+k
    if st.checkbox('Sin posiciones de CEDEARs en esta fecha',key='none_'+k):
        return base.set_index('ticker')
    st.caption('Recortá solamente las filas de CEDEARs de Balanz: ticker, descripción, nominales, bloqueados y precio en pesos (última columna). Sin datos del cliente.')
    method=st.radio('Cómo ingresar la tenencia',['Pegar captura','Subir imagen','Tabla / Excel'],horizontal=True,key='method_'+k)
    if method in ('Pegar captura','Subir imagen'):
        image=None
        try:
            from PIL import Image
            if method=='Pegar captura':
                from streamlit_paste_button import paste_image_button
                st.caption('Copiá la captura al portapapeles (Win + Shift + S en Windows), luego presioná el botón. Usá Chrome o Edge.')
                pasted=paste_image_button('Pegar captura de Balanz',key='paste_'+k,background_color='#285880',errors='raise')
                image=pasted.image_data
                st.caption('Si el navegador bloquea el portapapeles, elegí Subir imagen.')
            else:
                img=st.file_uploader('Captura de Balanz (PNG o JPG)',type=['png','jpg','jpeg'],key='img_'+k)
                if img is not None:
                    with Image.open(img) as opened:
                        if opened.width*opened.height>12000000: raise ValueError('Imagen demasiado grande.')
                        image=opened.copy()
                else:
                    for suffix in ['_ocr_signature_','_ocr_rows_','_ocr_warnings_']: st.session_state.pop(k+suffix+method,None)
            if image is not None:
                if image.width*image.height>12000000: raise ValueError('Imagen demasiado grande.')
                buf=io.BytesIO();image.save(buf,format='PNG')
                sig=hashlib.sha256(buf.getvalue()).hexdigest()
                if st.session_state.get(k+'_ocr_signature_'+method)!=sig:
                    with st.spinner('Reconociendo ticker, nominales y precio...'):
                        detected,notices=recognize_holdings(image,[] if period else all_candidates)
                    st.session_state[k+'_ocr_signature_'+method]=sig
                    st.session_state[k+'_ocr_rows_'+method]=detected
                    st.session_state[k+'_ocr_warnings_'+method]=notices
                with st.expander('Ver captura original'):
                    st.image(image)
            if k+'_ocr_rows_'+method in st.session_state:
                base=st.session_state[k+'_ocr_rows_'+method].copy()
                editor_key+='_'+st.session_state[k+'_ocr_signature_'+method][:16]
                st.caption(f'{len(base)} posiciones detectadas. Revisá todos los nominales y precios contra la captura; el reconocimiento puede equivocarse.')
                for notice in st.session_state[k+'_ocr_warnings_'+method]: st.warning(notice)
            else:
                st.info('Pegá o subí una captura para continuar, o elegí Tabla / Excel.')
        except Exception:
            st.session_state.pop(k+'_ocr_signature_'+method,None)
            st.session_state.pop(k+'_ocr_rows_'+method,None)
            st.session_state.pop(k+'_ocr_warnings_'+method,None)
            st.warning('No se pudo leer la captura. Probá Subir imagen, recortá mejor las filas o usá Tabla / Excel.')
    else:
        st.caption('Pegá desde Excel tres columnas en la tabla: ticker, nominales, precio en pesos.')
        hf=st.file_uploader('Archivo de tenencias (opcional)',type=['csv','xlsx'],key='table_'+k)
        editor_key+='_manual'
        if hf:
            try:
                base=read_table(hf); base.columns=base.columns.str.lower().str.strip(); base=base[cols]
                editor_key+='_'+hashlib.sha256(hf.getvalue()).hexdigest()[:16]
            except Exception: st.error('El archivo debe tener columnas ticker, nominales, precio_ars.');st.stop()
        st.download_button('Plantilla de tenencias','ticker,nominales,precio_ars\n',file_name='tenencias.csv',key='template_'+k)
    st.markdown('**Revisar tenencia y precios**')
    h=st.data_editor(base,num_rows='dynamic',hide_index=True,use_container_width=True,column_config={'ticker':st.column_config.TextColumn('Ticker'),'nominales':st.column_config.NumberColumn('Nominales',min_value=0.),'precio_ars':st.column_config.NumberColumn('Precio ARS',min_value=0.,format='%.2f')},key=editor_key)
    try:
        h=h.dropna(how='all').copy(); h.ticker=h.ticker.fillna('').astype(str).str.strip().str.upper()
        h[['nominales','precio_ars']]=h[['nominales','precio_ars']].apply(pd.to_numeric,errors='raise')
        if (h.ticker=='').any() or not np.isfinite(h[['nominales','precio_ars']].to_numpy(dtype=float)).all() or h.ticker.duplicated().any() or h[['nominales','precio_ars']].isna().any().any() or (h[['nominales','precio_ars']]<0).any().any() or ((h.nominales>0)&(h.precio_ars<=0)).any(): raise ValueError('Tenencia duplicada o incompleta.')
        h=h.set_index('ticker')
    except Exception as e: st.error(str(e));return None
    if h.empty:
        st.info('Ingresá la tenencia o marcá Sin posiciones de CEDEARs.')
        return None
    st.caption(f'Valor total ingresado: ARS {(h.nominales*h.precio_ars).sum():,.2f}')
    return h
opening=holdings_input('Tenencia inicial','initial',opening_date) if period else None
h=holdings_input('Tenencia final','final',valuation)
if h is None or (period and opening is None): st.stop()
cs=candidates(raw)
required=set(h.index)|(set(opening.index) if opening is not None else set())
selection_key=hashlib.sha256((account_key+'|'+','.join(sorted(required))).encode()).hexdigest()[:20]
selected=st.multiselect('CEDEARs incluidos (agregá los vendidos en su totalidad)',sorted(set(cs)|required),default=sorted(required),key='tickers_'+selection_key)
if not required.issubset(selected): st.error('Todos los tickers de ambas tenencias deben estar seleccionados.');st.stop()
if not selected: st.info('Seleccioná los CEDEARs negociados.');st.stop()
st.caption('Excluidos: '+(', '.join(sorted(set(cs)-set(selected))) or 'ninguno'))
try: rows,check=reconcile(raw,selected,h,opening=opening)
except Exception as e: st.error(str(e));st.stop()
with st.expander('Conciliación de nominales',expanded=bool((check.diferencia.abs()>1e-6).any())):
    st.dataframe(check,use_container_width=True)
if (check.diferencia.abs()>1e-6).any(): st.error('La tenencia no concilia. Revisá fechas, capturas, movimientos y eventos corporativos.');st.stop()
st.success('Nominales conciliados.')
confirmation_key=hashlib.sha256((account_key+'|'+h.sort_index().to_csv()+'|'+(opening.sort_index().to_csv() if opening is not None else '')+'|'+','.join(sorted(selected))).encode()).hexdigest()[:20]
confirmed=st.checkbox('Confirmo las fechas, nominales y precios de Balanz y que incluí todos los CEDEARs del período.',key='confirm_'+confirmation_key)
if not st.button('Calcular comparación',type='primary',use_container_width=True,disabled=not confirmed): st.stop()
try:
    with st.spinner('Consultando series y calculando...'):
        source={}
        if not rows and opening is None: raise ValueError('No hay movimientos de CEDEARs seleccionados.')
        first=opening_date if period else min(r[0] for r in rows)
        start=first-pd.Timedelta(days=10); end=valuation
        mep,description=mep_history(start,end)
        source['MEP']=description
        b={}
        for t in ['SPY','RSP']:
            try:
                b[t]=etf_history(t,start,end,'Yahoo Finance'); source[t]='Yahoo Finance'
            except Exception:
                if not tiingo: raise ValueError(f'No se pudo obtener {t} de Yahoo Finance. Avisá al administrador.') from None
                try:
                    b[t]=etf_history(t,start,end,'Tiingo',tiingo); source[t]='Tiingo (respaldo)'
                except Exception:
                    raise ValueError(f'No se pudo obtener {t} de las fuentes configuradas. Avisá al administrador.') from None
        ledger=usd_rows(rows,mep,valuation)
        result,hold,attrib,cash,audit=calculate(ledger,h,mep,b,valuation,attribute,fee,opening=opening,opening_date=opening_date)
        initial_hold=empty_holdings().set_index('ticker')
        if period:
            initial_hold=opening.copy()
            initial_hold['valor_ars']=initial_hold.nominales*initial_hold.precio_ars
            initial_hold['valor_usd']=initial_hold.valor_ars/mep.loc[opening_date]
except Exception as e:
    st.error(f'No se pudo calcular: {e}' if not isinstance(e, (OSError,)) else 'No se pudo consultar la fuente de mercado. Revisar conexión o configuración.'); st.stop()

st.subheader('3 · Resultados')
r=result.iloc[0]; m=st.columns(4 if period else 3)
if period: m[0].metric('Tenencia inicial',money(r.capital_inicial))
offset=1 if period else 0
m[offset].metric('Tenencia final',money(r.valor_final));m[offset+1].metric('Resultado económico',money(r.resultado));m[offset+2].metric('Retorno simple',f'{r.retorno_simple:.2%}')
if period: st.caption(f'Desde {opening_date:%d/%m/%Y} · MEP inicial {mep.loc[opening_date]:,.2f}')
st.caption(f'Valuación: {valuation:%d/%m/%Y} · MEP {mep.loc[valuation]:,.2f} · Dividendos netos reales: {money(r.dividendos)}')
st.bar_chart(result.set_index('estrategia')['resultado'],horizontal=True,color='#285880')
show=result[['estrategia','capital_neto','valor_final','resultado','diferencia_vs_real','retorno_simple','tir']].copy()
st.dataframe(show,hide_index=True,use_container_width=True,column_config={'estrategia':'Estrategia','capital_neto':st.column_config.NumberColumn('Capital neto USD',format='%.2f'),'valor_final':st.column_config.NumberColumn('Posición final USD',format='%.2f'),'resultado':st.column_config.NumberColumn('Ganancia USD',format='%.2f'),'diferencia_vs_real':st.column_config.NumberColumn('Diferencia vs real USD',format='%.2f'),'retorno_simple':st.column_config.NumberColumn('Retorno simple',format='percent'),'tir':st.column_config.NumberColumn('TIR anualizada',format='percent')})
st.caption('Benchmarks SPY y RSP: se considera un costo operativo de 0,50% por compra y venta, sin IVA adicional. Dividendos brutos reinvertidos. Sin comisión sobre el capital inicial ya constituido.')
st.caption('Comparamos ganancias, no sólo tenencias finales: los capitales netos de Buy & Hold pueden diferir por efectivo residual. La TIR considera los flujos propios de cada estrategia. Vacío = no se identificó una raíz única.')
a,bcol=st.columns(2)
with a:
    st.markdown('**Resultado por activo · USD**');st.bar_chart(attrib,horizontal=True)
with bcol:
    st.markdown('**Tenencia final**');st.dataframe(hold[['nominales','precio_ars','valor_usd','peso']],use_container_width=True,column_config={'peso':st.column_config.NumberColumn('Peso',format='percent')})
with st.expander('Supuestos y auditoría'):
    st.write(source);st.write('Orden diario: ventas, retiros, compras. Se asume equivalencia nominal de dólares MEP, cable y CV 7000. Feriados: último dato anterior hasta 7 días, identificado en la auditoría. Los dividendos reales son distribuciones, no caja reciclada. Las fracciones de ETF son sintéticas; no se reconstruyen precios de CEDEARs.')
    st.write('Las imputaciones de retiros son hipótesis, no identificación del destino de dinero. Los ETF incluyen retorno total bruto y un costo fijo del 0,50% por cada compra y venta, sin IVA adicional.');st.dataframe(cash,use_container_width=True);st.dataframe(ledger,use_container_width=True)
    st.dataframe(audit,use_container_width=True)
    if period: st.write('Tenencia inicial valorizada'); st.dataframe(initial_hold,use_container_width=True)
    prev=ledger[ledger.fecha_mep.notna() & (ledger.fecha_mep!=ledger.fecha)]
    if len(prev):st.warning(f'{len(prev)} movimientos usan MEP de una fecha anterior. Revisar calendario.')
    if (audit.fecha!=audit.fecha_precio).any():st.warning('Hay operaciones ETF simuladas a cierre anterior por falta de rueda/dato; verificar calendario.')
output=io.BytesIO()
with pd.ExcelWriter(output,engine='openpyxl') as w:
    for name,d in [('Resultados',result),('Movimientos USD',ledger),('Tenencia inicial',initial_hold),('Tenencia final',hold),('Conciliacion',check),('Atribucion',attrib),('Caja Buy Hold',cash),('Operaciones ETF',audit),('Historicos',pd.concat([mep.rename('MEP'),*[s.rename(t) for t,s in b.items()]],axis=1)),('Fuentes',pd.DataFrame(list(source.items()),columns=['serie','fuente']))]: d.to_excel(w,sheet_name=name)
    pd.DataFrame({'supuesto':['Fecha inicial','Fecha de valuación','Comisión ETF','Atribuir retiros','Orden diario','Dividendos ETF','Monedas USD','Feriados'],'valor':[str(opening_date.date()) if period else 'Desde origen',str(valuation.date()),fee,attribute,'Ventas, retiros, compras','Brutos reinvertidos','Equivalencia nominal','Cierre anterior hasta 7 días; auditar']}).to_excel(w,sheet_name='Supuestos',index=False)
st.download_button('Descargar auditoría Excel',output.getvalue(),'auditoria_cedears.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',type='primary',on_click='ignore')
