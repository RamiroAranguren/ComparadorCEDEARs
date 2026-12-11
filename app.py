import os, io, hashlib
from html import escape
from ux import sign_color, chart_color, status_style, progress_steps
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pandas as pd
import numpy as np
import streamlit as st
import altair as alt
from reporting import period_metrics, build_pdf, usd, pct, leaders, real_deltas, ordered_results, benchmark_rows
from performance import performance_table
from engine import parse_movements,candidates,reconcile,usd_rows,calculate,clean_series
from providers import mep_history,etf_history,read_mep_history
from cedear_catalog import load_catalog
from cedear_selection_ui import render_selection
from holdings_ocr import recognize_holdings
from ui_state import update_source, editor_seed, remember_table, empty_holdings, input_digest

st.set_page_config(page_title='CEDEARs | Comparador',layout='wide',initial_sidebar_state='collapsed')
st.markdown('''<style>
.block-container{max-width:1100px;padding-top:2.1rem;padding-bottom:3rem}
h1{letter-spacing:-.035em;font-size:2.15rem!important}
[data-testid="stVerticalBlockBorderWrapper"]{border-radius:12px}
[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],[data-testid="collapsedControl"]{display:none!important}
div[data-testid="stFileUploaderDropzone"]{border:1px dashed #91a9bc;border-radius:10px;background:#f4f8fc}
div[data-testid="stRadio"] label{font-size:1rem}
.ux-status{display:flex;align-items:center;gap:.5rem;border-radius:8px;padding:.55rem .8rem;font-size:.86rem;font-weight:600;line-height:1.35}
.ux-metric{padding:13px 14px;border:1px solid #d8e1ea;border-radius:10px;background:#fff;min-height:97px}
.ux-metric-label{font-size:.82rem;font-weight:600;color:#526679;line-height:1.3}
.ux-metric-value{font-size:clamp(1.15rem,2.05vw,1.65rem);font-weight:750;letter-spacing:-.035em;margin-top:.45rem;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.ux-progress{display:flex;flex-wrap:wrap;gap:.5rem;margin:.4rem 0 .7rem}
.ux-step{padding:.38rem .7rem;border-radius:6px;font-weight:600;font-size:.82rem;white-space:normal}
</style>''',unsafe_allow_html=True)
st.title('Comparador de carteras CEDEARs')

def status(kind,label):
    color,bg,mark=status_style(kind)
    st.markdown(f'<div class="ux-status" style="background:{bg};color:{color}"><span>{mark}</span><span>{escape(str(label))}</span></div>',unsafe_allow_html=True)

def metric_tile(col,label,value,signal=None):
    color=sign_color(signal) if signal is not None else '#193B59'
    col.markdown(f'<div class="ux-metric"><div class="ux-metric-label">{escape(label)}</div><div class="ux-metric-value" style="color:{color}">{escape(value)}</div></div>',unsafe_allow_html=True)

def progress_bar(items):
    pieces=[]
    for label,kind in items:
        color,bg,mark=status_style(kind)
        pieces.append(f'<span class="ux-step" style="background:{bg};color:{color}">{mark} {escape(label)}</span>')
    st.markdown('<div class="ux-progress">'+''.join(pieces)+'</div>',unsafe_allow_html=True)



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
def reset_analysis():
    # Only explicit reset clears the whole session. No disk persistence.
    for key in list(st.session_state):
        del st.session_state[key]
with st.popover('Nuevo análisis',use_container_width=False):
    st.caption('Borra los archivos y resultados de esta sesión.')
    st.button('Borrar y comenzar de nuevo',on_click=reset_analysis,key='reset_confirm')
with st.container(border=True):
    st.subheader('Tipo de análisis')
    period=st.radio('Elegí cómo analizar la cartera',['Desde el inicio de la inversión','Desde una fecha específica'],horizontal=False,key='analysis_mode',label_visibility='collapsed').startswith('Desde una fecha')
    st.caption('Necesitás '+('dos tenencias y los movimientos del período.' if period else 'los movimientos históricos y la tenencia final.'))
