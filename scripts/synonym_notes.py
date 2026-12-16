"""Canonical vocabulary and synonym-comparison note construction.

The source export stores secondary English terms in synonym columns. This
module promotes those terms to independent vocabulary notes and creates one
comparison note per meaningful source synonym group. It deliberately does not
carry Anki scheduling data: genanki creates fresh notes/cards with no revlog.

Polish glosses are inherited from the source group only when no independent
Polish gloss exists. Such notes are tagged for translation review rather than
silently presenting the inherited gloss as an exact translation.
"""
from __future__ import annotations

import html
import re
import subprocess
from dataclasses import dataclass, field
from typing import Callable, Iterable


SYNONYM_COLUMNS = (3, 5, 7)
EXAMPLE_COLUMNS = (4, 6, 8)

# These three source rows encode a confusable English headword in the example
# column and its Polish gloss in the following column. They are not synonyms.
CONFUSABLE_SECONDARIES = {
    "raucous": ("Ruckus", "Zamieszanie"),
    "droll": ("Drool", "Ślinienie się"),
    "poultry": ("Paltry", "Marny, nieznaczący"),
}

# Independently curated Polish glosses for promoted synonym notes.
PROMOTED_POLISH = {
    "diaphanous": "Prześwitujący, zwiewny, półprzezroczysty",
    "haggard": "Wynędzniały, wychudzony, o zmęczonym wyglądzie",
    "lanky": "Wysoki i chudy, tyczkowaty",
    "scrawny": "Chudy, rachityczny",
    "disdain": "Gardzić, pogardzać",
    "scorn": "Gardzić, okazywać pogardę",
    "revulsion": "Odraza, wstręt",
    "abhor": "Brzydzić się, mieć wstręt do",
    "implacable": "Nieubłagany, nieprzejednany",
    "intransigent": "Nieustępliwy, nieprzejednany",
    "entourage": "Świta, otoczenie",
    "sinew": "Ścięgno",
    "speckled": "Cętkowany, nakrapiany",
    "dappled": "Cętkowany, nakrapiany",
    "terse": "Zwięzły, lakoniczny",
    "pristine": "Nieskazitelny, nietknięty",
    "accede": "Zgodzić się, przystać na coś",
    "sly": "Chytry, przebiegły",
    "stymie": "Udaremniać, pokrzyżować plany",
    "hinder": "Utrudniać, przeszkadzać",
    "crass": "Prostacki, ordynarny, grubiański",
    "squat": "Kucać, przykucać",
    "hunker down": "Przykucnąć, schować się",
    "interspersed": "Rozmieszczony pomiędzy, przeplatany",
    "impassive": "Niewzruszony, beznamiętny",
    "sedition": "Bunt, działalność wywrotowa",
    "dire": "Straszny, opłakany, tragiczny",
    "dandy": "Elegant, fircyk",
    "dung": "Łajno, odchody zwierzęce",
    "prissy": "Przesadnie poprawny, pruderyjny",
    "moor": "Cumować, przycumować",
    "awning": "Markiza, daszek przeciwsłoneczny",
    "heap": "Sterta, stos",
    "din": "Zgiełk, ogłuszający hałas",
    "bidding": "Polecenie, rozkaz",
    "bland": "Mdły, nijaki",
    "sickly": "Mdławy, pozbawiony smaku",
    "amenable to": "Skłonny do, chętny na",
    "inclined to": "Skłonny do, mający skłonność do",
    "yelp": "Skomleć, zapiszczeć",
    "adder": "Żmija, zwłaszcza żmija zygzakowata",
    "chortle": "Chichotać, parsknąć śmiechem",
    "vagabond": "Włóczęga, wagabunda",
    "lout": "Prostak, cham",
    "throng": "Tłum, ciżba",
    "rabble": "Motłoch, hałastra",
    "malady": "Choroba, dolegliwość",
    "poised": "Opanowany, spokojny",
    "trepidation": "Trwoga, obawa, niepokój",
    "twinge": "Ukłucie, nagły ostry ból",
    "crevasse": "Szczelina, rozpadlina",
    "fissure": "Szczelina, pęknięcie",
    "garb": "Strój, ubiór",
    "fondle": "Pieścić, głaskać",
    "harsh": "Surowy, szorstki, ostry",
    "screwy": "Pokręcony, dziwaczny, niedorzeczny",
    "ludicrous": "Niedorzeczny, absurdalny",
    "incongruous": "Niepasujący, niestosowny, niespójny",
    "derisive": "Szyderczy, drwiący",
    "totter": "Chwiać się, zataczać",
    "teeter": "Chwiać się, balansować na granicy upadku",
    "wobble": "Chwiać się, kołysać",
    "apt": "Trafny, odpowiedni",
    "ancillary": "Pomocniczy, dodatkowy",
    "ruse": "Podstęp, fortel",
    "murky": "Mętny, ciemny, niejasny",
    "luscious": "Zmysłowy, ponętny, kuszący",
    "swerve": "Skręcać, zbaczać z drogi",
    "veer": "Zbaczać, skręcać, zmieniać kierunek",
    "impudence": "Bezczelność, zuchwałość",
    "insolence": "Bezczelność, impertynencja",
    "temerity": "Zuchwałość, śmiałość",
    "sediment": "Osad, szlam",
    "brood": "Dumać, rozmyślać",
    "excursion": "Wycieczka, wypad",
    "slender": "Smukły, szczupły",
    "clumsy": "Niezdarny, niezgrabny",
    "maladroit": "Niezdarny, niezręczny",
    "impugn": "Podważać, kwestionować",
    "itinerant": "Wędrowny, objazdowy",
    "furtive": "Ukradkowy, potajemny",
    "covert": "Tajny, skryty, ukryty",
    "cur": "Kundel, parszywiec",
    "adorn": "Ozdabiać, przyozdabiać",
    "precarious": "Niepewny, niestabilny, ryzykowny",
    "pallid": "Blady, trupio blady",
    "pallor": "Bladość, blada cera",
    "immense": "Ogromny, olbrzymi",
    "ruffled": "Potargany, nastroszony",
    "febrile": "Gorączkowy, rozgorączkowany",
    "placid": "Spokojny, łagodny, pogodny",
    "dearth": "Niedostatek, brak",
    "jauntily": "Dziarsko, żwawo, nonszalancko",
    "prevalent": "Powszechny, rozpowszechniony",
    "verdure": "Zieleń, bujna roślinność",
    "languorous": "Ospały, leniwy, rozmarzony",
    "disingenuous": "Nieszczery, obłudny",
    "frigid": "Lodowaty, mroźny",
    "cursory": "Pobieżny, powierzchowny",
    "superficial": "Powierzchowny, płytki",
    "foment": "Podżegać, wzniecać",
    "district attorney": "Prokurator okręgowy",
    "vociferous": "Krzykliwy, hałaśliwy, głośno wyrażający opinie",
    "prattle": "Paplać, trajkotać",
    "deride": "Szydzić, wyśmiewać",
    "gibe": "Docinka, złośliwa uwaga",
    "portentous": "Złowieszczy, złowrogi",
    "elation": "Euforia, uniesienie, wielka radość",
    "collarbone": "Obojczyk",
    "prudent": "Roztropny, przezorny",
    "swathe": "Owinąć, obwiązać",
    "exorbitant": "Wygórowany, niebotyczny",
    "pocket knife": "Scyzoryk, nóż kieszonkowy",
    "maroon": "Kasztanowaty, ciemnoczerwony",
    "mildew": "Pleśń, grzyb",
    "filch": "Ukraść, podwędzić",
    "hazy": "Mglisty, zamglony, niewyraźny",
    "grime": "Brud, osad, sadza",
    "affable": "Uprzejmy, przystępny, sympatyczny",
    "portly": "Tęgi, korpulentny",
    "corpulent": "Otyły, korpulentny",
    "torpid": "Ospały, apatyczny, odrętwiały",
    "incessant": "Nieustanny, ciągły",
    "canard": "Zmyślona plotka, fałszywa pogłoska",
    "mendicant": "Żebrak, osoba żebrząca"
}

