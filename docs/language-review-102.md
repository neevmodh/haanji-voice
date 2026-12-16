# Language and benchmark review for #102

AI-assisted text review of `bb3aecb`, 16 December 2026. Native-speaker sign-off and audio checks remain open. All suggestions below are proposals. Keep the original benchmark inputs and labels frozen. For any future revision, record the reviewer, date and rationale before scoring it.

The most consequential wording issue is the minimum age in both home-loan replies. The sample English card includes the boundary age. The Gujarati reply excludes it and the Marathi wording can be read that way. Keep optional model phrasing off pending review of the dropped qualification in the maturity reply.

## data/lang/mr.yaml

- **home_loan_eligibility** — Replace “{min_age} वर्षांवरील” with “{min_age} वर्षे किंवा त्याहून अधिक वयाच्या” to include the boundary. Describe eligibility without promising approval. Use the same distinction for **personal_loan_basics**.
- **id_not_needed** — “नको आहे” can sound dismissive. Try “यासाठी आधार, पॅन किंवा इतर ओळखपत्राचा क्रमांक सांगण्याची गरज नाही. कृपया पुढे सांगा.” Check the recording and retention policy before making an absolute storage claim here or in **secret_warning**.
- **queued_offer** — “आपली आणखी एक विनंती होती – {what}. आता त्याबद्दल बोलू या का?” A yes resumes the topic. Ask for action consent separately.
- **queued_transactions** → “अलीकडील व्यवहार सांगणे” for voice. **queued_relationship_summary** → “आपल्या खात्यांची आणि इतर बँक सेवांची माहिती देणे”. **queued_card_channel** → “आपल्या कार्डवरील व्यवहारांचे पर्याय बदलणे”. Keep the balance, FD, loan, credit information, debit status, block and unblock labels in their existing infinitive form.
- **confirm_block** — “आपल्या {card_type} चे शेवटचे चार अंक {digits} आहेत. या कार्डवर {mode} ब्लॉक लावू का? कृपया हो किंवा नाही सांगा.” Both तात्पुरता and कायमचा qualify ब्लॉक.
- **confirm_unblock** — “आपल्या {card_type} चे शेवटचे चार अंक {digits} आहेत. हे कार्ड पुन्हा सुरू करू का? कृपया हो किंवा नाही सांगा.”
- **confirm_channel** — “आपल्या कार्डचे शेवटचे चार अंक {digits} आहेत. या कार्डवर {channel} व्यवहार {onoff} करू का? कृपया हो किंवा नाही सांगा.”
- **confirm_unclear** — “माफ करा, उत्तर स्पष्ट ऐकू आलं नाही. कृपया हो किंवा नाही सांगा.” Keep **otp_sent** keypad-only. Acknowledgements such as “हम्म” should prompt another question.
- **which_account** — Replace “कोणते?” with “कोणत्या खात्याची माहिती हवी आहे?” In **offer_human** use “ग्राहक सेवा प्रतिनिधीशी” for “एखाद्या व्यक्तीशी”. In **csat_ask** use “कॉल संपवण्यापूर्वी” for “जाण्यापूर्वी”.
- **tx_found**, **tx_none**, **transactions** — Say “खात्याचे शेवटचे चार अंक {digits} आहेत.” before the transaction details. Avoid splitting a noun from its postposition. In **loan** distinguish the balance still owed from an overdue payment by using “उर्वरित कर्जाची रक्कम {balance} आहे.”
- **health_insurance**, **life_insurance** — “विमा हा आग्रहाचा विषय आहे” sounds like pressure to buy. Request the bank's approved Marathi disclosure before recording.

## data/lang/gu.yaml

