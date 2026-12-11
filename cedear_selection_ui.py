"""Explicit overrides to deterministic automatic classification."""
import streamlit as st
from cedear_catalog import classify_candidates,resolve_selection

def render_selection(candidates,required,catalog,scope):
    auto,unknown=classify_candidates(candidates,required,catalog)
    st.markdown('**CEDEARs incluidos en el análisis**')
    st.caption(f'{len(required)} símbolos de las tenencias, incluidos siempre.')
    if auto:
        st.success(f'{len(auto)} CEDEARs adicionales reconocidos automáticamente: '+', '.join(auto))
        st.caption('Incluye los comprados y vendidos en su totalidad durante el período.')
    else:
        st.caption('No se identificaron CEDEARs adicionales a los de las tenencias.')
    # Scope choices to the exact movement file, dates and visible universe.
    # Save explicit overrides separately from the widget so cleanup on rerun
    # never turns missing widget state into an implicit exclusion.
    def override(kind,label,options):
        if not options: return []
        key='cedear_'+kind+'_'+scope
        saved=key+'_explicit'
        if key not in st.session_state:
            st.session_state[key]=[t for t in st.session_state.get(saved,[]) if t in options]
        chosen=st.multiselect(label,options,key=key)
        st.session_state[saved]=list(chosen)
        return chosen
    manual=override('manual','Agregar CEDEARs no reconocidos (opcional)',unknown)
    with st.expander('Excluir CEDEARs reconocidos (opcional)'):
        excluded=override('exclude','Excluir del cálculo',auto)
    selected,excluded,manual=resolve_selection(candidates,required,catalog,excluded,manual)
    if excluded:
        st.warning('CEDEARs excluidos manualmente: '+', '.join(excluded))
    return selected,auto,unknown,excluded,manual
