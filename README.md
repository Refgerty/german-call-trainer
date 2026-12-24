# German call trainer

Practise the German phone calls you are afraid of. An AI plays the receptionist, the clerk at the city office, the
property manager or the person who interviews you for a job. After the goodbye you hear what to fix, and only what the
program can prove you said.

A phone call is the hardest part of a new language: no face, no gestures, and somebody at work who has no time.

**[Listen to a whole call](https://refgerty.github.io/german-call-trainer/)** or to
**[a job interview in English](https://refgerty.github.io/german-call-trainer/interview.html)**, with every word, every wait
and what went wrong in it.

## A call

1. You press **Call**. A coach asks in English which call you want: the doctor, the city office, a flat viewing or a
   job interview, in German or in English.
2. It rings. Somebody picks up in German, the way people at work do: friendly, brisk, one question after the other.
   In every call one thing does not go smoothly. The doctor has nothing free this week. The clerk uses a word that
   nobody knows. The flat has many other visitors.
3. You are stuck? Say **help me** or **Hilfe**. You get one sentence you could say, and the call goes on. Ask for it and
   the other side speaks more slowly.
4. After the goodbye the coach reads a short review: one thing that was good and at most three to fix. Then the same
   call again, another one, or the end.

The coach explains in English, the practice is in German. Nothing is recorded, and nothing you say is written to disk.

## The job interview

This call has no goal that you reach. What counts is what you tell, so it works differently.

- You say which job it is. The interviewer picks three of nine topics, and other ones in the next round. One question
  at a time, and never "super" or "spannend".
- They dig. "Man sollte immer testen" is no answer, so they ask for the one case where you did it, for your own part in
  it, for a number, for how it ended.
- They let you think. A silence of two seconds between two sentences does not lose you the turn.
- Afterwards the coach names one answer to practise again: the question, your words, and what was missing. No real case,
  nothing you did yourself, no number, no ending, or an answer to another question. The next round starts with it.

The model only says which answer was the weakest and why. The question comes from the call itself, the words have to be
yours, "there was no number" is dropped if you said one, and the length of an answer is measured. The advice is written
down in the code, one sentence for each of the five gaps.

The same interview comes in English, with another person and another voice. Then only what you tell is reviewed, not your
English.

For an interview of your own, put the job, the person and the topics into a JSON file and set `INTERVIEW_FILE`, or
`INTERVIEW_FILE_EN` for the English one. The fields are in `src/anruf_trainer/interview.py`, and what you leave out is
taken from there.

## Why the review is short

A learner believes the trainer. A correction of something they never said is worse than no correction. So the model
only proposes, and code decides. A correction is read aloud only if all of this is true:

- The quoted words are in the caller's own turn ([quoteguard](https://github.com/Refgerty/quoteguard)), not in what the
  other side said.
- Two different recognisers wrote down these words, and the first one was sure about them.
- The better version sounds different. "Mittwochs" and "mittwochs" are the same on the phone.
- It is short enough to be followed by ear.

If nothing is left, the coach says that it found no mistake it is sure about.

## What was measured

From 22 to 24 December 2026, with synthetic voices and written calls. No learner has used it yet.

The model behind it is DeepSeek V4.1 Flash, for the conversation and for the review. The same code runs with Claude
(`MIND=claude`), but only the review has been measured with it.

**The review** (`bench/run_review.py --runs 4`). Written calls with planted mistakes, and calls in good German. Each one
was reviewed four times.

| | 18 calls the instructions were adjusted to | 6 new calls (`--new`) |
|---|---|---|
| planted mistakes found | 64 of 64 | 36 of 36 |
| calls in good German with a false correction | 0 of 44 | 0 of 12 |
| "Did you get what you called for?" judged right | 72 of 72 | 24 of 24 |
| time until the review is there | 2.5 s median, 8.2 s at most | 2.5 s median, 5.6 s at most |

The right column counts: those calls were written after the last change to the instructions. They are only six, and they
were text. So this says how good the review is when the machine heard everything right. The new calls caught one bug: a
new rule in the code, the same mistake is read only once, threw out 4 of the 36. The rule was repaired and all 36 came
back.

One of more than 300 reviews that evening took 17.9 seconds. After 7 seconds the coach says that it is still reading,
after 15 it gives up and offers another call.

Without the short thinking phase of the model the review was twice as fast, but it corrected good German in 4 of 24
calls. Claude Sonnet 5.6, one run with an earlier version of the instructions: 15 of 15 found, no false correction,
2.1 s median.

**The conversation.** `bench/talk.py` puts the model into 40 moments of a call (stuck, silent, wants to stop, asks for
something else, is in real danger) and checks in code which tool it used, which language it spoke and how long it
talked: 77 of 80 answers as told. Two of the others were one sentence too long, one asked for something it had been told.
First word after 0.4 s median, 0.85 s at most. In `bench/whole.py` a second model
plays the learner: 12 of 12 calls came to a goodbye and a review, and the other side never asked for something the caller
had already said. Before the instructions forbade it, that happened 13 times in 24 calls.

The German of the other side is good, not perfect. Claude Code read 250 of its answers one by one and found one mistake,
"einen Formular". A later run brought a sentence that nobody would say: "Da kann ich mit mehreren Interessenten kommen."

**The interview.** Written interviews with one planted gap or none, each reviewed several times (`bench/interviews.py`):

| | 6 interviews the instructions were adjusted to | 6 new ones (`--new`) |
|---|---|---|
| the right answer and the right gap, or rightly none | 22 of 24 | 21 of 21 |
| planted mistakes in the German found | 16 of 18 | 19 of 22 |
| false corrections | 1 | 0 |

In English, with six interviews nobody tuned anything to (`--english`): 17 of 18. The last review came back empty, with
nothing strong and nothing weak in it. Such a review is now asked for a second time, and then it was 24 of 24. In two
whole interviews at phone quality (`bench/record.py`) the caller waited 2.6 seconds for the next question, 3.4 at most
(median of 21).

What they told and how they said it are read by two requests at the same time. One request for both took 18 seconds for
a long interview, and 25 once (median of 6). Apart, the first half is there after 5.5 seconds and the German after 8, and
by then the first half is still being read aloud.

In `bench/interview.py` a second model plays the applicant for a whole interview. 8 of 8 came to a goodbye, after about
ten questions. One of the first got no review, because 15 seconds were too short for it. Now it may take 35.

The first version corrected good German, "das Problem ist aufgetreten" for "passiert". Now a correction may change
endings, small words and the order, but not bring in another word for the same thing. The price: "ging" for "gehe" counts
as another word too.

Some things only showed on the line:

- After a short first answer the model used a tool that nobody had asked for in 1 of 8 interviews. One of them ended
  the interview after "Ich bin Pavel, Softwareentwickler." Now the interviewer gets a tool only if the caller's words can
  mean it: 0 of 64 moments (`bench/tools.py`). In the phone calls it never happened, 176 moments.
- The interviewer's patience counted from the moment the recogniser was sure, and not from the last word. The longer the
  answer, the later that is. The first repair only worked for the coach: LiveKit 1.8 adds the times of the words to a
  wrong start for everybody who picks up later (`listening.py`). After the same two answers of 35 seconds the caller
  waited 3.6 and 4.0 seconds before, and 2.7 and 3.0 now.
- Once the recogniser wrote down an "Okay." that nobody had said, six seconds after a long answer. So the wait began
  again, and the next question came after 8.7 seconds. Four repeats with the same sound did not bring it back.
- An answer of 10 seconds was measured as 30. The length now comes from the times of the words.
- "Lass dir ruhig Zeit" came while the caller was talking: after a pause in a long answer nobody had noticed that it went
  on. Now silence means that the recogniser has not heard a word for that long.
- "Ich muss jetzt leider auflegen" was named as the weakest answer. A goodbye is no longer part of the interview.
- "Dort war ich allein" arrived as "Bevor ich allein", and the review missed the verb. The second recogniser had heard
  it. Where it heard more words than the first, the word after them now counts as unsure too.

How patient the interviewer is (`bench/pauses.py`, 16 answers with one silence in each):

| waits after the last word | spoke into a silence of 1 to 2 s | of 2.5 s | the caller waits for the next question |
|---|---|---|---|
| 2.5 s | 0 of 12 | 3 of 4 | 2.7 s median |
| 2.8 s | 0 of 12 | 3 of 4 | 3.0 s median |

It is set to 2.5. That feels long, but in a real interview it is somebody taking notes. Whoever is interrupted can just
go on talking, then the interviewer stops.

**What the machine hears** (`bench/ears.py`). Two recognisers by Deepgram listen: Flux runs the conversation, Nova-3 only
confirms. The same synthetic voices with a good microphone, and as they sound on a phone in a quiet room (`--phone 25`:
300 to 3400 Hz, a mobile codec, some noise):

| | microphone | phone |
|---|---|---|
| sentences with a mistake: Flux wrote the mistake down | 24 of 40 | 27 of 40 |
| both wrote it down, so the review can use it | 21 of 40 | 23 of 40 |
| correct sentences: Flux wrote down a word that nobody said | 7 of 68 | 10 of 68 |
| both wrote down the same wrong word | 2 of 68 | 2 of 68 |
| short answers ("Nein.", "Hilfe.", "Um neun.") understood by Flux | 22 of 22 | 22 of 22 |
| English during the German call ("What does that mean?") understood by Flux | 18 of 18 | 12 of 18 |

The lost mistakes came back corrected, mostly endings: "ein Termin" turns into "einen Termin". Wrong word order, wrong
words and most wrong verbs came through. Two of the four wrong words that both wrote down are "gerne" for "gern".

Two things were changed because of the phone sound:

- Told to expect German and English, Flux took "Nein" for "nine" and "Hilfe" for "Yes": 12 of 22 short answers. During
  the German call it now expects German only. The price is the last row of the table. "Help me" gets through.
- "Mittwoch in zwei Wochen" arrived as "Mit Wochen zwei Wochen", and the review corrected the caller for it. That
  happened in two of the first three calls at phone quality. Now Nova-3 listens to the same audio, and what it wrote
  down differently counts as not heard. Both calls are in `bench/calls.py`.

And one thing because of a recording. In the next 19 whole calls the trainer corrected 12 things, and the script said
that the caller had really said all 12. Listening to one of the calls showed that it was 11. The caller had asked "Muss
ich auch ein Formular ausfüllen?", Flux had lost the "Muss" between two turns, and the trainer told the caller to add it.
All the quoted words were in the call, so the script saw nothing wrong. Now a word that only Nova-3 heard makes the words
next to the gap unsure, and `bench/line.py` also counts a correction as wrong if the caller had already said the better
version. Since then: 15 calls at phone quality, 10 corrections, all of real mistakes.

**When is a turn over?** A learner stops in the middle of a sentence to look for a word. The recogniser says how sure
it is that the turn has ended, and the trainer picks the limit:

| Limit | Median wait | Longest wait | Sentences with a 1.2 s pause that were cut off |
|---|---|---|---|
| 0.6 | 0.56 s | 1.62 s | 4 of 4 |
| 0.7 | 0.72 s | 2.70 s | 3 of 4 |
| 0.8 | 1.06 s | 2.94 s | 1 of 4 |

The coach uses 0.6, the other side 0.8. That costs half a second per answer and lets people finish. That is with a
microphone. At phone quality the recogniser is sure sooner: 0.40 s median at 0.8, the longest wait stays at 3 s. Whoever
reads out a number gets more time, see [below](#may-a-new-version-answer-the-phone).

**How long the caller waits** (`bench/line.py`, three calls at the same time, twice, measured at the caller's end from
the last sound of the question to the first sound of the answer): the other side 1.29 s median, 2.46 s at most with a
microphone, 1.24 s and 1.82 s at phone quality, 30 answers each. In the 15 recorded calls, coach included: 1.29 s median,
2.24 s at most, 108 answers. Most of it is the time until the recogniser is sure
that the learner has finished.

**What a call costs.** About 0.1 cents for the model, counted in tokens of text calls at the price of December 2026. On
the line it is a little more, because an answer is sometimes started twice. Speech recognition and voices cost 2.5 to 3.9
cents a minute, half a cent of it for the second recogniser.

## May a new version answer the phone?

A change that sounds good in three test calls can break something in the fourth. So a new version of the ears has to pass
a gate. The question is not how many words are right, but whether the one thing arrives that a call is about.

`bench/patients.py` has 66 sentences that patients say to a practice, each with one such thing: a name, a date of birth, a
phone number, an appointment, a medicine, a yes or no. Four voices say them, that is 264 recordings, and they sound like a
phone in a quiet room. `bench/words.py` lets a version listen, and `bench/gate.py` compares it with the one in use,
recording by recording. These rules were written down before the first comparison, each for a certainty of 95 %:

- at most two more lost names, dates or numbers in a hundred
- at most two more turns in a hundred that are taken as over while the caller still speaks
- the turn is over at most 0.15 s later
- no kind gets clearly worse, even if the total gets better

If the recordings can't settle it, the answer is "not enough evidence", and about how many could.

| change | lost | turn ended too early | turn over after | the gate says |
|---|---|---|---|---|
| none, the same version again | 28.0 → 28.0 % | 11.7 → 11.7 % | 0.70 → 0.70 s | release |
| answers sooner: 0.6 instead of 0.8 | 28.0 → 28.0 % | 11.7 → 20.8 % | 0.71 → 0.37 s | hold |
| waits while a number is not complete | 28.0 → 28.0 % | 11.7 → 2.7 % | 0.70 → 0.73 s | release |
| expects English too | 28.0 → 32.2 % | 11.7 → 11.4 % | 0.70 → 0.71 s | hold |
| Nova-3 in the place of Flux | 28.0 → 17.4 % |  |  | release |
| Nova-3, doctors and medicines as key terms | 28.0 → 13.6 % |  |  | release |
| Nova-3, only the medicines as key terms | 28.0 → 12.5 % |  |  | release |

Nova-3 gets the whole recording at once here. It can't lead a conversation, but it can read a name again before somebody
writes it into the calendar.

What came out of it:

- **The word error rate hides the problem.** 9 % of the words were wrong, and 28 % of the calls lost the thing they
  were about.
- **Sooner is not always better.** The turn was over 0.34 s earlier, and in 55 of 264 recordings the caller was still
  speaking. Before it was 31.
- **Nobody reads out a phone number in one go.** "Null eins sieben eins ... drei neun zwei ...": in the pauses Flux was sure
  that this was all, in 23 of 24 recordings. The other side now remembers what it asked for and waits up to two seconds for
  the next group, until the number is complete (`dictated.py`): 3 of 24. That rule was made on these recordings, so
  here it looks better than it is. On the whole line and with other numbers (`bench/dictate.py`) the other side spoke into
  12 of 13 of them before and into 1 of 13 now, with pauses of 1.2 s. With 0.8 s it was 4 of 16 before and none now. The
  price: who answers something else gets the reply up to two seconds later.
- **Listening for English, too, costs the short answers.** "Ja" came back as "Yeah" and "Nein" as "nine": 11 of 40 were
  lost instead of 1. With a good microphone it was 3, and the gate could not tell that from chance.
- **Test on the line that people use.** With a good microphone Nova-3 lost 19 of 40 phone numbers, over the phone 3. In
  the clean sound it dropped the zero at the beginning, or made one long number out of the groups.
- **A key term can cost somebody their name.** With the doctors and the medicines as key terms Nova-3 got every medicine
  right, the total got better, and the gate released it. But below the verdict it lists what was understood before and is
  not any more. Against Nova-3 without key terms that is three recordings, and in all of them it is Frau Jansen. One of the
  doctors is called Jensen. With the medicines alone she keeps her name. Flux takes hardly any notice of key terms: 16 of
  32 medicines lost instead of 17.

**How often is the gate wrong?** `bench/gate_itself.py` asks it about invented versions whose truth is known, 400 of each. A
version that loses five more in a hundred was never released, and held in 83 %. One that is as good as the old one was
released in 48 %. For the rest it wanted more recordings. With three times as many it is 86 %.

What it can't say: the voices are synthetic and speak clearly, so real callers are harder. Nobody here has an accent, and
names from other languages are read the German way: "Öztürk" was wrong with all four voices in every version of the
table. In a real practice its own calls would take the place of these sentences.

What each version heard is in `bench/runs/`, so you can ask the gate yourself. It needs numpy and nothing else:

```bash
python bench/gate.py bench/runs/today.json bench/runs/english_too.json --line phone
```

The phone numbers in it are the ones that the
[Bundesnetzagentur](https://bundesnetzagentur.de/DE/Fachthemen/Telekommunikation/Nummerierung/DramaNumbers/artikel.html)
keeps free for films.

### Two hear something different? Then ask back

28 % lost is too much for a calendar. But Nova-3 listens during the call anyway, and two recognisers seldom mishear a name
in the same way. Where they wrote down another name, another day or another number, the other side now says that it didn't
quite understand (`doubt.py`). It repeats the day or the number and asks if that is right, and it asks for the spelling of a
name. Once, not in circles.

The same 264 recordings, on three lines (`bench/doubt.py`):

| line | wrong, and nobody noticed | still nobody notices | asks back | of these for nothing |
|---|---|---|---|---|
| phone in a quiet room | 74 | 9 | 78 | 13 |
| phone in the street | 125 | 14 | 130 | 19 |
| good microphone | 63 | 8 | 92 | 37 |

So the price is a question after three of ten answers over the phone. The 9 that are left can't be found this way, because
both wrote down the same: "Hier ist Ilmas" for Yılmaz.

In whole calls (`bench/ask_back.py`, four callers at once, a phone in a quiet room, three rounds) 32 of 98 answers arrived
wrong. The other side asked back 38 times, 7 of them for nothing, and one wrong answer went through. The reply comes hardly
later than before: 1.36 to 1.50 s median, 1.33 s without it. The second recogniser is seldom more than 0.4 s behind the
first one, it gets 0.6 s at most, and the wait ends when the two agree.

### How to say a name so that it arrives

Asking back only helps if the second answer is clearer than the first. So the same four voices said twelve names once more,
in five ways (`bench/second_time.py`):

| the caller | phone in a quiet room | phone in the street |
|---|---|---|
| says the name again: "Nein, Jansen." | 25 of 48 | 18 of 48 |
| spells it: "Jott, A, Enn, Ess, E, Enn" | 17 of 48 | 12 of 48 |
| takes the spelling alphabet: "J wie Julius, A wie Anton ..." | 44 of 48 | 40 of 48 |
| takes their own words: "J wie Jana, A wie Anna ..." | 41 of 48 | 37 of 48 |
| takes the new alphabet with cities: "J wie Jena, A wie Aachen ..." | 37 of 48 | 31 of 48 |

Bare letters are the worst way of all: over a phone B, D, E, G and W sound alike. With a word for each letter most names
arrive, if you believe the word and not the letter. "a wie Richard" is an R (`spelled.py`).

The cities have been the German standard since 2022 (DIN 5009). They did a little worse here, and with 48 names a part of
that can be chance. One weak spot is real: an Ä is "Umlaut Aachen" there, and it was written down as "nord aachen", "laut
aachen" and "ungarn aachen". But an A is "A wie Aachen", so Aachen without a "wie" in front of it can only be an Ä.

Both rounds together: of 48 names 21 were right at once and 41 after asking back. In the street it was 15 and then 36. In
the whole calls above, 23 names were spelled with the alphabet, and 20 of them arrived.

What that changed in the calls:

- For a name the model gets the sentence it has to say, word for word: "Entschuldigung, den Namen habe ich nicht verstanden.
  Können Sie ihn bitte buchstabieren, so wie A wie Anton?" Told in general terms to ask for the spelling, it still offered the
  name that it had misheard.
- Then it waits two seconds after each letter, because nobody knows how long a name is. So the reply to a spelled name comes
  after 3.0 s.
- The second recogniser hears the whole answer again in one piece. While the letters stream, the first one often gets lost.
- A "Nein" in front of a phone number was written down as "neun" in 30 of 80 transcripts. The caller seems to have one digit
  more. After asking back, a nine in front of the zero is a no.

## What it can't do

- It can't hear every mistake. About half of them are lost before the review sees them, mostly wrong endings. The coach
  says "I found no mistake that I am sure about" and not "your German was perfect". It can still praise a sentence
  that had a small mistake in it.
- It judges grammar and words, not pronunciation.
- In an interview it hears whether there is a story, not whether it is true. After one in English it says nothing about
  your English.
- Accents of real learners are not tested. Synthetic voices speak too clearly.
- The learners in all measurements were played by a model or written by hand. Real ones will find other gaps.
- It is made for your own machine. Before you open the line to others, read the end of the next section.

## Run it

You need a [LiveKit](https://docs.livekit.io) server, a Deepgram key and a key for DeepSeek or Claude.

```bash
pip install -e .
export LIVEKIT_URL=... LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=... DEEPGRAM_API_KEY=...
export MIND=deepseek DEEPSEEK_API_KEY=...       # or MIND=claude ANTHROPIC_API_KEY=...
python -m anruf_trainer.server start      # the agent
python -m anruf_trainer.web               # the page, http://localhost:8120
```

What the caller says goes to the model as text. DeepSeek keeps its data in China and may use it for training, so the
page names the service it runs with. Think about that before you let other people call.

The page listens on localhost only. An open line needs a proxy with HTTPS in front of it, and an end to what strangers can
spend: `CALLS_PER_VISITOR=3 CALLS_PER_DAY=40` for the page, `CALL_MINUTES=15` for the agent. Visitors are counted by a
keyed hash of their address, and the key is thrown away every day.

### On a phone number

With [LiveKit SIP](https://docs.livekit.io/sip/) next to the server the same agent answers a real number.

```mermaid
flowchart TD
  phone["A phone: Twilio number,<br>Elastic SIP Trunk,<br>LiveKit SIP"] --> room["One room for each call"]
  page["The page with the button"] --> room
  room --> flux["Flux: the words,<br>and when a turn is over"]
  room --> nova["Nova-3:<br>a second opinion"]
  flux --> model["The model"]
  flux --> checks
  nova --> checks["Checks in code"]
  model -- "proposes corrections" --> checks
  model -- "answers" --> voice["Voices"]
  checks -- "what is proven" --> voice
```

1. Buy a number at Twilio and put it on an Elastic SIP Trunk with the origination address `sip:your-server:5060`. Leave
   recording off there: the coach says that the call is not recorded.
2. `python tools/phone.py open +4921412345678`. Calls to this number get in, from Twilio's addresses only, and each one gets
   a room of its own. `close` takes the number off again.

Callers are counted at the same door as visitors of the page. LiveKit gives the agent a hash and the last four digits of
their number, not the number. Whoever has had their calls for the day is told so, and the line ends.

`python bench/by_phone.py` tries all this without a number: the server rings itself over SIP. One interview from the first
ring to the goodbye: picked up after half a second, the greeting complete from the first word, 1.4 and 1.5 s until the coach
answers, 2.7 to 3.0 s until the interviewer does, who waits on purpose. A real call comes on top of that with its own delay.

### A line for others

`deploy/serve.sh open` starts a second line next to your own, with its own ports and its own copy of the code. You can go
on working on the trainer while other people call. It needs all three limits and a model that answers, or it does not
start. Your own interviews stay out of it. After a crash or a reboot it comes back by itself, and `deploy/serve.sh close`
ends it.

I ran both lines at the same time and rang each of them over SIP. Then I killed the agent of the open one: 12 seconds later
it was up again. What starts from zero after a crash of the page is the count of the calls of that day.

### Without a model

`python bench/fake_model.py` gives fixed answers, and `MIND=claude` with
`ANTHROPIC_BASE_URL=http://127.0.0.1:8123` points the agent to it. Voices, turn taking and the way through a call are
real then, the answers are not.

## Files

| | |
|---|---|
| `src/anruf_trainer/scenarios.py`, `prompts.py` | the three phone calls, and what the voices are told |
| `interview.py`, `interview_review.py` | the job interview in both languages: topics, how they dig, and what may be said about an answer |
| `agents.py` | coach, other side, review: who speaks when and which tool leads where |
| `review.py`, `heard.py`, `judge.py` | the review and the checks it has to pass |
| `second_ear.py`, `doubt.py` | the second recogniser confirms what the first one heard, and where they disagree about a name or a number the other side asks back |
| `listening.py` | when the last word was over, so that the silence after it is counted from there |
| `dictated.py`, `german.py` | waits while somebody reads out a number, and one spelling for numbers, months and times |
| `speech.py`, `voices.py`, `sounds.py`, `tempo.py` | two languages in one answer, no silence before the first word, slower speech |
| `minds.py`, `engines.py`, `server.py`, `web.py`, `page/` | which model, speech services, the agent process, the page with the button |
| `door.py`, `phone.py`, `tools/phone.py` | limits for a line that is open to others, and the way in from a phone number |
| `bench/` | the measurements above, the gate for a new version, and a free stand-in for the model |
| `deploy/` | how it runs on a server: your own line, and one for others |
| `demo/` | the page "Listen to a call" and a short clip, both made from a recording by `bench/record.py` |

Tests: `python tools/cov.py` runs them and shows the coverage.

## How it was built

With Claude Code, which wrote the code and the tests. Every number above comes from a script in `bench/`.
Where the parts come from is in [PROVENANCE.md](PROVENANCE.md).

MIT, see [LICENSE](LICENSE).
