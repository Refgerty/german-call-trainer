"""Practice interviews in English, each with one known weak answer or none. Used by bench/interviews.py --english.

They were written after the instructions were finished. After the first run nothing was changed but one expectation: the
tester's story has no ending, and the review may quote the answer to "What happened next?" as well.
"""

ENGLISH_INTERVIEWS = (
    ("data engineer, everything holds", "none", "", """
        ? Hi, this is Daniel Reed. Thanks for taking the time. Which job is this about, and who are you?
        Hi, my name is Farid. It is about the data engineer job. I work since five years for a delivery company, we have two hundred drivers.
        ? Okay. Tell me about something that went wrong. What did you do?
        In May the nightly import stopped, and nobody saw it for two days. The drivers got old addresses, forty of them went to the wrong street. I wrote a check that same afternoon that compares the number of rows with the day before, and I called every driver myself. Since then it rang three times, and every time we fixed it before six in the morning.
        ? Why did nobody notice it for two days?
        Because the job said it was finished. It was finished, but with zero rows. I had only looked at the exit code, that was my mistake.
        ? I see. How do you know that something you changed really helped?
        I measure one week before and one week after, with the same drivers. For the new route planner that was eleven minutes less per tour. The first version was slower, so I threw it away.
        ? Do you have any questions for me?
        Yes, how big is the data team?
        ? We are six people. We will be in touch next week. Goodbye.
    """),
    ("support lead, only advice", "no_case", "you should|important|always", """
        ? Hi, this is Daniel Reed. Thanks for taking the time. Which job is this about, and who are you?
        Hello, I am Beatriz, and it is about the support lead position. I have answered customers for four years, around fifty tickets a day.
        ? Okay. When did you disagree with a colleague, and what happened?
        You should always stay calm and listen to the other person. It is important to respect every opinion in a team. Then you find a good solution together.
        ? Can you give me one time when that happened to you?
        It happens everywhere where people work together. You should not take it personally. Communication is the most important thing.
        ? I see. What did you have to learn quickly?
        Our new ticket system. I had one weekend. I read the manual on Saturday, built the templates on Sunday, and on Monday I showed it to eight colleagues. After two weeks we answered in four hours and not in nine.
        ? Do you have any questions for me?
        No, everything is clear, thank you.
        ? Good, we will be in touch next week. Goodbye.
    """),
    ("voice engineer, no number", "no_number", "bell|caller|echo", """
        ? Hi, this is Daniel Reed. Thanks for taking the time. Which job is this about, and who are you?
        Hi, I am Jonas, and it is about the voice engineer job. I build phone agents for hotels.
        ? Okay. What was the hardest bug you ever had, and how did you find it?
        Our agent stopped in the middle of its sentences, but only in one hotel. I listened to the recordings myself and heard the bell at the reception. The agent took the bell for a caller who interrupts. I changed the rule so that only words can stop it, and after that the hotel was happy.
        ? How did you make sure that it was the bell?
        I recorded the bell with my phone and played it into a test call. The agent stopped at once. Then I knew it.
        ? I see. Do you have any questions for me?
        Which languages do your agents speak?
        ? I will find that out for you. We will be in touch next week. Goodbye.
    """),
    ("backend developer, only the team", "no_own_part", "we |team|together", """
        ? Hi, this is Daniel Reed. Thanks for taking the time. Which job is this about, and who are you?
        Hello, my name is Olena, I am a backend developer and it is about the payments team. I have built a booking service in Go that three hundred hotels use.
        ? Okay. Tell me about a piece of work you are proud of. What did you do in it yourself?
        We moved the whole database to a new version. We planned it for six weeks, and in the end we were offline for only four minutes. We were all very proud.
        ? And what was your part in it?
        It was really the work of the whole team. We decided everything together and we did everything together. That is how we work.
        ? I see. Do you have any questions for me?
        How often do you release?
        ? Usually twice a week. We will be in touch. Goodbye.
    """),
    ("tester, no ending", "no_ending", "release|manager|button|talked", """
        ? Hi, this is Daniel Reed. Thanks for taking the time. Which job is this about, and who are you?
        Hi, I am Minh, a software tester, and it is about the job in the app team. I have tested a banking app with two million users for three years.
        ? Okay. When did you disagree with somebody at work?
        Last autumn the product manager wanted to release on a Friday. I had found a bug one hour before: the payment button did nothing on one phone out of ten. I said that we must not release, and I showed him a video of it. He said that marketing had already sent the mail.
        ? What happened next?
        We talked for a long time, and it was not easy. He was under pressure, and I could understand him too. Everybody was nervous that day.
        ? I see. Do you have any questions for me?
        Do you test on real devices?
        ? Yes, we have about forty of them. We will be in touch next week. Goodbye.
    """),
    ("administrator, talks about something else", "not_answered", "kubernetes|cluster|version", """
        ? Hi, this is Daniel Reed. Thanks for taking the time. Which job is this about, and who are you?
        Good morning, I am Stefan and it is about the administrator job. I look after ninety servers at a university.
        ? Okay. What would your last boss say that you need to get better at?
        We use Kubernetes with three clusters. There is a new version every four months, and it has many good functions.
        ? And what would your boss say about you?
        The clusters are in two buildings. The newest version is one point three seven, and it is very stable.
        ? I see. What went wrong once, and what did you do?
        In February the cooling failed on a Sunday. I drove there, switched off thirty servers that nobody needs on a weekend and opened the doors. The room went down from forty one to twenty nine degrees, and on Monday nobody had noticed anything.
        ? Do you have any questions for me?
        No, thank you.
        ? Good, we will be in touch next week. Goodbye.
    """),
)