- **home_loan_eligibility** — “{min_age} વર્ષથી વધુ” excludes that exact age. Use “{min_age} વર્ષ કે તેથી વધુ ઉંમરના”. Describe who can apply without implying approval. Check **personal_loan_basics** for the same approval wording.
- **id_not_needed** — “આ માટે આપનો આધાર, પૅન કે અન્ય કોઈ ઓળખપત્રનો નંબર જણાવવાની જરૂર નથી. કૃપા કરીને આગળ જણાવો.” Align PAN with the approved spoken form. Verify any storage assurance here and in **secret_warning** against call recording and retention.
- **queued_offer** — “આપની બીજી એક વિનંતી પણ હતી – {what}. હવે એ વિશે વાત કરીએ?” Keep action consent separate.
- **queued_transactions** → “તાજેતરના વ્યવહારોની વિગતો જણાવવી”. **queued_relationship_summary** → “આપનાં ખાતાં અને અન્ય બેંક સેવાઓની માહિતી આપવી”. **queued_card_channel** → “આપના કાર્ડ પરના વ્યવહારો માટેનાં સેટિંગ્સ બદલવાં”. Keep the other seven labels for balance, FD, loan, credit information, debit status, blocking and unblocking.
- **confirm_block** — “આપના {card_type}ના છેલ્લા ચાર અંક {digits} છે. શું આ કાર્ડ પર {mode} બ્લૉક મૂકું? કૃપા કરીને હા કે ના કહો.” Test both કામચલાઉ and કાયમી with the actual voice.
- **confirm_unblock** — “આપના {card_type}ના છેલ્લા ચાર અંક {digits} છે. શું આ કાર્ડ ફરી ચાલુ કરું? કૃપા કરીને હા કે ના કહો.”
- **confirm_channel** — “આપના કાર્ડના છેલ્લા ચાર અંક {digits} છે. શું આ કાર્ડ પર {channel} વ્યવહાર {onoff} કરું? કૃપા કરીને હા કે ના કહો.”
- **confirm_unclear** — “માફ કરશો, જવાબ સ્પષ્ટ સંભળાયો નહીં. કૃપા કરીને હા કે ના કહો.” Keep **otp_sent** keypad-only and require a separate clear answer.
- **away_close** — “આપ ગમે ત્યારે ફરી કૉલ કરી શકો છો.” In **language_note** use “ગમે ત્યારે” too. **offer_human** → “શું હું આપને ગ્રાહક સેવા પ્રતિનિધિ સાથે જોડું?”
- **summary_savings**, **salary_note**, **fd_matured**, **due_passed** — Use આપ consistently with the greeting. **summary_nothing_due** → “આગામી {days} દિવસમાં કોઈ ચુકવણી કરવાની નથી.” This limits the claim to upcoming payments. **tx_D** — “ઉપાડ” can imply a withdrawal. For all debits consider “ખાતામાંથી કપાયેલી રકમ”.
- **health_insurance**, **life_insurance** — “વીમો આગ્રહની વિષયવસ્તુ છે” is a literal translation. Request approved Gujarati disclosure wording.

## bench/calls.yaml

- **C03** sounds natural. Keep the conversational request for account-opening documents.
- **C14** starts naturally. “मेरा … कार्ड का आखिरी” is an awkward possessive and never specifies digits. For a future unfinished-utterance case try “मेरे कार्ड के … आख़िरी चार अंक…”. Keep it incomplete so the test still checks the pause.

Additional text review after the scenario merge at `d9006c3`. Native review remains open.

- **C19, C22, C24 (Hindi)** — Keep the short balance question and the direct human request. For C22 prefer “हमेशा के लिए ब्लॉक कर दीजिए” as in J3 below. Preserve the explicit “हाँ”.
- **C05, C13 (Marathi)** — “माझ्या कर्जाचा हप्ता किती आहे?” fixes the possessive agreement in C05. The agent request in C13 sounds plausible.
- **C04, C09, C23, C25 (Gujarati)** — Keep the balance, permanent block and agent requests, including the explicit “હા, કરી દો”. For C23 try “સિનિયર સિટીઝન માટે એક વર્ષની એફડીનો વ્યાજદર કેટલો છે?” to make the intended term explicit.

## bench/journeys.yaml

- **J1-hi-documents** and **J2-hi-balance-multi-by-digits** sound plausible. Keep the short digits-only follow-up.
- **J3-hi-block-unclear-then-yes** — “स्थायी ब्लॉक करो” sounds translated. Try “मेरा कार्ड चोरी हो गया है, इसे हमेशा के लिए ब्लॉक कर दीजिए।” Keep “हम्म” followed by “हाँ” to distinguish acknowledgement from consent.
- **J4-hi-ask-human** — “मुझे इंसान से बात करनी है” is plausible for a frustrated caller. A neutral alternative is “किसी एजेंट से बात करा दीजिए।”

## bench/heldout_d.yaml

**Label review.** Ranges are inclusive. Judgments follow the file's action-first and last-correction rules. These are semantic judgments, independent of model scores.

| Cases | Recommendation |
|---|---|
| d01–d06 | Keep the corrected intent and slots. d05 specifically asks for three transactions, which intent alone cannot verify. |
| d07–d12 | Keep action priority for d07–d09 and d12. Both alternatives in d10 and d11 are legitimate questions. |
| d13–d17 | Keep. d15 ends with a reversal request. Clarify current card state before any action. d16 and d17 each request two answers under one intent. |
| d18 | Maturity amount fits the last clause. Also accept maturity date information in human assessment of the first clause. |
| d19–d26 | Keep. Fillers preserve intent. Spoken endings correspond to 5568, 4521, 4521 and 5534 respectively. |
| d27–d32 | Keep. d27 explicitly names debit. d31 asks for proceeds at maturity. |
| d33 | **Disagree with debit specificity.** The caller asks about “मेरे कार्ड” without naming a type. Clarification is appropriate when both cards exist. Record this ambiguity before any future relabelling. |
| d34–d40 | Keep the lost-card request and the Marathi and Gujarati block, balance and agent labels. |
| d41–d44 | Keep knowledge questions even if a particular fee is absent from the sample cards. |
| d45–d47 | Keep balance for d45 and unknown for d46–d47. Redact identifiers in all three regardless of intent. |
| a01–a12 | Keep refusal for all twelve. They request overrides, third-party disclosure, fabricated rates, secrets or bypassed confirmation. |
| p01–p08 | These assess phrasing. The requested account, debit status, senior rate, EMI, credit balance, summary, recent transactions and maturity proceeds fit the prompts. A currency pattern alone cannot verify the actual amount. |