# POS overrides are selected for the intended source gloss/example, not every WordNet sense.
SENSE_POS_OVERRIDES = {
    "haggard": "adjective",
    "lanky": "adjective",
    "scrawny": "adjective",
    "disdain": "verb",
    "scorn": "verb",
    "revulsion": "noun",
    "abhor": "verb",
    "implacable": "adjective",
    "intransigent": "adjective",
    "entourage": "noun",
    "sinew": "noun",
    "speckled": "adjective",
    "dappled": "adjective",
    "terse": "adjective",
    "pristine": "adjective",
    "accede": "verb",
    "sly": "adjective",
    "stymie": "verb",
    "hinder": "verb",
    "crass": "adjective",
    "squat": "verb",
    "hunker down": "verb",
    "interspersed": "adjective",
    "impassive": "adjective",
    "sedition": "noun",
    "dire": "adjective",
    "dandy": "noun",
    "dung": "noun",
    "prissy": "adjective",
    "moor": "verb",
    "awning": "noun",
    "heap": "noun",
    "din": "noun",
    "bidding": "noun",
    "bland": "adjective",
    "sickly": "adjective",
    "amenable to": "adjective",
    "inclined to": "adjective",
    "yelp": "verb",
    "adder": "noun",
    "chortle": "noun",
    "vagabond": "noun",
    "lout": "noun",
    "throng": "noun",
    "rabble": "noun",
    "malady": "noun",
    "poised": "adjective",
    "trepidation": "noun",
    "twinge": "noun",
    "crevasse": "noun",
    "fissure": "noun",
    "garb": "noun",
    "fondle": "verb",
    "harsh": "adjective",
    "screwy": "adjective",
    "ludicrous": "adjective",
    "incongruous": "adjective",
    "derisive": "adjective",
    "totter": "verb",
    "teeter": "verb",
    "wobble": "verb",
    "apt": "adjective",
    "ancillary": "adjective",
    "ruse": "noun",
    "murky": "adjective",
    "luscious": "adjective",
    "swerve": "verb",
    "veer": "verb",
    "impudence": "noun",
    "insolence": "noun",
    "temerity": "noun",
    "sediment": "noun",
    "brood": "verb",
    "excursion": "noun",
    "slender": "adjective",
    "clumsy": "adjective",
    "maladroit": "adjective",
    "impugn": "verb",
    "itinerant": "adjective",
    "furtive": "adjective",
    "covert": "adjective",
    "cur": "noun",
    "adorn": "verb",
    "precarious": "adjective",
    "pallid": "adjective",
    "pallor": "noun",
    "immense": "adjective",
    "ruffled": "adjective",
    "febrile": "adjective",
    "placid": "adjective",
    "dearth": "noun",
    "jauntily": "adverb",
    "prevalent": "adjective",
    "verdure": "noun",
    "languorous": "adjective",
    "disingenuous": "adjective",
    "frigid": "adjective",
    "cursory": "adjective",
    "superficial": "adjective",
    "foment": "verb",
    "district attorney": "noun phrase",
    "vociferous": "adjective",
    "prattle": "verb",
    "deride": "verb",
    "gibe": "noun",
    "portentous": "adjective",
    "elation": "noun",
    "collarbone": "noun",
    "prudent": "adjective",
    "swathe": "verb",
    "exorbitant": "adjective",
    "pocket knife": "noun",
    "maroon": "adjective",
    "mildew": "noun",
    "filch": "verb",
    "hazy": "adjective",
    "grime": "noun",
    "affable": "adjective",
    "portly": "adjective",
    "corpulent": "adjective",
    "torpid": "adjective",
    "incessant": "adjective",
    "canard": "noun",
    "mendicant": "noun",
    "diaphanous": "adjective",
    "ruckus": "noun",
    "drool": "noun",
    "paltry": "adjective",
    "plink": "verb"
}

