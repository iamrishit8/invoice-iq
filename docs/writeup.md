# Reading GST invoices with free models, and measuring how often it goes wrong

*Draft. Check the last two sections say what you think before publishing.*

I built InvoiceIQ: upload a GST invoice, get its fields into Postgres, then ask questions about your purchases in a chat. The rules I set were free models only and no number I had not measured.

It is live at https://invoiceiq-gamma.vercel.app. Use public or made-up invoices only.

![A made-up invoice with a wrong total, flagged for review](img/upload-result.png)

## The quota shaped the design

The free tier allows 50 requests a day for the whole account. That pushed me to:

- hash every file, so the same invoice is never read twice;
- read text from digital PDFs locally instead of sending page images;
- keep sums and checks in SQL and Python;
- test against a mocked model, and save every evaluation result so a run can resume.

## Opening it to strangers

There is no sign-up. A random ID kept in the browser separates one visitor's uploads from another's. Because everyone shares the 50 requests, one browser gets 3 uploads and 5 typed questions a day, one network address 10 and 20, and visitors stop while 10 requests remain on the account. Uploads are deleted from the app after 24 hours, but the free model hosts may keep what they received.

The sample invoices and suggested questions use results saved from real runs, so they work with no quota left.

## Don't ask the model to check its own sums

Python adds subtotal, tax and other charges and compares them with the total. On a mismatch the invoice goes to a person. Asking the model again invites it to invent a number that adds up.

## The model never writes SQL

The chat model can call three fixed queries with typed arguments, through a database user that can only read. Invoices can contain text such as "ignore your instructions". The dataset has planted examples: in a small check, 4 of 4 were extracted with no wrong fields. That is a small check, not proof.

![A saved answer in the chat, with the tool that ran](img/chat.png)

## Measuring it

I tuned the prompt on 10 invoices and froze it before testing on 30 others. One wrong field makes the whole invoice wrong.

One detail matters more than it looks. If the model returns an unreadable reply, that counts as wrong. If the host is too busy to answer, the invoice is asked again. Retrying bad answers until one passed would have raised the score without improving anything.

25 of the 30 test invoices came out fully correct, or 83.3%. By type: 10 of 10 generated PDFs, 9 of 10 made-up scans and 6 of 10 real pharmacy invoices. The total was right all 30 times; tax was the weakest field at 27 of 30. A median invoice took 4.2 seconds (95th percentile 7.9) and about 1,200 tokens. It cost nothing, and would have cost about $0.0002 on the paid version of the model.

## Where it failed

The arithmetic check caught only 2 of the 5 wrong invoices.

In two of the misses, the tax matched total minus subtotal exactly but not the tax printed on the page. The model seems to have worked it out rather than read it, so the check had nothing to disagree with. A third was off by exactly ₹1, inside my tolerance. The two it did catch were harder pages: faint dot-matrix print, and a discount that got subtracted twice.

The lesson: a check is only as strong as the independence of the numbers in it. Three values from one model reply are not independent.

## What I would do differently

- Extract CGST, SGST and IGST as printed and add them in code, so the tax is never a single figure the model can derive.
- Test on real invoices from more than one business.

## Limits

The real invoices all went to one chemist, the digital PDFs are generated, and 30 invoices is a small sample. Free hosts may keep what they receive, so this is not for confidential invoices.

Code: https://github.com/iamrishit8/invoice-iq
