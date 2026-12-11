from providers import read_mep_history
series, cutoff = read_mep_history()
print('Último cierre aprobado:', series.index.max().date(), series.iloc[-1])