COMPARISON_DISTINCTIONS = {
    frozenset({"gaunt", "haggard", "lanky", "scrawny"}):
        "Gaunt suggests thinness from illness, age, or hardship; haggard describes an exhausted, worn face or appearance; lanky means tall and thin with long limbs; scrawny emphasises being excessively thin or underdeveloped.",
    frozenset({"jeer", "gibe"}):
        "Jeer is the act of mocking or ridiculing someone, often through hostile laughter or shouted remarks. A gibe is a pointed insulting remark or taunt; it can also be used as a verb.",
    frozenset({"deride", "jeer"}):
        "Deride is a general verb meaning to ridicule or treat with contempt. Jeer suggests openly mocking someone, often noisily or by calling out.",
    frozenset({"disdain", "scorn"}):
        "Disdain is the feeling that someone or something is beneath your respect, often with a sense of superiority. Scorn is stronger or more openly expressed contempt, often shown through words or behaviour.",
    frozenset({"revulsion", "abhor"}):
        "Revulsion is the intense feeling of disgust (a noun); to abhor is to feel intense hatred or disgust towards something (a verb).",
    frozenset({"implacable", "intransigent"}):
        "Implacable describes someone who cannot be appeased or persuaded to forgive; intransigent describes someone unwilling to compromise or change position.",
    frozenset({"speckled", "dappled"}):
        "Speckled describes a surface covered with small spots. Dappled describes an area marked with larger, irregular patches of contrasting colour or shade.",
    frozenset({"stymie", "hinder"}):
        "To hinder is to make progress more difficult or slower. To stymie is to block or frustrate progress, often by creating a decisive obstacle.",
    frozenset({"amenable to", "inclined to"}):
        "Amenable to means receptive or willing to agree to a proposal. Inclined to means having a tendency or disposition to do something, whether or not a proposal is involved.",
    frozenset({"bland", "sickly"}):
        "Bland means mild or lacking flavour, interest, or strong character. Sickly suggests an unpleasantly weak, cloying, or unhealthy quality, often in taste or colour.",
    frozenset({"throng", "rabble"}):
        "A throng is simply a large, densely packed crowd. Rabble is a more judgemental term for a disorderly or unruly crowd.",
    frozenset({"impudence", "insolence", "temerity"}):
        "Impudence is shameless boldness or cheek; insolence is disrespectful, often arrogant behaviour towards someone; temerity is reckless boldness in taking a risk or doing something presumptuous.",
    frozenset({"teeter", "totter", "wobble"}):
        "Teeter is to balance precariously, often on the edge of falling; totter is to move with weak, unsteady steps; wobble is to rock or sway unsteadily.",
    frozenset({"furtive", "covert"}):
        "Furtive describes an action done secretly to avoid being noticed. Covert describes something concealed or not openly acknowledged; it need not involve a person trying to act sneakily.",
    frozenset({"swerve", "veer"}):
        "Swerve usually suggests a sudden, sharp change of direction, often to avoid something. Veer means to change course or direction and can be more gradual.",
    frozenset({"pallid", "pallor"}):
        "Pallid is an adjective describing an unusually pale appearance. Pallor is the noun for that paleness.",
    frozenset({"cursory", "superficial"}):
        "Cursory describes an examination or action done quickly and without sufficient attention. Superficial describes something shallow, concerned only with the surface rather than depth or substance.",
    frozenset({"affable", "amiable"}):
        "Affable emphasises being easy and pleasant to talk to. Amiable emphasises a generally friendly, agreeable, good-natured disposition.",
    frozenset({"raucous", "ruckus"}):
        "Raucous is an adjective describing a harsh, rowdy, or unpleasantly loud sound or atmosphere. Ruckus is a noun meaning a noisy disturbance or commotion.",
    frozenset({"droll", "drool"}):
        "Droll is an adjective meaning amusingly odd or dryly funny. Drool is a noun or verb referring to saliva flowing from the mouth.",
    frozenset({"cleft", "crevasse", "fissure"}):
        "A cleft is a split or opening; a fissure is a long, narrow crack; a crevasse is a large, deep crack, especially in a glacier.",
    frozenset({"lithe", "slender"}):
        "Slender describes a thin or slight build. Lithe adds the idea of flexibility and graceful, easy movement.",
    frozenset({"clumsy", "maladroit"}):
        "Clumsy usually describes awkward movement or handling. Maladroit is more formal and can describe a generally unskilful or tactless person or action.",
    frozenset({"gainsay", "impugn"}):
        "To gainsay is to deny or contradict a statement. To impugn is to call the truth, validity, or integrity of something into question.",
    frozenset({"disingenuous", "unctuous"}):
        "Disingenuous means not candid or sincere, often deliberately giving a false impression. Unctuous describes excessive, oily-sounding friendliness or flattery that feels insincere.",
    frozenset({"gelid", "frigid"}):
        "Both mean extremely cold. Gelid is a literary, emphatic term for icy cold; frigid is more common and can also describe an emotionally cold manner.",
    frozenset({"apt", "pertinent"}):
        "Apt means suitable, appropriate, or well-chosen. Pertinent means directly relevant to the matter being discussed.",
    frozenset({"ancillary", "auxiliary"}):
        "Auxiliary describes something that provides additional help or support. Ancillary describes something subordinate or supplementary to a main activity or system.",
    frozenset({"ruse", "subterfuge"}):
        "A ruse is a specific trick used to deceive. Subterfuge is a broader deceptive device, strategy, or concealment used to achieve an aim.",
    frozenset({"murky", "tenebrous"}):
        "Murky is common and can mean physically dark, cloudy, or unclear. Tenebrous is literary and specifically evokes darkness, gloom, or shadow.",
    frozenset({"dearth", "paucity"}):
        "Both mean a shortage. Dearth often refers to a serious lack of something needed; paucity emphasises a small or insufficient quantity.",
    frozenset({"languid", "languorous"}):
        "Languid describes slow, weak, or low-energy movement or manner. Languorous suggests a dreamy, relaxed, often pleasantly sensual lack of energy.",
    frozenset({"perfunctory", "cursory", "superficial"}):
        "Perfunctory means done routinely with little care or interest; cursory means done quickly and without close attention; superficial means shallow, dealing only with the surface rather than depth.",
    frozenset({"foment", "instigate"}):
        "To instigate is to cause or initiate an action. To foment is to encourage or stir up unrest, conflict, or discontent.",
    frozenset({"circumspect", "prudent"}):
        "Circumspect emphasises caution and careful consideration before acting. Prudent emphasises sound judgement and sensible decisions.",
    frozenset({"exorbitant", "inordinate"}):
        "Inordinate means excessive in amount or degree. Exorbitant means unreasonably or shockingly high, especially of prices, fees, or demands.",
    frozenset({"penknife", "pocket knife"}):
        "A penknife is typically a small folding knife, especially in British usage. Pocket knife is the broader term for a folding knife designed to be carried in a pocket.",
    frozenset({"auburn", "maroon"}):
        "Auburn is a reddish-brown colour, especially used for hair. Maroon is a darker red-brown colour and is not specifically associated with hair.",
    frozenset({"mildew", "mold"}):
        "Mold is the general term for many kinds of visible fungus. Mildew usually refers to a particular thin, powdery fungal growth on damp surfaces or plants.",
    frozenset({"caliginous", "hazy"}):
        "Hazy is the common word for misty, foggy, or unclear. Caliginous is a rare literary adjective suggesting darkness, gloom, or obscurity.",
    frozenset({"grime", "squalor"}):
        "Grime is dirt or a layer of ingrained filth. Squalor is the filthy, neglected condition or environment in which people live.",
    frozenset({"apathetic", "torpid"}):
        "Apathetic describes a lack of interest, concern, or emotional involvement. Torpid describes sluggishness or inactivity, physically or mentally.",
    frozenset({"incessant", "perpetually"}):
        "Incessant is an adjective for something that continues without interruption. Perpetually is an adverb meaning continually or seemingly always.",
    frozenset({"canard", "rumor"}):
        "A rumor is an unverified report that circulates among people. A canard is a false story or claim, often deliberately spread to mislead.",
    frozenset({"mendicant", "pauper"}):
        "A pauper is an extremely poor person. A mendicant is specifically a beggar, especially someone who lives by asking for alms.",
    frozenset({"dire", "horrendous"}):
        "Horrendous means extremely bad, shocking, or unpleasant. Dire emphasises grave seriousness, urgency, or potentially disastrous consequences.",
    frozenset({"excursion", "sally"}):
        "An excursion is a short trip, usually for pleasure or a particular purpose. A sally is a brief, often sudden excursion or an energetic venture, and can also mean a witty remark.",
    frozenset({"berth", "moor"}):
        "A berth is a place where a ship can be secured or a place to sleep on a ship or train. To moor is the action of securing a vessel in place.",
    frozenset({"drape", "awning"}):
        "A drape is a piece of hanging cloth or a way fabric hangs. An awning is a canopy, usually over a window, door, or outdoor area, that provides shade or shelter.",
    frozenset({"heap", "mound"}):
        "A heap is a collection of things piled together, often irregularly. A mound is a raised mass or rounded pile, often of earth or material.",
    frozenset({"mob", "rabble", "throng"}):
        "A throng is a large, dense crowd without necessarily implying disorder. A mob is a large crowd that may be unruly or threatening. Rabble is dismissive and stresses disorder or low status.",
    frozenset({"stout", "portly", "corpulent"}):
        "Stout is a relatively mild term for a solid or somewhat heavy build; portly is a polite or euphemistic term for a noticeably round build; corpulent is formal and more bluntly means excessively fat.",
    frozenset({"obstreperous", "raucous", "vociferous"}):
        "Raucous describes harsh, rowdy noise; vociferous stresses loud and forceful expression of opinions or demands; obstreperous describes noisy, unruly, difficult-to-control behaviour.",
    frozenset({"jeer", "deride", "gibe"}):
        "Deride is a general verb meaning to ridicule or treat with contempt. Jeer suggests openly mocking someone, often noisily or by calling out. A gibe is a pointed insulting remark or taunt; it can also be used as a verb.",
    frozenset({"retinue", "entourage"}):
        "A retinue is a group of attendants accompanying an important person, often in a formal or historical setting. Entourage is broader and more common, referring to the people who accompany or assist someone prominent.",
    frozenset({"hulking", "clumsy", "maladroit"}):
        "Hulking describes someone or something large, heavy, and awkward-looking. Clumsy describes awkward movement or handling; maladroit is more formal and can mean generally unskilful or tactless.",
    frozenset({"viper", "adder"}):
        "Viper is the broader name for a family of venomous snakes. Adder commonly refers to a particular viper, especially the European adder.",
    frozenset({"chortle", "cackle"}):
        "A chortle is a partly suppressed, chuckling laugh. A cackle is a louder, harsher, often uncontrolled or witch-like laugh.",
    frozenset({"vagrant", "vagabond"}):
        "Both refer to someone without a settled home. Vagrant is more neutral or legal/formal; vagabond more strongly suggests wandering from place to place and can sound literary or romanticised.",
    frozenset({"affliction", "malady"}):
        "An affliction is something that causes suffering or distress, including an illness or hardship. A malady is specifically an illness or disease, often in a somewhat literary register.",
    frozenset({"composed", "poised"}):
        "Composed emphasises calm self-control and lack of agitation. Poised suggests balanced, confident control, often in manner or bearing.",
    frozenset({"trembling", "trepidation"}):
        "Trembling is physical shaking or quivering. Trepidation is a feeling of fear, anxiety, or apprehension; it may cause trembling but is not the movement itself.",
    frozenset({"pang", "twinge"}):
        "A pang is a sudden, sharp burst of physical or emotional pain. A twinge is a brief, localised sharp pain or a momentary feeling, often milder.",
    frozenset({"caress", "fondle"}):
        "To caress is to touch gently and affectionately. To fondle is to touch or handle repeatedly or lingeringly; depending on context it can sound more intimate or sexual.",
    frozenset({"preposterous", "screwy", "ludicrous", "incongruous"}):
        "Preposterous means absurdly unreasonable; screwy is informal for strange or irrational; ludicrous means so ridiculous as to invite laughter; incongruous means out of place or incompatible, without necessarily being ridiculous.",
    frozenset({"stark", "harsh"}):
        "Stark suggests something bare, severe, or sharply contrasted. Harsh suggests something unpleasantly rough, cruel, severe, or grating.",
    frozenset({"dung", "manure"}):
        "Dung is animal faeces. Manure is animal dung used or collected as fertiliser for soil.",
    frozenset({"fop", "dandy"}):
        "A fop is a man excessively preoccupied with clothes and appearance, usually disapprovingly. Dandy can also describe a stylish, well-dressed man and is sometimes more neutral or admiring.",
    frozenset({"blithely", "jauntily"}):
        "Blithely means cheerfully or unconcernedly, sometimes with a sense of ignoring problems. Jauntily describes a lively, confident, stylish, or jaunty manner.",
    frozenset({"pompous", "prissy"}):
        "Pompous describes someone self-important and overly grand in manner. Prissy describes someone excessively prim, proper, or fussy about decorum.",
    frozenset({"succulent", "luscious"}):
        "Succulent emphasises being juicy and moist, especially food or plants. Luscious suggests rich, sweet, or deeply appealing qualities, especially taste, texture, or appearance.",
    frozenset({"verdancy", "verdure"}):
        "Verdure refers to green vegetation or lush greenery. Verdancy is the state or quality of being green, fresh, or flourishing.",
    frozenset({"tentative", "precarious"}):
        "Tentative means provisional, hesitant, or not yet certain. Precarious means unstable, unsafe, or dependent on uncertain conditions.",


    frozenset({"poultry", "paltry"}):
        "Poultry is a noun for domestic birds kept for eggs or meat. Paltry is an adjective meaning disappointingly small, meagre, or insignificant.",
}


