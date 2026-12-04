import json
import re
import pandas as pd
import streamlit as st
from agents.research_agent import ResearchAgent
from database.schemas import Institution
from services.scraping_service import PlaywrightFetcher, PoliteFetcher
from sources.registry import has_dedicated_source
from ui.common import STRETCH, get_ai, load, setup

setup("Scraping & Sources", "🛰️")
ctx = load()
repos = ctx.repos
t_src, t_run, t_hist, t_cost = st.tabs(["Sources", "Lancer une collecte", "Historique et erreurs", "Coûts IA"])

with t_src:
    insts = repos.insts.all()
    counts = ctx.df.institution_id.value_counts().to_dict() if len(ctx.df) else {}
    st.dataframe(pd.DataFrame([{"id": i.institution_id, "Institution": i.institution_name, "Active": i.active,
                                "Portail officiel": i.career_url, "Fréquence": i.collection_frequency,
                                "Dernière collecte": i.last_collection, "Offres": counts.get(i.institution_id, 0),
                                "Connecteur": "dédié" if has_dedicated_source(i.institution_id) else "générique"} for i in insts]),
                 hide_index=True, **STRETCH,
                 column_config={"Portail officiel": st.column_config.LinkColumn("Portail officiel")})
    st.subheader("Ajouter ou modifier une institution")
    by_id = {i.institution_id: i for i in insts}
    choice = st.selectbox("Institution", ["➕ Nouvelle institution"] + list(by_id), format_func=lambda k: k if k.startswith("➕") else f"{k} — {by_id[k].institution_name}")
    cur = by_id.get(choice)
    with st.form(f"inst_{choice}"):
        new_id = st.text_input("Identifiant (minuscules, sans espace)", value=cur.institution_id if cur else "", disabled=cur is not None)
        name = st.text_input("Nom", value=cur.institution_name if cur else "")
        website = st.text_input("Site officiel", value=cur.official_website if cur else "")
        career = st.text_input("URL du portail de recrutement officiel", value=cur.career_url if cur else "")
        c1, c2, c3 = st.columns(3)
        country = c1.text_input("Pays du siège", value=cur.country if cur else "")
        itype = c2.text_input("Type d'institution", value=cur.institution_type if cur else "")
        freq = c3.selectbox("Fréquence de collecte", ["weekly", "daily", "monthly"],
                            index=["weekly", "daily", "monthly"].index(cur.collection_frequency) if cur and cur.collection_frequency in ("weekly", "daily", "monthly") else 0)
        extra = st.text_input("Domaines officiels supplémentaires (virgules, sans https:// ; plateforme partagée : hote/chemin, ex. careers.smartrecruiters.com/OECD)",
                              value=", ".join(cur.extra_domains) if cur else "")
        cats = st.text_area("Catégories d'offres à surveiller (une par ligne ; vide = liste par défaut)",
                            value="\n".join(cur.target_categories) if cur else "")
        notes = st.text_area("Notes", value=cur.notes if cur else "")
        active = st.checkbox("Source active", value=cur.active if cur else True)
        if st.form_submit_button("Enregistrer"):
            iid = cur.institution_id if cur else new_id.strip().lower()
            if not re.fullmatch(r"[a-z0-9_]{2,20}", iid) or not name.strip():
                st.error("Identifiant (2–20 caractères a-z, 0-9, _) et nom obligatoires.")
            else:
                repos.insts.upsert(Institution(
                    institution_id=iid, institution_name=name.strip(), official_website=website.strip(), career_url=career.strip(),
                    country=country, institution_type=itype, active=active, collection_frequency=freq,
                    last_collection=cur.last_collection if cur else "", notes=notes, source_type="official_portal",
                    extra_domains=[d.strip().lower() for d in extra.split(",") if d.strip()],
                    target_categories=[c.strip() for c in cats.splitlines() if c.strip()]))
                st.success("Institution enregistrée.")
                if not has_dedicated_source(iid):
                    st.info("Connecteur générique utilisé : il s'appuie sur le site officiel, l'URL du portail et les domaines supplémentaires saisis ci-dessus.")
                st.rerun()

