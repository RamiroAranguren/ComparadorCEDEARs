import os, io
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pandas as pd
import numpy as np
import streamlit as st
from engine import parse_movements,candidates,reconcile,usd_rows,calculate,clean_series
from providers import rava_history,etf_history
from demo import demo_inputs

st.set_page_config(page_title='CEDEARs | Comparador',layout='wide')
st.markdown('''<style>.block-container{max-width:1100px;padding-top:2rem} [data-testid="stMetric"]{border:1px solid #dbe2ea;border-radius:10px;padding:14px} h1{letter-spacing:-.035em}</style>''',unsafe_allow_html=True)
st.title('Comparador de carteras CEDEARs')
st.caption('Cartera real vs. SPY y RSP · USD MEP · v0.3 · Piloto web')
st.caption('Solo archivos anonimizados. La aplicación procesa los datos en la sesión del servidor y no guarda los archivos en una base de clientes. No cargar información identificatoria.')

def secret(name):
    try: return st.secrets.get(name,os.getenv(name,''))
    except Exception: return os.getenv(name,'')

def read_table(f):
    if f.name.lower().endswith('.xlsx'): return pd.read_excel(f)
    return pd.read_csv(f,sep=None,engine='python')

def money(v): return f'USD {v:,.0f}'.replace(',','.')

mode=st.radio('Modo de trabajo',['Cartera real','Demostración (datos ficticios)'],horizontal=True)
demo=mode.startswith('Demostración')
if demo:
    demo_raw,demo_hold,demo_market,demo_date=demo_inputs()
    st.warning('DEMOSTRACIÓN: todos los movimientos, cotizaciones y resultados son ficticios. No utilizar para decisiones de inversión.')


with st.sidebar:
    st.header('Configuración de mercado')
    rava=secret('RAVA_API_KEY')
    st.caption('MEP: Rava configurado' if rava else 'MEP: falta configurar Rava; se puede importar el histórico.')
    provider=st.selectbox('SPY / RSP',['Yahoo Finance','Tiingo','Archivo histórico'],disabled=demo)
    tiingo=secret('TIINGO_API_KEY')
    if st.button('Verificar conexiones',disabled=demo):
        end=pd.Timestamp(datetime.now(ZoneInfo('America/Argentina/Buenos_Aires')).date()-timedelta(days=1)); start=end-pd.Timedelta(days=14)
        for name,fn in [('MEP Rava',lambda: rava_history(rava,start,end)),('SPY Yahoo Finance',lambda: etf_history('SPY',start,end)),('RSP Yahoo Finance',lambda: etf_history('RSP',start,end))]+([('SPY Tiingo',lambda: etf_history('SPY',start,end,'Tiingo',tiingo)),('RSP Tiingo',lambda: etf_history('RSP',start,end,'Tiingo',tiingo))] if tiingo else []):
            if name=='MEP Rava' and not rava:
                st.warning('MEP Rava: falta RAVA_API_KEY en Secrets.'); continue
            try:
                s=fn(); st.success(f'{name}: {len(s)} datos, último {s.index.max():%d/%m/%Y} · {s.iloc[-1]:,.2f}')
            except Exception:
                st.error(f'{name}: conexión fallida o serie inválida. Revisar acceso, clave y disponibilidad.')
    st.caption('Los ETF usan cierre ajustado por dividendos brutos. No se agregan dividendos otra vez.')
    hist=st.file_uploader('Histórico CSV/XLSX (opcional)',type=['csv','xlsx'],help='Columnas: fecha, MEP, SPY, RSP. SPY/RSP deben ser cierres ajustados. Se pueden dejar columnas vacías si se consultan por API.')
    st.download_button('Plantilla de históricos','fecha,MEP,SPY,RSP\n',file_name='historicos.csv')
    attribute=st.checkbox('Imputar retiros a caja de ventas de CEDEARs',value=True)
    fee=st.number_input('Costo hipotético ETF por operación (%)',min_value=0.,max_value=5.,value=0.,step=.1)/100
    st.caption('Las ventas generan caja reutilizable. Los retiros consumen esa caja hasta agotarla; no se atribuyen al resto de la cuenta.')

