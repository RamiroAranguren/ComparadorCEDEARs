import pandas as pd

STRATEGIES=['Cartera real','SPY · Flujos','SPY · Buy & Hold','RSP · Flujos','RSP · Buy & Hold']
def performance_table(result):
    """One named row per strategy; the same values feed web and PDF."""
    ordered=result.set_index('estrategia').loc[STRATEGIES].reset_index()
    real=float(ordered.iloc[0].resultado)
    return pd.DataFrame([
        {'Estrategia':r.estrategia,'Rendimiento del período':r.tir_periodo,'Resultado USD':r.resultado,'Diferencia de la cartera real':float('nan') if r.estrategia=='Cartera real' else real-r.resultado}
        for _,r in ordered.iterrows()
    ])

