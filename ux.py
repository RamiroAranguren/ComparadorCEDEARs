"""Presentation-only semantic colors and input statuses."""
import math

def sign_color(value):
    try: v=float(value)
    except (TypeError,ValueError): return '#526679'
    if not math.isfinite(v) or v==0: return '#526679'
    return '#18734F' if v>0 else '#B44141'

def chart_color(strategy,value):
    color=sign_color(value)
    if strategy=='Cartera real': return color
    return {'#18734F':'#5CA486','#B44141':'#D48989','#526679':'#91A9BC'}[color]

def status_style(kind):
    return {
        'ready':('#176447','#E7F4ED','✓'),
        'pending':('#825000','#FFF3D6','○'),
        'review':('#825000','#FFF3D6','!'),
        'error':('#A12932','#FCE9E9','!'),
    }[kind]

def progress_steps(date_ok,moves_ok,period,initial_ok,final_ok):
    result=[('Fechas','ready' if date_ok else 'error'),('Movimientos','ready' if moves_ok else 'pending')]
    if period: result.append(('Tenencia inicial','ready' if initial_ok else 'pending'))
    result.append(('Tenencia final','ready' if final_ok else 'pending'))
    return result
