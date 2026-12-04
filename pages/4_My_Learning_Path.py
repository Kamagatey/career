import pandas as pd
import streamlit as st
from agents.intelligence_agent import ask, build_context
from services.matching_service import STATUS_LABEL, explain_offer, gap_analysis, my_skill_map, score_offers
from services.skills_service import CATALOG
from ui.common import STRETCH, empty_notice, get_ai, load, setup
from utils.profile_seed import SEED_SKILLS, SEED_TRAINING

setup("My Learning Path", "🎓")
ctx = load()
repos = ctx.repos
LABEL_TO_KEY = {v: k for k, v in STATUS_LABEL.items()}
CATS = list(CATALOG) + ["Autres compétences techniques"]
LEVELS = ["", "Débutant", "Intermédiaire", "Avancé", "Expert"]
TRAIN_STATUS = ["à venir", "en cours", "terminé", "abandonné"]

tab_skills, tab_train, tab_match = st.tabs(["Mon profil de compétences", "Formations et certifications", "Correspondance avec le marché"])

with tab_skills:
    rows = repos.my_skills.all()
    if not rows:
        st.info("Aucune compétence enregistrée.")
        if st.button("Initialiser avec mon profil de départ"):
            repos.my_skills.replace_all([{"skill_id": f"ms_{i:03d}", "skill_name": n, "learning_status": "acquise",
                                          "category": "", "proficiency_level": "", "acquisition_date": "", "evidence": "",
                                          "notes": "Profil de départ (modifiable)"} for i, n in enumerate(SEED_SKILLS, 1)])
            st.rerun()
    cur = pd.DataFrame(rows, columns=repos.my_skills.header)
    cur["learning_status"] = cur.learning_status.map(lambda s: STATUS_LABEL.get(s, STATUS_LABEL["a_developper"]))
    edited = st.data_editor(
        cur.drop(columns=["skill_id"]), num_rows="dynamic", **STRETCH, key="my_skills_editor",
        column_config={"skill_name": "Compétence", "category": st.column_config.SelectboxColumn("Catégorie", options=[""] + CATS),
                       "proficiency_level": st.column_config.SelectboxColumn("Niveau", options=LEVELS),
                       "learning_status": st.column_config.SelectboxColumn("Statut", options=list(STATUS_LABEL.values()), required=True),
                       "acquisition_date": "Date d'acquisition", "evidence": "Preuve (projet, certificat…)", "notes": "Notes"})
    if st.button("Enregistrer mes compétences"):
        out = []
        for i, r in enumerate(edited.fillna("").to_dict("records"), 1):
            if not str(r["skill_name"]).strip():
                continue
            r["learning_status"] = LABEL_TO_KEY.get(r["learning_status"], "a_developper")
            r["skill_id"] = f"ms_{i:03d}"
            out.append(r)
        repos.my_skills.replace_all(out)
        st.success(f"{len(out)} compétence(s) enregistrée(s).")

with tab_train:
    rows = repos.training.all()
    if not rows:
        if st.button("Ajouter ma formation initiale (licence, master 2, doctorat CIFRE)"):
            repos.training.replace_all([{"training_id": f"tr_{i:03d}", "training_name": n, "domain": d, "status": s,
                                         "provider": "", "official_url": "", "start_date": "", "end_date": "",
                                         "certificate_obtained": "", "notes": ""} for i, (n, d, s) in enumerate(SEED_TRAINING, 1)])
            st.rerun()
    cur = pd.DataFrame(rows, columns=repos.training.header).drop(columns=["training_id"])
    ed = st.data_editor(cur, num_rows="dynamic", **STRETCH, key="training_editor",
                        column_config={"training_name": "Formation", "provider": "Organisme", "domain": "Domaine",
                                       "official_url": st.column_config.LinkColumn("Lien officiel"),
                                       "start_date": "Début", "end_date": "Fin",
                                       "status": st.column_config.SelectboxColumn("Statut", options=TRAIN_STATUS),
                                       "certificate_obtained": st.column_config.SelectboxColumn("Certification obtenue", options=["", "oui", "non"]),
                                       "notes": "Notes personnelles"})
    if st.button("Enregistrer mes formations"):
        out = [dict(r, training_id=f"tr_{i:03d}") for i, r in enumerate(ed.fillna("").to_dict("records"), 1)
               if str(r["training_name"]).strip()]
        repos.training.replace_all(out)
        st.success(f"{len(out)} formation(s) enregistrée(s).")

