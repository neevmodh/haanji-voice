"""Plain meanings of banking words, for "explain simply".

These are general meanings, not AU Bank facts, so they hold no figures. The answer itself is repeated in full after them:
a shortened answer could lose a condition or a risk line. Marathi and Gujarati are drafts awaiting native review.
"""
from __future__ import annotations

import re

TERMS: list[tuple[re.Pattern, dict[str, str]]] = [(re.compile(p, re.I), t) for p, t in [
    (r"premature|foreclosure|फोरक्लोज़र|प्रीमैच्योर", {
        "en": "Premature withdrawal or foreclosure means ending a deposit or a loan before its agreed date.",
        "hinglish": "Premature withdrawal ya foreclosure ka matlab hai deposit ya loan ko tay samay se pehle band karna.",
        "hi": "प्रीमैच्योर या फोरक्लोज़र का मतलब है जमा या लोन को तय समय से पहले बंद करना।",
        "mr": "प्रीमॅच्युअर किंवा फोरक्लोजर म्हणजे ठेव किंवा कर्ज ठरलेल्या वेळेआधी बंद करणे.",
        "gu": "પ્રીમેચ્યોર કે ફોરક્લોઝર એટલે થાપણ કે લોન નક્કી સમય પહેલાં બંધ કરવી."}),
    (r"\bfds?\b|fixed deposit|एफडी|फ़िक्स्ड डिपॉज़िट|मुदत ठेव|એફડી|ફિક્સ્ડ ડિપોઝિટ", {
        "en": "A fixed deposit is money you leave with the bank for a chosen time, and the bank pays you interest on it.",
        "hinglish": "Fixed deposit ka matlab hai paisa ek tay samay ke liye bank mein rakhna, aur bank uspar aapko byaj deta hai.",
        "hi": "फ़िक्स्ड डिपॉज़िट का मतलब है पैसा एक तय समय के लिए बैंक में रखना, और बैंक उस पर आपको ब्याज देता है।",
        "mr": "मुदत ठेव म्हणजे ठरावीक काळासाठी बँकेत ठेवलेले पैसे, ज्यावर बँक तुम्हाला व्याज देते.",
        "gu": "ફિક્સ્ડ ડિપોઝિટ એટલે નક્કી સમય માટે બેંકમાં મૂકેલા પૈસા, જેના પર બેંક તમને વ્યાજ આપે છે."}),
    (r"monthly balance|minimum balance|\bamb\b|मंथली बैलेंस|मिनिमम बैलेंस|मासिक बैलेंस|न्यूनतम बैलेंस", {
        "en": "Average monthly balance is the amount you keep in the account on a typical day of the month.",
        "hinglish": "Average monthly balance ka matlab hai mahine bhar mein account mein ausatan kitna paisa raha.",
        "hi": "औसत मासिक बैलेंस का मतलब है महीने भर में खाते में औसतन कितना पैसा रहा।",
        "mr": "सरासरी मासिक शिल्लक म्हणजे महिनाभरात खात्यात सरासरी किती पैसे होते.",
        "gu": "સરેરાશ માસિક બેલેન્સ એટલે મહિના દરમિયાન ખાતામાં સરેરાશ કેટલા પૈસા રહ્યા."}),
    (r"\bemis?\b|ईएमआई|ઇએમઆઇ|ઈએમઆઈ", {
        "en": "An EMI is the fixed amount you pay back on a loan every month.",
        "hinglish": "EMI woh tay rakam hai jo aap loan ke liye har mahine chukate hain.",
        "hi": "ईएमआई वह तय रकम है जो आप लोन के लिए हर महीने चुकाते हैं।",
        "mr": "ईएमआय म्हणजे कर्जासाठी दर महिन्याला भरायची ठरलेली रक्कम.",
        "gu": "ઇએમઆઇ એટલે લોન માટે દર મહિને ભરવાની નક્કી રકમ."}),
    (r"markup|मार्कअप", {
        "en": "Forex markup is an extra charge when you pay in another country's money.",
        "hinglish": "Forex markup woh extra charge hai jo doosre desh ki currency mein payment karne par lagta hai.",
        "hi": "फ़ॉरेक्स मार्कअप वह अतिरिक्त शुल्क है जो दूसरे देश की मुद्रा में भुगतान करने पर लगता है।",
        "mr": "फॉरेक्स मार्कअप म्हणजे दुसऱ्या देशाच्या चलनात पैसे देताना लागणारे जास्तीचे शुल्क.",
        "gu": "ફોરેક્સ માર્કઅપ એટલે બીજા દેશના ચલણમાં ચુકવણી કરતી વખતે લાગતો વધારાનો ચાર્જ."}),
    (r"mutual fund|म्यूचुअल फंड|म्यूचुअल फ़ंड|મ્યુચ્યુઅલ ફંડ", {
        "en": "A mutual fund collects money from many people and invests it. Its value can go up or down.",
        "hinglish": "Mutual fund bahut logon ka paisa milakar invest karta hai. Iski value badh bhi sakti hai aur ghat bhi.",
        "hi": "म्यूचुअल फंड बहुत लोगों का पैसा मिलाकर निवेश करता है। इसकी कीमत बढ़ भी सकती है और घट भी।",
        "mr": "म्युच्युअल फंड अनेक लोकांचे पैसे एकत्र करून गुंतवतो. त्याची किंमत वाढू किंवा कमी होऊ शकते.",
        "gu": "મ્યુચ્યુઅલ ફંડ ઘણા લોકોના પૈસા ભેગા કરીને રોકે છે. તેની કિંમત વધી કે ઘટી શકે છે."}),
    (r"\bdemat\b|डीमैट|ડીમેટ", {
        "en": "A demat account keeps your shares in electronic form.",
        "hinglish": "Demat account mein aapke shares electronic roop mein rakhe jaate hain.",
        "hi": "डीमैट खाते में आपके शेयर इलेक्ट्रॉनिक रूप में रखे जाते हैं।",
        "mr": "डीमॅट खात्यात तुमचे शेअर इलेक्ट्रॉनिक स्वरूपात ठेवले जातात.",
        "gu": "ડીમેટ ખાતામાં તમારા શેર ઇલેક્ટ્રોનિક રૂપમાં રખાય છે."}),
    (r"term plan|term insurance|टर्म प्लान|ટર્મ પ્લાન", {
        "en": "A term plan is life insurance that pays your family if you die during the plan.",
        "hinglish": "Term plan aisa life insurance hai jo plan ke dauran aapke na rehne par parivaar ko paisa deta hai.",
        "hi": "टर्म प्लान ऐसा जीवन बीमा है जो प्लान के दौरान आपके न रहने पर परिवार को पैसा देता है।",
        "mr": "टर्म प्लॅन हा असा जीवन विमा आहे जो योजनेच्या काळात तुम्ही नसल्यास कुटुंबाला पैसे देतो.",
        "gu": "ટર્મ પ્લાન એવો જીવન વીમો છે જે યોજના દરમિયાન તમે ન રહો તો પરિવારને પૈસા આપે છે."}),
    (r"\bsecured\b|collateral|against property|सिक्योर्ड|सुरक्षित लोन", {
        "en": "A secured loan is one where you pledge something you own, and the bank can sell it if the loan is not repaid.",
        "hinglish": "Secured loan mein aap apni koi cheez girvi rakhte hain, aur loan na chukane par bank use bech sakta hai.",
        "hi": "सिक्योर्ड लोन में आप अपनी कोई चीज़ गिरवी रखते हैं, और लोन न चुकाने पर बैंक उसे बेच सकता है।",
        "mr": "सुरक्षित कर्जात तुम्ही तुमची एखादी वस्तू तारण ठेवता, आणि कर्ज न फेडल्यास बँक ती विकू शकते.",
        "gu": "સિક્યોર્ડ લોનમાં તમે તમારી કોઈ વસ્તુ ગીરવે મૂકો છો, અને લોન ન ચૂકવો તો બેંક તે વેચી શકે છે."}),
]]


def explain(text: str, lang: str, limit: int = 2) -> str:
    """The plain meaning of the hard words in a reply, at most `limit` of them; empty when there are none."""
    return " ".join([t[lang] for pattern, t in TERMS if lang in t and pattern.search(text)][:limit])
