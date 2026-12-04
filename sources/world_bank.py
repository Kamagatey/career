from sources.base_source import BaseSource


class WorldBankSource(BaseSource):
    source_id = "wb"
    # Portail officiel (Cornerstone) : pages souvent rendues en JavaScript -> Playwright probablement requis.
    base_domains = ["worldbankgroup.csod.com", "worldbank.org"]
