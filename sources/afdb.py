from sources.base_source import BaseSource


class AfDBSource(BaseSource):
    source_id = "afdb"
    # Portail de recrutement exact de la BAD NON vérifié : confirmer l'URL et ses conditions d'utilisation avant la 1re collecte.
    base_domains = ["afdb.org"]
