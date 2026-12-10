"""Datos sintéticos, nunca se usan en modo cartera real."""
import pandas as pd
import numpy as np
def demo_inputs():
    cols=['Concertacion','Tipo','Descripcion','Ticker','Cantidad','Precio','Moneda','Importe']
    data=[
        ['2025-01-02','Boleto','Boleto / 101 / COMPRA / NVDA','NVDA',100,10000,'Pesos',-1000000],
        ['2025-01-15','Boleto','Boleto / 102 / COMPRA / GLD','GLD',50,10,'Dólares',-500],
        ['2025-01-15','Boleto','Boleto / 102 / COMPRA / GLD','GLD',50,-1,'Pesos',-2000],
        ['2025-02-03','Dividendo','Dividendo en acciones / NVDA','NVDA',100,-1,'Pesos',0],
        ['2025-02-10','Boleto','Boleto / 103 / VENTA / NVDA','NVDA',-50,6000,'Pesos',300000],
        ['2025-02-12','Tesorería','Comprobante de Pago / 104','',0,-1,'Pesos',-50000],
        ['2025-02-20','Boleto','Boleto / 105 / COMPRA / SPY','SPY',30,15000,'Pesos',-450000],
        ['2025-03-03','Dividendo','Dividendo en efectivo / GLD','GLD',0,-1,'Dólares C.V. 7000',5],
    ]
    raw=pd.DataFrame(data,columns=cols)
    h=pd.DataFrame({'ticker':['NVDA','GLD','SPY'],'nominales':[150,50,30],'precio_ars':[6200,12500,17000]})
    dates=pd.bdate_range('2025-01-02','2025-03-31'); t=np.linspace(0,1,len(dates))
    market=pd.DataFrame({'MEP':1000+100*t,'SPY':500+35*t,'RSP':170+18*t},index=dates)
    return raw,h,market,pd.Timestamp('2025-03-31')