today=datetime.now(ZoneInfo('America/Argentina/Buenos_Aires')).date()
last=today if datetime.now(ZoneInfo('America/Argentina/Buenos_Aires')).hour>=19 else today-timedelta(days=1)
while last.weekday()>4: last-=timedelta(days=1)
min_date=pd.Timestamp('2020-01-02').date()
try:
    mep_local,_=read_mep_history()
    available=mep_local.index
    last_approved=min(last,available.max().date())
except Exception as e:
    st.error('No se pudo leer el histórico MEP. Avisá al administrador.')
    st.stop()
st.caption(f'Último cierre MEP aprobado: {available.max():%d/%m/%Y}')
opening_date=None
with st.container(border=True):
    st.markdown('**Período de análisis**')
    if period:
        # Keep the hidden initial date separately across mode changes.
        if 'opening_widget' not in st.session_state and 'saved_opening' in st.session_state:
            st.session_state.opening_widget=st.session_state.saved_opening
        c1,c2=st.columns(2)
        opening_date=pd.Timestamp(c1.date_input('Fecha inicial (cierre)',value=max(min_date,last_approved-timedelta(days=90)),min_value=min_date,max_value=last,key='opening_widget'))
        st.session_state.saved_opening=opening_date.date()
        valuation=pd.Timestamp(c2.date_input('Fecha final (cierre)',value=last_approved,min_value=min_date,max_value=last,key='valuation_widget'))
    else:
        valuation=pd.Timestamp(st.date_input('Fecha final (cierre)',value=last_approved,min_value=min_date,max_value=last,key='valuation_widget'))
    st.caption('Usá las tenencias al cierre de las fechas elegidas.')
date_ok=not period or opening_date<valuation
if not date_ok: st.error('La fecha inicial debe ser anterior a la final. Podés corregirla sin volver a cargar los archivos.')
missing_mep=[d for d in ([opening_date,valuation] if period else [valuation]) if d not in available]
if missing_mep:
    st.warning('Sin cierre MEP aprobado: '+', '.join(d.strftime('%d/%m/%Y') for d in missing_mep)+'. Elegí una fecha disponible.')
    date_ok=False
cols=['ticker','nominales','precio_ars']
raw=None
all_candidates=[]
file=None
no_moves=False
with st.container(border=True):
    st.subheader('1 · Movimientos')
    st.caption('Excel de movimientos completo o del período.')
    file=st.file_uploader('Excel de movimientos Balanz',type=['xlsx'],key='movement_upload')
    if period:
        with st.expander('Opciones especiales'):
            no_moves=st.checkbox('No hubo movimientos ni dividendos durante el período',key='no_moves')
    if file is None and not no_moves:
        status('pending','Pendiente · cargá el Excel')
    else:
        try:
            raw=parse_movements(pd.DataFrame(columns=['Concertacion','Tipo','Descripcion','Ticker','Cantidad','Precio','Moneda','Importe']) if no_moves else pd.read_excel(file))
            total_rows=len(raw); all_candidates=candidates(raw)
            raw=raw[raw.fecha<=valuation].copy()
            if period: raw=raw[raw.fecha>opening_date].copy()
            if no_moves: status('ready','Sin movimientos declarados')
            else:
                status('ready',f'Excel cargado · {len(raw):,} registros en el período')
                if total_rows-len(raw): st.caption(f'{total_rows-len(raw):,} registros fuera del período (no incluidos).')
        except Exception as e:
            st.error(f'No se pudo leer el Excel: {e}')
            raw=None
