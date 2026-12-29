"""One table of words for every language: what a product is, and what sets it
apart from others of its kind (#317).

Every shop names the same thing in its own words. A black ball lock disconnect
is "naražeč Ball Lock 7/16 nápojový" in one, "ball-lock italoldali csatlakozó"
in a second and "ball-lock disconnect beer" in a third. ``read_product`` reads
a listing's name into a :class:`Reading`, ``read_query`` reads what the brewer
typed with the same table, so both speak of the same thing.

* **Kind** (``KINDS``): what it is. Finer than our category tree, which puts
  hydrometers and refractometers in one place; a product whose name says
  nothing keeps its place in the tree.
* **Properties** (``PROPERTIES``): the side, thread, hose, material, hop
  variety, yeast strain... What a shop does not state is not there: it is
  never guessed.
* **Codes**: the maker's product code and the barcode, which make two
  listings the same product.

A stem is written without accents and matches at the start of a word; ``$``
ends the word. A kind's stems are in two lists, because languages put the
thing in different places. Slovak, Czech and Polish name it first ("hadica pre
kegy"), English, German, Dutch and Hungarian last ("keg hose").

Pure functions; no database. ``product_taxonomy.CLASSIFIER_VERSION`` goes up
when the table changes: the reading is stored with the category.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Pattern, Tuple

from modules.product_taxonomy import strip_accents

# ----------------------------------------------------------------------
# What it is: key -> (label, stems of languages that name the thing first,
# stems of languages that name it last)
# ----------------------------------------------------------------------

KINDS: Dict[str, Tuple[str, str, str]] = {
    # Kegging
    "disconnect": (
        "Keg disconnect",
        "ball lock narazac|ball lock narazec|narazac|narazec|jolly narazac|ball lock jolly",
        "disconnect|csatlakozo cornelius|ball lock italoldali csatlakoz|ball lock gazoldali csatlakoz"
        "|ball lock gazcsatlakoz|connector liquid|connector gas|quick disconnect|steckkuppl",
    ),
    "coupler": ("Keg coupler (A, S, M, D)", "narazaci hlav|narazeci hlav",
                "keg fej|csapolofej|keg coupler|zapfkopf|sankey coupler|keykeg coupler"),
    "keg": ("Keg", "kyvet|kyveta|sud$|sudok$|sudy$", "keg$|kegs$|hordo|kegek|soda keg|corny|cornelius keg|fass$"),
    "minikeg": ("Mini keg", "minisud", "minikeg|mini keg|growler"),
    "tap": ("Beer tap", "vycapny kohut|vycepni kohout|vycapna sada|vycepni sada|kohut|kohout",
            "pipa$|pipy$|sorcsap|csap$|csapok$|tap$|taps$|faucet|zapfhahn|biertap"),
    "tower": (
        "Tap tower",
        "vycapny stojan|vycepni stojan|stojan corba|telo vycapn",
        "csaptorony|sorcsaptorony|tower$|dispensing column|zapfsaule",
    ),
    "cooler": (
        "Beer cooler / kegerator",
        "chladic piv|chladic vyceni|kontakt$|chlazeni na piv|chladenie na piv|chladiace zariaden",
        "kegerator|sorhuto|beer cooler|pygmy|keezer",
    ),
    "driptray": ("Drip tray", "odkvapk|odkapni|odkvapova", "csepptalca|csepegteto|drip tray|abtropf"),
    "handle": ("Tap handle", "madlo|rukovat", "csapkar|handle|zapfgriff"),
    "regulator": (
        "CO2 regulator", "regulator tlak|redukcny ventil|redukcni ventil|reduktor|regulator co2",
        "nyomascsokkent|co2 regulator|regulator|druckminderer|reduceerventiel|mini regulator",
    ),
    "gas": ("Gas bottle / cartridge",
            "bombick|bombicka|tlakova flasa|tlakova lahev|co2 flasa|co2 lahev|palack co2|kapsul",
            "patron|patronok|co2 palack|cartridge|co2 cylinder"),
    "carbstone": ("Carbonation stone", "difuzny kamen|difuzni kamen|difuzer|karbonizacny kamen|karbonizacni kamen",
                  "karbonatorko|carbonation stone|diffusion stone|carb stone|air stone"),
    "prv": ("Pressure relief valve", "poistny ventil|pojistny ventil",
            "biztonsagi szelep|biztonsagi nyomasszelep|relief valve|prv$|safety valve"),
    "spunding": ("Spunding valve", "hradiaci ventil|hradici ventil|hradiaci", "spunding|blowtie|spundapparat"),
    # Fittings
    "hose": ("Hose", "hadic|hadick", "tomlo$|sortomlo|gaztomlo|hose$|hoses$|tubing|schlauch|slang$|tube$"),
    "pushfit": (
        "Push-in fitting",
        "rychlospojk|spojka duotight|duotight spojk|spojka priama|spojka t$|spojka y$|spojka",
        "duotight|gyorscsatlakoz|push fit|push in|john guest",
    ),
    "threaded": (
        "Threaded fitting",
        "prechodk|prechod$|vsuvk|redukcia|redukce|koleno|matica|matice|sroubeni|srobeni|trn$|nipel"
        "|vyvodk|spojovaci matic",
        "nipple|adapter|adaptor|csatlakozo|konyok|reducer|elbow|connector|fitting|kozgyuru|szukito"
        "|nippel|kozcsavar|reduction|nut$|menetes veg|hegesztheto|coupler din",
    ),
    "triclamp": ("Tri-clamp part", "", "tri clamp|triclamp|tri clover|clamp$|ferrule"),
    "camlock": ("Camlock", "", "camlock|cam lock"),
    "insulation": (
        "Insulation",
        "izolacny plast|izolacni plast|izolacia|izolace|izolacna pask|izolacni pask|plast pre"
        "|plast pro",
        "hoszigetel|szigetel|insulation|jacket|k flex",
    ),
    "clip": ("Hose clip", "prichytk|hadicova spona|spona|spony|svorka|stahovac",
             "bilincs|hose clamp|clamp stainless|oetiker|schlauchschelle|klem$"),
    "seal": ("Seal / gasket", "tesneni|tesnenie|o kruzok|o krouzek|kruzok|krouzek|krouzk|podlozka",
             "tomites|tomito|o gyuru|gasket|seal$|seals$|o ring|dichtung|rubber ring|dichting"),
    "splitter": ("Gas splitter", "rozdelovac tlak|rozdvojka|rozdelovac plyn", "manifold|gas splitter|eloszto"),
    "checkvalve": ("Check valve", "spatny ventil|spatna klapka|zpetny ventil|zpetna klapka",
                   "visszacsapo|check valve|non return"),
    "ballvalve": ("Ball valve", "gulovy kohut|gulovy ventil|kulovy kohout|kulovy ventil|motylov",
                  "golyoscsap|golyos csap|ball valve|kugelhahn|butterfly valve|pillangoszelep"),
    # Fermenting
    "fermenter": (
        "Fermenter",
        "kvasna nadob|kvasne nadob|kvasny tank|kvasna nadoba|demizon|cylindrokon",
        "fermentor|fermenter|erjeszto tartaly|erjesztoedeny|erjesztotartaly|erjeszto vodor|unitank|garbehalter"
        "|garbottich|garfass|gistvat|demijohn|carboy|tank$",
    ),
    "airlock": ("Airlock", "kvasna zatk|kvasne zatk|kvasnej zatk|kvasna trubic|kvasny uzaver",
                "kotyogo|airlock|air lock|fermentation lock|garrohrchen|waterslot"),
    "bung": ("Stopper / bung", "gumova zatka|gumova zatk|silikonova zatka|zatka",
             "gumidugo|szilikondugo|bung$|bungs$|stopper|gummistopfen"),
    "controller": (
        "Temperature controller",
        "termostat|regulator teplot",
        "thermostat|temperature controller|temp controller|inkbird|homersekletszabaly|hofokszabaly",
    ),
    "glycol": (
        "Glycol chiller",
        "glykolov chladic|glykolovy chladic",
        "glycol chiller|glikol huto|glikolos huto",
    ),
    "aeration": (
        "Aeration stone",
        "prevzdusnovaci kamen|provzdusnovaci kamen|prevzdusnov|provzdusnov",
        "aeration|levegozteto ko|oxygenation",
    ),
    "heatbelt": ("Heating belt / pad", "vyhrevny pas|topny pas|ohrevny pas|vyhrevna|topna",
                 "futoszal|melegito ov|heat belt|heating belt|heat pad|heizgurtel"),
    # Measuring
    "hydrometer": (
        "Hydrometer", "hustomer|sacharomer|cukromer|liehomer|lihomer",
        "hydrometer|sorfokolo|sorfok|fokolo|densimeter|areometer|cukorfokolo|bierspindel|saccharometer"
        "|alcoholmeter|szeszfokolo|rapt pill|ispindel|tilt$",
    ),
    "refractometer": ("Refractometer", "refraktomet", "refractomet"),
    "thermometer": ("Thermometer", "teplomer", "homero|thermomet|homerseklet mer"),
    "gauge": ("Pressure gauge", "manomet", "nyomasmero|pressure gauge|gauge$"),
    "ph": ("pH meter / strips", "ph papier|ph papir|ph prouzk|ph pruzk|indikator ph|pufrovac|kalibracny roztok",
           "ph meter|ph metr|phmeter|ph mero|ph strips|ph indicator|pufferlosung|ph tester|buffer solution"),
    "scale": ("Scale", "vaha$|vahy$", "merleg|scale$|scales$|feinwaage|waage"),
    "cylinder": ("Measuring glass", "odmerny valec|odmerka|meracia nadoba|kadicka|pipet",
                 "merohenger|measuring cylinder|measuring jug|test jar|messzylinder|erlenmeyer|beaker|becher$"),
    # Cleaning
    "brush": ("Brush", "kefa$|kefka|kefky|kartac|kartacek", "kefe$|brush|burste|borstel"),
    "washer": (
        "Washer / cleaning kit",
        "umyvack|mycka|sanitacny set|sanitacni set|sanitacna sada|sanitacni sada|sanitacny sud"
        "|sanitacni soudek|sanitacna gulick|sanitacni kulick|oplachovac",
        "bucket blaster|fastwasher|keg washer|bottle washer|cip|rinser|mosogato",
    ),
    "cleaner": (
        "Cleaner / sanitiser", "dezinf|sanitac roztok|cistiac prostried|cistici prostred|peroctov|percarbon",
        "sanitiz|fertotlenit|tisztitoszer|cleaner|cleaning powder|cleansing|star san|starsan|pbw$|chemipro"
        "|oxi$|reiniger|stellarsan|sanipro|disinfect",
    ),
    # Bottling
    "bottle": ("Bottle / can", "flasa$|flase$|flasky|flasa na piv|lahev|lahve$|plechovka|plechovky",
               "sorosuveg|uveg$|pet palack|bottle$|bottles$|flasche|flaschen|bugelflasche|can$|cans$|fles$"),
    "cap": ("Crown cap", "korunkov uzaver|korunkove uzavery|korunkovy uzaver|korunky|korunka",
            "koronazar|koronakupak|sorkupak|kronkorken|kroonkurk|crown cap|crown caps|crown corks|crown cork"
            "|bugellock"),
    "cork": ("Cork", "korky$|korok$|zatky korkove|korkova zatk", "cork$|corks$|parafadugo|champagnerkork"),
    "capper": ("Bottle capper", "zatkovacka|zatkovac|korunkovac|uzaviracka",
               "kupakolo|kupakozo|capper|capping machine|kronkorkengerat|corker|canner|cannular"),
    "filler": ("Bottle filler", "plnicka|plnic$|plnenie flias|stacacka|stacacka flias",
               "palacktolto|tolto$|filler|bottling wand|abfullrohrchen|beergun"),
    "filter": (
        "Filter",
        "filter$|filtre$|filtr$|filtracn|filtrac",
        "filter|filters|filterelement|szuro|szurolap",
    ),
    "siphon": ("Siphon / racking", "stahovacia|sifon",
               "leszivo|fejto|siphon|racking cane|auto siphon|heber"),
    # Brewing
    "pump": ("Pump", "cerpadl", "szivattyu|pump$|pumps$|pumpe"),
    "chiller": (
        "Wort chiller",
        "chladic mladin|chladic sladin|chladiaca spiral|chladici spiral|doskovy chladic|deskovy chladic"
        "|spiralovy chladic|chladic",
        "cefrehuto|sorlehuto|chiller$|wort chiller|plate chiller|immersion chiller|counterflow|wurzekuhler",
    ),
    "press": (
        "Fruit press / crusher",
        "drvic|lis na|lis$",
        "fruit press|waterpress|hydraulic press|grapecrusher|applecrusher|destemmer|destalker"
        "|gyumolcspres|gyumolcsdaralo|obstpresse|pressbag|press bag",
    ),
    "mill": ("Grain mill", "srotovnik|mlynek na slad|mlynek",
             "maltaroppanto|malataroppanto|malatadaralo|daralo|grain mill|malt mill|malzmuhle|crusher"
             "|gorilla|grizzly"),
    "brewsystem": ("Brewing system", "varny system|varna nadob|domaci pivovar|minipivovar",
                   "sorfozo keszulek|sorfozo gep|brewing system"),
    "kettle": ("Kettle / pot", "hrniec|hrnec|varna|kotol", "sorfozo ust|ust$|kettle|braukessel|pot$|brewpot"),
    "falsebottom": (
        "False bottom / sieve",
        "sito$|falosne dno|sladovy kos|rmutov|vystieraci",
        "false bottom|szurolemez|alszuro|sieve|malt basket|malt pipe|lautering",
    ),
    "hopfilter": (
        "Hop filter / bag",
        "vrecko na chmel|sacek na chmel|chmelovy filter|chmelovy filtr|sitko na chmel"
        "|sitko na chmelen|sitko hop",
        "hop spider|hop bag|komlozsak|komloforralo|hopfensack|hop filter|bazooka|filter bag"
        "|hop missile",
    ),
    "paddle": ("Mash paddle / spoon", "miesadl|miesacka|michadlo|varecha|varecka",
               "keverolapat|keverokanal|paddle|spoon|ruhrloffel"),
    "stirplate": ("Magnetic stirrer", "magneticke miesadlo|magneticke michadlo",
                  "magneses kevero|stir plate|magnetruhrer|stirrer"),
    "service": ("Milling service", "srotovanie|srotovani", "milling service"),
    "part": (
        "Spare part / accessory",
        "spodni patka|patka$|obal$|obaly$|ochranny obal|puzdro|pouzdro|drzak|drziak|nahradn|zakladna"
        "|tyce$|neopren|vicko|viecko|pruzina|kabel|loziska|hriadel|ovladac|konzol|konzola|jimka"
        "|stojan|priezor|poklica|zaslepk|uchyt|koliesk",
        "sight glass|csere|spare|replacement|alaplap|cover$|foot for|toltokeszlet|tavtarto|lid$"
        "|spring$|tavtart|display|cable|bearing|bracket|thermowell|meruluhuvely|stand$|wheel$|wheels$"
        "|fedel|uvegfedel|leg extension",
    ),
    "book": ("Book", "kniha|knihy", "book$|books$|konyv|buch$"),
    "voucher": (
        "Gift voucher",
        "darcekov poukaz|darkovy poukaz|poukaz",
        "gift card|voucher|ajandekutalvany|gutschein",
    ),
    "glass": ("Beer glass", "pohar$|pohare$|pivny pohar|sklenic|krigla", "sorospohar|glass$|glasses$|krigel|bierglas"),
    # Ingredients
    "starterkit": (
        "Starter kit",
        "startovacia sada|zacinajuci pivovar",
        "starter kit|starter set|brew kit|brewing kit|making kit|sorfozo keszlet|braubox"
        "|kezdo keszlet",
    ),
    "enhancer": (
        "Beer enhancer",
        "pivny posilovac|pivni posilovac",
        "brew enhancer|beer enhancer|sorsuritmeny",
    ),
    "drops": (
        "Carbonation drops",
        "fermentacny drops|karbonizacne cukrik",
        "carbonation drops|fermentation drops|conditioning tablets|karbonatorcsepp",
    ),
    "beerkit": (
        "Beer kit", "sada na vyrobu piv|pivna sada|mladinovy koncentrat|mladinovy extrakt",
        "braupaket|braumischung|sorkit|sor alapanyag|beer kit|beerkit|malt kit|malzpaket",
    ),
    "water": (
        "Salts & acids",
        "kyselin|siran|chlorid|sadrovec|uhlicitan",
        "acid$|sulfate|sulphate|chloride|gypsum|deacidif|chalk|milchsaure|tejsav|kalcium|calcium"
        "|magnesium|potassium|kalzium|epsom",
    ),
    "enzyme": ("Enzyme", "enzym", "enzyme|enzim|aromazyme|amylase|amilaz|trenolin"),
    "oak": ("Oak", "dubov|dubove", "oak$|oak chips|tolgyfa|eichen"),
    "flavour": (
        "Spice / flavouring",
        "esencia|esence|koriander|skorica|pomarancova kor|citronova kor|badian|kardamom",
        "essence|flavouring|flavoring|fahej|koriandermag|coriander|cinnamon|peel$|orange peel|aroma$"
        "|still spirits|star anise|vanilla|narancshej|cardamom",
    ),
    "nutrient": ("Yeast nutrient", "zivina|vyziva pre kvas|vyziva kvas",
                 "elesztotapanyag|tapso|yeast nutrient|hefenahr|yeastlife|nutrient|servomyces"),
    "finings": ("Finings", "irsky mach|irske moho|zelatin|cirenie|ciridlo",
                "whirlfloc|irish moss|protafloc|zselatin|gelatin|biofine|fining|derito"),
    "sugar": ("Sugar", "dextroz|glukoz|hroznovy cukor|kandis|cukr$",
              "glucose|dextrose|candi$|candy sugar|cukor$|sugar$|zucker|laktoz|lactose|maltodextrin|szolocukor"),
    "extract": ("Malt extract", "sladovy extrakt|sladovy vytazok|sladovy vytazek",
                "malatakivonat|malt extract|malzextrakt|dme$|lme$|spraymalt"),
    "hop": ("Hops", "chmel|chmel$", "komlo|hop$|hops$|hopfen"),
    "malt": ("Malt / grain", "slad$|sladu$", "malata|malt$|malts$|malz$|mout$"),
    "yeast": ("Yeast", "kvasnic|kvasink|drozdie", "eleszto|yeast|yeasts|hefe$|trockenhefe|gist$|boreleszto"),
}

# Our subcategories that are one kind: the shop's own section has told us.
_KIND_OF_SUBCATEGORY = {"hops": "hop", "malts": "malt", "yeast": "yeast"}
_IN_A_KIT = frozenset({"hop", "malt", "yeast", "extract", "sugar"})
# And those that say it only when the name says nothing.
_KIND_BY_DEFAULT = {
    "fermenters": "fermenter", "brewing-systems": "brewsystem", "beer-kits": "beerkit",
    "starter-kits": "starterkit", "filtration": "filter", "books-courses": "book",
    "water-treatment": "water", "threaded-fittings": "threaded", "quick-connectors": "pushfit",
    "cleaning-tools": "washer", "scales": "scale", "thermometers": "thermometer",
    "pumps": "pump", "milling": "mill", "drip-trays": "driptray", "camlock": "camlock",
    "tri-clamp": "triclamp", "cleaners-sanitisers": "cleaner", "seals": "seal", "spare-parts": "part",
    "hoses": "hose", "kegs": "keg", "pressure-gauges": "gauge", "cappers": "capper",
    "wort-chilling": "chiller", "glassware": "glass", "ph-testing": "ph",
}

# ----------------------------------------------------------------------
# What sets it apart: property -> (label, kinds it is read for or None for
# all, value -> stems)
# ----------------------------------------------------------------------

PROPERTIES: Dict[str, Tuple[str, Optional[Tuple[str, ...]], Dict[str, str]]] = {
    "side": ("Side", ("disconnect",), {
        "Beer side": "napoj|pivo$|piva$|beer|liquid|italoldal|getrank|bier$|cierny|cerny|fekete",
        "Gas side": "plyn|gas$|gazoldal|gazcsat|gaz$|co2|sedy|sivy|szurke|grey|gray",
    }),
    "system": ("Keg system", None, {
        "Ball lock": "ball lock|balllock|jolly|jolli", "Pin lock": "pin lock|pinlock",
        "A, flat": "plochy|flach|a type$|a typ$", "S, bayonet": "bajonet|korb|s type$|bayonet",
        "M, combi": "kombi|combi$|m type$", "D, Sankey": "sankey|d type$",
    }),
    "connection": (
        "Connection", ("disconnect", "coupler", "tap", "pushfit", "regulator", "threaded", "gauge",
                       "checkvalve", "spunding"), {
            "Thread": "7/16|1/4 mfl|mfl$|menetes|srobenim|sroubenim|5/8$",
            "Push-in": "duotight|rychlospojk|gyorscsatl|push",
            "Hose barb": "barb|tomloveg|hadicov|vsuvk",
        }),
    "material": ("Material", None, {
        "Stainless steel": "nerez|celonerez|stainless|rozsdament|inox|edelstahl|ss$|sst$|rvs$",
        "Plastic": "plast|muanyag|kunststoff|pvc$|pp$", "Brass": "mosadz|mosaz|sargarez|brass|messing",
        "Silicone": "silikon|silicone|szilikon",
    }),
    "flow": ("Flow control", ("disconnect", "tap"), {
        "With flow control": "fc$|kompenzator|flow control|aramlasszabaly|716 fc",
    }),
    "form": ("Form", ("hop",), {
        "Pellets": "pelet|pellet", "Whole cones": "cones|hlavk|sistice|tobozok|dolden|susene",
        "Cryo": "cryo|lupomax|lupuln2",
    }),
    "type": ("Type", ("sugar", "finings", "cleaner", "hydrometer", "ph", "gas", "water", "flavour"), {
        "Dextrose": "dextroz|glukoz|glucose|dextrose|hroznovy cukor|szolocukor|traubenzucker",
        "Lactose": "laktoz|lactose|milchzucker", "Candi sugar": "kandis|candi|candy sugar",
        "Maltodextrin": "maltodextrin",
        "Irish moss": "irish moss|irsky mach|irske moho|ir moszat|whirlfloc|protafloc",
        "Gelatine": "zelatin|zselatin|gelatin", "Star San": "star san|starsan|stellarsan|sanipro",
        "PBW": "pbw$", "Oxygen cleaner": "oxi$|percarbon|perkarbon|oxy$",
        "Peracetic acid": "peroctov|peracet", "Electronic, floating": "rapt pill|ispindel|tilt$",
        "Alcohol meter": "alcoholmeter|liehomer|lihomer|szeszfokolo|alkoholmet",
        "Glass": "skleneny|sklenen|uveg|glass", "Meter": "ph meter|ph metr|phmeter|ph mero|ph tester",
        "Strips": "papier|papir|prouzk|pruzk|strips|indikator", "Test liquid": "pufr|kalibr|buffer|puffer",
        "CO2": "co2", "Nitrogen": "n2$|nitrog|dusik",
        "Gypsum": "gypsum|sadrovec|siran vapenat|calcium sul|gipsz|kalcium szulf|kalziumsulf|calciumsulf|braugips",
        "Calcium chloride": "calcium chlor|chlorid vapenat|chloridu vapenat|kalcium klorid|kalziumchlor"
                            "|calciumchlor|cacl2",
        "Magnesium sulphate": "epsom|magnesium sul|siran horec|magnezium szulf|magnesiumsulf|mgso4|horka sol|horka sul"
                              "|keseruso|bittersalz",
        "Baking soda": "baking soda|sodium bicarb|hydrogenuhlicitan sod|jedla soda|szodabikarb|natron$|nahco3",
        "Chalk": "chalk|calcium carbonate|uhlicitan vapenat|calciumcarbonat",
        "Lactic acid": "lactic|kyselina mliecn|kyselina mlecn|milchsaure|tejsav",
        "Phosphoric acid": "phosphoric|kyselina fosfor|phosphorsaure|foszforsav",
        "Citric acid": "citric|kyselina citron|zitronensaure|citromsav",
        "Tartaric acid": "tartaric|kyselina vinn|weinsaure|borkosav",
        "Malic acid": "malic|kyselina jabl|apfelsaure|almasav",
        "Ascorbic acid": "ascorb|askorb|aszkorb",
        "Acid": "acid$|kyselin|milchsaure|tejsav|phosphorsaure|foszforsav|zitronensaure|citromsav|weinsaure|borkosav"
                "|apfelsaure|almasav",
        "Coriander": "coriander|koriand", "Cinnamon": "cinnamon|skoric|fahej|zimt",
        "Orange peel": "orange peel|pomarancov|narancshej|sweet orange|bitter orange|curacao",
        "Lemon peel": "lemon peel|citronova kor|citromhej", "Vanilla": "vanil",
        "Star anise": "star anise|badian|csillaganizs",
        "Cardamom": "cardamom|kardamom",
    }),
    "sort": ("Kind of malt", ("malt",), {
        "Pilsner": "pilsn|pilsen|plzen|pils$", "Pale ale": "pale ale|pale$|maris otter", "Lager": "lager",
        "Munich": "munich|mnichov|muncheni|munchner|muncher", "Vienna": "vienna|vieden|viden|becsi|wiener",
        "Wheat": "pseni|wheat|buza|weizen|tarwe", "Rye": "raz|zitny|rye|rozs$|roggen",
        "Oat": "ovos|oves|ovse|oat|zab|hafer|haver", "Caramel": "karamel|caramel|cara|kristal|crystal",
        "Chocolate": "cokolad|chocolate|csokolade|schoko",
        "Roasted": "prazen|roasted|roast$|porkolt|rost|carafa|black",
        "Smoked": "udeny|uden$|nakurovan|smoked|fustolt|rauch", "Acidulated": "kysly|acid|savany|sauer",
        "Melanoidin": "melanoid", "Biscuit": "biscuit|biskvit", "Rice": "ryz|rice|rizs|reis",
        "Maize": "kukuric|maize|corn$|flaked maize|mais", "Flaked": "vlock|flaked|pehely|flocken",
        # It says "malt" too, but has almost no enzymes: never one card with the malt.
        "Unmalted": "unmalted|neslad|nem malataz|ungemalz|rohfrucht|weizenrohfrucht|ongemout|raw wheat|raw barley"
                    "|raw oat|raw rye",
    }),
    # Read by their own rules below.
    "variety": ("Variety", ("hop",), {}),
    "strain": ("Strain", ("yeast",), {}),
    "hose": ("Hose", ("disconnect", "pushfit", "hose", "regulator", "tap", "gauge", "checkvalve", "spunding"), {}),
    "size": ("Size", ("cap",), {}),
    "volume": ("Volume", ("keg", "minikeg", "fermenter", "kettle", "brewsystem", "bottle", "gas"), {}),
    "thread": ("Thread", ("threaded", "triclamp", "ballvalve", "camlock", "tap"), {}),
}

# Stems of ``KINDS`` that name one thing of the kind, not the kind: "gypsum" is
# not asked for by who types it to get an acid. A substance is looked for in
# every language by its "type" above; the word itself must be in the name of
# one that is not there, and of whatever is somebody's own name for a product.
_ONE_SUBSTANCE = (
    "siran|chlorid|chloride|sadrovec|uhlicitan|sulfate|sulphate|gypsum|deacidif|chalk|milchsaure|tejsav|kalcium|calcium"
    "|magnesium|potassium|kalzium|epsom|kyselin|acid$|koriander|skorica|pomarancova kor|citronova kor|badian|kardamom"
    "|fahej|koriandermag|coriander|cinnamon|orange peel|star anise|vanilla|narancshej|cardamom|amylase|amilaz")
_ONE_PRODUCT = (
    "chemipro|star san|starsan|stellarsan|sanipro|pbw$|inkbird|duotight|blowtie|beergun|gorilla|grizzly|bucket blaster"
    "|fastwasher|servomyces|yeastlife|protafloc|whirlfloc|biofine|trenolin|aromazyme|still spirits|rapt pill|ispindel"
    "|tilt$")

HOPS = (
    "citra|mosaic|simcoe|amarillo|cascade|centennial|chinook|columbus|magnum|saaz|zatec|premiant|sladek|kazbek"
    "|galaxy|nelson sauvin|motueka|el dorado|idaho 7|sabro|strata|azacca|ekuanot|equinox|warrior|willamette"
    "|fuggle|golding|challenger|target|northern brewer|perle|tettnang|hallertau blanc|mandarina bavaria"
    "|huell melon|mittelfruh|hersbruck|tradition|spalt|polaris|herkules|taurus|styrian|aurora|bobek|celeia"
    "|marynka|lubelski|lublin|sybilla|iunga|vic secret|enigma|topaz|summit|apollo|bravo|cluster|crystal|liberty"
    "|mount hood|nugget|sterling|talus|loral|pacific jade|pacific gem|pacifica|wai iti|waimea|rakau|riwaka"
    "|nectaron|sorachi ace|callista|ariana|barbe rouge|triskel|strisselspalt|aramis|jester|admiral|phoenix"
    "|pilgrim|first gold|bramling|agnus|harmonie|vital|rubin|gaia|bohemie|saturn|juno|krush|lotus|bru 1|comet"
    "|calypso|galena|glacier|palisade|ahtanum|hbc 586|superdelic|eclipse|ella|moutere|southern cross"
    "|green bullet|dr rudi|opal|saphir|smaragd|merkur|akoya|solero|ernest|harlequin|olicana|godiva|archer"
    "|pilot|sovereign|boadicea|ctz|tomahawk|zeus|medusa|zappa|tahoma|triumph|vista|elani|trident"
).split("|")
# One hop under two names.
_SAME_HOP = {"zatec": "saaz", "lubelski": "lublin", "equinox": "ekuanot", "tomahawk": "ctz", "zeus": "ctz",
             "columbus": "ctz"}

# Varieties with the name of another in theirs. They are read first, and what is
# left of the name is read after them. Asked for the other, they answer too.
_LONG_HOPS = {
    "spalter select": (("spalt",), r"spalt[a-z]* select[a-z]*"),
    "whitbread golding": (("golding",), r"whitbread golding[a-z]*|wgv"),
    # "Styrian Golding Celeia" is the hop Celeia.
    **{name: (("styrian", "styrian golding", "golding"), rf"(?:styrian|savinj[a-z]*) (?:golding[a-z]* )?{name}")
       for name in ("celeia", "bobek", "aurora")},
    "styrian golding": (("golding", "styrian"), r"(?:styrian|savinj[a-z]*|stajersk[a-z]*) golding[a-z]*"),
    **{f"styrian {name}": (("styrian",), f"styrian {name}")
       for name in ("wolf", "dragon", "cardinal", "eagle", "fox", "kolibri")},
    **{f"saaz {name}": (("saaz",), f"(?:saaz|zatec[a-z]*) {name}")
       for name in ("late", "shine", "special", "brilliant", "comfort")},
}

#: Each is a hop of its own.
LONG_HOPS = frozenset(_LONG_HOPS)

# ----------------------------------------------------------------------
# Text
# ----------------------------------------------------------------------


def words_of(text: Optional[str]) -> str:
    """``text`` as the table reads it: lower case, no accents, a space at both
    ends. ``/`` and ``.`` stay, for 7/16 and 9.5."""
    plain = strip_accents(html.unescape(text or "")).replace("ł", "l").replace("ß", "ss")
    plain = re.sub(r"(\d),(\d)", r"\1.\2", plain)
    return " " + re.sub(r"[^a-z0-9/.]+", " ", plain).strip() + " "


def _pattern(stems: str) -> Optional[Pattern[str]]:
    if not stems:
        return None
    return re.compile("|".join(
        "(?<= )" + " ".join(
            re.escape(word[:-1]) + "(?= )" if word.endswith("$") else re.escape(word) + "[a-z0-9/.]*"
            for word in stem.split()
        )
        for stem in stems.split("|")
    ))


_FIRST = {key: _pattern(first) for key, (_, first, _last) in KINDS.items() if first}
_EITHER = {key: _pattern("|".join(filter(None, (first, last)))) for key, (_, first, last) in KINDS.items()}
_VALUES = {
    name: (kinds, {value: _pattern(stems) for value, stems in values.items()})
    for name, (_, kinds, values) in PROPERTIES.items() if values
}
_LONG_HOP_PATTERNS = [
    (hop, re.compile(f"(?<= )(?:{pattern})(?= )")) for hop, (_, pattern) in _LONG_HOPS.items()]
_HOP_PATTERNS = [(hop, re.compile(f"(?<= ){hop}[a-z]*(?= )")) for hop in HOPS]

# "pre", "with", "für": what follows is what it is for, not what it is.
_FOR = re.compile(
    r" (pre|pro|na|s|so|se|with|for|fur|mit|voor|met|to|k|ku|do|z|w/|ohne|bez|without|nelkul|aus|from|incl"
    r"|vratane|vcetne|vyrobu) ")
# Hungarian says "for" with the end of the word: "keghez".
_HUNGARIAN_FOR = re.compile(r"(?<= )[a-z]+(?:hoz|hez) ")
_STRAIN = re.compile(
    r"(?<= )(us|usa|s|t|w|wb|be|k|m|bf|cn|cs|sc|ba|la|bw|br|da|hot|ec|qa|rc|v|d|r|bo|bc|km|usec|bv|uk)"
    r"[ -]?(\d{1,4}(?:/\d+)?)(?= )")
# "Wyeast Activator 125 ml 3068": the 125 is the pack.
_LAB_STRAIN = re.compile(
    r"(?<= )(wyeast|wlp)(?:[a-z ]|\d+(?:\.\d+)? ?(?:ml|g|gr) )*?(\d{3,4})(?= )(?! (?:ml|g|gr) )")
# "For beer kegs" says nothing about the side.
_BEER_KEG = re.compile(r"(?<= )(?:beer|bier|pivn[a-z]*|sor[a-z]*) ?(?=(?:keg|sud|kyvet|hordo|fass)[a-z]* )")
_MM = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?) ?mm")
_TWO_MM = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d+)?) ?x ?(\d{1,2}(?:\.\d+)?) ?mm")
_LITRES = re.compile(r"(?<![\d./])(\d{1,4}(?:\.\d+)?) ?(?:l|liter|litre|litres|litrov|litru|liters|literes)(?= )")
_WEIGHT = re.compile(r"(?<![\d./])(?:(\d{1,3}) ?x ?)?(\d{1,5}(?:\.\d+)?) ?(kg|g|gr|dkg|dag|lbs?|oz)(?=\.? )")
_GRAMS = {"kg": 1000.0, "g": 1.0, "gr": 1.0, "dkg": 10.0, "dag": 10.0, "lb": 453.59237, "lbs": 453.59237,
          "oz": 28.349523125}
_INCH = re.compile(r"(?<![\d/.])(\d[ -])?(\d/\d{1,2})(?!\d)")
_SET = re.compile(r" (sada|set|sady|suprava|komplet\w*|keszlet\w*|kit|kits) ")
_KEG_TYPE = re.compile(r" (plochy|flach|bajonet|korb|kombi|combi|[asmd] type|keykeg|a s type|dsi|micro matic|lindr) ")
_SODA_KEG = re.compile(r" (ball|pin) ?lock| jolly")
_HOSE_MM = frozenset({"4", "5", "6", "6.35", "6.5", "7", "8", "9.5", "10", "10.5", "12", "12.7", "13"})
_MAKER_CODE = re.compile(r"kl[- ]?(\d{5})(?!\d)")

# ----------------------------------------------------------------------
# A listing
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class Reading:
    """What one listing's name says."""

    # A key of ``KINDS``, or None when the name does not say.
    kind: Optional[str] = None
    # Other kinds it names: what it is for, or what is in the set.
    also: Tuple[str, ...] = ()
    props: Dict[str, Tuple[str, ...]] = field(default_factory=dict)
    is_set: bool = False
    codes: Tuple[str, ...] = ()
    # The name (and maker, own names, shop's number) for words nobody knows.
    text: str = " "

    def as_json(self) -> Dict[str, Any]:
        return {
            "kind": self.kind, "also": list(self.also),
            "props": {name: list(values) for name, values in self.props.items()},
            "set": self.is_set, "codes": list(self.codes), "text": self.text,
        }

    @classmethod
    def from_json(cls, data: Dict[str, Any]) -> "Reading":
        return cls(
            kind=data.get("kind"), also=tuple(data.get("also") or ()),
            props={name: tuple(values) for name, values in (data.get("props") or {}).items()},
            is_set=bool(data.get("set")), codes=tuple(data.get("codes") or ()), text=data.get("text") or " ",
        )


