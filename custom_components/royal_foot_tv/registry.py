"""Registre central des clubs : une seule identité par club, quelle que soit la source.

Highlightly, footao, football-data.org, openfootball, OpenLigaDB et TheSportsDB écrivent
les noms différemment. Tout rapprochement (identifiant, niveau, stade, logo, chaîne TV)
passe par ce module. Pour ajouter une écriture : la placer après le « | » de sa ligne.
"""
from __future__ import annotations

import re
import unicodedata

# « Nom affiché|autre écriture|… »
_TABLE = """
Saint-Étienne|AS Saint-Etienne|St Etienne|ASSE
Nancy|nancy lorraine|AS Nancy|AS Nancy Lorraine
Reims|stade reims|stade de reims
Montpellier|montpellier hsc
Dunkerque|usl dunkerque
Metz
Red Star|red star 93|Red Star FC|Red Star FC 93
Dijon|dijon fco
Pau|pau fc
Annecy|annecy fc|FC Annecy
Boulogne|us boulogne|boulogne sur mer
Nantes|FC Nantes
Guingamp|en avant guingamp|ea guingamp
Rodez|rodez aveyron
Sochaux|sochaux montbeliard|FC Sochaux-Montbéliard
Laval|stade lavallois|stade lavallois mayenne
Clermont|clermont foot|clermont foot 63
Grenoble|grenoble foot 38|grenoble foot
Amiens|amiens sc
Bastia|sc bastia
Caen|sm caen|stade malherbe caen
Ajaccio
Arsenal
Aston Villa
Bournemouth|afc bournemouth
Brentford
Brighton|brighton hove|brighton hove albion|brighton and hove albion
Burnley
Chelsea
Crystal Palace
Everton
Fulham
Leeds United|leeds
Liverpool
Manchester City|man city
Manchester United|man united|man utd|manchester utd
Newcastle United|newcastle
Nottingham Forest|nottingham
Sunderland
Tottenham|tottenham hotspur|spurs
West Ham|west ham united
Wolverhampton|wolverhampton wanderers|wolves
Ipswich Town|ipswich
Coventry City|coventry
Hull City|hull
FC Barcelone|barcelona|barca
Real Madrid
Atlético Madrid|atletico de madrid|club atletico de madrid|atleti
Athletic Bilbao|athletic club|athletic
Real Sociedad|real sociedad de futbol
Real Betis|real betis balompie|betis
Séville FC|sevilla|sevilla fc
Valence CF|valencia|valencia cf
Villarreal
Gérone|girona|girona fc
Celta Vigo|celta|celta de vigo|rc celta de vigo
Osasuna|ca osasuna
Getafe
Rayo Vallecano|rayo vallecano de madrid
Majorque|mallorca|rcd mallorca
Alavés|deportivo alaves
Espanyol Barcelone|espanyol|rcd espanyol de barcelona|espanyol barcelona
Elche
Levante|levante ud
Real Oviedo|oviedo
Bayern Munich|bayern|bayern munchen|fc bayern munchen
Borussia Dortmund|dortmund|bv borussia 09 dortmund
Bayer Leverkusen|leverkusen|bayer 04 leverkusen
RB Leipzig|leipzig|rasenballsport leipzig
Eintracht Francfort|francfort|eintracht frankfurt|frankfurt
VfB Stuttgart|stuttgart
Borussia Mönchengladbach|m gladbach|monchengladbach
Wolfsburg|vfl wolfsburg|Wolfsbourg
Fribourg|sc freiburg|freiburg
Mayence|mainz|mainz 05|1 fsv mainz 05
Werder Brême|werder bremen|sv werder bremen|bremen
Augsbourg|augsburg|fc augsburg
Hoffenheim|tsg 1899 hoffenheim|tsg hoffenheim
Union Berlin|1 fc union berlin
Cologne|koln|1 fc koln|fc koln
Hambourg|hamburger sv|hamburg|hsv
Heidenheim|1 fc heidenheim 1846
Sankt Pauli|st pauli|fc st pauli 1910
Juventus|juventus turin
Inter Milan|inter|internazionale|fc internazionale milano|inter milano
AC Milan|milan
Naples|napoli|ssc napoli
AS Rome|roma|as roma
Lazio Rome|lazio|ss lazio
Atalanta Bergame|atalanta|atalanta bc
Fiorentina|acf fiorentina
Bologne|bologna|bologna fc 1909
Torino|torino fc
Udinese|udinese calcio
Gênes|genoa|genoa cfc
Côme|como|como 1907
Parme|parma|parma calcio 1913
Cagliari|cagliari calcio
Hellas Vérone|hellas verona|verona
Lecce|us lecce
Sassuolo|us sassuolo calcio
Pise|pisa|ac pisa 1909
Cremonese|us cremonese
Benfica|sl benfica|sport lisboa e benfica
FC Porto|porto
Sporting CP|sporting|sporting clube de portugal|sporting lisbon|sporting lisbonne
Braga|sporting braga|sc braga|sporting clube de braga
Vitória Guimarães|vitoria sc|guimaraes
Famalicão|fc famalicao
Gil Vicente
Moreirense
Rio Ave
Estoril|estoril praia|gd estoril praia
Arouca
Santa Clara|cd santa clara
Casa Pia|casa pia ac
Nacional|cd nacional
Estrela Amadora|estrela da amadora|cf estrela da amadora
Ajax Amsterdam|ajax|afc ajax
PSV Eindhoven|psv
Feyenoord Rotterdam|feyenoord
Celtic Glasgow|celtic
Glasgow Rangers|rangers
Galatasaray|galatasaray sk
Fenerbahçe|fenerbahce sk
Olympiakos|olympiacos|olympiacos piraeus|olympiakos piraeus
Étoile Rouge de Belgrade|red star belgrade|crvena zvezda|fk crvena zvezda
Dinamo Zagreb|gnk dinamo zagreb
FC Copenhague|copenhagen|fc copenhagen|f c kobenhavn
Club Bruges|club brugge|club brugge kv
Anderlecht|rsc anderlecht
La Gantoise|gent|kaa gent|aa gent
Genk|krc genk
Union Saint-Gilloise|union st gilloise|royale union saint gilloise
Standard de Liège|standard liege
Antwerp|royal antwerp
Charleroi|sporting charleroi
Saint-Trond|st truiden|sint truiden|sint truidense
OH Louvain|oud heverlee leuven|oh leuven|leuven
Malines|kv mechelen|mechelen
Malaga
La Corogne|rc deportivo la coruna|deportivo la coruna|deportivo
Santander|real racing club de santander|racing santander|racing de santander
Schalke 04|schalke
Paderborn|sc paderborn 07|sc paderborn
Elversberg|sv 07 elversberg|sv elversberg
Monza|ac monza
Frosinone|frosinone calcio
Venise|venezia|venezia fc
Académico de Viseu|academico viseu
Marítimo|cs maritimo
Alverca|fc alverca
Courtrai|kortrijk|kv kortrijk
AEK Athènes|pae aek|aek|aek athens
Shakhtar Donetsk|shaktar|shakhtar|shaktar donetsk
Slovan Bratislava|sl bratislava|sk slovan bratislava|s bratislava
Bodø/Glimt|fk bodo glimt
Viking|viking fk|viking stavanger
Sabah FK|sabah
LASK|lask linz
Lille|losc|losc lille|lille osc
Lens|rc lens|racing club de lens
Troyes|estac troyes|estac|es troyes ac
Paris Saint-Germain|psg|paris sg|paris psg
Lyon|lyon ol|olympique lyonnais|OL
Marseille|marseille om|olympique de marseille|OM
Slavia Prague|slavia praha
Sparta Prague|sparta praha
RB Salzbourg|rb salzburg|red bull salzburg|salzburg
Viktoria Plzen|plzen
Ferencváros|ferencvarosi tc
Legia Varsovie|legia warszawa|legia warsaw
Rennes|stade rennais|Stade Rennais FC
Brest|stade brestois|stade brestois 29
Monaco|as monaco
Nice|ogc nice
Strasbourg|rc strasbourg alsace|RC Strasbourg|Racing Strasbourg
Angers|angers sco
Auxerre|aj auxerre
Le Havre|le havre ac
Lorient|fc lorient
Le Mans|le mans fc
Paris FC
Toulouse|toulouse fc
Union Cosnoise|UCS Cosne|Cosne|Union Cosnoise Sportive
Anglet Genets|Les Genets d'Anglet|Anglet|Genets Anglet
Bayonne|Aviron Bayonnais
Stade Bordelais
Épinal|SAS Epinal
Concarneau|US Concarneau
TA Rennes|Rennes TA
Versailles|FC Versailles|Versailles 78|FC Versailles 78
Oberlauterbach|US Oberlauterbach|Oberlauterbach Eberbach|US Oberlauterbach-Eberbach
Pontarlier|CA Pontarlier
Les Ulis|CO Les Ulis
St Ouen l'Aumône|Saint-Ouen-l'Aumône|AS Saint-Ouen-l'Aumone
Thaon|ES Thaon|Thaon les Vosges
Quevilly|US Quevilly|Quevilly Rouen|US Quevilly-Rouen Metropole|QRM
La Tamponnaise|Tamponnaise
St-Pryvé St-Hilaire|Saint-Pryvé Saint Hilaire|Saint-Pryve Saint-Hilaire FC|Saint-Pryvé|St Pryve
Orléans|US Orleans|Orleans US 45|US Orléans Loiret
Limonest|FC Limonest|FC Limonest DSD|Limonest Dardilly
Chambly Oise|FC Chambly|FC Chambly Oise|Chambly
Saint Paul En Jarez|FC Saint-Paul-en-Jarez|St Paul en Jarez
Racing Colombes 92|Racing Colombes|Racing Club de France|Racing CF|Racing Club de Paris
Lannion|Lannion FC
Châteaubriant|Voltigeurs de Chateaubriant
Saint-Pierre Milizac|Saint-Pierre de Milizac|Milizac|St Pierre Milizac|La Saint-Pierre de Milizac
Valenciennes|Valenciennes FC
Castanet|US Castanet
Sablé|Sablé FC
Saint-Omer|US Saint-Omer|Pays de Saint-Omer|US Pays de Saint-Omer
Racing Besançon|Besançon
Riviera|Riviera FC
Marseille Endoume|US Marseille Endoume|Endoume|Marseille Endoume Catalans|US Endoume|US Endoume Catalans
Bourg-en-Bresse|Bourg-en-Bresse 01|Bourg Peronnas|Bourg-en-Bresse Peronnas
Fleury 91|FC Fleury 91|Fleury
Bressuire|FC Bressuire
Reipertswiller|US Reipertswiller
Nîmes|Nîmes Olympique
Rouen|FC Rouen|FC Rouen 1899
Cannes|AS Cannes
Hertha|hertha bsc|hertha berlin|hertha bsc berlin
Bielefeld|arminia bielefeld|dsc arminia bielefeld
Bochum|vfl bochum|vfl bochum 1848
Braunschweig|eintracht braunschweig|brunswick
Cottbus|energie cottbus|fc energie cottbus
Darmstadt|darmstadt 98|sv darmstadt 98
Dresde|dynamo dresden|dynamo dresde|sg dynamo dresden|dresden
Fürth|greuther fürth|spvgg greuther fürth
Hanovre|hannover 96|hanovre 96|hannover
Kaiserslautern|1 fc kaiserslautern|fc kaiserslautern
Karlsruhe|karlsruher sc|karlsruher
Kiel|holstein kiel|ksv holstein
Magdebourg|1 fc magdeburg|fc magdeburg|magdeburg
Nuremberg|1 fc nürnberg|fc nürnberg|nürnberg
Osnabrück|vfl osnabrück
"""