st.subheader('1 · Movimientos')
file=st.file_uploader('Excel de movimientos Balanz',type=['xlsx']) if not demo else None
if not demo and file is None:
    st.info('Cargá el Excel completo. No hace falta filtrar operaciones.')
    st.stop()
try: raw=parse_movements(demo_raw if demo else pd.read_excel(file))
except Exception as e: st.error(str(e)); st.stop()
st.caption(f'{len(raw):,} filas · {raw.fecha.min():%d/%m/%Y} a {raw.fecha.max():%d/%m/%Y}')

st.subheader('2 · Tenencia actual')
st.caption('Pegá desde Excel tres columnas en la tabla: ticker, nominales, precio en pesos. También podés cargar un CSV/XLSX. No incluir bonos ni fondos.')
hf=st.file_uploader('Archivo de tenencias (opcional)',type=['csv','xlsx']) if not demo else None
cols=['ticker','nominales','precio_ars']
if demo: base=demo_hold.copy()
elif hf:
    try:
        base=read_table(hf); base.columns=base.columns.str.lower().str.strip(); base=base[cols]
    except Exception: st.error('El archivo debe tener columnas ticker, nominales, precio_ars.');st.stop()
else: base=pd.DataFrame({'ticker':pd.Series(dtype=str),'nominales':pd.Series(dtype=float),'precio_ars':pd.Series(dtype=float)})
st.download_button('Plantilla de tenencias','ticker,nominales,precio_ars\n',file_name='tenencias.csv')
h=st.data_editor(base,num_rows='dynamic',hide_index=True,use_container_width=True,column_config={'ticker':st.column_config.TextColumn('Ticker'),'nominales':st.column_config.NumberColumn('Nominales',min_value=0.),'precio_ars':st.column_config.NumberColumn('Precio ARS',min_value=0.,format='%.2f')},key='holdings_demo' if demo else 'holdings_real')
try:
    h=h.dropna(how='all'); h=h[h.ticker.fillna('').astype(str).str.strip()!=''].copy(); h.ticker=h.ticker.astype(str).str.strip().str.upper()
    h[['nominales','precio_ars']]=h[['nominales','precio_ars']].apply(pd.to_numeric,errors='raise')
    if h.ticker.duplicated().any() or h[['nominales','precio_ars']].isna().any().any() or (h[['nominales','precio_ars']]<0).any().any() or ((h.nominales>0)&(h.precio_ars<=0)).any(): raise ValueError('Tenencia duplicada o incompleta.')
    h=h.set_index('ticker')
except Exception as e: st.error(str(e));st.stop()
cs=candidates(raw)
selected=st.multiselect('Tickers CEDEAR negociados (incluí posiciones ya vendidas)',sorted(set(cs)|set(h.index)),default=sorted(set(h.index)),key='tickers_demo' if demo else 'tickers_real',help='El Excel no distingue CEDEARs de otros activos. Confirmá la selección; los tickers vendidos deben incluirse.')
if not set(h.index).issubset(selected): st.error('Todos los tickers de tenencia deben estar seleccionados.');st.stop()
if not selected: st.stop()
st.caption('Excluidos: '+(', '.join(sorted(set(cs)-set(selected))) or 'ninguno'))
try: rows,check=reconcile(raw,selected,h)
except Exception as e: st.error(str(e));st.stop()
with st.expander('Conciliación de nominales',expanded=bool((check.diferencia.abs()>1e-6).any())):
    st.dataframe(check,use_container_width=True)
