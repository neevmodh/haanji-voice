# Template wording against model wording

Five scripted calls against the synthetic bank, once with the reviewed templates and once with the model
rewriting the wording (`sarvam-105b-conversations`). Facts are filled by code; the output guard checks every
rewrite. Written by `uv run haanji phrase-ab`. Judge which you would rather hear.

## hinglish balance

**Caller:** mera balance batao

- Template: Aapke Platinum account ending 0753 mein ₹4,38,249.16 hain. Aur kuch madad karoon?
- Model: Main aapka Platinum account jiska last 0753 hai, uska balance ₹4,38,249.16 bata sakti hoon. Kya aur kuch madad karoon?
- Turn time: template 1 ms, model 254 ms

- Guard: accepted; rewrite offered (placeholders, no customer data): `Main aapka {acc_type} account jiska last {digits} hai, uska balance {amount} bata sakti hoon. Kya aur kuch madad karoon?` [251 ms]

## english deposit

**Caller:** what is my fixed deposit amount

- Template: Your fixed deposit of ₹25,000 at 7.5 percent matures on 1 July 2028. Anything else I can help with?
- Model: Your fixed deposit of ₹25,000 at 7.5 percent matures on 1 July 2028. Anything else I can help with?  *(same: the template was spoken)*
- Turn time: template 2 ms, model 959 ms

**Caller:** and when does it mature

- Template: At maturity on 1 July 2028 you'd receive about ₹30,002. The exact amount is as per bank records. Anything else I can help with?
- Model: You will receive about ₹30,002 when it matures on 1 July 2028. I can help with anything else if you need.
- Turn time: template 857 ms, model 1036 ms

- Guard: rejected: timeout; rewrite offered (placeholders, no customer data): `` [957 ms]
- Guard: accepted; rewrite offered (placeholders, no customer data): `You will receive about {amount} when it matures on {date}. I can help with anything else if you need.` [258 ms]

## hindi balance

**Caller:** मेरा बैलेंस बताओ

- Template: आपके Platinum खाते (आख़िरी अंक 0753) में ₹4,38,249.16 हैं। और कुछ मदद करूँ?
- Model: मैं आपके Platinum खाते (आख़िरी अंक 0753) में ₹4,38,249.16 देख सकती हूँ। और कुछ मदद करूँ?
- Turn time: template 2 ms, model 308 ms

- Guard: accepted; rewrite offered (placeholders, no customer data): `मैं आपके {acc_type} खाते (आख़िरी अंक {digits}) में {amount} देख सकती हूँ। और कुछ मदद करूँ?` [303 ms]

## hinglish transactions

**Caller:** meri last 3 transactions dikhao

- Template: Account ending 0753 ke pichhle 3 transactions: 9 December 2026, NEFT/Rent, debit ₹667.25; 6 December 2026, UPI/Paytm Recharge, debit ₹10,584.33; 29 November 2026, ECOM/Flipkart, debit ₹12,486.45. Aur kuch madad karoon?
- Model: 0753 par khatam hone wale account ki pichhli 3 transactions main bata sakti hoon, jo 9 December 2026, NEFT/Rent, debit ₹667.25; 6 December 2026, UPI/Paytm Recharge, debit ₹10,584.33; 29 November 2026, ECOM/Flipkart, debit ₹12,486.45 hain. Aur kuch madad karoon?
- Turn time: template 4 ms, model 270 ms

**Caller:** thank you

- Template: Koi baat nahi! Aur kuch?
- Model: Koi baat nahi! Aur kuch?  *(same: the template was spoken)*
- Turn time: template 6 ms, model 204 ms

- Guard: accepted; rewrite offered (placeholders, no customer data): `{digits} par khatam hone wale account ki pichhli {n} transactions main bata sakti hoon, jo {items} hain. Aur kuch madad karoon?` [267 ms]
- Guard: rejected: template: unknown placeholder ['date', 'number']; rewrite offered (placeholders, no customer data): `Main aapki last {number} transactions bata sakti hoon. Kya main {date} ka record bhi dekhun?` [201 ms]

## english card and loan

**Caller:** how much is my loan emi

- Template: Your Business Loan EMI is ₹8,999, due on 15 December 2026. 19 EMIs paid, 41 left, outstanding ₹3,39,442.28. Anything else I can help with?
- Model: I can tell you that your Business Loan EMI is ₹8,999, due on 15 December 2026. 19 EMIs are paid, 41 are left, and the outstanding balance is ₹3,39,442.28.
- Turn time: template 3 ms, model 271 ms

**Caller:** ok thanks

- Template: You're welcome! Anything else?
- Model: You're welcome! Anything else?  *(same: the template was spoken)*
- Turn time: template 3 ms, model 503 ms

- Guard: accepted; rewrite offered (placeholders, no customer data): `I can tell you that your {loan_type} EMI is {emi}, due on {date}. {paid} EMIs are paid, {left} are left, and the outstanding balance is {balance}.` [267 ms]
- Guard: rejected: template: unknown placeholder ['customer_name', 'emi_amount']; rewrite offered (placeholders, no customer data): `I can tell you your loan emi, which is {emi_amount}. Do you need help with anything else, {customer_name}?` [499 ms]

## Summary

Model calls: 8; verdicts: {'accepted': 5, 'rejected: timeout': 1, 'rejected: template': 2}. Model time p50 267 ms, p95 957 ms, max 957 ms. Added time per turn p50 266 ms, p95 957 ms (n=8; only 8 of these turns were eligible for rewording).