def holdings_input(label,slot,date):
    k='slot_'+slot
    state=st.session_state.setdefault(k,{'table':empty_holdings(),'seed':empty_holdings(),'version':0,'seen':{},'image':None,'warnings':[]})
    with st.container(border=True):
        st.markdown(f'### {label}')
        st.caption(f'Cierre del {date:%d/%m/%Y}')
        with st.expander('Opciones especiales'):
            # Widget can be hidden by switching mode; keep its value independently.
            none_key=k+'_none'
            if none_key not in st.session_state: st.session_state[none_key]=state.get('none',False)
            no_holdings=st.checkbox('Cartera sin CEDEARs al cierre de esta fecha',key=none_key)
            state['none']=no_holdings
            if st.button('Borrar solamente esta tenencia',key=k+'_clear'):
                state.update({'table':empty_holdings(),'seed':empty_holdings(),'version':state['version']+1,'image':None,'warnings':[]})
                # Keep seen hashes so an already-present upload cannot repopulate
                # a cleared table. Re-upload or edit manually to load again.
        if no_holdings:
            status('ready','Tenencia declarada en cero')
            return empty_holdings().set_index('ticker')
        method_key=k+'_method'
        if method_key not in st.session_state: st.session_state[method_key]=state.get('method','Pegar captura')
        method=st.radio('Cómo ingresar la tenencia',['Pegar captura','Subir imagen','Tabla / Excel'],horizontal=True,key=method_key,label_visibility='collapsed')
        state['method']=method
        if method in ('Pegar captura','Subir imagen'):
            image=None
            try:
                from PIL import Image
                if method=='Pegar captura':
                    from streamlit_paste_button import paste_image_button
                    st.caption('Copiá las filas de CEDEARs (Win + Shift + S).')
                    pasted=paste_image_button('Pegar captura de Balanz',key=k+'_paste',background_color='#285880',errors='raise')
                    image=pasted.image_data
                else:
                    img=st.file_uploader('Captura de Balanz (PNG/JPG)',type=['png','jpg','jpeg'],key=k+'_image')
                    if img is not None:
                        with Image.open(img) as opened:
                            if opened.width*opened.height>12000000: raise ValueError('Imagen demasiado grande.')
                            image=opened.copy()
                if image is not None:
                    if image.width*image.height>12000000: raise ValueError('Imagen demasiado grande.')
                    buf=io.BytesIO();image.save(buf,format='PNG')
                    payload=buf.getvalue(); sig=hashlib.sha256(payload).hexdigest()
                    if state['seen'].get(method)!=sig:
                        with st.spinner('Reconociendo posiciones...'):
                            detected,notices=recognize_holdings(image,[] if period else all_candidates)
                        if detected.empty:
                            st.warning('No se reconocieron posiciones en la nueva captura. Se conservan los datos anteriores.')
                            for notice in notices: st.warning(notice)
                            state['seen'][method]=sig
                        else:
                            update_source(state,method,sig,detected,image=payload,warnings=notices)
            except Exception:
                st.warning('No se pudo leer la captura. Se conserva la tabla anterior; probá otra imagen o ingresá los datos manualmente.')
        else:
            st.caption('Pegá ticker, nominales y precio en pesos, o cargá un archivo.')
            hf=st.file_uploader('Archivo de tenencias (opcional)',type=['csv','xlsx'],key=k+'_table_upload')
            if hf is not None:
                try:
                    sig=hashlib.sha256(hf.getvalue()).hexdigest()
                    if state['seen'].get(method)!=sig:
                        base=read_table(hf); base.columns=base.columns.str.lower().str.strip();base=base[cols]
                        if base.empty: raise ValueError('Archivo vacío.')
                        update_source(state,method,sig,base)
                except Exception:
                    st.warning('Archivo inválido. Debe tener columnas ticker, nominales, precio_ars. Se conserva la tabla anterior.')
            st.download_button('Plantilla de tenencias','ticker,nominales,precio_ars\n',file_name='tenencias.csv',key=k+'_template',on_click='ignore')
        if state['image'] is not None:
            with st.expander('Ver captura cargada'): st.image(state['image'])
        for notice in state['warnings']: st.warning(notice)
        st.markdown('**Nominales y precios**')
        ek=k+'_editor_'+str(state['version'])
        # If Streamlit cleaned the editor widget (e.g. mode switch), restore
        # the last edited table as its base, not the original OCR result.
        base=editor_seed(state,ek in st.session_state)
        edited=st.data_editor(base,num_rows='dynamic',hide_index=True,use_container_width=True,column_config={'ticker':st.column_config.TextColumn('Ticker'),'nominales':st.column_config.NumberColumn('Nominales',min_value=0.),'precio_ars':st.column_config.NumberColumn('Precio ARS',min_value=0.,format='%.2f')},key=ek)
        remember_table(state,edited)
        try:
            h=edited.dropna(how='all').copy(); h.ticker=h.ticker.fillna('').astype(str).str.strip().str.upper()
            h[['nominales','precio_ars']]=h[['nominales','precio_ars']].apply(pd.to_numeric,errors='raise')
            nums=h[['nominales','precio_ars']].to_numpy(dtype=float)
            if (h.ticker=='').any() or h.ticker.duplicated().any() or not np.isfinite(nums).all() or (nums<0).any() or ((h.nominales>0)&(h.precio_ars<=0)).any(): raise ValueError('Tenencia duplicada o incompleta.')
            h=h.set_index('ticker')
        except Exception as e: st.error(str(e));return None
        if h.empty:
            status('pending','Pendiente · cargá o ingresá la tenencia')
            return None
        status('review' if state['warnings'] else 'ready',f'{len(h)} posiciones · ARS {(h.nominales*h.precio_ars).sum():,.2f}'+(' · Revisar lectura' if state['warnings'] else ' · Datos cargados'))
        return h
