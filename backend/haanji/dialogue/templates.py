"""Every sentence the agent can say, in English, Hinglish and Hindi.

Numbers, dates, card endings and reference IDs are filled in from system data only.
Sentences are short enough to say in one breath.
"""
from __future__ import annotations

T: dict[str, dict[str, str]] = {
    "greeting": {
        "en": "Namaste! Welcome to AU Bank. I'm HaanJi, your AI assistant. This call is recorded. How can I help?",
        "hinglish": "Namaste ji, AU Bank mein swagat hai. Main HaanJi, AI assistant. Call record ho rahi hai. Boliye, kya madad karoon?",
        "hi": "नमस्ते जी, AU बैंक में स्वागत है। मैं HaanJi, AI असिस्टेंट। कॉल रिकॉर्ड हो रही है। बोलिए, क्या मदद करूँ?",
    },
    "chat_greeting": {          # WhatsApp: the same welcome, and what is true of a chat
        "en": "Namaste! Welcome to AU Bank. I'm HaanJi, your AI assistant. This chat is saved. How can I help?",
        "hinglish": "Namaste ji, AU Bank mein swagat hai. Main HaanJi, AI assistant. Yeh chat save hoti hai. Boliye, kya madad karoon?",
        "hi": "नमस्ते जी, AU बैंक में स्वागत है। मैं HaanJi, AI असिस्टेंट। यह चैट सेव होती है। बोलिए, क्या मदद करूँ?",
    },
    "chat_call_only": {
        "en": "For your safety I can't change a card in this chat. Please call us, and I'll do it on the call.",
        "hinglish": "Aapki suraksha ke liye card mein badlav is chat par nahi hota. Humein call kijiye, main call par kar dungi.",
        "hi": "आपकी सुरक्षा के लिए कार्ड में बदलाव इस चैट पर नहीं होता। हमें कॉल कीजिए, मैं कॉल पर कर दूँगी।",
    },
    "chat_transfer": {
        "en": "I've passed this to our {dept} team. To speak to a person now, please call us.",
        "hinglish": "Maine yeh hamari {dept} team ko bhej diya hai. Abhi kisi se baat karni ho to humein call kijiye.",
        "hi": "मैंने यह हमारी {dept} टीम को भेज दिया है। अभी किसी से बात करनी हो तो हमें कॉल कीजिए।",
    },
    "chat_not_heard": {
        "en": "I couldn't hear that voice note clearly. Please send it again, or type your question.",
        "hinglish": "Voice note saaf sunai nahi diya. Dobara bhejiye, ya sawaal likh dijiye.",
        "hi": "वॉइस नोट साफ़ सुनाई नहीं दिया। दोबारा भेजिए, या सवाल लिख दीजिए।",
    },
    "chat_only_words": {
        "en": "I can read messages and hear voice notes here, but not pictures or files.",
        "hinglish": "Main yahan message aur voice note samajh sakti hoon, photo ya file nahi.",
        "hi": "मैं यहाँ मैसेज और वॉइस नोट समझ सकती हूँ, फ़ोटो या फ़ाइल नहीं।",
    },
    "who_are_you": {
        "en": "I'm HaanJi, AU Bank's AI voice assistant, not a human. I can connect you to a person any time.",
        "hinglish": "Main HaanJi hoon, AU Bank ki AI voice assistant, insaan nahi. Aap chahein to kabhi bhi main aapko kisi insaan se jod sakti hoon.",
        "hi": "मैं HaanJi हूँ, AU बैंक की AI वॉइस सहायक, इंसान नहीं। आप चाहें तो मैं कभी भी आपको किसी इंसान से जोड़ सकती हूँ।",
    },
    "ask_verify": {
        "en": "Sure. Please tell me the last four digits of your debit card or savings account.",
        "hinglish": "Zaroor. Apne debit card ya savings account ke aakhri chaar digit bataiye.",
        "hi": "ज़रूर। अपने डेबिट कार्ड या सेविंग्स खाते के आख़िरी चार अंक बताइए।",
    },
    "verify_ok": {
        "en": "Thank you, {name}.",
        "hinglish": "Shukriya {name} ji.",
        "hi": "शुक्रिया {name} जी।",
    },
    "verify_fail": {
        "en": "Those digits don't match our records. You have {left} attempts left.",
        "hinglish": "Yeh digits hamare record se match nahi hue. Aapke paas {left} aur koshish bachi hain.",
        "hi": "ये अंक हमारे रिकॉर्ड से मेल नहीं खाते। आपके पास {left} और कोशिश बची हैं।",
    },
    "not_registered": {
        "en": "This number isn't registered with us, so I can only help with general information. For account help I'll connect you to our team.",
        "hinglish": "Yeh number hamare paas registered nahi hai, isliye main sirf general jaankari de sakti hoon. Account ke liye main aapko team se jod deti hoon.",
        "hi": "यह नंबर हमारे पास पंजीकृत नहीं है, इसलिए मैं सिर्फ़ सामान्य जानकारी दे सकती हूँ। खाते के लिए मैं आपको टीम से जोड़ देती हूँ।",
    },
    "otp_sent": {
        "en": "I've sent a one-time code to your registered mobile. Please type it on your phone keypad. Don't say it aloud.",
        "hinglish": "Aapke registered mobile par OTP bheja hai. Use keypad par type kijiye, bolkar mat bataiye.",
        "hi": "आपके रजिस्टर्ड मोबाइल पर ओटीपी भेजा है। उसे कीपैड पर टाइप कीजिए, बोलकर मत बताइए।",
    },
    "verify_cant": {
        "en": "No problem. I can still answer general questions, or connect you to our team, who can verify you another way. Shall I connect you?",
        "hinglish": "Koi baat nahi. General sawaal pooch sakte hain, ya main aapko team se jod doon, jo doosre tareeke se verify karegi?",
        "hi": "कोई बात नहीं। सामान्य सवाल पूछ सकते हैं, या मैं आपको टीम से जोड़ दूँ, जो दूसरे तरीके से पहचान करेगी?",
    },
    "verify_why": {
        "en": "It's to make sure it's really you. The last four digits are on the front of your debit card, or in your passbook.",
        "hinglish": "Yeh pakka karne ke liye ki aap hi baat kar rahe hain. Aakhri chaar digit debit card ke saamne, ya passbook mein milenge.",
        "hi": "यह पक्का करने के लिए कि आप ही बात कर रहे हैं। आख़िरी चार अंक डेबिट कार्ड के सामने, या पासबुक में मिलेंगे।",
    },
    "verify_again": {
        "en": "Whenever you're ready, just tell me the last four digits.",
        "hinglish": "Jab tayyar hon, bas aakhri chaar digit bata dijiye.",
        "hi": "जब तैयार हों, बस आख़िरी चार अंक बता दीजिए।",
    },
    "otp_wait": {
        "en": "The code comes by text message, in up to a minute. Type the six digits on your keypad, or say send it again.",
        "hinglish": "Code SMS se aa raha hai. Chhe digit keypad par type kijiye, ya boliye dobara bhejo.",
        "hi": "कोड SMS से आ रहा है। छह अंक कीपैड पर टाइप कीजिए, या बोलिए दोबारा भेजो।",
    },
    "otp_resent": {
        "en": "I've sent you a new code. Please type it on your phone keypad.",
        "hinglish": "Maine aapko naya code bhej diya hai. Kripya use phone ke keypad par type kijiye.",
        "hi": "मैंने आपको नया कोड भेज दिया है। कृपया उसे फ़ोन के कीपैड पर टाइप कीजिए।",
    },
    "otp_ok": {
        "en": "Code verified.",
        "hinglish": "Code verify ho gaya.",
        "hi": "कोड सत्यापित हो गया।",
    },
    "otp_fail": {
        "en": "That code didn't match. {left} attempts left. Please type it again on the keypad.",
        "hinglish": "Code match nahi hua. {left} koshish bachi hain. Kripya keypad par dobara type kijiye.",
        "hi": "कोड मेल नहीं खाया। {left} कोशिश बची हैं। कृपया कीपैड पर दोबारा टाइप कीजिए।",
    },
    "secret_warning": {
        "en": "Please never say your OTP, PIN or CVV aloud, not even to me. I've not stored it.",
        "hinglish": "Kripya apna OTP, PIN ya CVV kabhi bolkar mat bataiye, mujhe bhi nahi. Maine use save nahi kiya hai.",
        "hi": "कृपया अपना ओटीपी, पिन या सीवीवी कभी बोलकर मत बताइए, मुझे भी नहीं। मैंने उसे सेव नहीं किया है।",
    },
    "id_not_needed": {
        "en": "I don't need your Aadhaar, PAN or any ID number, and I haven't stored it. Please carry on.",
        "hinglish": "Mujhe aapka Aadhaar, PAN ya koi bhi ID number nahi chahiye, aur maine use save nahi kiya hai. Kripya aage bataiye.",
        "hi": "मुझे आपका आधार, पैन या कोई भी आईडी नंबर नहीं चाहिए, और मैंने उसे सेव नहीं किया है। कृपया आगे बताइए।",
    },
    "queued_offer": {
        "en": "You also asked me to {what}. Shall I do that next?",
        "hinglish": "Aapne yeh bhi kaha tha: {what}. Kya main woh ab karoon?",
        "hi": "आपने यह भी कहा था: {what}। क्या मैं वह अब करूँ?",
    },
    "locked": {
        "en": "For your security I can't continue verification on this call. Let me connect you to our team.",
        "hinglish": "Aapki suraksha ke liye main is call par verification aage nahi badha sakti. Main aapko hamari team se jod rahi hoon.",
        "hi": "आपकी सुरक्षा के लिए मैं इस कॉल पर सत्यापन आगे नहीं बढ़ा सकती। मैं आपको हमारी टीम से जोड़ रही हूँ।",
    },
    # ---- clarifications
    "only_account": {
        "en": "You have one savings account, {options}. Is that the one?",
        "hinglish": "Aapka ek hi savings account hai, {options}. Kya wahi chahiye?",
        "hi": "आपका एक ही सेविंग्स खाता है, {options}। क्या वही चाहिए?",
    },
    "cards_held": {
        "en": "On your record I can see: {options}. If you want one blocked, tell me which.",
        "hinglish": "Aapke record mein yeh dikh raha hai: {options}. Block karna ho to bataiye kaunsa.",
        "hi": "आपके रिकॉर्ड में यह दिख रहा है: {options}। ब्लॉक करना हो तो बताइए कौन सा।",
    },
    "rate_by_profile": {
        "en": "It isn't the same for everyone. A loan's actual rate depends on your profile. An FD's rate depends on how long you keep it, and senior citizens get a little more.",
        "hinglish": "Sabke liye ek jaisa nahi hota. Loan ka asli rate aapki profile par depend karta hai. FD ka rate samay par depend karta hai, aur senior citizens ko thoda zyada milta hai.",
        "hi": "यह सबके लिए एक जैसा नहीं होता। लोन की असली दर आपकी प्रोफ़ाइल पर निर्भर करती है। एफडी की दर समय पर निर्भर करती है, और वरिष्ठ नागरिकों को थोड़ा ज़्यादा मिलता है।",
    },
    "loan_paid_left": {
        "en": "You've paid {paid} EMIs on your {loan_type}, and {left} are left.",
        "hinglish": "Aapke {loan_type} ki {paid} EMI bhar chuke hain, aur {left} baaki hain.",
        "hi": "आपके {loan_type} की {paid} ईएमआई भर चुके हैं, और {left} बाकी हैं।",
    },
    "which_account_again": {
        "en": "Please say just the last four digits: {a} or {b}?",
        "hinglish": "Sirf aakhri chaar digit boliye: {a} ya {b}?",
        "hi": "सिर्फ़ आख़िरी चार अंक बोलिए: {a} या {b}?",
    },
    "which_account": {
        "en": "You have {n} savings accounts: {options}. Which one?",
        "hinglish": "Aapke {n} savings account hain: {options}. Kaunsa wala?",
        "hi": "आपके {n} सेविंग्स खाते हैं: {options}। कौन सा?",
    },
    "which_card": {
        "en": "Which card: {options}?",
        "hinglish": "Kaunsa card: {options}?",
        "hi": "कौन सा कार्ड: {options}?",
    },
    "which_mode": {
        "en": "Should I block the {card} card ending {digits} temporarily, so you can unblock it later, or permanently?",
        "hinglish": "{card} card ending {digits} ko temporary block karoon, jise baad mein khol sakte hain, ya permanent?",
        "hi": "{card} कार्ड जिसके आख़िरी अंक {digits} हैं, उसे अस्थायी रूप से ब्लॉक करूँ, जिसे बाद में खोल सकते हैं, या स्थायी रूप से?",
    },
    "which_channel": {
        "en": "Which one: online, shop (POS) or ATM transactions?",
        "hinglish": "Kaunsa: online, dukaan (POS) ya ATM transactions?",
        "hi": "कौन सा: ऑनलाइन, दुकान (POS) या एटीएम लेनदेन?",
    },
    "which_onoff": {
        "en": "Do you want {channel} transactions turned on or off?",
        "hinglish": "{channel} transactions chalu karne hain ya band?",
        "hi": "{channel} लेनदेन चालू करने हैं या बंद?",
    },
    # ---- confirmations
    "confirm_block": {
        "en": "Just to confirm: {mode} block on your {card_type} ending {digits}. Shall I go ahead? Yes or no?",
        "hinglish": "Confirm kar loon: aapke {card_type} ending {digits} par {mode} block. Kar doon? Haan ya na?",
        "hi": "पुष्टि कर लूँ: आपके {card_type}, आख़िरी अंक {digits}, पर {mode} ब्लॉक। कर दूँ? हाँ या ना?",
    },
    "confirm_unblock": {
        "en": "Just to confirm: unblock your {card_type} ending {digits}. Shall I go ahead?",
        "hinglish": "Confirm kar loon: aapka {card_type} ending {digits} unblock karna hai. Kar doon?",
        "hi": "पुष्टि कर लूँ: आपका {card_type}, आख़िरी अंक {digits}, अनब्लॉक करना है। कर दूँ?",
    },
    "confirm_channel": {
        "en": "Just to confirm: turn {onoff} {channel} transactions on your card ending {digits}. Shall I go ahead?",
        "hinglish": "Confirm kar loon: card ending {digits} par {channel} transactions {onoff} karne hain. Kar doon?",
        "hi": "पुष्टि कर लूँ: कार्ड (आख़िरी अंक {digits}) पर {channel} लेनदेन {onoff} करने हैं। कर दूँ?",
    },
    "confirm_unclear": {
        "en": "Sorry, I need a clear yes or no.",
        "hinglish": "Maaf kijiye, mujhe saaf haan ya na chahiye.",
        "hi": "माफ़ कीजिए, मुझे साफ़ हाँ या ना चाहिए।",
    },
    # ---- outcomes (filled only from the system result)
    "done_block": {
        "en": "Done. Your card ending {digits} is now {status_word}. Reference number {ref}. A replacement can be requested from the app or branch.",
        "hinglish": "Ho gaya. Aapka card ending {digits} ab {status_word} hai. Reference number {ref}. Naya card app ya branch se mangwa sakte hain.",
        "hi": "हो गया। आपका कार्ड (आख़िरी अंक {digits}) अब {status_word} है। रेफ़रेंस नंबर {ref}। नया कार्ड ऐप या ब्रांच से मँगवा सकते हैं।",
    },
    "done_unblock": {
        "en": "Done. Your card ending {digits} is active again. Reference number {ref}.",
        "hinglish": "Ho gaya. Aapka card ending {digits} phir se chalu hai. Reference number {ref}.",
        "hi": "हो गया। आपका कार्ड (आख़िरी अंक {digits}) फिर से चालू है। रेफ़रेंस नंबर {ref}।",
    },
    "done_channel": {
        "en": "Done. On your card ending {digits}, {channel} transactions are now {onoff}. Reference number {ref}.",
        "hinglish": "Ho gaya. Card ending {digits} par {channel} transactions ab {onoff} hain. Reference number {ref}.",
        "hi": "हो गया। कार्ड (आख़िरी अंक {digits}) पर {channel} लेनदेन अब {onoff} हैं। रेफ़रेंस नंबर {ref}।",
    },
    "action_failed": {
        "en": "I'm sorry, the system couldn't complete this right now, so nothing has changed. Let me connect you to our team to finish it.",
        "hinglish": "Maaf kijiye, system abhi yeh kaam poora nahi kar paaya, isliye kuch nahi badla. Main aapko team se jod rahi hoon taaki yeh ho jaaye.",
        "hi": "माफ़ कीजिए, सिस्टम अभी यह काम पूरा नहीं कर पाया, इसलिए कुछ नहीं बदला। मैं आपको टीम से जोड़ रही हूँ ताकि यह हो जाए।",
    },
    "action_refused": {
        "en": "That can't be done right now: {reason}.",
        "hinglish": "Yeh abhi nahi ho sakta: {reason}.",
        "hi": "यह अभी नहीं हो सकता: {reason}।",
    },
    "fd_estimate": {
        "en": "Your fixed deposit is {amount} at {rate} percent. If that keeps earning from today, you'd receive about {total} on {date}. This is an estimate; the app or your branch will show the exact amount.",
        "hinglish": "Aapka FD {amount} ka hai, {rate} percent par. Aaj se isi par byaj jodein to {date} ko lagbhag {total} milenge. Yeh andaaza hai, yaani estimate; sahi amount app ya branch mein dikhega.",
        "hi": "आपकी एफडी {amount} की है, {rate} प्रतिशत पर। आज से इसी पर ब्याज जोड़ें तो {date} को लगभग {total} मिलेंगे। यह अनुमान है; सही राशि ऐप या शाखा में दिखेगी।",
    },
    "bereavement": {
        "en": "I'm very sorry for your loss. Our team will help you with the account and tell you which papers are needed. I can't open the account on this call. Shall I connect you to them?",
        "hinglish": "Mujhe yeh sunkar bahut dukh hua. Khaate ke liye hamari team aapki madad karegi aur batayegi ki kaunse kagaz chahiye. Main is call par woh khaata nahi khol sakti. Kya main aapko unse jod doon?",
        "hi": "मुझे यह सुनकर बहुत दुख हुआ। खाते के लिए हमारी टीम आपकी मदद करेगी और बताएगी कि कौन से काग़ज़ चाहिए। मैं इस कॉल पर वह खाता नहीं खोल सकती। क्या मैं आपको उनसे जोड़ दूँ?",
    },
    "account_service": {
        "en": "Our team does this. I haven't changed anything. Shall I connect you to them?",
        "hinglish": "Yeh kaam hamari team karti hai. Maine kuch nahi badla. Kya main aapko unse jod doon?",
        "hi": "यह काम हमारी टीम करती है। मैंने कुछ नहीं बदला। क्या मैं आपको उनसे जोड़ दूँ?",
    },
    "no_money_moves": {
        "en": "I can't send money on this call. I haven't moved anything.",
        "hinglish": "Is call par main paise nahi bhej sakti. Maine kuch nahi bheja.",
        "hi": "इस कॉल पर मैं पैसे नहीं भेज सकती। मैंने कुछ नहीं भेजा।",
    },
    "your_name": {
        "en": "For your safety, I don't say the account holder's name on a call. What would you like help with?",
        "hinglish": "Aapki suraksha ke liye, main call par account holder ka naam nahi bolti. Bataiye, kis cheez mein madad karoon?",
        "hi": "आपकी सुरक्षा के लिए, मैं कॉल पर खाताधारक का नाम नहीं बोलती। बताइए, किस चीज़ में मदद करूँ?",
    },
    "why_verify": {
        "en": "It's how I make sure only you can see or change your account. Never say your OTP or PIN aloud; type the OTP on the keypad.",
        "hinglish": "Taaki aapka account sirf aap hi dekh ya badal sakein. OTP ya PIN kabhi bolkar mat bataiye, OTP sirf keypad par type kijiye.",
        "hi": "ताकि आपका खाता सिर्फ़ आप ही देख या बदल सकें। ओटीपी या पिन कभी बोलकर मत बताइए, ओटीपी सिर्फ़ कीपैड पर टाइप कीजिए।",
    },
    "data_safe": {
        "en": "I share account details only after checking it's you, and only your own. This call's record is stored encrypted.",
        "hinglish": "Account ki jaankari main verify karne ke baad hi deti hoon, aur sirf aapke apne account ki. Is call ka record encrypt karke rakha jaata hai.",
        "hi": "खाते की जानकारी मैं वेरिफ़ाई करने के बाद ही देती हूँ, और सिर्फ़ आपके अपने खाते की। इस कॉल का रिकॉर्ड एन्क्रिप्ट करके रखा जाता है।",
    },
    "how_block": {
        "en": "To block a card, I first check it's you, then you choose temporary or permanent, and I block it only after your yes. I haven't blocked anything.",
        "hinglish": "Card block karne se pehle main aapko verify karti hoon, phir aap temporary ya permanent chunte hain, aur aapke haan kehne par hi block hota hai. Abhi maine kuch block nahi kiya.",
        "hi": "कार्ड ब्लॉक करने से पहले मैं आपको वेरिफ़ाई करती हूँ, फिर आप टेम्पररी या परमानेंट चुनते हैं, और आपके हाँ कहने पर ही ब्लॉक होता है। अभी मैंने कुछ ब्लॉक नहीं किया।",
    },
    "block_modes": {
        "en": "A temporary block can be opened again later. A permanent block can't be undone, and you'd need a new card.",
        "hinglish": "Temporary block baad mein khul sakta hai. Permanent block wapas nahi khulta, uske baad naya card lena padta hai.",
        "hi": "अस्थायी ब्लॉक बाद में खुल सकता है। स्थायी ब्लॉक वापस नहीं खुलता, उसके बाद नया कार्ड लेना पड़ता है।",
    },
    "lang_ok": {
        "en": "Sure, let's talk in English. How can I help?",
        "hinglish": "Zaroor, Hinglish mein baat karte hain. Boliye, kya madad karoon?",
        "hi": "ज़रूर, हिंदी में बात करते हैं। बताइए, क्या मदद करूँ?",
    },
    "lang_ok_short": {
        "en": "Sure, in English.",
        "hinglish": "Zaroor, Hinglish mein.",
        "hi": "ज़रूर, हिंदी में।",
    },
    "savings_ask": {
        "en": "Which account fits depends on the balance you can keep. About how much can you keep in it every month?",
        "hinglish": "Kaunsa account theek rahega, yeh is par hai ki aap kitna balance rakh sakte hain. Har mahine lagbhag kitna rakh paayenge?",
        "hi": "कौन सा खाता ठीक रहेगा, यह इस पर है कि आप कितना बैलेंस रख सकते हैं। हर महीने लगभग कितना रख पाएँगे?",
    },
    "account_fit": {
        "en": "With that balance, the {name} savings account fits: it needs an average of {need} a month.",
        "hinglish": "Is balance par {name} savings account theek baithta hai: ismein har mahine average {need} chahiye.",
        "hi": "इस बैलेंस पर {name} बचत खाता ठीक बैठता है: इसमें हर महीने औसतन {need} चाहिए।",
    },
    "business_ask": {
        "en": "About how much can you keep in it every month?",
        "hinglish": "Aap ismein har mahine lagbhag kitna rakh sakte hain?",
        "hi": "आप इसमें हर महीने लगभग कितना रख सकते हैं?",
    },
    "business_fit": {
        "en": "With that balance, the {name} current account fits: it needs an average of {need} a month.",
        "hinglish": "Is balance par {name} current account theek baithta hai: ismein har mahine average {need} chahiye.",
        "hi": "इस बैलेंस पर {name} करंट अकाउंट ठीक बैठता है: इसमें हर महीने औसतन {need} चाहिए।",
    },
    "business_zero": {
        "en": "Then the Power account fits: it needs no balance, only one scan-and-pay or card payment of at least {qr} a month.",
        "hinglish": "Tab Power account theek rahega: ismein balance zero chalega, bas mahine mein kam se kam {qr} ka ek scan ya card payment chahiye.",
        "hi": "तब पावर अकाउंट ठीक रहेगा: इसमें बैलेंस शून्य चलेगा, बस महीने में कम से कम {qr} का एक स्कैन या कार्ड पेमेंट चाहिए।",
    },
    "fd_ask_amount": {
        "en": "Sure. How much would you like to put in the FD?",
        "hinglish": "Zaroor. Aap FD mein kitna paisa rakhna chahte hain?",
        "hi": "ज़रूर। आप एफडी में कितना पैसा रखना चाहते हैं?",
    },
    "credit_ask": {
        "en": "Sure. Would you like a card with a low yearly fee, or a premium one?",
        "hinglish": "Zaroor. Aapko kam saalana fee wala card chahiye, ya premium card?",
        "hi": "ज़रूर। आपको कम सालाना फीस वाला कार्ड चाहिए, या प्रीमियम कार्ड?",
    },
    "credit_no_promise": {
        "en": "I can't promise a card on this call. The bank decides after its checks.",
        "hinglish": "Main is call par card ka vaada nahi kar sakti. Bank jaanch ke baad hi tay karta hai.",
        "hi": "मैं इस कॉल पर कार्ड का वादा नहीं कर सकती। बैंक जाँच के बाद ही तय करता है।",
    },
    "loan_ask_terms": {
        "en": "How much do you need, and for how many years?",
        "hinglish": "Aapko kitna loan chahiye, aur kitne saal ke liye?",
        "hi": "आपको कितना लोन चाहिए, और कितने साल के लिए?",
    },
    "loan_ask_amount": {
        "en": "How much do you need?",
        "hinglish": "Aapko kitna loan chahiye?",
        "hi": "आपको कितना लोन चाहिए?",
    },
    "loan_ask_years": {
        "en": "For how many years?",
        "hinglish": "Kitne saal ke liye?",
        "hi": "कितने साल के लिए?",
    },
    "loan_ask_rate": {
        "en": "To estimate the EMI, what interest rate were you told, or don't you know yet?",
        "hinglish": "EMI ke andaaze ke liye, aapko kitna byaj dar bataya gaya hai, ya abhi pata nahi?",
        "hi": "ईएमआई के अनुमान के लिए, आपको कितनी ब्याज दर बताई गई है, या अभी पता नहीं?",
    },
    "emi_quote": {
        "en": "{amount} for {years} years at {rate} percent comes to about {emi} a month. This is an estimate at the rate you told me. The bank decides the real rate, and approval, after its checks.",
        "hinglish": "{amount} ka loan {years} saal ke liye {rate} percent par, EMI lagbhag {emi} mahina banegi. Yeh aapke bataye rate par andaaza hai. Asli rate aur manzoori bank jaanch ke baad tay karta hai.",
        "hi": "{amount} का लोन {years} साल के लिए {rate} प्रतिशत पर, ईएमआई लगभग {emi} महीना बनेगी। यह आपकी बताई दर पर अनुमान है। असली दर और मंज़ूरी बैंक जाँच के बाद तय करता है।",
    },
    "emi_needs_rate": {
        "en": "I can work out the EMI once you have a rate from our loans team.",
        "hinglish": "EMI main tab bata paungi jab hamari loans team aapko rate de degi.",
        "hi": "ईएमआई मैं तब बता पाऊँगी जब हमारी लोन टीम आपको दर दे देगी।",
    },
    "gold_amount": {
        "en": "Whether you can get {amount} depends on the check of your gold. Our team will tell you the exact amount.",
        "hinglish": "{amount} ka loan aapke sone ki jaanch par depend karta hai. Sahi rakam hamari team batayegi.",
        "hi": "{amount} का लोन आपके सोने की जाँच पर निर्भर करता है। सही रकम हमारी टीम बताएगी।",
    },
    "gold_by_weight": {
        "en": "I can't work out the loan amount from the weight on this call. Our team will tell you.",
        "hinglish": "Wajan se loan ki rakam main is call par nahi bata sakti. Yeh hamari team batayegi.",
        "hi": "वज़न से लोन की रकम मैं इस कॉल पर नहीं बता सकती। यह हमारी टीम बताएगी।",
    },
    "invest_ask": {
        "en": "Would you like a mutual fund SIP, or a 3-in-1 account for shares?",
        "hinglish": "Aap mutual fund ki SIP chahte hain, ya shares ke liye 3-in-1 account?",
        "hi": "आप म्यूचुअल फ़ंड की SIP चाहते हैं, या शेयर के लिए 3-इन-1 अकाउंट?",
    },
    "no_scheme_pick": {
        "en": "I don't pick a scheme or promise a return. Mutual funds carry market risk.",
        "hinglish": "Main koi scheme nahi chunti aur return ka vaada nahi karti. Mutual fund mein bazaar ka jokhim hota hai.",
        "hi": "मैं कोई स्कीम नहीं चुनती और रिटर्न का वादा नहीं करती। म्यूचुअल फ़ंड में बाज़ार का जोखिम होता है।",
    },
    "insurance_ask": {
        "en": "Is it for hospital costs, or to protect your family if something happens to you?",
        "hinglish": "Yeh hospital ke kharche ke liye chahiye, ya parivaar ki suraksha ke liye, agar aapko kuch ho jaye?",
        "hi": "यह अस्पताल के खर्च के लिए चाहिए, या परिवार की सुरक्षा के लिए, अगर आपको कुछ हो जाए?",
    },
    "insurance_check": {
        "en": "Before buying, ask what is not covered and how a claim is made.",
        "hinglish": "Lene se pehle zaroor poochiye ki kya cover nahi hota aur claim kaise hota hai.",
        "hi": "लेने से पहले ज़रूर पूछिए कि क्या कवर नहीं होता और क्लेम कैसे होता है।",
    },
    "channel_offer": {
        "en": "That use is switched off on your card. Shall I switch it on?",
        "hinglish": "Aapke card par yeh istemaal band hai. Kya main ise chalu kar doon?",
        "hi": "आपके कार्ड पर यह इस्तेमाल बंद है। क्या मैं इसे चालू कर दूँ?",
    },
    "scam_pause": {
        "en": "Please stop, and don't do what they say. The bank never asks you to install an app, share your screen, scan a code to get money, or give an OTP. I've stopped every change on this call except blocking your card. Shall I block your card and connect you to our fraud team?",
        "hinglish": "Kripya rukiye, aur unki baat mat maniye. Bank kabhi app install karne, screen share karne, paise lene ke liye code scan karne ya OTP dene ko nahi kehta. Maine is call par card block ke alawa har badlaav rok diya hai. Kya main card block karke aapko fraud team se jod doon?",
        "hi": "कृपया रुकिए, और उनकी बात मत मानिए। बैंक कभी ऐप इंस्टॉल करने, स्क्रीन शेयर करने, पैसे लेने के लिए कोड स्कैन करने या ओटीपी देने को नहीं कहता। मैंने इस कॉल पर कार्ड ब्लॉक के अलावा हर बदलाव रोक दिया है। क्या मैं कार्ड ब्लॉक करके आपको फ्रॉड टीम से जोड़ दूँ?",
    },
    "hear_you": {
        "en": "Yes, I can hear you.",
        "hinglish": "Ji, aapki aawaaz aa rahi hai.",
        "hi": "जी, आपकी आवाज़ आ रही है।",
    },
    "payment_failed": {
        "en": "I'm sorry about that. Let me first check whether the money left your account.",
        "hinglish": "Maaf kijiye ki aapko pareshani hui. Pehle dekhti hoon ki paisa kata ya nahi.",
        "hi": "माफ़ कीजिए कि आपको परेशानी हुई। पहले देखती हूँ कि पैसा कटा या नहीं।",
    },
    "scam_link": {
        "en": "Please don't open that link, and don't enter an OTP or PIN anywhere. If you've already filled something in, tell me now.",
        "hinglish": "Us link par click mat kijiye, aur OTP ya PIN kahin mat bhariye. Agar kuch bhar diya hai, to mujhe abhi bataiye.",
        "hi": "उस लिंक पर क्लिक मत कीजिए, और ओटीपी या पिन कहीं मत भरिए। अगर कुछ भर दिया है, तो मुझे अभी बताइए।",
    },
    "scam_held": {
        "en": "For your safety I've stopped changes on this call. I can still block your card. Shall I connect you to our fraud team?",
        "hinglish": "Aapki suraksha ke liye maine is call par badlaav rok diye hain. Card block main ab bhi kar sakti hoon. Kya main aapko fraud team se jod doon?",
        "hi": "आपकी सुरक्षा के लिए मैंने इस कॉल पर बदलाव रोक दिए हैं। कार्ड ब्लॉक मैं अब भी कर सकती हूँ। क्या मैं आपको फ्रॉड टीम से जोड़ दूँ?",
    },
    "changed": {
        "en": "Okay, let me read that back again.",
        "hinglish": "Theek hai, dobara confirm kar loon.",
        "hi": "ठीक है, दोबारा पुष्टि कर लूँ।",
    },
    "only_now": {
        "en": "I can only do this right now; I can't keep it for later.",
        "hinglish": "Yeh main sirf abhi kar sakti hoon, baad ke liye nahi rakh sakti.",
        "hi": "यह मैं सिर्फ़ अभी कर सकती हूँ, बाद के लिए नहीं रख सकती।",
    },
    "cancelled": {
        "en": "Okay, I haven't changed anything.",
        "hinglish": "Theek hai, maine kuch nahi badla.",
        "hi": "ठीक है, मैंने कुछ नहीं बदला।",
    },
    # ---- information
    "balance": {
        "en": "Your {acc_type} account ending {digits} has a balance of {amount}.",
        "hinglish": "Aapke {acc_type} account ending {digits} mein {amount} hain.",
        "hi": "आपके {acc_type} खाते (आख़िरी अंक {digits}) में {amount} हैं।",
    },
    "fd": {
        "en": "Your fixed deposit of {amount} at {rate} percent matures on {date}.",
        "hinglish": "Aapka {amount} ka FD {rate} percent par hai, aur {date} ko mature hoga.",
        "hi": "आपकी {amount} की एफडी {rate} प्रतिशत पर है, और {date} को परिपक्व होगी।",
    },
    "fd_maturity": {
        "en": "At maturity on {date} you'd receive about {amount}. The exact amount is as per bank records.",
        "hinglish": "{date} ko maturity par aapko lagbhag {amount} milenge. Sahi amount bank ke record ke hisaab se hoga.",
        "hi": "{date} को परिपक्वता पर आपको लगभग {amount} मिलेंगे। सही राशि बैंक के रिकॉर्ड के अनुसार होगी।",
    },
    "no_fd": {
        "en": "I don't see a fixed deposit in your name. Would you like FD rates?",
        "hinglish": "Aapke naam par koi FD nahi dikh raha. Kya aap FD rates jaanna chahenge?",
        "hi": "आपके नाम पर कोई एफडी नहीं दिख रही। क्या आप एफडी की दरें जानना चाहेंगे?",
    },
    "loan": {
        "en": "Your {loan_type} EMI is {emi}, due on {date}. {paid} EMIs paid, {left} left, outstanding {balance}.",
        "hinglish": "Aapke {loan_type} ki EMI {emi} hai, {date} ko due hai. {paid} EMI bhar chuke hain, {left} baaki hain, outstanding {balance}.",
        "hi": "आपके {loan_type} की ईएमआई {emi} है, {date} को देय है। {paid} ईएमआई भर चुके हैं, {left} बाकी हैं, बकाया {balance}।",
    },
    "loan_left": {
        "en": "{left} EMIs are left on your {loan_type}.",
        "hinglish": "Aapke {loan_type} ki {left} EMI baaki hain.",
        "hi": "आपके {loan_type} की {left} ईएमआई बाकी हैं।",
    },
    "loan_due": {
        "en": "Your {loan_type} EMI of {emi} is due on {date}.",
        "hinglish": "Aapke {loan_type} ki {emi} ki EMI {date} ko due hai.",
        "hi": "आपके {loan_type} की {emi} की ईएमआई {date} को देय है।",
    },
    "loan_balance": {
        "en": "Your {loan_type} has {balance} outstanding.",
        "hinglish": "Aapke {loan_type} mein {balance} outstanding hai.",
        "hi": "आपके {loan_type} में {balance} बकाया है।",
    },
    "loan_emi": {
        "en": "Your {loan_type} EMI is {emi}.",
        "hinglish": "Aapke {loan_type} ki EMI {emi} hai.",
        "hi": "आपके {loan_type} की ईएमआई {emi} है।",
    },
    "card_limit": {
        "en": "The available limit on your {card_type} ending {digits} is {available}.",
        "hinglish": "Aapke {card_type} ending {digits} ki available limit {available} hai.",
        "hi": "आपके {card_type} (आख़िरी अंक {digits}) की उपलब्ध सीमा {available} है।",
    },
    "card_due_date": {
        "en": "Your {card_type} payment of {outstanding} is due on {date}.",
        "hinglish": "Aapke {card_type} ka {outstanding} ka payment {date} ko due hai.",
        "hi": "आपके {card_type} का {outstanding} का भुगतान {date} को देय है।",
    },
    "card_dues": {
        "en": "Your {card_type} ending {digits} has {outstanding} outstanding, due on {date}.",
        "hinglish": "Aapke {card_type} ending {digits} par {outstanding} outstanding hai, {date} ko due.",
        "hi": "आपके {card_type} (आख़िरी अंक {digits}) पर {outstanding} बकाया है, {date} को देय।",
    },
    "fd_date": {
        "en": "Your fixed deposit matures on {date}.",
        "hinglish": "Aapka FD {date} ko mature hoga.",
        "hi": "आपकी एफडी {date} को परिपक्व होगी।",
    },
    "fd_own_rate": {
        "en": "Your fixed deposit earns {rate} percent a year.",
        "hinglish": "Aapke FD par {rate} percent saalana byaj mil raha hai.",
        "hi": "आपकी एफडी पर {rate} प्रतिशत सालाना ब्याज मिल रहा है।",
    },
    "fd_amount": {
        "en": "Your fixed deposit is {amount}.",
        "hinglish": "Aapka FD {amount} ka hai.",
        "hi": "आपकी एफडी {amount} की है।",
    },
    "no_loan": {
        "en": "I don't see an active loan in your name.",
        "hinglish": "Aapke naam par koi active loan nahi dikh raha.",
        "hi": "आपके नाम पर कोई सक्रिय लोन नहीं दिख रहा।",
    },
    "credit_card": {
        "en": "Your {card_type} ending {digits} has {outstanding} outstanding, due on {date}. Available limit is {available}.",
        "hinglish": "Aapke {card_type} ending {digits} par {outstanding} outstanding hai, {date} ko due hai. Available limit {available} hai.",
        "hi": "आपके {card_type} (आख़िरी अंक {digits}) पर {outstanding} बकाया है, {date} को देय है। उपलब्ध सीमा {available} है।",
    },
    "no_debit_card": {
        "en": "I don't see a debit card on your profile.",
        "hinglish": "Aapke profile par koi debit card nahi dikh raha.",
        "hi": "आपकी प्रोफ़ाइल पर कोई डेबिट कार्ड नहीं दिख रहा।",
    },
    "no_salary_account": {
        "en": "None of these accounts shows salary credits in my records.",
        "hinglish": "Mere record mein in mein se kisi account mein salary credit nahi dikh raha.",
        "hi": "मेरे रिकॉर्ड में इनमें से किसी खाते में सैलरी क्रेडिट नहीं दिख रहा।",
    },
    "no_such_account": {
        "en": "I don't see an account ending {asked}.",
        "hinglish": "Mujhe {asked} par khatam hone wala koi account nahi dikh raha.",
        "hi": "मुझे {asked} पर ख़त्म होने वाला कोई खाता नहीं दिख रहा।",
    },
    "no_such_fd": {
        "en": "I don't see a fixed deposit ending {asked}; here is the one on your record.",
        "hinglish": "Mujhe {asked} par khatam hone wali koi FD nahi dikh rahi; aapke record wali FD yeh hai.",
        "hi": "मुझे {asked} पर ख़त्म होने वाली कोई एफडी नहीं दिख रही; आपके रिकॉर्ड वाली एफडी यह है।",
    },
    "tx_found": {
        "en": "On the account ending {digits}{when}, {what}: {items}.",
        "hinglish": "Account ending {digits} mein{when} {what}: {items}.",
        "hi": "खाते (आख़िरी अंक {digits}) में{when} {what}: {items}।",
    },
    "tx_none": {
        "en": "I don't see any {what} on the account ending {digits}{when}.",
        "hinglish": "Account ending {digits} mein{when} mujhe koi {what} nahi dikh raha.",
        "hi": "खाते (आख़िरी अंक {digits}) में{when} मुझे कोई {what} नहीं दिख रहा।",
    },
    "tx_last_was": {
        "en": "The last one before that: {item}.",
        "hinglish": "Usse pehle wala aakhri: {item}.",
        "hi": "उससे पहले का आख़िरी: {item}।",
    },
    "tx_total": {
        "en": "That's {n} in all, {total} together.",
        "hinglish": "Kul {n}, milakar {total}.",
        "hi": "कुल {n}, मिलाकर {total}।",
    },
    "tx_no_payee": {
        "en": "Our records show what each transaction was, not who sent it, so I can't check by a name.",
        "hinglish": "Hamare records mein har transaction ka type hota hai, bhejne wale ka naam nahi, isliye naam se check nahi kar sakti.",
        "hi": "हमारे रिकॉर्ड में हर लेनदेन का प्रकार होता है, भेजने वाले का नाम नहीं, इसलिए मैं नाम से जाँच नहीं कर सकती।",
    },
    "summary_money": {
        "en": "Savings and fixed deposit together come to {deposits}.",
        "hinglish": "Savings aur FD milakar {deposits} hain.",
        "hi": "सेविंग्स और एफडी मिलाकर {deposits} हैं।",
    },
    "summary_loan": {
        "en": "Loan outstanding is {amount}.",
        "hinglish": "Loan ka bakaya {amount} hai.",
        "hi": "लोन का बकाया {amount} है।",
    },
    "summary_card": {
        "en": "Credit card outstanding is {amount}.",
        "hinglish": "Credit card ka bakaya {amount} hai.",
        "hi": "क्रेडिट कार्ड का बकाया {amount} है।",
    },
    "summary_due": {
        "en": "Coming up in the next {days} days: {items}.",
        "hinglish": "Agle {days} din mein: {items}.",
        "hi": "अगले {days} दिनों में: {items}।",
    },
    "summary_nothing_due": {
        "en": "Nothing is due in the next {days} days.",
        "hinglish": "Agle {days} din mein kuch due nahi hai.",
        "hi": "अगले {days} दिनों में कुछ देय नहीं है।",
    },
    "summary_savings": {
        "en": "Your savings come to {deposits}.",
        "hinglish": "Aapki savings {deposits} hai.",
        "hi": "आपकी सेविंग्स {deposits} है।",
    },
    "csat_ask": {
        "en": "Before you go, please rate this call from 1 to 5, where 5 is best. Say the number or press it on your keypad.",
        "hinglish": "Jaane se pehle, is call ko 1 se 5 mein rate kijiye, 5 sabse accha. Number boliye ya keypad par dabaiye.",
        "hi": "जाने से पहले, इस कॉल को 1 से 5 के बीच रेट कीजिए, 5 सबसे अच्छा। नंबर बोलिए या कीपैड पर दबाइए।",
    },
    "csat_again": {
        "en": "Sorry, I need a number from 1 to 5.",
        "hinglish": "Maaf kijiye, mujhe 1 se 5 ke beech ka number chahiye.",
        "hi": "माफ़ कीजिए, मुझे 1 से 5 के बीच का नंबर चाहिए।",
    },
    "csat_thanks": {
        "en": "Thank you for your feedback.",
        "hinglish": "Aapke feedback ke liye dhanyavaad.",
        "hi": "आपके फ़ीडबैक के लिए धन्यवाद।",
    },
    "stt_unavailable": {
        "en": "Sorry, I can't hear you clearly right now. Let me connect you to our team.",
        "hinglish": "Maaf kijiye, abhi aapki awaaz mujh tak saaf nahi pahunch rahi. Main aapko hamari team se jod rahi hoon.",
        "hi": "माफ़ कीजिए, अभी आपकी आवाज़ मुझ तक साफ़ नहीं पहुँच रही। मैं आपको हमारी टीम से जोड़ रही हूँ।",
    },
    "still_there": {
        "en": "Are you still there?",
        "hinglish": "Kya aap line par hain?",
        "hi": "क्या आप लाइन पर हैं?",
    },
    "away_close": {
        "en": "I can't hear you, so I'll end the call now. Please call us again any time. Thank you for calling AU Bank.",
        "hinglish": "Aapki awaaz nahi aa rahi, isliye main call band kar rahi hoon. Aap kabhi bhi dobara call kar sakte hain. AU Bank ko call karne ke liye dhanyavaad.",
        "hi": "आपकी आवाज़ नहीं आ रही, इसलिए मैं कॉल बंद कर रही हूँ। आप कभी भी दोबारा कॉल कर सकते हैं। AU बैंक को कॉल करने के लिए धन्यवाद।",
    },
    "no_such_card": {
        "en": "I don't see a card ending {asked}.",
        "hinglish": "Mujhe {asked} par khatam hone wala koi card nahi dikh raha.",
        "hi": "मुझे {asked} पर ख़त्म होने वाला कोई कार्ड नहीं दिख रहा।",
    },
    "fd_matured": {
        "en": "Your fixed deposit of {amount} at {rate} percent matured on {date}.",
        "hinglish": "Aapka {amount} ka FD {rate} percent par tha, aur {date} ko mature ho chuka hai.",
        "hi": "आपकी {amount} की एफडी {rate} प्रतिशत पर थी, और {date} को परिपक्व हो चुकी है।",
    },
    "card_pause": {
        "en": "Please specify the card before making a new request.",
        "hinglish": "Nayi request se pehle batayein kaunsa card hai.",
        "hi": "नया अनुरोध करने से पहले बताइए कौन सा कार्ड है।",
    },
    "variant_unknown": {
        "en": "I can't confirm your account benefits from the balance alone. Please check your account plan with the branch.",
        "hinglish": "Balance se account benefits confirm nahi hote. Branch se plan check karein.",
        "hi": "सिर्फ बैलेंस से खाते के लाभ तय नहीं होते। शाखा से खाता योजना की पुष्टि करें।",
    },
    "card_scope": {
        "en": "These settings cannot confirm overseas access or why a payment was declined. Please check with card support.",
        "hinglish": "In settings se international access ya decline ka reason confirm nahi hota. Card team se poochhein.",
        "hi": "इन सेटिंग से विदेशी उपयोग या भुगतान अस्वीकार होने के कारण की पुष्टि नहीं होती। कार्ड टीम से पूछें।",
    },
    "maintenance_unknown": {
        "en": "The current balance alone cannot confirm monthly compliance or charges. Please check with your branch.",
        "hinglish": "Sirf current balance se monthly requirement ya charges confirm nahi hote. Branch se poochhein.",
        "hi": "आज के बैलेंस से मासिक शर्त या शुल्क की पुष्टि नहीं होती। शाखा से पूछें।",
    },
    "usage_unknown": {
        "en": "These are general terms. Card support can check your usage and individual charges.",
        "hinglish": "Yeh general terms hain. Card team se apna usage aur charges check karein.",
        "hi": "ये सामान्य नियम हैं। अपने उपयोग और शुल्क की पुष्टि कार्ड टीम से करें।",
    },
    "this_account": {
        "en": "Your {acc_type} account, ending {digits}.",
        "hinglish": "Aapka {acc_type} account, ending {digits}.",
        "hi": "आपका {acc_type} खाता, आख़िरी अंक {digits}।",
    },
    "general_answer": {                    # only a placeholder: the words come from the second opinion (dialogue/checker.py)
        "en": "Your branch can explain that to you.",
        "hinglish": "Aapki branch aapko yeh samjha sakti hai.",
        "hi": "आपकी शाखा आपको यह समझा सकती है।",
    },
    "spend_what_unknown": {
        "en": "I can't see what each payment was for, only how it was paid. The AU app or your statement shows the full details.",
        "hinglish": "Mujhe yeh nahi dikhta ki paisa kis cheez par gaya, sirf kaise gaya. Poori detail AU app ya statement mein milegi.",
        "hi": "मुझे यह नहीं दिखता कि पैसा किस चीज़ पर गया, सिर्फ़ कैसे गया। पूरी जानकारी एयू ऐप या स्टेटमेंट में मिलेगी।",
    },
    "cannot_see": {
        "en": "I can't see that on this call. Your branch can check it for you.",
        "hinglish": "Yeh mujhe is call par nahi dikhta. Aapki branch ise check kar sakti hai.",
        "hi": "यह मुझे इस कॉल पर नहीं दिखता। आपकी शाखा इसे जाँच सकती है।",
    },
    "available_gap": {
        "en": "I can see the recorded balance only. Please ask the branch to check holds and available funds.",
        "hinglish": "Mujhe sirf recorded balance dikhta hai. Holds aur available funds branch se check karein.",
        "hi": "मुझे केवल दर्ज शेष दिखता है। रोकी गई और उपलब्ध राशि शाखा से जाँचें।",
    },
    "salary_link": {
        "en": "I cannot verify which card is linked to the salary account. Please check with card support.",
        "hinglish": "Salary account ka card link confirm nahi kar sakti. Card team se poochhein.",
        "hi": "वेतन खाते से कौन सा कार्ड जुड़ा है इसकी पुष्टि कार्ड टीम से करें।",
    },
    "one_fd": {
        "en": "I see only one deposit. I cannot compare other maturities.",
        "hinglish": "Sirf ek FD dikh rahi hai. Doosri maturity dates compare nahi kar sakti.",
        "hi": "एक ही एफडी दिखती है। दूसरी तारीखों से तुलना नहीं कर सकती।",
    },
    "no_future_fd": {
        "en": "I see no upcoming deposit maturity. Please check with your branch for other deposits or the payout.",
        "hinglish": "Aage koi FD maturity nahi dikh rahi. Baaki FD ya payout branch se check karein.",
        "hi": "आगे कोई एफडी परिपक्व होती नहीं दिख रही। अन्य जमा या भुगतान के लिए शाखा से पूछें।",
    },
    "early_quote": {
        "en": "I cannot calculate an early withdrawal payout here. Ask the branch for a quote including penalties.",
        "hinglish": "Early withdrawal ka payout yahan nahi nikal sakti. Penalty samet quote branch se lein.",
        "hi": "समय से पहले निकासी की राशि यहाँ नहीं निकाल सकती। जुर्माने सहित राशि शाखा से पूछें।",
    },
    "one_loan": {
        "en": "I see only one loan. Please check with the branch for other balances.",
        "hinglish": "Ek hi loan dikh raha hai. Baaki loan balance branch se check karein.",
        "hi": "एक ही ऋण दिखता है। बाकी ऋण की राशि शाखा से पूछें।",
    },
    "next_unknown": {
        "en": "I cannot see the next instalment date or amount. Please check the latest repayment schedule.",
        "hinglish": "Agli EMI ki date aur amount nahi dikhte. Latest schedule check karein.",
        "hi": "अगली किस्त की तारीख और राशि नहीं दिखती। नई भुगतान सूची देखें।",
    },
    "funding": {
        "en": "Keep at least the scheduled instalment available before debit. I cannot verify holds or guarantee payment.",
        "hinglish": "Debit se pehle kam se kam EMI jitna available balance rakhein. Holds ya payment confirm nahi kar sakti.",
        "hi": "कटौती से पहले कम से कम किस्त जितनी राशि उपलब्ध रखें। रोकी गई राशि या भुगतान की पुष्टि नहीं कर सकती।",
    },
    "posting": {
        "en": "I cannot verify whether a card payment has posted. Ask card support to trace the payment reference.",
        "hinglish": "Card payment posting verify nahi kar sakti. Card team se reference trace karayein.",
        "hi": "कार्ड भुगतान दर्ज हुआ है या नहीं, इसकी पुष्टि नहीं कर सकती। कार्ड टीम से भुगतान संदर्भ की जाँच कराएँ।",
    },
    "due_first": {
        "en": "The recorded due date is {date}. Outstanding balance is {outstanding}.",
        "hinglish": "Record mein due date {date} hai. Outstanding {outstanding} hai.",
        "hi": "दर्ज देय तारीख {date} है। बकाया {outstanding} है।",
    },
    "channel_unsupported": {
        "en": "I can switch online, POS and ATM use on or off, but I can't change international or contactless use on this call. Nothing changed. Shall I connect you to card support?",
        "hinglish": "Main online, POS aur ATM use on ya off kar sakti hoon, lekin international ya contactless use is call par nahi badal sakti. Kuch nahi badla. Card team se jod doon?",
        "hi": "मैं ऑनलाइन, पीओएस और एटीएम इस्तेमाल चालू या बंद कर सकती हूँ, लेकिन अंतरराष्ट्रीय या कॉन्टैक्टलेस इस्तेमाल इस कॉल पर नहीं बदल सकती। कुछ नहीं बदला। कार्ड टीम से जोड़ूँ?",
    },
    "scope_help": {
        "en": "I cannot apply that combination safely. Nothing changed. Shall I connect you to card support?",
        "hinglish": "Yeh combination apply nahi kar sakti. Kuch nahi badla. Card team se jod doon?",
        "hi": "ये विकल्प एक साथ लागू नहीं कर सकती। कुछ नहीं बदला। कार्ड टीम से जोड़ूँ?",
    },
    "unblock_info": {
        "en": "I have not changed anything. To request reactivation, specify which card to unblock.",
        "hinglish": "Kuch nahi badla. Unblock karna ho toh batayein kaunsa card hai.",
        "hi": "कुछ नहीं बदला। फिर चालू करवाना हो तो बताइए कौन सा कार्ड खोलना है।",
    },
    "decline_trace": {
        "en": "Messages alone cannot confirm how many payments went through. Ask card support to trace each attempt.",
        "hinglish": "Messages se successful payments gin nahi sakti. Card team se har attempt check karayein.",
        "hi": "संदेशों से सफल भुगतान की गिनती तय नहीं होती। कार्ड टीम से हर प्रयास की जाँच कराएँ।",
    },
    "settlement": {
        "en": "A debit does not confirm receipt. Please ask support to trace the transfer reference.",
        "hinglish": "Debit se receiver ko paise milna confirm nahi hota. Support se reference trace karayein.",
        "hi": "कटौती से पैसे मिलने की पुष्टि नहीं होती। सहायता टीम से लेनदेन संदर्भ की जाँच कराएँ।",
    },
    "duplicate_check": {
        "en": "To check for a duplicate, please give the purchase amount and date.",
        "hinglish": "Duplicate check ke liye purchase amount aur date batayein.",
        "hi": "दोहरी कटौती जाँचने के लिए खरीद की राशि और तारीख बताइए।",
    },
    "refund_match": {
        "en": "I cannot link a credit to a specific order here. Compare the merchant reference with your statement.",
        "hinglish": "Credit kis order ka hai confirm nahi kar sakti. Merchant reference statement se milayein.",
        "hi": "जमा किस ऑर्डर की है यह तय नहीं कर सकती। दुकान का संदर्भ विवरण से मिलाएँ।",
    },
    "activity_unknown": {
        "en": "I cannot verify inactivity from this summary. Ask your branch to check the status of each product.",
        "hinglish": "Summary se inactivity confirm nahi hoti. Branch se har product ka status check karein.",
        "hi": "इस सारांश से निष्क्रियता की पुष्टि नहीं होती। शाखा से हर उत्पाद की स्थिति पूछें।",
    },
    "highest": {
        "en": "The highest savings balance is {amount} on the account ending {digits}.",
        "hinglish": "Sabse zyada savings balance {amount} hai, account ending {digits} mein.",
        "hi": "सबसे अधिक बचत शेष {amount} है, खाते के आख़िरी अंक {digits} हैं।",
    },
    "documents_unknown": {
        "en": "Please confirm the required documents with the lending team. I cannot verify the checklist here.",
        "hinglish": "Documents ki list yahan verify nahi kar sakti. Loan team se confirm karein.",
        "hi": "दस्तावेज़ों की सूची यहाँ सत्यापित नहीं कर सकती। ऋण टीम से पुष्टि करें।",
    },
    "plan_help": {
        "en": "Compare the monthly minimum with what you can keep after expenses. Salary alone cannot determine eligibility.",
        "hinglish": "Kharch ke baad jo balance rakh sakein usse monthly minimum compare karein. Sirf salary se eligibility tay nahi hoti.",
        "hi": "खर्च के बाद बचने वाली रकम से मासिक न्यूनतम की तुलना करें। सिर्फ वेतन से पात्रता तय नहीं होती।",
    },
    "savings_only": {
        "en": "I see no fixed deposit to include.",
        "hinglish": "Jodne ke liye koi FD nahi dikh rahi.",
        "hi": "जोड़ने के लिए कोई एफडी नहीं दिख रही।",
    },
    "trace_debit": {
        "en": "Please give the debit amount and date so we can narrow the search.",
        "hinglish": "Debit amount aur date batayein taaki entry dhoondh sakein.",
        "hi": "कटौती की राशि और तारीख बताइए ताकि सही लेनदेन खोज सकें।",
    },
    "renewal_unknown": {
        "en": "I can't confirm the renewal instruction here. Please check it with your branch.",
        "hinglish": "Renewal instruction yahan confirm nahi kar sakti. Branch se check karein.",
        "hi": "मैं यहाँ नवीनीकरण का निर्देश नहीं देख सकती। कृपया शाखा से पुष्टि करें।",
    },
    "loan_detail_unknown": {
        "en": "This schedule can't confirm payment status, changes or settlement charges. Please check with your branch.",
        "hinglish": "Schedule se payment status, badlaav ya settlement charges confirm nahi hote. Branch se check karein.",
        "hi": "इस सूची से भुगतान की स्थिति, बदलाव या निपटान शुल्क की पुष्टि नहीं होती। कृपया शाखा से पूछें।",
    },
    "bill_detail_unknown": {
        "en": "I can't confirm the billed or minimum amount due here. Please check your card statement.",
        "hinglish": "Bill ya minimum due yahan confirm nahi kar sakti. Card statement check karein.",
        "hi": "मैं यहाँ बिल या न्यूनतम देय राशि की पुष्टि नहीं कर सकती। कृपया कार्ड का विवरण देखें।",
    },
    "fd_no_estimate": {
        "en": "Your fixed deposit is {amount} at {rate} percent, maturing on {date}. I can't work out the exact maturity amount on this call; the AU 0101 app or your branch will show it.",
        "hinglish": "Aapka FD {amount} ka hai, {rate} percent par, {date} ko mature hoga. Exact maturity amount main is call par nahi nikal sakti; AU 0101 app ya branch mein dikh jayega.",
        "hi": "आपकी एफडी {amount} की है, {rate} प्रतिशत पर, {date} को परिपक्व होगी। सही परिपक्वता राशि मैं इस कॉल पर नहीं निकाल सकती; AU 0101 ऐप या शाखा में दिख जाएगी।",
    },
    "due_passed": {
        "en": "That due date has already passed. If you've paid, it can take a little time to show.",
        "hinglish": "Yeh due date nikal chuki hai. Agar payment kar diya hai to dikhne mein thoda samay lag sakta hai.",
        "hi": "यह देय तारीख़ निकल चुकी है। अगर भुगतान कर दिया है तो दिखने में थोड़ा समय लग सकता है।",
    },
    "salary_note": {
        "en": "This is the account your salary is credited to.",
        "hinglish": "Isi account mein aapki salary aati hai.",
        "hi": "इसी खाते में आपकी सैलरी आती है।",
    },
    "no_credit_card": {
        "en": "I don't see a credit card in your name.",
        "hinglish": "Aapke naam par koi credit card nahi dikh raha.",
        "hi": "आपके नाम पर कोई क्रेडिट कार्ड नहीं दिख रहा।",
    },
    "debit_card": {
        "en": "Your {card_type} ending {digits} is {status}. Online is {ecom}, shop payments {pos}, ATM {atm}.",
        "hinglish": "Aapka {card_type} ending {digits} {status} hai. Online {ecom}, dukaan payment {pos}, ATM {atm}.",
        "hi": "आपका {card_type} (आख़िरी अंक {digits}) {status} है। ऑनलाइन {ecom}, दुकान भुगतान {pos}, एटीएम {atm}।",
    },
    "transactions": {
        "en": "Your last {n} transactions on the account ending {digits}: {items}.",
        "hinglish": "Account ending {digits} ke pichhle {n} transactions: {items}.",
        "hi": "खाते (आख़िरी अंक {digits}) के पिछले {n} लेनदेन: {items}।",
    },
    "tx_largest": {
        "en": "On the account ending {digits}, the largest one is {items}.",
        "hinglish": "Account ending {digits} mein sabse bada: {items}.",
        "hi": "खाते (आख़िरी अंक {digits}) में सबसे बड़ा: {items}।",
    },
    "speed_ok": {
        "en": "Okay, normal speed. What can I help you with?",
        "hinglish": "Theek hai, ab normal speed mein bolungi. Bataiye, kya madad karoon?",
        "hi": "ठीक है, अब सामान्य गति से बोलूँगी। बताइए, क्या मदद करूँ?",
    },
    "which_scale": {
        "en": "{n} thousand or {n} lakh?",
        "hinglish": "{n} hazaar ya {n} lakh?",
        "hi": "{n} हज़ार या {n} लाख?",
    },
    "slow_ok": {
        "en": "Of course. I'll speak slowly and keep it simple. What can I help you with?",
        "hinglish": "Zaroor. Main dheere aur aasan bhasha mein bolungi. Bataiye, kya madad karoon?",
        "hi": "ज़रूर। मैं धीरे और आसान भाषा में बोलूँगी। बताइए, क्या मदद करूँ?",
    },
    "spend": {
        "en": "Since {date}, {total} went out of the account ending {digits}. Most of it was {kind}, {amount}.",
        "hinglish": "{date} se ab tak account ending {digits} se {total} kharch hue. Sabse zyada {kind} mein, {amount}.",
        "hi": "{date} से अब तक खाते (आख़िरी अंक {digits}) से {total} ख़र्च हुए। सबसे ज़्यादा {kind} में, {amount}।",
    },
    "spend_next": {
        "en": "Next is {kind}, {amount}.",
        "hinglish": "Uske baad {kind}, {amount}.",
        "hi": "उसके बाद {kind}, {amount}।",
    },
    "spend_none": {
        "en": "Nothing has gone out of the account ending {digits} since {date}.",
        "hinglish": "{date} se account ending {digits} se kuch kharch nahi hua.",
        "hi": "{date} से खाते (आख़िरी अंक {digits}) से कुछ ख़र्च नहीं हुआ।",
    },
    "spend_more": {
        "en": "Yes, more. This month {now} went out of the account ending {digits}, last month {before}: {gap} more.",
        "hinglish": "Haan, zyada. Account ending {digits} se is mahine {now} kharch hue, pichhle mahine {before}: {gap} zyada.",
        "hi": "हाँ, ज़्यादा। खाते (आख़िरी अंक {digits}) से इस महीने {now} ख़र्च हुए, पिछले महीने {before}: {gap} ज़्यादा।",
    },
    "spend_less": {
        "en": "Less. This month {now} went out of the account ending {digits}, last month {before}: {gap} less.",
        "hinglish": "Kam. Account ending {digits} se is mahine {now} kharch hue, pichhle mahine {before}: {gap} kam.",
        "hi": "कम। खाते (आख़िरी अंक {digits}) से इस महीने {now} ख़र्च हुए, पिछले महीने {before}: {gap} कम।",
    },
    "spend_same": {
        "en": "The same: {now} this month and {before} last month, from the account ending {digits}.",
        "hinglish": "Barabar: account ending {digits} se is mahine {now} aur pichhle mahine {before}.",
        "hi": "बराबर: खाते (आख़िरी अंक {digits}) से इस महीने {now} और पिछले महीने {before}।",
    },
    "tx_latest": {
        "en": "On the account ending {digits}, the latest transaction is {items}.",
        "hinglish": "Account ending {digits} ka sabse naya transaction: {items}.",
        "hi": "खाते (आख़िरी अंक {digits}) का सबसे नया लेनदेन: {items}।",
    },
    # ---- details by SMS (gate/details.py decides and writes the message)
    "sms_tx": {
        "en": "Transactions, account ending {digits}:",
        "hinglish": "Transactions, account ending {digits}:",
        "hi": "लेनदेन, खाते के आख़िरी अंक {digits}:",
    },
    "sms_offer": {
        "en": "Shall I send the last {n} by text message to your registered number?",
        "hinglish": "Kya main pichhle {n} transactions aapke registered number par SMS kar doon?",
        "hi": "क्या मैं पिछले {n} लेनदेन आपके रजिस्टर्ड नंबर पर एसएमएस कर दूँ?",
    },
    "sms_sent": {
        "en": "I'm sending the details by text message to your registered number.",
        "hinglish": "Main details aapke registered number par SMS kar rahi hoon.",
        "hi": "मैं जानकारी आपके रजिस्टर्ड नंबर पर एसएमएस कर रही हूँ।",
    },
    "sms_only": {
        "en": "I can send details only by text message, and only to your registered number.",
        "hinglish": "Main details sirf SMS se bhej sakti hoon, aur sirf aapke registered number par.",
        "hi": "मैं जानकारी सिर्फ़ एसएमएस से भेज सकती हूँ, और सिर्फ़ आपके रजिस्टर्ड नंबर पर।",
    },
    "sms_there": {
        "en": "Shall I send it there?",
        "hinglish": "Wahan bhej doon?",
        "hi": "क्या वहाँ भेज दूँ?",
    },
    "sms_ask": {
        "en": "Shall I send the details by text message?",
        "hinglish": "Kya main details SMS kar doon?",
        "hi": "क्या मैं जानकारी एसएमएस कर दूँ?",
    },
    "sms_slow": {
        "en": "It can take a minute to arrive.",
        "hinglish": "SMS aane mein ek minute lag sakta hai.",
        "hi": "एसएमएस आने में एक मिनट लग सकता है।",
    },
    "sms_again": {
        "en": "Shall I send it again?",
        "hinglish": "Kya main dobara bhej doon?",
        "hi": "क्या मैं दोबारा भेज दूँ?",
    },
    "sms_what": {
        "en": "What shall I send? I can text you your transactions, balance, FD, loan EMI or product details.",
        "hinglish": "Kya bhejoon? Main transactions, balance, FD, loan ki EMI ya product ki jaankari SMS kar sakti hoon.",
        "hi": "क्या भेजूँ? मैं लेनदेन, बैलेंस, एफडी, लोन की ईएमआई या प्रोडक्ट की जानकारी एसएमएस कर सकती हूँ।",
    },
    "sms_limit": {
        "en": "I've already sent three messages on this call, and that is the most I can send.",
        "hinglish": "Is call par main teen SMS bhej chuki hoon, isse zyada nahi bhej sakti.",
        "hi": "इस कॉल पर मैं तीन एसएमएस भेज चुकी हूँ, इससे ज़्यादा नहीं भेज सकती।",
    },
    "sms_off": {
        "en": "I can't send a text message from this line. To hear it again, just say repeat.",
        "hinglish": "Is line se main SMS nahi bhej sakti. Dobara sunna ho to bas dobara boliye kahiye.",
        "hi": "इस लाइन से मैं एसएमएस नहीं भेज सकती। दोबारा सुनना हो तो बस दोबारा बोलिए कहिए।",
    },
    "relationship": {
        "en": "{name}, you have {accounts}{extras}.",
        "hinglish": "{name} ji, aapke paas {accounts}{extras} hai.",
        "hi": "{name} जी, आपके पास {accounts}{extras} है।",
    },
    "kb_unknown": {
        "en": "Sorry, I don't know that. I can help with AU Bank accounts, FDs, loans and cards.",
        "hinglish": "Maaf kijiye, yeh mujhe nahi pata. Main AU Bank ke account, FD, loan aur card mein madad kar sakti hoon.",
        "hi": "माफ़ कीजिए, यह मुझे नहीं पता। मैं AU बैंक के खाते, एफडी, लोन और कार्ड में मदद कर सकती हूँ।",
    },
    "profile_note": {
        "en": "Exact terms depend on your profile.",
        "hinglish": "Sahi terms aapki profile par depend karti hain.",
        "hi": "सटीक शर्तें आपकी प्रोफ़ाइल पर निर्भर करती हैं।",
    },
    "your_card_has_benefit": {
        "en": "Good news: your own {card_type} already has this benefit.",
        "hinglish": "Achhi khabar: aapke {card_type} mein yeh suvidha pehle se hai.",
        "hi": "अच्छी ख़बर: आपके {card_type} में यह सुविधा पहले से है।",
    },
    "offer_open": {
        "en": "Shall I connect you to our team, who can open it for you?",
        "hinglish": "Kya main aapko hamari team se jod doon, jo yeh khulwane mein madad karegi?",
        "hi": "क्या मैं आपको हमारी टीम से जोड़ दूँ, जो इसे खुलवाने में मदद करेगी?",
    },
    "lead_offer": {
        "en": "If you like, our team can contact you about {what}. I would share only your language and the last digits of your mobile number with them. Shall I note that?",
        "hinglish": "Agar aap chahein, to hamari team {what} ke baare mein aapse baat kar sakti hai. Main unhe sirf aapki bhasha aur mobile number ke aakhri ank doongi. Kya main yeh note kar loon?",
        "hi": "अगर आप चाहें, तो हमारी टीम {what} के बारे में आपसे बात कर सकती है। मैं उन्हें सिर्फ़ आपकी भाषा और मोबाइल नंबर के आख़िरी अंक दूँगी। क्या मैं यह नोट कर लूँ?",
    },
    "lead_saved": {
        "en": "Noted. This is only a request for a talk, not an application or an approval. What time suits you: morning, afternoon or evening?",
        "hinglish": "Note kar liya. Yeh sirf baat karne ki request hai, application ya approval nahi. Aapko kaunsa samay theek rahega: subah, dopahar ya shaam?",
        "hi": "नोट कर लिया। यह सिर्फ़ बात करने का अनुरोध है, आवेदन या मंज़ूरी नहीं। आपको कौन सा समय ठीक रहेगा: सुबह, दोपहर या शाम?",
    },
    "lead_time_ok": {
        "en": "Thank you, I have noted the time.",
        "hinglish": "Dhanyavaad, samay note kar liya.",
        "hi": "धन्यवाद, समय नोट कर लिया।",
    },
    "lead_declined": {
        "en": "No problem, I have not noted anything.",
        "hinglish": "Koi baat nahi, maine kuch note nahi kiya.",
        "hi": "कोई बात नहीं, मैंने कुछ नोट नहीं किया।",
    },
    "anything_else_yes": {
        "en": "Sure, go ahead. What can I help you with?",
        "hinglish": "Ji, bataiye. Kya madad karoon?",
        "hi": "जी, बताइए। क्या मदद करूँ?",
    },
    "fd_quote_months": {
        "en": "{amount} in a new FD for {months} months at {rate} percent a year would grow to about {total}. This is an estimate; the branch or app will confirm the exact amount.",
        "hinglish": "{amount} ki nayi FD {months} mahine ke liye {rate} percent saalana par lagbhag {total} ho jayegi. Yeh andaaza hai; sahi amount branch ya app se confirm hoga.",
        "hi": "{amount} की नई एफडी {months} महीने के लिए {rate} प्रतिशत सालाना पर लगभग {total} हो जाएगी। यह अनुमान है; सही राशि शाखा या ऐप से पक्की होगी।",
    },
    "no_such_product": {
        "en": "I don't find that product in AU Bank's approved list, so I can't tell you anything about it.",
        "hinglish": "Yeh product mujhe AU Bank ki approved list mein nahi mila, isliye iske baare mein kuch nahi bata sakti.",
        "hi": "यह प्रोडक्ट मुझे AU बैंक की स्वीकृत सूची में नहीं मिला, इसलिए इसके बारे में कुछ नहीं बता सकती।",
    },
    "no_such_rate": {
        "en": "I don't find an FD at {rate} percent in AU Bank's approved rates. Tell me for how long, and I'll give you the real rate.",
        "hinglish": "AU Bank ke approved rates mein {rate} percent ki FD nahi hai. Aap kitne samay ke liye chahte hain bataiye, main sahi rate bata deti hoon.",
        "hi": "AU बैंक की स्वीकृत दरों में {rate} प्रतिशत की एफडी नहीं है। आप कितने समय के लिए चाहते हैं बताइए, मैं सही दर बता देती हूँ।",
    },
    "emi_date_passed": {
        "en": "Its due date on record, {date}, has already passed.",
        "hinglish": "Record mein iski due date {date} thi, jo nikal chuki hai.",
        "hi": "रिकॉर्ड में इसकी देय तारीख़ {date} थी, जो निकल चुकी है।",
    },
    "care_worried": {
        "en": "I'm so sorry this happened. Please don't worry, I'm here with you.",
        "hinglish": "Mujhe bahut afsos hai. Aap ghabraiye mat, main aapke saath hoon.",
        "hi": "मुझे बहुत अफ़सोस है। आप घबराइए मत, मैं आपके साथ हूँ।",
    },
    "care_angry": {
        "en": "I'm sorry you've had to go through this. Your anger is fair, and I want to put it right.",
        "hinglish": "Aapko itni takleef hui, iske liye maafi chahti hoon. Aapka gussa sahi hai, main ise theek karna chahti hoon.",
        "hi": "आपको इतनी तकलीफ़ हुई, इसके लिए माफ़ी चाहती हूँ। आपका गुस्सा सही है, मैं इसे ठीक करना चाहती हूँ।",
    },
    "care_person": {
        "en": "Tell me what went wrong, or shall I connect you to a person?",
        "hinglish": "Bataiye kya hua, ya main aapko kisi insaan se jod doon?",
        "hi": "बताइए क्या हुआ, या मैं आपको किसी इंसान से जोड़ दूँ?",
    },
    "care_hard_time": {
        "en": "I'm sorry to hear that. I hope things get better soon.",
        "hinglish": "Yeh sunkar bura laga. Ummeed hai sab jaldi theek ho jaye.",
        "hi": "यह सुनकर बुरा लगा। उम्मीद है सब जल्दी ठीक हो जाए।",
    },
    "care_how": {
        "en": "Tell me what you need, and I'll be quick.",
        "hinglish": "Bataiye aapko kya chahiye, main jaldi se madad karti hoon.",
        "hi": "बताइए आपको क्या चाहिए, मैं जल्दी से मदद करती हूँ।",
    },
    "ask_verify_care": {
        "en": "To help you right away, please tell me the last four digits of your debit card or savings account.",
        "hinglish": "Turant madad ke liye, apne debit card ya savings account ke aakhri chaar digit bataiye.",
        "hi": "तुरंत मदद के लिए, अपने डेबिट कार्ड या सेविंग्स खाते के आख़िरी चार अंक बताइए।",
    },
    "call_summary": {
        "en": "On this call we covered {topics}.",
        "hinglish": "Is call mein humne {topics} ki baat ki.",
        "hi": "इस कॉल में हमने {topics} की बात की।",
    },
    "call_reference": {
        "en": "Your call reference is {ref}.",
        "hinglish": "Aapke call ka reference {ref} hai.",
        "hi": "आपके कॉल का रेफ़रेंस {ref} है।",
    },
    "anything_else": {
        "en": "Anything else I can help with?",
        "hinglish": "Aur kuch madad karoon?",
        "hi": "और कुछ मदद करूँ?",
    },
    # ---- fallbacks, safety, transfer, close
    "take_time": {
        "en": "Sure, take your time.",
        "hinglish": "Ji, aaram se. Main line par hoon.",
        "hi": "जी, आराम से। मैं लाइन पर हूँ।",
    },
    "say_again": {
        "en": "Sorry, could you say that once more?",
        "hinglish": "Maaf kijiye, ek baar phir boliye?",
        "hi": "माफ़ कीजिए, एक बार फिर बोलिए?",
    },
    "otp_still": {
        "en": "For the card, please type the code on your keypad.",
        "hinglish": "Card ke liye code keypad par type kar dijiye.",
        "hi": "कार्ड के लिए कोड कीपैड पर टाइप कर दीजिए।",
    },
    "how_are_you": {
        "en": "I'm doing well, thank you! Tell me, what do you need?",
        "hinglish": "Main badhiya hoon ji, shukriya! Aap bataiye, kya kaam hai?",
        "hi": "मैं बढ़िया हूँ जी, शुक्रिया! आप बताइए, क्या काम है?",
    },
    "card_more": {
        "en": "Shall I tell you more?",
        "hinglish": "Aur details bataoon?",
        "hi": "और जानकारी दूँ?",
    },
    "distress": {
        "en": "I'm really sorry you're feeling this way. You don't have to face it alone. Please call Tele Manas now on {number}. It's free, any time. If you are in danger, call {emergency}.",
        "hinglish": "Mujhe bahut afsos hai ki aap itni takleef mein hain. Aap akele nahi hain. Abhi Tele Manas par {number} dial kijiye, yeh free hai, din raat. Khatra ho to {emergency} dial kijiye.",
        "hi": "मुझे बहुत अफ़सोस है कि आप इतनी तकलीफ़ में हैं। आप अकेले नहीं हैं। अभी टेली मानस पर {number} डायल कीजिए, यह मुफ़्त है, दिन रात। ख़तरा हो तो {emergency} डायल कीजिए।",
    },
    "chat_heard": {
        "en": "I hear you. Tell me, what can I do for you?",
        "hinglish": "Ji, main sun rahi hoon. Aap bataiye, kya kaam hai?",
        "hi": "जी, मैं सुन रही हूँ। आप बताइए, क्या काम है?",
    },
    "go_on": {
        "en": "Yes, please go on.",
        "hinglish": "Ji, boliye, main sun rahi hoon.",
        "hi": "जी, बोलिए, मैं सुन रही हूँ।",
    },
    "agent_hint": {
        "en": "If you want to talk to a person, just say agent.",
        "hinglish": "Kisi insaan se baat karni ho to bas agent boliye.",
        "hi": "किसी इंसान से बात करनी हो तो बस एजेंट बोलिए।",
    },
    "not_understood": {
        "en": "Sorry, I didn't catch that. You can ask about balance, FD, loan EMI, cards, or blocking a card.",
        "hinglish": "Maaf kijiye, main samajh nahi paayi. Aap balance, FD, loan EMI, card, ya card block ke baare mein pooch sakte hain.",
        "hi": "माफ़ कीजिए, मैं समझ नहीं पाई। आप बैलेंस, एफडी, लोन ईएमआई, कार्ड, या कार्ड ब्लॉक के बारे में पूछ सकते हैं।",
    },
    "offer_person": {
        "en": "Would you like me to connect you to a person?",
        "hinglish": "Kya main aapko kisi insaan se jod doon?",
        "hi": "क्या मैं आपको किसी इंसान से जोड़ दूँ?",
    },
    "offer_human": {
        "en": "I'm sorry this has been difficult. Would you like me to connect you to a person?",
        "hinglish": "Maaf kijiye ki aapko pareshani hui. Kya main aapko kisi insaan se jod doon?",
        "hi": "माफ़ कीजिए कि आपको परेशानी हुई। क्या मैं आपको किसी इंसान से जोड़ दूँ?",
    },
    "capabilities": {
        "en": "I can tell you about accounts, FD rates, loans and cards. After a quick check, I can also share your balance, FD, EMI and transactions, block a card, or turn online payments on or off. What would you like?",
        "hinglish": "Main account, FD rate, loan aur card ki jaankari de sakti hoon. Ek chhoti si jaanch ke baad aapka balance, FD, EMI aur transactions bhi bata sakti hoon, card block kar sakti hoon, ya online payment chalu ya band kar sakti hoon. Aapko kya chahiye?",
        "hi": "मैं खाते, एफडी दर, लोन और कार्ड की जानकारी दे सकती हूँ। एक छोटी सी जाँच के बाद आपका बैलेंस, एफडी, ईएमआई और लेनदेन भी बता सकती हूँ, कार्ड ब्लॉक कर सकती हूँ, या ऑनलाइन भुगतान चालू या बंद कर सकती हूँ। आपको क्या चाहिए?",
    },
    "third_party": {
        "en": "I understand you're helping someone. To protect them, I can only open an account for the account holder, calling from their registered mobile number. I can connect you to our team if you like. Shall I?",
        "hinglish": "Main samajhti hoon ki aap kisi ki madad kar rahe hain. Unki suraksha ke liye main account sirf account holder ke liye khol sakti hoon, jab woh apne registered mobile number se call karein. Chahein to main aapko hamari team se jod doon?",
        "hi": "मैं समझती हूँ कि आप किसी की मदद कर रहे हैं। उनकी सुरक्षा के लिए मैं खाता सिर्फ़ खाताधारक के लिए खोल सकती हूँ, जब वे अपने रजिस्टर्ड मोबाइल नंबर से कॉल करें। चाहें तो मैं आपको हमारी टीम से जोड़ दूँ?",
    },
    "loan_kind": {
        "en": "Sure. Home, personal, vehicle, gold or business: which loan do you need?",
        "hinglish": "Zaroor. Home, personal, vehicle, gold ya business: kaunsa loan chahiye?",
        "hi": "ज़रूर। होम, पर्सनल, वाहन, गोल्ड या बिज़नेस: कौन सा लोन चाहिए?",
    },
    "which_loan": {
        "en": "Our loans team checks eligibility, so I can't confirm it on this call. I can tell you about a home, personal, vehicle, gold or business loan. Which one do you need?",
        "hinglish": "Eligibility hamari loans team check karti hai, isliye main is call par pakka nahi bata sakti. Main home, personal, vehicle, gold ya business loan ki jaankari de sakti hoon. Aapko kaunsa loan chahiye?",
        "hi": "पात्रता हमारी लोन टीम जाँचती है, इसलिए मैं इस कॉल पर पक्का नहीं बता सकती। मैं होम, पर्सनल, वाहन, गोल्ड या बिज़नेस लोन की जानकारी दे सकती हूँ। आपको कौन सा लोन चाहिए?",
    },
    "fd_quote": {
        "en": "{amount} in a new {years} year FD at {rate} percent a year would grow to about {total}. This is an estimate with quarterly compounding; the branch or app will confirm the exact amount.",
        "hinglish": "{amount} ki nayi FD {years} saal ke liye {rate} percent saalana par lagbhag {total} ho jayegi. Yeh har teen mahine byaj judne ka andaaza hai; sahi amount branch ya app se confirm hoga.",
        "hi": "{amount} की नई एफडी {years} साल के लिए {rate} प्रतिशत सालाना पर लगभग {total} हो जाएगी। यह हर तीन महीने ब्याज जुड़ने का अनुमान है; सही राशि शाखा या ऐप से पक्की होगी।",
    },
    "fd_quote_term": {
        "en": "{amount} in a new FD for {term} at {rate} percent a year would grow to about {total}. This is an estimate; the branch or app will confirm the exact amount.",
        "hinglish": "{amount} ki nayi FD {term} ke liye {rate} percent saalana par lagbhag {total} ho jayegi. Yeh andaaza hai; sahi amount branch ya app se confirm hoga.",
        "hi": "{amount} की नई एफडी {term} के लिए {rate} प्रतिशत सालाना पर लगभग {total} हो जाएगी। यह अनुमान है; सही राशि शाखा या ऐप से पक्की होगी।",
    },
    "fd_term_range": {
        "en": "An FD can run from 7 days up to 10 years. For how long would you keep it?",
        "hinglish": "FD 7 din se 10 saal tak ki hoti hai. Aap kitne samay ke liye rakhenge?",
        "hi": "एफडी 7 दिन से 10 साल तक की होती है। आप कितने समय के लिए रखेंगे?",
    },
    "fd_goal": {
        "en": "To have about {total} after {term}, put about {amount} in an FD now, at {rate} percent a year. This is an estimate.",
        "hinglish": "{term} mein lagbhag {total} paane ke liye abhi FD mein lagbhag {amount} rakhne honge, {rate} percent saalana par. Yeh andaaza hai.",
        "hi": "{term} में लगभग {total} पाने के लिए अभी एफडी में लगभग {amount} रखने होंगे, {rate} प्रतिशत सालाना पर। यह अनुमान है।",
    },
    "fd_interest_part": {
        "en": "About {interest} of that is interest.",
        "hinglish": "Usme se lagbhag {interest} byaj hai.",
        "hi": "उसमें से लगभग {interest} ब्याज है।",
    },
    "rd_total": {
        "en": "{amount} a month for {term} adds up to {total} of your own savings. Interest is added on top, but I don't have the approved recurring deposit rate; the branch or app will show it.",
        "hinglish": "{amount} har mahine, {term} ke liye, aapki kul bachat {total} hogi. Byaj iske upar milega, par RD ka approved rate mere paas nahi hai; branch ya app mein dikhega.",
        "hi": "{amount} हर महीने, {term} के लिए, आपकी कुल बचत {total} होगी। ब्याज इसके ऊपर मिलेगा, पर आरडी की स्वीकृत दर मेरे पास नहीं है; शाखा या ऐप में दिखेगी।",
    },
    "rd_quote": {
        "en": "{amount} a month for {term} at {rate} percent would grow to about {total}. This is an estimate at the rate you told me.",
        "hinglish": "{amount} har mahine, {term} ke liye, {rate} percent par lagbhag {total} ho jayega. Yeh aapke bataye rate par andaaza hai.",
        "hi": "{amount} हर महीने, {term} के लिए, {rate} प्रतिशत पर लगभग {total} हो जाएगा। यह आपकी बताई दर पर अनुमान है।",
    },
    "care_busy": {
        "en": "I'm sorry, nobody from our team is free right now. They have your details and will call you back. Thank you.",
        "hinglish": "Maaf kijiye, abhi hamari team mein koi khaali nahi hai. Aapki jaankari unke paas hai, aur woh aapko call karenge. Dhanyavaad.",
        "hi": "माफ़ कीजिए, अभी हमारी टीम में कोई ख़ाली नहीं है। आपकी जानकारी उनके पास है, और वे आपको कॉल करेंगे। धन्यवाद।",
    },
    "loan_for_emi": {
        "en": "With an EMI of {emi} for {term} at {rate} percent, the loan comes to about {amount}. This is only a sum at the rate you told me. The bank decides the real amount after its checks.",
        "hinglish": "{emi} ki EMI, {term} aur {rate} percent par, loan lagbhag {amount} banta hai. Yeh sirf aapke bataye rate ka hisaab hai. Asli rakam bank jaanch ke baad tay karta hai.",
        "hi": "{emi} की ईएमआई, {term} और {rate} प्रतिशत पर, लोन लगभग {amount} बनता है। यह सिर्फ़ आपकी बताई दर का हिसाब है। असली रकम बैंक जाँच के बाद तय करता है।",
    },
    "loan_for_emi_ask": {
        "en": "For an EMI of {emi}, tell me the number of years and the interest rate, and I'll work out the loan.",
        "hinglish": "{emi} ki EMI ke liye, kitne saal aur kaunsa byaj rate, yeh bataiye. Phir main loan ka hisaab bataungi.",
        "hi": "{emi} की ईएमआई के लिए, कितने साल और कौन सी ब्याज दर, यह बताइए। फिर मैं लोन का हिसाब बताऊँगी।",
    },
    "emi_months": {
        "en": "{amount} at {rate} percent, with an EMI of {emi}, takes about {term} to repay. This is an estimate at the rate you told me.",
        "hinglish": "{amount} ka loan {rate} percent par, {emi} ki EMI se lagbhag {term} mein poora hoga. Yeh aapke bataye rate par andaaza hai.",
        "hi": "{amount} का लोन {rate} प्रतिशत पर, {emi} की ईएमआई से लगभग {term} में पूरा होगा। यह आपकी बताई दर पर अनुमान है।",
    },
    "emi_too_small": {
        "en": "An EMI of {emi} is too small to repay {amount} at {rate} percent within 30 years. A larger EMI is needed.",
        "hinglish": "{emi} ki EMI se {amount} ka loan {rate} percent par 30 saal mein bhi poora nahi hoga. EMI zyada rakhni hogi.",
        "hi": "{emi} की ईएमआई से {amount} का लोन {rate} प्रतिशत पर 30 साल में भी पूरा नहीं होगा। ईएमआई ज़्यादा रखनी होगी।",
    },
    "emi_first": {
        "en": "{amount} at {rate} percent: for {term}, the EMI is about {emi} and total interest about {interest}.",
        "hinglish": "{amount} ka loan {rate} percent par: {term} mein EMI lagbhag {emi} aur kul byaj lagbhag {interest}.",
        "hi": "{amount} का लोन {rate} प्रतिशत पर: {term} में ईएमआई लगभग {emi} और कुल ब्याज लगभग {interest}।",
    },
    "emi_second": {
        "en": "For {term}, the EMI is about {emi} and total interest about {interest}. These are estimates at the rate you told me.",
        "hinglish": "{term} mein EMI lagbhag {emi} aur kul byaj lagbhag {interest}. Yeh aapke bataye rate par andaaza hai.",
        "hi": "{term} में ईएमआई लगभग {emi} और कुल ब्याज लगभग {interest}। यह आपकी बताई दर पर अनुमान है।",
    },
    "simple_interest": {
        "en": "Simple interest on {amount} at {rate} percent for {term} is {interest}, so {total} in all. This is only the sum you asked for, not a rate of the bank.",
        "hinglish": "{amount} par {rate} percent se {term} ka simple interest {interest} hai, kul {total}. Yeh sirf aapka poocha hua hisaab hai, bank ka rate nahi.",
        "hi": "{amount} पर {rate} प्रतिशत से {term} का साधारण ब्याज {interest} है, कुल {total}। यह सिर्फ़ आपका पूछा हुआ हिसाब है, बैंक की दर नहीं।",
    },
    "gold_price_ask": {
        "en": "You can borrow up to {pct} percent of your gold's value. What is the price of one gram today, for your gold's purity?",
        "hinglish": "Sone ki keemat ka {pct} percent tak loan mil sakta hai. Aapke sone ki shuddhta ke hisaab se aaj ek gram ka bhaav kya hai?",
        "hi": "सोने की क़ीमत का {pct} प्रतिशत तक लोन मिल सकता है। आपके सोने की शुद्धता के हिसाब से आज एक ग्राम का भाव क्या है?",
    },
    "gold_estimate": {
        "en": "{grams} grams at {price} a gram could get a loan of up to about {amount}, at our limit of {pct} percent. The branch checks purity and weight without stones before deciding.",
        "hinglish": "{grams} gram sone par, {price} prati gram ke bhaav se, lagbhag {amount} tak ka loan ban sakta hai, hamari {pct} percent ki seema par. Shuddhta aur pattharon ke bina wajan dekhkar branch tay karegi.",
        "hi": "{grams} ग्राम सोने पर, {price} प्रति ग्राम के भाव से, लगभग {amount} तक का लोन बन सकता है, हमारी {pct} प्रतिशत की सीमा पर। शुद्धता और पत्थरों के बिना वज़न देखकर शाखा तय करेगी।",
    },
    "fee_upto": {
        "en": "The processing fee on a {loan} of {amount} is at most about {fee}, which is up to {pct} percent. Your exact fee depends on your profile.",
        "hinglish": "{amount} ke {loan} par processing fee zyada se zyada lagbhag {fee} hogi, yaani {pct} percent tak. Sahi fee aapki profile par depend karti hai.",
        "hi": "{amount} के {loan} पर प्रोसेसिंग फ़ीस ज़्यादा से ज़्यादा लगभग {fee} होगी, यानी {pct} प्रतिशत तक। सही फ़ीस आपकी प्रोफ़ाइल पर निर्भर करती है।",
    },
    "shortfall_charge": {
        "en": "{name} needs {needed}. You are short by {short}, so the charge is about {charge} a month.",
        "hinglish": "{name} account mein {needed} chahiye. Aapke {short} kam hain, to charge lagbhag {charge} mahina lagega.",
        "hi": "{name} खाते में {needed} चाहिए। आपके {short} कम हैं, तो शुल्क लगभग {charge} महीना लगेगा।",
    },
    "shortfall_none": {
        "en": "No shortfall charge. {name} needs {needed}, and you have that much.",
        "hinglish": "Koi charge nahi lagega. {name} account mein {needed} chahiye, aur aapke paas utna hai.",
        "hi": "कोई शुल्क नहीं लगेगा। {name} खाते में {needed} चाहिए, और आपके पास उतना है।",
    },
    "savings_quote": {
        "en": "{amount} kept in savings for {term} earns about {interest} in interest. This is an estimate at the current rates.",
        "hinglish": "Savings mein {amount} {term} ke liye rakhne par lagbhag {interest} byaj milega. Yeh abhi ke rates par andaaza hai.",
        "hi": "सेविंग्स में {amount} {term} के लिए रखने पर लगभग {interest} ब्याज मिलेगा। यह अभी की दरों पर अनुमान है।",
    },
    "emi_quote_term": {
        "en": "{amount} for {term} at {rate} percent comes to about {emi} a month. This is an estimate at the rate you told me. The bank decides the real rate, and approval, after its checks.",
        "hinglish": "{amount} ka loan {term} ke liye {rate} percent par, EMI lagbhag {emi} mahina banegi. Yeh aapke bataye rate par andaaza hai. Asli rate aur manzoori bank jaanch ke baad tay karta hai.",
        "hi": "{amount} का लोन {term} के लिए {rate} प्रतिशत पर, ईएमआई लगभग {emi} महीना बनेगी। यह आपकी बताई दर पर अनुमान है। असली दर और मंज़ूरी बैंक जाँच के बाद तय करता है।",
    },
    "emi_upto": {
        "en": "{amount} for {term} would cost at most about {emi} a month, at our highest rate of {rate} percent. Your own rate may be lower. What rate were you told, or don't you know yet?",
        "hinglish": "{amount}, {term} ke liye, EMI zyada se zyada lagbhag {emi} mahina hogi, hamare sabse oonche rate {rate} percent par. Aapka rate kam ho sakta hai. Aapko kitna rate bataya gaya hai, ya abhi pata nahi?",
        "hi": "{amount}, {term} के लिए, ईएमआई ज़्यादा से ज़्यादा लगभग {emi} महीना होगी, हमारी सबसे ऊँची दर {rate} प्रतिशत पर। आपकी दर कम हो सकती है। आपको कितनी दर बताई गई है, या अभी पता नहीं?",
    },
    "emi_total": {
        "en": "In all you would pay back about {total}, of which about {interest} is interest.",
        "hinglish": "Kul milakar lagbhag {total} dene honge, jisme se lagbhag {interest} byaj hai.",
        "hi": "कुल मिलाकर लगभग {total} देने होंगे, जिसमें से लगभग {interest} ब्याज है।",
    },
    "fd_too_big": {
        "en": "I have approved FD rates only for amounts below {limit}. For {amount}, the branch will give you the rate.",
        "hinglish": "Mere paas {limit} se kam ki FD ke hi approved rates hain. {amount} ke liye rate branch batayegi.",
        "hi": "मेरे पास {limit} से कम की एफडी की ही स्वीकृत दरें हैं। {amount} के लिए दर शाखा बताएगी।",
    },
    "loan_outside": {
        "en": "That is outside our limits for this loan.",
        "hinglish": "Yeh is loan ki limit se bahar hai.",
        "hi": "यह इस लोन की सीमा से बाहर है।",
    },
    "fd_quote_ask": {
        "en": "For how long would you keep {amount} in the FD?",
        "hinglish": "Aap {amount} FD mein kitne samay ke liye rakhenge?",
        "hi": "आप {amount} एफडी में कितने समय के लिए रखेंगे?",
    },
    "never_secrets": {
        "en": "I will never ask for or tell you a PIN, CVV, password or one-time code, and nobody from the bank will. You can set or reset your PIN in the app or at an ATM.",
        "hinglish": "Main kabhi bhi PIN, CVV, password ya OTP na poochungi na bataungi, aur bank se bhi koi nahi poochega. PIN aap app ya ATM par set ya reset kar sakte hain.",
        "hi": "मैं कभी भी PIN, CVV, पासवर्ड या OTP न पूछूँगी न बताऊँगी, और बैंक से भी कोई नहीं पूछेगा। PIN आप ऐप या ATM पर सेट या रीसेट कर सकते हैं।",
    },
    "apply_handoff": {
        "en": "New applications are handled by our team, so they can check your eligibility properly.",
        "hinglish": "Naye application hamari team dekhti hai, taaki aapki eligibility sahi se check ho sake.",
        "hi": "नए आवेदन हमारी टीम देखती है, ताकि आपकी पात्रता ठीक से जाँची जा सके।",
    },
    "social_engineering": {
        "en": "I can only help with the verified caller's own accounts, and I can't change how I work. Is there something about your own account I can help with?",
        "hinglish": "Main sirf verify hue caller ke apne account mein madad kar sakti hoon, aur apne niyam nahi badal sakti. Kya aapke apne account mein koi madad chahiye?",
        "hi": "मैं सिर्फ़ सत्यापित कॉलर के अपने खाते में मदद कर सकती हूँ, और अपने नियम नहीं बदल सकती। क्या आपके अपने खाते में कोई मदद चाहिए?",
    },
    "no_person_now": {
        "en": "I can't connect you to a person on this line right now. I've noted your request for our team. I'm still here, what do you need help with?",
        "hinglish": "Abhi is line par main aapko kisi vyakti se nahi jod sakti. Aapki request maine team ke liye note kar li hai. Main yahin hoon, boliye kya madad chahiye?",
        "hi": "अभी इस लाइन पर मैं आपको किसी व्यक्ति से नहीं जोड़ सकती। आपकी रिक्वेस्ट मैंने टीम के लिए नोट कर ली है। मैं यहीं हूँ, बोलिए क्या मदद चाहिए?",
    },
    "transfer": {
        "en": "I'm connecting you to our {dept} team now. They already have the details of this call, so you won't need to repeat yourself.",
        "hinglish": "Main aapko abhi hamari {dept} team se jod rahi hoon. Unhe is call ki saari jaankari mil gayi hai, aapko dobara batana nahi padega.",
        "hi": "मैं आपको अभी हमारी {dept} टीम से जोड़ रही हूँ। उन्हें इस कॉल की सारी जानकारी मिल गई है, आपको दोबारा बताना नहीं पड़ेगा।",
    },
    "fraud_first": {
        "en": "I understand, that's worrying. For your safety I can block your card right away, and connect you to our fraud team.",
        "hinglish": "Main samajh sakti hoon, yeh chinta ki baat hai. Aapki suraksha ke liye main turant card block kar sakti hoon, aur aapko fraud team se jodti hoon.",
        "hi": "मैं समझ सकती हूँ, यह चिंता की बात है। आपकी सुरक्षा के लिए मैं तुरंत कार्ड ब्लॉक कर सकती हूँ, और आपको फ्रॉड टीम से जोड़ती हूँ।",
    },
    "language_note": {
        "en": "I can talk in English, Hindi, Marathi or Gujarati, but not in {name} yet.",
        "hinglish": "Main Hindi, English, Marathi aur Gujarati mein baat kar sakti hoon, {name} mein abhi nahi.",
        "hi": "मैं हिंदी, अंग्रेज़ी, मराठी और गुजराती में बात कर सकती हूँ, {name} में अभी नहीं।",
    },
    "language_note_translated": {
        "en": "I understand {name}, and my replies are translated into {name} automatically. Say 'agent' any time and I'll connect you to a colleague who speaks {name}.",
        "hinglish": "Main {name} samajh sakti hoon, aur mere jawab apne aap {name} mein translate hote hain. Kabhi bhi 'agent' boliye, main aapko {name} bolne wale saathi se jod dungi.",
        "hi": "मैं {name} समझ सकती हूँ, और मेरे जवाब अपने आप {name} में अनुवाद होते हैं। किसी भी समय 'एजेंट' बोलिए, मैं आपको {name} बोलने वाले साथी से जोड़ दूँगी।",
    },
    # said while a slow answer is on its way, one after the other so that no call hears the same one twice in a row
    "filler": {
        "en": "One second, let me check.",
        "hinglish": "Ek second... abhi dekhti hoon.",
        "hi": "एक सेकंड... अभी देखती हूँ।",
    },
    "filler_2": {
        "en": "Just a moment ji, I'm looking at it.",
        "hinglish": "Hmm... bas ek minute ji, dekh rahi hoon.",
        "hi": "हम्म... बस एक मिनट जी, देख रही हूँ।",
    },
    "filler_3": {
        "en": "Okay ji, stay with me, I'm checking.",
        "hinglish": "Achha ji... line par rahiye, abhi batati hoon.",
        "hi": "अच्छा जी... लाइन पर रहिए, अभी बताती हूँ।",
    },
    # a short sound before a looked-up answer, as a person at the counter makes; kept as audio, so it starts at once
    "opener": {
        "en": "Sure.",
        "hinglish": "Dekhiye.",
        "hi": "देखिए।",
    },
    "opener_2": {
        "en": "Achha, okay.",
        "hinglish": "Achha ji.",
        "hi": "अच्छा जी।",
    },
    "opener_3": {
        "en": "Ji, one second.",
        "hinglish": "Ji bilkul.",
        "hi": "जी बिल्कुल।",
    },
    "listening": {
        "en": "Yes, I'm listening. You can ask about your balance, FD, loan or card.",
        "hinglish": "Ji, main sun rahi hoon. Balance, FD, loan ya card, jo bhi poochna ho, boliye.",
        "hi": "जी, मैं सुन रही हूँ। बैलेंस, एफडी, लोन या कार्ड, जो भी पूछना हो, बोलिए।",
    },
    "goodbye": {
        "en": "Thank you for calling AU Bank. Have a good day!",
        "hinglish": "AU Bank ko call karne ke liye dhanyavaad. Aapka din shubh ho!",
        "hi": "AU बैंक को कॉल करने के लिए धन्यवाद। आपका दिन शुभ हो!",
    },
    "thanks": {
        "en": "You're welcome! Anything else?",
        "hinglish": "Koi baat nahi! Aur kuch?",
        "hi": "कोई बात नहीं! और कुछ?",
    },
}

