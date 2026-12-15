# End-of-turn hold, text layer (issue #63)

30 callers pause mid-sentence and 20 say a complete sentence, in English, Hinglish and Hindi. Cases are in
`bench/pauses.yaml`, written by an AI assistant before this was measured, and need a person's review.

## Scope and limits

- Text layer only: whether the first part of the sentence looks unfinished. The audio model (Smart Turn) is not measured.
- No real speech and no timing of real callers: a pause is assumed to be longer than the speech model's silence limit.
- The hold is 0.6 s; that is the delay added to every held turn.

## Results

- False cuts, no hold: **100%** of 30 paused sentences answered in halves.
- False cuts, with the hold: **16.7%** (by language: en 2/10, hi 2/10, hinglish 1/10).
- Complete sentences wrongly held: **5.0%** of 20, each costing 600 ms.
- Added delay: 600 ms on a held first part (the caller was pausing anyway), 0 ms on everything else.

Missed pauses (answered in halves):

- [en] my credit card
- [en] I need to turn off
- [hinglish] mujhe FD ka rate
- [hi] मुझे एफडी की ब्याज दर
- [hi] जो कार्ड खो गया था

Complete sentences wrongly held:

- [hinglish] senior citizen FD rate kya hai ek saal ka
