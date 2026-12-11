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
    def test_fee_exact(self):
        r,h,a,c,b=calculate(self.ledger(),self.h,self.mep,{'SPY':self.etf},self.idx[-1],fee=.005)
        expected=(10000/(1.005*100)+5000/(1.005*110)-7000/(.995*120)+9000/(1.005*140))*150
        self.assertAlmostEqual(r.iloc[1].valor_final,expected)
    def test_mep_extension(self):
        from engine import extend_mep
        dates=pd.date_range('2025-01-01',periods=24)
        base=pd.Series(1000.,index=dates[:20])
        new=pd.Series(1005.,index=dates)
        merged,_=extend_mep(base,new,dates[-1])
        self.assertEqual(len(merged),24)
        self.assertTrue((merged.loc[base.index]==1000.).all())
        self.assertEqual(merged.iloc[-1],1005.)
        with self.assertRaises(ValueError): extend_mep(base,new*1.1,dates[-1])
    def test_refinitiv_data(self):
        from pathlib import Path
        d=pd.read_csv(Path(__file__).parent/'data'/'mep_refinitiv.csv',parse_dates=['fecha'])
        self.assertEqual(len(d),1688)
        self.assertEqual(str(d.fecha.min().date()),'2020-01-02')
        self.assertEqual(str(d.fecha.max().date()),'2026-12-09')
        self.assertAlmostEqual(d.MEP.iloc[-1],1659.86)
        self.assertFalse(d.fecha.duplicated().any())
        self.assertTrue((d.MEP>0).all())
    def test_holdings_ocr_parser(self):
        from holdings_ocr import parse_ocr
        text='''AA CEDEAR EMPRESA A 1,025 0 10,123.50
BBA CEDEAR EMPRESA B 2.001 0 234.00
CEDEAR DESCRIPCION QUEBRADA
CCC FUND 4 0 500.00
DDD CEDEAR EMPRESA D 30 0 6,500.0'''
        result,warnings=parse_ocr(text,['AA','BB','CCC','DDD'])
        self.assertEqual(result.ticker.tolist(),['AA','BB','CCC'])
        self.assertEqual(result.nominales.tolist(),[1025.,2001.,4.])
        self.assertEqual(result.precio_ars.tolist(),[10123.5,234.,500.])
        self.assertEqual(len(warnings),2)
    def test_holdings_ocr_ambiguous(self):
        from holdings_ocr import parse_ocr
        r,w=parse_ocr('AX CEDEAR EMPRESA 10 0 22.00',['AA','AB'])
        self.assertEqual(r.ticker.tolist(),['AX'])
        self.assertTrue(w)
    def test_period_no_movements(self):
        opening=pd.DataFrame({'nominales':[1.], 'precio_ars':[20000000.]},index=['NVDA'])
        ledger=usd_rows([],self.mep,self.idx[-1])
        result,hold,attrib,cash,audit=calculate(ledger,self.h,self.mep,{'SPY':self.etf,'RSP':self.etf},self.idx[-1],fee=.005,opening=opening,opening_date=self.idx[0])
        self.assertEqual(len(result),5)
        self.assertAlmostEqual(result.iloc[0].resultado,2000)
        self.assertAlmostEqual(result.iloc[0].retorno_simple,.1)
        self.assertTrue(np.allclose(result.iloc[1:].valor_final,30000))
        self.assertAlmostEqual(attrib.resultado_usd.sum(),2000)
        self.assertEqual(len(audit),4)
        self.assertTrue(cash.empty)
    def test_period_with_sales_and_reuse(self):
        opening=pd.DataFrame({'nominales':[1.], 'precio_ars':[20000000.]},index=['NVDA'])
        ledger=self.ledger()
        ledger=ledger[ledger.fecha>self.idx[0]].copy()
        result,hold,attrib,cash,audit=calculate(ledger,self.h,self.mep,{'SPY':self.etf},self.idx[-1],fee=.005,opening=opening,opening_date=self.idx[0])
        self.assertAlmostEqual(result.iloc[0].capital_neto,27000)
        self.assertAlmostEqual(result.iloc[0].resultado,-5000)
        self.assertAlmostEqual(attrib.resultado_usd.sum(),-5000)
        self.assertAlmostEqual(cash.reutilizado.sum(),7000)
        expected=(20000/100+5000/(1.005*110)+2000/(1.005*140))*150
        self.assertAlmostEqual(result.iloc[2].valor_final,expected)
        with self.assertRaises(ValueError):
            calculate(self.ledger(),self.h,self.mep,{'SPY':self.etf},self.idx[-1],opening=opening,opening_date=self.idx[0])
    def test_period_reconcile_and_liquidation(self):
        cols=['Concertacion','Tipo','Descripcion','Ticker','Cantidad','Precio','Moneda','Importe']
        raw=pd.DataFrame([[self.idx[1],'Boleto','Boleto / 1 / VENTA / 1 / NVDA / usd','NVDA',-10,100,'Dólares',1000]],columns=cols)
        opening=pd.DataFrame({'nominales':[10.], 'precio_ars':[100000.]},index=['NVDA'])
        final=opening.iloc[:0].copy()
        rows,check=reconcile(parse_movements(raw),['NVDA'],final,opening=opening)
        self.assertEqual(check.loc['NVDA','diferencia'],0)
        self.assertEqual(check.loc['NVDA','iniciales'],10)
        result,hold,attrib,cash,audit=calculate(usd_rows(rows,self.mep,self.idx[-1]),final,self.mep,{'SPY':self.etf},self.idx[-1],opening=opening,opening_date=self.idx[0])
        self.assertEqual(result.iloc[0].valor_final,0)
        self.assertAlmostEqual(result.iloc[0].resultado,0)
        self.assertAlmostEqual(attrib.resultado_usd.sum(),0)
    def test_independent_input_state(self):
        from ui_state import empty_holdings,update_source,editor_seed,remember_table,input_digest
        def slot(): return {'table':empty_holdings(),'seed':empty_holdings(),'version':0,'seen':{},'image':None,'warnings':[]}
        initial,final=slot(),slot()
        base=pd.DataFrame({'ticker':['NVDA'],'nominales':[10.],'precio_ars':[100.]})
        update_source(initial,'Pegar captura','a',base,image=b'initial')
        update_source(final,'Pegar captura','b',base.assign(nominales=20.),image=b'final')
        edited=base.assign(precio_ars=105.)
        remember_table(initial,edited)
        self.assertEqual(editor_seed(initial,True).precio_ars.iloc[0],100.)
        self.assertEqual(editor_seed(initial,False).precio_ars.iloc[0],105.)
        self.assertFalse(update_source(initial,'Pegar captura','a',base))
        self.assertEqual(initial['table'].precio_ars.iloc[0],105.)
        update_source(final,'Subir imagen','c',base.assign(nominales=30.))
        self.assertEqual(initial['table'].precio_ars.iloc[0],105.)
        self.assertEqual(initial['image'],b'initial')
        self.assertEqual(final['table'].nominales.iloc[0],30.)
        self.assertNotEqual(input_digest('2025-01-02','x'),input_digest('2025-01-03','x'))
    def test_automatic_sold_cedears(self):
        from cedear_catalog import classify_candidates,extract_symbols
        tables=[pd.DataFrame({'Símbolo BYMA':['MSFT','PLTR','ADGO'],'Ticker en Mercado de Origen':['MSFT','PLTR','AGRO']}),pd.DataFrame({'Símbolo BYMA':['SPY','RSP']})]
        catalog=extract_symbols(tables)
        auto,unknown=classify_candidates(['NVDA','MSFT','PLTR','AL30','AGRO','MSFTD','SPY'],['NVDA','PLTR'],catalog)
        self.assertEqual(auto,['MSFT','SPY'])
        self.assertEqual(unknown,['AGRO','AL30','MSFTD'])
        self.assertNotIn('AGRO',catalog)
        self.assertEqual(classify_candidates(['MSFT'],[],[]),([],['MSFT']))
    def test_period_reporting_and_pdf(self):
        from reporting import period_metrics,build_pdf,real_deltas,leaders
        opening=pd.DataFrame({'nominales':[1.], 'precio_ars':[20000000.]},index=['NVDA'])
        ledger=usd_rows([],self.mep,self.idx[-1])
        result,h,a,c,audit=calculate(ledger,self.h,self.mep,{'SPY':self.etf,'RSP':self.etf},self.idx[-1],fee=.005,opening=opening,opening_date=self.idx[0])
        report,start=period_metrics(result,ledger,audit,self.idx[-1],self.idx[0])
        self.assertEqual(start,self.idx[0])
        self.assertAlmostEqual(report.iloc[0].tir_periodo,.1,places=7)
        self.assertAlmostEqual(report.iloc[1].tir_periodo,.5,places=7)
        self.assertAlmostEqual(real_deltas(report)[0][1],-8000.)
        self.assertEqual(leaders(a)[0][0][0],'NVDA')
        pdf=build_pdf(report,a,start,self.idx[-1])
        self.assertTrue(pdf.startswith(b'%PDF'))
        self.assertIn(b'/Count 1',pdf)
        report.loc[0,'tir']=np.nan
        report,start=period_metrics(report,ledger,audit,self.idx[-1],self.idx[0])
        self.assertAlmostEqual(report.iloc[0].tir_periodo,.1,places=7)
        from reporting import period_irr
        self.assertTrue(np.isnan(period_irr(pd.DataFrame({'fecha':[self.idx[0],self.idx[-1]],'flujo':[-100.,0.]}),self.idx[-1])))
        self.assertTrue(build_pdf(report,a,start,self.idx[-1]).startswith(b'%PDF'))
    def test_byma_local_catalog_and_defaults(self):
        from cedear_catalog import load_catalog,selected_defaults
        catalog,_=load_catalog()
        self.assertEqual(len(catalog),453)
        self.assertTrue({'META','MSFT','SPY','RSP','XLU','BA.C','AKO.B'}.issubset(catalog))
        self.assertEqual(selected_defaults(['META','AL30','NVDA'],['NVDA'],catalog),['META'])
        self.assertEqual(selected_defaults(['META','AL30','MSFT'],[],catalog,['AL30'],['META','AL30']),['AL30','MSFT'])
    def test_benchmark_identity_not_position(self):
        from reporting import benchmark_rows,ordered_results,build_pdf
        opening=pd.DataFrame({'nominales':[1.], 'precio_ars':[20000000.]},index=['NVDA'])
        ledger=usd_rows([],self.mep,self.idx[-1])
        result,h,a,c,audit=calculate(ledger,self.h,self.mep,{'RSP':self.etf*pd.Series([1,1,1,1,1,0.8],index=self.idx),'SPY':self.etf},self.idx[-1],fee=.005,opening=opening,opening_date=self.idx[0])
        from reporting import period_metrics
        result,start=period_metrics(result,ledger,audit,self.idx[-1],self.idx[0])
        shuffled=result.sample(frac=1,random_state=7)
        rows={name:(gain,delta) for name,gain,delta in benchmark_rows(shuffled)}
        self.assertAlmostEqual(rows['SPY · Buy & Hold'][0],10000)
        self.assertAlmostEqual(rows['SPY · Buy & Hold'][1],-8000)
        self.assertAlmostEqual(rows['RSP · Buy & Hold'][0],4000)
        self.assertAlmostEqual(rows['RSP · Buy & Hold'][1],-2000)
        self.assertEqual(ordered_results(shuffled).iloc[0].estrategia,'Cartera real')
        self.assertTrue(build_pdf(shuffled,a,start,self.idx[-1]).startswith(b'%PDF'))
    def test_ux_semantic_colors_and_steps(self):
        from ux import sign_color,chart_color,progress_steps
        self.assertEqual(sign_color(10),'#18734F')
        self.assertEqual(sign_color(-10),'#B44141')
        self.assertEqual(sign_color(float('nan')),sign_color(0))
        self.assertNotEqual(chart_color('Cartera real',10),chart_color('SPY · Flujos',10))
        self.assertEqual(progress_steps(True,False,True,False,True),[('Fechas','ready'),('Movimientos','pending'),('Tenencia inicial','pending'),('Tenencia final','ready')])
        self.assertNotIn('Tenencia inicial',dict(progress_steps(True,True,False,False,True)))
    def test_automatic_selection_independent_of_widget(self):
        from cedear_catalog import load_catalog,resolve_selection
        catalog,_=load_catalog()
        candidates=['META','MSFT','NVDA','AL30','FB']
        for required in (['NVDA'],['NVDA','META']):
            selected,excluded,manual=resolve_selection(candidates,required,catalog,[],[])
            self.assertEqual(selected,['META','MSFT','NVDA'])
            self.assertEqual(excluded,[])
            self.assertEqual(manual,[])
        selected,excluded,manual=resolve_selection(candidates,['NVDA'],catalog,['MSFT','NVDA'],['FB','META'])
        self.assertEqual(selected,['FB','META','NVDA'])
        self.assertEqual(excluded,['MSFT'])
        self.assertEqual(manual,['FB'])
    def test_closed_cedears_end_to_end_both_modes(self):
        from cedear_catalog import load_catalog,resolve_selection
        from engine import candidates
        cols=['Concertacion','Tipo','Descripcion','Ticker','Cantidad','Precio','Moneda','Importe']
        rows=[]
        def trade(i,n,t,q,amount):
            side='COMPRA' if q>0 else 'VENTA'
            rows.append([self.idx[i],'Boleto',f'Boleto / {n} / {side} / 1 / {t} / usd',t,q,1,'Dólares',amount])
        trade(0,1,'NVDA',10,-10000)
        trade(1,2,'META',5,-500)
        trade(2,3,'META',-5,700)
        rows.append([self.idx[2],'Dividendo','Dividendo en efectivo / META','META',0,0,'Dólares',20])
        trade(1,4,'MSFT',3,-300)
        trade(3,5,'MSFT',-3,240)
        trade(1,6,'AL30',10,-1000)
        trade(4,7,'AL30',-10,1100)
        raw=parse_movements(pd.DataFrame(rows,columns=cols))
        h=pd.DataFrame({'nominales':[10.],'precio_ars':[1100000.]},index=['NVDA'])
        opening=pd.DataFrame({'nominales':[10.],'precio_ars':[1000000.]},index=['NVDA'])
        catalog,_=load_catalog()
        for period in (False,True):
            with self.subTest(period=period):
                active=raw[raw.fecha>self.idx[0]] if period else raw
                initial=opening if period else None
                selected,_,_=resolve_selection(candidates(active),h.index,catalog)
                self.assertEqual(selected,['META','MSFT','NVDA'])
                ops,check=reconcile(active,selected,h,opening=initial)
                self.assertTrue((check.diferencia.abs()<1e-6).all())
                self.assertEqual(check.loc['META','declarados'],0)
                ledger=usd_rows(ops,self.mep,self.idx[-1])
                result,_,attrib,_,_=calculate(ledger,h,self.mep,{'SPY':self.etf,'RSP':self.etf},self.idx[-1],fee=.005,opening=initial,opening_date=self.idx[0] if period else None)
                self.assertAlmostEqual(attrib.loc['META','resultado_usd'],220)
                self.assertAlmostEqual(attrib.loc['MSFT','resultado_usd'],-60)
                self.assertAlmostEqual(result.iloc[0].resultado,1160)
                self.assertNotIn('AL30',ledger.ticker.tolist())
    def test_selection_streamlit_reruns(self):
        from streamlit.testing.v1 import AppTest
        script = """
import streamlit as st
from cedear_selection_ui import render_selection
period=st.checkbox('Por período')
show=st.checkbox('Datos completos',value=True)
if show:
    selected,*_=render_selection(['NVDA','META','MSFT','AL30'],['NVDA'],['META','MSFT','NVDA'],'period' if period else 'full')
    st.text(','.join(selected))
"""
        at=AppTest.from_string(script).run()
        self.assertFalse(at.exception)
        self.assertEqual(at.text[0].value,'META,MSFT,NVDA')
        at.checkbox[1].uncheck().run()
        at.checkbox[1].check().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.text[0].value,'META,MSFT,NVDA')
        at.checkbox[0].check().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.text[0].value,'META,MSFT,NVDA')
        at.multiselect[1].set_value(['META']).run()
        self.assertFalse(at.exception)
        self.assertEqual(at.text[0].value,'MSFT,NVDA')
        at.checkbox[0].uncheck().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.text[0].value,'META,MSFT,NVDA')
    def test_performance_table_named_percentages(self):
        from reporting import performance_table,STRATEGIES,build_pdf
        result=pd.DataFrame({'estrategia':STRATEGIES,'resultado':[12500,9800,10300,17200,18400],'tir_periodo':[.125,.098,.103,.172,.184],'capital_neto':[100000]*5,'valor_final':[112500,109800,110300,117200,118400]})
        shuffled=result.sample(frac=1,random_state=3)
        table=performance_table(shuffled).set_index('Estrategia')
        self.assertAlmostEqual(table.loc['SPY · Buy & Hold','Rendimiento del período'],.103)
        self.assertAlmostEqual(table.loc['RSP · Flujos','Rendimiento del período'],.172)
        self.assertAlmostEqual(table.loc['RSP · Buy & Hold','Diferencia de la cartera real'],-5900)
        self.assertTrue(np.isnan(table.loc['Cartera real','Diferencia de la cartera real']))
        a=pd.DataFrame({'resultado_usd':[12500]},index=['NVDA'])
        self.assertTrue(build_pdf(shuffled,a,self.idx[0],self.idx[-1]).startswith(b'%PDF'))
    def test_approved_mep_local_only(self):
        from providers import read_mep_history,mep_history
        from pathlib import Path
        import tempfile
        data,cutoff=read_mep_history()
        self.assertEqual(cutoff,pd.Timestamp('2026-12-09'))
        self.assertAlmostEqual(data.loc[cutoff],1659.86)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'approved.csv'
            path.write_text('fecha,MEP\n2026-12-10,1234.56\n')
            extended,_=read_mep_history(byma_path=path)
            self.assertAlmostEqual(extended.loc[pd.Timestamp('2026-12-10')],1234.56)
            self.assertAlmostEqual(extended.loc[cutoff],1659.86)
            path.write_text('fecha,MEP\n2026-12-09,1234.56\n')
            with self.assertRaises(ValueError): read_mep_history(byma_path=path)
        with self.assertRaises(ValueError): mep_history(pd.Timestamp('2026-11-01'),data.index.max()+pd.Timedelta(days=1000))
    def test_app_startup(self):
        from streamlit.testing.v1 import AppTest
        from pathlib import Path
        at=AppTest.from_file(str(Path(__file__).parent/'app.py'),default_timeout=30).run()
        self.assertFalse(at.exception)
        self.assertTrue(any('Comparador de carteras' in x.value for x in at.title))
if __name__=='__main__':unittest.main()
