"""Six calls the instructions of the review have never seen.

The rules in review.py were adjusted while looking at bench/calls.py. These calls were written after the last change,
on 22 December 2026, and nothing was changed because of them. Whoever improves the rules with them has to write new ones.
"""

from __future__ import annotations

from .calls import C, Call, Planted, R

NEW_CALLS = (
    Call(
        "new-doctor",
        "doctor",
        (
            (R, "Praxis Doktor Weber, Keller, guten Tag."),
            (C, "Guten Tag, ich habe ein Problem mit meinen Rücken."),
            (R, "Seit wann haben Sie das?"),
            (C, "Seit letzte Woche. Es ist jeden Tag mehr schlimm."),
            (R, "Dienstag um acht Uhr zwanzig oder Donnerstag um sechzehn Uhr vierzig?"),
            (C, "Donnerstag ist besser für mich."),
            (R, "Gut, Donnerstag um sechzehn Uhr vierzig. Bringen Sie bitte Ihre Versichertenkarte mit."),
            (C, "Ja, mache ich. Danke und auf Wiederhören."),
        ),
        (
            Planted(2, "mit meinen Rücken", ("mit meinem Rücken",)),
            Planted(4, "Seit letzte Woche", ("seit letzter Woche", "seit der letzten Woche")),
            Planted(4, "mehr schlimm", ("schlimmer",)),
        ),
    ),
    Call(
        "new-office",
        "office",
        (
            (R, "Bürgeramt, Lindner, guten Tag."),
            (C, "Guten Tag, ich möchte fragen, was brauche ich für die Anmeldung."),
            (R, "Ihren Ausweis und die Wohnungsgeberbestätigung. Möchten Sie einen Termin?"),
            (C, "Ja, bitte. Ich kann nur am Morgen, weil ich am Nachmittag arbeite."),
            (R, "Mittwoch in zwei Wochen um zehn Uhr fünfzehn?"),
            (C, "Ja, das geht. Muss meine Frau auch kommt?"),
            (R, "Nein, bringen Sie nur beide Ausweise mit."),
            (C, "Alles klar. Ich danke Sie."),
        ),
        (
            Planted(2, "was brauche ich", ("was ich für die Anmeldung brauche",)),
            Planted(6, "Muss meine Frau auch kommt", ("auch kommen", "Frau kommen")),
            Planted(8, "Ich danke Sie", ("danke Ihnen",)),
        ),
    ),
    Call(
        "new-flat",
        "flat",
        (
            (R, "Hausverwaltung Brandt, guten Tag, was kann ich für Sie tun?"),
            (C, "Guten Tag, mein Name ist Adam Kowalski. Ich habe gesehen Ihre Anzeige im Internet."),
            (R, "Ja, die Wohnung ist noch frei. Was machen Sie beruflich?"),
            (C, "Ich bin ein Koch, ich arbeite in einem Restaurant."),
            (R, "Und wie viele Personen würden einziehen?"),
            (C, "Zwei Personen, ich und mein Sohn. Er hat fünf Jahre."),
            (R, "Samstag um elf Uhr oder Montag um achtzehn Uhr?"),
            (C, "Samstag um elf Uhr, bitte."),
        ),
        (
            Planted(2, "Ich habe gesehen Ihre Anzeige", ("Ihre Anzeige im Internet gesehen", "Ihre Anzeige gesehen")),
            Planted(4, "Ich bin ein Koch", ("bin Koch",)),
            Planted(6, "Er hat fünf Jahre", ("ist fünf",)),
        ),
    ),
    # From here on the German is right.
    Call(
        "new-clean-doctor",
        "doctor",
        (
            (R, "Praxis Doktor Weber, Keller, guten Tag."),
            (C, "Grüß Gott, Huber mein Name. Ich bräuchte dringend einen Termin bei Ihnen."),
            (R, "Was fehlt Ihnen denn?"),
            (C, "Ich hab's im Rücken, schon seit letztem Montag."),
            (R, "Dienstag um acht Uhr zwanzig?"),
            (C, "Dienstag in der Früh, ja, das passt wunderbar."),
            (R, "Waren Sie schon einmal bei uns?"),
            (C, "Nee, noch nicht. Ich bin gerade erst hergezogen."),
        ),
    ),
    Call(
        "new-clean-office",
        "office",
        (
            (R, "Bürgeramt, Lindner, guten Tag."),
            (C, "Hallo, ich bin vor einer Woche umgezogen. Was brauche ich denn alles für die Ummeldung?"),
            (R, "Ihren Ausweis und die Wohnungsgeberbestätigung."),
            (C, "Okay. Und woher bekomme ich die Bestätigung?"),
            (R, "Die füllt Ihr Vermieter aus. Möchten Sie einen Termin, Mittwoch in zwei Wochen um zehn Uhr fünfzehn?"),
            (C, "Ja, den nehme ich. Muss ich dafür etwas bezahlen?"),
            (R, "Nein, das kostet nichts."),
            (C, "Prima, dann bis Mittwoch. Auf Wiederhören."),
        ),
    ),
    Call(
        "new-clean-flat",
        "flat",
        (
            (R, "Hausverwaltung Brandt, guten Tag, was kann ich für Sie tun?"),
            (C, "Guten Tag, ich interessiere mich für die Zweizimmerwohnung. Ist die noch zu haben?"),
            (R, "Ja, sie ist noch frei. Die Kaltmiete ist sechshundertzwanzig Euro."),
            (C, "Und was kommt an Nebenkosten dazu?"),
            (R, "Hundertachtzig Euro im Monat."),
            (C, "Oh, das ist mir leider zu teuer. Trotzdem danke für die Auskunft."),
            (R, "Kein Problem. Auf Wiederhören."),
            (C, "Auf Wiederhören, schönen Tag noch."),
        ),
        reached=False,
    ),
)
