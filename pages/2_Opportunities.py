import pandas as pd
import streamlit as st
from services.analysis_service import AUD_0_3, AUD_3_5, AUD_EARLY, AUD_PHD
from services.skills_service import LEVEL_LABEL
from ui.common import STRETCH, empty_notice, load, setup

setup("Opportunities", "💼")
ctx = load()
df, repos = ctx.df, ctx.repos
if empty_notice(df):
    st.stop()

STATUS_FR = {"open": "Ouverte", "expired": "Expirée", "unreachable": "Inaccessible", "unknown": "Non déterminé"}

with st.expander("Filtres", expanded=True):
    q = st.text_input("Recherche textuelle (titre, description, institution)")
    c1, c2, c3 = st.columns(3)
    inst = c1.multiselect("Institution", sorted(df.institution_name.unique()))
    cat = c2.multiselect("Métier (catégorie)", sorted(df.job_category.unique()))
    country = c3.multiselect("Pays", sorted(df.country.unique()))
    c4, c5, c6 = st.columns(3)
    contract = c4.multiselect("Type de contrat", sorted(df.contract_type.unique()))
    exp = c5.multiselect("Niveau d'expérience", ["0–2 ans", "3–5 ans", "6–9 ans", "10 ans et +", "Non précisé"])
    edu = c6.multiselect("Niveau de diplôme (déduit du texte)", ["Licence", "Master", "Doctorat", "Non précisé"])
    c7, c8, c9 = st.columns(3)
    skills_all = sorted({s for lst in df.skills for s in lst})
    skills = c7.multiselect("Compétences (au moins une)", skills_all)
    status = c8.multiselect("Statut", list(STATUS_FR), format_func=STATUS_FR.get)
    aud = c9.multiselect("Public visé (déduit du texte)", [AUD_PHD, AUD_EARLY, AUD_0_3, AUD_3_5])
    dmin, dmax = df.reference_date.min(), df.reference_date.max()
    period = None
    if pd.notna(dmin) and dmin.date() != dmax.date():
        period = st.slider("Date de publication (ou de collecte)", dmin.date(), dmax.date(), (dmin.date(), dmax.date()))
    f1, f2 = st.columns(2)
    only_fav = f1.checkbox("Favoris uniquement")
    only_unreviewed = f2.checkbox("Non examinées uniquement")

m = pd.Series(True, index=df.index)
if q:
    ql = q.lower()
    m &= (df.job_title.str.lower().str.contains(ql, na=False, regex=False) | df.description.str.lower().str.contains(ql, na=False, regex=False)
          | df.institution_name.str.lower().str.contains(ql, na=False, regex=False))
for col, vals in (("institution_name", inst), ("job_category", cat), ("country", country), ("contract_type", contract),
                  ("exp_bucket", exp), ("education_level", edu), ("status", status)):
    if vals:
        m &= df[col].isin(vals)
if skills:
    m &= df.skills.apply(lambda l: any(s in l for s in skills))
if aud:
    m &= df.audiences.apply(lambda l: any(a in l for a in aud))
if period:
    d = df.reference_date.dt.date
    m &= d.isna() | ((d >= period[0]) & (d <= period[1]))
if only_fav:
    m &= df.is_favorite
if only_unreviewed:
    m &= ~df.reviewed
view = df[m].sort_values("collection_date", ascending=False).reset_index(drop=True)
st.caption(f"{len(view)} offre(s) sur {len(df)}. Les offres expirées sont conservées pour l'analyse historique.")

table = view[["is_favorite", "is_interesting", "reviewed", "institution_name", "job_title", "country", "contract_type",
              "exp_bucket", "status", "application_deadline", "official_url"]].copy()
table["status"] = table.status.map(STATUS_FR)
event = st.dataframe(table, hide_index=True, **STRETCH, on_select="rerun", selection_mode="single-row",
                     column_config={"is_favorite": st.column_config.CheckboxColumn("★"),
                                    "is_interesting": st.column_config.CheckboxColumn("Intéressante"),
                                    "reviewed": st.column_config.CheckboxColumn("Examinée"),
                                    "institution_name": "Institution", "job_title": "Poste", "country": "Pays",
                                    "contract_type": "Contrat", "exp_bucket": "Expérience", "status": "Statut",
                                    "application_deadline": st.column_config.DateColumn("Date limite", format="DD/MM/YYYY"),
                                    "official_url": st.column_config.LinkColumn("Annonce", display_text="Ouvrir")})
st.download_button("Exporter la sélection (CSV)", table.to_csv(index=False).encode("utf-8"), "opportunities.csv", "text/csv")

rows = event.selection.rows if event and event.selection else []
if not rows:
    st.info("Sélectionner une ligne du tableau pour afficher la fiche détaillée.")
    st.stop()

r = view.iloc[rows[0]]
st.divider()
st.subheader(f"{r.job_title}")
st.caption(f"{r.institution_name} · {r.country} · {r.contract_type}")
st.link_button("Ouvrir l'annonce officielle", r.official_url)

with st.form(f"flags_{r.opportunity_id}"):
    a, b, c = st.columns(3)
    fav = a.checkbox("Favori", value=bool(r.is_favorite))
    interesting = b.checkbox("Intéressante", value=bool(r.is_interesting))
    reviewed = c.checkbox("Déjà examinée", value=bool(r.reviewed))
    if st.form_submit_button("Enregistrer"):
        repos.opps.set_flags(r.opportunity_id, is_favorite=fav, is_interesting=interesting, reviewed=reviewed)
        st.rerun()

def fmt(v):
    return "Non précisé dans l'annonce" if v is None or (isinstance(v, float) and pd.isna(v)) or v == "" else v

g1, g2 = st.columns(2)
with g1:
    st.markdown(f"**Statut** : {STATUS_FR.get(r.status, r.status)}")
    st.markdown(f"**Date de publication** : {r.publication_date.strftime('%d/%m/%Y') if pd.notna(r.publication_date) else 'Non précisée'}")
    st.markdown(f"**Date limite** : {r.application_deadline.strftime('%d/%m/%Y') if pd.notna(r.application_deadline) else 'Non précisée'}")
    st.markdown(f"**Ville** : {fmt(r.city)}")
    st.markdown(f"**Expérience minimale (années)** : {fmt(r.experience_min)}")
with g2:
    st.markdown(f"**Diplôme requis (texte de l'annonce)** : {fmt(r.education_required)}")
    st.markdown(f"**Langues** : {', '.join(r.languages) if len(r.languages) else 'Non précisées'}")
    st.markdown(f"**Public visé (déduit)** : {', '.join(r.audiences) if len(r.audiences) else '—'}")
    st.markdown(f"**Confiance de l'extraction** : {fmt(r.extraction_confidence)}")
    st.markdown(f"**Informations absentes** : {', '.join(r.missing_fields) if len(r.missing_fields) else 'aucune'}")

sk = ctx.df_sk[ctx.df_sk.opportunity_id == r.opportunity_id]
if sk.empty:
    st.caption("Aucune compétence extraite pour cette offre.")
else:
    sk = sk.assign(niveau=sk.level.map(LEVEL_LABEL))[["skill", "category", "niveau", "quote"]]
    st.markdown("**Compétences (avec la preuve dans l'annonce)**")
    st.dataframe(sk, hide_index=True, **STRETCH,
                 column_config={"skill": "Compétence", "category": "Catégorie", "niveau": "Niveau", "quote": "Extrait de l'annonce"})
with st.expander("Description originale"):
    st.write(r.description)
