import streamlit as st
from ui.common import load, setup

setup("International Career Intelligence", "🌍")
ctx = load()
st.write("Veille stratégique sur les opportunités et compétences recherchées dans les institutions internationales. "
         "Utiliser la barre latérale pour naviguer entre les six pages.")
c1, c2, c3 = st.columns(3)
c1.metric("Offres enregistrées", len(ctx.df))
c2.metric("Institutions actives", len(ctx.repos.insts.active()))
c3.metric("Dernière collecte", "—" if ctx.df.empty else ctx.df.collection_date.max().strftime("%d/%m/%Y"))
st.caption("Toutes les valeurs affichées proviennent des données enregistrées dans Google Sheets.")