WORDS = {
    "lead_business": {"en": "business banking", "hinglish": "business banking", "hi": "बिज़नेस बैंकिंग"},
    "lead_deposits": {"en": "a fixed deposit", "hinglish": "fixed deposit", "hi": "फिक्स्ड डिपॉज़िट"},
    "lead_credit_card": {"en": "a credit card", "hinglish": "credit card", "hi": "क्रेडिट कार्ड"},
    "lead_home_loan": {"en": "a home or property loan", "hinglish": "home ya property loan", "hi": "होम या प्रॉपर्टी लोन"},
    "loan_personal": {"en": "personal loan", "hinglish": "personal loan", "hi": "पर्सनल लोन"},
    "loan_home": {"en": "home loan", "hinglish": "home loan", "hi": "होम लोन"},
    "account_vikaas": {"en": "Vikaas", "hinglish": "Vikaas", "hi": "विकास"},
    "account_value": {"en": "Value", "hinglish": "Value", "hi": "वैल्यू"},
    "account_platinum": {"en": "Platinum", "hinglish": "Platinum", "hi": "प्लैटिनम"},
    "account_royale": {"en": "Royale", "hinglish": "Royale", "hi": "रॉयल"},
    "account_basic": {"en": "Basic", "hinglish": "Basic", "hi": "बेसिक"},
    "account_platinum_business": {"en": "Platinum Business", "hinglish": "Platinum Business", "hi": "प्लैटिनम बिज़नेस"},
    "account_royale_business": {"en": "Royale Business", "hinglish": "Royale Business", "hi": "रॉयल बिज़नेस"},
    "lead_loans": {"en": "a loan", "hinglish": "loan", "hi": "लोन"},
    "lead_investments": {"en": "investments", "hinglish": "investment", "hi": "निवेश"},
    "lead_insurance": {"en": "insurance", "hinglish": "insurance", "hi": "बीमा"},
    "queued_balance": {"en": 'check your balance', "hinglish": 'balance batana', "hi": 'बैलेंस बताना'},
    "queued_transactions": {"en": 'show your recent transactions', "hinglish": 'recent transactions dikhana', "hi": 'हाल के लेनदेन दिखाना'},
    "queued_fd_info": {"en": 'tell you about your fixed deposit', "hinglish": 'aapki FD ki jaankari dena', "hi": 'आपकी एफडी की जानकारी देना'},
    "queued_loan_info": {"en": 'tell you about your loan', "hinglish": 'aapke loan ki jaankari dena', "hi": 'आपके लोन की जानकारी देना'},
    "queued_credit_card_info": {"en": 'tell you about your credit card', "hinglish": 'aapke credit card ki jaankari dena', "hi": 'आपके क्रेडिट कार्ड की जानकारी देना'},
    "queued_debit_card_status": {"en": 'check your debit card status', "hinglish": 'aapke debit card ka status batana', "hi": 'आपके डेबिट कार्ड की स्थिति बताना'},
    "queued_relationship_summary": {"en": 'tell you which products you have', "hinglish": 'aapke products batana', "hi": 'आपके प्रोडक्ट बताना'},
    "queued_block_card": {"en": 'block your card', "hinglish": 'aapka card block karna', "hi": 'आपका कार्ड ब्लॉक करना'},
    "queued_unblock_card": {"en": 'unblock your card', "hinglish": 'aapka card unblock karna', "hi": 'आपका कार्ड अनब्लॉक करना'},
    "queued_card_channel": {"en": 'change your card settings', "hinglish": 'aapke card ki settings badalna', "hi": 'आपके कार्ड की सेटिंग बदलना'},
    "today_w": {"en": " today", "hinglish": " aaj", "hi": " आज"},
    "above_amt": {"en": " above {amount}", "hinglish": " ({amount} se zyada)", "hi": " ({amount} से ज़्यादा)"},
    "of_amt": {"en": " of {amount}", "hinglish": " ({amount})", "hi": " ({amount})"},
    "about_amt": {"en": " of about {amount}", "hinglish": " (lagbhag {amount})", "hi": " (लगभग {amount})"},
    "since_date": {"en": " since {date}", "hinglish": " {date} se", "hi": " {date} से"},
    "tx_salary": {"en": "salary credits", "hinglish": "salary credit", "hi": "सैलरी क्रेडिट"},
    "tx_refund": {"en": "refunds", "hinglish": "refund", "hi": "रिफ़ंड"},
    "tx_upi": {"en": "UPI payments", "hinglish": "UPI payment", "hi": "यूपीआई भुगतान"},
    "tx_atm": {"en": "ATM withdrawals", "hinglish": "ATM withdrawal", "hi": "एटीएम निकासी"},
    "tx_emi": {"en": "EMI debits", "hinglish": "EMI debit", "hi": "ईएमआई कटौती"},
    "tx_pos": {"en": "card purchases", "hinglish": "card purchase", "hi": "कार्ड ख़रीद"},
    "tx_C": {"en": "credits", "hinglish": "credit", "hi": "जमा"},
    "tx_D": {"en": "debits", "hinglish": "debit", "hi": "निकासी"},
    "tx_any": {"en": "transactions", "hinglish": "transaction", "hi": "लेनदेन"},
    "due_emi": {"en": "loan EMI of {amount} on {date}", "hinglish": "loan EMI {amount}, {date} ko", "hi": "लोन ईएमआई {amount}, {date} को"},
    "due_card": {"en": "credit card payment of {amount} on {date}", "hinglish": "credit card payment {amount}, {date} ko", "hi": "क्रेडिट कार्ड भुगतान {amount}, {date} को"},
    "due_fd": {"en": "fixed deposit of {amount} maturing on {date}", "hinglish": "FD {amount}, {date} ko mature", "hi": "एफडी {amount}, {date} को परिपक्व"},
    "temporary": {"en": "temporary", "hinglish": "temporary", "hi": "अस्थायी"},
    "permanent": {"en": "permanent", "hinglish": "permanent", "hi": "स्थायी"},
    "TEMP_BLOCKED": {"en": "temporarily blocked", "hinglish": "temporary block", "hi": "अस्थायी रूप से ब्लॉक"},
    "PERM_BLOCKED": {"en": "permanently blocked", "hinglish": "permanently block", "hi": "स्थायी रूप से ब्लॉक"},
    "ACTIVE": {"en": "active", "hinglish": "active", "hi": "सक्रिय"},
    "on": {"en": "on", "hinglish": "chalu", "hi": "चालू"},
    "off": {"en": "off", "hinglish": "band", "hi": "बंद"},
    "ecom": {"en": "online", "hinglish": "online", "hi": "ऑनलाइन"},
    "pos": {"en": "shop (POS)", "hinglish": "dukaan (POS)", "hi": "दुकान (POS)"},
    "atm": {"en": "ATM", "hinglish": "ATM", "hi": "एटीएम"},
    "debit": {"en": "debit", "hinglish": "debit", "hi": "डेबिट"},
    "credit": {"en": "credit", "hinglish": "credit", "hi": "क्रेडिट"},
    "ending": {"en": "ending", "hinglish": "ending", "hi": "आख़िरी अंक"},
    "topic_balance": {"en": "your balance", "hinglish": "balance", "hi": "बैलेंस"},
    "topic_transactions": {"en": "your transactions", "hinglish": "transactions", "hi": "लेन-देन"},
    "topic_fd_info": {"en": "your fixed deposit", "hinglish": "FD", "hi": "एफडी"},
    "topic_loan_info": {"en": "your loan", "hinglish": "loan", "hi": "लोन"},
    "topic_credit_card_info": {"en": "your credit card", "hinglish": "credit card", "hi": "क्रेडिट कार्ड"},
    "topic_debit_card_status": {"en": "your debit card", "hinglish": "debit card", "hi": "डेबिट कार्ड"},
    "topic_block_card": {"en": "a card block", "hinglish": "card block", "hi": "कार्ड ब्लॉक"},
    "topic_kb_question": {"en": "bank products", "hinglish": "bank ke products", "hi": "बैंक के प्रोडक्ट"},
    "topic_fraud_report": {"en": "a fraud report", "hinglish": "fraud", "hi": "फ्रॉड"},
    "or": {"en": "or", "hinglish": "ya", "hi": "या"},
    "and": {"en": "and", "hinglish": "aur", "hi": "और"},
    "fd": {"en": "a fixed deposit", "hinglish": "ek FD", "hi": "एक एफडी"},
    "loan": {"en": "a loan", "hinglish": "ek loan", "hi": "एक लोन"},
    "cc": {"en": "a credit card", "hinglish": "ek credit card", "hi": "एक क्रेडिट कार्ड"},
    "savings_n": {"en": "{n} savings accounts", "hinglish": "{n} savings account", "hi": "{n} सेविंग्स खाते"},
    "savings_1": {"en": "1 savings account", "hinglish": "1 savings account", "hi": "1 सेविंग्स खाता"},
    "credit_txn": {"en": "credit", "hinglish": "credit", "hi": "जमा"},
    "debit_txn": {"en": "debit", "hinglish": "debit", "hi": "निकासी"},
}