# Niveau en Coupe de France (saison 2026-2027)
LEVELS: dict[str, str] = {
    'Auxerre': 'L1',
    'Angers': 'L1',
    'Monaco': 'L1',
    'Troyes': 'L1',
    'Lorient': 'L1',
    'Le Mans': 'L1',
    'Le Havre': 'L1',
    'Lille': 'L1',
    'Nice': 'L1',
    'Lyon': 'L1',
    'Marseille': 'L1',
    'Paris FC': 'L1',
    'Paris Saint-Germain': 'L1',
    'Lens': 'L1',
    'Strasbourg': 'L1',
    'Brest': 'L1',
    'Rennes': 'L1',
    'Toulouse': 'L1',
    'Reims': 'L2',
    'Nancy': 'L2',
    'Red Star': 'L2',
    'Montpellier': 'L2',
    'Clermont': 'L2',
    'Annecy': 'L2',
    'Saint-Étienne': 'L2',
    'Sochaux': 'L2',
    'Nantes': 'L2',
    'Fleury 91': 'L3',
    'Rouen': 'L3',
    'Concarneau': 'L3',
    'Valenciennes': 'L3',
    'Quevilly': 'L3',
    'Orléans': 'L3',
    'Cannes': 'L3',
    'Versailles': 'L3',
    'Bourg-en-Bresse': 'L3',
    'Bayonne': 'N1',
    'Épinal': 'N1',
    'Racing Colombes 92': 'N1',
    'Chambly Oise': 'N1',
    'St-Pryvé St-Hilaire': 'N1',
    'Nîmes': 'N1',
    'Châteaubriant': 'N1',
    'Limonest': 'N1',
    'Pontarlier': 'N2',
    'Saint-Pierre Milizac': 'N2',
    'Lannion': 'N2',
    'Thaon': 'N2',
    "St Ouen l'Aumône": 'N2',
    'Riviera': 'N2',
    'Castanet': 'N2',
    'Sablé': 'N2',
    'Anglet Genets': 'N2',
    'Racing Besançon': 'N2',
    'La Tamponnaise': 'R1',
    'Reipertswiller': 'R1',
    'Saint-Omer': 'R1',
    'Union Cosnoise': 'R1',
    'Bressuire': 'R1',
    'Stade Bordelais': 'R1',
    'Les Ulis': 'R1',
    'Marseille Endoume': 'R1',
    'Oberlauterbach': 'R2',
    'Saint Paul En Jarez': 'R3',
}