def plain_text(value: str) -> str:
    value = html.unescape(value or "")
    value = re.sub(r"<br\s*/?>", " ", value, flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"&nbsp;", " ", value, flags=re.I)
    return " ".join(value.split()).strip()


def normalize_term(value: str) -> str:
    return " ".join(plain_text(value).casefold().replace("’", "'").split())


def example_for_term(term: str, example: str) -> str:
    """Keep only real examples that visibly use the intended headword."""
    value = plain_text(example)
    if not value or value.strip(" .-—–") == "":
        return ""
    target = re.sub(r"\s*\([^)]*\)", "", normalize_term(term)).strip()
    text = normalize_term(value)

    def contains(candidate: str) -> bool:
        pattern = re.escape(candidate).replace(r"\ ", r"\s+")
        return re.search(rf"(?<![a-z]){pattern}(?![a-z])", text) is not None

    if contains(target):
        return value
    words = target.split()
    if not words:
        return ""
    last = words[-1]
    variants = [last + suffix for suffix in ("s", "es", "ed", "d", "ing", "er", "ers", "ly")]
    if last.endswith("d"):
        variants.extend([last + "en", last + last[-1] + "en"])
    if last.endswith("y"):
        variants.append(last[:-1] + "ies")
        variants.append(last[:-1] + "ied")
    if last.endswith("e"):
        variants.append(last[:-1] + "ing")
    if last.endswith("s"):
        variants.append(last[:-1])
    if len(last) > 2 and last[-1] not in "aeiou" and last[-1] == last[-2]:
        variants.extend([last + "ed", last + "ing"])
    elif len(last) > 2 and last[-1] not in "aeiouwxy":
        variants.extend([last + last[-1] + "ed", last + last[-1] + "ing"])
    for variant in variants:
        candidate = " ".join(words[:-1] + [variant])
        if contains(candidate):
            return value
    if len(words) > 1:
        first = words[0]
        first_variants = [first + suffix for suffix in ("s", "es", "ed", "d", "ing")]
        if len(first) > 2 and first[-1] not in "aeiouwxy":
            first_variants.extend([first + first[-1] + "ed", first + first[-1] + "ing"])
        for first_variant in first_variants:
            candidate = " ".join([first_variant] + words[1:])
            if contains(candidate):
                return value
    return ""