def _kind_of(text: str, subcategory: Optional[str]) -> Tuple[Optional[str], frozenset]:
    """What it is, and every other kind its name mentions."""
    known = _KIND_OF_SUBCATEGORY.get(subcategory or "")
    cut = _FOR.search(text)
    end = cut.start() + 1 if cut and cut.start() > 3 else len(text)
    head, rest = text[:end] + " ", text[max(0, end - 1):]

    # Begun before the "for", or with it inside: "sitko na chmelenie" is one thing.
    hits = [(m.start(), m.end(), k) for k, p in _EITHER.items() for m in [p.search(text)] if m and m.start() < end]
    # "ball lock disconnect" and not the "lock" in it: the longer one wins.
    hits = [a for a in hits if not any(
        b[0] <= a[0] and b[1] >= a[1] and b[1] - b[0] > a[1] - a[0] for b in hits)]
    also = {k for _, _, k in hits} | {k for k, p in _EITHER.items() if p.search(rest)}

    if known:
        return ("service" if _EITHER["service"].search(text) else known), frozenset(also)
    kind: Optional[str] = None
    if hits:
        # One word of a language that names the thing first makes the whole
        # name one: "Clamp spojka" is a clamp, "clamp connector" a connector.
        thing_first = any(k in _FIRST and _FIRST[k].search(head) for _, _, k in hits)
        kind = (min(hits, key=lambda h: (h[0], -h[1])) if thing_first else max(hits, key=lambda h: (h[1], h[0])))[2]
        if kind not in ("minikeg", "keg", "fermenter"):
            kind = next((part for part in ("seal", "part") if any(h[2] == part for h in hits)), kind)
        # A malt kit names what is in it.
        if kind in _IN_A_KIT and any(h[2] == "beerkit" for h in hits):
            kind = "beerkit"
    # A flat, bayonet or combi "disconnect" is a coupler: only a soda keg has disconnects.
    if (kind == "disconnect" or kind is None and "disconnect" in also) and _KEG_TYPE.search(text) \
            and not _SODA_KEG.search(text):
        kind = "coupler"
        also.add("disconnect")
    # The shop's section, when the name mentions nothing at all ("TAED 400 g").
    if kind is None and not also:
        kind = _KIND_BY_DEFAULT.get(subcategory or "")
    return kind, frozenset(also)


