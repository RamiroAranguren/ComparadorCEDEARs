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
