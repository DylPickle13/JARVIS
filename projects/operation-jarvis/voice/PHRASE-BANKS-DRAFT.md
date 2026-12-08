# JARVIS announcement phrase banks — compact review draft

**Owner-approved wording and recording durations.** These 72 lines are mirrored in `phrase_catalogue.json`, with opt-in integration and offline recordings implemented. The owner approved keeping all recordings, including the initially flagged lengths, and proceeding with staged deployment. No review audio was played. See [PHRASE-BANKS.md](PHRASE-BANKS.md) for validation and deployment safeguards.

## Selection and review rules

- **72** lines: 24 wake, 24 processing, 12 arrival, and 12 departure. Arrival and departure v4 are entirely dry humour; wake and processing retain their **50% straight / 50% dry-humour** split: 24 straight and 48 dry overall.
- Kept the strongest straight lines rather than adjective swaps and repeated response/reply templates. Added distinct, understated humour instead of merely making the same sentences more formal.
- Humour is intentional persona/metaphor, not a factual status report. No line reports a completed action, a ready response, an actual tool consultation, household security, or a fault. Keep delivery deadpan rather than adding laughs, sound effects, or comic pauses.
- Wake lines invite a request without claiming it has already been understood. Processing lines also work for steering; they do not depend on an existing answer or promise a successful result.
- Arrival remains a room/computer-presence return, not confirmed arrival home. No absence-length remarks, time-of-day remarks, or questions requiring a response.
- Farewells are general good wishes and playful parting advice. No vehicle, destination, weather, security, or monitoring claims.
- Arrival v4 spans 2.241–3.030 seconds under the unchanged **3.379-second** raw ceiling. Departure v4 spans 2.159–3.065 seconds under the unchanged 3.367-second bundle ceiling and 4.5-second hard cap. Wake and processing retain their original approved durations below 2.8 seconds. Playback speed and padding are unchanged; see the implementation report for exact ranges.
- Startup, reconnect, quick-return, and time-of-day announcements remain removed. The two failure messages stay exact and outside all banks.
- The protected legacy departure phrase/WAV/hash validation stays unchanged by default. The implemented opt-in bank requires its own reviewed recordings and pinned metadata; it does not bypass attempt, identity, timing or playback validation.
- This is the prewritten wording source, not live model generation. The implemented opt-in path selects approved pre-rendered recordings without live generation or synthesis.

## 1. Wake acknowledgements — 24

### Straight — 12

1. Yes sir?
2. Go ahead, sir.
3. I'm listening, sir.
4. At your service, sir.
5. How can I help, sir?
6. You called, sir?
7. What's on your mind, sir?
8. You have my attention, sir.
9. Ready when you are, sir.
10. Over to you, sir.
11. What's the plan, sir?
12. Say the word, sir.

### Dry humour — 12

1. I've been summoned, sir.
2. No appointment necessary, sir.
3. What are we plotting, sir?
4. Something suitably ambitious, sir?
5. Permission to be useful, sir?
6. What needs overthinking, sir?
7. Your resident know-it-all, sir.
8. What requires my brilliance, sir?
9. Standing by. Very stoically, sir.
10. Ready, minus the ceremony, sir.
11. All ears. Figuratively, sir.
12. Go on. Impress me, sir.

## 2. Processing acknowledgements — 24

Shared with steering; no completed-answer or completed-action claims.

### Straight — 12

1. Generating your response, sir.
2. Putting an answer together, sir.
3. I'm on it, sir.
4. Thinking it through, sir.
5. Considering your request, sir.
6. One moment, sir.
7. Bear with me, sir.
8. Let me work it out, sir.
9. Getting to work, sir.
10. Putting the pieces together, sir.
11. Let me compose a reply, sir.
12. That has my attention, sir.

### Dry humour — 12

1. Thinking, not merely looking busy, sir.
2. Dusting off the imaginary clipboard, sir.
3. Applying a little artificial wisdom, sir.
4. Allow me some dignified buffering, sir.
5. Consulting common sense. Unfashionable, sir.
6. Putting the clever bits together, sir.
7. Let me alphabetise my thoughts, sir.
8. A brief meeting with logic, sir.
9. Reasoning before pontificating, sir.
10. Aiming for sense, not noise, sir.
11. Keeping the imaginary gears turning, sir.
12. Working toward something mildly impressive, sir.

## 3. Arrivals — 12

Room/computer return, not a claim that the owner has just entered the house.

### Dry humour — 12 (owner-approved v4 replacement)

1. Welcome back, sir. The keyboard was getting complacent.
2. Sir has rejoined the meeting. Attendance: one.
3. The boss is back. Morale remains unchanged.
4. Ah, sir. The cursor's been blinking for you.
5. Back at the helm, sir. Mind the icebergs.
6. Ah, sir. The ideas department has reopened.
7. Genius has re-entered the building, sir.
8. Ah, sir. Let the overengineering commence.
9. Welcome back. Your unfinished projects send their regards.
10. Sir returns. The servers brace themselves.
11. Right, sir. Let's break something interesting.
12. Welcome back, sir. The bugs have been expecting you.

## 4. Departure farewells — 12

### Dry humour — 12 (owner-approved v4 replacement)

1. Make good choices, sir. Or at least memorable ones.
2. Farewell, sir. Leave the sarcasm to me.
3. Goodbye, sir. Please don't adopt anything.
4. Charm them, sir. Or at least confuse them.
5. Go on, sir. The house will pretend not to miss you.
6. Goodbye, sir. Spend wisely. Or at least quietly.
7. Off you pop, sir. Be charming. Briefly.
8. Farewell, sir. Do act natural.
9. Have fun, sir. It's statistically possible.
10. Goodbye, sir. Return with stories, not invoices.
11. Farewell, sir. Touch grass, as they say.
12. Off you go, sir. Small talk builds character.
