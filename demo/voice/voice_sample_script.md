# Voice sample: read this aloud (about 1.5 to 2 minutes)

Tips
- Quiet room, no music, fans or other voices. Phone or laptop mic about a hand-width (20 cm) from your mouth.
- Read at your normal speaking pace, the way you'd explain your project to a colleague. Don't "perform".
- Small stumbles are fine; just carry on. Leave a second of silence at the start and end.
- A video recording is fine too: only the audio is used. Save it in this folder (e.g. `demo/voice/sample.mp4` or `.m4a`).

---

Hi, I'd like to walk you through a project I've been working on.

CartNest SupportOps is an AI support agent for an online store that sells everyday tech: chargers, keyboards, webcams and headphones. When a customer writes in, the agent reads the message, checks the order, and looks up the right policy before it drafts a reply.

Some requests are simple. "Where is my order?" "How do I start a return?" Those can be answered straight away.

Others are more sensitive. Refunds, cancellations, replacements and warranty claims always go to a person first. The reply is held, the ticket is marked as waiting for approval, and a member of staff decides what happens next.

If the draft is right, they send it. If it isn't, they write a short note explaining what should change, and the agent rewrites the reply. The new version comes back for approval, so nothing reaches the customer without a human decision.

I built the backend with FastAPI and PostgreSQL, the agent with LangGraph, and the front end with React. Every decision is recorded on the ticket, so you can always see who approved what, and when.

Honestly, the hardest part wasn't the model. It was making sure the agent never guesses. Order status, payment details and delivery dates all come from the database, not from the AI.

Thanks for listening. I'm really happy with how it turned out, and I'm excited to show you the demo.
