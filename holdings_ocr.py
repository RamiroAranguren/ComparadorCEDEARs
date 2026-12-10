"""OCR for cropped Balanz holdings: ticker, description, nominales, blocked, ARS price.
No network calls or persistent cache. All extracted values require review.
"""
import re
import pandas as pd

COLS=['ticker','nominales','precio_ars']
QTY=r'(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,3}(?:\.[0-9]{3})+)'
PRICE=r'(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}'
ROW=re.compile(r'^([A-Za-z0-9][A-Za-z0-9.-]{0,11})\s+(.+?)\s+('+QTY+r')\s+('+QTY+r')\s+('+PRICE+r')$')

def distance(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        curr=[i]
        for j,y in enumerate(b,1):
            curr.append(min(curr[-1]+1,prev[j]+1,prev[j-1]+(x!=y)))
        prev=curr
    return prev[-1]

def parse_ocr(text,known_tickers=()):
    known={str(t).strip().upper() for t in known_tickers}
    rows=[]; warnings=[]
    for i,line in enumerate(text.splitlines(),1):
        line=' '.join(line.split())
        if not line: continue
        m=ROW.fullmatch(line)
        if not m:
            # Wrapped descriptions have no numeric tail. Flag lines with an apparent
            # quantity/price but no valid structure, and ticker-like short lines.
            if re.search(r'\d[\d,.]*\s+\d[\d,.]*\s+\d[\d,.]*$',line):
                warnings.append(f'Fila de lectura {i}: formato numérico o columnas no reconocidos. Agregar o revisar manualmente.')
            continue
        ticker,desc,qty,blocked,price=m.groups()
        ticker=ticker.upper()
        if ticker not in known and known:
            close=sorted(t for t in known if distance(ticker,t)==1)
            if len(close)==1:
                warnings.append(f'Ticker leído {ticker}; sugerencia {close[0]} según el Excel. Confirmar en la tabla.')
                ticker=close[0]
            else:
                warnings.append(f'Ticker {ticker} no identificado de forma inequívoca en movimientos. Revisar.')
        q=float(qty.replace(',','').replace('.',''))
        p=float(price.replace(',',''))
        if q<=0 or p<=0:
            warnings.append(f'{ticker}: nominales o precio no positivos. Revisar.')
        rows.append({'ticker':ticker,'nominales':q,'precio_ars':p})
    out=pd.DataFrame(rows,columns=COLS)
    if not rows:
        warnings.append('No se reconocieron filas completas. Recortá la captura o ingresá los datos manualmente.')
    if out.ticker.duplicated().any():
        warnings.append('Hay tickers duplicados; revisá la tabla antes de calcular.')
    return out,warnings

def recognize_holdings(image,known_tickers=()):
    from PIL import ImageOps
    import pytesseract
    if image.width<100 or image.height<30 or image.width*image.height>12000000:
        raise ValueError('Captura demasiado pequeña o grande. Recortá solo las filas de CEDEARs.')
    # Threefold enlargement of a small screenshot; bound peak memory.
    scale=max(1,min(3,2200/image.width,2800/image.height))
    im=ImageOps.autocontrast(image.convert('L').resize((round(image.width*scale),round(image.height*scale))))
    text=pytesseract.image_to_string(im,lang='eng',config='--psm 6',timeout=20)
    return parse_ocr(text,known_tickers)