def _varieties(text: str) -> List[Tuple[str, str, Tuple[int, int]]]:
    """The hops in a name: (variety, as it is written, where), the long names first."""
    found = []
    for patterns in (_LONG_HOP_PATTERNS, _HOP_PATTERNS):
        for hop, pattern in patterns:
            match = pattern.search(text)
            if match:
                found.append((_SAME_HOP.get(hop, hop), match[0], match.span()))
                if patterns is _LONG_HOP_PATTERNS:
                    text = text[:match.start()] + "-" * len(match[0]) + text[match.end():]
    return found


def with_long_names(varieties: Iterable[str]) -> set:
    """"golding" and the hops that have it in their name."""
    asked = set(varieties)
    return asked | {hop for hop, (shorter, _) in _LONG_HOPS.items() if asked & set(shorter)}


def _numbers(kind: Optional[str], text: str) -> Dict[str, Tuple[str, ...]]:
    """The properties that are figures or codes in the name."""
    found: Dict[str, Tuple[str, ...]] = {}

    def add(name: str, values: Iterable[str]) -> None:
        values = tuple(values)
        if values and kind in (PROPERTIES[name][1] or ()):
            found[name] = values

    if kind == "hop":
        add("variety", sorted({hop for hop, _, _ in _varieties(text)}))
    if kind == "yeast":
        add("strain", sorted({f"{a}-{b}" for a, b in _STRAIN.findall(text)}
                             | {f"{a} {b}" for a, b in _LAB_STRAIN.findall(text)}))
    pair = _TWO_MM.findall(text) if kind == "hose" else []
    lines = {pair[0][1]} if pair else {size for size in _MM.findall(text) if size in _HOSE_MM}
    add("hose", (f"{size} mm" for size in sorted(lines, key=float)))
    add("size", (f"{size} mm" for size in _MM.findall(text) if size in ("26", "29")))
    add("volume", [f"{size} L" for size in _LITRES.findall(text)][:1])
    inches = {((whole or "").strip(" -") + " " + part).strip() for whole, part in _INCH.findall(text)}
    add("thread", [f'{size}"' for size in sorted(inches)])
    return found