# Stade habituel : utilisé seulement si aucune source ne donne le lieu du match
STADIUMS: dict[str, str] = {
    'Auxerre': "Stade de l'Abbé-Deschamps, Auxerre",
    'Angers': 'Stade Raymond-Kopa, Angers',
    'Monaco': 'Stade Louis-II, Monaco',
    'Troyes': "Stade de l'Aube, Troyes",
    'Lorient': 'Stade du Moustoir, Lorient',
    'Le Mans': 'Stade Marie-Marvingt, Le Mans',
    'Le Havre': 'Stade Océane, Le Havre',
    'Lille': "Decathlon Arena - Stade Pierre-Mauroy, Villeneuve-d'Ascq",
    'Nice': 'Allianz Riviera, Nice',
    'Lyon': 'Groupama Stadium, Décines-Charpieu',
    'Marseille': 'Stade Vélodrome, Marseille',
    'Paris FC': 'Stade Jean-Bouin, Paris',
    'Paris Saint-Germain': 'Parc des Princes, Paris',
    'Lens': 'Stade Bollaert-Delelis, Lens',
    'Strasbourg': 'Stade de la Meinau, Strasbourg',
    'Brest': 'Stade Francis-Le Blé, Brest',
    'Rennes': 'Roazhon Park, Rennes',
    'Toulouse': 'Stadium de Toulouse, Toulouse',
    'Reims': 'Stade Auguste-Delaune, Reims',
    'Nancy': 'Stade Marcel-Picot, Tomblaine',
    'Red Star': 'Stade Bauer, Saint-Ouen',
    'Montpellier': 'Stade de la Mosson, Montpellier',
    'Clermont': 'Stade Gabriel-Montpied, Clermont-Ferrand',
    'Annecy': "Parc des Sports d'Annecy, Annecy",
    'Saint-Étienne': 'Stade Geoffroy-Guichard, Saint-Étienne',
    'Sochaux': 'Stade Auguste-Bonal, Montbéliard',
    'Nantes': 'Stade de la Beaujoire, Nantes',
    'Metz': 'Stade Saint-Symphorien, Longeville-lès-Metz',
    'Dijon': 'Stade Gaston-Gérard, Dijon',
    'Dunkerque': 'Stade Marcel-Tribut, Dunkerque',
    'Grenoble': 'Stade des Alpes, Grenoble',
    'Guingamp': 'Stade de Roudourou, Guingamp',
    'Laval': 'Stade Francis-Le Basser, Laval',
    'Rodez': 'Stade Paul-Lignon, Rodez',
    'Pau': 'Nouste Camp, Pau',
    'Amiens': 'Stade de la Licorne, Amiens',
    'Bastia': 'Stade Armand-Cesari, Furiani',
    'Boulogne': 'Stade de la Libération, Boulogne-sur-Mer',
    'Rouen': 'Stade Robert-Diochon, Le Petit-Quevilly',
    'Valenciennes': 'Stade du Hainaut, Valenciennes',
    'Nîmes': 'Stade des Antonins, Nîmes',
    'Cannes': 'Stade Pierre-de-Coubertin, Cannes',
}

