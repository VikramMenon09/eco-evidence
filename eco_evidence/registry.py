"""Curated units with the WDI metadata review date for each series.

The API's unit field is blank for these indicators. Units below are derived from
the official indicator name/definition, not invented from data magnitudes.
"""

from dataclasses import dataclass

API_BASE = "https://api.worldbank.org/v2"
CATALOG_URL = "https://datacatalog.worldbank.org/search/dataset/0037712/world-development-indicators"
TERMS_URL = "https://www.worldbank.org/ext/en/legal/terms-conditions/datasets"


@dataclass(frozen=True)
class Indicator:
    alias: str
    code: str
    name: str
    unit: str
    checked_on: str
    percentage_share: bool = False

    @property
    def metadata_url(self):
        return f"{API_BASE}/indicator/{self.code}?format=json"


INDICATORS = (
    Indicator("gdp", "NY.GDP.MKTP.KD", "GDP (constant 2015 US$)", "constant 2015 US$", "2026-11-22"),
    Indicator("population", "SP.POP.TOTL", "Population, total", "people", "2026-11-22"),
    Indicator("renewables", "EG.FEC.RNEW.ZS",
              "Renewable energy consumption (% of total final energy consumption)",
              "% of total final energy consumption", "2026-11-22", percentage_share=True),
    Indicator("manufacturing", "NV.IND.MANF.ZS", "Manufacturing, value added (% of GDP)",
              "% of GDP", "2027-01-01", percentage_share=True),
)


def get_indicator(value):
    for indicator in INDICATORS:
        if value in (indicator.alias, indicator.code):
            return indicator
    raise ValueError("Unknown indicator. Run 'python -m eco_evidence indicators' for supported codes.")
