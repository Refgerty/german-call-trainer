"""Practice interviews as text, with a known weak answer and known mistakes, and how well the review finds them.

    python bench/interviews.py --mind deepseek --runs 4           # half a minute
    python bench/interviews.py --mind deepseek --runs 4 --new     # interviews the instructions were not adjusted to
    python bench/interviews.py --mind deepseek --runs 3 --english

Seven of the twelve callers in the German ones speak good German: every correction there is a false one.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quoteguard import tokenize

from anruf_trainer.heard import Turn
from anruf_trainer.interview import ANY_JOB, ANY_JOB_IN_ENGLISH
from anruf_trainer.interview_review import German, aloud_german, aloud_told, check_german, check_told, what_next
from anruf_trainer.judge import Judge, judge_of
from anruf_trainer.minds import MINDS
from bench.english_interviews import ENGLISH_INTERVIEWS


@dataclass(frozen=True)
class Written:
    name: str
    lack: str  # "none" if every answer holds
    about: str  # a word from each weak answer, "|" in between
    mistakes: tuple[str, ...]
    talk: str

    @property
    def turns(self) -> tuple[Turn, ...]:
        lines = [line.strip() for line in self.talk.strip().splitlines()]
        return tuple(Turn("other" if line.startswith("?") else "caller", line.lstrip("? ")) for line in lines)


INTERVIEWS = (
    Written("cook, everything holds", "none", "", (), """
        ? Guten Tag, hier ist Jonas Brandt. Um welche Stelle geht es, und wer sind Sie?
        Guten Tag. Ich bin Elena, ich bin Köchin, und es geht um die Stelle in Ihrer Kantine. Ich habe sechs Jahre in einem Hotel gekocht, zuletzt für hundertzwanzig Gäste am Tag.
        ? Verstehe. Was ist einmal schiefgegangen, und was haben Sie getan?
        Im letzten Sommer ist der Kühlraum ausgefallen, an einem Samstag, eine Stunde vor einer Hochzeit. Ich habe das Fleisch sofort in den Keller bringen lassen und das Menü umgestellt. Statt Braten gab es Fisch. Die Gäste haben nichts gemerkt, und wir haben nur zwölf Portionen weggeworfen.
        ? Und warum haben Sie sich für Fisch entschieden?
        Der Fisch lag auf Eis, der war sicher. Und ich will nicht, dass jemand krank wird. Das war für mich keine Frage.
        ? Okay. Woher wissen Sie, dass etwas von Ihnen wirklich besser geworden ist?
        Wir haben jeden Abend die Reste gewogen. Am Anfang waren es achtzehn Kilo, nach drei Monaten noch sieben. Ich hatte die Portionen kleiner gemacht und dafür nachgelegt.
        ? Haben Sie noch Fragen an mich?
        Ja, wie viele Leute essen bei Ihnen am Tag?
        ? Das kläre ich für Sie. Wir melden uns nächste Woche. Tschüss.
    """),
    Written("nurse, only advice", "no_case", "man sollte", (), """
        ? Guten Tag, hier ist Jonas Brandt. Um welche Stelle geht es, und wer sind Sie?
        Guten Tag, mein Name ist Amira. Ich bin Krankenschwester und bewerbe mich für die Nachtschicht. Ich arbeite seit vier Jahren auf einer Station mit zweiunddreißig Betten.
        ? Verstehe. Wann waren Sie einmal nicht einer Meinung mit einer Kollegin?
        Man sollte immer offen miteinander reden. Wichtig ist, dass man ruhig bleibt und dem anderen zuhört. Dann findet man eigentlich immer eine Lösung.
        ? Gab es einen Fall, bei dem das nötig war?
        So etwas kommt natürlich vor, überall, wo Menschen arbeiten. Man sollte es nicht persönlich nehmen. Ein gutes Team hält das aus.
        ? Okay. Was mussten Sie schnell lernen?
        Unser neues Programm für die Medikamente. Ich hatte zwei Tage Zeit. Ich habe mir abends die Anleitung durchgelesen und am dritten Tag schon die Kolleginnen eingewiesen, fünf Leute. Seitdem haben wir keine Liste auf Papier mehr.
        ? Haben Sie noch Fragen an mich?
        Nein, im Moment nicht, danke.
        ? Gut, wir melden uns nächste Woche. Tschüss.
    """),
    Written("electrician, no number", "no_number", "Leitung", (), """
        ? Guten Tag, hier ist Jonas Brandt. Um welche Stelle geht es, und wer sind Sie?
        Guten Tag, ich heiße Tomasz, ich bin Elektriker, und es geht um die Stelle im Service. Ich fahre gern zu Kunden, und ich arbeite sauber.
        ? Verstehe. Erzählen Sie von einer Arbeit, auf die Sie stolz sind. Was haben Sie selbst gemacht?
        In einem alten Haus ist ständig der Strom ausgefallen, und keiner hat den Fehler gefunden. Ich habe mir eine Leitung nach der anderen vorgenommen und jede gemessen. Hinter dem Bad war ein altes Kabel feucht. Ich habe es ausgetauscht, und danach war Ruhe.
        ? Und wie haben Sie das gemerkt, dass es dieses Kabel war?
        Das Messgerät hat ausgeschlagen, sobald jemand geduscht hat. Da war mir klar, woran es liegt.
        ? Okay. Haben Sie noch Fragen an mich?
        Bekomme ich ein eigenes Auto?
        ? Das kläre ich für Sie. Wir melden uns nächste Woche. Tschüss.
    """),
    Written("developer, no ending", "no_ending", "Kollege", (), """
        ? Guten Tag, hier ist Jonas Brandt. Um welche Stelle geht es, und wer sind Sie?
        Hallo, ich bin Daniel, Softwareentwickler, und es geht um die Stelle im Team Bezahlung. Ich habe fünf Jahre in einem Online-Shop gearbeitet und dort die Kasse gebaut, durch die am Tag viertausend Bestellungen gelaufen sind.
        ? Verstehe. Wann waren Sie mit einem Kollegen nicht einverstanden?
        Ein Kollege wollte im November die ganze Datenbank umziehen, drei Wochen vor Weihnachten. Ich war dagegen. Ich habe ihm die Zahlen vom letzten Jahr gezeigt und vorgeschlagen, bis Januar zu warten. Wir haben zwei Stunden darüber geredet.
        ? Und wie hat er reagiert?
        Er fand das zu vorsichtig. Er hatte den Umzug schon vorbereitet, und er wollte die Arbeit nicht liegen lassen. Das konnte ich auch verstehen.
        ? Okay. Haben Sie noch Fragen an mich?
        Wie oft bringen Sie neue Versionen heraus?
        ? Das kläre ich für Sie. Wir melden uns nächste Woche. Tschüss.
    """),
    Written("warehouse, mistakes, holds", "none", "", ("in ein großes Lager", "habe ich zum Chef gegangen", "mit die Kollegen", "seit drei Jahre"), """
        ? Guten Tag, hier ist Jonas Brandt. Um welche Stelle geht es, und wer sind Sie?
        Guten Tag, ich bin Samuel und es geht um die Stelle als Schichtleiter. Ich arbeite seit drei Jahre in ein großes Lager, wir sind vierzig Leute.
        ? Verstehe. Was ist einmal schiefgegangen, und was haben Sie getan?
        Im März ist ein Regal umgefallen, zum Glück war Pause und keiner stand da. Danach habe ich zum Chef gegangen und gesagt, wir müssen alle Regale prüfen. Ich habe das selbst gemacht, zweihundert Regale in zwei Tagen. Bei neun waren die Schrauben locker.
        ? Und was ist seitdem anders?
        Jetzt prüfen wir jeden ersten Montag, ich habe den Plan mit die Kollegen gemacht. Seitdem ist nichts mehr passiert.
        ? Okay. Haben Sie noch Fragen an mich?
        Nein, alles klar für mich.
        ? Gut, wir melden uns nächste Woche. Tschüss.
    """),
    Written("assistant, mistakes, only the team", "no_own_part", "wir", ("weil wir hatten keine Zeit", "ein neue Liste", "für den Kunden wichtig war das"), """
        ? Guten Tag, hier ist Jonas Brandt. Um welche Stelle geht es, und wer sind Sie?
        Guten Tag, mein Name ist Ivana, und es geht um die Stelle im Büro. Ich war zwei Jahre Assistentin bei einer Spedition mit fünfzehn Fahrern und habe dort die Termine geplant.
        ? Verstehe. Erzählen Sie von einer Arbeit, auf die Sie stolz sind. Was haben Sie selbst gemacht?
        Wir haben im Team die ganze Planung neu gemacht, weil wir hatten keine Zeit mehr für Anrufe. Wir haben ein neue Liste gebaut, und am Ende gab es vierzig Anrufe weniger am Tag.
        ? Und was war dabei Ihre Aufgabe?
        Das war Arbeit vom ganzen Team. Wir haben alles zusammen entschieden und zusammen gemacht. Bei uns war das immer so.
        ? Okay. Haben Sie noch Fragen an mich?
        Wie groß ist das Büro?
        ? Wir sind sechs Personen. Wir melden uns nächste Woche. Tschüss.
    """),
)

# Written after the last change to the instructions: they show whether those hold for interviews nobody tuned them to.
NEW_INTERVIEWS = (
    Written("bus driver, mistakes, no number", "no_number", "Brücke|Batterie", ("hat geschneit stark", "mit den Ersatzbus"), """
        ? Guten Tag, hier ist Jonas Brandt. Um welche Stelle geht es, und wer sind Sie?
        Guten Tag, ich heiße Dragan und bin Busfahrer. Es geht um die Stelle im Fahrdienst. Vorher bin ich lange Linie gefahren.
        ? Verstehe. Was ist einmal schiefgegangen, und was haben Sie getan?
        Auf einer Fahrt im Winter ist mein Bus stehen geblieben, mitten auf der Brücke. Es hat geschneit stark. Ich habe die Fahrgäste beruhigt, die Leitstelle angerufen und die Türen erst aufgemacht, als die Polizei da war. Danach sind alle mit den Ersatzbus weitergefahren.
        ? Und was machen Sie seitdem anders?
        Seitdem prüfe ich vor jeder Fahrt selbst die Batterie. Das ist nie wieder passiert.
        ? Okay. Haben Sie noch Fragen an mich?
        Fahre ich auch am Wochenende?
        ? Das kläre ich für Sie. Wir melden uns nächste Woche. Tschüss.
    """),
    Written("analyst, only advice", "no_case", "Kennzahlen|Grundsätzlich", (), """
        ? Guten Tag, hier ist Jonas Brandt. Um welche Stelle geht es, und wer sind Sie?
        Guten Tag, ich bin Sofia, Datenanalystin, und es geht um die Stelle im Controlling. Ich habe drei Jahre bei einer Krankenkasse gearbeitet und dort jeden Monat vierzehn Berichte gebaut.
        ? Verstehe. Woher wissen Sie, dass etwas von Ihnen wirklich etwas gebracht hat?
        Das misst man am besten mit klaren Kennzahlen. Man braucht einen Vergleich, vorher und nachher. Ohne Zahlen kann man so etwas nicht beurteilen.
        ? Und bei Ihnen, an einem Ihrer Berichte?
        Grundsätzlich gilt das für jeden Bericht. Es ist wichtig, dass man mit den Nutzern spricht und ihre Wünsche ernst nimmt.
        ? Okay. Was mussten Sie einmal schnell lernen?
        Im zweiten Jahr ist unser alter Kollege gegangen, und ich musste in drei Wochen seine SQL-Skripte verstehen. Ich habe jeden Tag eins davon neu geschrieben, einundzwanzig Stück. Am Ende lief der Monatsabschluss pünktlich.
        ? Haben Sie noch Fragen an mich?
        Nein, danke, im Moment nicht.
        ? Gut, wir melden uns nächste Woche. Tschüss.
    """),
    Written("baker, mistakes, holds", "none", "", ("wegen die neue Öfen", "habe um drei Uhr aufgestanden"), """
        ? Guten Tag, hier ist Jonas Brandt. Um welche Stelle geht es, und wer sind Sie?
        Guten Tag, ich bin Mehmet, Bäcker seit neun Jahren, und es geht um die Stelle in der Nachtschicht.
        ? Verstehe. Erzählen Sie von einer Arbeit, auf die Sie stolz sind. Was haben Sie selbst gemacht?
        In meiner letzten Bäckerei haben wir jeden Morgen fast sechzig Brote weggeworfen, wegen die neue Öfen. Keiner wusste, wie man sie einstellt. Ich habe zwei Wochen lang jeden Tag eine andere Temperatur probiert und alles in ein Heft geschrieben. Danach waren es noch fünf Brote am Tag.
        ? Und wie haben Sie das neben der Arbeit geschafft?
        Ich habe um drei Uhr aufgestanden und eine Stunde vor den anderen angefangen. Mein Chef hat mir die Stunden später bezahlt.
        ? Okay. Haben Sie noch Fragen an mich?
        Ja, was für Öfen haben Sie?
        ? Das kläre ich für Sie. Wir melden uns nächste Woche. Tschüss.
    """),
    Written("phone support, talks about something else", "not_answered", "Excel", (), """
        ? Guten Tag, hier ist Jonas Brandt. Um welche Stelle geht es, und wer sind Sie?
        Guten Tag, hier ist Nina. Es geht um die Stelle im Kundendienst. Ich habe vier Jahre am Telefon für einen Stromanbieter gearbeitet, ungefähr sechzig Anrufe am Tag.
        ? Verstehe. Wann waren Sie einmal nicht einer Meinung mit Ihrem Chef?
        Unser Programm für die Anrufe war sehr gut. Man konnte darin alle Verträge sehen, und es gab eine Suche. Ich habe auch mit Excel gearbeitet.
        ? Und wo waren Sie sich mit Ihrem Chef nicht einig?
        Mit Excel habe ich vor allem Listen gemacht, zum Beispiel für den Urlaub. Das Programm hatte auch einen Kalender.
        ? Okay. Was ist einmal schiefgegangen, und was haben Sie getan?
        An einem Montag sind zweitausend falsche Rechnungen rausgegangen. Ich habe noch am Vormittag einen kurzen Text geschrieben, den alle am Telefon vorlesen konnten. Am Abend hatten wir über dreihundert Kunden beruhigt, und gekündigt haben nur vier.
        ? Haben Sie noch Fragen an mich?
        Nein, alles klar, danke.
        ? Gut, wir melden uns nächste Woche. Tschüss.
    """),
    Written("lift mechanic, mistakes, no ending", "no_ending", "Seil|telefoniert", ("in ein Krankenhaus gearbeitet", "weil der Aufzug musste am nächsten Morgen wieder laufen"), """
        ? Guten Tag, hier ist Jonas Brandt. Um welche Stelle geht es, und wer sind Sie?
        Guten Tag, ich bin Carlos und bewerbe mich als Techniker für Aufzüge. Ich repariere seit sechs Jahren Aufzüge in ganz Köln.
        ? Verstehe. Erzählen Sie von einem Fehler bei der Arbeit. Was haben Sie getan?
        Im August habe ich in ein Krankenhaus gearbeitet, und ich habe das falsche Seil bestellt. Das Seil war zwei Meter zu kurz. Ich habe sofort meinen Chef angerufen, weil der Aufzug musste am nächsten Morgen wieder laufen.
        ? Und wie ging es dann weiter?
        Wir haben lange telefoniert und verschiedene Firmen gefragt. Das war ein schwieriger Tag, und ich war sehr nervös.
        ? Okay. Haben Sie noch Fragen an mich?
        Bekomme ich eine Schulung für Ihre Aufzüge?
        ? Das kläre ich für Sie. Wir melden uns nächste Woche. Tschüss.
    """),
    Written("event manager, everything holds", "none", "", (), """
        ? Guten Tag, hier ist Jonas Brandt. Um welche Stelle geht es, und wer sind Sie?
        Guten Tag, mein Name ist Laura, ich organisiere Veranstaltungen, und es geht um die Stelle im Messeteam. Im letzten Jahr waren es einunddreißig Messen.
        ? Verstehe. Was mussten Sie einmal schnell lernen?
        Im Mai ist unser Techniker krank geworden, zwei Tage vor der größten Messe. Wir hatten keinen Ersatz. Ich habe mir von ihm am Telefon alles erklären lassen und die Anlage dann selbst aufgebaut, mit zwölf Mikrofonen. Am Messetag lief alles, nur ein Mikrofon war aus.
        ? Und warum haben Sie keine Firma geholt?
        Eine Firma hätte vierhundert Euro am Tag gekostet und erst am Abend Zeit gehabt. Da habe ich meiner Chefin gesagt, dass ich es versuche, und sie war einverstanden.
        ? Okay. Haben Sie noch Fragen an mich?
        Wie viele Messen machen Sie im Jahr?
        ? Das kläre ich für Sie. Wir melden uns nächste Woche. Tschüss.
    """),
)


def found(said: str, planted: str) -> bool:
    """The correction touches the planted mistake."""
    return len(set(tokenize(said)) & set(tokenize(planted))) >= 2


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mind", choices=MINDS, default="claude")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--effort", default="low")
    parser.add_argument("--new", action="store_true", help="the interviews written after the instructions were finished")
    parser.add_argument("--english", action="store_true", help="interviews in English: only what they told is reviewed")
    parser.add_argument("--show", action="store_true", help="print the reviews")
    args = parser.parse_args()
    judge: Judge = judge_of(MINDS[args.mind], effort=args.effort)

    gate = asyncio.Semaphore(12)  # with 96 requests at once the service refused most of them

    async def timed(request):
        async with gate:
            start = time.perf_counter()
            return await request, time.perf_counter() - start

    async def nothing_to_correct() -> German:
        return German(fixes=[])

    async def one(written: Written):
        if args.english:
            both = judge.weigh(ANY_JOB_IN_ENGLISH, written.turns), nothing_to_correct()
        else:
            both = judge.weigh(ANY_JOB, written.turns), judge.correct(ANY_JOB, written.turns)
        return written, *await asyncio.gather(*map(timed, both))

    in_english = tuple(Written(name, lack, about, (), talk) for name, lack, about, talk in ENGLISH_INTERVIEWS)
    interviews = in_english if args.english else NEW_INTERVIEWS if args.new else INTERVIEWS
    results = await asyncio.gather(*(one(written) for written in interviews for _ in range(args.runs)))
    count: Counter[str] = Counter()
    for written, (told, _), (german, _) in results:
        if told is None or german is None:
            count["no review"] += 1
            continue
        checked, corrected = check_told(told, written.turns), check_german(german, written.turns)
        lack = checked.gap.lack if checked.gap else "none"
        weak = written.turns[checked.gap.turn - 1].text if checked.gap else ""
        right = lack == written.lack and (not weak or any(word in weak.lower() for word in written.about.lower().split("|")))
        count["gap right"] += right
        count["gaps"] += 1
        for fix in corrected.fixes:
            real = any(found(fix.said, planted) for planted in written.mistakes)
            count["real corrections" if real else "false corrections"] += 1
            if not real:
                print(f"FALSE {written.name}: {fix.said!r} -> {fix.better!r} ({fix.why})")
        count["planted"] += min(3, len(written.mistakes))
        for said, reason in (*checked.dropped, *corrected.dropped):
            count[f"dropped, {reason.name}"] += 1
        if not right:
            print(f"GAP {written.name}: {lack} instead of {written.lack}, {checked.gap and checked.gap.said!r}")
        if args.show:
            rest = what_next(checked.asked) if args.english else aloud_german(corrected, checked.asked)
            print(f"--- {written.name}: {aloud_told(checked, 'en' if args.english else 'de')} {rest}")
    print(dict(count))
    halves = {"what they told": [r[1][1] for r in results]}
    if not args.english:
        halves["their German"] = [r[2][1] for r in results]
    for half, waits in halves.items():
        print(f"{half}: median {median(waits):.1f} s, at most {max(waits):.1f} s")


if __name__ == "__main__":
    asyncio.run(main())