with tab_match:
    df, df_sk = ctx.df, ctx.df_sk
    mine = my_skill_map(repos.my_skills.all())
    if not mine:
        st.info("Renseigner d'abord ton profil de compétences.")
        st.stop()
    if empty_notice(df) or df_sk.empty:
        st.stop()
    scope = st.radio("Offres à comparer", ["Métiers cibles ouverts ou non déterminés", "Toutes les offres ouvertes ou non déterminées", "Toutes les offres"])
    sub = df[df.status.isin(["open", "unknown"])] if scope != "Toutes les offres" else df
    if scope.startswith("Métiers"):
        sub = sub[sub.is_target]
    ids = list(sub.opportunity_id)
    if not ids:
        st.info("Aucune offre dans ce périmètre.")
        st.stop()
    sc = score_offers(df_sk, ids, mine).merge(df[["opportunity_id", "institution_name", "job_title", "official_url"]], on="opportunity_id")
    scored = sc.dropna(subset=["score"])
    c1, c2 = st.columns(2)
    c1.metric("Offres comparées", len(ids))
    c2.metric("Score moyen (offres avec compétences extraites)", "—" if scored.empty else f"{scored.score.mean():.0f} %")
    st.caption("Score = pondération des compétences de l'offre (exigée 1, souhaitée 0,5, mentionnée 0,25) × crédit de mon statut "
               "(acquise 1, en cours 0,5, à développer 0). Une offre sans compétence extraite n'a pas de score.")
    st.dataframe(sc.sort_values("score", ascending=False), hide_index=True, **STRETCH,
                 column_config={"score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%.0f"),
                                "n_competences": "Compétences", "institution_name": "Institution", "job_title": "Poste",
                                "official_url": st.column_config.LinkColumn("Annonce", display_text="Ouvrir"),
                                "opportunity_id": None})
    if not scored.empty:
        pick = st.selectbox("Expliquer le score d'une offre", scored.index,
                            format_func=lambda i: f"{scored.loc[i, 'institution_name']} — {scored.loc[i, 'job_title']} ({scored.loc[i, 'score']:.0f} %)")
        e = explain_offer(df_sk[df_sk.opportunity_id == scored.loc[pick, "opportunity_id"]], mine)
        st.dataframe(e["details"].rename(columns={"skill": "Compétence", "level": "Niveau dans l'offre"}), hide_index=True, **STRETCH)

    st.subheader("Écarts avec les offres visées")
    gap = gap_analysis(df_sk, ids, mine)
    if gap.empty:
        st.info("Aucune compétence extraite dans ce périmètre.")
    else:
        for label in ("Maîtrisée", "À renforcer", "Manquante"):
            part = gap[gap.classe == label].head(10)
            with st.expander(f"{label} ({(gap.classe == label).sum()})", expanded=label == "Manquante"):
                st.dataframe(part[["skill", "category", "offres", "demande_ponderee"]], hide_index=True, **STRETCH,
                             column_config={"skill": "Compétence", "category": "Catégorie", "offres": "Offres",
                                            "demande_ponderee": "Demande pondérée"})
        eco = gap[(gap.category == "Économie et finance") & (gap.classe != "Maîtrisée")].head(8)
        st.markdown("**Domaines économiques et financiers à approfondir** : " + (", ".join(eco.skill) if len(eco) else "aucun écart relevé dans ce périmètre."))
        strat = gap[gap.classe != "Maîtrisée"].head(8)
        st.markdown("**Compétences les plus stratégiques à acquérir** : " + (", ".join(strat.skill) if len(strat) else "—"))

    certs = [r["training_name"] for r in repos.training.all() if r.get("certificate_obtained") == "oui"]
    st.markdown("**Certifications obtenues** : " + (", ".join(certs) if certs else "aucune enregistrée."))
    if st.button("Suggérer des formations et certifications (appel IA)"):
        svc = get_ai(ctx)
        extra = {"ecarts_top15": gap.head(15).to_dict("records") if not gap.empty else [],
                 "mes_formations": repos.training.all()}
        with st.spinner("Analyse en cours…"):
            try:
                st.session_state["path_answer"] = ask(
                    svc, "À partir des écarts, quelles formations ou certifications cibler ? Les données ne contiennent pas de liste "
                         "de certifications issues des offres : préciser que ce sont des interprétations.", build_context(df, df_sk, mine, extra))
            except Exception as ex:  # noqa: BLE001
                st.error(f"L'analyse a échoué : {ex}")
    ans = st.session_state.get("path_answer")
    if ans:
        st.markdown("**Observations**\n" + "\n".join(f"- {x}" for x in ans.observations))
        st.markdown("**Interprétations (non vérifiées)**\n" + "\n".join(f"- {x}" for x in ans.interpretations))
        st.markdown("**Limites**\n" + "\n".join(f"- {x}" for x in ans.limites))