def _stated(kind: Optional[str], text: str) -> Dict[str, Tuple[str, ...]]:
    found: Dict[str, Tuple[str, ...]] = {}
    for name, (kinds, values) in _VALUES.items():
        if kinds and kind not in kinds:
            continue
        hit = tuple(value for value, pattern in values.items() if pattern and pattern.search(text))
        if hit:
            found[name] = hit
    return found


def codes_of(*texts: Any, gtin: Any = None) -> Tuple[str, ...]:
    """The maker's product code and the barcode, as far as the shop gives them."""
    found = {"KL" + code for code in _MAKER_CODE.findall(" ".join(str(t or "") for t in texts).lower())}
    digits = re.sub(r"\D", "", str(gtin or "")).lstrip("0")
    if len(digits) >= 8:
        found.add("EAN" + digits)
    return tuple(sorted(found))


def read_product(
    name: Optional[str], subcategory: Optional[str] = None, *,
    more_names: Iterable[Any] = (), codes: Tuple[str, ...] = (),
) -> Reading:
    """What a listing is. ``more_names`` (maker, own names, the shop's number)
    are only for finding it: they never say what it is."""
    text = words_of(name)
    marked = _HUNGARIAN_FOR.sub(lambda m: "pre " + m[0], text)
    kind, also = _kind_of(marked, subcategory)
    props = {**_stated(kind, text), **_numbers(kind, text)}
    if "side" in props:
        # What stands before the "for" is the side: "disconnect gas for beer keg".
        cut = _FOR.search(marked)
        heads = (_BEER_KEG.sub("", part) for part in ((marked[:cut.start()] + " ") if cut else "", text))
        sides = (_stated(kind, head).get("side") for head in heads)
        props["side"] = next((side for side in sides if side), props["side"])
    is_set = bool(_SET.search(text)) or len(props.get("side", ())) > 1
    extra = words_of(" ".join(str(n) for n in more_names if n))
    return Reading(kind, tuple(sorted(also - {kind})), props, is_set, codes,
                   text.rstrip() + extra if extra.strip() else text)


