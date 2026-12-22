# CartNest SupportOps demo: narration script

Target length: about 2 minutes. Voice: Microsoft Edge neural TTS (`en-US-AriaNeural`, via the free `edge-tts` tool).
All data shown is synthetic demo data (a "Demo Customer" account, C0083 `demo.customer@example.test`, with orders CN-00109 and CN-00110 created for this video). The staff approvals list is filtered to that customer during recording so no other records appear.

## 1. Title
This is CartNest SupportOps: an AI support agent that drafts customer replies, and a staff desk where a person signs off on anything sensitive.

## 2. A customer ticket that gets held
A demo customer signs in to the CartNest portal and opens Ask for help. They pick a delivered order and explain that their USB-C charger has stopped charging. Behind the scenes, the agent confirms the order belongs to this customer, looks up the product's warranty, retrieves the matching policy, and classifies the ticket. Warranty claims need a human decision, so the reply is held, and the customer is told a person will review it.

## 3. A second held reply
Next, the customer asks to cancel a second charger order that hasn't shipped yet. Cancellations always need approval, so this reply is held for staff as well.

## 4. Staff approve a held reply
Now we switch to the staff desk. Both held replies land in the Approvals queue. Opening the cancellation shows the proposed action, what the customer wrote, why it needs review, and the drafted reply, with the order details alongside. The draft is accurate, so the reviewer approves it, and the reply is sent.

## 5. Staff reject a reply and the agent rewrites it
The warranty reply needs changes. The reviewer clicks Revise and writes what should change: ask for a photo of the charger and its label, and explain the next step. The agent rewrites the draft using that note and the original policy context, and the new version comes straight back into the queue for approval. The revised reply reads well, so the reviewer sends it.

## 6. Close
Every sensitive reply gets a human decision, and every decision is recorded on the ticket. That's CartNest SupportOps.
