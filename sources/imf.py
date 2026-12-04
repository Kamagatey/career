from sources.base_source import BaseSource


class IMFSource(BaseSource):
    source_id = "imf"
    # Les offres du FMI sont publiées sur Workday ; l'hôte Workday exact n'est PAS vérifié ici.
    # Après vérification, l'ajouter dans la colonne extra_domains de l'onglet INSTITUTIONS (jamais un domaine générique).
    base_domains = ["imf.org"]