def grams_in(name: Optional[str]) -> Optional[float]:
    """The pack's weight, when the name states one: "3 x 100g" is 300."""
    found = [
        float(count or 1) * float(size) * _GRAMS[unit]
        for count, size, unit in _WEIGHT.findall(words_of(name))
    ]
    # Two different weights ("1 kg / 25 kg") do not say which one is sold; "1 lb
    # (454 g)" is one, rounded.
    return found[0] if found and max(found) <= min(found) * 1.01 else None


def read_listing(
    name: Optional[str], subcategory: Optional[str], *, manufacturer: Optional[str] = None,
    shop_number: Optional[str] = None, url: Optional[str] = None, data: Any = None,
) -> Reading:
    """``read_product`` for a stored product; ``data`` is its ``product_data``."""
    data = data if isinstance(data, dict) else {}
    aliases = data.get("aliases")
    return read_product(
        name, subcategory,
        more_names=(manufacturer, *(aliases if isinstance(aliases, list) else ()), shop_number, data.get("sku")),
        codes=codes_of(name, url, shop_number, data.get("sku"), gtin=data.get("gtin")),
    )


def side_tags(reading: Reading) -> Tuple[str, ...]:
    """Our tags for a disconnect's side, in the languages ``extract_tags`` does not read."""
    names = {"Beer side": "liquid-side", "Gas side": "gas-side"}
    return tuple(names[side] for side in reading.props.get("side", ()))


