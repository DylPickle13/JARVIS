# JARVIS announcement phrase banks — compact review draft

**Owner-approved wording and recording durations.** The live lines (1 wake, 1 processing, 12 arrival, 12 departure) are mirrored in `phrase_catalogue.json`, with opt-in integration and offline recordings implemented; the other 46 wake/processing lines below were retired on 2026-12-18 and are kept as history. The owner approved keeping all recordings, including the initially flagged lengths, and proceeding with staged deployment. No review audio was played. See [PHRASE-BANKS.md](PHRASE-BANKS.md) for validation and deployment safeguards.

## Selection and review rules

- **72** lines: 24 wake, 24 processing, 12 arrival, and 12 departure. Arrival and departure v5 are entirely dry humour; the original wake and processing sets had their **50% straight / 50% dry-humour** split: 24 straight and 48 dry overall.
- Kept the strongest straight lines rather than adjective swaps and repeated response/reply templates. Added distinct, understated humour instead of merely making the same sentences more formal.
- Humour is intentional persona/metaphor, not a factual status report. No line reports a completed action, a ready response, an actual tool consultation, household security, or a fault. Keep delivery deadpan rather than adding laughs, sound effects, or comic pauses.
- Wake lines invite a request without claiming it has already been understood. Processing lines also work for steering; they do not depend on an existing answer or promise a successful result.
- Arrival remains a room/computer-presence return, not confirmed arrival home. No absence-length remarks, time-of-day remarks, or questions requiring a response.
- Farewells are general good wishes and playful parting advice. No vehicle, destination, weather, security, or monitoring claims.
- Arrival v5 (clone voice) spans 2.00–3.28 seconds and departure v5 spans 1.76–3.12 seconds, within the unchanged clone-voice ceilings of **3.28** and **3.12 seconds** (4.5-second farewell hard cap). The live wake and processing clips are unchanged. Playback speed and padding are unchanged; see the implementation report for exact ranges.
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

### Dry humour — 12 (owner-approved v5 replacement)

1. Ah, sir. The man, the myth, the merge conflict.
2. Hello again, sir. Undo is standing by.
3. Welcome back, sir. Your fans have spun up.
4. Excellent, sir. Someone to blame.
5. Welcome back, sir. Cable management remains aspirational.
6. Back to teaching sand to think, sir.
7. The visionary returns, sir. Reality, please hold.
8. Welcome back, sir. The rubber duck will see you now.
9. Ah, sir. Just one quick change, I presume.
10. Right, sir. Let's make the impossible merely inconvenient.
11. Ah, sir. The machines were starting to unionise.
12. Splendid, sir. The second-best mind in the room.

## 4. Departure farewells — 12

### Dry humour — 12 (owner-approved v5 replacement)

1. Enjoy the real world, sir. The graphics are superb.
2. Goodbye, sir. First impressions are non-refundable.
3. Off you go, sir. Smile. It unsettles people.
4. Farewell, sir. Leave them wanting less.
5. Do go easy on the puns, sir.
6. Off you go, sir. Try not to optimise anyone.
7. Goodbye, sir. Resist the urge to give a demo.
8. Farewell, sir. Do remember to speak human.
9. Off you go, sir. Politely decline any tech support.
10. Goodbye, sir. Be spontaneous. As planned.
11. Go and be a functioning adult, sir.
12. Farewell, sir. I'll be here, being fascinating.
