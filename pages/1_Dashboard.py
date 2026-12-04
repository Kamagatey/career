import pandas as pd
import plotly.express as px
import streamlit as st
from services.analysis_service import kpis, monthly_counts, top_counts, top_counts_list
from services.skills_service import PROGRAMMING_LANGUAGES, demand_table
from ui.common import STRETCH, bar, empty_notice, load, low_volume_notice, setup

setup("Dashboard", "📊")
ctx = load()
df, n_inst = ctx.df, len(ctx.repos.insts.active())
if empty_notice(df):
    st.stop()
low_volume_notice(len(df))

k = kpis(df, n_inst)
row1 = st.columns(4)
row1[0].metric("Offres collectées", k["total"])
row1[1].metric("Nouvelles (7 derniers jours)", k["new_7d"])
row1[2].metric("Offres ouvertes", k["open"])
row1[3].metric("Institutions suivies", k["institutions"])
row2 = st.columns(4)
row2[0].metric("Offres expirées", k["expired"])
row2[1].metric("Métiers cibles", k["target"])
row2[2].metric("Dernière collecte", "—" if k["last_collection"] is None else k["last_collection"].strftime("%d/%m/%Y"))
row2[3].metric("Collectées sur 30 jours", k["last_30d"])
st.caption("« Métiers cibles » : intitulé ou catégorie contenant un mot-clé de la liste de `utils/targets.py` (heuristique).")

m = monthly_counts(df)
if not m.empty:
    fig = px.line(m, x="mois", y="offres", markers=True, title="Évolution des offres dans le temps")
    fig.update_layout(height=320, margin=dict(l=0, r=0, t=40, b=0))
    st.plotly_chart(fig, **STRETCH)
    n_fallback = int((df.ref_source == "collecte").sum())
    if n_fallback:
        st.caption(f"Date de publication, ou de collecte quand elle est absente ({n_fallback} offres concernées).")

c1, c2 = st.columns(2)
with c1:
    bar(top_counts(df, "institution_name"), "offres", "institution_name", "Offres par institution")
    bar(top_counts(df, "country"), "offres", "country", "Offres par pays")
with c2:
    bar(top_counts(df, "job_category"), "offres", "job_category", "Offres par catégorie de métier")
    bar(top_counts(df, "exp_bucket"), "offres", "exp_bucket", "Niveau d'expérience (années minimales)")

dem = demand_table(ctx.df_sk, len(df))
if dem.empty:
    st.info("Aucune compétence extraite pour le moment.")
else:
    c3, c4 = st.columns(2)
    with c3:
        bar(dem.head(15)[["skill", "offers"]].rename(columns={"offers": "offres"}), "offres", "skill", "Compétences les plus demandées")
    with c4:
        langs = dem[dem.skill.isin(PROGRAMMING_LANGUAGES)][["skill", "offers"]].rename(columns={"offers": "offres"})
        bar(langs, "offres", "skill", "Langages de programmation les plus recherchés")

st.subheader("Dernières opportunités détectées")
last = df.sort_values("collection_date", ascending=False).head(10)
st.dataframe(last[["institution_name", "job_title", "country", "status", "application_deadline", "official_url"]],
             hide_index=True, **STRETCH,
             column_config={"official_url": st.column_config.LinkColumn("Annonce", display_text="Ouvrir"),
                            "application_deadline": st.column_config.DateColumn("Date limite", format="DD/MM/YYYY"),
                            "institution_name": "Institution", "job_title": "Poste", "country": "Pays", "status": "Statut"})
