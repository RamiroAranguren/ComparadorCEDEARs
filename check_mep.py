"""Live provider smoke check (public market data only)."""
import pandas as pd
from providers import mep_history

end=pd.Timestamp('2026-12-10')
try:
    series,source=mep_history(pd.Timestamp('2026-11-01'),end)
    print(f'MEP_CHECK_OK {end:%Y-%m-%d} {series.loc[end]:.4f}')
    print(source)
except Exception as exc:
    print(f'MEP_CHECK_FAILED: {exc}')
    raise
