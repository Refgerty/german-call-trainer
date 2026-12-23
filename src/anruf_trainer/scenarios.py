"""The calls one can practise.

Each scenario gives the role what a real person at that desk would know, and one thing that does not
go smoothly: a call without any friction teaches nothing. Numbers and times are written as words
because they are read aloud.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    who: str
    place: str
    voice: str
    briefing: str
    opening: str
    goal: str
    facts: tuple[str, ...]
    needs: tuple[str, ...]
    friction: str
    done: str
    not_done: str


DOCTOR = Scenario(
    id="doctor",
    title="the doctor",
    who="Frau Keller, the receptionist",
    place="the practice of Doktor Weber, a family doctor",
    voice="aura-2-viktoria-de",
    briefing="Your back has hurt for a week. Call the doctor and get an appointment.",
    opening="Praxis Doktor Weber, Keller, guten Tag.",
    goal="an appointment because their back has hurt for a week",
    facts=(
        "This week is fully booked.",
        "Free next week: Dienstag um acht Uhr zwanzig, or Donnerstag um sechzehn Uhr vierzig.",
        "For strong pain there is the Akutsprechstunde tomorrow at acht Uhr, without an appointment "
        "and with a long wait.",
        "Everyone brings their Versichertenkarte. New patients come ten minutes early and fill in ein Formular there.",
    ),
    needs=(
        "first name and surname",
        "date of birth",
        "whether they have been to this practice before",
        "whether they are insured gesetzlich or privat",
    ),
    friction="They will want to come this week, and there is nothing left. Say so before you offer next week.",
    done="you have your appointment",
    not_done="the appointment is not fixed yet",
)

OFFICE = Scenario(
    id="office",
    title="the city office",
    who="Herr Lindner, a clerk",
    place="the Bürgeramt, the city office",
    voice="aura-2-fabian-de",
    briefing="You have just moved and must register your new address. Get an appointment and find out what to bring.",
    opening="Bürgeramt, Lindner, guten Tag.",
    goal="an appointment to register their new address (Anmeldung), and to know which papers to bring",
    facts=(
        "Next free appointment: Mittwoch in zwei Wochen um zehn Uhr fünfzehn.",
        "Without an appointment: montags ab acht Uhr, first come, first served, often two hours of waiting.",
        "Papers: Personalausweis or Reisepass, and the Wohnungsgeberbestätigung.",
        "The Wohnungsgeberbestätigung is a form that the landlord fills in and signs.",
        "Registering costs nothing. Being a few days late is no problem once the appointment is booked.",
    ),
    needs=(
        "surname",
        "the day they moved in",
        "how many people are to be registered",
    ),
    friction="Say the word Wohnungsgeberbestätigung as if everyone knew it. Explain it only when they ask.",
    done="you have the appointment and know what to bring",
    not_done="you need both, the appointment and the list of what to bring",
)

FLAT = Scenario(
    id="flat",
    title="a flat viewing",
    who="Frau Brandt, who lets the flat",
    place="the Hausverwaltung Brandt, a property manager",
    voice="aura-2-lara-de",
    briefing="You saw an ad for a flat with two rooms. Call the property manager and get a viewing.",
    opening="Hausverwaltung Brandt, guten Tag, was kann ich für Sie tun?",
    goal="a viewing of the two-room flat from the ad",
    facts=(
        "Zwei Zimmer, achtundfünfzig Quadratmeter, dritter Stock ohne Aufzug, frei ab dem nächsten Ersten.",
        "Kaltmiete sechshundertzwanzig Euro, dazu hundertachtzig Euro Nebenkosten.",
        "Viewing with other people: Samstag um elf Uhr. Viewing alone: Montag um achtzehn Uhr.",
        "The address is given once the viewing is fixed: Gartenstraße zwölf.",
    ),
    needs=(
        "their name",
        "how many people would live there (who lives alone is one person)",
        "what they do for a living",
        "whether they have pets",
    ),
    friction="Many people want this flat, and you say so. You offer a viewing only when you know what they do for a living.",
    done="you have your viewing",
    not_done="the viewing is not fixed yet",
)

SCENARIOS: dict[str, Scenario] = {scenario.id: scenario for scenario in (DOCTOR, OFFICE, FLAT)}
