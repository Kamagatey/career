import plotly.express as px
import streamlit as st
from agents.intelligence_agent import answer_to_markdown, ask, build_context
from services.analysis_service import AUD_0_3
from services.skills_service import cooccurrence, demand_by_group, demand_table, skills_rows_for_sheet, trend_table
from ui.common import STRETCH, bar, empty_notice, get_ai, load, low_volume_notice, setup
from utils.helpers import now_iso

setup("Skills Intelligence", "🧠")
ctx = load()
df, df_sk = ctx.df, ctx.df_sk
if empty_notice(df):
    st.stop()
if df_sk.empty:
    st.info("Aucune compétence extraite pour le moment.")
    st.stop()
low_volume_notice(len(df))

explicit = st.toggle("Compter uniquement les compétences explicitement demandées (exigées ou souhaitées)", value=True,
                     help="Sinon, les compétences simplement mentionnées dans l'annonce sont incluses.")
pct_col, off_col = ("explicit_pct", "explicit_offers") if explicit else ("pct_offers", "offers")
dem = demand_table(df_sk, len(df))
tabs = st.tabs(["Classement", "Par institution", "Par métier", "Par expérience", "Évolution", "Associations", "Synthèse IA"])

with tabs[0]:
    cat = st.multiselect("Catégories", sorted(dem.category.unique()))
    d = dem[dem.category.isin(cat)] if cat else dem
    top = d.sort_values(pct_col, ascending=False).head(25)
    bar(top[["skill", pct_col]].rename(columns={pct_col: "% des offres"}), "% des offres", "skill", "Compétences les plus demandées (% des offres)", height=520)
    st.dataframe(d.sort_values(pct_col, ascending=False), hide_index=True, **STRETCH,
                 column_config={"skill": "Compétence", "category": "Catégorie", "offers": "Offres (toutes mentions)",
                                "pct_offers": "% (toutes mentions)", "explicit_offers": "Offres (explicite)",
                                "explicit_pct": "% (explicite)", "required_offers": "Offres (exigée)"})
    if st.button("Recalculer l'onglet SKILLS du Sheet"):
        ctx.repos.backend.replace_all("SKILLS", skills_rows_for_sheet(dem, now_iso()))
        st.success("Onglet SKILLS recalculé à partir des offres.")


def group_tab(tab, col, label):
    with tab:
        sizes = df.groupby(col)["opportunity_id"].nunique().to_dict()
        sk = df_sk.merge(df[["opportunity_id", col]], on="opportunity_id", how="left", suffixes=("", "_o"))
        gcol = col if col in sk.columns else col + "_o"
        mat = demand_by_group(sk, sizes, gcol, explicit=explicit)
        if mat.empty:
            st.info("Pas assez de données.")
            return
        st.caption("Offres par groupe : " + " · ".join(f"{k} ({v})" for k, v in sizes.items()))
        fig = px.imshow(mat, text_auto=True, aspect="auto", color_continuous_scale="Blues", labels=dict(color="% des offres"))
        fig.update_layout(height=max(360, 28 * len(mat)), margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig, **STRETCH)
        small = [k for k, v in sizes.items() if v < 10]
        if small:
            st.warning(f"Moins de 10 offres : {', '.join(map(str, small))} — comparaison peu fiable.")

group_tab(tabs[1], "institution_name", "institution")
group_tab(tabs[2], "job_category", "métier")
group_tab(tabs[3], "exp_bucket", "expérience")

with tabs[4]:
    t, sizes = trend_table(df_sk, df)
    st.caption("Offres par fenêtre : " + " · ".join(f"{w} mois : {n}" for w, n in sizes.items()) + " (seuil : 30 offres)")
    if t.empty:
        st.info("Données insuffisantes pour une analyse temporelle fiable (moins de 30 offres par fenêtre).")
    else:
        st.dataframe(t, **STRETCH)
        st.caption("Fenêtres absentes du tableau : volume insuffisant.")

with tabs[5]:
    co = cooccurrence(df_sk, explicit=explicit)
    if co.empty:
        st.info("Aucune association fréquente (au moins 2 offres) pour le moment.")
    else:
        st.dataframe(co, hide_index=True, **STRETCH,
                     column_config={"skill_a": "Compétence A", "skill_b": "Compétence B", "offers": "Offres en commun"})

with tabs[6]:
    st.caption("La synthèse est rédigée par le modèle à partir de statistiques calculées ici ; elle sépare observations et interprétations.")
    if st.button("Générer la synthèse (appel IA)"):
        svc = get_ai(ctx)
        with st.spinner("Analyse en cours…"):
            try:
                ans = ask(svc, "Synthétise les compétences les plus recherchées et les tendances visibles.", build_context(df, df_sk))
            except Exception as e:  # noqa: BLE001
                st.error(f"L'analyse a échoué : {e}")
                st.stop()
        st.session_state["skills_answer"] = ans
    ans = st.session_state.get("skills_answer")
    if ans:
        st.markdown("**Observations**\n" + "\n".join(f"- {x}" for x in ans.observations))
        st.markdown("**Interprétations (non vérifiées)**\n" + "\n".join(f"- {x}" for x in ans.interpretations))
        st.markdown("**Limites**\n" + "\n".join(f"- {x}" for x in ans.limites))
        st.download_button("Exporter en Markdown", answer_to_markdown("Synthèse des compétences", ans, f"{len(df)} offres"),
                           "synthese_competences.md")
