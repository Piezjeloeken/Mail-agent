"""Regels voor de schoolagenda. Pas hier lijsten aan om de agenda-agent bij te sturen.

Alles is hoofdletter-ongevoelig.
"""

# Domeinen van je school (het deel na de @ in de mailadressen van school), bv. "mijnschool.be".
# Mails waarin een van deze domeinen voorkomt, worden als schoolmail behandeld.
# Je kan dit ook instellen met de GitHub-variabele SCHOOL_DOMEIN (meerdere: met komma's).
SCHOOL_DOMEINEN = [
    "hogent.be",
]

# Naam van de iCloud-agenda waarin alles komt. Bestaat ze nog niet, dan wordt ze aangemaakt.
AGENDA_NAAM = "School"

# Woorden die wijzen op iets dat in je agenda hoort. Een datum telt alleen mee
# als een van deze woorden in dezelfde zin of in het onderwerp staat.
AGENDA_WOORDEN = [
    "toets", "toetsen", "test", "overhoring", "examen", "examens", "herexamen", "examenrooster",
    "deadline", "indienen", "inleveren", "afgeven", "uiterlijk", "ten laatste",
    "opdracht", "taak", "paper", "verslag", "presentatie", "spreekbeurt", "project",
    "les", "lessen", "lesmoment", "inhaalles", "lesrooster", "stage", "practicum", "labo",
    "uitstap", "excursie", "studiereis", "sportdag", "schoolreis",
    "oudercontact", "rapport", "infoavond", "infomoment", "vergadering", "afspraak",
    "meeting", "gesprek", "evaluatie", "proclamatie", "verdediging", "inschrijven", "inschrijving",
]

# Woorden die betekenen dat een datum een einddatum is (dan wordt het een "Deadline").
DEADLINE_WOORDEN = [
    "deadline", "indienen", "inleveren", "afgeven", "uiterlijk", "ten laatste", "tegen",
]
