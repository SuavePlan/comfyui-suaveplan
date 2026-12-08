# 193 UN members plus Vatican City, Palestine, Taiwan and Kosovo. {continent: {country: nationality}}
CONTINENTS = {
    "Africa": {
        "Algeria": "Algerian", "Angola": "Angolan", "Benin": "Beninese", "Botswana": "Botswanan",
        "Burkina Faso": "Burkinabe", "Burundi": "Burundian", "Cabo Verde": "Cabo Verdean", "Cameroon": "Cameroonian",
        "Central African Republic": "Central African", "Chad": "Chadian", "Comoros": "Comorian",
        "Democratic Republic of the Congo": "Congolese", "Djibouti": "Djiboutian", "Egypt": "Egyptian",
        "Equatorial Guinea": "Equatorial Guinean", "Eritrea": "Eritrean", "Eswatini": "Swazi", "Ethiopia": "Ethiopian",
        "Gabon": "Gabonese", "Gambia": "Gambian", "Ghana": "Ghanaian", "Guinea": "Guinean",
        "Guinea-Bissau": "Bissau-Guinean", "Ivory Coast": "Ivorian", "Kenya": "Kenyan", "Lesotho": "Basotho",
        "Liberia": "Liberian", "Libya": "Libyan", "Madagascar": "Malagasy", "Malawi": "Malawian", "Mali": "Malian",
        "Mauritania": "Mauritanian", "Mauritius": "Mauritian", "Morocco": "Moroccan", "Mozambique": "Mozambican",
        "Namibia": "Namibian", "Niger": "Nigerien", "Nigeria": "Nigerian", "Republic of the Congo": "Congolese",
        "Rwanda": "Rwandan", "Sao Tome and Principe": "Sao Tomean", "Senegal": "Senegalese",
        "Seychelles": "Seychellois", "Sierra Leone": "Sierra Leonean", "Somalia": "Somali",
        "South Africa": "South African", "South Sudan": "South Sudanese", "Sudan": "Sudanese", "Tanzania": "Tanzanian",
        "Togo": "Togolese", "Tunisia": "Tunisian", "Uganda": "Ugandan", "Zambia": "Zambian", "Zimbabwe": "Zimbabwean",
    },
    "Asia": {
        "Afghanistan": "Afghan", "Armenia": "Armenian", "Azerbaijan": "Azerbaijani", "Bahrain": "Bahraini",
        "Bangladesh": "Bangladeshi", "Bhutan": "Bhutanese", "Brunei": "Bruneian", "Cambodia": "Cambodian",
        "China": "Chinese", "Cyprus": "Cypriot", "Georgia": "Georgian", "India": "Indian", "Indonesia": "Indonesian",
        "Iran": "Iranian", "Iraq": "Iraqi", "Israel": "Israeli", "Japan": "Japanese", "Jordan": "Jordanian",
        "Kazakhstan": "Kazakh", "Kuwait": "Kuwaiti", "Kyrgyzstan": "Kyrgyz", "Laos": "Lao", "Lebanon": "Lebanese",
        "Malaysia": "Malaysian", "Maldives": "Maldivian", "Mongolia": "Mongolian", "Myanmar": "Burmese",
        "Nepal": "Nepali", "North Korea": "North Korean", "Oman": "Omani", "Pakistan": "Pakistani",
        "Palestine": "Palestinian", "Philippines": "Filipino", "Qatar": "Qatari", "Saudi Arabia": "Saudi",
        "Singapore": "Singaporean", "South Korea": "South Korean", "Sri Lanka": "Sri Lankan", "Syria": "Syrian",
        "Taiwan": "Taiwanese", "Tajikistan": "Tajik", "Thailand": "Thai", "Timor-Leste": "Timorese",
        "Turkey": "Turkish", "Turkmenistan": "Turkmen", "United Arab Emirates": "Emirati", "Uzbekistan": "Uzbek",
        "Vietnam": "Vietnamese", "Yemen": "Yemeni",
    },
    "Europe": {
        "Albania": "Albanian", "Andorra": "Andorran", "Austria": "Austrian", "Belarus": "Belarusian",
        "Belgium": "Belgian", "Bosnia and Herzegovina": "Bosnian", "Bulgaria": "Bulgarian", "Croatia": "Croatian",
        "Czechia": "Czech", "Denmark": "Danish", "Estonia": "Estonian", "Finland": "Finnish", "France": "French",
        "Germany": "German", "Greece": "Greek", "Hungary": "Hungarian", "Iceland": "Icelandic", "Ireland": "Irish",
        "Italy": "Italian", "Kosovo": "Kosovar", "Latvia": "Latvian", "Liechtenstein": "Liechtensteiner",
        "Lithuania": "Lithuanian", "Luxembourg": "Luxembourgish", "Malta": "Maltese", "Moldova": "Moldovan",
        "Monaco": "Monegasque", "Montenegro": "Montenegrin", "Netherlands": "Dutch", "North Macedonia": "Macedonian",
        "Norway": "Norwegian", "Poland": "Polish", "Portugal": "Portuguese", "Romania": "Romanian",
        "Russia": "Russian", "San Marino": "Sammarinese", "Serbia": "Serbian", "Slovakia": "Slovak",
        "Slovenia": "Slovenian", "Spain": "Spanish", "Sweden": "Swedish", "Switzerland": "Swiss",
        "Ukraine": "Ukrainian", "United Kingdom": "British", "Vatican City": "Vatican",
    },
    "North America": {
        "Antigua and Barbuda": "Antiguan", "Bahamas": "Bahamian", "Barbados": "Barbadian", "Belize": "Belizean",
        "Canada": "Canadian", "Costa Rica": "Costa Rican", "Cuba": "Cuban", "Dominica": "Dominican",
        "Dominican Republic": "Dominican", "El Salvador": "Salvadoran", "Grenada": "Grenadian",
        "Guatemala": "Guatemalan", "Haiti": "Haitian", "Honduras": "Honduran", "Jamaica": "Jamaican",
        "Mexico": "Mexican", "Nicaragua": "Nicaraguan", "Panama": "Panamanian", "Saint Kitts and Nevis": "Kittitian",
        "Saint Lucia": "Saint Lucian", "Saint Vincent and the Grenadines": "Vincentian",
        "Trinidad and Tobago": "Trinidadian", "United States": "American",
    },
    "Oceania": {
        "Australia": "Australian", "Fiji": "Fijian", "Kiribati": "I-Kiribati", "Marshall Islands": "Marshallese",
        "Micronesia": "Micronesian", "Nauru": "Nauruan", "New Zealand": "New Zealander", "Palau": "Palauan",
        "Papua New Guinea": "Papua New Guinean", "Samoa": "Samoan", "Solomon Islands": "Solomon Islander",
        "Tonga": "Tongan", "Tuvalu": "Tuvaluan", "Vanuatu": "Ni-Vanuatu",
    },
    "South America": {
        "Argentina": "Argentine", "Bolivia": "Bolivian", "Brazil": "Brazilian", "Chile": "Chilean",
        "Colombia": "Colombian", "Ecuador": "Ecuadorian", "Guyana": "Guyanese", "Paraguay": "Paraguayan",
        "Peru": "Peruvian", "Suriname": "Surinamese", "Uruguay": "Uruguayan", "Venezuela": "Venezuelan",
    },
}


def pick_country(continent: str, country: str, seed: int) -> tuple[str, str, str]:
    """Return (continent, country, nationality). Country "all" counts through the continent's countries by the seed."""
    candidates = {name: (group, nationality)
                  for group, countries in CONTINENTS.items() if continent in ("all", group)
                  for name, nationality in countries.items()}
    if country == "all":
        country = sorted(candidates)[seed % len(candidates)]
    group, nationality = candidates[country]
    return group, country, nationality