st.subheader('2 · Tenencias')
st.caption('Precios en pesos al cierre. Tablas editables.')
opening=holdings_input('2.1 · Tenencia inicial','initial',opening_date) if period else None
h=holdings_input('2.2 · Tenencia final' if period else 'Tenencia final','final',valuation)
# Validate only AFTER every input section is rendered. Never stop in a date,
# movement or holdings error before the independent sections have appeared.
st.divider()
st.subheader('3 · Conciliación y cálculo')
progress_bar(progress_steps(date_ok,raw is not None,period,opening is not None,h is not None))
if raw is None or h is None or (period and opening is None) or not date_ok:
    st.caption('Completá los campos pendientes o corregí los errores.')
    st.button('Calcular comparación',type='primary',use_container_width=True,disabled=True,key='blocked_inputs')
    st.session_state.pop('result_signature',None)
    st.stop()
cs=candidates(raw)
required=set(h.index)|(set(opening.index) if opening is not None else set())
try:
    catalog,coverage=load_catalog()
except Exception:
    catalog=[]
    st.warning('No se pudo leer la base de CEDEARs. Seleccioná manualmente los CEDEARs que no aparecen en las tenencias.')
scope=input_digest(hashlib.sha256(file.getvalue()).hexdigest() if file is not None and not no_moves else 'no_moves',str(opening_date),str(valuation),','.join(cs),','.join(sorted(required)))[:24]
selected,auto,unknown,excluded,manual=render_selection(cs,required,catalog,scope)
not_included=sorted(set(cs)-set(selected))
if not_included:
    st.caption('No incluidos (revisar si corresponde): '+', '.join(not_included))
classification=pd.DataFrame([{'ticker':ticker,'clasificacion':('Tenencia inicial/final' if ticker in required else 'BYMA 30/11/2026' if ticker in auto else 'Sin coincidencia exacta'),'incluido':ticker in selected,'criterio':('Obligatorio por tenencia' if ticker in required else 'Exclusión manual' if ticker in excluded else 'Inclusión manual' if ticker in manual else 'Reconocimiento automático' if ticker in auto else 'No reconocido')} for ticker in sorted(set(cs)|required)])
if not selected:
    status('pending','Seleccioná los CEDEARs negociados')
    st.button('Calcular comparación',type='primary',use_container_width=True,disabled=True,key='blocked_selection')
    st.session_state.pop('result_signature',None);st.stop()
st.caption('Incluidos: '+', '.join(selected))
try: rows,check=reconcile(raw,selected,h,opening=opening)
except Exception as e:
    st.error(str(e));st.button('Calcular comparación',type='primary',use_container_width=True,disabled=True,key='blocked_error');st.session_state.pop('result_signature',None);st.stop()
with st.expander('Conciliación de nominales',expanded=bool((check.diferencia.abs()>1e-6).any())):
    st.dataframe(check,use_container_width=True)
if (check.diferencia.abs()>1e-6).any():
    st.error('Los nominales no concilian. Revisá la tabla de arriba.')
    st.button('Calcular comparación',type='primary',use_container_width=True,disabled=True,key='blocked_reconcile')
    st.session_state.pop('result_signature',None);st.stop()
# Identify closed positions from reconciled buys/sales, not only snapshot absence.
closed=[t for t in check.index if abs(check.loc[t,'declarados'])<=1e-6 and any(row[1]==t and row[3]=='VENTA' for row in rows)]
if closed:
    st.caption('CEDEARs vendidos totalmente incluidos: '+', '.join(sorted(closed)))