if (check.diferencia.abs()>1e-6).any(): st.error('La tenencia no concilia. Revisá historial completo, tickers o eventos corporativos antes de calcular.');st.stop()
st.success('Nominales conciliados.')
confirmed=st.checkbox('Confirmo que incluí todos los CEDEARs negociados, incluso los vendidos.',value=demo,key='confirm_demo' if demo else 'confirm_real')
today=datetime.now(ZoneInfo('America/Argentina/Buenos_Aires')).date()
last=today if datetime.now(ZoneInfo('America/Argentina/Buenos_Aires')).hour>=19 else today-timedelta(days=1)
while last.weekday()>4: last-=timedelta(days=1)
c1,c2=st.columns(2)
valuation=pd.Timestamp(c1.date_input('Fecha de valuación (rueda cerrada)',value=demo_date.date() if demo else last,max_value=demo_date.date() if demo else last,key='date_demo' if demo else 'date_real',disabled=demo))
manual_mep=c2.number_input('MEP de valuación manual (0 = histórico)',min_value=0.,value=0.,step=.01,disabled=demo)
st.caption('Los precios de tenencia y el cierre de ambos ETF deben corresponder a la fecha elegida. Los datos intradiarios no se comparan con cierres de otra fecha.')
if not st.button('Calcular comparación',type='primary',use_container_width=True,disabled=not confirmed): st.stop()
try:
    with st.spinner('Consultando series y calculando...'):
        source={}; data=None
        if hist and not demo:
            data=read_table(hist);data.columns=data.columns.str.strip().str.upper();data=data.rename(columns={'ULTIMO':'MEP','ÚLTIMO':'MEP','CIERRE':'MEP','DATE':'FECHA'});data=data.set_index('FECHA');data.index=pd.to_datetime(data.index,format='mixed',dayfirst=True)
        start=min(r[0] for r in rows)-pd.Timedelta(days=10); end=valuation
        if demo: mep=demo_market.MEP.copy();source['MEP']='FICTICIO · demostración'
        elif data is not None and 'MEP' in data and data.MEP.notna().any(): mep=clean_series(data.MEP,'MEP archivo');source['MEP']='Archivo importado (Rava declarado por usuario)'
        elif rava:
            try: mep=rava_history(rava,start,end);source['MEP']='Rava API'
            except Exception: raise ValueError('No se pudo obtener MEP de Rava. Revisar acceso o importar histórico.') from None
        else: raise ValueError('Cargá el histórico MEP de Rava o pedí al administrador configurar la clave de API.')
        if manual_mep and not demo: mep.loc[valuation]=manual_mep;mep=mep.sort_index();source['MEP valuación']='Manual'
        b={}
        for t in ['SPY','RSP']:
            if demo: b[t]=demo_market[t].copy();source[t]='FICTICIO · demostración'
            elif provider=='Archivo histórico':
                if data is None or t not in data: raise ValueError(f'Falta {t} ajustado en el histórico.')
                b[t]=clean_series(data[t],t);source[t]='Archivo importado'
            else:
                if provider=='Tiingo' and not tiingo: raise ValueError('Falta clave Tiingo.')
                try:
                    b[t]=etf_history(t,start,end,provider,tiingo);source[t]=provider
                except Exception:
                    if provider=='Yahoo Finance' and tiingo:
                        b[t]=etf_history(t,start,end,'Tiingo',tiingo);source[t]='Tiingo (respaldo)'
                    else: raise ValueError(f'No se pudo obtener {t} de {provider}. Revisar conexión o importar la serie ajustada.') from None
        ledger=usd_rows(rows,mep,valuation)
        result,hold,attrib,cash,audit=calculate(ledger,h,mep,b,valuation,attribute,fee)
except Exception as e:
    st.error(f'No se pudo calcular: {e}' if not isinstance(e, (OSError,)) else 'No se pudo consultar la fuente de mercado. Revisar conexión o configuración.'); st.stop()

