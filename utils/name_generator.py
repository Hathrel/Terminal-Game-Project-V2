"""Generate unique character names from predefined first and last names."""

from random import choice

class Name_Generator:
    """Generate names and track those already assigned."""

    used_names: list[str] = []
    first_names = [
        "Aelianus", "Aelius", "Agrippa", "Amatus", "Appius", "Aquilinus",
        "Aulus", "Balbus", "Beringarius", "Brutus", "Caeso", "Cassian",
        "Cato", "Decimus", "Demetrius", "Drusus", "Faustus", "Felix",
        "Fidelis", "Flavius", "Gaius", "Galen", "Germanus", "Hadrian",
        "Horatius", "Kaeso", "Ladislaus", "Laelius", "Leonius", "Lucan",
        "Lucius", "Magnus", "Manius", "Marcus", "Marcellus", "Maximus",
        "Nero", "Nerva", "Nicostratus", "Octavian", "Otho", "Patricius",
        "Philandrus", "Philocrates", "Primus", "Publius", "Quintus",
        "Remus", "Rufinus", "Sabinus", "Saul", "Secundus", "Septimus",
        "Sextus", "Silvanus", "Sostratus", "Tacitus", "Tertius", "Tiberius",
        "Titus", "Valens", "Varro", "Viggo", "Vitus"
    ]
    last_names = [
        "Aemilianus", "Ahenobarbus", "Albinus", "Aquila", "Aquilinus",
        "Arcadius", "Asellio", "Aurelius", "Avitus", "Balearicus", "Blasio",
        "Bracchus", "Caecus", "Calvus", "Capito", "Cassius", "Celer",
        "Cicero", "Cincinnatus", "Clineas", "Corvinus", "Cossus", "Crassus",
        "Crus", "Decianus", "Dentatus", "Draconis", "Falco", "Felicianus",
        "Flaccus", "Gallus", "Geminus", "Glabrio", "Gracchus", "Helvius",
        "Laevinus", "Lentulus", "Libo", "Longinus", "Lucullus", "Lupus",
        "Marcellinus", "Marcellus", "Maro", "Merula", "Metellus", "Mocilla",
        "Nasica", "Naso", "Nepos", "Niger", "Octavius", "Paetus", "Pictor",
        "Piso", "Plancus", "Potitus", "Priscus", "Procillus", "Regillensis",
        "Rufus", "Rutilus", "Sabinus", "Sacerdos", "Saturninus", "Scaevola",
        "Scaurus", "Seneca", "Severus", "Sisenna", "Spinther", "Strabo",
        "Sulla", "Tacitus", "Thrax", "Torquatus", "Tullius", "Valerian",
        "Varianus", "Varro", "Vespillo", "Vindex", "Vulpes"
    ]

    @staticmethod
    def suggest_name() -> str:
        """Choose an unused name without reserving it for a created character."""
        used_names = set(Name_Generator.used_names)
        available_names = [
            f"{first} {last}"
            for first in Name_Generator.first_names
            for last in Name_Generator.last_names
            if f"{first} {last}" not in used_names
        ]
        if not available_names:
            raise RuntimeError("The gladiator name pool is exhausted.")
        return choice(available_names)

    @staticmethod
    def assign_name() -> str:
        """Choose and record an unused name from the full combination pool."""
        name = Name_Generator.suggest_name()
        Name_Generator.used_names.append(name)
        return name