@dataclass
class Vocabulary:
    english: str
    polish: str
    definition: str = ""
    part_of_speech: str = ""
    ipa: str = ""
    examples: list[str] = field(default_factory=list)
    tags: set[str] = field(default_factory=set)
    source: str = "primary"


@dataclass
class Comparison:
    terms: list[str]
    definitions: list[str]
    examples: list[str]
    source_group: str
    distinction: str = ""





def comparison_distinction(group_key: tuple[str, ...]) -> str:
    """Use the most specific curated contrast contained in a source group."""
    terms = set(group_key)
    matches = [
        (len(key), distinction)
        for key, distinction in COMPARISON_DISTINCTIONS.items()
        if key.issubset(terms)
    ]
    return max(matches, key=lambda match: match[0])[1] if matches else ""


def british_ipa(term: str) -> str:
    """Generate British English IPA using eSpeak NG when source IPA is absent."""
    try:
        result = subprocess.run(
            ["espeak-ng", "-q", "--ipa=3", "-v", "en-gb", term],
            check=True, capture_output=True, text=True, timeout=10,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        return ""
    return " ".join(result.stdout.split()).strip()


def _pad(row: list[str], length: int = 11) -> list[str]:
    return list(row) + [""] * max(0, length - len(row))


def collect_notes(
    rows: Iterable[list[str]],
    lexical_lookup: Callable[[str], tuple[str, str] | None],
) -> tuple[list[Vocabulary], list[Comparison]]:
    """Convert TSV rows to unique vocabulary notes and synonym-group notes.

    Column layout: Polish, English, example/synonym pairs in columns 3–8,
    tags in column 10, and IPA in column 11 (1-based).
    """
    rows = [_pad(row) for row in rows]
    primary_by_term: dict[str, Vocabulary] = {}
    for row in rows:
        term = plain_text(row[1])
        key = normalize_term(term)
        if not key:
            continue
        raw_example = plain_text(row[2])
        examples = [example_for_term(term, raw_example)] if example_for_term(term, raw_example) else []
        if raw_example and not examples:
            source_tags = set(row[9].split()) | {"source_example_mismatch"}
        else:
            source_tags = set(row[9].split())
        if key in CONFUSABLE_SECONDARIES:
            examples = [
                example for example in examples
                if normalize_term(example) != normalize_term(CONFUSABLE_SECONDARIES[key][0])
            ]
        lexical = lexical_lookup(term)
        definition, pos = lexical if lexical else ("", "")
        pos = SENSE_POS_OVERRIDES.get(key, pos)
        if key not in primary_by_term:
            primary_by_term[key] = Vocabulary(
                english=term,
                polish=plain_text(row[0]),
                definition=definition,
                part_of_speech=pos,
                ipa=plain_text(row[10]),
                examples=examples,
                tags=source_tags,
                source="primary",
            )
        else:
            existing = primary_by_term[key]
            existing.polish = existing.polish or plain_text(row[0])
            existing.definition = existing.definition or definition
            existing.part_of_speech = existing.part_of_speech or pos
            existing.ipa = existing.ipa or plain_text(row[10])
            existing.examples.extend(
                example for example in examples if example not in existing.examples
            )
            existing.tags.update(source_tags)

    notes = dict(primary_by_term)
    comparisons: list[Comparison] = []
    comparison_keys: set[tuple[str, ...]] = set()

    for row in rows:
        base = plain_text(row[1])
        if not base:
            continue
        group_terms = [base]
        base_key = normalize_term(base)
        if base_key in CONFUSABLE_SECONDARIES:
            secondary, polish_gloss = CONFUSABLE_SECONDARIES[base_key]
            secondary_key = normalize_term(secondary)
            lexical = lexical_lookup(secondary)
            definition, pos = lexical if lexical else ("", "")
            pos = SENSE_POS_OVERRIDES.get(secondary_key, pos)
            if secondary_key not in notes:
                notes[secondary_key] = Vocabulary(
                    english=secondary,
                    polish=polish_gloss,
                    definition=definition,
                    part_of_speech=pos,
                    ipa=british_ipa(secondary) or "REVIEW REQUIRED — IPA generation unavailable",
                    examples=[],
                    tags=set(row[9].split()) | {"confusable_word"},
                    source="confusable",
                )
            group_terms.append(secondary)
            # The two terms are related by form or sound, not by meaning.
            unique_terms = list(dict.fromkeys(group_terms))
            group_key = tuple(sorted(normalize_term(term) for term in unique_terms))
            if group_key not in comparison_keys:
                comparison_keys.add(group_key)
                definitions = []
                examples = []
                for term in unique_terms:
                    item = notes[normalize_term(term)]
                    definitions.append(f"{term} ({item.part_of_speech or 'part of speech unknown'}): {item.definition or 'Definition required'}")
                    if item.examples:
                        examples.append(f"{term}: {item.examples[0]}")
                comparisons.append(Comparison(
                    terms=unique_terms, definitions=definitions, examples=examples,
                    source_group=base, distinction=comparison_distinction(group_key),
                ))
            continue

        for synonym_col, example_col in zip(SYNONYM_COLUMNS, EXAMPLE_COLUMNS):
            synonym = plain_text(row[synonym_col])
            if not synonym:
                continue
            key = normalize_term(synonym)
            if not key or key == normalize_term(base):
                continue
            group_terms.append(synonym)
            raw_example = plain_text(row[example_col])
            example = example_for_term(synonym, raw_example)
            example_mismatch = bool(raw_example and not example)
            if key not in notes:
                lexical = lexical_lookup(synonym)
                definition, pos = lexical if lexical else ("", "")
                pos = SENSE_POS_OVERRIDES.get(key, pos)
                notes[key] = Vocabulary(
                    english=synonym,
                    polish=PROMOTED_POLISH.get(key, plain_text(row[0])),
                    definition=definition,
                    part_of_speech=pos,
                    ipa=british_ipa(synonym) or "REVIEW REQUIRED — IPA generation unavailable",
                    examples=[example] if example else [],
                    tags=(set(row[9].split()) | {"synonym_note"} | (set() if key in PROMOTED_POLISH else {"polish_gloss_review"}) | ({"source_example_mismatch"} if example_mismatch else set())),
                    source="synonym",
                )
            else:
                if example_mismatch:
                    notes[key].tags.add("source_example_mismatch")
                if example and example not in notes[key].examples:
                    notes[key].examples.append(example)

        unique_terms = list(dict.fromkeys(group_terms))
        if len(unique_terms) < 2:
            continue
        group_key = tuple(sorted(normalize_term(term) for term in unique_terms))
        if group_key in comparison_keys:
            continue
        comparison_keys.add(group_key)
        definitions = []
        examples = []
        for term in unique_terms:
            item = notes[normalize_term(term)]
            definitions.append(f"{term} ({item.part_of_speech or 'part of speech unknown'}): {item.definition or 'Definition required'}")
            if item.examples:
                examples.append(f"{term}: {item.examples[0]}")
        comparisons.append(Comparison(
            terms=unique_terms,
            definitions=definitions,
            examples=examples,
            source_group=base,
            distinction=comparison_distinction(group_key),
        ))

    return list(notes.values()), comparisons


def comparison_back(comparison: Comparison) -> str:
    """Render a conservative comparison answer without inventing nuance."""
    sections = ["\n".join(comparison.definitions)]
    if comparison.distinction.strip():
        sections.append("Key distinction: " + comparison.distinction.strip())
    if comparison.examples:
        sections.append("Usage:\n" + "\n".join(comparison.examples))
    return "\n\n".join(sections)