_GENERIC = {"fc", "afc", "cf", "sc"}
_AMBIGUOUS = {"paris", "racing"}  # trop vagues pour désigner un seul club


def plain(text: str) -> str:
    """Minuscules, sans accents ni ponctuation."""
    text = (text or "").translate(str.maketrans("øØłŁđĐ", "oOlLdD"))
    text = unicodedata.normalize("NFD", text.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _core(key: str) -> str:
    """Sans « FC », « SC »… ni année ou numéro de fin (« Brest 29 », « Fleury 91 »)."""
    words = [w for w in key.split() if w not in _GENERIC]
    if len(words) > 1 and words[-1].isdigit():
        words.pop()
    return " ".join(words) or key


_ALIASES: dict[str, str] = {}
_ROWS = [line.split("|") for line in _TABLE.strip().splitlines()]
for _names in _ROWS:
    for _alias in _names:
        _ALIASES[plain(_alias)] = _names[0]
for _names in _ROWS:
    for _alias in _names:
        _key = _core(plain(_alias))
        if _key not in _AMBIGUOUS:
            _ALIASES.setdefault(_key, _names[0])


def canonical(raw: str) -> str | None:
    """Nom officiel du registre, ou None si le club est inconnu."""
    key = plain(raw)
    found = _ALIASES.get(key)
    if found:
        return found
    short = _core(key)
    return None if short in _AMBIGUOUS else _ALIASES.get(short)


def aliases(raw: str) -> list[str]:
    """Toutes les écritures connues d'un club."""
    name = canonical(raw)
    return next((row for row in _ROWS if row[0] == name), []) if name else []


def level(raw: str) -> str | None:
    return LEVELS.get(canonical(raw) or "")


def stadium(raw: str) -> str | None:
    return STADIUMS.get(canonical(raw) or "")


def with_city(venue: str, home: str) -> str:
    """Complète avec la ville un nom qui est celui du stade habituel du club."""
    full = stadium(home)
    if full and plain(full.rsplit(",", 1)[0]) == plain(venue):
        return full
    return venue
