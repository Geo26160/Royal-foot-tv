"""Stades des clubs étrangers, intégrés : disponibles sans réseau, sans clé ni quota.

Ligne « Club|Stade, Ville ». Les autres écritures d'un club sont résolues par registry.py.
Un club absent est cherché sur Wikidata.
"""
from __future__ import annotations

from . import registry

# Angleterre, Espagne, Allemagne, Italie, Portugal, Belgique, autres clubs européens
_TABLE = """
Arsenal|Emirates Stadium, Londres
Aston Villa|Villa Park, Birmingham
Bournemouth|Vitality Stadium, Bournemouth
Brentford|Gtech Community Stadium, Londres
Brighton|American Express Stadium, Brighton
Brighton Hove|American Express Stadium, Brighton
Burnley|Turf Moor, Burnley
Chelsea|Stamford Bridge, Londres
Coventry City|Coventry Building Society Arena, Coventry
Crystal Palace|Selhurst Park, Londres
Everton|Hill Dickinson Stadium, Liverpool
Fulham|Craven Cottage, Londres
Hull City|MKM Stadium, Hull
Ipswich Town|Portman Road, Ipswich
Leeds United|Elland Road, Leeds
Liverpool|Anfield, Liverpool
Manchester City|Etihad Stadium, Manchester
Manchester United|Old Trafford, Manchester
Newcastle United|St James' Park, Newcastle
Nottingham Forest|City Ground, Nottingham
Sunderland|Stadium of Light, Sunderland
Tottenham Hotspur|Tottenham Hotspur Stadium, Londres
West Ham United|London Stadium, Londres
Wolverhampton|Molineux Stadium, Wolverhampton
Deportivo Alavés|Estadio de Mendizorroza, Vitoria-Gasteiz
Athletic Bilbao|San Mamés, Bilbao
Atlético Madrid|Metropolitano, Madrid
FC Barcelone|Spotify Camp Nou, Barcelone
Real Betis|Estadio de La Cartuja, Séville
Celta Vigo|Balaídos, Vigo
Deportivo La Corogne|Riazor, La Corogne
Elche|Estadio Martínez Valero, Elche
Espanyol Barcelone|RCDE Stadium, Cornellà de Llobregat
Getafe|Coliseum, Getafe
Girona|Estadi Montilivi, Gérone
Levante|Ciutat de València, Valence
Málaga|La Rosaleda, Malaga
Mallorca|Son Moix, Palma
Osasuna|El Sadar, Pampelune
Real Oviedo|Carlos Tartiere, Oviedo
Racing Santander|El Sardinero, Santander
Rayo Vallecano|Estadio de Vallecas, Madrid
Real Madrid|Santiago Bernabéu, Madrid
Real Sociedad|Anoeta, Saint-Sébastien
Séville FC|Ramón Sánchez-Pizjuán, Séville
Valence CF|Mestalla, Valence
Villarreal|Estadio de la Cerámica, Villarreal
Bayern Munich|Allianz Arena, Munich
Borussia Dortmund|Signal Iduna Park, Dortmund
RB Leipzig|Red Bull Arena, Leipzig
Bayer Leverkusen|BayArena, Leverkusen
VfB Stuttgart|MHPArena, Stuttgart
Eintracht Francfort|Deutsche Bank Park, Francfort
Fribourg|Europa-Park Stadion, Fribourg-en-Brisgau
1899 Hoffenheim|PreZero Arena, Sinsheim
Mayence|Mewa Arena, Mayence
Augsbourg|WWK Arena, Augsbourg
Werder Brême|Weserstadion, Brême
Borussia Mönchengladbach|Borussia-Park, Mönchengladbach
Union Berlin|An der Alten Försterei, Berlin
Hambourg SV|Volksparkstadion, Hambourg
FC Cologne|RheinEnergieStadion, Cologne
Schalke 04|Veltins-Arena, Gelsenkirchen
SV Elversberg|Ursapharm-Arena, Spiesen-Elversberg
SC Paderborn|Home Deluxe Arena, Paderborn
Wolfsburg|Volkswagen Arena, Wolfsburg
Atalanta|New Balance Arena, Bergame
Bologne|Stadio Renato Dall'Ara, Bologne
Cagliari|Unipol Domus, Cagliari
Côme|Stadio Giuseppe Sinigaglia, Côme
Fiorentina|Stadio Artemio Franchi, Florence
Genoa|Stadio Luigi Ferraris, Gênes
Inter Milan|Giuseppe Meazza (San Siro), Milan
AC Milan|Giuseppe Meazza (San Siro), Milan
Juventus|Allianz Stadium, Turin
Lazio Rome|Stadio Olimpico, Rome
AS Rome|Stadio Olimpico, Rome
Lecce|Stadio Via del Mare, Lecce
Naples|Stadio Diego Armando Maradona, Naples
Parme|Stadio Ennio Tardini, Parme
Sassuolo|Mapei Stadium, Reggio d'Émilie
Torino|Stadio Olimpico Grande Torino, Turin
Udinese|Bluenergy Stadium, Udine
Venise|Stadio Pier Luigi Penzo, Venise
Monza|U-Power Stadium, Monza
Frosinone|Stadio Benito Stirpe, Frosinone
FC Porto|Estádio do Dragão, Porto
Benfica|Estádio da Luz, Lisbonne
Sporting CP|Estádio José Alvalade, Lisbonne
Sporting Braga|Estádio Municipal de Braga, Braga
Vitória Guimarães|Estádio D. Afonso Henriques, Guimarães
Famalicão|Estádio Municipal de Famalicão, Famalicão
Gil Vicente|Estádio Cidade de Barcelos, Barcelos
Arouca|Estádio Municipal de Arouca, Arouca
Estoril|Estádio António Coimbra da Mota, Estoril
Rio Ave|Estádio dos Arcos, Vila do Conde
Santa Clara|Estádio de São Miguel, Ponta Delgada
Nacional|Estádio da Madeira, Funchal
Marítimo|Estádio do Marítimo, Funchal
Estrela Amadora|Estádio José Gomes, Amadora
Moreirense|Parque Joaquim de Almeida Freitas, Moreira de Cónegos
Anderlecht|Lotto Park, Anderlecht
Club Bruges|Stade Jan-Breydel, Bruges
Cercle Bruges|Stade Jan-Breydel, Bruges
Union Saint-Gilloise|Stade Joseph-Marien, Forest
Genk|Cegeka Arena, Genk
La Gantoise|Planet Group Arena, Gand
Royal Antwerp|Bosuilstadion, Anvers
Standard Liège|Stade de Sclessin, Liège
Charleroi|Stade du Pays de Charleroi, Charleroi
KV Mechelen|Stade Achter de Kazerne, Malines
Westerlo|Het Kuipje, Westerlo
Saint-Trond|Stayen, Saint-Trond
OH Louvain|Den Dreef, Louvain
Galatasaray|RAMS Park, Istanbul
Fenerbahçe|Stade Şükrü-Saracoğlu, Istanbul
Besiktas|Tüpraş Stadyumu, Istanbul
Feyenoord Rotterdam|De Kuip, Rotterdam
PSV Eindhoven|Philips Stadion, Eindhoven
AZ Alkmaar|AFAS Stadion, Alkmaar
NEC Nijmegen|Goffertstadion, Nimègue
Celtic Glasgow|Celtic Park, Glasgow
RB Salzbourg|Red Bull Arena, Salzbourg
LASK|Raiffeisen Arena, Linz
Sturm Graz|Merkur Arena, Graz
Slavia Prague|Fortuna Arena, Prague
Sparta Prague|epet ARENA, Prague
Viktoria Plzen|Doosan Arena, Plzeň
Dinamo Zagreb|Stade Maksimir, Zagreb
Olympiakos|Stade Georgios-Karaïskaki, Le Pirée
AEK Athènes|OPAP Arena, Athènes
OFI Crete|Stade Theodoros-Vardinogiannis, Héraklion
Ferencváros|Groupama Aréna, Budapest
Jagiellonia|Stade municipal de Białystok, Białystok
Lech Poznan|Stade municipal de Poznań, Poznań
Levski Sofia|Stade Georgi-Asparouhov, Sofia
Lillestrøm|Åråsen Stadion, Lillestrøm
Bodø/Glimt|Aspmyra Stadion, Bodø
Viking|SR-Bank Arena, Stavanger
Slovan Bratislava|Tehelné pole, Bratislava
Omonia Nicosia|Stade GSP, Nicosie
Celje|Stade Z'dežele, Celje
"""

# Clubs qui reçoivent hors de chez eux : un « stade habituel » serait faux
RELOCATED = ("shakhtar", "dynamo k", "dinamo k", "hapoel", "maccabi", "beitar")

_VENUES = {registry.plain(club): venue for club, venue in
           (line.split("|") for line in _TABLE.strip().splitlines())}


# Stade non homologué par l'UEFA cette saison : jamais de « stade habituel » en Europe
ELSEWHERE = ("levski", "torreense", "ararat", "union saint gilloise", "union sg")


def elsewhere_in_europe(name: str) -> bool:
    return any(x in registry.plain(name) for x in ELSEWHERE)


def relocated(name: str) -> bool:
    return any(x in registry.plain(name) for x in RELOCATED)


def venue(name: str) -> str | None:
    """Stade d'un club (français : registre ; étranger : table ci-dessus)."""
    for alias in (name, *registry.aliases(name)):
        found = _VENUES.get(registry.plain(alias))
        if found:
            return found
    return registry.stadium(name)
