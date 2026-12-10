"""Pure helpers for independent, session-only input state."""
import hashlib
import pandas as pd
COLS=['ticker','nominales','precio_ars']
def empty_holdings():
    return pd.DataFrame({'ticker':pd.Series(dtype=str),'nominales':pd.Series(dtype=float),'precio_ars':pd.Series(dtype=float)})
def update_source(state,method,signature,table,image=None,warnings=None):
    if state['seen'].get(method)==signature:
        return False
    state['seen'][method]=signature
    state['table']=table[COLS].copy().reset_index(drop=True)
    state['seed']=state['table'].copy()
    state['version']+=1
    state['image']=image
    state['warnings']=list(warnings or [])
    return True
def editor_seed(state,widget_exists):
    if not widget_exists:
        state['seed']=state['table'].copy()
    return state['seed'].copy()
def remember_table(state,table):
    state['table']=table[COLS].copy().reset_index(drop=True)
def input_digest(*parts):
    return hashlib.sha256(repr(tuple(parts)).encode()).hexdigest()