status('ready','Nominales conciliados · listo para calcular')
signature=input_digest(str(opening_date),str(valuation),hashlib.sha256(file.getvalue()).hexdigest() if file is not None and not no_moves else 'no_moves',h.sort_index().to_csv(),opening.sort_index().to_csv() if opening is not None else '',','.join(selected),','.join(not_included),','.join(auto))
if st.session_state.get('result_signature')!=signature:
    st.session_state.pop('result_signature',None)
st.caption('Revisá precios y CEDEARs incluidos antes de calcular.')
run=st.button('Calcular comparación',type='primary',use_container_width=True)
if not run and st.session_state.get('result_signature')!=signature:
    st.caption('Calculá para ver los resultados actualizados.')
    st.stop()
if run:
    st.session_state.pop('result_signature',None)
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
    st.session_state['result_payload']=(result,hold,attrib,cash,audit,ledger,initial_hold,mep,b,source)
    st.session_state['result_signature']=signature
    
else:
    result,hold,attrib,cash,audit,ledger,initial_hold,mep,b,source=st.session_state['result_payload']

st.divider()
st.subheader('4 · Resultados')
result,report_start=period_metrics(result,ledger,audit,valuation,opening_date)
result=ordered_results(result)
r=result.iloc[0]
st.caption(f'{report_start:%d/%m/%Y} al {valuation:%d/%m/%Y} · USD MEP · MEP final {mep.loc[valuation]:,.2f}')
if period: st.caption(f'Tenencia inicial {usd(r.capital_inicial)} · MEP inicial {mep.loc[opening_date]:,.2f}')
with st.container(border=True):
    st.markdown('**Resumen de la cartera real**')
    m=st.columns(4)
    metric_tile(m[0],'Capital neto invertido',usd(r.capital_neto))
    metric_tile(m[1],'Tenencia final',usd(r.valor_final))
    metric_tile(m[2],'Resultado económico',usd(r.resultado,True),r.resultado)
    metric_tile(m[3],'Rendimiento del período',pct(r.tir_periodo,True),r.tir_periodo)
    st.caption(f'Dividendos netos: {usd(r.dividendos)} · Rendimiento no anualizado.')
    st.markdown('**Resultado económico por estrategia · USD**')
    chart=result[['estrategia','resultado']].copy()
    chart['color']=[chart_color(n,v) for n,v in zip(chart.estrategia,chart.resultado)]
    chart['etiqueta']=chart.resultado.map(lambda v: usd(v,True))
    order=chart.estrategia.tolist()
    bars=alt.Chart(chart).mark_bar(cornerRadius=3).encode(
        x=alt.X('resultado:Q',title='Ganancia o pérdida (USD)',scale=alt.Scale(zero=True)),
        y=alt.Y('estrategia:N',sort=order,title=None,axis=alt.Axis(labelLimit=200)),
        color=alt.Color('color:N',scale=None,legend=None),
        tooltip=[alt.Tooltip('estrategia:N',title='Estrategia'),alt.Tooltip('etiqueta:N',title='Resultado económico')]
    ).properties(height=210)
    zero=alt.Chart(pd.DataFrame({'x':[0]})).mark_rule(color='#526679',strokeWidth=1).encode(x='x:Q')
    st.altair_chart(bars+zero,use_container_width=True)
    st.caption('Verde: ganancia · Rojo: pérdida · La cartera real se destaca con un tono más intenso.')
    st.markdown('**Rendimiento y resultado por estrategia**')
    # Same named records feed chart, comparison and PDF.
    comparison=performance_table(result)
    signed_cols=['Rendimiento del período','Resultado USD','Diferencia de la cartera real']
    styled=comparison.style.format({'Rendimiento del período':lambda v:pct(v,True),'Resultado USD':lambda v:usd(v,True),'Diferencia de la cartera real':lambda v:usd(v,True)},na_rep='—').map(lambda v:f'color: {sign_color(v)}; font-weight: 650',subset=signed_cols)
    st.dataframe(styled,hide_index=True,use_container_width=True)
    st.caption('Rendimientos no anualizados, ajustados por los flujos de cada estrategia. Diferencia positiva: la cartera real ganó más o perdió menos.')
    st.markdown('**Principales contribuciones al resultado**')
    pos,neg=leaders(attrib)
    pcol,ncol=st.columns(2)
    for col,title,items in [(pcol,'Mayores aportes',pos),(ncol,'Mayores detracciones',neg)]:
        with col:
            st.markdown('**'+title+'**')
            if items:
                contribution=pd.DataFrame([{'CEDEAR':t,'Resultado USD':v} for t,v in items])
                st.dataframe(contribution.style.format({'Resultado USD':lambda v:usd(v,True)}).map(lambda v:f'color: {sign_color(v)}; font-weight: 650',subset=['Resultado USD']),hide_index=True,use_container_width=True)
            else: st.caption('Sin contribuciones de este signo.')
    st.caption('Benchmarks: comisión hipotética 0,50% por operación; dividendos brutos reinvertidos. Sin IVA adicional ni comisión inicial.')
    try:
        pdf=build_pdf(result,attrib,report_start,valuation,fee)
        st.download_button('Descargar informe PDF para el cliente',pdf,file_name=f'informe_cedears_{valuation:%Y%m%d}.pdf',mime='application/pdf',type='primary',use_container_width=True,on_click='ignore')
    except Exception as exc:
        st.warning('No se pudo generar el PDF. Los resultados y la auditoría Excel siguen disponibles.')

