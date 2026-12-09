"""Generate unique Roman-style names without materializing the full name pool."""

from random import choice


class Name_Generator:
    """Generate and reserve three-part names for gladiators.

    Names follow the Roman praenomen-nomen-cognomen pattern.  The individual
    pools are deliberately broad rather than perfectly historical: the game is
    Roman fantasy, and variety matters more than restricting every stable to
    the handful of praenomina used by one century of the Republic.
    """

    used_names: list[str] = []

    praenomina = [
        "Aelian", "Aelius", "Agrippa", "Amulius", "Appius", "Aquilus",
        "Arruns", "Aulus", "Caeso", "Cassian", "Decimus", "Drusus",
        "Faustus", "Gaius", "Galen", "Gnaeus", "Herennus", "Hostus",
        "Kaeso", "Laelius", "Lars", "Lucius", "Mamercus", "Manius",
        "Marcus", "Marcellus", "Mettius", "Naevius", "Nero", "Numerius",
        "Octavius", "Opiter", "Paullus", "Postumus", "Proculus", "Publius",
        "Quintus", "Remus", "Salvius", "Secundus", "Septimus", "Sertor",
        "Servius", "Sextus", "Spurius", "Statius", "Tertius", "Tiberius",
        "Titus", "Tullus", "Vibius", "Viggo", "Volesus", "Volero"
    ]

    nomina = [
        "Aburius", "Accius", "Acilianus", "Aebutius", "Aelius", "Aemilius",
        "Afranius", "Albanius", "Albinius", "Alfidius", "Amatius", "Annius",
        "Antistius", "Antonius", "Appuleius", "Aquillius", "Arrius",
        "Asinius", "Ateius", "Atilius", "Atrius", "Aufidius", "Aurelius",
        "Baebius", "Caecilius", "Caelius", "Calidius", "Calpurnius",
        "Cassius", "Cestius", "Cilnius", "Claudius", "Cloelius", "Cluvius",
        "Coelius", "Cominius", "Considius", "Coponius", "Cornelius",
        "Curiatius", "Curius", "Decimius", "Dellius", "Domitius", "Duilius",
        "Duronius", "Equitius", "Fabius", "Fabricius", "Fannius", "Flaminius",
        "Flavius", "Fonteius", "Fulvius", "Furius", "Gabinius", "Galerius",
        "Gavius", "Geganius", "Gellius", "Genucius", "Herennius", "Herminius",
        "Hirtius", "Horatius", "Hortensius", "Hostilius", "Julius", "Junius",
        "Laetorius", "Licinius", "Livius", "Lucilius", "Lucretius", "Lutatius",
        "Maecilius", "Maelius", "Mallius", "Manilius", "Manlius", "Marcius",
        "Marius", "Memmius", "Minucius", "Mucius", "Naevius", "Nasidius",
        "Nautius", "Nonius", "Norbanus", "Numicius", "Numisius", "Octavius",
        "Ogulnius", "Oppius", "Otacilius", "Ovidius", "Papirius", "Petronius",
        "Pinarius", "Plautius", "Pompeius", "Pomponius", "Popillius",
        "Porcius", "Postumius", "Publilius", "Quinctilius", "Quinctius",
        "Rabirius", "Rufrius", "Rutilius", "Sallustius", "Salvidienus",
        "Sempronius", "Septimius", "Sergius", "Servilius", "Sextilius",
        "Sicinius", "Silius", "Sulpicius", "Terentius", "Titinius", "Titius",
        "Tullius", "Valerius", "Varius", "Vatinius", "Vergilius", "Vettius",
        "Vibius", "Vinicius", "Vitellius", "Volcatius", "Volumnius"
    ]

    cognomina = [
        "Aelianus", "Aemilianus", "Afer", "Agricola", "Ahala", "Ahenobarbus",
        "Albinus", "Albus", "Aquila", "Aquilinus", "Arcadius", "Asellio",
        "Avitus", "Balbus", "Barbatus", "Bassus", "Bestia", "Blaesus",
        "Blasio", "Bracchus", "Britannicus", "Brutus", "Burrus", "Caecus",
        "Caepio", "Caesar", "Calenus", "Calvus", "Capito", "Carbo", "Cato",
        "Catulus", "Celer", "Celsus", "Cicero", "Cincinnatus", "Cinna",
        "Corvinus", "Cossus", "Crassus", "Crispinus", "Curio", "Dentatus",
        "Draconis", "Drusus", "Falco", "Faustus", "Felix", "Festus",
        "Figulus", "Firmus", "Flaccus", "Florus", "Fronto", "Gallus",
        "Geminus", "Glabrio", "Gracchus", "Helvius", "Labeo", "Laenas",
        "Laevinus", "Lentulus", "Lepidus", "Libo", "Licinianus", "Longinus",
        "Lucullus", "Lupus", "Macer", "Marcellinus", "Marcellus", "Maro",
        "Maximus", "Merula", "Metellus", "Mocilla", "Murena", "Nasica",
        "Naso", "Nepos", "Niger", "Octavianus", "Paetus", "Pansa", "Paullus",
        "Pictor", "Piso", "Plancus", "Pollio", "Potitus", "Priscus",
        "Procillus", "Pulcher", "Regillus", "Regulus", "Rufinus", "Rufus",
        "Rullus", "Sabinus", "Sacerdos", "Saturninus", "Scaevola", "Scaurus",
        "Seneca", "Severus", "Silanus", "Sisenna", "Spinther", "Strabo",
        "Sulla", "Tacitus", "Thrax", "Torquatus", "Valens", "Valerianus",
        "Varianus", "Varro", "Vespillo", "Vindex", "Vopiscus", "Vulso",
        "Vulpes", "Audax", "Bellator", "Cautus", "Durus", "Feralis",
        "Fidelis", "Fortunatus", "Invictus", "Magnus", "Nocturnus",
        "Peregrinus", "Praeclarus", "Sagax", "Silvanus", "Tenax", "Umbrius",
        "Venator", "Vigilans"
    ]

    # Compatibility aliases for callers which inspected the old two pools.
    first_names = praenomina
    last_names = cognomina

    @classmethod
    def _candidate(cls) -> str:
        return f"{choice(cls.praenomina)} {choice(cls.nomina)} {choice(cls.cognomina)}"

    @classmethod
    def suggest_name(cls) -> str:
        """Choose an unused name without reserving it for a created character."""
        used_names = set(cls.used_names)
        capacity = len(cls.praenomina) * len(cls.nomina) * len(cls.cognomina)
        if len(used_names) >= capacity:
            raise RuntimeError("The gladiator name pool is exhausted.")

        # Rejection sampling is effectively constant-time at game-sized rosters
        # and avoids allocating millions of possible names on every arrival.
        for _ in range(256):
            candidate = cls._candidate()
            if candidate not in used_names:
                return candidate

        # This path matters only if a caller deliberately fills most of the pool.
        for praenomen in cls.praenomina:
            for nomen in cls.nomina:
                for cognomen in cls.cognomina:
                    candidate = f"{praenomen} {nomen} {cognomen}"
                    if candidate not in used_names:
                        return candidate
        raise RuntimeError("The gladiator name pool is exhausted.")

    @classmethod
    def assign_name(cls) -> str:
        """Choose and record an unused name from the full combination pool."""
        name = cls.suggest_name()
        cls.used_names.append(name)
        return name

    @classmethod
    def release_name(cls, name: str) -> None:
        """Return an unrecorded career name to the available pool."""
        cls.used_names = [used for used in cls.used_names if used != name]

    @classmethod
    def reserve_manual_name(cls, name: str) -> str:
        """Reserve a manually entered full Roman name when it uses pool parts."""
        parts = name.split()
        if len(parts) == 3 and all((
            parts[0] in cls.praenomina,
            parts[1] in cls.nomina,
            parts[2] in cls.cognomina,
        )):
            if name not in cls.used_names:
                cls.used_names.append(name)
        return name
