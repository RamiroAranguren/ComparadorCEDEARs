import re
import unicodedata
from io import StringIO
import pandas as pd
import requests
import streamlit as st
SOURCES={'Banco Comafi':('https://www.comafi.com.ar/2254-CEDEAR-SHARES.note.aspx',100),'Caja de Valores':('https://cajadevalores.com.ar/Servicios/Cedears',20)}
def norm_header(x):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',str(x).lower()) if not unicodedata.combining(c)).split())
def extract_symbols(tables):
    result=set()
    for table in tables:
        for i,col in enumerate(table.columns):
            labels=col if isinstance(col,tuple) else (col,)
            if not any(norm_header(label)=='simbolo byma' for label in labels): continue
            for value in table.iloc[:,i].dropna():
                symbol=str(value).strip().upper()
                if re.fullmatch(r'[A-Z0-9][A-Z0-9.-]{0,15}',symbol): result.add(symbol)
    return result
def classify_candidates(candidates,required,catalog):
    other=set(candidates)-set(required)
    known=other&set(catalog)
    return sorted(known),sorted(other-known)
@st.cache_data(ttl=21600,max_entries=1,show_spinner=False)
def load_catalog():
    from concurrent.futures import ThreadPoolExecutor
    def fetch(item):
        name,(url,minimum)=item
        try:
            response=requests.get(url,headers={'User-Agent':'Mozilla/5.0'},timeout=10)
            response.raise_for_status()
            symbols=extract_symbols(pd.read_html(StringIO(response.text)))
            if len(symbols)<minimum: raise ValueError('Incomplete catalog')
            return name,symbols
        except Exception:
            return name,set()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(fetch,SOURCES.items()))
    return sorted(set().union(*(s for _,s in results))),{name:len(s) for name,s in results}