st.subheader('3 · Resultados')
if demo: st.warning('RESULTADOS FICTICIOS · únicamente para probar el funcionamiento')
r=result.iloc[0]; m=st.columns(3);m[0].metric('Tenencia actual',money(r.valor_final));m[1].metric('Resultado económico',money(r.resultado));m[2].metric('Retorno simple',f'{r.retorno_simple:.2%}')
st.caption(f'Valuación: {valuation:%d/%m/%Y} · MEP {mep.loc[valuation]:,.2f} · Dividendos netos reales: {money(r.dividendos)}')
st.bar_chart(result.set_index('estrategia')['resultado'],horizontal=True,color='#285880')
show=result[['estrategia','capital_neto','valor_final','resultado','diferencia_vs_real','retorno_simple','tir']].copy()
st.dataframe(show,hide_index=True,use_container_width=True,column_config={'estrategia':'Estrategia','capital_neto':st.column_config.NumberColumn('Capital neto USD',format='%.2f'),'valor_final':st.column_config.NumberColumn('Posición final USD',format='%.2f'),'resultado':st.column_config.NumberColumn('Ganancia USD',format='%.2f'),'diferencia_vs_real':st.column_config.NumberColumn('Diferencia vs real USD',format='%.2f'),'retorno_simple':st.column_config.NumberColumn('Retorno simple',format='percent'),'tir':st.column_config.NumberColumn('TIR anualizada',format='percent')})
st.caption('Comparamos ganancias, no sólo tenencias finales: los capitales netos de Buy & Hold pueden diferir por efectivo residual. La TIR considera los flujos propios de cada estrategia. Vacío = no se identificó una raíz única.')
a,bcol=st.columns(2)
with a:
    st.markdown('**Resultado por activo · USD**');st.bar_chart(attrib,horizontal=True)
with bcol:
    st.markdown('**Tenencia actual**');st.dataframe(hold[['nominales','precio_ars','valor_usd','peso']],use_container_width=True,column_config={'peso':st.column_config.NumberColumn('Peso',format='percent')})
with st.expander('Supuestos y auditoría'):
    st.write(source);st.write('Orden diario: ventas, retiros, compras. Se asume equivalencia nominal de dólares MEP, cable y CV 7000. Feriados: último dato anterior hasta 7 días, identificado en la auditoría. Los dividendos reales son distribuciones, no caja reciclada. Las fracciones de ETF son sintéticas; no se reconstruyen precios de CEDEARs.')
    st.write('Las imputaciones de retiros son hipótesis, no identificación del destino de dinero. Los ETF incluyen retorno total bruto y el costo hipotético elegido.');st.dataframe(cash,use_container_width=True);st.dataframe(ledger,use_container_width=True)
    st.dataframe(audit,use_container_width=True)
    prev=ledger[ledger.fecha_mep.notna() & (ledger.fecha_mep!=ledger.fecha)]
    if len(prev):st.warning(f'{len(prev)} movimientos usan MEP de una fecha anterior. Revisar calendario.')
    if (audit.fecha!=audit.fecha_precio).any():st.warning('Hay operaciones ETF simuladas a cierre anterior por falta de rueda/dato; verificar calendario.')
output=io.BytesIO()
with pd.ExcelWriter(output,engine='openpyxl') as w:
    for name,d in [('Resultados',result),('Movimientos USD',ledger),('Tenencia',hold),('Conciliacion',check),('Atribucion',attrib),('Caja Buy Hold',cash),('Operaciones ETF',audit),('Historicos',pd.concat([mep.rename('MEP'),*[s.rename(t) for t,s in b.items()]],axis=1)),('Fuentes',pd.DataFrame(list(source.items()),columns=['serie','fuente']))]: d.to_excel(w,sheet_name=name)
    pd.DataFrame({'supuesto':['Fecha de valuación','Comisión ETF','Atribuir retiros','Orden diario','Dividendos ETF','Monedas USD','Feriados'],'valor':[str(valuation.date()),fee,attribute,'Ventas, retiros, compras','Brutos reinvertidos','Equivalencia nominal','Cierre anterior hasta 7 días; auditar']}).to_excel(w,sheet_name='Supuestos',index=False)
st.download_button('Descargar auditoría Excel',output.getvalue(),'auditoria_DEMO_FICTICIA.xlsx' if demo else 'auditoria_cedears.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',type='primary',on_click='ignore')