# ----------------------------------------------------------------------
# What the brewer typed
# ----------------------------------------------------------------------


@dataclass
class Query:
    kinds: List[str]
    props: Dict[str, List[str]]
    # Words the table does not know: they must be in the name.
    words: List[str]
    # How a property was typed ("35l"), for kinds it is not read for.
    typed: Dict[str, List[str]] = field(default_factory=dict)


_SUBSTANCE, _PRODUCT = _pattern(_ONE_SUBSTANCE), _pattern(_ONE_PRODUCT)
# "100 g", "5kg": the pack that is wanted.
_SIZE_ASKED = re.compile(r"(?<= )(\d+(?:\.\d+)?) (kg|g|dkg|ml|ks|pcs)(?= )")
# Only a hop comes as these.
_HOP_FORM = re.compile(r"(?<= )(?:pelet|pellet|cryo |lupomax )")
_SMALL_WORDS = frozenset("pre pro na so with for fur the of and und es hoz ks pcs do za".split())
_BEER_WORDS = re.compile(r"(piv\w*|beer|bier|sor|sorhoz|home\w*|domac\w*|brewing|brew)$")
_QUERY_MM = re.compile(r"(?<= )(\d{1,2}(?:\.\d+)?) ?mm(?= )")


def one_mistake(a: str, b: str) -> bool:
    """Whether ``a`` is ``b`` with one letter more, less, other, or two swapped."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        off = [i for i in range(len(a)) if a[i] != b[i]]
        return len(off) == 1 or (
            len(off) == 2 and off[1] == off[0] + 1 and a[off[0]] == b[off[1]] and a[off[1]] == b[off[0]])
    short, long = sorted((a, b), key=len)
    return any(long[:i] + long[i + 1:] == short for i in range(len(long)))


_ONE_WORD_STEMS = [
    (key, stem.rstrip("$")) for key, (_, first, last) in KINDS.items()
    for stem in f"{first}|{last}".split("|") if " " not in stem and len(stem.rstrip("$")) > 4
]


def _kind_mistyped(word: str) -> Optional[str]:
    if len(word) < 5:
        return None
    for key, stem in _ONE_WORD_STEMS:
        if one_mistake(word, stem) or len(stem) > 5 and one_mistake(word[:len(stem)], stem):
            return key
    return None


def read_query(typed: str) -> Query:
    """What the brewer asks for, read with the same table as the names."""
    text = _SIZE_ASKED.sub(r"\1\2", words_of(typed))
    hits = [(m.start(), m.end(), key) for key, p in _EITHER.items() for m in p.finditer(text)]
    hits = [a for a in hits if not any(
        b[0] <= a[0] and b[1] >= a[1] and b[1] - b[0] > a[1] - a[0] for b in hits)]
    kinds = list(dict.fromkeys(key for _, _, key in sorted(hits)))
    if not kinds and _HOP_FORM.search(text):
        kinds = ["hop"]
    used = [(a, b) for a, b, _ in hits if not _SUBSTANCE.search(text, a, b + 1)]
    props: Dict[str, List[str]] = {}
    as_typed: Dict[str, List[str]] = {}

    for name, (for_kinds, values) in _VALUES.items():
        if for_kinds and not set(kinds) & set(for_kinds) and not (
                name == "side" and not kinds and _SODA_KEG.search(text)):
            continue
        for value, pattern in values.items():
            match = pattern.search(text) if pattern else None
            if match:
                props.setdefault(name, []).append(value)
                used.append(match.span())
    if not kinds or "hop" in kinds:
        for hop, written, span in _varieties(text):
            props.setdefault("variety", []).append(hop)
            as_typed.setdefault("variety", []).append(written)
            used.append(span)
    for name, pattern, shape in (
        ("strain", _STRAIN, "{0}-{1}"), ("strain", _LAB_STRAIN, "{0} {1}"),
        ("hose", _QUERY_MM, "{0} mm"), ("volume", _LITRES, "{0} L"),
    ):
        match = pattern.search(text)
        if match and name not in props:
            props[name] = [shape.format(*match.groups())]
            as_typed[name] = [match[0]]
            used.append(match.span())

    if len(props.get("type", ())) > 1 and "Acid" in props["type"]:
        props["type"].remove("Acid")  # "Lactic acid" is not any acid.
    named = [m.span() for m in _PRODUCT.finditer(text)]
    used = [(a, b) for a, b in used if not any(a < d and b > c for c, d in named)]
    words = [
        m[0] for m in re.finditer(r"[a-z0-9/.]+", text)
        if len(m[0]) > 1 and m[0] not in _SMALL_WORDS and not any(a < m.end() and b > m.start() for a, b in used)
    ]
    if not kinds:
        for word in words:
            mistyped = _kind_mistyped(word)
            if mistyped:
                kinds.append(mistyped)
                words.remove(word)
                break
    if "side" in props and not kinds:
        kinds.append("disconnect")
    if "disconnect" in kinds and any(system[1:2] == "," for system in props.get("system", ())):
        kinds[kinds.index("disconnect")] = "coupler"
        props.pop("side", None)
    if kinds:
        words = [w for w in words if not _BEER_WORDS.match(w)]
    return Query(kinds, props, words, as_typed)