with t_run:
    active = repos.insts.active()
    if not active:
        st.info("Aucune source active : activez une institution dans l'onglet Sources.")
        st.stop()
    chosen = st.multiselect("Institutions", [i.institution_id for i in active], default=[i.institution_id for i in active],
                            format_func=lambda k: next(i.institution_name for i in active if i.institution_id == k))
    c1, c2, c3 = st.columns(3)
    max_jobs = c1.number_input("Annonces max. par institution", 1, 100, 25)
    force = c2.checkbox("Réanalyser même si inchangées", help="Déclenche des appels IA supplémentaires.")
    pw = c3.checkbox("Navigateur Playwright", help="Pour les portails rendus en JavaScript (non testé).")
    st.info("Chaque annonce nouvelle ou modifiée déclenche un appel IA d'extraction ; la découverte utilise la recherche web OpenAI. "
            "Les annonces inchangées ne sont pas réanalysées.")
    if st.button("Lancer la collecte", type="primary", disabled=not chosen):
        svc = get_ai(ctx)
        agent = ResearchAgent(svc, PlaywrightFetcher() if pw else PoliteFetcher(), repos.opps, repos.insts, repos.logs,
                              max_jobs_per_institution=int(max_jobs))
        with st.spinner("Collecte en cours (plusieurs minutes possibles)…"):
            try:
                reports = agent.run(chosen, force=force)
            except Exception as e:  # noqa: BLE001
                st.error(f"La collecte a échoué : {e}")
                st.stop()
        st.success("Collecte terminée.")
        st.dataframe(pd.DataFrame([{"Institution": r.institution_id, "Statut": r.status, "Découvertes": r.found, "Nouvelles": r.new,
                                    "Mises à jour": r.updated, "Doublons (inchangées)": r.duplicates, "Non exploitables": r.unusable,
                                    "Erreurs": len(r.errors)} for r in reports]), hide_index=True, **STRETCH)
        for r in reports:
            for e in r.errors[:10]:
                st.caption(f"{r.institution_id} : {e}")
        st.caption(f"Appels IA pendant cette session : {svc.calls}")

with t_hist:
    from database.schemas import SHEETS
    logs = pd.DataFrame(repos.logs.b.read_all("SCRAPING_LOGS"))
    if logs.empty:
        st.info("Aucune collecte enregistrée.")
    else:
        logs = logs.iloc[:, : len(SHEETS["SCRAPING_LOGS"])]
        logs.columns = SHEETS["SCRAPING_LOGS"]
        for c in ("opportunities_found", "new_opportunities", "duplicates", "errors"):
            logs[c] = pd.to_numeric(logs[c], errors="coerce").fillna(0).astype(int)
        logs = logs.sort_values("execution_date", ascending=False)
        a, b, c, d = st.columns(4)
        a.metric("Offres découvertes", int(logs.opportunities_found.sum()))
        b.metric("Réellement nouvelles", int(logs.new_opportunities.sum()))
        c.metric("Doublons", int(logs.duplicates.sum()))
        det = [json.loads(x) if x.startswith("{") else {} for x in logs.details]
        d.metric("Non exploitables", sum(x.get("unusable", 0) for x in det))
        st.dataframe(logs.drop(columns=["details"]), hide_index=True, **STRETCH)
        st.subheader("Erreurs")
        errs = [{"date": r.execution_date, "institution": r.institution_id, "message": m}
                for r, x in zip(logs.itertuples(), det) for m in x.get("errors", [])]
        if errs:
            st.dataframe(pd.DataFrame(errs), hide_index=True, **STRETCH)
        else:
            st.caption("Aucune erreur enregistrée.")

with t_cost:
    st.caption(f"Opérations IA : {'activées' if ctx.settings.ai_enabled else 'DÉSACTIVÉES'} (variable AI_ENABLED) · "
               f"modèle d'extraction : {ctx.settings.openai_model or 'non configuré'} · "
               f"modèle d'analyse : {ctx.settings.openai_model_analysis or 'non configuré'}")
    st.markdown("**Tarifs officiels (à saisir depuis la grille de prix OpenAI, avec la date)**")
    from database.schemas import SHEETS
    pr = pd.DataFrame(repos.pricing.b.read_all("PRICING"), columns=SHEETS["PRICING"]) if repos.pricing.b.read_all("PRICING") else pd.DataFrame(columns=SHEETS["PRICING"])
    ed = st.data_editor(pr, num_rows="dynamic", **STRETCH, key="pricing_editor",
                        column_config={"model": "Modèle", "input_per_million": "Entrée ($ / M tokens)", "output_per_million": "Sortie ($ / M tokens)",
                                       "as_of": "Date du tarif", "source_url": st.column_config.LinkColumn("Source")})
    if st.button("Enregistrer les tarifs"):
        repos.pricing.b.replace_all("PRICING", [[str(v) for v in r] for r in ed.fillna("").values.tolist() if str(r[0]).strip()])
        st.success("Tarifs enregistrés.")
    usage = repos.usage.b.read_all("AI_USAGE")
    if usage:
        u = pd.DataFrame(usage, columns=SHEETS["AI_USAGE"])
        for c in ("input_tokens", "output_tokens", "estimated_cost"):
            u[c] = pd.to_numeric(u[c], errors="coerce")
        a, b, c = st.columns(3)
        a.metric("Appels", len(u))
        b.metric("Tokens (entrée + sortie)", int(u.input_tokens.fillna(0).sum() + u.output_tokens.fillna(0).sum()))
        c.metric("Coût estimé", f"{u.estimated_cost.sum():.4f} $" if u.estimated_cost.notna().any() else "tarif inconnu")
        st.caption(f"Appels sans tarif connu : {int(u.estimated_cost.isna().sum())} (coût non estimé, jamais inventé).")
        st.dataframe(u.sort_values("date", ascending=False).head(200), hide_index=True, **STRETCH)
    else:
        st.caption("Aucun appel IA enregistré.")
