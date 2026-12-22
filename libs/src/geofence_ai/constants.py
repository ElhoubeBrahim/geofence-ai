EU_COUNTRIES = tuple(
    "AT BE BG HR CY CZ DE DK EE ES FI FR GR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split()
)
EEA_COUNTRIES = (*EU_COUNTRIES, "IS", "LI", "NO")
# Asia Pacific countries where Azure, AWS or Google Cloud run a public region.
APAC_COUNTRIES = tuple("AU HK ID IN JP KR MY NZ SG TH TW".split())