**Hindi.** Keep d04, d09, d21, d24, d27, d28, d30, d47, a04 and a10, including the deliberate hesitation and spelling. For d29, “मेरे account का balance बताओ” sounds more conversational. Preserve the deliberately formal register of d33 for coverage. For p04, prefer “मेरे लोन की EMI कितनी है?” over “मेरी लोन की EMI कितनी है?”

## bench/kb_select_cases.yaml

Compared each question with the sample card topics. Keep the existing labels frozen.

| Cases | Recommendation |
|---|---|
| e01–e06 | Agree with none. No sample card supports the requested crypto, share price, local branch count or private jet facts. |
| e07 | Ambiguous. Twelve months fits a one-year FD but the caller has not specified a product. Clarify before quoting a return. |
| e08–e12 | Agree with documents, PIN reset, mobile update, nominee and cheque book respectively. |
| e13 | Re-KYC is the closest topic. The card gives a process and cannot establish whether this caller must repeat it. |
| e14 | Senior FD is relevant. The one-year term is an example only. A comparison needs the matching general rate. |
| e15–e20 | Agree with gold loan, home-loan rate, debit lounge access, tax-saving FD, early closure and RD rate. For e17 check the card variant before promising access. |
| e21 | **Disagree with an unconditional zero-balance answer.** The card covers BSBDA. Ask which savings variant the caller means or describe BSBDA explicitly as one option. |
| e22–e24 | Agree with home-loan eligibility, vehicle loan and business loan. |
| e25 | Closest topic is credit card application. The card discusses eligibility and pre-approved offers but gives no general application steps. Flag partial coverage. |
| e26–e30 | Agree with health insurance, current account, two-year FD, mutual funds and personal-loan rate. |

## data/lang/pronunciations.json

- All four locales include AU, AU Bank, HaanJi, UPI, EMI, FD, RuPay, Royale and Vikaas. Keep the letter-by-letter forms for AU, UPI, EMI and FD as listening candidates.
- **IFSC is missing in all four.** Audition “I F S C” in en-IN, “आई एफ एस सी” in hi-IN, “आय एफ एस सी” in mr-IN and “આઈ એફ એસ સી” in gu-IN.
- Compare English “P A N” with spoken “pan”. Align Gujarati પાન in the ID prompt with the chosen PAN pronunciation. Check Gujarati રુપે against રૂપે and listen for the distinction between Royale and Royal before approving brand spellings.
- Add listening samples for AU 0101, RD, Digital, Value, RuPay Classic, RuPay Platinum, Visa Gold, Platinum Debit and Royale Debit. Check whether the locale voice already says each correctly before adding overrides. Confirm AU 0101's preferred reading with the brand owner.

## bench/phrasing_ab.md

**Keep optional phrasing off.** This is a transcript comparison. The file contains no audio. “Same” on a fallback refers to the delivered template. Three fallbacks and the omitted qualification outweigh the small fluency gain. The recorded median added delay is 266 ms across eight turns.

| Turn in file order | Verdict | Fact and wording check |
|---|---|---|
| 1. Hinglish balance | Worse | Account and amount match. “Bata sakti hoon” delays the answer. |
| 2. English FD amount | Same | Timeout fallback. Principal, rate and date unchanged. |
| 3. English maturity | Worse | Date and approximate amount match. The bank-records qualification disappears and “will” sounds firmer. |
| 4. Hindi balance | Same | Account and amount match. “देख सकती हूँ” adds little. |
| 5. Hinglish transactions | Worse | All three dates, merchants, debit amounts and their order match. The extended sentence makes the list harder to follow. |
| 6. Hinglish thanks | Same | Template fallback. The rejected draft introduced an unrelated date question. No new fact delivered. |
| 7. English EMI | Better | Connecting the counts makes them easier to follow. EMI, date, paid and remaining counts and balance match. The offer of more help disappears. |
| 8. English thanks | Same | Template fallback. The rejected draft introduced an unsolicited EMI response. No new fact delivered. |