with st.expander('Detalle de resultados y posiciones'):
    show=result[['estrategia','capital_neto','valor_final','resultado','diferencia_vs_real','retorno_simple','tir_periodo','tir']].copy()
    show['diferencia_cartera']= -show.pop('diferencia_vs_real')
    st.dataframe(show[['estrategia','capital_neto','valor_final','resultado','diferencia_cartera','retorno_simple','tir_periodo','tir']],hide_index=True,use_container_width=True,column_config={'estrategia':'Estrategia','capital_neto':st.column_config.NumberColumn('Capital neto USD',format='%.2f'),'valor_final':st.column_config.NumberColumn('Posición final USD',format='%.2f'),'resultado':st.column_config.NumberColumn('Ganancia USD',format='%.2f'),'diferencia_cartera':st.column_config.NumberColumn('Cartera real menos benchmark USD',format='%.2f'),'retorno_simple':st.column_config.NumberColumn('Retorno simple',format='percent'),'tir_periodo':st.column_config.NumberColumn('Rendimiento del período',format='percent'),'tir':st.column_config.NumberColumn('TIR anualizada',format='percent')})
    st.caption('TIR del período: calculada directamente con los flujos de cada estrategia y su horizonte efectivo, sin anualizar. N/D o vacío = no hay una raíz única identificada o el horizonte es insuficiente. El capital neto de Buy & Hold puede diferir por efectivo residual.')
    a,bcol=st.columns(2)
    with a:
        st.markdown('**Resultado por activo · USD**')
        st.dataframe(attrib,use_container_width=True,column_config={'resultado_usd':st.column_config.NumberColumn('Resultado USD',format='%.2f')})
    with bcol:
        st.markdown('**Tenencia final**')
        st.dataframe(hold[['nominales','precio_ars','valor_usd','peso']],use_container_width=True,column_config={'peso':st.column_config.NumberColumn('Peso',format='percent')})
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
    for name,d in [('Resultados',result),('Movimientos USD',ledger),('Tenencia inicial',initial_hold),('Tenencia final',hold),('Conciliacion',check),('Clasificacion',classification),('Atribucion',attrib),('Caja Buy Hold',cash),('Operaciones ETF',audit),('Historicos',pd.concat([mep.rename('MEP'),*[s.rename(t) for t,s in b.items()]],axis=1)),('Fuentes',pd.DataFrame(list(source.items()),columns=['serie','fuente']))]: d.to_excel(w,sheet_name=name)
    pd.DataFrame({'supuesto':['Fecha inicial','Fecha de valuación','Comisión ETF','Atribuir retiros','Orden diario','Dividendos ETF','Monedas USD','Feriados'],'valor':[str(opening_date.date()) if period else 'Desde origen',str(valuation.date()),fee,attribute,'Ventas, retiros, compras','Brutos reinvertidos','Equivalencia nominal','Cierre anterior hasta 7 días; auditar']}).to_excel(w,sheet_name='Supuestos',index=False)
st.download_button('Descargar auditoría Excel',output.getvalue(),'auditoria_cedears.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',type='primary',on_click='ignore')
