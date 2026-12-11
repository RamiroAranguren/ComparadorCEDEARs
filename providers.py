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

def read_mep_history(base_path=None,byma_path=None):
    """Refinitiv through 09/12/2026, then approved official BYMA closes only."""
    root=Path(__file__).resolve().parent/'data'
    base=clean_series(pd.read_csv(base_path or root/'mep_refinitiv.csv',parse_dates=['fecha']).set_index('fecha')['MEP'],'Refinitiv MEP')
    approved=pd.read_csv(byma_path or root/'mep_byma.csv',parse_dates=['fecha'])
    if approved.empty: return base,base.index.max()
    byma=clean_series(approved.set_index('fecha')['MEP'],'BYMA MEP')
    if byma.index.min()<=base.index.max():
        raise ValueError('El histórico aprobado BYMA no puede modificar fechas Refinitiv.')
    return pd.concat([base,byma]).sort_index(),base.index.max()

def mep_history(start,end):
    """Local only. Never infer a missing approved closing value."""
    data,cutoff=read_mep_history()
    end=pd.Timestamp(end).normalize()
    if end not in data.index:
        raise ValueError(f'Falta cierre MEP aprobado del {end:%d/%m/%Y}. Último disponible: {data.index.max():%d/%m/%Y}.')
    source=f'Refinitiv hasta {cutoff:%d/%m/%Y}'
    if end>cutoff: source+='; Índice Dólar BYMA (cierres aprobados por administrador)'
    return data.loc[:end],source
