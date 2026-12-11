import re
import unicodedata
from io import StringIO
import pandas as pd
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
def load_catalog():
    """Local, versioned BYMA snapshot; no network dependency.
    Source: CEDEARs Negociables en BYMA, actualizado 30/11/2026.
    454 records, 453 distinct symbols (XLU repeated in source).
    """
    from pathlib import Path
    d=pd.read_csv(Path(__file__).resolve().parent/'data'/'cedears_byma.csv',dtype=str,keep_default_na=False)
    symbols=sorted(set(d.ticker.str.strip().str.upper()))
    if len(symbols)<400 or not {'META','SPY','RSP'}.issubset(symbols):
        raise ValueError('Padrón local incompleto')
    return symbols,{'BYMA 30/11/2026':len(symbols)}

def selected_defaults(candidates,required,catalog,previous=None,previous_options=None):
    options=set(candidates)-set(required)
    auto=options&set(catalog)
    if previous is None: return sorted(auto)
    # Preserve explicit changes; auto-select newly visible recognized symbols.
    return sorted((options&set(previous))|(auto-set(previous_options or [])))

def resolve_selection(candidates,required,catalog,excluded=(),manual=()):
    """The automatic universe is independent of UI widget defaults."""
    required=set(required)
    auto,unknown=classify_candidates(candidates,required,catalog)
    auto=set(auto); unknown=set(unknown)
    explicit_exclusions=auto&set(excluded)
    explicit_additions=unknown&set(manual)
    selected=required|(auto-explicit_exclusions)|explicit_additions
    return sorted(selected),sorted(explicit_exclusions),sorted(explicit_additions)
