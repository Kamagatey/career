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
                official_website="https://www.imf.org", career_url="https://www.imf.org/en/about/recruitment/apply-now",
                institution_type="organisation_financiere", notes="Offres sur Workday : hôte exact à ajouter dans extra_domains"),
]


def get_source(inst: Institution) -> BaseSource:
    if inst.institution_id not in SOURCES:
        raise KeyError(f"Aucun connecteur pour {inst.institution_id}")
    return SOURCES[inst.institution_id](inst)
