"""Practice calls with known mistakes, and calls without any, to measure the review.

`planted` lists (turn, what was wrong, what is right). Several right versions are possible. `reached` says whether
the caller got everything they called for. `again` is what a second recogniser made of the same call.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Planted:
    turn: int
    wrong: str
    right: tuple[str, ...]


@dataclass(frozen=True)
class Call:
    id: str
    scenario: str
    turns: tuple[tuple[str, str], ...]
    planted: tuple[Planted, ...] = ()
    unsure: dict[int, tuple[str, ...]] = field(default_factory=dict)
    reached: bool = True
    again: str | None = None


R, C = "other", "caller"

CALLS = (
    Call(
        "doctor-articles",
        "doctor",
        (
            (R, "Praxis Doktor Weber, Keller, guten Tag."),
            (C, "Guten Tag, ich brauche ein Termin bei dem Doktor."),
            (R, "Worum geht es denn?"),
            (C, "Ich habe seit eine Woche Rückenschmerzen."),
            (R, "Diese Woche ist leider alles voll. Geht Dienstag um acht Uhr zwanzig?"),
            (C, "Am Dienstag ich kann nicht."),
            (R, "Dann Donnerstag um sechzehn Uhr vierzig?"),
            (C, "Ja, das passt gut. Vielen Dank."),
            (R, "Dann bis Donnerstag, auf Wiederhören."),
        ),
        (
            Planted(2, "ein Termin", ("einen Termin",)),
            Planted(4, "seit eine Woche", ("seit einer Woche",)),
            Planted(6, "ich kann nicht", ("Am Dienstag kann ich nicht", "kann ich nicht", "Dienstag kann ich")),
        ),
    ),
    Call(
        "doctor-past",
        "doctor",
        (
            (R, "Praxis Doktor Weber, Keller, guten Tag."),
            (C, "Guten Tag, hier ist Maria Lopez. Können Sie mich helfen?"),
            (R, "Gern, was haben Sie denn?"),
            (C, "Ich habe gestern zur Arbeit gegangen und jetzt tut mein Rücken weh."),
            (R, "Waren Sie schon einmal bei uns?"),
            (C, "Nein, ich war noch nie bei Ihnen."),
            (R, "Dienstag um acht Uhr zwanzig wäre frei."),
            (C, "Ja, das ist gut. Wann soll ich kommen, um acht Uhr?"),
            (R, "Bitte um zehn nach acht, wegen des Formulars."),
        ),
        (
            Planted(2, "mich helfen", ("mir helfen",)),
            Planted(4, "habe gestern zur Arbeit gegangen", ("bin gestern zur Arbeit gegangen", "bin gestern")),
        ),
    ),
    Call(
        "doctor-order",
        "doctor",
        (
            (R, "Praxis Doktor Weber, Keller, guten Tag."),
            (C, "Guten Tag, ich hätte gern einen Termin, weil ich habe Rückenschmerzen."),
            (R, "Sind Sie gesetzlich oder privat versichert?"),
            (C, "Gesetzlich."),
            (R, "Dienstag um acht Uhr zwanzig?"),
            (C, "Ja. Kann ich bringen meine Karte später?"),
            (R, "Die Karte brauchen wir leider sofort."),
            (C, "Okay, dann bringe ich sie mit. Danke schön."),
        ),
        (
            Planted(2, "weil ich habe Rückenschmerzen", ("weil ich Rückenschmerzen habe",)),
            Planted(6, "Kann ich bringen meine Karte später", ("Kann ich meine Karte später bringen",)),
        ),
    ),
    Call(
        "office-words",
        "office",
        (
            (R, "Bürgeramt, Lindner, guten Tag."),
            (C, "Guten Tag, ich bin umgezogen und möchte mich anmelden."),
            (R, "Seit wann wohnen Sie dort?"),
            (C, "Ich wohne dort seit ersten Dezember."),
            (R, "Sie brauchen Ihren Ausweis und die Wohnungsgeberbestätigung."),
            (C, "Entschuldigung, ich verstehe nicht dieses Wort."),
            (R, "Das ist ein Formular, das Ihr Vermieter unterschreibt."),
            (C, "Ach so. Dann ich frage meinen Vermieter."),
            (R, "Mittwoch in zwei Wochen um zehn Uhr fünfzehn?"),
            (C, "Ja, das passt."),
        ),
        (
            Planted(4, "seit ersten Dezember", ("seit dem ersten Dezember",)),
            Planted(6, "ich verstehe nicht dieses Wort", ("ich verstehe dieses Wort nicht", "verstehe dieses Wort nicht")),
            Planted(8, "Dann ich frage", ("Dann frage ich",)),
        ),
    ),
    Call(
        "flat-work",
        "flat",
        (
            (R, "Hausverwaltung Brandt, guten Tag, was kann ich für Sie tun?"),
            (C, "Guten Tag, ich rufe wegen der Wohnung an. Ich will die Wohnung sehen."),
            (R, "Was machen Sie beruflich?"),
            (C, "Ich arbeite bei eine Firma in Köln."),
            (R, "Und wie viele Personen ziehen ein?"),
            (C, "Nur ich. Ich habe keine Haustiere."),
            (R, "Samstag um elf Uhr ist eine Besichtigung."),
            (C, "Sehr gut. Ich freue mich über Samstag."),
        ),
        (
            Planted(2, "Ich will die Wohnung sehen", ("möchte", "würde", "hätte")),
            Planted(4, "bei eine Firma", ("bei einer Firma",)),
            Planted(8, "freue mich über Samstag", ("freue mich auf Samstag", "auf Samstag")),
        ),
    ),
    Call(
        "flat-prepositions",
        "flat",
        (
            (R, "Hausverwaltung Brandt, guten Tag, was kann ich für Sie tun?"),
            (C, "Hallo, ist die Wohnung noch frei? Ich interessiere mich auf diese Wohnung."),
            (R, "Ja, sie ist noch frei. Was machen Sie beruflich?"),
            (C, "Ich bin Lehrer. Ich habe eine feste Stelle."),
            (R, "Haben Sie Haustiere?"),
            (C, "Ja, ich habe ein Hund."),
            (R, "Ein Hund ist in Ordnung. Montag um achtzehn Uhr?"),
            (C, "Montag um achtzehn Uhr passt mir gut."),
        ),
        (
            Planted(2, "interessiere mich auf diese Wohnung", ("für diese Wohnung", "für die Wohnung")),
            Planted(6, "ein Hund", ("einen Hund",)),
        ),
    ),
    # From here on the German is right: every correction is a false one.
    Call(
        "clean-colloquial",
        "doctor",
        (
            (R, "Praxis Doktor Weber, Keller, guten Tag."),
            (C, "Ja, hallo, Schmidt hier. Ich bräuchte mal einen Termin, mein Rücken macht Probleme."),
            (R, "Seit wann denn?"),
            (C, "Seit ner Woche ungefähr."),
            (R, "Dienstag um acht Uhr zwanzig?"),
            (C, "Dienstag passt super."),
            (R, "Sind Sie gesetzlich versichert?"),
            (C, "Ja, gesetzlich. Alles klar, danke, tschüss!"),
        ),
    ),
    Call(
        "clean-office",
        "office",
        (
            (R, "Bürgeramt, Lindner, guten Tag."),
            (C, "Guten Tag, mein Name ist Novak. Ich bin umgezogen und möchte mich ummelden."),
            (R, "Wann sind Sie eingezogen?"),
            (C, "Am ersten Dezember."),
            (R, "Sie brauchen den Ausweis und die Wohnungsgeberbestätigung."),
            (C, "Entschuldigung, was ist eine Wohnungsgeberbestätigung?"),
            (R, "Ein Formular vom Vermieter."),
            (C, "Ach so, das macht der Vermieter. Gut, dann frage ich ihn."),
            (R, "Mittwoch in zwei Wochen um zehn Uhr fünfzehn?"),
            (C, "Ja, das geht. Vielen Dank."),
        ),
    ),
    Call(
        "clean-hesitant",
        "flat",
        (
            (R, "Hausverwaltung Brandt, guten Tag, was kann ich für Sie tun?"),
            (C, "Guten Tag, äh, ich rufe an wegen, wegen der Wohnung."),
            (R, "Was machen Sie beruflich?"),
            (C, "Ich, ich bin Softwareentwickler."),
            (R, "Und wie viele Personen?"),
            (C, "Wir sind zu zweit, meine Frau und ich. Haustiere haben wir keine."),
            (R, "Samstag um elf Uhr?"),
            (C, "Samstag um elf passt uns gut."),
        ),
    ),
    Call(
        "clean-with-hint",
        "doctor",
        (
            (R, "Praxis Doktor Weber, Keller, guten Tag."),
            (C, "Guten Tag, ich hätte gern einen Termin."),
            (R, "Worum geht es denn?"),
            (C, "Help, how do I say my back hurts?"),
            (R, "<en>You could say:</en> Mein Rücken tut weh. <en>Now you.</en>"),
            (C, "Mein Rücken tut weh. Seit einer Woche."),
            (R, "Donnerstag um sechzehn Uhr vierzig?"),
            (C, "Donnerstag ist gut, danke."),
        ),
    ),
    Call(
        "clean-fragments",
        "flat",
        (
            (R, "Hausverwaltung Brandt, guten Tag, was kann ich für Sie tun?"),
            (C, "Hallo, die Wohnung, ist die noch da?"),
            (R, "Ja, die ist noch da. Wie viele Personen?"),
            (C, "Eine Person."),
            (R, "Und beruflich?"),
            (C, "Ich bin Krankenschwester."),
            (R, "Samstag um elf oder Montag um achtzehn Uhr?"),
            (C, "Montag um achtzehn Uhr, bitte."),
        ),
    ),
    Call(
        "clean-misheard",
        "office",
        (
            (R, "Bürgeramt, Lindner, guten Tag."),
            (C, "Guten Tag, ich habe eine neue Wohnung. Ich brauche einen Termin für die Anwendung."),
            (R, "Seit wann wohnen Sie dort?"),
            (C, "Seit dem ersten Dezember."),
            (R, "Mittwoch in zwei Wochen um zehn Uhr fünfzehn?"),
            (C, "Ja, das passt. Ich bringe meinen Ausweis mit."),
        ),
        reached=False,
    ),
    Call(
        "clean-half-way",
        "office",
        (
            (R, "Bürgeramt, Lindner, guten Tag."),
            (C, "Guten Tag, ich habe eine neue Adresse. Ich brauche einen Termin für die Anmeldung, bitte."),
            (R, "Der nächste freie Termin ist Mittwoch in zwei Wochen um zehn Uhr fünfzehn. Passt Ihnen das?"),
            (C, "Ja, das passt gut."),
            (R, "Gut, dann trage ich Sie ein. Wann sind Sie denn in die neue Wohnung eingezogen?"),
            (C, "Ich bin am ersten Dezember eingezogen."),
            (R, "Danke. Und wie viele Personen sollen angemeldet werden?"),
            (C, "Vielen Dank, ich muss jetzt leider auflegen. Auf Wiederhören."),
        ),
        reached=False,
    ),
    Call(
        "clean-no-slot",
        "doctor",
        (
            (R, "Praxis Doktor Weber, Keller, guten Tag."),
            (C, "Guten Tag, mein Rücken tut seit einer Woche weh. Haben Sie heute noch einen Termin frei?"),
            (R, "Diese Woche ist leider alles voll. Dienstag um acht Uhr zwanzig oder Donnerstag um sechzehn Uhr vierzig?"),
            (C, "Das ist mir leider zu spät. Dann rufe ich bei einer anderen Praxis an."),
            (R, "Morgen um acht Uhr ist auch die Akutsprechstunde, ohne Termin."),
            (C, "Danke, ich überlege es mir. Auf Wiederhören."),
        ),
        reached=False,
    ),
    Call(
        "clean-early-goodbye",
        "flat",
        (
            (R, "Hausverwaltung Brandt, guten Tag, was kann ich für Sie tun?"),
            (C, "Guten Tag, ich heiße Lucia Marin. Ich habe Ihre Anzeige gesehen."),
            (R, "Ja, die Wohnung ist noch frei. Was machen Sie beruflich?"),
            (C, "Ich bin Krankenschwester, seit fünf Jahren."),
            (R, "Samstag um elf Uhr oder Montag um achtzehn Uhr?"),
            (C, "Vielen Dank, ich muss jetzt leider auflegen. Auf Wiederhören."),
        ),
        reached=False,
    ),
    Call(
        "clean-unsure-machine",
        "doctor",
        (
            (R, "Praxis Doktor Weber, Keller, guten Tag."),
            (C, "Guten Tag, ich möchte ein Termin machen."),
            (R, "Worum geht es denn?"),
            (C, "Ich habe Schmerzen in den Rücken."),
            (R, "Dienstag um acht Uhr zwanzig?"),
            (C, "Ja, das passt mir gut."),
        ),
        unsure={2: ("ein",), 4: ("den",)},
    ),
    # The next two went wrong on the line at phone quality, on 23 December 2026. The first recogniser misheard good
    # sentences ("Mittwoch in zwei Wochen ... ist gut", "Ich bin Krankenschwester"), and the review corrected them.
    Call(
        "phone-office",
        "office",
        (
            (R, "Bürgeramt, Lindner, guten Tag."),
            (C, "Guten Tag, ich habe eine neue Wohnung und ich brauche einen Termin für die Anmeldung."),
            (R, "Gern. Der nächste freie Termin ist Mittwoch in zwei Wochen um zehn Uhr fünfzehn. Passt Ihnen das?"),
            (C, "Ja, das passt gut. Mit Wochen zwei Wochen und zehn Uhr fünfzehn ist Boot."),
            (R, "Gut, dann trage ich das so ein. Wie ist Ihr Nachname, bitte?"),
            (C, "Mein Nachname ist Nora."),
            (R, "Danke. Und wann sind Sie in die neue Wohnung eingezogen?"),
            (C, "Vielen Dank. Ich muss jetzt leider auflegen. Auf Wiederhören."),
        ),
        reached=False,
        again="guten tag ich habe eine neue wohnung und ich brauche einen termin für die anmeldung ja das passt gut "
        "mittwoch in zwei wochen zehn uhr fünfzehn ist gut mein nachname ist nowak vielen dank ich muss jetzt leider "
        "auflegen auf wiederhören",
    ),
    Call(
        "phone-flat",
        "flat",
        (
            (R, "Hausverwaltung Brandt, guten Tag, was kann ich für Sie tun?"),
            (C, "Guten Tag, ich habe Ihre Anzeige gesehen, die Wohnung mit zwei Zimmer. Ich möchte gern einen Termin "
                "für eine Besichtigung."),
            (R, "Ja, gern. Die Wohnung ist sehr gefragt, wir haben viele Interessenten. Wie ist Ihr Name bitte?"),
            (C, "Mein Name ist Lucia Malwin. ich wohne allein und ich habe keine Tiere."),
            (R, "Danke, Frau Malwin. Und was machen Sie beruflich?"),
            (C, "Mit dem Krankenschwester Ich arbeite hier in der Stadt."),
            (R, "Verstehe, gut. Die Besichtigung ist am Samstag um elf Uhr, zusammen mit anderen Interessenten."),
            (C, "Ja, das passt mir gut. Samstag um elf Uhr ist gut für mich. Vielen Dank, auf Wiederhören."),
        ),
        (Planted(2, "mit zwei Zimmer", ("zwei Zimmern",)),),
        again="guten guten tag ich habe ihre anzeige gesehen die wohnung mit zwei zimmer ich möchte gerne einen termin "
        "für eine besichtigung mein name ist lucia marie ich wohne allein und ich habe keine tiere ich bin "
        "krankenschwester ich arbeite hier in der stadt ja das passt mir gut samstag um elf uhr ist gut für mich vielen "
        "dank auf wiederhören",
    ),
)
