# Manufacturing value added as a share of GDP

**The World Bank: World Development Indicators: National statistical
offices, central banks and World Bank staff estimates.** This acknowledgement
also applies when sharing or providing access to these data.

The [series page](https://data.worldbank.org/indicator/NV.IND.MANF.ZS)
and [metadata glossary](https://databank.worldbank.org/metadataglossary/world-development-indicators/series/NV.IND.MANF.ZS)
identify **Manufacturing, value added (% of GDP)**, code `NV.IND.MANF.ZS`,
as [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Checked
1 January 2027. Retain the credit, links and a description of changes.
Review the [World Bank dataset terms](https://www.worldbank.org/ext/en/legal/terms-conditions/datasets)
including any third-party conditions. The software license covers code
separately. The World Bank and its providers do not endorse EcoEvidence.

The archive records Brazil, Canada, Germany, India, South Africa and the
United States for 2019–2023. EcoEvidence retrieved the [country metadata](https://api.worldbank.org/v2/country/BRA;CAN;DEU;IND;USA;ZAF?format=json&per_page=1000&page=1),
[series metadata](https://api.worldbank.org/v2/indicator/NV.IND.MANF.ZS?source=2&format=json&per_page=1000&page=1)
and [observations](https://api.worldbank.org/v2/country/BRA;CAN;DEU;IND;USA;ZAF/indicator/NV.IND.MANF.ZS?source=2&date=2019%3A2023&format=json&per_page=1000&page=1)
on 1 January 2027 UTC. The observations carry a database update label of
16 December 2026. See `provenance.json` for each request, retrieval time,
file hash, the original definition and provider credits.

EcoEvidence retained the three original responses in `raw/`, ordered the
records by country code and year, recorded the unit from the indicator
definition and kept Canada's explicit 2023 null as `missing`. The CSV
contains the reported shares without rounding. Differences in percentage
points and relative percent changes are EcoEvidence calculations. A change
in GDP share alone cannot establish a change in physical output, energy
use, emissions or business performance.