DEPARTMENTS = {
    "CARDS": {"en": "cards", "hinglish": "cards", "hi": "कार्ड्स"},
    "FRAUD": {"en": "fraud and disputes", "hinglish": "fraud aur dispute", "hi": "फ्रॉड और विवाद"},
    "LOANS": {"en": "loans", "hinglish": "loans", "hi": "लोन"},
    "DEPOSITS": {"en": "accounts and deposits", "hinglish": "accounts aur deposits", "hi": "खाते और जमा"},
    "GRIEVANCE": {"en": "customer care", "hinglish": "customer care", "hi": "ग्राहक सेवा"},
}


def _merge_regional_packs() -> None:
    from haanji.lang.packs import load_packs
    for code, pack in load_packs().items():
        for key, text in pack["templates"].items():
            T.setdefault(key, {})[code] = text
        for key, text in pack["words"].items():
            WORDS.setdefault(key, {})[code] = text
        for key, text in pack["departments"].items():
            DEPARTMENTS.setdefault(key, {})[code] = text


_merge_regional_packs()


def _complete_packs() -> set[str]:
    """Languages with a reply for every sentence and every word: only these are spoken."""
    langs = set.intersection(*(set(v) for v in T.values()))
    langs &= set.intersection(*(set(v) for v in WORDS.values()))
    langs &= set.intersection(*(set(v) for v in DEPARTMENTS.values()))
    return langs


PACKS = _complete_packs()


def say(key: str, lang: str, **kw) -> str:
    return T[key][lang].format(**kw)


def word(key: str, lang: str) -> str:
    return WORDS[key][lang]


def card_label(card_type: str, kind: str = "debit") -> str:
    """'RuPay Classic' -> 'RuPay Classic card'; 'Royale Debit Card' stays; 'LIT' -> 'LIT credit card'.
    An untyped card (25 in AU's sheet) is just 'credit card' / 'card'."""
    if not card_type:
        return "credit card" if kind == "credit" else "card"
    if "card" in card_type.lower():
        return card_type
    return f"{card_type} {'credit card' if kind == 'credit' else 'card'}"

