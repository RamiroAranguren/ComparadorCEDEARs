import unittest
import pandas as pd
import numpy as np
from engine import calculate,lookup,clean_series,parse_movements,reconcile,usd_rows

class EngineTests(unittest.TestCase):
    def setUp(self):
        self.idx=pd.date_range('2025-01-02',periods=6)
        self.mep=pd.Series(1000.,index=self.idx)
        self.etf=pd.Series([100,110,120,130,140,150],index=self.idx)
        self.h=pd.DataFrame({'nominales':[1.], 'precio_ars':[22000000.]},index=['NVDA'])
    def ledger(self,extra=()):
        rows=[(0,'COMPRA',-10000),(1,'COMPRA',-5000),(2,'VENTA',7000),(4,'COMPRA',-9000)]+list(extra)
        return pd.DataFrame([{'fecha':self.idx[d],'tipo':k,'flujo_usd':v,'ticker':'NVDA' if k!='RETIRO' else ''} for d,k,v in rows]).sort_values('fecha')
    def test_no_double_count(self):
        r,h,a,c,b=calculate(self.ledger(),self.h,self.mep,{'SPY':self.etf},self.idx[-1]);self.assertAlmostEqual(c.aporte_nuevo.sum(),17000);self.assertAlmostEqual(c.reutilizado.sum(),7000);self.assertAlmostEqual(r.iloc[0].resultado,5000);self.assertAlmostEqual(a.resultado_usd.sum(),5000);self.assertAlmostEqual(r.iloc[2].valor_final,(10000/100+5000/110+2000/140)*150)
    def test_withdrawal(self):
        r,h,a,c,b=calculate(self.ledger([(3,'RETIRO',-3000)]),self.h,self.mep,{'SPY':self.etf},self.idx[-1]);self.assertAlmostEqual(c.retiro_atribuido.sum(),3000);self.assertAlmostEqual(c.aporte_nuevo.sum(),20000);self.assertAlmostEqual(r.iloc[2].capital_neto,17000);self.assertAlmostEqual(r.iloc[2].valor_final,(10000/100+5000/110-3000/130+5000/140)*150)
    def test_stale(self):
        with self.assertRaises(ValueError): lookup(self.mep,self.idx[-1]+pd.Timedelta(days=8),'MEP')
    def test_reconcile_split_and_fees(self):
        cols=['Concertacion','Tipo','Descripcion','Ticker','Cantidad','Precio','Moneda','Importe']
        raw=pd.DataFrame([[self.idx[0],'Boleto','Boleto / 1 / COMPRA / 1 / NVDA / usd','NVDA',10,100,'Dólares',-1000],[self.idx[0],'Boleto','Boleto / 1 / COMPRA / 1 / NVDA / usd','NVDA',10,-1,'Pesos',-2000],[self.idx[1],'Dividendo','Dividendo en acciones / NVDA','NVDA',10,-1,None,0]],columns=cols)
        rows,c=reconcile(parse_movements(raw),['NVDA'],pd.DataFrame({'nominales':[20.]},index=['NVDA']));self.assertEqual(c.diferencia.iloc[0],0);l=usd_rows(rows,self.mep,self.idx[-1]);self.assertEqual(l.loc[l.tipo=='COMPRA','flujo_usd'].iloc[0],-1002)
    def test_demo_integral(self):
        from demo import demo_inputs
        raw,h,m,d=demo_inputs()
        h=h.set_index('ticker')
        rows,check=reconcile(parse_movements(raw),h.index.tolist(),h)
        self.assertTrue((check.diferencia==0).all())
        result,hold,attrib,cash,audit=calculate(usd_rows(rows,m.MEP,d),h,m.MEP,{'SPY':m.SPY,'RSP':m.RSP},d)
        self.assertEqual(len(result),5)
        self.assertAlmostEqual(attrib.resultado_usd.sum(),result.iloc[0].resultado)
        self.assertTrue(np.isfinite(result.resultado).all())
if __name__=='__main__':unittest.main()
