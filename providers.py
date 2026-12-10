import pandas as pd
import requests
import streamlit as st
from engine import clean_series

@st.cache_data(ttl=3600, max_entries=64, show_spinner=False)
def rava_history(key,start,end):
    r=requests.get('https://api5.rava.com/historicos',params={'especie':'DOLAR MEP','desde':str(start.date()),'hasta':str(end.date())},headers={'Authorization':'Bearer '+key},timeout=25); r.raise_for_status(); d=pd.DataFrame(r.json()); return clean_series(d.set_index('fecha')['ultimo'],'MEP Rava')

@st.cache_data(ttl=3600, max_entries=128, show_spinner=False)
def etf_history(ticker,start,end,provider='Yahoo Finance',key=''):
    if provider=='Tiingo':
        r=requests.get(f'https://api.tiingo.com/tiingo/daily/{ticker}/prices',params={'startDate':str(start.date()),'endDate':str(end.date())},headers={'Authorization':'Token '+key},timeout=25); r.raise_for_status(); d=pd.DataFrame(r.json()); return clean_series(d.set_index('date')['adjClose'],ticker)
    import yfinance as yf
    d=yf.Ticker(ticker).history(start=str(start.date()),end=str((end+pd.Timedelta(days=1)).date()),auto_adjust=False,actions=True,raise_errors=True)
    if 'Adj Close' not in d: raise ValueError(f'Yahoo no devolvió cierre ajustado de {ticker}')
    return clean_series(d['Adj Close'],ticker)

from pathlib import Path
from engine import extend_mep

@st.cache_data(ttl=3600, max_entries=16, show_spinner=False)
def mep_history(start,end):
    """Private reference series; extend only after the fixed last date."""
    path=Path(__file__).resolve().parent/'data'/'mep_refinitiv.csv'
    base=pd.read_csv(path,parse_dates=['fecha']).set_index('fecha')['MEP']
    base=clean_series(base,'Refinitiv MEP')
    cutoff=base.index.max()
    # Query only when the requested final date is not covered.
    if end<=cutoff:
        return base.loc[:end],f'Refinitiv (Excel provisto, hasta {cutoff.date()})'
    try:
        response=requests.get('https://api.argentinadatos.com/v1/cotizaciones/dolares/bolsa',timeout=25)
        response.raise_for_status()
        d=pd.DataFrame(response.json())
        if not {'fecha','compra','venta'}.issubset(d.columns):
            raise ValueError('Formato inesperado')
        d['compra']=pd.to_numeric(d.compra,errors='coerce')
        d['venta']=pd.to_numeric(d.venta,errors='coerce')
        # Accept only positive quoted bid and ask. No imputation.
        d=d[(d.compra>0)&(d.venta>0)].copy()
        d['MEP']=(d.compra+d.venta)/2
        future=clean_series(d.set_index('fecha')['MEP'],'ArgentinaDatos bolsa')
        combined,stats=extend_mep(base,future,end)
        return combined,f'Refinitiv hasta {cutoff.date()}; ArgentinaDatos bolsa (promedio compra/venta) desde fecha posterior. Control: {stats}'
    except Exception as exc:
        raise ValueError(f'Histórico MEP Refinitiv hasta {cutoff:%d/%m/%Y}. No se pudo validar la extensión de ArgentinaDatos; elegir una fecha cubierta o avisar al administrador.') from None
