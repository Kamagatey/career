"""Registre des sources. Pour ajouter une institution : créer sources/xxx.py et l'enregistrer ici."""
from database.schemas import Institution
from sources.afdb import AfDBSource
from sources.base_source import BaseSource
from sources.imf import IMFSource
from sources.world_bank import WorldBankSource

SOURCES: dict[str, type[BaseSource]] = {"wb": WorldBankSource, "imf": IMFSource, "afdb": AfDBSource}

DEFAULT_INSTITUTIONS = [
    Institution(institution_id="afdb", institution_name="Banque africaine de développement",
                official_website="https://www.afdb.org", career_url="https://www.afdb.org/en/about-us/careers",
                institution_type="banque_de_developpement", notes="URL du portail à vérifier avant collecte"),
    Institution(institution_id="wb", institution_name="World Bank Group",
                official_website="https://www.worldbank.org",
                career_url="https://worldbankgroup.csod.com/ux/ats/careersite/1/home?c=worldbankgroup",
                institution_type="banque_de_developpement"),
    Institution(institution_id="imf", institution_name="International Monetary Fund",
                official_website="https://www.imf.org", career_url="https://imf.wd5.myworkdayjobs.com/IMF",
                institution_type="organisation_financiere", extra_domains=["imf.wd5.myworkdayjobs.com"],
                notes="Offres sur Workday (hôte vérifié le 2026-12-04, page rendue en JavaScript : Playwright requis). "
                      "imf.org renvoie 403 aux robots."),
]


def _i(iid, name, site, career, country, itype, extra=None, notes=""):
    """Institution ajoutée INACTIVE par défaut : à activer une par une (coût IA) après vérification du portail."""
    return Institution(institution_id=iid, institution_name=name, official_website=site, career_url=career,
                       country=country, institution_type=itype, active=False, extra_domains=extra or [], notes=notes)


_VERIFIED = "Liens vérifiés le 2026-12-04 (accessibles). Vérifier robots.txt et conditions d'utilisation avant d'activer."
DEFAULT_INSTITUTIONS += [
    _i("bceao", "Banque centrale des États de l'Afrique de l'Ouest", "https://www.bceao.int",
       "https://www.bceao.int/fr/content/avis-de-recrutement", "Sénégal", "banque_centrale", notes=_VERIFIED),
    _i("uemoa", "Union économique et monétaire ouest-africaine", "https://www.uemoa.int",
       "https://www.uemoa.int", "Burkina Faso", "organisation_regionale",
       notes="Site injoignable lors de la vérification du 2026-12-04 (délai dépassé) : confirmer l'URL du portail avant d'activer."),
    _i("au", "African Union", "https://au.int", "https://au.int/en/careers", "Éthiopie", "organisation_regionale",
       extra=["jobs.au.int"], notes=_VERIFIED),
    _i("oecd", "OECD", "https://www.oecd.org", "https://careers.smartrecruiters.com/OECD/", "France",
       "organisation_internationale", extra=["careers.smartrecruiters.com/OECD", "search.oecd.org"],
       notes=_VERIFIED + " Offres sur SmartRecruiters (restreint au chemin /OECD)."),
    _i("afd", "Agence française de développement", "https://www.afd.fr", "https://www.afd.fr/fr/le-recrutement-lafd",
       "France", "banque_de_developpement", notes=_VERIFIED),
    _i("ebrd", "European Bank for Reconstruction and Development", "https://www.ebrd.com", "https://jobs.ebrd.com",
       "Royaume-Uni", "banque_de_developpement", notes=_VERIFIED),
    _i("isdb", "Islamic Development Bank", "https://www.isdb.org", "https://careers.isdb.org/", "Arabie saoudite",
       "banque_de_developpement", notes=_VERIFIED),
    _i("afreximbank", "African Export-Import Bank (Afreximbank)", "https://www.afreximbank.com",
       "https://apply.workable.com/afreximbank/", "Égypte", "banque_de_developpement",
       extra=["apply.workable.com/afreximbank"], notes=_VERIFIED + " Site principal renvoie 403 aux robots."),
    _i("boad", "Banque ouest-africaine de développement", "https://www.boad.org", "https://www.boad.org/fr",
       "Togo", "banque_de_developpement",
       notes="Site accessible ; page de recrutement exacte à préciser dans « URL du portail » avant d'activer."),
    _i("un", "United Nations (Careers)", "https://www.un.org", "https://careers.un.org/", "États-Unis",
       "organisation_internationale", notes=_VERIFIED),
    _i("undp", "UNDP", "https://www.undp.org", "https://www.undp.org/careers", "États-Unis", "agence_onu",
       notes="Page carrières renvoie 403 aux robots lors de la vérification ; l'hôte du portail d'offres est à confirmer et à ajouter en domaine supplémentaire."),
    _i("unicef", "UNICEF", "https://www.unicef.org", "https://www.unicef.org/careers/", "États-Unis", "agence_onu",
       notes=_VERIFIED),
    _i("uneca", "UN Economic Commission for Africa", "https://www.uneca.org", "https://www.uneca.org/",
       "Éthiopie", "agence_onu", notes="Site accessible ; page de recrutement exacte à préciser avant d'activer."),
    _i("bis", "Bank for International Settlements", "https://www.bis.org", "https://www.bis.org/about/careers/overview",
       "Suisse", "banque_centrale", notes=_VERIFIED),
    _i("eib", "European Investment Bank", "https://www.eib.org", "https://www.eib.org/en/about/careers/index.htm",
       "Luxembourg", "banque_de_developpement", notes=_VERIFIED),
    _i("ecb", "European Central Bank", "https://www.ecb.europa.eu",
       "https://www.ecb.europa.eu/careers/all-about-careers/html/index.en.html", "Allemagne", "banque_centrale",
       notes=_VERIFIED),
    _i("adb", "Asian Development Bank", "https://www.adb.org", "https://www.adb.org/work-with-us/careers",
       "Philippines", "banque_de_developpement", notes=_VERIFIED),
    _i("epso", "EU Careers (EPSO)", "https://eu-careers.europa.eu", "https://eu-careers.europa.eu/index_en",
       "Belgique", "organisation_regionale", notes=_VERIFIED),
]


def has_dedicated_source(institution_id: str) -> bool:
    return institution_id in SOURCES


def get_source(inst: Institution) -> BaseSource:
    """Connecteur dédié s'il existe, sinon connecteur générique (domaines, portail et catégories de l'institution)."""
    return SOURCES.get(inst.institution_id, BaseSource)(inst)
