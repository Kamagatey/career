import json
import uuid
import plotly.express as px
import streamlit as st
from agents.intelligence_agent import answer_to_markdown, ask, build_context
from services.analysis_service import AUD_0_3, AUD_3_5, AUD_EARLY, AUD_PHD, monthly_counts, top_counts, top_counts_list
from services.matching_service import my_skill_map
from services.skills_service import demand_by_group, demand_table
from ui.common import STRETCH, bar, empty_notice, get_ai, load, low_volume_notice, setup
from utils.helpers import now_iso

setup("Market Analysis", "📈")
ctx = load()
df, df_sk, repos = ctx.df, ctx.df_sk, ctx.repos
if empty_notice(df):
    st.stop()
low_volume_notice(len(df))

t_over, t_cmp, t_seg, t_ai = st.tabs(["Vue d'ensemble", "Comparer les institutions", "Publics cibles", "Poser une question (IA)"])

with t_over:
    c1, c2 = st.columns(2)
    with c1:
        bar(top_counts(df, "job_category"), "offres", "job_category", "Métiers les plus recherchés")
        bar(top_counts(df, "country"), "offres", "country", "Pays proposant le plus d'offres")
        bar(top_counts(df, "exp_bucket"), "offres", "exp_bucket", "Expérience exigée (années minimales)")
    with c2:
        bar(top_counts(df, "institution_name"), "offres", "institution_name", "Institutions qui recrutent le plus")
        bar(top_counts(df, "education_level"), "offres", "education_level", "Diplômes demandés (déduits du texte)")
        bar(top_counts_list(df, "languages"), "offres", "languages", "Langues demandées")
    dem = demand_table(df_sk, len(df))
    if not dem.empty:
        bar(dem.head(15)[["skill", "explicit_pct"]].rename(columns={"explicit_pct": "% des offres"}), "% des offres", "skill",
            "Compétences dominantes (% des offres, explicites)")
    mm = monthly_counts(df)
    if not mm.empty:
        fig = px.line(mm, x="mois", y="offres", markers=True, title="Évolution des recrutements (offres détectées par mois)")
        fig.update_layout(height=320, margin=dict(l=0, r=0, t=40, b=0))
        st.plotly_chart(fig, **STRETCH)
    st.caption("« Diplômes » et « expérience » viennent des champs extraits ; « non précisé » signale une information absente de l'annonce.")

with t_cmp:
    insts = sorted(df.institution_name.unique())
    chosen = st.multiselect("Institutions à comparer", insts, default=insts[:3])
    if len(chosen) < 2:
        st.info("Sélectionner au moins deux institutions.")
    else:
        sub = df[df.institution_name.isin(chosen)]
        sizes = sub.groupby("institution_name")["opportunity_id"].nunique().to_dict()
        st.caption("Offres : " + " · ".join(f"{k} ({v})" for k, v in sizes.items()))
        small = [k for k, v in sizes.items() if v < 10]
        if small:
            st.warning(f"Moins de 10 offres pour : {', '.join(small)} — différences non concluantes.")
        mat = demand_by_group(df_sk[df_sk.opportunity_id.isin(sub.opportunity_id)], sizes, "institution_name", top=20)
        if mat.empty:
            st.info("Pas de compétences extraites pour ces institutions.")
        else:
            st.markdown("**Compétences explicites (% des offres de chaque institution)**")
            st.dataframe(mat, **STRETCH)
        for col, label in (("exp_bucket", "Expérience minimale"), ("education_level", "Diplôme (déduit)")):
            ct = (sub.groupby(["institution_name", col]).size().unstack(fill_value=0))
            st.markdown(f"**{label} (% des offres)**")
            st.dataframe((ct.div(ct.sum(axis=1), axis=0) * 100).round(1), **STRETCH)

with t_seg:
    st.caption("Segments déduits par mots-clés du texte de l'annonce et de l'expérience minimale extraite : heuristiques, à vérifier sur les fiches.")
    seg = st.radio("Public", [AUD_PHD, AUD_EARLY, AUD_0_3, AUD_3_5], horizontal=True)
    sub = df[df.audiences.apply(lambda l: seg in l)]
    st.metric("Offres dans ce segment", f"{len(sub)} sur {len(df)}")
    if sub.empty:
        st.info("Aucune offre dans ce segment pour le moment.")
    else:
        if len(sub) < 10:
            st.warning("Moins de 10 offres : lecture indicative seulement.")
        c1, c2 = st.columns(2)
        with c1:
            bar(top_counts(sub, "institution_name"), "offres", "institution_name", "Institutions")
        with c2:
            bar(top_counts(sub, "job_category"), "offres", "job_category", "Métiers")
        d2 = demand_table(df_sk[df_sk.opportunity_id.isin(sub.opportunity_id)], len(sub))
        if not d2.empty:
            bar(d2.head(12)[["skill", "explicit_pct"]].rename(columns={"explicit_pct": "% des offres"}), "% des offres", "skill", "Compétences du segment")
        st.dataframe(sub[["institution_name", "job_title", "country", "status", "official_url"]], hide_index=True, **STRETCH,
                     column_config={"official_url": st.column_config.LinkColumn("Annonce", display_text="Ouvrir")})

with t_ai:
    st.caption("Les statistiques sont calculées ici ; le modèle ne voit que ce résumé et doit séparer observations et interprétations.")
    EXAMPLES = ["Quelles compétences sont les plus demandées par la BAD ?",
                "Quelles sont les différences entre un Data Scientist à la Banque mondiale et au FMI ?",
                "Quels postes correspondent à un doctorat en statistiques et machine learning ?",
                "Quelles compétences économiques me manquent pour devenir Quantitative Economist ?",
                "Quelles certifications sont les plus pertinentes pour travailler au FMI ?",
                "Quels métiers combinent statistiques, économie et intelligence artificielle ?"]
    pick = st.selectbox("Exemples de questions", [""] + EXAMPLES)
    question = st.text_area("Question", value=pick, height=80)
    if st.button("Analyser (appel IA)") and question.strip():
        svc = get_ai(ctx)
        with st.spinner("Analyse en cours…"):
            try:
                mine = my_skill_map(repos.my_skills.all())
                ans = ask(svc, question.strip(), build_context(df, df_sk, mine))
                st.session_state["market_answer"] = (question.strip(), ans)
            except Exception as e:  # noqa: BLE001
                st.error(f"L'analyse a échoué : {e}")
    saved = st.session_state.get("market_answer")
    if saved:
        q, ans = saved
        st.markdown("**Observations**\n" + "\n".join(f"- {x}" for x in ans.observations))
        st.markdown("**Interprétations (non vérifiées)**\n" + "\n".join(f"- {x}" for x in ans.interpretations))
        st.markdown("**Limites**\n" + "\n".join(f"- {x}" for x in ans.limites))
        scope = f"{len(df)} offres enregistrées au {now_iso()[:10]}"
        c1, c2 = st.columns(2)
        c1.download_button("Exporter en Markdown", answer_to_markdown(q, ans, scope), "analyse.md")
        if c2.button("Enregistrer dans l'onglet ANALYSIS"):
            repos.analysis.append({"analysis_id": f"an_{uuid.uuid4().hex[:8]}", "analysis_date": now_iso(), "analysis_type": "question",
                                   "institution": "", "period": "", "summary": q,
                                   "findings": json.dumps({"observations": ans.observations, "interpretations": ans.interpretations}, ensure_ascii=False),
                                   "data_scope": scope, "confidence_notes": " | ".join(ans.limites)})
            st.success("Analyse enregistrée.")
    st.caption("Export PDF : non disponible dans cette version (Markdown uniquement).")
