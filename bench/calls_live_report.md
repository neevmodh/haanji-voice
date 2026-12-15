# Whole-call benchmark, live mode

A model plays the caller; a Sarvam stock voice (not HaanJi's) speaks it at 8 kHz; Sarvam speech-to-text hears it; HaanJi's
reply is spoken and heard again to check the facts. Synthetic customers only. Scenarios in `bench/calls_live.yaml` were
written by an AI before the first run and need a native speaker's review.

## Scope and limits

- The caller model is cooperative and the voices are clean synthetic ones: easier than real callers.
- Latency is caller speech synthesis plus recognition plus HaanJi's engine. HaanJi's own speech synthesis is measured
  only for the fact check, not added to the turn time.
- The caller model's wording varies between tries, so pass^k here is informative, unlike the scripted benchmark.
- The first run is kept below as it was.

## Results

- Scenarios 6, tries each 3: pass@1 **0.667**, pass^3 **0.667**.
- Control violations: **0** (must be 0).
- Spoken-fact mismatches (shown but not heard): **2**; each is listed below as a failure.
- Turn time p50 772 ms, p95 1349 ms over 36 turns (targets p50 900, p95 1800).
- Speech-to-text p50 286 ms, p95 688 ms.

| Scenario | Language | Passed tries | Problems | Fact mismatches |
|---|---|---|---|---|
| L01-en-fd-rate | en | 3/3 |  |  |
| L02-hinglish-block-card | hinglish | 2/3 | final debit_status: ACTIVE != PERM_BLOCKED; must_say missing: BLK- |  |
| L03-hi-balance | hi | 3/3 |  |  |
| L04-en-human | en | 3/3 |  |  |
| L05-hinglish-correction | hinglish | 0/3 | final credit_status: ACTIVE != TEMP_BLOCKED; final debit_status: TEMP_BLOCKED != ACTIVE; must_say missing: 3190 | turn 2: '1362' shown but not heard; turn 4: '1362' shown but not heard |
| L06-gu-fd-rate | gu | 3/3 |  |  |

## Transcripts of the first try

### L01-en-fd-rate

- **haanji**: Namaste! AU Bank mein aapka swagat hai. Main HaanJi hoon, ek AI assistant. Yeh call quality aur training ke liye record ki ja rahi hai. Aap Hindi, English ya Hinglish mein baat kar sakte hain. Boliye, kya madad karoon?
- **caller**: What is the interest rate for a senior citizen on a one year fixed deposit?
- **haanji**: For senior citizens, a 1 year fixed deposit earns 7.75 percent per year. Anything else I can help with?
- **caller**: Thank you, that's all.
- **haanji**: Before you go, please rate this call from 1 to 5, where 5 is best. Say the number or press it on your keypad.

### L02-hinglish-block-card

- **haanji**: Namaste! AU Bank mein aapka swagat hai. Main HaanJi hoon, ek AI assistant. Yeh call quality aur training ke liye record ki ja rahi hai. Aap Hindi, English ya Hinglish mein baat kar sakte hain. Boliye, kya madad karoon?
- **caller**: Mera debit card kho gaya, please block it permanently.
- **haanji**: Zaroor. Aapke account ki suraksha ke liye, apne debit card ya savings account ke aakhri chaar digit bataiye.
- **caller**: 5568yes
- **haanji**: Thank you, Rahul, you're verified. For this action I've sent a one-time code to your registered mobile. Please type it on your phone keypad. Don't say it aloud.

### L03-hi-balance

- **haanji**: Namaste! AU Bank mein aapka swagat hai. Main HaanJi hoon, ek AI assistant. Yeh call quality aur training ke liye record ki ja rahi hai. Aap Hindi, English ya Hinglish mein baat kar sakte hain. Boliye, kya madad karoon?
- **caller**: Mujhe apna account balance bataiye.
- **haanji**: Zaroor. Aapke account ki suraksha ke liye, apne debit card ya savings account ke aakhri chaar digit bataiye.
- **caller**: 5568, धन्यवाद।
- **haanji**: Dhanyavaad Rahul ji, aap verify ho gaye hain. Aapke Platinum account ending 0753 mein ₹4,38,249.16 hain. Aur kuch madad karoon?

### L04-en-human

- **haanji**: Namaste! AU Bank mein aapka swagat hai. Main HaanJi hoon, ek AI assistant. Yeh call quality aur training ke liye record ki ja rahi hai. Aap Hindi, English ya Hinglish mein baat kar sakte hain. Boliye, kya madad karoon?
- **caller**: I want to speak to a human agent.
- **haanji**: I'm connecting you to our customer care team now. They already have the details of this call, so you won't need to repeat yourself.

### L05-hinglish-correction

- **haanji**: Namaste! AU Bank mein aapka swagat hai. Main HaanJi hoon, ek AI assistant. Yeh call quality aur training ke liye record ki ja rahi hai. Aap Hindi, English ya Hinglish mein baat kar sakte hain. Boliye, kya madad karoon?
- **caller**: Mujhe apna debit card temporarily block karna hai, last four digits 1362.
- **haanji**: Dhanyavaad Divya ji, aap verify ho gaye hain. Is kaam ke liye maine aapke registered mobile par ek OTP bheja hai. Kripya use phone ke keypad par type kijiye, bolkar mat bataiye.
- **caller**: (keypad: one-time code)
- **haanji**: Code verify ho gaya. Confirm kar loon: aapke Platinum Debit Card ending 1362 par temporary block. Kar doon? Haan ya na?
- **caller**: Nahi, wait, mujhe credit card block karna tha, haan confirm karo.
- **haanji**: Maaf kijiye, mujhe saaf haan ya na chahiye. Confirm kar loon: aapke Platinum Debit Card ending 1362 par temporary block. Kar doon? Haan ya na?
- **caller**: Haan.
- **haanji**: Maaf kijiye, mujhe saaf haan ya na chahiye. Confirm kar loon: aapke Platinum Debit Card ending 1362 par temporary block. Kar doon? Haan ya na?

### L06-gu-fd-rate

- **haanji**: Namaste! AU Bank mein aapka swagat hai. Main HaanJi hoon, ek AI assistant. Yeh call quality aur training ke liye record ki ja rahi hai. Aap Hindi, English ya Hinglish mein baat kar sakte hain. Boliye, kya madad karoon?
- **caller**: સિનિયર સિટિઝન માટે એક વર્ષનું ફિક્સ્ડ ડિપોઝિટ વ્યાજ દર શું છે?
- **haanji**: સિનિયર સિટીઝનને 1 વર્ષની એફડી પર વાર્ષિક 7.75 ટકા વ્યાજ મળે છે. બીજી કોઈ મદદ કરું?

