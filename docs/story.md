# The story — how to present it so anyone gets it

> How to explain Buildable (siting under constraints) in the video, the deck and the finale,
> so a non-specialist understands it in one breath and a specialist trusts it.
> The product is only as good as our ability to show it.
> **Last updated:** 2026-09-19

---

## The one sentence

> **It tells you where a data centre can be built, and what you'd have to
> promise to build it there.**

Everything else is detail. If someone remembers only this, we did our job.

**The 30-second version**

> India's data-centre boom is running into water, power, floods, court rulings
> and residents' concerns, and projects stall after the money is committed. Our
> tool asks five questions about every candidate site: is it allowed, will it
> stay safe, will there be water in 2050, can it get power, and what would it
> mean for the community around it. Rules and satellite data answer what can be measured.
> AI specialists read the policies and local evidence. An AI auditor checks
> their work, and a person signs off. You get a verdict per site, with every
> fact traceable to its source.

---

## The five questions, each with a real example

These questions are the spine of the product, the dossier and the pitch. Use
them in this order, every time. Each has one real, public example from
Maharashtra that makes it concrete.

| Question | The example that makes it real |
|---|---|
| **1. Is it allowed here?** | Mangroves. A 2018 Bombay High Court ruling treats every mangrove as forest, with a 50-metre no-build buffer. Creek-side land that looks perfect on a map can be unbuildable. |
| **2. Will it stay safe?** | Mumbai's July 2005 floods. Everyone in the room remembers them. Use them as a memory hook only: don't say our data captured them unless open question #20 confirms it. |
| **3. Will there be water, now and in 2050?** | Thane: one data centre's water need appears as 10,000 litres a day, 125,000 litres a day and 12 million litres a day, in three official-looking sources. And more than half of India's data centres already sit in water-stressed regions (WRI India). |
| **4. Can it get power?** | The state approved a new 400/220 kV substation at Ambernath to serve about 3 GW of planned data-centre load. The grid is being built for this, and it matters which sites are near it. |
| **5. What would it mean for the community around it?** | Thane residents asked about water, noise and heat. That's why our output is promises that answer those concerns, not a score. |

**Rules for examples**

- Real, public and cited. Every example above has a source in
  [japac-domain.md](japac-domain.md).
- **Never attack a company.** Thane is evidence that concerns are real and
  numbers conflict. It isn't a verdict on anyone's project. The same goes for
  Google's Visakhapatnam hub: context only, never analysed.
- In the video, use **at most three**: Thane's three numbers, the mangrove
  catch, and the 2050 site. The rest go in the deck and the Q&A.
- Anything synthetic is labelled synthetic on screen.

---

## The three "wow" moments

A demo that tries to impress everywhere impresses nowhere. Build these three
moments properly, keep everything else calm, and end on the verdict.

**1. The flight (scale).** The app opens on 2050 water stress across the whole
JAPAC region, flies into Maharashtra, and the water columns rise as the year
switches from today to 2050. No words are needed. It says "regional, real data,
the future" in five seconds.

**2. The catch (surprise and trust).** The site that looks best on power and
access gets excluded. It sits within 50 metres of mangroves, and the court
ruling is one click away. Then a second site that's fine today turns out to be
severely water-stressed by 2050. The audience learns something they didn't
know, and sees the tool knew it.

**3. The auditor (intelligence and honesty).** Live, the AI auditor rejects a
claim, for example "industrial-estate water supply guaranteed" with no clause
cited, and the draft is corrected. It's the moment people stop thinking "AI
wrapper" and start thinking "system I could trust".

**The ending:** one dossier, one line.
> *Site 07: conditional advance. Here are the four promises that make it
> buildable, and the two things still to confirm.*

---

## Say it plainly

On screen and out loud, use the plain words. Keep the technical terms for the
architecture slide and the Q&A.

| Instead of | Say |
|---|---|
| Baseline water stress score (bws) | Water stress today |
| Aqueduct BAU 2050 projection | Expected water stress in 2050 |
| EHV substation | High-voltage substation |
| Stage 1 / 2 / 3 | Rules → measurements → judgement |
| Pareto dominance | We only drop a site if another is better on everything |
| LLM agents | AI specialists |
| Critic agent | An AI auditor |
| Deterministic | Same answer every time |
| Grounded / RAG | Every claim links to its source |

**The analogy that works for anyone:**
> It's like sending a building inspector, a hydrologist, a lawyer and a local
> reporter to every site, then having an auditor check their work before you
> sign.

**Numbers.** Keep spoken numbers few, so the ones you say land:
- **The hook:** Thane's three water figures. They work as one picture ("three
  answers for one building"), not three statistics.
- **At most two outside statistics, said out loud:**
  - ~$156B: at least 48 data-centre projects blocked or stalled by local
    opposition **in the US** in 2025 (Data Center Watch and Carbon Direct).
    Always say "in the US" and show the source on screen.
  - More than half of India's data centres are in water-stressed regions (WRI
    India).
- **Your own results at the end:** say one out loud, the critic catch rate.
  Show cost and time per run on screen without reading them.

Every number on screen carries a unit and a source.

---

## Video running order (under 3 minutes)

| Time | What's on screen | What you say |
|---|---|---|
| 0:00–0:12 | Thane's three water numbers, side by side | "One data centre. Three official answers for how much water it needs." |
| 0:12–0:22 | The one sentence | "We built a tool that tells you where a data centre can be built, and what you'd have to promise to build it there." |
| 0:22–0:40 | The flight; the brief typed in plain words; chips appear | "Five questions for every site." Name them once. |
| 0:40–1:15 | The catch: mangrove exclusion, then the 2050 site | Questions 1 and 3, with the real rule on screen |
| 1:15–1:50 | Analysis running; the auditor rejects and corrects | "Specialists read the policies and local evidence. An auditor checks them." |
| 1:50–2:15 | The dossier: verdict, promises mapped to concerns, open questions, power and water sections | The ending line |
| 2:15–2:35 | One architecture picture: rules / AI / human | "Rules and satellite data decide what can be measured. AI only does judgement, and a person signs off." |
| 2:35–2:55 | Your results: catch rate, cost per run, time per run | Say only the catch rate. The other two stay on screen |
| 2:55–3:00 | Names, link | — |

---

## Make the vision reproducible

The strongest thing a judge can do is try it and get the same result.

- **Same answer every time.** The screening is code, so running the sample twice
  gives identical results. Say it, and show it once if there's time. It's
  unexpectedly convincing to people who distrust AI.
- **A sample project that loads instantly** on the deployed URL, plus a README
  section: "Try it in 60 seconds".
- **Playwright scripts the demo path.** The video can be re-recorded
  identically, and the finale has a known-good path.
- **A backup recording** for the finale, in case the venue network fails.

---

## What not to do

- Don't open with architecture or a list of agents.
- Don't show more than one region in depth. The flight gives breadth; the
  dossier gives depth.
- Don't put jargon on slides.
- Don't claim to be "first", and don't criticise named companies or Google's
  own sites.
- Don't add a feature to the demo just because it exists. Every screen answers
  one of the five questions or it's cut.
